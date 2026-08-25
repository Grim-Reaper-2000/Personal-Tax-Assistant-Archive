"""Persistent workspace registry and workspace-scoped settings transport.

The workspace is the durable operating boundary.  This module deliberately keeps
identity, membership, configuration and execution authority separate: selecting a
workspace loads its configuration, but never adds a human or machine permission.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
from threading import RLock
from typing import Any, Callable, Mapping, Protocol
from uuid import uuid4

from .configuration import AppConfig, UserProfile
from .settings_service import SettingsService
from .settings_transport import SettingsTransport


WORKSPACE_REGISTRY_SCHEMA_VERSION = 1
WORKSPACE_CONTRACT = "agent_josh_workspaces_v1"
WORKSPACE_KINDS = frozenset({"firm_engagement", "corporate_tax_function"})
_PLATFORM_OPERATIONS = frozenset(
    {"schema", "onboarding.readiness", "onboarding.resume"}
)


class WorkspaceError(ValueError):
    """Safe workspace-domain error with a stable public code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class WorkspaceRegistryStore(Protocol):
    def load(self) -> dict[str, Any]: ...

    def save(self, value: Mapping[str, Any]) -> None: ...


class MemoryWorkspaceStore:
    """Thread-safe process-local store for tests and isolated rehearsals."""

    def __init__(self, value: Mapping[str, Any] | None = None) -> None:
        self._value = deepcopy(dict(value or _empty_registry()))
        self._lock = RLock()

    def load(self) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._value)

    def save(self, value: Mapping[str, Any]) -> None:
        with self._lock:
            self._value = deepcopy(dict(value))


