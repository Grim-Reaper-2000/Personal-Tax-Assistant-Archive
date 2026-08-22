"""Scoped live validation for ``platform.entities.list`` only.

This command is deployment-side. It consumes one configured server-held credential,
walks the same routing, permission, controlled-runner and verification path as the
application, resolves the configured tenant route, performs one Common Entities GET,
and writes only secret-free evidence metadata. Known Client Manager routes discover an
existing active client first; native routes remain tenant-level.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import UTC, datetime
import json
from pathlib import Path
import tempfile
from typing import Any, Mapping, Sequence

from .configuration import (
    AppConfig,
    ClientManagerSupport,
    CompositeSecretStore,
    ConnectionTestRecord,
    DiscoveryMode,
    EnvironmentSecretStore,
    JsonConfigStore,
    OneSourceTenant,
    PlatformOAuthMode,
    ProductFamily,
    ProductRoute,
    Region,
    SecretReference,
)
from .onesource_credentials import OneSourceCredentialStore, OneSourceDpapiSecretStore
from .platform_entities_adapter import (
    COMMON_ENTITIES_CAPABILITY_ID,
    COMMON_ENTITIES_PATH,
    PLATFORM_ENTITIES_ACTION_ID,
    PLATFORM_MACHINE_PERMISSION,
    OneSourceClientManagerDirectory,
    PlatformEntitiesHttpResponse,
    PlatformEntitiesHttpTransport,
    UrllibPlatformEntitiesHttpTransport,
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


class _ActivitySink:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def append(self, event: Mapping[str, Any]) -> None:
        self.events.append(dict(event))


class _LiveEvidencePlatformEntitiesTransport:
    """Record bounded transport metadata without retaining an API response body."""

    def __init__(self, inner: PlatformEntitiesHttpTransport | None = None) -> None:
        self._inner = inner or UrllibPlatformEntitiesHttpTransport()
        self._status: int | None = None
        self._json_response: bool | None = None

    def get_entities(self, **kwargs: Any) -> PlatformEntitiesHttpResponse:
        response = self._inner.get_entities(**kwargs)
        self._status = int(response.status)
        self._json_response = "json" in str(response.content_type).lower()
        return response

    def evidence_fields(self) -> dict[str, Any]:
        if self._status is None:
            return {"requestReachedEntitiesApi": False}
        if self._status == 400:
            classification = "request_rejected"
        elif self._status == 401:
            classification = "bearer_token_rejected"
        elif self._status == 403:
            classification = "permission_or_context_rejected"
        elif self._status == 404:
            classification = "entities_endpoint_not_found"
        elif self._status >= 500:
            classification = "onesource_server_failure"
        else:
            classification = "unexpected_entities_response"
        return {
            "requestReachedEntitiesApi": True,
            "httpStatus": self._status,
            "responseClassification": classification,
            "responseWasJson": self._json_response,
            "clientContextRequirementEvidenced": False,
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tr-platform-entities-live-validate",
        description="Perform one governed live platform.entities.list validation.",
    )
    configuration = parser.add_mutually_exclusive_group(required=True)
    configuration.add_argument("--config", type=Path)
    configuration.add_argument(
        "--local-encrypted-credential",
        action="store_true",
        help="build temporary non-secret routing from the selected local DPAPI registration",
    )
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument(
        "--client-manager",
        action="store_true",
        help="use bounded Client Manager discovery before the entity read",
    )
    parser.add_argument("--principal-subject", required=True)
    parser.add_argument("--human-permission-evidenced", action="store_true", required=True)
    parser.add_argument("--machine-permission-evidenced", action="store_true", required=True)
    parser.add_argument("--evidence-output", type=Path, required=True)
    return parser


def run_live_validation(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    evidence = _base_evidence(args)
    try:
        secrets = CompositeSecretStore(EnvironmentSecretStore(), OneSourceDpapiSecretStore())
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
        entities_transport = _LiveEvidencePlatformEntitiesTransport()
        client_directory = OneSourceClientManagerDirectory(token_provider)
        deployment = build_platform_entities_deployment(
            settings,
            authorizer,
            secrets,
            token_provider=token_provider,
            transport=entities_transport,
            client_manager_directory=client_directory,
            activity_sink=activity,
            live_execution_evidenced=True,
            live_validated=False,
        )
        principal = AuthenticatedPrincipal(args.principal_subject)
        resolved = deployment.vertical_slice.resolve_context(
            principal,
            tenant_id=args.tenant_id,
            auto_select_client=True,
        )
        if resolved.get("state") != "ready":
            blocker = str(resolved.get("blocker") or "client_context_resolution_required")
            return 2, _finish(evidence, "live_validation_required", False, blocker)
        context = resolved.get("context") if isinstance(resolved.get("context"), Mapping) else {}
        client_id = context.get("client_id")
        client_number = context.get("client_number")
        client_manager_resolved = bool(client_id is not None and client_number is not None)
        evidence["clientManagerContext"] = {
            "routingMode": str(context.get("client_manager_mode") or "native"),
            "resolved": client_manager_resolved,
            "clientIdAndNumberDistinct": client_manager_resolved,
        }
        plan = deployment.vertical_slice.plan(
            principal,
            tenant_id=args.tenant_id,
            client_id=client_id,
            auto_select_client=True,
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
            scopes=platform_entities_scopes(tenant),
        )
        outcome = deployment.vertical_slice.execute(principal, str(authorization["ticketId"]))
        if outcome.get("state") != "succeeded" or outcome.get("success") is not True:
            evidence.update(entities_transport.evidence_fields())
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
        diagnostic = error.evidence()
        if diagnostic:
            evidence["oauthError"] = diagnostic
        return 1, _finish(evidence, "live_validation_failed", False, str(error))
    except Exception:
        return 1, _finish(evidence, "live_validation_failed", False, "unexpected_validation_failure")


def _local_encrypted_config(
    tenant_id: str,
    *,
    client_manager: bool,
) -> AppConfig:
    """Build commit-safe routing around one encrypted local machine app."""

    credentials = OneSourceCredentialStore(tenant_id).load()
    tenant = OneSourceTenant(
        id=credentials.tenant_id,
        label=credentials.tenant_id.upper(),
        code=credentials.tenant_code or credentials.tenant_id.upper(),
        region=Region(credentials.region),
        client_id=credentials.client_id,
        client_secret_ref=SecretReference(
            "credential_store",
            f"agent-josh/onesource/{credentials.tenant_id}",
        ),
        platform_oauth_mode=PlatformOAuthMode.CLIENT_SECRET,
        client_manager_enabled=client_manager,
        is_default=True,
    )
    route = ProductRoute(
        product=ProductFamily.PLATFORM,
        tenant_id=tenant.id,
        client_manager_support=(
            ClientManagerSupport.SUPPORTED
            if client_manager
            else ClientManagerSupport.UNSUPPORTED
        ),
        discovery_mode=(
            DiscoveryMode.CLIENT_MANAGER if client_manager else DiscoveryMode.NATIVE
        ),
    )
    tested_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    connection = ConnectionTestRecord(
        "onesource_tenant",
        tenant.id,
        tested_at,
        "connected",
        True,
    )
    return AppConfig(
        tenants={tenant.id: tenant},
        product_routes={ProductFamily.PLATFORM: route},
        connection_tests={connection.key: connection},
    )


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
            "routingMode": "unresolved",
            "resolved": False,
            "clientIdAndNumberDistinct": False,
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
    if args.local_encrypted_credential:
        with tempfile.TemporaryDirectory(prefix="agent-josh-platform-discovery-") as directory:
            args.config = Path(directory) / "settings.json"
            JsonConfigStore(args.config).save(
                _local_encrypted_config(
                    args.tenant_id,
                    client_manager=bool(args.client_manager),
                )
            )
            code, evidence = run_live_validation(args)
    else:
        code, evidence = run_live_validation(args)
    _write_evidence(args.evidence_output, evidence)
    print(json.dumps(evidence, indent=2, sort_keys=True, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
