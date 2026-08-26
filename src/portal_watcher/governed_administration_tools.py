"""Governed, approval-bound ONESOURCE Administration tools.

The canonical tool library remains the discovery surface.  This module binds only
two reversible Access Control mutations to the existing governed human
client-visibility coordinator:

* PATCH /users/{id}/clients
* PATCH /groups/{id}/clients

Every change performs a pre-read, requires a single-use exact-scope approval, and
must pass the canonical assigned-clients readback.  No generic write executor is
introduced.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import re
import secrets
import time
from typing import Any, Callable, Mapping, Sequence

from .activity_ledger import sanitize
from .administration_access_live import (
    ACCESS_CONTROL_BASE,
    ACCESS_CONTROL_SCOPE,
    ORGANIZATIONS_BASE,
    ORGANIZATIONS_SCOPE,
    AdministrationAccessHttpTransport,
    UrllibAdministrationAccessHttpTransport,
)
from .client_visibility import (
    HUMAN_MANAGE_PERMISSION,
    HUMAN_READ_PERMISSION,
    MACHINE_ACCESS_MANAGE_PERMISSION,
    MACHINE_ACCESS_READ_PERMISSION,
    MACHINE_ADMIN_READ_PERMISSION,
    ClientVisibilityApproval,
    ClientVisibilityError,
    ClientVisibilityRoute,
    GovernedClientVisibilityAdministration,
)
from .configuration import (
    FeatureReadinessStatus,
    OneSourceTenant,
    ProductFamily,
    TenantCapabilityAvailability,
)
from .onesource_credentials import OneSourceCredentialError, resolve_gxj_environment
from .onesource_live import OneSourceClient, load_env_file
from .website_security import AuthenticatedPrincipal
from .workspace_service import WorkspaceService


GOVERNED_ADMINISTRATION_TOOL_CONTRACT = "agent_josh_governed_administration_tool_v1"
GOVERNED_ADMINISTRATION_HTTP_CONTRACT = "agent_josh_governed_tool_http_v1"
GOVERNED_ADMINISTRATION_RUNTIME_ID = "onesource.administration.client_visibility.v1"
MAX_OPTIONS = 50
MAX_QUERY = 200
_TOKEN_CACHE_SECONDS = 20 * 60
_SCOPE = re.compile(r"urn:tr:onesource:auth:api:[a-z0-9.-]+")
_SENSITIVE_KEY = re.compile(
    r"(?:authorization|token|secret|password|credential|api[-_]?key)", re.I
)
_IDENTIFIER = re.compile(r"[^/?#\x00-\x1f\x7f]{1,255}")


class GovernedAdministrationToolError(RuntimeError):
    """Stable, secret-safe failure at the governed tool boundary."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class _ToolBinding:
    path: str
    subject_kind: str
    path_parameter: str


_BINDINGS: dict[str, _ToolBinding] = {
    "/users/{id}/clients": _ToolBinding(
        "/users/{id}/clients", "user", "id"
    ),
    "/groups/{id}/clients": _ToolBinding(
        "/groups/{id}/clients", "group", "id"
    ),
}


@dataclass(frozen=True)
class _RuntimePlan:
    plan_id: str
    principal_subject: str
    workspace_id: str
    capability_id: str
    scope_digest: str


@dataclass(frozen=True)
class _CachedToken:
    value: str
    usable_until: float