class JsonWorkspaceStore:
    """Atomic durable persistence for workspace metadata and non-secret config."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = RLock()

    def load(self) -> dict[str, Any]:
        with self._lock:
            if not self.path.exists():
                return _empty_registry()
            value = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if not isinstance(value, dict):
                raise WorkspaceError("workspace_registry_invalid")
            return value

    def save(self, value: Mapping[str, Any]) -> None:
        payload = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_name(self.path.name + ".tmp")
            temporary.write_text(payload, encoding="utf-8", newline="\n")
            temporary.replace(self.path)


def _empty_registry() -> dict[str, Any]:
    return {
        "schema_version": WORKSPACE_REGISTRY_SCHEMA_VERSION,
        "workspaces": {},
        "active_by_subject": {},
    }


def _text(value: Any, field: str, *, maximum: int = 120) -> str:
    result = " ".join(str(value or "").split())
    if not result or len(result) > maximum:
        raise WorkspaceError(f"invalid_{field}")
    return result


def _optional_text(value: Any, *, maximum: int = 120) -> str | None:
    result = " ".join(str(value or "").split())
    if not result:
        return None
    if len(result) > maximum:
        raise WorkspaceError("invalid_workspace_context")
    return result


def _safe_id(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:32]
    return cleaned or "workspace"


@dataclass(frozen=True)
class WorkspaceConfigStore:
    service: "WorkspaceService"
    workspace_id: str

    def load(self) -> AppConfig:
        return self.service.configuration(self.workspace_id)

    def save(self, config: AppConfig) -> None:
        self.service.save_configuration(self.workspace_id, config)


class WorkspaceService:
    """Own workspace membership, active selection and versioned configurations."""

    def __init__(
        self,
        store: WorkspaceRegistryStore,
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self.store = store
        self.clock = clock or (lambda: datetime.now(UTC))
        self.id_factory = id_factory or (lambda: uuid4().hex[:12])
        self._lock = RLock()

    def list_for(
        self,
        subject: str,
        *,
        human_permissions: tuple[str, ...] = (),
        machine_permissions: Mapping[str, tuple[str, ...]] | None = None,
    ) -> dict[str, Any]:
        registry = self._load()
        active_id = registry["active_by_subject"].get(subject)
        records = [
            self._projection(item, active=item["workspace_id"] == active_id)
            for item in registry["workspaces"].values()
            if subject in item["member_subjects"]
        ]
        records.sort(key=lambda item: (not item["active"], item["displayName"].casefold()))
        active = next((item for item in records if item["active"]), None)
        return {
            "contract": WORKSPACE_CONTRACT,
            "schemaVersion": WORKSPACE_REGISTRY_SCHEMA_VERSION,
            "primaryOperatingBoundary": "workspace",
            "activeWorkspaceId": active_id if active else None,
            "activeWorkspace": active,
            "workspaces": records,
            "templates": [
                {
                    "kind": "firm_engagement",
                    "label": "Firm environment",
                    "description": "The operating environment of an advisory or compliance firm across its clients.",
                    "implementedSkill": "client.onboarding@1.2.0",
                },
                {
                    "kind": "corporate_tax_function",
                    "label": "Corporate in-house environment",
                    "description": "The operating environment of an in-house team for its own organisation or group.",
                    "implementedSkill": None,
                },
            ],
            "permissionScope": {
                "workspaceId": active_id if active else None,
                "humanPermissions": sorted(set(human_permissions)),
                "machinePermissions": {
                    str(key): sorted(set(values))
                    for key, values in sorted((machine_permissions or {}).items())
                },
                "selectionGrantsAuthority": False,
            },
            "switching": {
                "reloadsIsolatedConfiguration": True,
                "clearsPriorWorkingContext": True,
                "reusesPriorRoutes": False,
                "changesInFlightRuns": False,
            },
        }

    def create(
        self,
        subject: str,
        payload: Mapping[str, Any],
        *,
        profile: UserProfile | None = None,
    ) -> dict[str, Any]:
        allowed = {
            "workspace_kind", "display_name", "owning_organisation", "service_provider",
            "client_organisation", "engagement", "tax_function", "enabled_products",
        }
        if set(payload) - allowed:
            raise WorkspaceError("unexpected_workspace_fields")
        kind = str(payload.get("workspace_kind") or "")
        if kind not in WORKSPACE_KINDS:
            raise WorkspaceError("invalid_workspace_kind")
        display_name = _text(payload.get("display_name"), "workspace_name")
        owning_organisation = _text(
            payload.get("owning_organisation")
            or payload.get("service_provider"),
            "owning_organisation",
        )
        context = self._context(kind, payload, owning_organisation)
        enabled = payload.get("enabled_products") or ()
        if not isinstance(enabled, (list, tuple)):
            raise WorkspaceError("invalid_enabled_products")
        try:
            config = AppConfig(
                profile=UserProfile(
                    commander_name=(profile or UserProfile()).commander_name,
                    enabled_products=UserProfile.from_dict(
                        {"enabled_products": list(enabled)}
                    ).enabled_products,
                    favorite_skill_ids=(profile or UserProfile()).favorite_skill_ids,
                )
            )
        except (ValueError, TypeError) as exc:
            raise WorkspaceError("invalid_enabled_products") from exc

        now = self.clock().astimezone(UTC).isoformat().replace("+00:00", "Z")
        token = _safe_id(str(self.id_factory()))
        workspace_id = f"workspace:{token}"
        record = {
            "workspace_id": workspace_id,
            "workspace_kind": kind,
            "display_name": display_name,
            "owning_organisation": owning_organisation,
            "configuration_id": f"workspace-config:{token}",
            "configuration_version": 1,
            "primary_context_id": f"workspace-context:{token}",
            "status": "configuration_required",
            "created_at": now,
            "created_by": subject,
            "member_subjects": [subject],
            "context": context,
            "configuration": config.to_dict(),
        }
        with self._lock:
            registry = self._load()
            if workspace_id in registry["workspaces"]:
                raise WorkspaceError("workspace_id_collision")
            registry["workspaces"][workspace_id] = record
            registry["active_by_subject"][subject] = workspace_id
            self.store.save(registry)
        return self._projection(record, active=True)

    def seed(
        self,
        subject: str,
        *,
        workspace_id: str,
        display_name: str,
        owning_organisation: str,
        configuration: AppConfig,
        workspace_kind: str = "firm_engagement",
        context: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Idempotently install an explicitly composed rehearsal workspace."""
        if workspace_kind not in WORKSPACE_KINDS:
            raise WorkspaceError("invalid_workspace_kind")
        with self._lock:
            registry = self._load()
            existing = registry["workspaces"].get(workspace_id)
            if existing is None:
                now = self.clock().astimezone(UTC).isoformat().replace("+00:00", "Z")
                token = workspace_id.split(":", 1)[-1]
                existing = {
                    "workspace_id": workspace_id,
                    "workspace_kind": workspace_kind,
                    "display_name": _text(display_name, "workspace_name"),
                    "owning_organisation": _text(owning_organisation, "owning_organisation"),
                    "configuration_id": f"workspace-config:{token}",
                    "configuration_version": 1,
                    "primary_context_id": f"workspace-context:{token}",
                    "status": self._configuration_status(configuration),
                    "created_at": now,
                    "created_by": subject,
                    "member_subjects": [subject],
                    "context": dict(context or {}),
                    "configuration": configuration.to_dict(),
                }
                registry["workspaces"][workspace_id] = existing
            elif subject not in existing["member_subjects"]:
                existing["member_subjects"].append(subject)
            registry["active_by_subject"].setdefault(subject, workspace_id)
            self.store.save(registry)
            return self._projection(
                existing,
                active=registry["active_by_subject"].get(subject) == workspace_id,
            )

    def select(self, subject: str, workspace_id: str) -> dict[str, Any]:
        with self._lock:
            registry = self._load()
            record = registry["workspaces"].get(workspace_id)
            if record is None or subject not in record["member_subjects"]:
                raise WorkspaceError("workspace_not_found")
            registry["active_by_subject"][subject] = workspace_id
            self.store.save(registry)
        return self._projection(record, active=True)

    def active(self, subject: str) -> dict[str, Any] | None:
        registry = self._load()
        workspace_id = registry["active_by_subject"].get(subject)
        record = registry["workspaces"].get(workspace_id)
        if record is None or subject not in record["member_subjects"]:
            return None
        return self._projection(record, active=True)

    def active_id(self, subject: str) -> str | None:
        active = self.active(subject)
        return str(active["workspaceId"]) if active else None

    def describe(self, workspace_id: str, *, subject: str | None = None) -> dict[str, Any]:
        """Return server-owned workspace facts for an internal deployment composition."""

        registry = self._load()
        record = registry["workspaces"].get(workspace_id)
        if record is None or (
            subject is not None and subject not in record["member_subjects"]
        ):
            raise WorkspaceError("workspace_not_found")
        return self._projection(
            record,
            active=registry["active_by_subject"].get(subject) == workspace_id
            if subject is not None
            else False,
        )

    def configuration(self, workspace_id: str) -> AppConfig:
        registry = self._load()
        record = registry["workspaces"].get(workspace_id)
        if record is None:
            raise WorkspaceError("workspace_not_found")
        return AppConfig.from_dict(record["configuration"])

    def save_configuration(self, workspace_id: str, config: AppConfig) -> None:
        with self._lock:
            registry = self._load()
            record = registry["workspaces"].get(workspace_id)
            if record is None:
                raise WorkspaceError("workspace_not_found")
            record["configuration"] = config.to_dict()
            record["configuration_version"] = int(record["configuration_version"]) + 1
            record["status"] = self._configuration_status(config)
            self.store.save(registry)

    def configuration_store(self, workspace_id: str) -> WorkspaceConfigStore:
        return WorkspaceConfigStore(self, workspace_id)

    def configuration_version(self, workspace_id: str) -> int:
        registry = self._load()
        record = registry["workspaces"].get(workspace_id)
        if record is None:
            raise WorkspaceError("workspace_not_found")
        return int(record["configuration_version"])

    def _load(self) -> dict[str, Any]:
        value = self.store.load()
        if value.get("schema_version") != WORKSPACE_REGISTRY_SCHEMA_VERSION:
            raise WorkspaceError("workspace_registry_version_unsupported")
        if not isinstance(value.get("workspaces"), dict) or not isinstance(
            value.get("active_by_subject"), dict
        ):
            raise WorkspaceError("workspace_registry_invalid")
        return value

    @staticmethod
    def _context(kind: str, payload: Mapping[str, Any], organisation: str) -> dict[str, Any]:
        if kind == "firm_engagement":
            return {
                "organisation": organisation,
                "serviceProvider": _optional_text(payload.get("service_provider")) or organisation,
                "client": _optional_text(payload.get("client_organisation")),
                "engagement": _optional_text(payload.get("engagement")),
                "taxFunction": None,
            }
        return {
            "organisation": organisation,
            "serviceProvider": None,
            "client": None,
            "engagement": None,
            "taxFunction": _text(payload.get("tax_function"), "tax_function"),
        }

    @staticmethod
    def _configuration_status(config: AppConfig) -> str:
        enabled = set(config.profile.enabled_products)
        routes_complete = bool(enabled) and enabled.issubset(config.product_routes)
        if config.ai_providers and config.tenants and routes_complete:
            return "configured"
        if config.ai_providers or config.tenants or config.product_routes or config.highq_connections:
            return "configuration_in_progress"
        return "configuration_required"

    @staticmethod
    def _projection(record: Mapping[str, Any], *, active: bool) -> dict[str, Any]:
        config = AppConfig.from_dict(record["configuration"])
        context = dict(record.get("context") or {})
        kind = str(record["workspace_kind"])
        client_skill = kind == "firm_engagement"
        routes = [item.to_dict() for item in config.product_routes.values()]
        enabled = list(config.profile.enabled_products)
        unresolved = [item.value for item in enabled if item not in config.product_routes]
        connected_test_keys = {
            item.key for item in config.connection_tests.values() if item.connected
        }
        selected_providers = [
            item for item in config.ai_providers.values() if item.enabled and item.is_default
        ] or [item for item in config.ai_providers.values() if item.enabled]
        routed_tenant_ids = {
            config.product_routes[product].tenant_id
            for product in enabled
            if product in config.product_routes
        }
        required_test_keys = {
            *(f"ai_provider:{item.id}" for item in selected_providers),
            *(f"onesource_tenant:{item}" for item in routed_tenant_ids),
        }
        setup_stages = {
            "organisationContext": bool(context.get("organisation")),
            "taxFunctionContext": (
                bool(context.get("taxFunction"))
                if kind == "corporate_tax_function"
                else True
            ),
            "productScope": bool(enabled),
            "intelligenceConfigured": bool(config.ai_providers),
            "onesourceTenantsConfigured": bool(config.tenants),
            "productRoutesComplete": bool(enabled) and not unresolved,
            "connectionEvidencePresent": bool(required_test_keys)
            and required_test_keys.issubset(connected_test_keys),
        }
        setup_complete = all(setup_stages.values())
        next_setup_step = next(
            (
                key
                for key, complete in setup_stages.items()
                if not complete
            ),
            "review_configuration",
        )
        return {
            "workspaceId": record["workspace_id"],
            "workspaceKind": kind,
            "displayName": record["display_name"],
            "owningOrganisation": record["owning_organisation"],
            "configurationId": record["configuration_id"],
            "configurationVersion": int(record["configuration_version"]),
            "primaryContextId": record["primary_context_id"],
            "status": record["status"],
            "createdAt": record["created_at"],
            "active": active,
            "context": context,
            "configuration": {
                "intelligenceProviderCount": len(config.ai_providers),
                "onesourceTenantCount": len(config.tenants),
                "highqConnectionCount": len(config.highq_connections),
                "productRouteCount": len(config.product_routes),
                "enabledProducts": [item.value for item in config.profile.enabled_products],
                "favoriteSkillIds": list(config.profile.favorite_skill_ids),
                "productRoutes": routes,
                "unresolvedProducts": unresolved,
                "clientManagerDetectionIsPerRoute": True,
            },
            "workspaceSetup": {
                "id": "workspace.setup@0.1.0",
                "implemented": True,
                "setupOnly": True,
                "state": "complete" if setup_complete else "in_progress",
                "nextStep": next_setup_step,
                "stages": setup_stages,
                "clientContextRequired": False,
                "externalWritesEnabled": False,
                "businessSkillImplemented": client_skill,
                "message": (
                    "Corporate setup establishes organisation, tax-function, systems and product routes. Entity, process and data discovery remain future business-skill work."
                    if kind == "corporate_tax_function"
                    else "Firm setup establishes the firm's connections and explicit product routes. Client context is selected later from HighQ inside client onboarding."
                ),
            },
            "skills": [
                {
                    "id": "client.onboarding@1.2.0",
                    "label": "Client onboarding",
                    "declared": True,
                    "implemented": True,
                    "compatible": client_skill,
                    "available": client_skill,
                    "blocker": None if client_skill else "unsupported_workspace_kind",
                }
            ] if client_skill else [],
            "skillMaturity": {
                "corporateSkillsImplemented": False if kind == "corporate_tax_function" else None,
                "message": (
                    "Corporate workspace configuration is supported; corporate business skills are not implemented yet."
                    if kind == "corporate_tax_function"
                    else "Client onboarding is available in a firm environment; the selected HighQ client is not the workspace."
                ),
            },
            "selectionGrantsAuthority": False,
        }


