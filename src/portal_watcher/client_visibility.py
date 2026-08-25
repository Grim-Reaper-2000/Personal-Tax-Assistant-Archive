"""Governed ONESOURCE human client-visibility administration.

Human user/group visibility is deliberately separate from API-application access.
This coordinator owns policy, approval, idempotency and readback.  A deployment
adapter owns the canonical Administration and Access Control transports; no raw
URL, credential, tenant or operation is caller selectable.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Callable, Mapping, Protocol, Sequence

from .website_security import AuthenticatedPrincipal, HostAuthorizer


CLIENT_VISIBILITY_SCHEMA_VERSION = 1
CLIENT_VISIBILITY_SKILL_ID = "onesource.client_visibility.admin"
CLIENT_VISIBILITY_ACTION_ID = "onesource.human_client_visibility.change"

HUMAN_READ_PERMISSION = "onesource.client_visibility.read"
HUMAN_MANAGE_PERMISSION = "onesource.client_visibility.manage"
MACHINE_ADMIN_READ_PERMISSION = "onesource.administration.users_groups.read"
MACHINE_ACCESS_READ_PERMISSION = "onesource.access_control.client_visibility.read"
MACHINE_ACCESS_MANAGE_PERMISSION = "onesource.access_control.client_visibility.manage"

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@:-]{0,254}")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_SENSITIVE = re.compile(
    r"(?:authorization|token|secret|password|credential|api[-_]?key)", re.I
)


CANONICAL_OPERATIONS: tuple[dict[str, Any], ...] = (
    {
        "actionId": "onesource.administration.users.search",
        "service": "ONESOURCE Administration - Users / Groups / Clients",
        "method": "GET",
        "path": "/v2/users",
        "effect": "read",
        "purpose": "Search users by the canonical SCIM/TR Account-capable operation.",
    },
    {
        "actionId": "onesource.administration.groups.search",
        "service": "ONESOURCE Administration - Users / Groups / Clients",
        "method": "GET",
        "path": "/groups",
        "effect": "read",
        "purpose": "List or filter organisation groups.",
    },
    {
        "actionId": "onesource.access_control.client.assigned_users.list",
        "service": "ONESOURCE Access Control",
        "method": "GET",
        "path": "/clients/{id}/assigned-users",
        "effect": "read",
        "purpose": "Inspect users with visibility of a selected client.",
    },
    {
        "actionId": "onesource.access_control.client.assigned_groups.list",
        "service": "ONESOURCE Access Control",
        "method": "GET",
        "path": "/clients/{id}/assigned-groups",
        "effect": "read",
        "purpose": "Inspect groups with visibility of a selected client.",
    },
    {
        "actionId": "onesource.access_control.user.assigned_clients.list",
        "service": "ONESOURCE Access Control",
        "method": "GET",
        "path": "/users/{universalId}/assigned-clients",
        "effect": "read",
        "purpose": "Verify the selected user's assigned clients.",
    },
    {
        "actionId": "onesource.access_control.user.clients.change",
        "service": "ONESOURCE Access Control",
        "method": "PATCH",
        "path": "/users/{universalId}/clients",
        "requestSchema": "MapClientOperation[]",
        "effect": "write",
        "purpose": "Add or remove a client mapping for a human user.",
    },
    {
        "actionId": "onesource.access_control.group.assigned_clients.list",
        "service": "ONESOURCE Access Control",
        "method": "GET",
        "path": "/groups/{id}/assigned-clients",
        "effect": "read",
        "purpose": "Verify the selected group's assigned clients.",
    },
    {
        "actionId": "onesource.access_control.group.clients.change",
        "service": "ONESOURCE Access Control",
        "method": "PATCH",
        "path": "/groups/{id}/clients",
        "requestSchema": "MapClientOperation[]",
        "effect": "write",
        "purpose": "Add or remove a client mapping for a group.",
    },
    {
        "actionId": "onesource.access_control.group.assigned_users.list",
        "service": "ONESOURCE Access Control",
        "method": "GET",
        "path": "/groups/{id}/assigned-users",
        "effect": "read",
        "purpose": "Inspect group membership without changing it during client onboarding.",
    },
    {
        "actionId": "onesource.access_control.products.list",
        "service": "ONESOURCE Access Control",
        "method": "GET",
        "path": "/products",
        "effect": "read",
        "purpose": "Enumerate purchased products for complete Administrator-group coverage.",
    },
    {
        "actionId": "onesource.access_control.group.assigned_products.list",
        "service": "ONESOURCE Access Control",
        "method": "GET",
        "path": "/groups/{id}/assigned-products",
        "effect": "read",
        "purpose": "Inspect products currently assigned to the Administrator group.",
    },
    {
        "actionId": "onesource.access_control.group.products.change",
        "service": "ONESOURCE Access Control",
        "method": "PATCH",
        "path": "/groups/{id}/assigned-products/bulk",
        "requestSchema": "MapProductOperation[]",
        "effect": "write",
        "purpose": "Assign missing purchased products to the Administrator group.",
    },
    {
        "actionId": "onesource.access_control.group.permissions.list",
        "service": "ONESOURCE Access Control",
        "method": "GET",
        "path": "/groups/{id}/permissions",
        "effect": "read",
        "purpose": "Inspect product permissions for the group and selected client.",
    },
    {
        "actionId": "onesource.access_control.group.permissions.change",
        "service": "ONESOURCE Access Control",
        "method": "PATCH",
        "path": "/groups/{id}/permissions",
        "requestSchema": "PatchPermissionOperation[]",
        "effect": "write",
        "purpose": "Enable canonical permission paths for the group, product and client.",
    },
)


class ClientVisibilityError(ValueError):
    """Safe failure at the client-visibility administration boundary."""


class ClientVisibilityCapability(Protocol):
    """Deployment seam backed only by the pinned canonical platform APIs."""

    def readiness(self, *, route: "ClientVisibilityRoute") -> Mapping[str, Any]: ...

    def search_users(
        self, *, route: "ClientVisibilityRoute", query: str, limit: int
    ) -> Sequence[Mapping[str, Any]]: ...

    def search_groups(
        self, *, route: "ClientVisibilityRoute", query: str, limit: int
    ) -> Sequence[Mapping[str, Any]]: ...

    def read_client_access(
        self, *, route: "ClientVisibilityRoute", client_id: str
    ) -> Mapping[str, Sequence[Mapping[str, Any]]]: ...

    def read_subject_clients(
        self,
        *,
        route: "ClientVisibilityRoute",
        subject_kind: str,
        subject_id: str,
    ) -> Sequence[Mapping[str, Any]]: ...

    def patch_subject_clients(
        self,
        *,
        route: "ClientVisibilityRoute",
        subject_kind: str,
        subject_id: str,
        operation: str,
        client_id: str,
    ) -> Mapping[str, Any]: ...

    def list_products(
        self, *, route: "ClientVisibilityRoute"
    ) -> Sequence[Mapping[str, Any]]: ...

    def read_group_products(
        self, *, route: "ClientVisibilityRoute", group_id: str
    ) -> Sequence[Mapping[str, Any]]: ...

    def read_group_permissions(
        self,
        *,
        route: "ClientVisibilityRoute",
        group_id: str,
        product_id: str,
        client_id: str,
    ) -> Sequence[Mapping[str, Any]]: ...

    def patch_group_products(
        self,
        *,
        route: "ClientVisibilityRoute",
        group_id: str,
        operations: Sequence[Mapping[str, str]],
    ) -> Mapping[str, Any]: ...

    def patch_group_permissions(
        self,
        *,
        route: "ClientVisibilityRoute",
        group_id: str,
        operations: Sequence[Mapping[str, str]],
    ) -> Mapping[str, Any]: ...


@dataclass(frozen=True)
class ClientVisibilityRoute:
    workspace_id: str
    workspace_kind: str
    workspace_configuration_version: str
    workspace_product_route_id: str
    tenant_id: str
    region: str
    designation: str

    def __post_init__(self) -> None:
        values = (
            self.workspace_id,
            self.workspace_configuration_version,
            self.workspace_product_route_id,
            self.tenant_id,
            self.region,
            self.designation,
        )
        if self.workspace_kind != "firm_engagement" or any(
            not _IDENTIFIER.fullmatch(value) for value in values
        ):
            raise ValueError("a server-owned firm workspace route is required")


@dataclass(frozen=True)
class ClientVisibilityDeploymentPolicy:
    """Writes fail closed unless an exact deployment allowlist enables them."""

    global_write_enabled: bool = False
    enabled_designations: tuple[str, ...] = ("demo", "test")
    workspace_allowlist: tuple[str, ...] = ()
    tenant_allowlist: tuple[str, ...] = ()

    def allows(self, route: ClientVisibilityRoute) -> bool:
        return bool(
            self.global_write_enabled
            and route.designation in self.enabled_designations
            and route.workspace_id in self.workspace_allowlist
            and route.tenant_id in self.tenant_allowlist
        )


@dataclass(frozen=True)
class ClientVisibilityApproval:
    grant_id: str
    scope_digest: str
    principal_subject: str
    expires_at: datetime
    action_id: str = CLIENT_VISIBILITY_ACTION_ID
    single_use: bool = True

    def __post_init__(self) -> None:
        if (
            not _IDENTIFIER.fullmatch(self.grant_id)
            or not _DIGEST.fullmatch(self.scope_digest)
            or not self.principal_subject
            or self.action_id != CLIENT_VISIBILITY_ACTION_ID
            or not self.single_use
            or self.expires_at.tzinfo is None
            or self.expires_at.utcoffset() is None
        ):
            raise ValueError("client visibility approval is invalid")


@dataclass(frozen=True)
class _ChangePlan:
    plan_id: str
    principal_subject: str
    route: ClientVisibilityRoute
    subject_kind: str
    subject_id: str
    client_id: str
    operation: str
    scope_digest: str


@dataclass(frozen=True)
class _GroupAccessPlan:
    plan_id: str
    principal_subject: str
    route: ClientVisibilityRoute
    resource_kind: str
    group_id: str
    product_id: str
    client_id: str | None
    operation: str
    permission_path: str | None
    scope_digest: str


def client_visibility_scope_digest(
    *,
    route: ClientVisibilityRoute,
    subject_kind: str,
    subject_id: str,
    client_id: str,
    operation: str,
) -> str:
    encoded = json.dumps(
        {
            "action_id": CLIENT_VISIBILITY_ACTION_ID,
            "workspace_id": route.workspace_id,
            "workspace_configuration_version": route.workspace_configuration_version,
            "workspace_product_route_id": route.workspace_product_route_id,
            "tenant_id": route.tenant_id,
            "subject_kind": subject_kind,
            "subject_id": subject_id,
            "client_id": client_id,
            "operation": operation,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class GovernedClientVisibilityAdministration:
    """List, inspect, prepare, approve, mutate, read back and evidence access."""

    def __init__(
        self,
        *,
        authorizer: HostAuthorizer,
        capability: ClientVisibilityCapability | None = None,
        deployment_policy: ClientVisibilityDeploymentPolicy | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.authorizer = authorizer
        self.capability = capability
        self.deployment_policy = deployment_policy or ClientVisibilityDeploymentPolicy()
        self.clock = clock or (lambda: datetime.now(UTC))
        self._plans: dict[str, _ChangePlan] = {}
        self._group_access_plans: dict[str, _GroupAccessPlan] = {}
        self._used_plans: set[str] = set()
        self._used_approvals: set[str] = set()

    def catalogue(self) -> dict[str, Any]:
        configured = self.capability is not None
        return {
            "schemaVersion": CLIENT_VISIBILITY_SCHEMA_VERSION,
            "skillId": CLIENT_VISIBILITY_SKILL_ID,
            "configured": configured,
            "globalWriteDefaultEnabled": False,
            "writeEnabledForAnyRoute": self.deployment_policy.global_write_enabled,
            "humanVisibilitySeparateFromApiApplicationPermissions": True,
            "callerSelectableTransport": False,
            "otpClassicAccessManagementUsed": False,
            "operations": [
                {
                    **operation,
                    "configured": configured,
                    "available": configured and operation["effect"] == "read",
                    "routePolicyEvaluationRequired": operation["effect"] == "write",
                    "approvalRequired": operation["effect"] == "write",
                    "positiveReadbackRequired": operation["effect"] == "write",
                }
                for operation in CANONICAL_OPERATIONS
            ],
            "deploymentSeam": (
                None if configured else "canonical_client_visibility_adapter_not_configured"
            ),
        }

    def search_users(
        self,
        principal: AuthenticatedPrincipal,
        *,
        route: ClientVisibilityRoute,
        query: str = "",
        limit: int = 50,
    ) -> dict[str, Any]:
        self._require_permissions(
            principal, HUMAN_READ_PERMISSION, (MACHINE_ADMIN_READ_PERMISSION,)
        )
        capability = self._require_capability()
        self._require_read_ready(capability, route)
        bounded_query, bounded_limit = self._search_inputs(query, limit)
        rows = capability.search_users(
            route=route, query=bounded_query, limit=bounded_limit
        )
        return self._read_result("users", rows, route)

    def search_groups(
        self,
        principal: AuthenticatedPrincipal,
        *,
        route: ClientVisibilityRoute,
        query: str = "",
        limit: int = 50,
    ) -> dict[str, Any]:
        self._require_permissions(
            principal, HUMAN_READ_PERMISSION, (MACHINE_ADMIN_READ_PERMISSION,)
        )
        capability = self._require_capability()
        self._require_read_ready(capability, route)
        bounded_query, bounded_limit = self._search_inputs(query, limit)
        rows = capability.search_groups(
            route=route, query=bounded_query, limit=bounded_limit
        )
        return self._read_result("groups", rows, route)

    def inspect_client_access(
        self,
        principal: AuthenticatedPrincipal,
        *,
        route: ClientVisibilityRoute,
        client_id: str,
    ) -> dict[str, Any]:
        self._require_permissions(
            principal, HUMAN_READ_PERMISSION, (MACHINE_ACCESS_READ_PERMISSION,)
        )
        bounded_client = self._identifier("client", client_id)
        capability = self._require_capability()
        self._require_read_ready(capability, route)
        raw = capability.read_client_access(
            route=route, client_id=bounded_client
        )
        users = self._bounded_rows(raw.get("users") or ())
        groups = self._bounded_rows(raw.get("groups") or ())
        return {
            "schemaVersion": CLIENT_VISIBILITY_SCHEMA_VERSION,
            "state": "readback_complete",
            "workspaceId": route.workspace_id,
            "tenantId": route.tenant_id,
            "clientId": bounded_client,
            "users": users,
            "groups": groups,
            "evidence": {
                "readCapabilityIds": [
                    "onesource.access_control.client.assigned_users.list",
                    "onesource.access_control.client.assigned_groups.list",
                ],
                "positiveReadback": True,
            },
        }

    def inspect_subject_clients(
        self,
        principal: AuthenticatedPrincipal,
        *,
        route: ClientVisibilityRoute,
        subject_kind: str,
        subject_id: str,
    ) -> dict[str, Any]:
        self._require_permissions(
            principal, HUMAN_READ_PERMISSION, (MACHINE_ACCESS_READ_PERMISSION,)
        )
        subject = str(subject_kind).casefold()
        if subject not in {"user", "group"}:
            raise ClientVisibilityError(
                "client visibility subject must be a human user or group"
            )
        identifier = self._identifier(subject, subject_id)
        capability = self._require_capability()
        self._require_read_ready(capability, route)
        rows = capability.read_subject_clients(
            route=route, subject_kind=subject, subject_id=identifier
        )
        return self._read_result("assigned_clients", rows, route)

    def list_products(
        self,
        principal: AuthenticatedPrincipal,
        *,
        route: ClientVisibilityRoute,
    ) -> dict[str, Any]:
        self._require_permissions(
            principal, HUMAN_READ_PERMISSION, (MACHINE_ACCESS_READ_PERMISSION,)
        )
        capability = self._require_capability()
        self._require_read_ready(capability, route)
        return self._read_result(
            "products", capability.list_products(route=route), route
        )

    def inspect_group_products(
        self,
        principal: AuthenticatedPrincipal,
        *,
        route: ClientVisibilityRoute,
        group_id: str,
    ) -> dict[str, Any]:
        self._require_permissions(
            principal, HUMAN_READ_PERMISSION, (MACHINE_ACCESS_READ_PERMISSION,)
        )
        group = self._identifier("group", group_id)
        capability = self._require_capability()
        self._require_read_ready(capability, route)
        return self._read_result(
            "assigned_products",
            capability.read_group_products(route=route, group_id=group),
            route,
        )

    def inspect_group_permissions(
        self,
        principal: AuthenticatedPrincipal,
        *,
        route: ClientVisibilityRoute,
        group_id: str,
        product_id: str,
        client_id: str,
    ) -> dict[str, Any]:
        self._require_permissions(
            principal, HUMAN_READ_PERMISSION, (MACHINE_ACCESS_READ_PERMISSION,)
        )
        group = self._identifier("group", group_id)
        product = self._identifier("product", product_id)
        client = self._client_target(client_id)
        capability = self._require_capability()
        self._require_read_ready(capability, route)
        return self._read_result(
            "permissions",
            capability.read_group_permissions(
                route=route,
                group_id=group,
                product_id=product,
                client_id=client,
            ),
            route,
        )

    def plan_group_product_change(
        self,
        principal: AuthenticatedPrincipal,
        *,
        route: ClientVisibilityRoute,
        group_id: str,
        product_id: str,
        operation: str,
    ) -> dict[str, Any]:
        group = self._identifier("group", group_id)
        product = self._identifier("product", product_id)
        op = self._operation(operation)
        return self._plan_group_access_change(
            principal,
            route=route,
            resource_kind="product",
            group_id=group,
            product_id=product,
            client_id=None,
            operation=op,
            permission_path=None,
        )

    def plan_group_permission_change(
        self,
        principal: AuthenticatedPrincipal,
        *,
        route: ClientVisibilityRoute,
        group_id: str,
        product_id: str,
        container_identifier: str,
        permission_identifier: str,
        client_id: str,
        operation: str,
    ) -> dict[str, Any]:
        group = self._identifier("group", group_id)
        product = self._identifier("product", product_id)
        container = self._identifier("permission container", container_identifier)
        permission = self._identifier("permission", permission_identifier)
        client = self._client_target(client_id)
        op = self._operation(operation)
        return self._plan_group_access_change(
            principal,
            route=route,
            resource_kind="permission",
            group_id=group,
            product_id=product,
            client_id=client,
            operation=op,
            permission_path=f"/{product}/{container}/{permission}/{client}",
        )

    def execute_group_access_change(
        self,
        principal: AuthenticatedPrincipal,
        *,
        plan_id: str,
        approval: ClientVisibilityApproval,
    ) -> dict[str, Any]:
        plan = self._group_access_plans.get(plan_id)
        if plan is None or plan_id in self._used_plans:
            raise ClientVisibilityError("client visibility plan is unknown or consumed")
        if (
            principal.subject != plan.principal_subject
            or approval.principal_subject != plan.principal_subject
            or approval.scope_digest != plan.scope_digest
            or approval.grant_id in self._used_approvals
            or approval.expires_at <= self.clock()
        ):
            raise ClientVisibilityError("client visibility approval scope is invalid")
        self._require_permissions(
            principal,
            HUMAN_MANAGE_PERMISSION,
            (MACHINE_ACCESS_READ_PERMISSION, MACHINE_ACCESS_MANAGE_PERMISSION),
        )
        capability = self._require_capability()
        readiness = self._readiness(capability, plan.route)
        if readiness["blockers"] or not self.deployment_policy.allows(plan.route):
            raise ClientVisibilityError("client visibility route is no longer write-ready")
        self._used_plans.add(plan_id)
        self._used_approvals.add(approval.grant_id)
        assigned_before = self._group_access_assigned(capability, plan)
        desired = plan.operation == "add"
        if assigned_before == desired:
            return self._group_access_result(
                plan, "verified_no_change", (), 0, True
            )
        if plan.resource_kind == "product":
            receipt = capability.patch_group_products(
                route=plan.route,
                group_id=plan.group_id,
                operations=({"op": plan.operation, "productId": plan.product_id},),
            )
        else:
            assert plan.permission_path is not None
            receipt = capability.patch_group_permissions(
                route=plan.route,
                group_id=plan.group_id,
                operations=({"op": plan.operation, "path": plan.permission_path},),
            )
        self._reject_sensitive(receipt)
        try:
            status = int(receipt.get("httpStatus"))
        except (TypeError, ValueError):
            status = None
        assigned_after = self._group_access_assigned(capability, plan)
        readback_matches = assigned_after == desired
        if status == 207:
            blockers = ("partial_success_requires_item_level_review",)
        elif status != 204:
            blockers = ("canonical_patch_did_not_return_204",)
        elif not readback_matches:
            blockers = ("group_access_readback_mismatch",)
        else:
            blockers = ()
        return self._group_access_result(
            plan,
            "verified" if not blockers else "verification_failed",
            blockers,
            1,
            not blockers,
            http_status=status,
        )

    def plan_change(
        self,
        principal: AuthenticatedPrincipal,
        *,
        route: ClientVisibilityRoute,
        subject_kind: str,
        subject_id: str,
        client_id: str,
        operation: str,
    ) -> dict[str, Any]:
        self._require_permissions(
            principal,
            HUMAN_MANAGE_PERMISSION,
            (MACHINE_ACCESS_READ_PERMISSION, MACHINE_ACCESS_MANAGE_PERMISSION),
        )
        subject, subject_value, client, op = self._change_inputs(
            subject_kind, subject_id, client_id, operation
        )
        capability = self._require_capability()
        readiness = self._readiness(capability, route)
        current = self._bounded_rows(
            capability.read_subject_clients(
                route=route, subject_kind=subject, subject_id=subject_value
            )
        )
        assigned = self._contains_identifier(current, client)
        desired = op == "add"
        digest = client_visibility_scope_digest(
            route=route,
            subject_kind=subject,
            subject_id=subject_value,
            client_id=client,
            operation=op,
        )
        blockers = [
            *readiness["blockers"],
            *(
                []
                if self.deployment_policy.allows(route)
                else ["global_or_route_write_policy_disabled"]
            ),
        ]
        if assigned == desired:
            return self._change_result(
                state="verified_no_change",
                route=route,
                subject_kind=subject,
                subject_id=subject_value,
                client_id=client,
                operation=op,
                digest=digest,
                plan_id=None,
                blockers=[],
                external_writes=0,
                readback_verified=True,
            )
        if blockers:
            return self._change_result(
                state="blocked",
                route=route,
                subject_kind=subject,
                subject_id=subject_value,
                client_id=client,
                operation=op,
                digest=digest,
                plan_id=None,
                blockers=blockers,
                external_writes=0,
                readback_verified=False,
            )
        plan_id = secrets.token_urlsafe(24)
        self._plans[plan_id] = _ChangePlan(
            plan_id,
            principal.subject,
            route,
            subject,
            subject_value,
            client,
            op,
            digest,
        )
        return self._change_result(
            state="awaiting_exact_scope_approval",
            route=route,
            subject_kind=subject,
            subject_id=subject_value,
            client_id=client,
            operation=op,
            digest=digest,
            plan_id=plan_id,
            blockers=[],
            external_writes=0,
            readback_verified=False,
        )

    def execute_change(
        self,
        principal: AuthenticatedPrincipal,
        *,
        plan_id: str,
        approval: ClientVisibilityApproval,
    ) -> dict[str, Any]:
        plan = self._plans.get(plan_id)
        if plan is None or plan_id in self._used_plans:
            raise ClientVisibilityError("client visibility plan is unknown or consumed")
        if (
            principal.subject != plan.principal_subject
            or approval.principal_subject != plan.principal_subject
            or approval.scope_digest != plan.scope_digest
            or approval.grant_id in self._used_approvals
            or approval.expires_at <= self.clock()
        ):
            raise ClientVisibilityError("client visibility approval scope is invalid")
        self._require_permissions(
            principal,
            HUMAN_MANAGE_PERMISSION,
            (MACHINE_ACCESS_READ_PERMISSION, MACHINE_ACCESS_MANAGE_PERMISSION),
        )
        capability = self._require_capability()
        readiness = self._readiness(capability, plan.route)
        if readiness["blockers"] or not self.deployment_policy.allows(plan.route):
            raise ClientVisibilityError("client visibility route is no longer write-ready")
        self._used_plans.add(plan_id)
        self._used_approvals.add(approval.grant_id)

        before = self._bounded_rows(
            capability.read_subject_clients(
                route=plan.route,
                subject_kind=plan.subject_kind,
                subject_id=plan.subject_id,
            )
        )
        desired = plan.operation == "add"
        if self._contains_identifier(before, plan.client_id) == desired:
            return self._change_result(
                state="verified_no_change",
                route=plan.route,
                subject_kind=plan.subject_kind,
                subject_id=plan.subject_id,
                client_id=plan.client_id,
                operation=plan.operation,
                digest=plan.scope_digest,
                plan_id=plan_id,
                blockers=[],
                external_writes=0,
                readback_verified=True,
            )

        receipt = capability.patch_subject_clients(
            route=plan.route,
            subject_kind=plan.subject_kind,
            subject_id=plan.subject_id,
            operation=plan.operation,
            client_id=plan.client_id,
        )
        self._reject_sensitive(receipt)
        try:
            receipt_status = int(receipt.get("httpStatus"))
        except (TypeError, ValueError):
            receipt_status = None
        after = self._bounded_rows(
            capability.read_subject_clients(
                route=plan.route,
                subject_kind=plan.subject_kind,
                subject_id=plan.subject_id,
            )
        )
        readback_matches = self._contains_identifier(after, plan.client_id) == desired
        verified = receipt_status == 204 and readback_matches
        if receipt_status == 207:
            blockers = ["partial_success_requires_item_level_review"]
        elif receipt_status != 204:
            blockers = ["canonical_patch_did_not_return_204"]
        elif not readback_matches:
            blockers = ["assigned_clients_readback_mismatch"]
        else:
            blockers = []
        result = self._change_result(
            state="verified" if verified else "verification_failed",
            route=plan.route,
            subject_kind=plan.subject_kind,
            subject_id=plan.subject_id,
            client_id=plan.client_id,
            operation=plan.operation,
            digest=plan.scope_digest,
            plan_id=plan_id,
            blockers=blockers,
            external_writes=1,
            readback_verified=verified,
        )
        result["evidence"]["adapterReceipt"] = {
            "bounded": True,
            "outcome": str(receipt.get("outcome") or "returned"),
            "httpStatus": receipt_status,
            "partialSuccessAccepted": False,
        }
        return result

    def _plan_group_access_change(
        self,
        principal: AuthenticatedPrincipal,
        *,
        route: ClientVisibilityRoute,
        resource_kind: str,
        group_id: str,
        product_id: str,
        client_id: str | None,
        operation: str,
        permission_path: str | None,
    ) -> dict[str, Any]:
        self._require_permissions(
            principal,
            HUMAN_MANAGE_PERMISSION,
            (MACHINE_ACCESS_READ_PERMISSION, MACHINE_ACCESS_MANAGE_PERMISSION),
        )
        capability = self._require_capability()
        readiness = self._readiness(capability, route)
        digest = self._group_access_scope_digest(
            route=route,
            resource_kind=resource_kind,
            group_id=group_id,
            product_id=product_id,
            client_id=client_id,
            operation=operation,
            permission_path=permission_path,
        )
        candidate = _GroupAccessPlan(
            "",
            principal.subject,
            route,
            resource_kind,
            group_id,
            product_id,
            client_id,
            operation,
            permission_path,
            digest,
        )
        assigned = self._group_access_assigned(capability, candidate)
        desired = operation == "add"
        if assigned == desired:
            return self._group_access_result(
                candidate, "verified_no_change", (), 0, True
            )
        blockers = [
            *readiness["blockers"],
            *(
                ()
                if self.deployment_policy.allows(route)
                else ("global_or_route_write_policy_disabled",)
            ),
        ]
        if blockers:
            return self._group_access_result(
                candidate, "blocked", blockers, 0, False
            )
        plan_id = secrets.token_urlsafe(24)
        plan = _GroupAccessPlan(
            plan_id,
            principal.subject,
            route,
            resource_kind,
            group_id,
            product_id,
            client_id,
            operation,
            permission_path,
            digest,
        )
        self._group_access_plans[plan_id] = plan
        return self._group_access_result(
            plan, "awaiting_exact_scope_approval", (), 0, False
        )

    def _group_access_assigned(
        self,
        capability: ClientVisibilityCapability,
        plan: _GroupAccessPlan,
    ) -> bool:
        if plan.resource_kind == "product":
            rows = self._bounded_rows(
                capability.read_group_products(
                    route=plan.route, group_id=plan.group_id
                )
            )
            return self._contains_value(
                rows, plan.product_id, ("ssoProductId", "productId", "id")
            )
        assert plan.client_id is not None and plan.permission_path is not None
        rows = self._bounded_rows(
            capability.read_group_permissions(
                route=plan.route,
                group_id=plan.group_id,
                product_id=plan.product_id,
                client_id=plan.client_id,
            )
        )
        wanted = plan.permission_path.split("/")
        matches = []
        for row in rows:
            container = row.get("container")
            if not isinstance(container, Mapping):
                continue
            if (
                str(container.get("identifier") or "") == wanted[2]
                and str(row.get("identifier") or "") == wanted[3]
            ):
                matches.append(row)
        if len(matches) != 1:
            raise ClientVisibilityError(
                "canonical group permission was not resolved exactly once"
            )
        value = matches[0].get("value")
        if isinstance(value, bool):
            return value
        if isinstance(value, int) and value in {0, 1}:
            return bool(value)
        normalized = str(value).strip().casefold()
        if normalized in {"true", "1", "on", "enabled", "yes"}:
            return True
        if normalized in {"false", "0", "off", "disabled", "no"}:
            return False
        raise ClientVisibilityError("canonical group permission value is not boolean")

    @staticmethod
    def _group_access_scope_digest(
        *,
        route: ClientVisibilityRoute,
        resource_kind: str,
        group_id: str,
        product_id: str,
        client_id: str | None,
        operation: str,
        permission_path: str | None,
    ) -> str:
        payload = {
            "action_id": CLIENT_VISIBILITY_ACTION_ID,
            "workspace_id": route.workspace_id,
            "workspace_configuration_version": route.workspace_configuration_version,
            "workspace_product_route_id": route.workspace_product_route_id,
            "tenant_id": route.tenant_id,
            "resource_kind": resource_kind,
            "group_id": group_id,
            "product_id": product_id,
            "client_id": client_id,
            "operation": operation,
            "permission_path": permission_path,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _contains_value(
        rows: Sequence[Mapping[str, Any]], wanted: str, keys: Sequence[str]
    ) -> bool:
        return any(str(row.get(key) or "") == wanted for row in rows for key in keys)

    @staticmethod
    def _group_access_result(
        plan: _GroupAccessPlan,
        state: str,
        blockers: Sequence[str],
        external_writes: int,
        verified: bool,
        *,
        http_status: int | None = None,
    ) -> dict[str, Any]:
        return {
            "schemaVersion": CLIENT_VISIBILITY_SCHEMA_VERSION,
            "actionId": CLIENT_VISIBILITY_ACTION_ID,
            "state": state,
            "planId": plan.plan_id or None,
            "workspaceId": plan.route.workspace_id,
            "tenantId": plan.route.tenant_id,
            "resourceKind": plan.resource_kind,
            "groupId": plan.group_id,
            "productId": plan.product_id,
            "clientId": plan.client_id,
            "operation": plan.operation,
            "permissionPath": plan.permission_path,
            "scopeDigest": plan.scope_digest,
            "blockers": list(blockers),
            "approval": {
                "required": state == "awaiting_exact_scope_approval",
                "kind": "exact_scope_single_use",
                "approvalIsPermission": False,
            },
            "evidence": {
                "externalWritesPerformed": external_writes,
                "readbackVerified": verified,
                "httpStatus": http_status,
                "partialSuccessAccepted": False,
                "apiApplicationPermissionsChanged": False,
                "automaticRetryOrRollbackUsed": False,
                "credentialsOrTokensReturned": False,
            },
        }

    def _require_permissions(
        self,
        principal: AuthenticatedPrincipal,
        human_required: str,
        machine_required: Sequence[str],
    ) -> None:
        snapshot = self.authorizer.permission_snapshot(principal)
        if snapshot is None:
            raise PermissionError("permission provider is unavailable")
        machine = {
            grant
            for grants in snapshot.machine_permissions.values()
            for grant in grants
        }
        missing_human = human_required not in snapshot.human_permissions
        missing_machine = sorted(set(machine_required) - machine)
        if missing_human or missing_machine:
            raise PermissionError("human and machine client visibility permissions are required")

    def _readiness(
        self,
        capability: ClientVisibilityCapability,
        route: ClientVisibilityRoute,
    ) -> dict[str, Any]:
        raw = dict(capability.readiness(route=route))
        tenant_route = bool(raw.get("tenantRouteReady"))
        scope_ready = bool(raw.get("scopeReady"))
        required = {
            "configured": bool(raw.get("configured")),
            "workspaceRouteResolved": bool(
                raw.get("workspaceRouteResolved", tenant_route)
            ),
            "workspaceKindReady": bool(
                raw.get("workspaceKindReady", route.workspace_kind == "firm_engagement")
            ),
            "correctTenantReady": bool(raw.get("correctTenantReady", tenant_route)),
            "tenantRouteReady": tenant_route,
            "entitlementReady": bool(raw.get("entitlementReady")),
            "organizationsScopeReady": bool(
                raw.get("organizationsScopeReady", scope_ready)
            ),
            "accessControlScopeReady": bool(
                raw.get("accessControlScopeReady", scope_ready)
            ),
            "featureReady": bool(raw.get("featureReady")),
            "machineReadPermissionReady": bool(
                raw.get("machineReadPermissionReady", True)
            ),
        }
        return {
            **required,
            "blockers": [key for key, ready in required.items() if not ready],
            "scopeIsNotEntitlement": True,
            "featureIsNotEntitlement": True,
        }

    def _require_capability(self) -> ClientVisibilityCapability:
        if self.capability is None:
            raise ClientVisibilityError(
                "canonical client visibility deployment adapter is not configured"
            )
        return self.capability

    def _require_read_ready(
        self,
        capability: ClientVisibilityCapability,
        route: ClientVisibilityRoute,
    ) -> None:
        if self._readiness(capability, route)["blockers"]:
            raise ClientVisibilityError("client visibility route is not read-ready")

    @staticmethod
    def _search_inputs(query: str, limit: int) -> tuple[str, int]:
        value = str(query).strip()
        if len(value) > 200 or not 1 <= limit <= 100:
            raise ClientVisibilityError("client visibility search input is invalid")
        return value, limit

    @staticmethod
    def _identifier(label: str, value: str) -> str:
        bounded = str(value).strip()
        if not _IDENTIFIER.fullmatch(bounded):
            raise ClientVisibilityError(f"{label} identifier is invalid")
        return bounded

    def _change_inputs(
        self, subject_kind: str, subject_id: str, client_id: str, operation: str
    ) -> tuple[str, str, str, str]:
        subject = str(subject_kind).casefold()
        op = str(operation).casefold()
        if subject not in {"user", "group"}:
            raise ClientVisibilityError(
                "client visibility subject must be a human user or group"
            )
        if op not in {"add", "remove"}:
            raise ClientVisibilityError("client visibility operation must be add or remove")
        return (
            subject,
            self._identifier(subject, subject_id),
            self._client_target(client_id),
            op,
        )

    @staticmethod
    def _operation(value: str) -> str:
        operation = str(value).casefold()
        if operation not in {"add", "remove"}:
            raise ClientVisibilityError("client visibility operation must be add or remove")
        return operation

    def _client_target(self, value: str) -> str:
        client = self._identifier("client", value)
        if client in {"0", "SYS_FIRM"}:
            raise ClientVisibilityError("a non-firm client identifier is required")
        return client

    def _read_result(
        self,
        kind: str,
        rows: Sequence[Mapping[str, Any]],
        route: ClientVisibilityRoute,
    ) -> dict[str, Any]:
        return {
            "schemaVersion": CLIENT_VISIBILITY_SCHEMA_VERSION,
            "state": "complete",
            "kind": kind,
            "workspaceId": route.workspace_id,
            "tenantId": route.tenant_id,
            "items": self._bounded_rows(rows),
            "credentialsOrTokensReturned": False,
        }

    def _bounded_rows(
        self, rows: Sequence[Mapping[str, Any]]
    ) -> list[dict[str, Any]]:
        if len(rows) > 1000:
            raise ClientVisibilityError("client visibility readback exceeded its bound")
        result = [dict(row) for row in rows]
        self._reject_sensitive(result)
        return result

    @staticmethod
    def _contains_identifier(rows: Sequence[Mapping[str, Any]], wanted: str) -> bool:
        return any(
            str(row.get(key) or "") == wanted
            for row in rows
            for key in ("id", "clientId", "client_id", "number")
        )

    @staticmethod
    def _reject_sensitive(value: Any) -> None:
        encoded = json.dumps(value, sort_keys=True, default=str)
        if _SENSITIVE.search(encoded):
            raise ClientVisibilityError("client visibility output contains sensitive data")

    @staticmethod
    def _change_result(
        *,
        state: str,
        route: ClientVisibilityRoute,
        subject_kind: str,
        subject_id: str,
        client_id: str,
        operation: str,
        digest: str,
        plan_id: str | None,
        blockers: Sequence[str],
        external_writes: int,
        readback_verified: bool,
    ) -> dict[str, Any]:
        return {
            "schemaVersion": CLIENT_VISIBILITY_SCHEMA_VERSION,
            "actionId": CLIENT_VISIBILITY_ACTION_ID,
            "state": state,
            "planId": plan_id,
            "workspaceId": route.workspace_id,
            "tenantId": route.tenant_id,
            "subject": {"kind": subject_kind, "id": subject_id},
            "clientId": client_id,
            "operation": operation,
            "scopeDigest": digest,
            "blockers": list(blockers),
            "approval": {
                "required": state == "awaiting_exact_scope_approval",
                "kind": "exact_scope_single_use",
                "approvalIsPermission": False,
                "materialChangeInvalidatesApproval": True,
            },
            "idempotency": {
                "preconditionReadRequired": True,
                "duplicateDesiredStatePerformsWrite": False,
                "automaticRetry": False,
            },
            "evidence": {
                "externalWritesPerformed": external_writes,
                "readbackRequired": True,
                "readbackVerified": readback_verified,
                "humanAndMachinePermissionsEvaluatedSeparately": True,
                "routeBoundToWorkspaceConfiguration": True,
                "apiApplicationPermissionsChanged": False,
                "otpClassicAccessManagementUsed": False,
            },
        }