class EnvironmentOneSourceTokenProvider:
    """Resolve GXJ credentials from environment/DPAPI and issue scoped tokens.

    The configured workspace still owns the selected tenant and region.  The
    encrypted registration supplies only the machine-app client ID and secret.
    """

    def __init__(
        self,
        *,
        repository_root: Path,
        environ: Mapping[str, str] | None = None,
        env_file: Path | None = None,
        environment_resolver: Callable[[Mapping[str, str]], Mapping[str, str]] = resolve_gxj_environment,
        client_factory: Callable[..., OneSourceClient] = OneSourceClient,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.repository_root = repository_root.resolve()
        self.environ = os.environ if environ is None else environ
        self.env_file = env_file or self.repository_root / ".env.gxj.local"
        self.environment_resolver = environment_resolver
        self.client_factory = client_factory
        self.clock = clock
        self._cache: dict[tuple[str, ...], _CachedToken] = {}

    def configured(self, *, tenant: OneSourceTenant) -> bool:
        try:
            environment = self._environment()
        except OneSourceCredentialError:
            return False
        expected_tenant = str(
            environment.get("PTA_GXJ_TENANT_ID") or "gxj"
        ).strip().lower()
        region = str(environment.get("PTA_GXJ_REGION") or "EMEA").strip().upper()
        return bool(
            tenant.id.lower() == expected_tenant
            and str(tenant.region).upper() == region
            and str(environment.get("PTA_GXJ_CLIENT_ID") or "").strip()
            and str(environment.get("PTA_GXJ_CLIENT_SECRET") or "").strip()
        )

    def access_token(
        self, *, tenant: OneSourceTenant, scopes: Sequence[str]
    ) -> str:
        normalized = tuple(dict.fromkeys(str(item).strip() for item in scopes))
        if (
            not normalized
            or len(normalized) != len(tuple(scopes))
            or any(not _SCOPE.fullmatch(item) for item in normalized)
        ):
            raise GovernedAdministrationToolError(
                "onesource_oauth_scopes_invalid"
            )
        if not self.configured(tenant=tenant):
            raise GovernedAdministrationToolError(
                "onesource_client_credentials_not_available"
            )
        now = self.clock()
        cached = self._cache.get(normalized)
        if cached is not None and now < cached.usable_until:
            return cached.value

        environment = self._environment()
        client = self.client_factory(
            client_id=str(environment.get("PTA_GXJ_CLIENT_ID") or ""),
            client_secret=str(
                environment.get("PTA_GXJ_CLIENT_SECRET") or ""
            ),
            region=str(environment.get("PTA_GXJ_REGION") or "EMEA"),
            timeout=30.0,
        )
        response = client.authenticate(normalized)
        token = str(client.access_token or "").strip()
        if (
            response.status is None
            or not 200 <= response.status < 300
            or not token
            or len(token.encode("utf-8")) > 16_384
        ):
            raise GovernedAdministrationToolError(
                "onesource_oauth_authentication_failed"
            )
        self._cache[normalized] = _CachedToken(
            token, now + _TOKEN_CACHE_SECONDS
        )
        return token

    def clear_cache(self) -> None:
        self._cache.clear()

    def _environment(self) -> dict[str, str]:
        environment = load_env_file(self.env_file, self.environ)
        return dict(self.environment_resolver(environment))


class LiveAdministrationDirectory:
    """Read live ONESOURCE clients for tool option selection."""

    def __init__(
        self,
        *,
        workspaces: WorkspaceService,
        token_provider: EnvironmentOneSourceTokenProvider,
        transport: AdministrationAccessHttpTransport | None = None,
    ) -> None:
        self.workspaces = workspaces
        self.token_provider = token_provider
        self.transport = transport or UrllibAdministrationAccessHttpTransport()

    def search_clients(
        self,
        *,
        route: ClientVisibilityRoute,
        query: str = "",
        limit: int = MAX_OPTIONS,
    ) -> list[dict[str, Any]]:
        tenant = self._tenant(route)
        token = self.token_provider.access_token(
            tenant=tenant, scopes=(ORGANIZATIONS_SCOPE,)
        )
        bounded_limit = min(max(int(limit), 1), MAX_OPTIONS)
        parameters: dict[str, Any] = {
            "offset": 0,
            "limit": bounded_limit,
            "sortBy": "name asc",
        }
        cleaned = " ".join(str(query or "").split()).strip()
        if cleaned:
            if len(cleaned) > MAX_QUERY:
                raise GovernedAdministrationToolError(
                    "governed_tool_query_too_long"
                )
            parameters["name"] = cleaned
        response = self.transport.request(
            method="GET",
            url=tenant.api_base_url.rstrip("/")
            + ORGANIZATIONS_BASE
            + "/clients",
            token=token,
            query=parameters,
        )
        if response.status != 200:
            raise GovernedAdministrationToolError(
                f"onesource_client_search_http_{response.status}"
            )
        rows = _collection_rows(response.body)
        return _safe_option_rows(rows, bounded_limit)

    def _tenant(self, route: ClientVisibilityRoute) -> OneSourceTenant:
        config = self.workspaces.configuration(route.workspace_id)
        tenant = config.tenants.get(route.tenant_id)
        if (
            tenant is None
            or tenant.id != route.tenant_id
            or str(tenant.region) != route.region
        ):
            raise GovernedAdministrationToolError(
                "administration_access_route_tenant_mismatch"
            )
        return tenant


class LiveAdministrationAccessReadiness:
    """Prove both Administration read surfaces with bounded live probes."""

    def __init__(
        self,
        *,
        workspaces: WorkspaceService,
        token_provider: EnvironmentOneSourceTokenProvider,
        transport: AdministrationAccessHttpTransport | None = None,
    ) -> None:
        self.workspaces = workspaces
        self.token_provider = token_provider
        self.transport = transport or UrllibAdministrationAccessHttpTransport()
        self._cache: dict[tuple[str | None, str, tuple[str, ...]], dict[str, Any]] = {}

    def snapshot(
        self,
        *,
        workspace_id: str | None,
        tenant_id: str,
        product: ProductFamily,
        required_scopes: Sequence[str],
        refresh: bool = False,
    ) -> Mapping[str, Any]:
        scopes = tuple(dict.fromkeys(str(item) for item in required_scopes))
        key = (workspace_id, tenant_id, scopes)
        if not refresh and key in self._cache:
            return dict(self._cache[key])
        if (
            workspace_id is None
            or product is not ProductFamily.PLATFORM
            or set(scopes) != {ORGANIZATIONS_SCOPE, ACCESS_CONTROL_SCOPE}
        ):
            return self._failed(
                tenant_id, product, "administration_readiness_scope_unsupported"
            )
        try:
            config = self.workspaces.configuration(workspace_id)
            tenant = config.tenants[tenant_id]
            organizations_token = self.token_provider.access_token(
                tenant=tenant, scopes=(ORGANIZATIONS_SCOPE,)
            )
            access_token = self.token_provider.access_token(
                tenant=tenant, scopes=(ACCESS_CONTROL_SCOPE,)
            )
            organizations = self.transport.request(
                method="GET",
                url=tenant.api_base_url.rstrip("/")
                + ORGANIZATIONS_BASE
                + "/clients",
                token=organizations_token,
                query={"offset": 0, "limit": 1},
            )
            access = self.transport.request(
                method="GET",
                url=tenant.api_base_url.rstrip("/")
                + ACCESS_CONTROL_BASE
                + "/products",
                token=access_token,
                query={"offset": 0, "limit": 1},
            )
            succeeded = organizations.status == 200 and access.status == 200
        except Exception:
            succeeded = False
        if succeeded:
            result = {
                "schema_version": 1,
                "status": "succeeded",
                "live": True,
                "tenant_id": tenant_id,
                "product": product.value,
                "entitlement": TenantCapabilityAvailability.CONFIRMED_AVAILABLE.value,
                "confirmed_scopes": list(scopes),
                "feature_readiness": FeatureReadinessStatus.CONFIRMED_READY.value,
                "observed_at": datetime.now(UTC)
                .isoformat()
                .replace("+00:00", "Z"),
                "evidence_id": "onesource-readiness:administration-access",
                "capability_id": "onesource.administration.access.read_probe",
                "read_only": True,
                "bounded": True,
                "credentials_or_tokens_returned": False,
                "blocker": None,
            }
        else:
            result = self._failed(
                tenant_id, product, "administration_live_read_probe_failed"
            )
        self._cache[key] = result
        return dict(result)

    @staticmethod
    def _failed(
        tenant_id: str, product: ProductFamily, blocker: str
    ) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "status": "failed",
            "live": False,
            "tenant_id": tenant_id,
            "product": product.value,
            "entitlement": TenantCapabilityAvailability.UNKNOWN.value,
            "confirmed_scopes": [],
            "feature_readiness": FeatureReadinessStatus.UNKNOWN.value,
            "observed_at": None,
            "evidence_id": None,
            "capability_id": None,
            "read_only": True,
            "bounded": True,
            "credentials_or_tokens_returned": False,
            "blocker": blocker,
        }