class _ScopedSecretSink:
    def __init__(self, sink: Any, workspace_id: str) -> None:
        self.sink = sink
        self.workspace_id = workspace_id

    def store(self, *, target_type: str, target_id: str, secret: str):
        prefix = self.workspace_id.split(":", 1)[-1]
        scoped = f"{prefix}.{target_id}"
        if len(scoped) > 64:
            digest = hashlib.sha256(scoped.encode("utf-8")).hexdigest()[:12]
            scoped = f"{prefix[:16]}.{target_id[:34]}.{digest}"
        return self.sink.store(target_type=target_type, target_id=scoped, secret=secret)


class WorkspaceScopedSettingsTransport:
    """Route operational settings to the authenticated subject's active workspace."""

    def __init__(self, platform: SettingsTransport, workspaces: WorkspaceService) -> None:
        self.platform = platform
        self.workspaces = workspaces
        self.authorizer = platform.authorizer
        self.service = platform.service
        self.secret_sink = platform.secret_sink
        self._delegates: dict[str, SettingsTransport] = {}

    @staticmethod
    def contract() -> dict[str, Any]:
        result = SettingsTransport.contract()
        result["workspace_scoped_operational_configuration"] = True
        return result

    @staticmethod
    def operations():
        return SettingsTransport.operations()

    @staticmethod
    def operation(name: str):
        return SettingsTransport.operation(name)

    def dispatch(
        self,
        operation: str,
        *,
        principal: Any,
        payload: Mapping[str, Any] | None = None,
    ) -> Any:
        if operation in _PLATFORM_OPERATIONS:
            return self.platform.dispatch(operation, principal=principal, payload=payload)
        active = self.workspaces.active_id(principal.subject)
        if operation == "profile.update":
            body = dict(payload or {})
            if active is None:
                return self.platform.dispatch(operation, principal=principal, payload=body)
            if "commander_name" in body:
                platform_result = self.platform.dispatch(
                    operation,
                    principal=principal,
                    payload={"commander_name": body["commander_name"]},
                )
            else:
                platform_result = self.platform.dispatch(
                    "summary", principal=principal, payload={}
                ).get("profile", {})
            workspace_fields = {
                key: body[key]
                for key in ("enabled_products", "favorite_skill_ids")
                if key in body
            }
            if workspace_fields:
                workspace_result = self._delegate(active).dispatch(
                    operation,
                    principal=principal,
                    payload=workspace_fields,
                )
            else:
                workspace_result = self._delegate(active).dispatch(
                    "summary", principal=principal, payload={}
                ).get("profile", {})
            return {
                **workspace_result,
                "commander_name": platform_result.get("commander_name"),
            }
        if operation == "summary":
            if active is None:
                return self.platform.dispatch(operation, principal=principal, payload=payload)
            summary = dict(self._delegate(active).dispatch(operation, principal=principal, payload=payload))
            platform_summary = self.platform.dispatch("summary", principal=principal, payload={})
            workspace_profile = dict(summary.get("profile") or {})
            workspace_profile["commander_name"] = (
                platform_summary.get("profile") or {}
            ).get("commander_name")
            summary["profile"] = workspace_profile
            summary["workspace_id"] = active
            summary["workspace_configuration_version"] = self.workspaces.configuration_version(active)
            return summary
        if active is None:
            raise WorkspaceError("active_workspace_required")
        return self._delegate(active).dispatch(operation, principal=principal, payload=payload)

    def _delegate(self, workspace_id: str) -> SettingsTransport:
        existing = self._delegates.get(workspace_id)
        if existing is not None:
            return existing
        base = self.platform.service
        service = SettingsService(
            self.workspaces.configuration_store(workspace_id),
            base.secrets,
            provider_testers=base.provider_testers,
            highq_tester=base.highq_tester,
            onesource_tester=base.onesource_tester,
            clock=base.clock,
        )
        sink = (
            _ScopedSecretSink(self.platform.secret_sink, workspace_id)
            if self.platform.secret_sink is not None
            else None
        )
        result = SettingsTransport(service, self.authorizer, secret_sink=sink)
        self._delegates[workspace_id] = result
        return result
