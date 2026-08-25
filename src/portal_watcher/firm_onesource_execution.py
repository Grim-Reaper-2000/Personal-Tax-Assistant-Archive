"""First governed firm-workspace ONESOURCE provisioning execution path.

The coordinator composes deployment-owned Platform client/entity capabilities
with OCT Edit Entities.  It owns workflow approval, sequencing, gate evaluation,
and sanitized evidence; adapters continue to own vendor transports and payload
translation.  No operation runs unless every independent readiness and authority
gate is positive at plan time and rechecked immediately before execution.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Callable, Mapping, Protocol, Sequence

from .administrator_group_access import (
    AdministratorGroupApproval,
    GovernedAdministratorGroupAccess,
)
from .client_visibility import (
    HUMAN_MANAGE_PERMISSION,
    MACHINE_ACCESS_MANAGE_PERMISSION,
    MACHINE_ACCESS_READ_PERMISSION,
    MACHINE_ADMIN_READ_PERMISSION,
    ClientVisibilityRoute,
)
from .configuration import (
    EXPECTED_OAUTH_SCOPES_BY_PRODUCT,
    PRODUCT_DEFINITIONS,
    AppConfig,
    EntityCompletionMode,
    ProductFamily,
    product_capability_validation,
)
from .onesource_readiness import OneSourceReadinessProvider
from .website_security import AuthenticatedPrincipal, HostAuthorizer, PermissionSnapshot


FIRM_PROVISIONING_SCHEMA_VERSION = 1
FIRM_PROVISIONING_ACTION_ID = "onesource.firm.client_entity.provision"
API_APPLICATION_CLIENT_ACCESS_ACTION_ID = (
    "onesource.api_application.client_access.ensure"
)
API_APPLICATION_PERMISSION_MODE = (
    "all_available_permissions_for_routed_and_entitled_products"
)
API_APPLICATION_MANUAL_STEP_REQUIRED = (
    "api_application_client_access:manual_platform_admin_step_required"
)
API_APPLICATION_MANUAL_EVIDENCE_METHOD = (
    "governed_manual_platform_admin_permission_detail_readback"
)
API_APPLICATION_REQUIRED_OPERATION_ROLES = frozenset(
    {
        "clientAssignmentRead",
        "clientAssignmentWrite",
        "permissionCatalogueRead",
        "permissionWrite",
        "productPermissionDetailRead",
        "positiveReadback",
    }
)
PLATFORM_CLIENT_PERMISSION = "platform.clients.manage"
PLATFORM_ENTITY_PERMISSION = "platform.entities.manage"
OCT_EDIT_ENTITIES_PERMISSION = "onesource.corporate_tax.entities.manage"
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
_SENSITIVE_KEY = re.compile(r"(?:authorization|token|secret|password|credential|api[-_]?key)", re.I)


class FirmProvisioningError(ValueError):
    """Safe workflow boundary failure."""


class PlatformClientEntityCapability(Protocol):
    """Deployment adapter for governed Platform client and entity operations."""

    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]: ...

    def create_client(self, *, workspace_id: str, tenant_id: str, client_spec: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def read_client(self, *, workspace_id: str, tenant_id: str, create_result: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def create_entity(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        platform_client: Mapping[str, Any],
        entity_spec: Mapping[str, Any],
    ) -> Mapping[str, Any]: ...

    def read_entity(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        platform_client: Mapping[str, Any],
        create_result: Mapping[str, Any],
    ) -> Mapping[str, Any]: ...


class OctEditEntitiesCapability(Protocol):
    """Existing OCT Edit Entities capability consuming Platform entity context."""

    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]: ...

    def read_entity_readiness(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        platform_client: Mapping[str, Any],
        platform_entity: Mapping[str, Any],
    ) -> Mapping[str, Any]: ...

    def hydrate_entity(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        platform_client: Mapping[str, Any],
        platform_entity: Mapping[str, Any],
        oct_spec: Mapping[str, Any],
        readiness: Mapping[str, Any],
    ) -> Mapping[str, Any]: ...

    def read_entity_completion(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        platform_client: Mapping[str, Any],
        platform_entity: Mapping[str, Any],
        completion_result: Mapping[str, Any],
    ) -> Mapping[str, Any]: ...


class ProvisioningActivitySink(Protocol):
    def append(self, event: Mapping[str, Any]) -> None: ...


class ApiApplicationClientAccessCapability(Protocol):
    """Governed business binding for the separately registered machine-access API.

    This protocol deliberately contains no vendor paths or payload fields.  A live
    implementation is eligible only after the missing canonical OpenAPI operations
    have been registered; until then the coordinator has no default implementation
    and fails closed before creating a client.
    """

    def readiness(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        permission_mode: str,
    ) -> Mapping[str, Any]: ...

    def plan(
        self,
        principal: AuthenticatedPrincipal,
        *,
        workspace_id: str,
        tenant_id: str,
        client: Mapping[str, Any],
        permission_mode: str,
    ) -> Mapping[str, Any]: ...

    def execute(
        self,
        principal: AuthenticatedPrincipal,
        *,
        plan_id: str,
        approval: "ApiApplicationClientAccessApproval",
    ) -> Mapping[str, Any]: ...


@dataclass(frozen=True)
class FirmProvisioningApproval:
    grant_id: str
    scope_digest: str
    principal_subject: str
    expires_at: datetime
    action_id: str = FIRM_PROVISIONING_ACTION_ID
    single_use: bool = True

    def __post_init__(self) -> None:
        if not self.grant_id or self.action_id != FIRM_PROVISIONING_ACTION_ID:
            raise ValueError("firm provisioning approval identity is invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", self.scope_digest):
            raise ValueError("firm provisioning approval digest is invalid")
        if not self.principal_subject:
            raise ValueError("firm provisioning approval must name a human subject")
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("firm provisioning approval expiry must be timezone-aware")
        if not self.single_use:
            raise ValueError("firm provisioning approval must be single-use")


@dataclass(frozen=True)
class ApiApplicationClientAccessApproval:
    grant_id: str
    scope_digest: str
    principal_subject: str
    expires_at: datetime
    action_id: str = API_APPLICATION_CLIENT_ACCESS_ACTION_ID
    single_use: bool = True

    def __post_init__(self) -> None:
        if not self.grant_id or self.action_id != API_APPLICATION_CLIENT_ACCESS_ACTION_ID:
            raise ValueError("API application client-access approval identity is invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", self.scope_digest):
            raise ValueError("API application client-access approval digest is invalid")
        if not self.principal_subject:
            raise ValueError(
                "API application client-access approval must name a human subject"
            )
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError(
                "API application client-access approval expiry must be timezone-aware"
            )
        if not self.single_use:
            raise ValueError(
                "API application client-access approval must be single-use"
            )


@dataclass(frozen=True)
class _Plan:
    plan_id: str
    principal_subject: str
    workspace_id: str
    workspace_kind: str
    client_spec: Mapping[str, Any]
    entity_spec: Mapping[str, Any]
    oct_spec: Mapping[str, Any]
    scope_digest: str
    gate_evidence: Mapping[str, Any]
    created_at: datetime


@dataclass(frozen=True)
class _Ticket:
    ticket_id: str
    plan_id: str
    principal_subject: str
    scope_digest: str
    approval_grant_id: str
    expires_at: datetime


@dataclass(frozen=True)
class _PendingHumanAccess:
    ticket: _Ticket
    gates: Mapping[str, Any]
    stages: tuple[Mapping[str, Any], ...]
    writes: int
    client: Mapping[str, Any]
    access_plan_id: str
    access_scope_digest: str


@dataclass(frozen=True)
class _PendingApiApplicationAccess:
    ticket: _Ticket
    gates: Mapping[str, Any]
    stages: tuple[Mapping[str, Any], ...]
    writes: int
    client: Mapping[str, Any]
    access_plan_id: str
    access_scope_digest: str


@dataclass(frozen=True)
class _PendingManualApiApplicationAccess:
    ticket: _Ticket
    gates: Mapping[str, Any]
    stages: tuple[Mapping[str, Any], ...]
    writes: int
    client: Mapping[str, Any]
    checkpoint_id: str
    checkpoint_scope_digest: str
    required_permission_targets: tuple[Mapping[str, Any], ...]
    application_reference_hash: str | None
    expires_at: datetime


def firm_provisioning_scope_digest(
    *,
    workspace_id: str,
    client_spec: Mapping[str, Any],
    entity_spec: Mapping[str, Any],
    oct_spec: Mapping[str, Any],
) -> str:
    try:
        encoded = json.dumps(
            {
                "action_id": FIRM_PROVISIONING_ACTION_ID,
                "workspace_id": workspace_id,
                "client_spec": dict(client_spec),
                "entity_spec": dict(entity_spec),
                "oct_spec": dict(oct_spec),
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as error:
        raise FirmProvisioningError("firm provisioning scope must be canonical JSON") from error
    return hashlib.sha256(encoded).hexdigest()


class GovernedFirmOneSourceProvisioning:
    """Plan, approve, execute, verify, and evidence the Platform-to-OCT path."""

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        authorizer: HostAuthorizer,
        readiness: OneSourceReadinessProvider,
        platform: PlatformClientEntityCapability,
        oct_edit_entities: OctEditEntitiesCapability,
        api_application_client_access: ApiApplicationClientAccessCapability
        | None = None,
        administrator_group_access: GovernedAdministratorGroupAccess | None = None,
        access_route_for: Callable[
            [AuthenticatedPrincipal, str], ClientVisibilityRoute
        ]
        | None = None,
        api_application_reference_for_workspace: Callable[[str], str | None]
        | None = None,
        activity_sink: ProvisioningActivitySink | None = None,
        clock: Callable[[], datetime] | None = None,
        ticket_ttl: timedelta = timedelta(minutes=5),
        manual_checkpoint_ttl: timedelta = timedelta(days=7),
    ) -> None:
        if ticket_ttl <= timedelta(0):
            raise ValueError("firm provisioning ticket TTL must be positive")
        if manual_checkpoint_ttl <= timedelta(0):
            raise ValueError("manual machine-access checkpoint TTL must be positive")
        self.config_for_workspace = config_for_workspace
        self.authorizer = authorizer
        self.readiness_provider = readiness
        self.platform = platform
        self.oct_edit_entities = oct_edit_entities
        self.api_application_client_access = api_application_client_access
        self.administrator_group_access = administrator_group_access
        self.access_route_for = access_route_for
        self.api_application_reference_for_workspace = (
            api_application_reference_for_workspace
        )
        self.activity_sink = activity_sink
        self.clock = clock or (lambda: datetime.now(UTC))
        self.ticket_ttl = ticket_ttl
        self.manual_checkpoint_ttl = manual_checkpoint_ttl
        self._plans: dict[str, _Plan] = {}
        self._tickets: dict[str, _Ticket] = {}
        self._used_plans: set[str] = set()
        self._used_tickets: set[str] = set()
        self._used_approvals: set[str] = set()
        self._pending_api_application_access: dict[
            str, _PendingApiApplicationAccess
        ] = {}
        self._used_api_application_access_continuations: set[str] = set()
        self._used_api_application_access_approvals: set[str] = set()
        self._pending_manual_api_application_access: dict[
            str, _PendingManualApiApplicationAccess
        ] = {}
        self._used_manual_api_application_access_checkpoints: set[str] = set()
        self._pending_human_access: dict[str, _PendingHumanAccess] = {}
        self._used_human_access_continuations: set[str] = set()

    def plan(
        self,
        principal: AuthenticatedPrincipal,
        *,
        workspace_id: str,
        workspace_kind: str,
        client_spec: Mapping[str, Any],
        entity_spec: Mapping[str, Any],
        oct_spec: Mapping[str, Any],
    ) -> dict[str, Any]:
        specs = (
            self._bounded_spec("client", client_spec, required=("name", "number")),
            self._bounded_spec("entity", entity_spec, required=("name", "code")),
            self._bounded_spec("oct", oct_spec, required=()),
        )
        client, entity, oct_values = specs
        gates = self._gates(principal, workspace_id, workspace_kind)
        product_readiness = self._product_readiness_plan(entity, oct_values)
        client_discovery: dict[str, Any] = {
            "state": "blocked_by_readiness",
            "checked": False,
            "exists": None,
            "capabilityId": None,
            "credentialsOrTokensReturned": False,
        }
        discovery_blockers: list[str] = []
        finder = getattr(self.platform, "find_client", None)
        platform_product = gates.get("products", {}).get(ProductFamily.PLATFORM.value, {})
        if not gates["blockers"] and callable(finder):
            try:
                existing = finder(
                    workspace_id=workspace_id,
                    tenant_id=str(platform_product.get("tenantId") or ""),
                    client_number=client["number"],
                )
                client_discovery = {
                    "state": "existing_client_found" if existing else "not_found",
                    "checked": True,
                    "exists": existing is not None,
                    "clientId": existing.get("id") if existing else None,
                    "clientNumber": existing.get("number") if existing else client["number"],
                    "clientName": existing.get("name") if existing else None,
                    "capabilityId": (
                        existing.get("capability_id")
                        if existing
                        else "platform.clients.list"
                    ),
                    "credentialsOrTokensReturned": False,
                }
                if existing:
                    discovery_blockers.append(
                        "platform_client_already_exists_update_path_required"
                    )
            except Exception:
                client_discovery = {
                    **client_discovery,
                    "state": "discovery_failed",
                    "checked": True,
                }
                discovery_blockers.append("platform_client_discovery_failed")
        elif not callable(finder):
            client_discovery["state"] = "adapter_does_not_expose_discovery"
        digest = firm_provisioning_scope_digest(
            workspace_id=workspace_id,
            client_spec=client,
            entity_spec=entity,
            oct_spec=oct_values,
        )
        blockers = [
            *gates["blockers"],
            *discovery_blockers,
            *(
                ["oct_platform_association_not_planned"]
                if not product_readiness["applications"]["oct"][
                    "associationPresentInPlan"
                ]
                else []
            ),
            *(
                f"oct_product_context_unresolved:{field}"
                for field in product_readiness["applications"]["oct"][
                    "unresolvedRequiredFields"
                ]
            ),
        ]
        gates = {
            **gates,
            "blockers": list(dict.fromkeys(blockers)),
            "readyToApprove": not blockers,
        }
        state = "blocked" if blockers else "awaiting_exact_scope_approval"
        plan_id = secrets.token_urlsafe(24)
        if not blockers:
            self._plans[plan_id] = _Plan(
                plan_id,
                principal.subject,
                workspace_id,
                workspace_kind,
                client,
                entity,
                oct_values,
                digest,
                gates,
                self.clock(),
            )
        return {
            "schemaVersion": FIRM_PROVISIONING_SCHEMA_VERSION,
            "actionId": FIRM_PROVISIONING_ACTION_ID,
            "planId": plan_id if not blockers else None,
            "state": state,
            "workspaceId": workspace_id,
            "workspaceKind": workspace_kind,
            "scope": {
                "digest": digest,
                "clientKeys": sorted(client),
                "entityKeys": sorted(entity),
                "octKeys": sorted(oct_values),
                "valuesEchoed": False,
            },
            "gates": gates,
            "readinessGates": product_readiness,
            "clientDiscovery": client_discovery,
            "approval": {
                "required": True,
                "kind": "exact_scope_single_use",
                "scopeDigest": digest,
                "personaOrCommanderAccepted": False,
            },
            "executionAuthorized": False,
            "externalWritesPerformed": 0,
        }

    def authorize(
        self,
        principal: AuthenticatedPrincipal,
        plan_id: str,
        approval: FirmProvisioningApproval,
    ) -> dict[str, Any]:
        plan = self._plans.get(plan_id)
        if plan is None or plan_id in self._used_plans:
            raise FirmProvisioningError("firm provisioning plan is unknown or consumed")
        if principal.subject != plan.principal_subject:
            raise FirmProvisioningError("firm provisioning plan principal mismatch")
        if approval.grant_id in self._used_approvals:
            raise FirmProvisioningError("firm provisioning approval is consumed")
        if approval.expires_at <= self.clock():
            raise FirmProvisioningError("firm provisioning approval expired")
        if (
            approval.scope_digest != plan.scope_digest
            or approval.principal_subject != plan.principal_subject
            or approval.action_id != FIRM_PROVISIONING_ACTION_ID
        ):
            raise FirmProvisioningError("firm provisioning approval scope mismatch")
        self._used_plans.add(plan_id)
        self._used_approvals.add(approval.grant_id)
        ticket_id = secrets.token_urlsafe(24)
        ticket = _Ticket(
            ticket_id,
            plan_id,
            principal.subject,
            plan.scope_digest,
            approval.grant_id,
            self.clock() + self.ticket_ttl,
        )
        self._tickets[ticket_id] = ticket
        return {
            "schemaVersion": FIRM_PROVISIONING_SCHEMA_VERSION,
            "actionId": FIRM_PROVISIONING_ACTION_ID,
            "ticketId": ticket_id,
            "state": "authorized",
            "scopeDigest": plan.scope_digest,
            "singleUse": True,
            "approvalGrantId": approval.grant_id,
            "personaOrCommanderAuthorityUsed": False,
        }

    def execute(self, principal: AuthenticatedPrincipal, ticket_id: str) -> dict[str, Any]:
        ticket = self._tickets.get(ticket_id)
        if ticket is None or ticket_id in self._used_tickets:
            raise FirmProvisioningError("firm provisioning ticket is unknown or consumed")
        if ticket.expires_at <= self.clock():
            self._used_tickets.add(ticket_id)
            raise FirmProvisioningError("firm provisioning ticket expired")
        if principal.subject != ticket.principal_subject:
            raise FirmProvisioningError("firm provisioning ticket principal mismatch")
        plan = self._plans[ticket.plan_id]
        if self._digest(plan) != ticket.scope_digest:
            raise FirmProvisioningError("stored firm provisioning scope changed")
        current_gates = self._gates(
            principal,
            plan.workspace_id,
            plan.workspace_kind,
            refresh_live=True,
        )
        if current_gates["blockers"]:
            self._used_tickets.add(ticket_id)
            return self._outcome(ticket, "blocked_at_execution", False, current_gates, (), 0)
        self._used_tickets.add(ticket_id)
        config = self.config_for_workspace(plan.workspace_id)
        platform_tenant = config.product_routes[ProductFamily.PLATFORM].tenant_id
        stages: list[dict[str, Any]] = []
        writes = 0
        try:
            created_client = self.platform.create_client(
                workspace_id=plan.workspace_id,
                tenant_id=platform_tenant,
                client_spec=plan.client_spec,
            )
            writes += 1
            client = self.platform.read_client(
                workspace_id=plan.workspace_id,
                tenant_id=platform_tenant,
                create_result=created_client,
            )
            self._verify_object("client", plan.client_spec, created_client, client)
            stages.append(self._stage("platform.client.create", client))
        except Exception:
            return self._outcome(ticket, "verification_failed", False, current_gates, stages, writes)
        return self._plan_api_application_access(
            principal,
            ticket,
            current_gates,
            stages,
            writes,
            client,
        )

    def _plan_api_application_access(
        self,
        principal: AuthenticatedPrincipal,
        ticket: _Ticket,
        current_gates: Mapping[str, Any],
        stages: list[dict[str, Any]],
        writes: int,
        client: Mapping[str, Any],
    ) -> dict[str, Any]:
        capability = self.api_application_client_access
        if capability is None:
            return self._await_manual_api_application_access(
                ticket,
                current_gates,
                stages,
                writes,
                client,
            )
        plan = self._plans[ticket.plan_id]
        config = self.config_for_workspace(plan.workspace_id)
        tenant_id = config.product_routes[ProductFamily.PLATFORM].tenant_id
        try:
            access_plan = capability.plan(
                principal,
                workspace_id=plan.workspace_id,
                tenant_id=tenant_id,
                client=dict(client),
                permission_mode=API_APPLICATION_PERMISSION_MODE,
            )
            state = str(access_plan.get("state") or "")
            if state == "verified_no_change" and self._machine_access_verified(
                access_plan
            ):
                stages.append(
                    self._api_application_access_stage(
                        access_plan, state="verified"
                    )
                )
                return self._plan_human_access(
                    principal,
                    ticket,
                    current_gates,
                    stages,
                    writes,
                    client,
                )
            if state == "awaiting_exact_scope_approval":
                access_plan_id = str(access_plan.get("planId") or "")
                access_scope_digest = str(access_plan.get("scopeDigest") or "")
                if not access_plan_id or not re.fullmatch(
                    r"[0-9a-f]{64}", access_scope_digest
                ):
                    raise FirmProvisioningError(
                        "API application client-access plan contract mismatch"
                    )
                stages.append(
                    self._api_application_access_stage(
                        access_plan, state="awaiting_exact_scope_approval"
                    )
                )
                self._pending_api_application_access[ticket.ticket_id] = (
                    _PendingApiApplicationAccess(
                        ticket,
                        current_gates,
                        tuple(stages),
                        writes,
                        dict(client),
                        access_plan_id,
                        access_scope_digest,
                    )
                )
                outcome = self._outcome(
                    ticket,
                    "awaiting_api_application_client_access_approval",
                    False,
                    current_gates,
                    stages,
                    writes,
                )
                outcome["apiApplicationClientAccessApproval"] = {
                    "required": True,
                    "kind": "exact_scope_single_use",
                    "planId": access_plan_id,
                    "scopeDigest": access_scope_digest,
                    "clientId": str(client.get("id") or ""),
                    "permissionMode": API_APPLICATION_PERMISSION_MODE,
                }
                return outcome
            stages.append(
                self._api_application_access_stage(
                    access_plan, state="verification_failed"
                )
            )
        except Exception:
            stages.append(
                self._api_application_access_stage({}, state="verification_failed")
            )
        return self._outcome(
            ticket,
            "blocked_after_client_machine_access_unresolved",
            False,
            current_gates,
            stages,
            writes,
        )

    def _await_manual_api_application_access(
        self,
        ticket: _Ticket,
        current_gates: Mapping[str, Any],
        stages: list[dict[str, Any]],
        writes: int,
        client: Mapping[str, Any],
    ) -> dict[str, Any]:
        plan = self._plans[ticket.plan_id]
        config = self.config_for_workspace(plan.workspace_id)
        platform_route = config.product_routes[ProductFamily.PLATFORM]
        targets = self._manual_permission_targets(config, platform_route.tenant_id)
        if not targets:
            stages.append(
                self._api_application_access_stage(
                    {"blockers": ["required_permission_targets_unresolved"]},
                    state="verification_failed",
                )
            )
            return self._outcome(
                ticket,
                "blocked_after_client_machine_access_unresolved",
                False,
                current_gates,
                stages,
                writes,
            )
        client_id = str(client.get("id") or "")
        try:
            application_reference = str(
                self.api_application_reference_for_workspace(plan.workspace_id)
                or ""
                if self.api_application_reference_for_workspace is not None
                else ""
            ).strip()
        except Exception:
            application_reference = ""
        application_reference_hash = (
            hashlib.sha256(application_reference.encode("utf-8")).hexdigest()
            if application_reference
            else None
        )
        checkpoint_scope = {
            "actionId": API_APPLICATION_CLIENT_ACCESS_ACTION_ID,
            "workspaceId": plan.workspace_id,
            "tenantId": platform_route.tenant_id,
            "clientId": client_id,
            "applicationReferenceHash": application_reference_hash,
            "permissionMode": API_APPLICATION_PERMISSION_MODE,
            "requiredPermissionTargets": targets,
        }
        checkpoint_scope_digest = hashlib.sha256(
            json.dumps(
                checkpoint_scope,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
            ).encode("utf-8")
        ).hexdigest()
        checkpoint_id = secrets.token_urlsafe(24)
        stage_result = {
            "clientId": client_id,
            "permissionMode": API_APPLICATION_PERMISSION_MODE,
            "evidence": {
                "requiredPermissionTargets": targets,
                "permissionDetailReadbackAuthority": (
                    API_APPLICATION_MANUAL_EVIDENCE_METHOD
                ),
                "targetApplicationReferenceConfigured": bool(
                    application_reference_hash
                ),
                "automatedAssignmentOrPermissionChangeSupported": False,
                "credentialsOrTokensReturned": False,
            },
            "blockers": [API_APPLICATION_MANUAL_STEP_REQUIRED],
        }
        stages.append(
            self._api_application_access_stage(
                stage_result, state="manual_platform_admin_step_required"
            )
        )
        pending = _PendingManualApiApplicationAccess(
            ticket=ticket,
            gates=dict(current_gates),
            stages=tuple(stages),
            writes=writes,
            client=dict(client),
            checkpoint_id=checkpoint_id,
            checkpoint_scope_digest=checkpoint_scope_digest,
            required_permission_targets=tuple(dict(item) for item in targets),
            application_reference_hash=application_reference_hash,
            expires_at=self.clock() + self.manual_checkpoint_ttl,
        )
        self._pending_manual_api_application_access[ticket.ticket_id] = pending
        outcome = self._outcome(
            ticket,
            "manual_platform_admin_step_required",
            False,
            current_gates,
            stages,
            writes,
        )
        outcome["manualPlatformAdminStep"] = self._manual_platform_admin_step(
            pending
        )
        return outcome

    def continue_after_api_application_client_access(
        self,
        principal: AuthenticatedPrincipal,
        *,
        ticket_id: str,
        plan_id: str,
        approval: ApiApplicationClientAccessApproval,
    ) -> dict[str, Any]:
        pending = self._pending_api_application_access.get(ticket_id)
        if (
            pending is None
            or ticket_id in self._used_api_application_access_continuations
            or pending.access_plan_id != plan_id
        ):
            raise FirmProvisioningError(
                "API application client-access continuation is unknown or consumed"
            )
        ticket = pending.ticket
        if ticket.expires_at <= self.clock():
            self._used_api_application_access_continuations.add(ticket_id)
            raise FirmProvisioningError(
                "API application client-access continuation expired"
            )
        if principal.subject != ticket.principal_subject:
            raise FirmProvisioningError(
                "API application client-access continuation principal mismatch"
            )
        if (
            approval.scope_digest != pending.access_scope_digest
            or approval.principal_subject != principal.subject
        ):
            raise FirmProvisioningError(
                "API application client-access approval scope mismatch"
            )
        if approval.expires_at <= self.clock():
            raise FirmProvisioningError(
                "API application client-access approval expired"
            )
        if approval.grant_id in self._used_api_application_access_approvals:
            raise FirmProvisioningError(
                "API application client-access approval is consumed"
            )
        capability = self.api_application_client_access
        if capability is None:
            raise FirmProvisioningError(
                "API application client-access capability is unavailable"
            )
        self._used_api_application_access_continuations.add(ticket_id)
        self._used_api_application_access_approvals.add(approval.grant_id)
        try:
            result = capability.execute(
                principal,
                plan_id=plan_id,
                approval=approval,
            )
        except Exception:
            stages = [dict(item) for item in pending.stages[:-1]]
            stages.append(
                self._api_application_access_stage(
                    {
                        "blockers": [
                            "unknown_write_outcome_requires_manual_review"
                        ]
                    },
                    state="unknown_outcome_requires_manual_review",
                )
            )
            return self._outcome(
                ticket,
                "machine_access_unknown_outcome_requires_manual_review",
                False,
                pending.gates,
                stages,
                pending.writes,
            )
        stages = [dict(item) for item in pending.stages[:-1]]
        verified = self._machine_access_verified(result)
        stages.append(
            self._api_application_access_stage(
                result, state="verified" if verified else "verification_failed"
            )
        )
        writes = pending.writes + int(
            (result.get("evidence") or {}).get("externalWritesPerformed") or 0
        )
        if not verified:
            return self._outcome(
                ticket,
                "verification_failed",
                False,
                pending.gates,
                stages,
                writes,
            )
        plan = self._plans[ticket.plan_id]
        current_gates = self._gates(
            principal,
            plan.workspace_id,
            plan.workspace_kind,
            refresh_live=True,
        )
        if current_gates["blockers"]:
            return self._outcome(
                ticket,
                "blocked_after_api_application_client_access",
                False,
                current_gates,
                stages,
                writes,
            )
        return self._plan_human_access(
            principal,
            ticket,
            current_gates,
            stages,
            writes,
            pending.client,
        )

    def continue_after_manual_api_application_access(
        self,
        principal: AuthenticatedPrincipal,
        *,
        ticket_id: str,
        evidence: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Verify operator evidence for the unsupported platform-admin seam.

        This method never changes API-application assignment or permissions.  It
        accepts only evidence bound to the server-created client and exhaustive
        routed-product target set, then rechecks every downstream gate before
        human user/group automation may begin.
        """

        pending = self._pending_manual_api_application_access.get(ticket_id)
        if (
            pending is None
            or ticket_id in self._used_manual_api_application_access_checkpoints
        ):
            raise FirmProvisioningError(
                "manual API application access checkpoint is unknown or consumed"
            )
        if pending.expires_at <= self.clock():
            self._used_manual_api_application_access_checkpoints.add(ticket_id)
            raise FirmProvisioningError(
                "manual API application access checkpoint expired"
            )
        if principal.subject != pending.ticket.principal_subject:
            raise FirmProvisioningError(
                "manual API application access checkpoint principal mismatch"
            )
        result = self._manual_machine_access_result(pending, evidence)
        verified = self._manual_machine_access_verified(result)
        stages = [dict(item) for item in pending.stages[:-1]]
        stages.append(
            self._api_application_access_stage(
                result,
                state=(
                    "verified"
                    if verified
                    else "manual_platform_admin_evidence_rejected"
                ),
            )
        )
        if not verified:
            outcome = self._outcome(
                pending.ticket,
                "manual_platform_admin_evidence_rejected",
                False,
                pending.gates,
                stages,
                pending.writes,
            )
            outcome["manualPlatformAdminStep"] = self._manual_platform_admin_step(
                pending
            )
            return outcome

        plan = self._plans[pending.ticket.plan_id]
        current_gates = self._gates(
            principal,
            plan.workspace_id,
            plan.workspace_kind,
            refresh_live=True,
        )
        if current_gates["blockers"]:
            return self._outcome(
                pending.ticket,
                "blocked_after_api_application_client_access",
                False,
                current_gates,
                stages,
                pending.writes,
            )
        self._used_manual_api_application_access_checkpoints.add(ticket_id)
        return self._plan_human_access(
            principal,
            pending.ticket,
            current_gates,
            stages,
            pending.writes,
            pending.client,
        )

    def _plan_human_access(
        self,
        principal: AuthenticatedPrincipal,
        ticket: _Ticket,
        current_gates: Mapping[str, Any],
        stages: list[dict[str, Any]],
        writes: int,
        client: Mapping[str, Any],
    ) -> dict[str, Any]:
        try:
            if not any(
                item.get("actionId") == API_APPLICATION_CLIENT_ACCESS_ACTION_ID
                and item.get("state") == "verified"
                and item.get("readbackPassed") is True
                for item in stages
            ):
                raise FirmProvisioningError(
                    "API application client access must be verified before human visibility"
                )
            if self.administrator_group_access is None or self.access_route_for is None:
                raise FirmProvisioningError(
                    "Administrator group access composition is unavailable"
                )
            route = self.access_route_for(principal, self._plans[ticket.plan_id].workspace_id)
            access_plan = self.administrator_group_access.plan(
                principal,
                route=route,
                client_id=str(client.get("id") or ""),
            )
            if access_plan.get("state") == "verified_no_change":
                stages.append(self._human_access_stage(access_plan, state="verified"))
                return self._execute_after_human_visibility(
                    principal,
                    ticket,
                    current_gates,
                    stages,
                    writes,
                    client,
                )
            if access_plan.get("state") == "awaiting_exact_scope_approval":
                access_plan_id = str(access_plan.get("planId") or "")
                access_scope_digest = str(access_plan.get("scopeDigest") or "")
                if not access_plan_id or len(access_scope_digest) != 64:
                    raise FirmProvisioningError(
                        "Administrator group access plan contract mismatch"
                    )
                stages.append(
                    self._human_access_stage(
                        access_plan, state="awaiting_exact_scope_approval"
                    )
                )
                self._pending_human_access[ticket.ticket_id] = _PendingHumanAccess(
                    ticket,
                    current_gates,
                    tuple(stages),
                    writes,
                    dict(client),
                    access_plan_id,
                    access_scope_digest,
                )
                outcome = self._outcome(
                    ticket,
                    "awaiting_human_client_visibility_approval",
                    False,
                    current_gates,
                    stages,
                    writes,
                )
                outcome["humanClientVisibilityApproval"] = {
                    "required": True,
                    "kind": "exact_scope_single_use",
                    "planId": access_plan_id,
                    "scopeDigest": access_scope_digest,
                    "clientId": str(client.get("id") or ""),
                }
                return outcome
            stages.append(
                self._human_access_stage(access_plan, state="verification_failed")
            )
        except Exception:
            return self._outcome(
                ticket,
                "verification_failed",
                False,
                current_gates,
                stages,
                writes,
            )
        return self._outcome(
            ticket, "verification_failed", False, current_gates, stages, writes
        )

    def continue_after_human_visibility(
        self,
        principal: AuthenticatedPrincipal,
        *,
        ticket_id: str,
        plan_id: str,
        approval: AdministratorGroupApproval,
    ) -> dict[str, Any]:
        pending = self._pending_human_access.get(ticket_id)
        if (
            pending is None
            or ticket_id in self._used_human_access_continuations
            or pending.access_plan_id != plan_id
        ):
            raise FirmProvisioningError(
                "human client visibility continuation is unknown or consumed"
            )
        ticket = pending.ticket
        if ticket.expires_at <= self.clock():
            self._used_human_access_continuations.add(ticket_id)
            raise FirmProvisioningError("human client visibility continuation expired")
        if principal.subject != ticket.principal_subject:
            raise FirmProvisioningError(
                "human client visibility continuation principal mismatch"
            )
        if approval.scope_digest != pending.access_scope_digest:
            raise FirmProvisioningError("human client visibility approval scope mismatch")
        if self.administrator_group_access is None:
            raise FirmProvisioningError(
                "Administrator group access composition is unavailable"
            )
        self._used_human_access_continuations.add(ticket_id)
        result = self.administrator_group_access.execute(
            principal,
            plan_id=plan_id,
            approval=approval,
        )
        stages = [dict(item) for item in pending.stages[:-1]]
        stages.append(
            self._human_access_stage(
                result,
                state=(
                    "verified"
                    if result.get("state") in {"verified", "verified_no_change"}
                    and (result.get("evidence") or {}).get("readbackVerified") is True
                    else "verification_failed"
                ),
            )
        )
        writes = pending.writes + int(
            (result.get("evidence") or {}).get("externalWritesPerformed") or 0
        )
        if stages[-1]["state"] != "verified":
            return self._outcome(
                ticket,
                "verification_failed",
                False,
                pending.gates,
                stages,
                writes,
            )
        plan = self._plans[ticket.plan_id]
        current_gates = self._gates(
            principal,
            plan.workspace_id,
            plan.workspace_kind,
            refresh_live=True,
        )
        if current_gates["blockers"]:
            return self._outcome(
                ticket,
                "blocked_after_human_client_visibility",
                False,
                current_gates,
                stages,
                writes,
            )
        return self._execute_after_human_visibility(
            principal,
            ticket,
            current_gates,
            stages,
            writes,
            pending.client,
        )

    def _execute_after_human_visibility(
        self,
        principal: AuthenticatedPrincipal,
        ticket: _Ticket,
        current_gates: Mapping[str, Any],
        stages: list[dict[str, Any]],
        writes: int,
        client: Mapping[str, Any],
    ) -> dict[str, Any]:
        plan = self._plans[ticket.plan_id]
        config = self.config_for_workspace(plan.workspace_id)
        platform_tenant = config.product_routes[ProductFamily.PLATFORM].tenant_id
        oct_tenant = config.product_routes[ProductFamily.CORPORATE_TAX].tenant_id
        try:
            if not any(
                item.get("actionId") == "onesource.human_client_visibility.ensure"
                and item.get("state") == "verified"
                and item.get("readbackPassed") is True
                for item in stages
            ):
                raise FirmProvisioningError(
                    "human client visibility must be verified before Platform Entity"
                )
            created_entity = self.platform.create_entity(
                workspace_id=plan.workspace_id,
                tenant_id=platform_tenant,
                platform_client=client,
                entity_spec=plan.entity_spec,
            )
            writes += 1
            entity = self.platform.read_entity(
                workspace_id=plan.workspace_id,
                tenant_id=platform_tenant,
                platform_client=client,
                create_result=created_entity,
            )
            self._verify_object("entity", plan.entity_spec, created_entity, entity)
            stages.append(
                self._stage(
                    "platform.entity.create_associate",
                    entity,
                    readiness_gate="platform",
                    platform_ready=True,
                    application_ready=False,
                )
            )
            oct_initial = self.oct_edit_entities.read_entity_readiness(
                workspace_id=plan.workspace_id,
                tenant_id=oct_tenant,
                platform_client=client,
                platform_entity=entity,
            )
            self._verify_oct(entity, oct_initial, require_ready=False)
            initial_application_ready = oct_initial.get("application_ready") is True
            stages.append(
                self._stage(
                    "oct.entity.readiness.initial",
                    oct_initial,
                    readiness_gate="application",
                    platform_ready=True,
                    application_ready=initial_application_ready,
                    state="verified" if initial_application_ready else "needs_hydration",
                    pre_edit_readback_passed=True,
                )
            )
            if not initial_application_ready:
                completed = self.oct_edit_entities.hydrate_entity(
                    workspace_id=plan.workspace_id,
                    tenant_id=oct_tenant,
                    platform_client=client,
                    platform_entity=entity,
                    oct_spec=plan.oct_spec,
                    readiness=oct_initial,
                )
                writes += 1
                oct_readback = self.oct_edit_entities.read_entity_completion(
                    workspace_id=plan.workspace_id,
                    tenant_id=oct_tenant,
                    platform_client=client,
                    platform_entity=entity,
                    completion_result=completed,
                )
                self._verify_oct(entity, oct_readback, require_ready=True)
                stages.append(
                    self._stage(
                        "oct.edit_entities.hydrate",
                        oct_readback,
                        readiness_gate="application",
                        platform_ready=True,
                        application_ready=True,
                        write_capability_id=completed.get("capability_id"),
                        pre_edit_readback_passed=True,
                        field_mappings=completed.get("field_mappings"),
                        unresolved_fields=completed.get("unresolved_fields"),
                    )
                )
        except Exception:
            return self._outcome(
                ticket, "verification_failed", False, current_gates, stages, writes
            )
        return self._outcome(ticket, "succeeded", True, current_gates, stages, writes)

    def _gates(
        self,
        principal: AuthenticatedPrincipal,
        workspace_id: str,
        workspace_kind: str,
        *,
        refresh_live: bool = False,
    ) -> dict[str, Any]:
        blockers: list[str] = []
        if workspace_kind != "firm_engagement":
            blockers.append("firm_workspace_required")
        try:
            config = self.config_for_workspace(workspace_id)
        except Exception:
            config = AppConfig()
            blockers.append("workspace_configuration_unavailable")
        permission_snapshot = self.authorizer.permission_snapshot(principal)
        if permission_snapshot is None:
            blockers.append("permission_provider_unavailable")
            permission_snapshot = PermissionSnapshot(frozenset(), {})
        permissions = self._permissions(permission_snapshot)
        blockers.extend(permissions["blockers"])
        products: dict[str, Any] = {}
        for family in (ProductFamily.PLATFORM, ProductFamily.CORPORATE_TAX):
            route = config.product_routes.get(family)
            if route is None:
                blockers.append(f"{family.value}_explicit_route_required")
                continue
            tenant = config.tenants.get(route.tenant_id)
            if tenant is None:
                blockers.append(f"{family.value}_tenant_required")
                continue
            connection = config.connection_tests.get(f"onesource_tenant:{tenant.id}")
            if connection is None or not connection.connected:
                blockers.append(f"{family.value}_connected_tenant_test_required")
            try:
                live = self.readiness_provider.snapshot(
                    workspace_id=workspace_id,
                    tenant_id=tenant.id,
                    product=family,
                    required_scopes=EXPECTED_OAUTH_SCOPES_BY_PRODUCT.get(family, ()),
                    refresh=refresh_live,
                )
            except Exception:
                live = {
                    "status": "failed",
                    "live": False,
                    "tenant_id": tenant.id,
                    "product": family.value,
                    "credentials_or_tokens_returned": False,
                }
            validation = product_capability_validation(
                tenant,
                route,
                explicit_workspace_route=True,
                live_discovery=live,
            )
            blockers.extend(f"{family.value}:{item}" for item in validation["blockers"])
            if not validation["live_discovery"]["valid"]:
                blockers.append(f"{family.value}:live_readiness_evidence_required")
            products[family.value] = {
                "tenantId": tenant.id,
                "validation": validation,
                "liveEvidenceId": validation["live_discovery"]["evidence_id"],
            }
        platform_route = config.product_routes.get(ProductFamily.PLATFORM)
        oct_route = config.product_routes.get(ProductFamily.CORPORATE_TAX)
        if platform_route and oct_route:
            if platform_route.tenant_id != oct_route.tenant_id:
                blockers.append("platform_and_oct_tenant_context_must_match")
            if not oct_route.platform_entities_enabled:
                blockers.append("oct_platform_entity_context_required")
            if oct_route.entity_completion_mode is not EntityCompletionMode.EDIT_ENTITIES_FROM_PLATFORM_ENTITY:
                blockers.append("oct_edit_entities_completion_mode_required")
            platform_ready = self._adapter_readiness(self.platform, workspace_id, platform_route.tenant_id)
            oct_ready = self._adapter_readiness(self.oct_edit_entities, workspace_id, oct_route.tenant_id)
            if not platform_ready["ready"]:
                blockers.append(str(platform_ready["blocker"] or "platform_client_entity_capability_not_ready"))
            if not oct_ready["ready"]:
                blockers.append(str(oct_ready["blocker"] or "oct_edit_entities_capability_not_ready"))
        machine_access = {
            "configured": True,
            "canonicalOperationsBound": False,
            "workflow": "governed_manual_platform_admin_checkpoint",
            "state": "manual_platform_admin_step_required_after_client_readback",
            "automatedAssignmentOrPermissionChangeSupported": False,
            "positiveProductPermissionEvidenceRequired": True,
            "downstreamExecutionBlockedUntilVerified": True,
            "separateFromHumanUserOrGroupAccess": True,
            "permissionMode": API_APPLICATION_PERMISSION_MODE,
            "readiness": {},
            "canonicalCapabilityIds": {},
            "credentialsOrTokensReturned": False,
        }
        if platform_route is None:
            blockers.append("api_application_client_access:platform_route_required")
            machine_access["configured"] = False
        elif self.api_application_client_access is not None:
            try:
                raw_machine_readiness = dict(
                    self.api_application_client_access.readiness(
                        workspace_id=workspace_id,
                        tenant_id=platform_route.tenant_id,
                        permission_mode=API_APPLICATION_PERMISSION_MODE,
                    )
                )
                machine_readiness = {
                    key: raw_machine_readiness.get(key) is True
                    for key in (
                        "configured",
                        "registeredAdapter",
                        "canonicalOperationsBound",
                        "targetApplicationResolvedExactly",
                        "routedAndEntitledProductsResolved",
                        "clientAssignmentReadReady",
                        "clientAssignmentWriteReady",
                        "permissionCatalogueReady",
                        "permissionWriteReady",
                        "productSpecificPermissionDetailReadbackReady",
                        "permissionEvidencePolicyReady",
                        "positiveReadbackReady",
                        "workspacePolicyReady",
                    )
                }
                canonical_capability_ids = self._canonical_machine_operation_ids(
                    raw_machine_readiness.get("canonicalCapabilityIds")
                )
                if canonical_capability_ids is None:
                    blockers.append(
                        "api_application_client_access:canonicalCapabilityIds"
                    )
                for key, ready in machine_readiness.items():
                    if not ready:
                        blockers.append(f"api_application_client_access:{key}")
                machine_access = {
                    "configured": machine_readiness["configured"],
                    "canonicalOperationsBound": machine_readiness[
                        "canonicalOperationsBound"
                    ],
                    "workflow": "canonical_registered_adapter",
                    "state": "automated_verification_available",
                    "automatedAssignmentOrPermissionChangeSupported": True,
                    "positiveProductPermissionEvidenceRequired": True,
                    "downstreamExecutionBlockedUntilVerified": True,
                    "separateFromHumanUserOrGroupAccess": True,
                    "permissionMode": API_APPLICATION_PERMISSION_MODE,
                    "readiness": machine_readiness,
                    "canonicalCapabilityIds": canonical_capability_ids or {},
                    "credentialsOrTokensReturned": False,
                }
            except Exception:
                blockers.append(
                    "api_application_client_access:readiness_unavailable"
                )
        human_visibility = {
            "configured": False,
            "routeReady": False,
            "writePolicyReady": False,
            "readiness": {},
        }
        if self.administrator_group_access is None or self.access_route_for is None:
            blockers.append("administrator_group_access_composition_required")
        else:
            try:
                access_route = self.access_route_for(principal, workspace_id)
                capability = self.administrator_group_access.capability
                if capability is None:
                    raise FirmProvisioningError(
                        "Administrator group access capability is unavailable"
                    )
                access_readiness = dict(capability.readiness(route=access_route))
                tenant_route = bool(access_readiness.get("tenantRouteReady"))
                scope_ready = bool(access_readiness.get("scopeReady"))
                readiness_gates = {
                    "configured": bool(access_readiness.get("configured")),
                    "workspaceRouteResolved": bool(
                        access_readiness.get("workspaceRouteResolved", tenant_route)
                    ),
                    "workspaceKindReady": bool(
                        access_readiness.get(
                            "workspaceKindReady",
                            access_route.workspace_kind == "firm_engagement",
                        )
                    ),
                    "correctTenantReady": bool(
                        access_readiness.get("correctTenantReady", tenant_route)
                    ),
                    "tenantRouteReady": tenant_route,
                    "entitlementReady": bool(
                        access_readiness.get("entitlementReady")
                    ),
                    "organizationsScopeReady": bool(
                        access_readiness.get("organizationsScopeReady", scope_ready)
                    ),
                    "accessControlScopeReady": bool(
                        access_readiness.get("accessControlScopeReady", scope_ready)
                    ),
                    "featureReady": bool(access_readiness.get("featureReady")),
                    "machineReadPermissionReady": bool(
                        access_readiness.get("machineReadPermissionReady", True)
                    ),
                    "machineManagePermissionReady": bool(
                        access_readiness.get("machineManagePermissionReady", True)
                    ),
                }
                for key, ready in readiness_gates.items():
                    if not ready:
                        blockers.append(f"human_client_visibility:{key}")
                write_policy_ready = self.administrator_group_access.deployment_policy.allows(
                    access_route
                )
                if not write_policy_ready:
                    blockers.append("human_client_visibility:write_policy_disabled")
                human_visibility = {
                    "configured": True,
                    "routeReady": all(readiness_gates.values()),
                    "writePolicyReady": write_policy_ready,
                    "readiness": readiness_gates,
                    "workspaceId": access_route.workspace_id,
                    "tenantId": access_route.tenant_id,
                }
            except Exception:
                blockers.append("human_client_visibility:route_or_readiness_unavailable")
        return {
            "workspace": {"ready": workspace_kind == "firm_engagement", "kind": workspace_kind},
            "products": products,
            "permissions": permissions,
            "apiApplicationClientAccess": machine_access,
            "humanClientVisibility": human_visibility,
            "approval": {"required": True, "passed": False},
            "blockers": list(dict.fromkeys(blockers)),
            "readyToApprove": not blockers,
            "credentialsOrTokensReturned": False,
        }

    @staticmethod
    def _product_readiness_plan(
        entity_spec: Mapping[str, Any], oct_spec: Mapping[str, Any]
    ) -> dict[str, Any]:
        related_apps = {
            str(item).strip().upper()
            for item in entity_spec.get("related_apps") or []
            if str(item).strip()
        }
        field_sources = {
            "name": "platform_entity.name" if entity_spec.get("name") else None,
            "shortName": (
                "platform_entity.short_name" if entity_spec.get("short_name") else None
            ),
            "jurisdictionId": (
                "verified_oct_context.jurisdiction_id"
                if oct_spec.get("jurisdiction_id")
                else None
            ),
            "legalEntityType": (
                "verified_oct_context.legal_entity_type"
                if oct_spec.get("legal_entity_type")
                else None
            ),
        }
        unresolved_required = [
            target for target, source in field_sources.items() if source is None
        ]
        unresolved_mappings = [
            {
                "target": "identifier",
                "candidateSource": "platform_entity.code",
                "reason": "canonical_contract_does_not_define_code_as_oct_identifier",
                "required": False,
            },
            {
                "target": "businessSegment",
                "candidateSource": "platform_entity.business_activity",
                "reason": "canonical_contract_does_not_define_business_activity_as_oct_business_segment",
                "required": False,
            },
        ]
        if oct_spec.get("business_segment"):
            unresolved_mappings = [
                item for item in unresolved_mappings if item["target"] != "businessSegment"
            ]
        return {
            "platform": {
                "state": "awaiting_verified_association",
                "ready": False,
                "requiredAssociations": sorted(related_apps),
                "gate": "common_entity_create_associate_readback",
            },
            "applications": {
                "oct": {
                    "state": "awaiting_post_association_readback",
                    "ready": False,
                    "associationPresentInPlan": "OCT" in related_apps,
                    "requiredFields": list(field_sources),
                    "supportedFieldSources": field_sources,
                    "unresolvedRequiredFields": unresolved_required,
                    "unresolvedMappings": unresolved_mappings,
                    "completionMode": "read_then_documented_edit_entities_then_readback",
                    "readCapability": "oct.master_data.entities.get",
                    "writeCapability": "oct.master_data.entities.update",
                },
                "osr": {
                    "state": "awaiting_post_association_readback",
                    "ready": False,
                    "associationPresentInPlan": "OSR" in related_apps,
                    "completionMode": "association_may_satisfy_readiness",
                    "writeCapability": None,
                    "rule": "Only an OSR product readback can mark this gate ready; OCT hydration is never reused.",
                },
            },
            "platformReady": False,
            "applicationsReady": False,
            "overallReady": False,
        }

    @staticmethod
    def _permissions(snapshot: PermissionSnapshot) -> dict[str, Any]:
        human_required = (
            PLATFORM_CLIENT_PERMISSION,
            PLATFORM_ENTITY_PERMISSION,
            OCT_EDIT_ENTITIES_PERMISSION,
            HUMAN_MANAGE_PERMISSION,
        )
        machine_required = (
            PLATFORM_CLIENT_PERMISSION,
            PLATFORM_ENTITY_PERMISSION,
            OCT_EDIT_ENTITIES_PERMISSION,
            MACHINE_ADMIN_READ_PERMISSION,
            MACHINE_ACCESS_READ_PERMISSION,
            MACHINE_ACCESS_MANAGE_PERMISSION,
        )
        machine = {
            item
            for values in snapshot.machine_permissions.values()
            for item in values
        }
        human_missing = [
            item for item in human_required if item not in snapshot.human_permissions
        ]
        machine_missing = [item for item in machine_required if item not in machine]
        return {
            "required": {
                "human": list(human_required),
                "machine": list(machine_required),
            },
            "human": {"complete": not human_missing, "missing": human_missing},
            "machine": {"complete": not machine_missing, "missing": machine_missing},
            "separatePrincipalEvaluation": True,
            "blockers": [
                *(f"human_permission_missing:{item}" for item in human_missing),
                *(f"machine_permission_missing:{item}" for item in machine_missing),
            ],
        }

    @staticmethod
    def _adapter_readiness(adapter: Any, workspace_id: str, tenant_id: str) -> dict[str, Any]:
        try:
            raw = dict(adapter.readiness(workspace_id=workspace_id, tenant_id=tenant_id))
            return {
                "ready": raw.get("ready") is True,
                "blocker": raw.get("blocker"),
                "capabilityId": raw.get("capability_id"),
            }
        except Exception:
            return {"ready": False, "blocker": "capability_readiness_unavailable", "capabilityId": None}

    @staticmethod
    def _bounded_spec(kind: str, value: Mapping[str, Any], *, required: Sequence[str]) -> dict[str, Any]:
        if not isinstance(value, Mapping) or len(value) > 32 or any(_SENSITIVE_KEY.search(str(key)) for key in value):
            raise FirmProvisioningError(f"invalid {kind} specification")
        if any(key not in value for key in required):
            raise FirmProvisioningError(f"{kind} specification is incomplete")
        result = dict(value)
        encoded = json.dumps(result, allow_nan=False, ensure_ascii=False)
        if len(encoded.encode("utf-8")) > 16_384:
            raise FirmProvisioningError(f"{kind} specification is too large")
        for key in required:
            if not isinstance(result[key], str) or not result[key].strip() or len(result[key]) > 256:
                raise FirmProvisioningError(f"invalid {kind} identity field")
        return result

    @staticmethod
    def _verify_object(
        kind: str,
        expected: Mapping[str, Any],
        created: Mapping[str, Any],
        readback: Mapping[str, Any],
    ) -> None:
        if not isinstance(created, Mapping) or not isinstance(readback, Mapping):
            raise FirmProvisioningError(f"{kind} readback contract mismatch")
        object_id = str(readback.get("id") or "")
        if not _ID.fullmatch(object_id) or created.get("id") != object_id:
            raise FirmProvisioningError(f"{kind} readback identity mismatch")
        for key in ("name", "number", "code", "short_name"):
            if key in expected and readback.get(key) != expected[key]:
                raise FirmProvisioningError(f"{kind} readback value mismatch")
        if "related_apps" in expected:
            requested_apps = {str(item) for item in expected.get("related_apps") or []}
            actual_apps = {str(item) for item in readback.get("related_apps") or []}
            if not requested_apps or not requested_apps.issubset(actual_apps):
                raise FirmProvisioningError(
                    f"{kind} product association readback mismatch"
                )
        if readback.get("credentials_or_tokens_returned") is not False:
            raise FirmProvisioningError(f"{kind} readback crossed the secret boundary")

    @staticmethod
    def _verify_oct(
        entity: Mapping[str, Any],
        readback: Mapping[str, Any],
        *,
        require_ready: bool,
    ) -> None:
        entity_id = entity.get("id")
        if (
            not isinstance(readback, Mapping)
            or readback.get("platform_entity_id") != entity_id
            or readback.get("credentials_or_tokens_returned") is not False
            or (require_ready and readback.get("application_ready") is not True)
        ):
            raise FirmProvisioningError("OCT Edit Entities readback did not confirm completion")

    @staticmethod
    def _stage(
        action_id: str,
        readback: Mapping[str, Any],
        *,
        readiness_gate: str | None = None,
        platform_ready: bool | None = None,
        application_ready: bool | None = None,
        state: str = "verified",
        write_capability_id: str | None = None,
        pre_edit_readback_passed: bool | None = None,
        field_mappings: Any = None,
        unresolved_fields: Any = None,
    ) -> dict[str, Any]:
        return {
            "actionId": action_id,
            "state": state,
            "objectId": readback.get("id") or readback.get("platform_entity_id"),
            "readbackPassed": True,
            "readbackCapabilityId": readback.get("capability_id"),
            "writeCapabilityId": write_capability_id,
            "preEditReadbackPassed": pre_edit_readback_passed,
            "readinessGate": readiness_gate,
            "platformReady": platform_ready,
            "applicationReady": application_ready,
            "missingRequiredFields": list(
                readback.get("missing_required_fields") or []
            ),
            "fieldMappings": [
                dict(item)
                for item in (field_mappings or [])
                if isinstance(item, Mapping)
            ],
            "unresolvedFields": [str(item) for item in (unresolved_fields or [])],
            "credentialsOrTokensReturned": False,
        }

    @staticmethod
    def _human_access_stage(
        result: Mapping[str, Any], *, state: str
    ) -> dict[str, Any]:
        evidence = result.get("evidence") or {}
        group = result.get("group") or {}
        return {
            "actionId": "onesource.human_client_visibility.ensure",
            "state": state,
            "objectId": group.get("id"),
            "clientId": result.get("clientId"),
            "readbackPassed": evidence.get("readbackVerified") is True,
            "readbackCapabilityId": (
                "onesource.access_control.group.permissions.list"
                if evidence.get("readbackVerified") is True
                else None
            ),
            "writeCapabilityId": (
                "onesource.access_control.group.permissions.change"
                if int(evidence.get("externalWritesPerformed") or 0) > 0
                else None
            ),
            "readinessGate": "human_client_visibility",
            "platformReady": False,
            "applicationReady": False,
            "scopeDigest": result.get("scopeDigest"),
            "planId": result.get("planId"),
            "blockers": list(result.get("blockers") or []),
            "existingUserAssignmentsChanged": evidence.get(
                "existingUserAssignmentsChanged"
            )
            is True,
            "apiApplicationPermissionsChanged": evidence.get(
                "apiApplicationPermissionsChanged"
            )
            is True,
            "credentialsOrTokensReturned": False,
        }

    @staticmethod
    def _manual_permission_targets(
        config: AppConfig, tenant_id: str
    ) -> list[dict[str, Any]]:
        return [
            {"productId": family.value, "moduleId": None}
            for family, route in sorted(
                config.product_routes.items(), key=lambda item: item[0].value
            )
            if family is not ProductFamily.PLATFORM
            and route.tenant_id == tenant_id
            and PRODUCT_DEFINITIONS[family].agent_josh_enabled
        ]

    @staticmethod
    def _manual_platform_admin_step(
        pending: _PendingManualApiApplicationAccess,
    ) -> dict[str, Any]:
        return {
            "state": "manual_platform_admin_step_required",
            "journey": {
                "phase": "client_access",
                "sequence": 2,
                "previousStage": "platform_client",
                "nextStage": "human_client_visibility",
            },
            "checkpointId": pending.checkpoint_id,
            "scopeDigest": pending.checkpoint_scope_digest,
            "expiresAt": pending.expires_at.astimezone(UTC)
            .isoformat()
            .replace("+00:00", "Z"),
            "clientId": str(pending.client.get("id") or ""),
            "permissionMode": API_APPLICATION_PERMISSION_MODE,
            "requiredPermissionTargets": [
                dict(item) for item in pending.required_permission_targets
            ],
            "applicationReferenceConfigured": bool(
                pending.application_reference_hash
            ),
            "applicationIdentityDetection": (
                "configured_reference_available_for_exact_match"
                if pending.application_reference_hash
                else "operator_must_resolve_workspace_configured_application_exactly"
            ),
            "assignmentChangeAutomationSupported": False,
            "permissionChangeAutomationSupported": False,
            "humanUserOrGroupAccessInScope": False,
            "operatorInstructions": [
                "Resolve the workspace-configured API application exactly in ONESOURCE API Administration.",
                "Inspect the exact client assignment and every listed product/module permission detail.",
                "Complete any required assignment or permission changes in the platform administration UI.",
                "Submit positive assignment and product-specific permission-detail evidence for verified readback.",
            ],
            "stateTransitions": [
                {
                    "from": "awaiting_verified_platform_client",
                    "to": "manual_platform_admin_step_required",
                    "condition": "platform_client_positive_readback_verified",
                },
                {
                    "from": "manual_platform_admin_step_required",
                    "to": "verified",
                    "condition": (
                        "exact_client_assignment_and_exhaustive_product_module_"
                        "permission_detail_evidence_verified"
                    ),
                },
                {
                    "from": "manual_platform_admin_step_required",
                    "to": "manual_platform_admin_evidence_rejected",
                    "condition": "evidence_missing_stale_mismatched_partial_or_non_authoritative",
                },
            ],
            "evidenceRequirements": {
                "method": API_APPLICATION_MANUAL_EVIDENCE_METHOD,
                "preconditionReadPerformed": True,
                "freshObservedAtRequired": True,
                "checkpointAndScopeBindingRequired": True,
                "configurationUnchangedRequired": True,
                "exactApplicationIdentityRequired": True,
                "exactClientAssignmentRequired": True,
                "assignmentEvidenceReferenceRequired": True,
                "productPermissionEvidenceReferenceRequired": True,
                "exactTargetSetRequired": True,
                "permissionCatalogueCompleteRequired": True,
                "permissionSetVerifiedRequired": True,
                "oauthScopesMayProvePermission": False,
                "uiOrGreenDotIndicatorsMayProvePermission": False,
            },
            "blockers": [
                "api_application_assignment_not_yet_verified",
                "exhaustive_product_module_permission_detail_evidence_not_yet_verified",
            ],
            "unblockCondition": (
                "Exact-client assignment and every required product/module permission "
                "detail are positively verified against the unchanged checkpoint scope."
            ),
            "unblocks": [
                "human_client_visibility",
                "platform_entity",
                "osr_readiness_and_provisioning",
                "oct_readiness_and_provisioning",
                "dataflow_readiness_and_provisioning",
            ],
            "downstreamExecutionBlockedUntilVerified": True,
            "credentialsOrTokensReturned": False,
        }

    def _manual_machine_access_result(
        self,
        pending: _PendingManualApiApplicationAccess,
        supplied: Mapping[str, Any],
    ) -> dict[str, Any]:
        evidence = dict(supplied)
        expected_evidence_keys = {
            "checkpointId",
            "scopeDigest",
            "applicationReference",
            "observedAt",
            "preconditionReadPerformed",
            "targetApplicationResolvedExactly",
            "clientAssignmentVerified",
            "assignmentEvidenceReference",
            "permissionCatalogueComplete",
            "permissionSetVerified",
            "positiveReadbackVerified",
            "changeDisposition",
            "operatorCompletedRequiredChanges",
            "productPermissionDetailReadbacks",
            "oauthScopesUsedAsPermissionProof",
            "uiIndicatorsUsedAsPermissionProof",
            "greenDotIndicatorsUsedAsPermissionProof",
        }
        input_shape_valid = set(evidence) == expected_evidence_keys
        checkpoint_scope_bound = bool(
            evidence.get("checkpointId") == pending.checkpoint_id
            and evidence.get("scopeDigest") == pending.checkpoint_scope_digest
        )
        plan = self._plans[pending.ticket.plan_id]
        try:
            current_config = self.config_for_workspace(plan.workspace_id)
            current_platform_route = current_config.product_routes[
                ProductFamily.PLATFORM
            ]
            current_targets = self._manual_permission_targets(
                current_config, current_platform_route.tenant_id
            )
            current_application_reference = str(
                self.api_application_reference_for_workspace(plan.workspace_id)
                or ""
                if self.api_application_reference_for_workspace is not None
                else ""
            ).strip()
            current_application_reference_hash = (
                hashlib.sha256(
                    current_application_reference.encode("utf-8")
                ).hexdigest()
                if current_application_reference
                else None
            )
            checkpoint_configuration_unchanged = bool(
                tuple(current_targets) == pending.required_permission_targets
                and current_application_reference_hash
                == pending.application_reference_hash
            )
        except Exception:
            checkpoint_configuration_unchanged = False
        application_reference = str(evidence.get("applicationReference") or "")
        observed_at = str(evidence.get("observedAt") or "")
        try:
            parsed_observed_at = datetime.fromisoformat(
                observed_at.replace("Z", "+00:00")
            )
            observed_at_valid = (
                parsed_observed_at.tzinfo is not None
                and parsed_observed_at.utcoffset() is not None
                and parsed_observed_at <= self.clock()
            )
        except ValueError:
            observed_at_valid = False
        reference_hash_matches = bool(
            application_reference
            and (
                pending.application_reference_hash is None
                or hashlib.sha256(application_reference.encode("utf-8")).hexdigest()
                == pending.application_reference_hash
            )
        )
        result_evidence = {
            "registeredAdapter": False,
            "canonicalOperationsBound": False,
            "canonicalCapabilityIds": {},
            "inputShapeValid": input_shape_valid,
            "checkpointScopeBound": checkpoint_scope_bound,
            "checkpointConfigurationUnchanged": (
                checkpoint_configuration_unchanged
            ),
            "idempotentPreReadPassed": evidence.get("preconditionReadPerformed")
            is True,
            "targetApplicationResolvedExactly": evidence.get(
                "targetApplicationResolvedExactly"
            )
            is True
            and reference_hash_matches,
            "routedAndEntitledProductsResolved": True,
            "clientAssignmentVerified": evidence.get("clientAssignmentVerified")
            is True,
            "permissionCatalogueComplete": evidence.get(
                "permissionCatalogueComplete"
            )
            is True,
            "permissionSetVerified": evidence.get("permissionSetVerified") is True,
            "positiveReadbackVerified": evidence.get("positiveReadbackVerified")
            is True,
            "requiredPermissionTargets": [
                dict(item) for item in pending.required_permission_targets
            ],
            "productPermissionDetailReadbacks": list(
                evidence.get("productPermissionDetailReadbacks") or []
            ),
            "permissionDetailReadbackAuthority": (
                API_APPLICATION_MANUAL_EVIDENCE_METHOD
            ),
            "changeDisposition": evidence.get("changeDisposition"),
            "operatorCompletedRequiredChanges": evidence.get(
                "operatorCompletedRequiredChanges"
            )
            is True,
            "assignmentEvidenceReference": evidence.get(
                "assignmentEvidenceReference"
            ),
            "observedAt": observed_at if observed_at_valid else None,
            "oauthScopesUsedAsPermissionProof": evidence.get(
                "oauthScopesUsedAsPermissionProof"
            ),
            "uiIndicatorsUsedAsPermissionProof": evidence.get(
                "uiIndicatorsUsedAsPermissionProof"
            ),
            "greenDotIndicatorsUsedAsPermissionProof": evidence.get(
                "greenDotIndicatorsUsedAsPermissionProof"
            ),
            "externalWritesPerformed": 0,
            "credentialsOrTokensReturned": False,
        }
        evidence_digest = hashlib.sha256(
            json.dumps(
                result_evidence,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
                default=str,
            ).encode("utf-8")
        ).hexdigest()
        result_evidence["evidenceDigest"] = evidence_digest
        return {
            "state": "verified",
            "clientId": str(pending.client.get("id") or ""),
            "applicationReference": (
                "sha256:" + hashlib.sha256(
                    application_reference.encode("utf-8")
                ).hexdigest()
                if application_reference
                else None
            ),
            "permissionMode": API_APPLICATION_PERMISSION_MODE,
            "scopeDigest": pending.checkpoint_scope_digest,
            "planId": pending.checkpoint_id,
            "evidence": result_evidence,
            "blockers": [],
        }

    @staticmethod
    def _manual_machine_access_verified(result: Mapping[str, Any]) -> bool:
        evidence = result.get("evidence") or {}
        disposition = evidence.get("changeDisposition")
        change_completed = (
            disposition == "verified_no_change"
            or (
                disposition == "manual_changes_completed"
                and evidence.get("operatorCompletedRequiredChanges") is True
            )
        )
        assignment_reference = str(
            evidence.get("assignmentEvidenceReference") or ""
        )
        return bool(
            result.get("state") == "verified"
            and result.get("permissionMode") == API_APPLICATION_PERMISSION_MODE
            and evidence.get("registeredAdapter") is False
            and evidence.get("canonicalOperationsBound") is False
            and evidence.get("inputShapeValid") is True
            and evidence.get("checkpointScopeBound") is True
            and evidence.get("checkpointConfigurationUnchanged") is True
            and evidence.get("idempotentPreReadPassed") is True
            and evidence.get("targetApplicationResolvedExactly") is True
            and evidence.get("routedAndEntitledProductsResolved") is True
            and evidence.get("clientAssignmentVerified") is True
            and evidence.get("permissionCatalogueComplete") is True
            and evidence.get("permissionSetVerified") is True
            and evidence.get("positiveReadbackVerified") is True
            and change_completed
            and 0 < len(assignment_reference) <= 512
            and evidence.get("observedAt") is not None
            and GovernedFirmOneSourceProvisioning._manual_permission_detail_readbacks_verified(
                result
            )
            and evidence.get("credentialsOrTokensReturned") is False
        )

    @staticmethod
    def _manual_permission_detail_readbacks_verified(
        result: Mapping[str, Any],
    ) -> bool:
        evidence = result.get("evidence") or {}
        required = evidence.get("requiredPermissionTargets")
        readbacks = evidence.get("productPermissionDetailReadbacks")
        client_id = str(result.get("clientId") or "")
        if (
            not client_id
            or not isinstance(required, Sequence)
            or isinstance(required, (str, bytes))
            or not required
            or not isinstance(readbacks, Sequence)
            or isinstance(readbacks, (str, bytes))
            or evidence.get("permissionDetailReadbackAuthority")
            != API_APPLICATION_MANUAL_EVIDENCE_METHOD
            or evidence.get("oauthScopesUsedAsPermissionProof") is not False
            or evidence.get("uiIndicatorsUsedAsPermissionProof") is not False
            or evidence.get("greenDotIndicatorsUsedAsPermissionProof") is not False
        ):
            return False

        def target(item: Any) -> tuple[str, str] | None:
            if not isinstance(item, Mapping) or "moduleId" not in item:
                return None
            product_id = str(item.get("productId") or "")
            module_value = item.get("moduleId")
            module_id = "" if module_value is None else str(module_value)
            if not product_id or len(product_id) > 128 or len(module_id) > 128:
                return None
            return product_id, module_id

        required_targets = [target(item) for item in required]
        readback_targets: list[tuple[str, str] | None] = []
        if any(item is None for item in required_targets) or len(
            set(required_targets)
        ) != len(required_targets):
            return False
        for item in readbacks:
            item_target = target(item)
            readback_targets.append(item_target)
            reference = str(
                item.get("evidenceReference") if isinstance(item, Mapping) else ""
            )
            if (
                not isinstance(item, Mapping)
                or set(item)
                != {
                    "productId",
                    "moduleId",
                    "clientId",
                    "permissionCatalogueComplete",
                    "permissionSetVerified",
                    "positiveReadbackVerified",
                    "evidenceReference",
                }
                or item_target is None
                or str(item.get("clientId") or "") != client_id
                or item.get("permissionCatalogueComplete") is not True
                or item.get("permissionSetVerified") is not True
                or item.get("positiveReadbackVerified") is not True
                or not 0 < len(reference) <= 512
            ):
                return False
        return len(set(readback_targets)) == len(readback_targets) and set(
            readback_targets
        ) == set(required_targets)

    @staticmethod
    def _machine_access_verified(result: Mapping[str, Any]) -> bool:
        evidence = result.get("evidence") or {}
        canonical_ids = GovernedFirmOneSourceProvisioning._canonical_machine_operation_ids(
            evidence.get("canonicalCapabilityIds")
        )
        return bool(
            result.get("state") in {"verified", "verified_no_change"}
            and result.get("permissionMode") == API_APPLICATION_PERMISSION_MODE
            and evidence.get("registeredAdapter") is True
            and evidence.get("canonicalOperationsBound") is True
            and canonical_ids is not None
            and evidence.get("idempotentPreReadPassed") is True
            and evidence.get("targetApplicationResolvedExactly") is True
            and evidence.get("routedAndEntitledProductsResolved") is True
            and evidence.get("clientAssignmentVerified") is True
            and evidence.get("permissionCatalogueComplete") is True
            and evidence.get("permissionSetVerified") is True
            and evidence.get("positiveReadbackVerified") is True
            and GovernedFirmOneSourceProvisioning._product_permission_detail_readbacks_verified(
                result, canonical_ids
            )
            and evidence.get("credentialsOrTokensReturned") is False
        )

    @staticmethod
    def _product_permission_detail_readbacks_verified(
        result: Mapping[str, Any], canonical_ids: Mapping[str, str] | None
    ) -> bool:
        evidence = result.get("evidence") or {}
        required = evidence.get("requiredPermissionTargets")
        readbacks = evidence.get("productPermissionDetailReadbacks")
        client_id = str(result.get("clientId") or "")
        if (
            canonical_ids is None
            or not client_id
            or not isinstance(required, Sequence)
            or isinstance(required, (str, bytes))
            or not required
            or not isinstance(readbacks, Sequence)
            or isinstance(readbacks, (str, bytes))
            or evidence.get("permissionDetailReadbackAuthority")
            != "canonical_openapi_registered_adapter"
            or evidence.get("oauthScopesUsedAsPermissionProof") is not False
            or evidence.get("uiIndicatorsUsedAsPermissionProof") is not False
            or evidence.get("greenDotIndicatorsUsedAsPermissionProof") is not False
        ):
            return False

        def target(item: Any) -> tuple[str, str] | None:
            if not isinstance(item, Mapping) or "moduleId" not in item:
                return None
            product_id = str(item.get("productId") or "")
            module_value = item.get("moduleId")
            module_id = "" if module_value is None else str(module_value)
            if not product_id or len(product_id) > 128 or len(module_id) > 128:
                return None
            return product_id, module_id

        required_targets = [target(item) for item in required]
        if any(item is None for item in required_targets) or len(
            set(required_targets)
        ) != len(required_targets):
            return False

        readback_targets: list[tuple[str, str] | None] = []
        for item in readbacks:
            readback_target = target(item)
            readback_targets.append(readback_target)
            if (
                readback_target is None
                or str(item.get("clientId") or "") != client_id
                or item.get("permissionCatalogueComplete") is not True
                or item.get("permissionSetVerified") is not True
                or item.get("positiveReadbackVerified") is not True
                or not re.fullmatch(
                    r"tr-public:[0-9a-f]{64}",
                    str(item.get("canonicalCapabilityId") or ""),
                )
            ):
                return False
        return len(set(readback_targets)) == len(readback_targets) and set(
            readback_targets
        ) == set(required_targets)

    @staticmethod
    def _api_application_access_stage(
        result: Mapping[str, Any], *, state: str
    ) -> dict[str, Any]:
        evidence = result.get("evidence") or {}
        canonical_ids = GovernedFirmOneSourceProvisioning._canonical_machine_operation_ids(
            evidence.get("canonicalCapabilityIds")
        )
        manual_evidence = (
            evidence.get("permissionDetailReadbackAuthority")
            == API_APPLICATION_MANUAL_EVIDENCE_METHOD
        )
        product_readback_passed = (
            GovernedFirmOneSourceProvisioning._manual_permission_detail_readbacks_verified(
                result
            )
            if manual_evidence
            else GovernedFirmOneSourceProvisioning._product_permission_detail_readbacks_verified(
                result, canonical_ids
            )
        )
        required_targets = evidence.get("requiredPermissionTargets")
        detail_readbacks = evidence.get("productPermissionDetailReadbacks")
        return {
            "actionId": API_APPLICATION_CLIENT_ACCESS_ACTION_ID,
            "state": state,
            "clientId": result.get("clientId"),
            "applicationReference": result.get("applicationReference"),
            "permissionMode": API_APPLICATION_PERMISSION_MODE,
            "readbackPassed": (
                GovernedFirmOneSourceProvisioning._manual_machine_access_verified(
                    result
                )
                if manual_evidence
                else evidence.get("positiveReadbackVerified") is True
                and product_readback_passed
            ),
            "idempotentPreReadPassed": evidence.get("idempotentPreReadPassed")
            is True,
            "clientAssignmentVerified": evidence.get("clientAssignmentVerified")
            is True,
            "permissionCatalogueComplete": evidence.get(
                "permissionCatalogueComplete"
            )
            is True,
            "permissionSetVerified": evidence.get("permissionSetVerified") is True,
            "productPermissionDetailReadbacksVerified": product_readback_passed,
            "requiredPermissionTargetCount": (
                len(required_targets)
                if isinstance(required_targets, Sequence)
                and not isinstance(required_targets, (str, bytes))
                else 0
            ),
            "verifiedPermissionTargetCount": (
                len(detail_readbacks)
                if product_readback_passed
                and isinstance(detail_readbacks, Sequence)
                and not isinstance(detail_readbacks, (str, bytes))
                else 0
            ),
            "oauthScopesUsedAsPermissionProof": evidence.get(
                "oauthScopesUsedAsPermissionProof"
            ),
            "uiIndicatorsUsedAsPermissionProof": evidence.get(
                "uiIndicatorsUsedAsPermissionProof"
            ),
            "greenDotIndicatorsUsedAsPermissionProof": evidence.get(
                "greenDotIndicatorsUsedAsPermissionProof"
            ),
            "verificationMethod": evidence.get(
                "permissionDetailReadbackAuthority"
            ),
            "manualPlatformAdminStepRequired": state
            in {
                "manual_platform_admin_step_required",
                "manual_platform_admin_evidence_rejected",
            },
            "automatedAssignmentOrPermissionChangeSupported": evidence.get(
                "automatedAssignmentOrPermissionChangeSupported"
            )
            is True,
            "evidenceDigest": evidence.get("evidenceDigest"),
            "registeredAdapter": evidence.get("registeredAdapter") is True,
            "canonicalOperationsBound": evidence.get("canonicalOperationsBound")
            is True,
            "canonicalCapabilityIds": canonical_ids or {},
            "scopeDigest": result.get("scopeDigest"),
            "planId": result.get("planId"),
            "readinessGate": "api_application_client_access",
            "platformReady": False,
            "applicationReady": False,
            "blockers": list(result.get("blockers") or []),
            "credentialsOrTokensReturned": False,
        }

    @staticmethod
    def _canonical_machine_operation_ids(value: Any) -> dict[str, str] | None:
        if not isinstance(value, Mapping) or set(value) != set(
            API_APPLICATION_REQUIRED_OPERATION_ROLES
        ):
            return None
        result = {str(key): str(item) for key, item in value.items()}
        if any(
            not re.fullmatch(r"tr-public:[0-9a-f]{64}", capability_id)
            for capability_id in result.values()
        ):
            return None
        return result

    @staticmethod
    def _digest(plan: _Plan) -> str:
        return firm_provisioning_scope_digest(
            workspace_id=plan.workspace_id,
            client_spec=plan.client_spec,
            entity_spec=plan.entity_spec,
            oct_spec=plan.oct_spec,
        )

    def _outcome(
        self,
        ticket: _Ticket,
        state: str,
        success: bool,
        gates: Mapping[str, Any],
        stages: Sequence[Mapping[str, Any]],
        writes: int,
    ) -> dict[str, Any]:
        stage_records = [dict(item) for item in stages]
        platform_ready = any(item.get("platformReady") is True for item in stage_records)
        oct_application_ready = any(
            item.get("readinessGate") == "application"
            and item.get("applicationReady") is True
            for item in stage_records
        )
        plan = self._plans[ticket.plan_id]
        osr_requested = "OSR" in {
            str(item).strip().upper()
            for item in plan.entity_spec.get("related_apps") or []
        }
        osr_ready = not osr_requested
        outcome = {
            "schemaVersion": FIRM_PROVISIONING_SCHEMA_VERSION,
            "actionId": FIRM_PROVISIONING_ACTION_ID,
            "ticketId": ticket.ticket_id,
            "state": state,
            "success": success,
            "scopeDigest": ticket.scope_digest,
            "approvalGrantId": ticket.approval_grant_id,
            "gatesRechecked": True,
            "gateEvidence": {
                product: item.get("liveEvidenceId")
                for product, item in gates.get("products", {}).items()
            },
            "stages": stage_records,
            "externalWritesAttempted": writes,
            "allReadbacksPassed": success
            and bool(stage_records)
            and all(item.get("readbackPassed") is True for item in stage_records),
            "readinessGates": {
                "platform": {
                    "ready": platform_ready,
                    "state": "verified" if platform_ready else "not_verified",
                },
                "applications": {
                    "oct": {
                        "ready": oct_application_ready,
                        "state": "verified" if oct_application_ready else "not_verified",
                    },
                    "osr": {
                        "ready": osr_ready,
                        "state": (
                            "readback_required"
                            if osr_requested
                            else "not_in_scope"
                        ),
                        "completionMode": "association_may_satisfy_readiness",
                    },
                },
                "platformReady": platform_ready,
                "applicationsReady": oct_application_ready and osr_ready,
                "overallReady": (
                    success and platform_ready and oct_application_ready and osr_ready
                ),
            },
            "credentialsOrTokensReturned": False,
            "personaOrCommanderAuthorityUsed": False,
        }
        if self.activity_sink is not None:
            try:
                self.activity_sink.append({
                    "schemaVersion": 1,
                    "eventType": "onesource.firm_provisioning.executed",
                    "actor": {"subject": ticket.principal_subject, "principalType": "human"},
                    "actionId": FIRM_PROVISIONING_ACTION_ID,
                    "outcome": state,
                    "success": success,
                    "scopeDigest": ticket.scope_digest,
                    "verifiedStageCount": len(stages),
                    "containsResultValues": False,
                    "containsCredentials": False,
                    "personaOrCommanderAuthorityUsed": False,
                })
            except Exception:
                pass
        return outcome