class GovernedAdministrationToolRuntime:
    """Bind exact Access Control tool cards to the existing governed coordinator."""

    def __init__(
        self,
        *,
        coordinator: GovernedClientVisibilityAdministration,
        route_for: Callable[[AuthenticatedPrincipal], ClientVisibilityRoute],
        client_directory: LiveAdministrationDirectory | None = None,
        runtime_kind: str = "live_test",
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.coordinator = coordinator
        self.route_for = route_for
        self.client_directory = client_directory
        self.runtime_kind = str(runtime_kind)
        self.clock = clock or (lambda: datetime.now(UTC))
        self._plans: dict[str, _RuntimePlan] = {}
        self._used_plans: set[str] = set()

    @staticmethod
    def supports(tool: Mapping[str, Any]) -> bool:
        binding = _binding(tool)
        return binding is not None

    def catalogue_projection(
        self, projection: Mapping[str, Any]
    ) -> dict[str, Any]:
        result = deepcopy(dict(projection))
        tools = result.get("tools")
        if not isinstance(tools, Mapping):
            return result
        supported = 0
        per_product: dict[str, int] = {}
        for item in tools.get("items") or ():
            if not isinstance(item, dict) or not self.supports(item):
                continue
            supported += 1
            product = str(item.get("product") or item.get("application") or "")
            per_product[product] = per_product.get(product, 0) + 1
            item["catalogueExecutionPosture"] = deepcopy(
                item.get("executionPosture") or {}
            )
            item["governedExecution"] = {
                "contract": GOVERNED_ADMINISTRATION_TOOL_CONTRACT,
                "runtimeId": GOVERNED_ADMINISTRATION_RUNTIME_ID,
                "adapterInstalled": True,
                "directWriteExecutionAllowed": False,
                "planAvailable": True,
                "exactScopeApprovalRequired": True,
                "positiveReadbackRequired": True,
                "runtimeKind": self.runtime_kind,
                "truthBasis": "registered_governed_coordinator",
            }
            item["status"] = "manual"
            item["runnable"] = False
            item["blockers"] = [
                "exact_scope_context_and_approval_required"
            ]
        for item in tools.get("products") or ():
            if isinstance(item, dict):
                item["governedWriteCount"] = per_product.get(
                    str(item.get("product") or ""), 0
                )
        summary = tools.get("summary")
        if isinstance(summary, dict):
            summary["governedWriteCount"] = supported
            summary["governedWriteRuntime"] = (
                GOVERNED_ADMINISTRATION_TOOL_CONTRACT
            )
        return result

    def resolve(
        self,
        *,
        principal: AuthenticatedPrincipal,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        binding = _require_binding(tool)
        route = self._route(principal, workspace)
        normalized, missing = _normalized_context(binding, context or {})
        blockers, readiness = self._readiness(principal, route)
        state = (
            "needs_setup"
            if blockers
            else "needs_context"
            if missing
            else "ready_to_plan"
        )
        return {
            "contract": GOVERNED_ADMINISTRATION_TOOL_CONTRACT,
            "runtimeId": GOVERNED_ADMINISTRATION_RUNTIME_ID,
            "runtimeKind": self.runtime_kind,
            "state": state,
            "canPlan": state == "ready_to_plan",
            "canExecuteDirectly": False,
            "blockers": blockers
            if blockers
            else (["required_context_missing"] if missing else []),
            "missingContext": missing,
            "resolvedContext": normalized,
            "contextSchema": {
                "subjectKind": binding.subject_kind,
                "fields": [
                    {
                        "name": "subject_id",
                        "label": (
                            "ONESOURCE user ID"
                            if binding.subject_kind == "user"
                            else "ONESOURCE group ID"
                        ),
                        "required": True,
                        "optionsEndpoint": "subject",
                    },
                    {
                        "name": "client_id",
                        "label": "ONESOURCE client ID",
                        "required": True,
                        "optionsEndpoint": "clients",
                    },
                    {
                        "name": "operation",
                        "label": "Change",
                        "required": True,
                        "options": ["add", "remove"],
                    },
                ],
            },
            "readiness": readiness,
            "approval": {
                "required": True,
                "kind": "exact_scope_single_use",
                "approvalIsPermission": False,
            },
            "verification": {
                "required": True,
                "strategy": "canonical_assigned_clients_positive_readback",
                "successNeverInferredFromHttpAlone": True,
            },
            "canonicalTool": _canonical_tool(tool),
            "message": (
                "Choose the exact existing ONESOURCE subject, client and add/remove action."
                if state == "needs_context"
                else "The connection or permission prerequisite shown below is not ready."
                if state == "needs_setup"
                else "The exact reversible change is ready to pre-read and prepare for approval."
            ),
        }

    def options(
        self,
        *,
        principal: AuthenticatedPrincipal,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        kind: str,
        query: str = "",
        limit: int = 25,
    ) -> dict[str, Any]:
        binding = _require_binding(tool)
        route = self._route(principal, workspace)
        blockers, readiness = self._readiness(
            principal, route, read_only=True
        )
        if blockers:
            raise GovernedAdministrationToolError(blockers[0])
        cleaned = " ".join(str(query or "").split()).strip()
        if len(cleaned) > MAX_QUERY:
            raise GovernedAdministrationToolError(
                "governed_tool_query_too_long"
            )
        bounded_limit = min(max(int(limit), 1), MAX_OPTIONS)
        if kind == "subject":
            if binding.subject_kind == "user":
                result = self.coordinator.search_users(
                    principal,
                    route=route,
                    query=cleaned,
                    limit=bounded_limit,
                )
            else:
                result = self.coordinator.search_groups(
                    principal,
                    route=route,
                    query=cleaned,
                    limit=bounded_limit,
                )
            items = _safe_option_rows(
                [
                    item
                    for item in result.get("items") or ()
                    if isinstance(item, Mapping)
                ],
                bounded_limit,
            )
        elif kind == "clients":
            if self.client_directory is None:
                raise GovernedAdministrationToolError(
                    "onesource_client_directory_not_configured"
                )
            items = self.client_directory.search_clients(
                route=route, query=cleaned, limit=bounded_limit
            )
        else:
            raise GovernedAdministrationToolError(
                "governed_tool_option_kind_invalid"
            )
        return {
            "contract": GOVERNED_ADMINISTRATION_TOOL_CONTRACT,
            "state": "options_loaded",
            "kind": kind,
            "subjectKind": binding.subject_kind,
            "items": items[:bounded_limit],
            "count": min(len(items), bounded_limit),
            "readOnly": True,
            "writesAttempted": 0,
            "readiness": readiness,
        }

    def plan(
        self,
        *,
        principal: AuthenticatedPrincipal,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> dict[str, Any]:
        resolved = self.resolve(
            principal=principal,
            workspace=workspace,
            tool=tool,
            context=context,
        )
        if not resolved["canPlan"]:
            blocker = (
                resolved["blockers"][0]
                if resolved["blockers"]
                else "governed_tool_not_ready_to_plan"
            )
            raise GovernedAdministrationToolError(blocker)
        values = resolved["resolvedContext"]
        route = self._route(principal, workspace)
        try:
            result = dict(
                self.coordinator.plan_change(
                    principal,
                    route=route,
                    subject_kind=values["subject_kind"],
                    subject_id=values["subject_id"],
                    client_id=values["client_id"],
                    operation=values["operation"],
                )
            )
        except PermissionError:
            raise
        except ClientVisibilityError as error:
            raise GovernedAdministrationToolError(
                "governed_client_visibility_plan_failed"
            ) from error
        state = str(result.get("state") or "blocked")
        if state == "awaiting_exact_scope_approval":
            plan_id = str(result.get("planId") or "")
            scope_digest = str(result.get("scopeDigest") or "")
            if not plan_id or not re.fullmatch(r"[0-9a-f]{64}", scope_digest):
                raise GovernedAdministrationToolError(
                    "governed_tool_plan_contract_mismatch"
                )
            self._plans[plan_id] = _RuntimePlan(
                plan_id=plan_id,
                principal_subject=principal.subject,
                workspace_id=route.workspace_id,
                capability_id=str(tool.get("id") or ""),
                scope_digest=scope_digest,
            )
        result.update(
            {
                "contract": GOVERNED_ADMINISTRATION_TOOL_CONTRACT,
                "runtimeId": GOVERNED_ADMINISTRATION_RUNTIME_ID,
                "runtimeKind": self.runtime_kind,
                "canonicalTool": _canonical_tool(tool),
                "liveExternalChange": state
                == "awaiting_exact_scope_approval",
                "directWriteExecutionAllowed": False,
            }
        )
        return sanitize(result)

    def approve_and_execute(
        self,
        *,
        principal: AuthenticatedPrincipal,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        plan_id: str,
        scope_digest: str,
        decision: str,
    ) -> dict[str, Any]:
        _require_binding(tool)
        if decision != "approve":
            raise GovernedAdministrationToolError(
                "governed_tool_approval_declined"
            )
        route = self._route(principal, workspace)
        record = self._plans.get(plan_id)
        if (
            record is None
            or plan_id in self._used_plans
            or record.principal_subject != principal.subject
            or record.workspace_id != route.workspace_id
            or record.capability_id != str(tool.get("id") or "")
            or record.scope_digest != scope_digest
        ):
            raise GovernedAdministrationToolError(
                "governed_tool_approval_scope_mismatch"
            )
        approval = ClientVisibilityApproval(
            grant_id="governed-tool:" + secrets.token_urlsafe(18),
            scope_digest=scope_digest,
            principal_subject=principal.subject,
            expires_at=self.clock() + timedelta(minutes=5),
        )
        try:
            result = dict(
                self.coordinator.execute_change(
                    principal,
                    plan_id=plan_id,
                    approval=approval,
                )
            )
        except PermissionError:
            raise
        except ClientVisibilityError as error:
            raise GovernedAdministrationToolError(
                "governed_client_visibility_execution_failed"
            ) from error
        self._used_plans.add(plan_id)
        result.update(
            {
                "contract": GOVERNED_ADMINISTRATION_TOOL_CONTRACT,
                "runtimeId": GOVERNED_ADMINISTRATION_RUNTIME_ID,
                "runtimeKind": self.runtime_kind,
                "canonicalTool": _canonical_tool(tool),
                "approval": {
                    "decision": "approve",
                    "singleUse": True,
                    "scopeDigest": scope_digest,
                    "personaOrCommanderAuthorityUsed": False,
                },
                "success": (
                    result.get("state")
                    in {"verified", "verified_no_change"}
                    and bool(
                        (result.get("evidence") or {}).get(
                            "readbackVerified"
                        )
                    )
                ),
            }
        )
        return sanitize(result)

    def _route(
        self,
        principal: AuthenticatedPrincipal,
        workspace: Mapping[str, Any] | None,
    ) -> ClientVisibilityRoute:
        try:
            route = self.route_for(principal)
        except Exception as error:
            raise GovernedAdministrationToolError(
                "governed_administration_route_unavailable"
            ) from error
        if (
            not isinstance(route, ClientVisibilityRoute)
            or workspace is None
            or str(workspace.get("workspaceId") or "") != route.workspace_id
        ):
            raise GovernedAdministrationToolError(
                "governed_administration_workspace_route_mismatch"
            )
        return route

    def _readiness(
        self,
        principal: AuthenticatedPrincipal,
        route: ClientVisibilityRoute,
        *,
        read_only: bool = False,
    ) -> tuple[list[str], dict[str, Any]]:
        snapshot = self.coordinator.authorizer.permission_snapshot(principal)
        if snapshot is None:
            return ["permission_provider_unavailable"], {}
        machine = {
            permission
            for values in snapshot.machine_permissions.values()
            for permission in values
        }
        human_permission = (
            HUMAN_READ_PERMISSION if read_only else HUMAN_MANAGE_PERMISSION
        )
        required_machine = {
            MACHINE_ADMIN_READ_PERMISSION,
            MACHINE_ACCESS_READ_PERMISSION,
        }
        if not read_only:
            required_machine.add(MACHINE_ACCESS_MANAGE_PERMISSION)
        permission_state = {
            "humanPermissionReady": human_permission
            in snapshot.human_permissions,
            "machinePermissionsReady": required_machine.issubset(machine),
            "humanAndMachinePermissionsSeparate": True,
        }
        capability = self.coordinator.capability
        if capability is None:
            return [
                "canonical_client_visibility_adapter_not_configured"
            ], permission_state
        try:
            raw = dict(capability.readiness(route=route))
        except Exception:
            raw = {}
        required = {
            "configured": bool(raw.get("configured")),
            "workspaceRouteResolved": bool(
                raw.get("workspaceRouteResolved")
            ),
            "workspaceKindReady": bool(raw.get("workspaceKindReady")),
            "correctTenantReady": bool(raw.get("correctTenantReady")),
            "tenantRouteReady": bool(raw.get("tenantRouteReady")),
            "entitlementReady": bool(raw.get("entitlementReady")),
            "accessControlScopeReady": bool(
                raw.get("accessControlScopeReady")
            ),
            "featureReady": bool(raw.get("featureReady")),
            "machineReadPermissionReady": bool(
                raw.get("machineReadPermissionReady", True)
            ),
        }
        if not read_only:
            required["machineManagePermissionReady"] = bool(
                raw.get("machineManagePermissionReady", True)
            )
            required["writesEnabledByAdapterPolicy"] = bool(
                raw.get("writesEnabledByAdapterPolicy")
            )
        blockers = [
            key for key, value in {**permission_state, **required}.items()
            if key != "humanAndMachinePermissionsSeparate" and not value
        ]
        return blockers, {
            **permission_state,
            **required,
            "writesEnabledByAdapterPolicy": bool(
                raw.get("writesEnabledByAdapterPolicy")
            ),
            "scopeIsNotEntitlement": True,
        }


class GovernedToolHttpMiddleware:
    """Expose governed plan/approval endpoints without changing WebsiteHost."""

    _PREFIX = "/api/tools/governed/"

    def __init__(
        self,
        inner: Any,
        *,
        host: Any,
        runtime: GovernedAdministrationToolRuntime,
        web_root: Path,
    ) -> None:
        self.inner = inner
        self.host = host
        self.runtime = runtime
        self.web_root = web_root.resolve()

    def __call__(self, environ: Mapping[str, Any], start_response):
        method = str(environ.get("REQUEST_METHOD") or "GET").upper()
        path = str(environ.get("PATH_INFO") or "/")
        if path == "/governed-tools.js" and method in {"GET", "HEAD"}:
            return self._javascript(start_response, head=method == "HEAD")
        if not path.startswith(self._PREFIX):
            return self.inner(environ, start_response)
        if method != "POST":
            return self.host._error(
                start_response, "405 Method Not Allowed", "method_not_allowed"
            )
        session = self.host._session(environ)
        if session is None:
            return self.host._error(
                start_response, "401 Unauthorized", "authentication_required"
            )
        gate = self.host._validate_browser_post(
            environ, session, csrf_required=True
        )
        if gate is not None:
            status, code = gate
            return self.host._error(start_response, status, code)
        principal = session.principal
        workspace = self.host.workspaces.active(principal.subject)
        if workspace is None:
            return self.host._error(
                start_response, "409 Conflict", "active_workspace_required"
            )
        action = path.removeprefix(self._PREFIX)
        try:
            payload = self.host._request_payload(environ)
            capability_id = str(payload.get("capabilityId") or "")
            tool = self._tool(capability_id)
            if action == "resolve":
                if set(payload) - {"capabilityId", "context"}:
                    raise GovernedAdministrationToolError(
                        "invalid_governed_tool_request"
                    )
                result = self.runtime.resolve(
                    principal=principal,
                    workspace=workspace,
                    tool=tool,
                    context=(
                        payload.get("context")
                        if isinstance(payload.get("context"), Mapping)
                        else {}
                    ),
                )
                event_type = "tool.governed.context.resolved"
            elif action == "options":
                if set(payload) - {
                    "capabilityId",
                    "kind",
                    "query",
                    "limit",
                }:
                    raise GovernedAdministrationToolError(
                        "invalid_governed_tool_request"
                    )
                result = self.runtime.options(
                    principal=principal,
                    workspace=workspace,
                    tool=tool,
                    kind=str(payload.get("kind") or ""),
                    query=str(payload.get("query") or ""),
                    limit=int(payload.get("limit") or 25),
                )
                event_type = "tool.governed.options.loaded"
            elif action == "plan":
                if set(payload) != {"capabilityId", "context"} or not isinstance(
                    payload.get("context"), Mapping
                ):
                    raise GovernedAdministrationToolError(
                        "invalid_governed_tool_request"
                    )
                result = self.runtime.plan(
                    principal=principal,
                    workspace=workspace,
                    tool=tool,
                    context=dict(payload["context"]),
                )
                event_type = "tool.governed.plan.prepared"
            elif action == "approve":
                if set(payload) != {
                    "capabilityId",
                    "planId",
                    "scopeDigest",
                    "decision",
                }:
                    raise GovernedAdministrationToolError(
                        "invalid_governed_tool_request"
                    )
                result = self.runtime.approve_and_execute(
                    principal=principal,
                    workspace=workspace,
                    tool=tool,
                    plan_id=str(payload.get("planId") or ""),
                    scope_digest=str(payload.get("scopeDigest") or ""),
                    decision=str(payload.get("decision") or ""),
                )
                event_type = "tool.governed.executed"
            else:
                return self.host._error(
                    start_response, "404 Not Found", "not_found"
                )
            event = self._record_activity(
                principal=principal,
                workspace=workspace,
                tool=tool,
                result=result,
                event_type=event_type,
            )
            if event:
                result["activityId"] = event.get("id")
            return self.host._json(start_response, "200 OK", result)
        except PermissionError:
            return self.host._error(
                start_response, "403 Forbidden", "authorization_required"
            )
        except GovernedAdministrationToolError as error:
            status = (
                "400 Bad Request"
                if error.code
                in {
                    "invalid_governed_tool_request",
                    "governed_tool_option_kind_invalid",
                    "governed_tool_query_too_long",
                }
                else "409 Conflict"
            )
            return self.host._error(start_response, status, error.code)
        except (TypeError, ValueError, UnicodeError, json.JSONDecodeError):
            return self.host._error(
                start_response,
                "400 Bad Request",
                "invalid_governed_tool_request",
            )
        except Exception:
            return self.host._error(
                start_response,
                "502 Bad Gateway",
                "governed_tool_runtime_failed",
            )

    def _tool(self, capability_id: str) -> dict[str, Any]:
        try:
            library = self.host.product_library.projection()
            tool = next(
                item
                for item in library["tools"]["items"]
                if item.get("id") == capability_id
            )
        except (StopIteration, KeyError, TypeError):
            raise GovernedAdministrationToolError(
                "governed_tool_not_found"
            ) from None
        if not self.runtime.supports(tool):
            raise GovernedAdministrationToolError(
                "governed_tool_binding_not_registered"
            )
        return dict(tool)

    def _record_activity(
        self,
        *,
        principal: AuthenticatedPrincipal,
        workspace: Mapping[str, Any],
        tool: Mapping[str, Any],
        result: Mapping[str, Any],
        event_type: str,
    ) -> Mapping[str, Any] | None:
        recorder = getattr(self.host, "_record_activity", None)
        if not callable(recorder):
            return None
        evidence = result.get("evidence") or {}
        writes = int(evidence.get("externalWritesPerformed") or 0)
        attempted = event_type == "tool.governed.executed" and writes > 0
        return recorder(
            principal=principal,
            event_type=event_type,
            workspace=workspace,
            target={
                "type": "tool",
                "id": tool.get("id"),
                "label": tool.get("label"),
            },
            outcome=str(result.get("state") or "completed"),
            context={
                "subject": result.get("subject"),
                "clientId": result.get("clientId"),
                "operation": result.get("operation"),
            },
            inputs={
                "scopeDigest": result.get("scopeDigest"),
                "approvalRequired": (
                    result.get("approval") or {}
                ).get("required"),
            },
            canonical_api_calls=[
                {
                    "capabilityId": tool.get("id"),
                    "method": tool.get("method"),
                    "path": tool.get("path"),
                    "attempted": attempted,
                }
            ],
            readback={
                "required": bool(evidence.get("readbackRequired")),
                "passed": bool(evidence.get("readbackVerified")),
            },
            failure=(
                {"code": str((result.get("blockers") or [None])[0])}
                if result.get("blockers")
                else None
            ),
            diagnostics={
                "runtimeId": GOVERNED_ADMINISTRATION_RUNTIME_ID,
                "runtimeKind": self.runtime.runtime_kind,
                "directWriteExecutorUsed": False,
                "secretsRemoved": True,
            },
        )

    def _javascript(self, start_response, *, head: bool):
        path = (self.web_root / "governed-tools.js").resolve()
        try:
            path.relative_to(self.web_root)
        except ValueError:
            return self.host._error(
                start_response, "404 Not Found", "not_found"
            )
        if not path.is_file():
            return self.host._error(
                start_response, "404 Not Found", "not_found"
            )
        payload = path.read_bytes()
        start_response(
            "200 OK",
            [
                (
                    "Content-Type",
                    "application/javascript; charset=utf-8",
                ),
                ("Content-Length", str(len(payload))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
        return [b"" if head else payload]


def attach_governed_administration_tools(
    host: Any, runtime: GovernedAdministrationToolRuntime
) -> Any:
    """Overlay governed write availability onto the product-library projection."""

    library = getattr(host, "product_library", None)
    base_projection = getattr(library, "projection", None)
    if library is not None and callable(base_projection):
        def projection(*args: Any, **kwargs: Any) -> dict[str, Any]:
            value = base_projection(*args, **kwargs)
            if not isinstance(value, Mapping):
                return value
            return runtime.catalogue_projection(value)

        library.projection = projection
    host.governed_administration_tool_runtime = runtime
    return host


def _binding(tool: Mapping[str, Any]) -> _ToolBinding | None:
    application = str(tool.get("application") or tool.get("product") or "")
    method = str(
        tool.get("method")
        or (tool.get("canonicalOperation") or {}).get("method")
        or ""
    ).upper()
    path = str(
        tool.get("path")
        or (tool.get("canonicalOperation") or {}).get("path")
        or ""
    )
    access = str(
        tool.get("readWrite")
        or (tool.get("classification") or {}).get("access")
        or ""
    )
    destructive = bool(
        tool.get("destructive")
        or (tool.get("classification") or {}).get("destructive")
    )
    operation = tool.get("canonicalOperation") or {}
    api_title = str(operation.get("apiTitle") or tool.get("apiTitle") or "")
    if (
        application != "ONESOURCE Administration"
        or method != "PATCH"
        or access != "write"
        or destructive
        or "access control" not in api_title.casefold()
    ):
        return None
    return _BINDINGS.get(path)


def _require_binding(tool: Mapping[str, Any]) -> _ToolBinding:
    binding = _binding(tool)
    if binding is None:
        raise GovernedAdministrationToolError(
            "governed_tool_binding_not_registered"
        )
    return binding


def _normalized_context(
    binding: _ToolBinding, context: Mapping[str, Any]
) -> tuple[dict[str, str], list[str]]:
    _reject_sensitive(context)
    flattened = _flatten(context)
    subject_aliases = (
        "subject_id",
        "subjectid",
        binding.path_parameter,
        "user_id" if binding.subject_kind == "user" else "group_id",
        "userid" if binding.subject_kind == "user" else "groupid",
    )
    subject = _first(flattened, subject_aliases)
    client = _first(
        flattened,
        ("client_id", "clientid", "client", "client_number"),
    )
    operation = _first(flattened, ("operation", "op", "change"))
    result: dict[str, str] = {"subject_kind": binding.subject_kind}
    missing: list[str] = []
    if subject:
        result["subject_id"] = _identifier(subject, "subject")
    else:
        missing.append("subject_id")
    if client:
        result["client_id"] = _identifier(client, "client")
    else:
        missing.append("client_id")
    if operation in {"add", "remove"}:
        result["operation"] = operation
    else:
        missing.append("operation")
    return result, missing


def _flatten(value: Mapping[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, item in value.items():
        normalized = str(key).casefold().replace("-", "_").replace(" ", "_")
        if isinstance(item, Mapping):
            for nested_key, nested_value in item.items():
                result[
                    str(nested_key)
                    .casefold()
                    .replace("-", "_")
                    .replace(" ", "_")
                ] = nested_value
        else:
            result[normalized] = item
    return result


def _first(values: Mapping[str, Any], aliases: Sequence[str]) -> str | None:
    for alias in aliases:
        normalized = alias.casefold().replace("-", "_").replace(" ", "_")
        value = values.get(normalized)
        if value not in (None, ""):
            return str(value).strip()
    return None


def _identifier(value: str, label: str) -> str:
    cleaned = str(value or "").strip()
    if (
        not _IDENTIFIER.fullmatch(cleaned)
        or cleaned in {"0", "SYS_FIRM"}
    ):
        raise GovernedAdministrationToolError(
            f"governed_{label}_identifier_invalid"
        )
    return cleaned


def _reject_sensitive(value: Any) -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if _SENSITIVE_KEY.search(str(key)):
                raise GovernedAdministrationToolError(
                    "caller_supplied_credentials_forbidden"
                )
            _reject_sensitive(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _reject_sensitive(item)


def _collection_rows(body: Any) -> list[Mapping[str, Any]]:
    if isinstance(body, list):
        return [dict(item) for item in body if isinstance(item, Mapping)]
    if isinstance(body, Mapping):
        for key in (
            "items",
            "Resources",
            "value",
            "results",
            "data",
            "clients",
        ):
            value = body.get(key)
            if isinstance(value, list):
                return [
                    dict(item)
                    for item in value
                    if isinstance(item, Mapping)
                ]
    raise GovernedAdministrationToolError(
        "onesource_directory_collection_schema_unrecognized"
    )


def _safe_option_rows(
    rows: Sequence[Mapping[str, Any]], limit: int
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for row in rows:
        try:
            result.append(_safe_option_row(row))
        except GovernedAdministrationToolError:
            continue
        if len(result) >= limit:
            break
    return result


def _safe_option_row(value: Mapping[str, Any]) -> dict[str, Any]:
    safe = sanitize(dict(value))
    allowed = (
        "id",
        "universalId",
        "universal_id",
        "clientId",
        "client_id",
        "number",
        "clientNumber",
        "name",
        "displayName",
        "loginName",
        "email",
        "status",
    )
    result = {
        key: safe.get(key)
        for key in allowed
        if safe.get(key) not in (None, "")
    }
    if not result:
        raise GovernedAdministrationToolError(
            "onesource_directory_item_identity_unrecognized"
        )
    return result


def _canonical_tool(tool: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "capabilityId": tool.get("id")
        or tool.get("canonicalOperationId"),
        "method": tool.get("method")
        or (tool.get("canonicalOperation") or {}).get("method"),
        "path": tool.get("path")
        or (tool.get("canonicalOperation") or {}).get("path"),
        "application": tool.get("application") or tool.get("product"),
        "directWriteExecutorUsed": False,
    }
