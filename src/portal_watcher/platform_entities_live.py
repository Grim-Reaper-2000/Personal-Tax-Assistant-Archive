"""Scoped live validation for ``platform.entities.list`` only.

This command is deployment-side. It consumes one configured server-held credential,
walks the same routing, permission, Client Manager, controlled-runner and verification
path as the application, performs at most one Common Entities GET, and writes only
secret-free evidence metadata.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .configuration import (
    ClientManagerSupport,
    DiscoveryMode,
    EnvironmentSecretStore,
    JsonConfigStore,
    ProductFamily,
)
from .platform_entities_adapter import (
    COMMON_ENTITIES_CAPABILITY_ID,
    COMMON_ENTITIES_PATH,
    PLATFORM_ENTITIES_ACTION_ID,
    PLATFORM_MACHINE_PERMISSION,
    build_platform_entities_deployment,
    platform_entities_scopes,
)
from .platform_oauth import (
    OAUTH_TOKEN_PATH,
    OneSourceScopedTokenProvider,
    PlatformOAuthError,
    SecretReferenceClientAssertionSource,
    SecretReferenceClientSecretSource,
)
from .settings_service import SettingsService
from .website_security import AuthenticatedPrincipal, HostAuthorizer, PermissionSnapshot


LIVE_EVIDENCE_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class _ValidationPermissionProvider:
    human_evidenced: bool
    machine_evidenced: bool

    def permissions_for(self, principal: AuthenticatedPrincipal) -> PermissionSnapshot:
        return PermissionSnapshot(
            human_permissions=(
                frozenset({PLATFORM_MACHINE_PERMISSION}) if self.human_evidenced else frozenset()
            ),
            machine_permissions={
                ProductFamily.PLATFORM.value: (
                    frozenset({PLATFORM_MACHINE_PERMISSION}) if self.machine_evidenced else frozenset()
                )
            },
        )


@dataclass(frozen=True)
class _SelectedClientDirectory:
    client_id: int | None
    client_number: str | None

    def snapshot(self, *, tenant, product) -> Mapping[str, Any]:
        if self.client_id is None or self.client_number is None:
            return {"detected": False, "items": []}
        return {
            "detected": True,
            "items": [
                {
                    "id": self.client_id,
                    "number": self.client_number,
                    "label": self.client_number,
                }
            ],
        }


class _ActivitySink:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def append(self, event: Mapping[str, Any]) -> None:
        self.events.append(dict(event))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tr-platform-entities-live-validate",
        description="Perform one governed live platform.entities.list validation.",
    )
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--principal-subject", required=True)
    parser.add_argument("--human-permission-evidenced", action="store_true", required=True)
    parser.add_argument("--machine-permission-evidenced", action="store_true", required=True)
    parser.add_argument("--client-id", type=int)
    parser.add_argument("--client-number")
    parser.add_argument("--evidence-output", type=Path, required=True)
    return parser


def run_live_validation(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    evidence = _base_evidence(args)
    if (args.client_id is None) != (args.client_number is None):
        return 2, _finish(evidence, "live_validation_required", False, "client_context_pair_required")
    try:
        secrets = EnvironmentSecretStore()
        store = JsonConfigStore(args.config)
        config = store.load()
        route = config.product_routes.get(ProductFamily.PLATFORM)
        if route is None:
            return 2, _finish(evidence, "live_validation_required", False, "platform_product_route_required")
        if args.tenant_id not in (route.tenant_id, *route.fallback_tenant_ids):
            return 2, _finish(evidence, "live_validation_required", False, "selected_tenant_not_in_platform_route")
        tenant = config.tenants.get(args.tenant_id)
        if tenant is None:
            return 2, _finish(evidence, "live_validation_required", False, "selected_tenant_not_configured")
        client_manager_required = bool(
            tenant.client_manager_enabled
            and route.client_manager_support is not ClientManagerSupport.UNSUPPORTED
            and route.discovery_mode is not DiscoveryMode.NATIVE
        )
        if client_manager_required and args.client_id is None:
            return 2, _finish(evidence, "live_validation_required", False, "client_context_pair_required")
        if not client_manager_required and args.client_id is not None:
            return 2, _finish(
                evidence,
                "live_validation_required",
                False,
                "client_context_not_allowed_for_native_route",
            )
        settings = SettingsService(store, secrets)
        token_provider = OneSourceScopedTokenProvider(
            client_secret_source=SecretReferenceClientSecretSource(secrets),
            assertion_source=SecretReferenceClientAssertionSource(secrets),
        )
        try:
            evidence["oauthAuthMode"] = token_provider.auth_mode(tenant=tenant)
        except PlatformOAuthError:
            pass
        blocker = token_provider.configuration_blocker(tenant=tenant)
        if blocker:
            return 2, _finish(evidence, "live_validation_required", False, blocker)
        authorizer = HostAuthorizer(
            _ValidationPermissionProvider(
                human_evidenced=bool(args.human_permission_evidenced),
                machine_evidenced=bool(args.machine_permission_evidenced),
            )
        )
        activity = _ActivitySink()
        deployment = build_platform_entities_deployment(
            settings,
            authorizer,
            secrets,
            token_provider=token_provider,
            client_manager_directory=_SelectedClientDirectory(args.client_id, args.client_number),
            activity_sink=activity,
            live_execution_evidenced=True,
            live_validated=False,
        )
        principal = AuthenticatedPrincipal(args.principal_subject)
        plan = deployment.vertical_slice.plan(
            principal,
            tenant_id=args.tenant_id,
            client_id=args.client_id,
            query={"offset": 0, "limit": 1, "sort": "id", "include_disabled": False},
        )
        if plan.get("state") != "ready_to_authorize":
            blocker = str(plan.get("blocker") or "governed_plan_not_ready")
            return 2, _finish(evidence, "live_validation_required", False, blocker)
        evidence["scopeDigest"] = plan.get("scope", {}).get("digest")
        authorization = deployment.vertical_slice.authorize(principal, str(plan["planId"]))
        if authorization.get("state") != "authorized":
            return 2, _finish(evidence, "live_validation_required", False, "controlled_authorization_failed")

        # Acquire the token after permission/context authorization. The governed GET
        # immediately reuses this bounded cache entry, so only one token request occurs.
        token_provider.access_token(
            tenant=tenant,
            scopes=platform_entities_scopes(tenant, args.client_id),
        )
        outcome = deployment.vertical_slice.execute(principal, str(authorization["ticketId"]))
        if outcome.get("state") != "succeeded" or outcome.get("success") is not True:
            return 1, _finish(evidence, "live_validation_failed", False, "platform_entities_execution_failed")
        result = outcome.get("result") if isinstance(outcome.get("result"), Mapping) else {}
        items = result.get("items") if isinstance(result.get("items"), list) else []
        evidence.update(
            {
                "liveValidated": True,
                "httpStatus": result.get("transport", {}).get("httpStatus"),
                "returnedItemCount": len(items),
                "verification": dict(outcome.get("verification") or {}),
                "activity": activity.events[-1] if activity.events else None,
            }
        )
        return 0, _finish(evidence, "live_validated", True, None)
    except PlatformOAuthError as error:
        return 1, _finish(evidence, "live_validation_failed", False, str(error))
    except Exception:
        return 1, _finish(evidence, "live_validation_failed", False, "unexpected_validation_failure")


def _base_evidence(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "schemaVersion": LIVE_EVIDENCE_SCHEMA_VERSION,
        "actionId": PLATFORM_ENTITIES_ACTION_ID,
        "capabilityId": COMMON_ENTITIES_CAPABILITY_ID,
        "method": "GET",
        "path": COMMON_ENTITIES_PATH,
        "tokenPath": OAUTH_TOKEN_PATH,
        "tenantId": str(args.tenant_id),
        "clientManagerContext": {
            "clientId": args.client_id,
            "clientNumberProvided": args.client_number is not None,
        },
        "permissionEvidence": {
            "human": bool(args.human_permission_evidenced),
            "machine": bool(args.machine_permission_evidenced),
            "separate": True,
        },
        "containsSecretValues": False,
        "containsTokenValues": False,
        "promotedActionIds": [PLATFORM_ENTITIES_ACTION_ID],
        "liveValidated": False,
    }


def _finish(
    evidence: dict[str, Any],
    state: str,
    success: bool,
    blocker: str | None,
) -> dict[str, Any]:
    evidence.update(
        {
            "recordedAt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "state": state,
            "success": success,
            "blocker": blocker,
        }
    )
    return evidence


def _write_evidence(path: Path, evidence: Mapping[str, Any]) -> None:
    payload = json.dumps(dict(evidence), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(payload, encoding="utf-8", newline="\n")
    temporary.replace(path)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    code, evidence = run_live_validation(args)
    _write_evidence(args.evidence_output, evidence)
    print(json.dumps(evidence, indent=2, sort_keys=True, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
