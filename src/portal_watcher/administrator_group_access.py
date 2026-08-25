"""Governed provisioning of a new client into the existing Administrator group.

The coordinator models the Administration UX without automating its screens.  A
deployment adapter supplies canonical Administration / Access Control operations;
this module supplies routing, permissions, approval, idempotency and readback.
"""
from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Callable, Mapping, Protocol, Sequence

from .client_visibility import (
    HUMAN_MANAGE_PERMISSION,
    MACHINE_ACCESS_MANAGE_PERMISSION,
    MACHINE_ACCESS_READ_PERMISSION,
    MACHINE_ADMIN_READ_PERMISSION,
    ClientVisibilityDeploymentPolicy,
    ClientVisibilityRoute,
)
from .website_security import AuthenticatedPrincipal, HostAuthorizer


ADMINISTRATOR_GROUP_NAME = "Administrator"
ADMINISTRATOR_GROUP_ACTION_ID = "onesource.administrator_group.client_access.ensure"
MAX_PERMISSION_PATCH_OPERATIONS = 100


class AdministratorGroupAccessError(ValueError):
    """A safe failure at the composite group-access boundary."""


class AdministratorGroupAccessCapability(Protocol):
    """Canonical adapter seam; every list method must exhaust API pagination."""

    def readiness(self, *, route: ClientVisibilityRoute) -> Mapping[str, Any]: ...

    def search_groups(
        self, *, route: ClientVisibilityRoute, query: str, limit: int
    ) -> Sequence[Mapping[str, Any]]: ...

    def read_group_clients(
        self, *, route: ClientVisibilityRoute, group_id: str
    ) -> Sequence[Mapping[str, Any]]: ...

    def read_group_users(
        self, *, route: ClientVisibilityRoute, group_id: str
    ) -> Sequence[Mapping[str, Any]]: ...

    def list_products(
        self, *, route: ClientVisibilityRoute
    ) -> Sequence[Mapping[str, Any]]: ...

    def read_group_products(
        self, *, route: ClientVisibilityRoute, group_id: str
    ) -> Sequence[Mapping[str, Any]]: ...

    def read_group_permissions(
        self,
        *,
        route: ClientVisibilityRoute,
        group_id: str,
        product_id: str,
        client_id: str,
    ) -> Sequence[Mapping[str, Any]]: ...

    def patch_group_clients(
        self,
        *,
        route: ClientVisibilityRoute,
        group_id: str,
        operations: Sequence[Mapping[str, str]],
    ) -> Mapping[str, Any]: ...

    def patch_group_products(
        self,
        *,
        route: ClientVisibilityRoute,
        group_id: str,
        operations: Sequence[Mapping[str, str]],
    ) -> Mapping[str, Any]: ...

    def patch_group_permissions(
        self,
        *,
        route: ClientVisibilityRoute,
        group_id: str,
        operations: Sequence[Mapping[str, str]],
    ) -> Mapping[str, Any]: ...


@dataclass(frozen=True)
class AdministratorGroupApproval:
    grant_id: str
    scope_digest: str
    principal_subject: str
    expires_at: datetime
    action_id: str = ADMINISTRATOR_GROUP_ACTION_ID
    single_use: bool = True

    def __post_init__(self) -> None:
        if (
            not self.grant_id
            or len(self.scope_digest) != 64
            or not self.principal_subject
            or self.action_id != ADMINISTRATOR_GROUP_ACTION_ID
            or not self.single_use
            or self.expires_at.tzinfo is None
            or self.expires_at.utcoffset() is None
        ):
            raise ValueError("Administrator group approval is invalid")


@dataclass(frozen=True)
class _Plan:
    plan_id: str
    principal_subject: str
    route: ClientVisibilityRoute
    client_id: str
    group_id: str
    scope_digest: str


class GovernedAdministratorGroupAccess:
    """Ensure client, product and permission coverage on an existing group."""

    def __init__(
        self,
        *,
        authorizer: HostAuthorizer,
        capability: AdministratorGroupAccessCapability | None = None,
        deployment_policy: ClientVisibilityDeploymentPolicy | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.authorizer = authorizer
        self.capability = capability
        self.deployment_policy = deployment_policy or ClientVisibilityDeploymentPolicy()
        self.clock = clock or (lambda: datetime.now(UTC))
        self._plans: dict[str, _Plan] = {}
        self._used_plans: set[str] = set()
        self._used_approvals: set[str] = set()

    def plan(
        self,
        principal: AuthenticatedPrincipal,
        *,
        route: ClientVisibilityRoute,
        client_id: str,
    ) -> dict[str, Any]:
        self._require_permissions(principal)
        client = self._client_id(client_id)
        capability = self._require_capability()
        snapshot = self._snapshot(capability, route, client)
        blockers = list(snapshot["blockers"])
        if not self.deployment_policy.allows(route):
            blockers.append("global_or_route_write_policy_disabled")
        if snapshot["complete"]:
            return self._result(
                "verified_no_change", route, client, snapshot, None, [], 0, True
            )
        if blockers:
            return self._result("blocked", route, client, snapshot, None, blockers, 0, False)
        plan_id = secrets.token_urlsafe(24)
        self._plans[plan_id] = _Plan(
            plan_id,
            principal.subject,
            route,
            client,
            snapshot["groupId"],
            snapshot["scopeDigest"],
        )
        return self._result(
            "awaiting_exact_scope_approval", route, client, snapshot, plan_id, [], 0, False
        )

    def execute(
        self,
        principal: AuthenticatedPrincipal,
        *,
        plan_id: str,
        approval: AdministratorGroupApproval,
    ) -> dict[str, Any]:
        plan = self._plans.get(plan_id)
        if plan is None or plan_id in self._used_plans:
            raise AdministratorGroupAccessError("Administrator group plan is unknown or consumed")
        if (
            principal.subject != plan.principal_subject
            or approval.principal_subject != plan.principal_subject
            or approval.scope_digest != plan.scope_digest
            or approval.grant_id in self._used_approvals
            or approval.expires_at <= self.clock()
        ):
            raise AdministratorGroupAccessError("Administrator group approval scope is invalid")
        self._require_permissions(principal)
        capability = self._require_capability()
        before = self._snapshot(capability, plan.route, plan.client_id)
        if (
            before["blockers"]
            or before["groupId"] != plan.group_id
            or before["scopeDigest"] != plan.scope_digest
            or not self.deployment_policy.allows(plan.route)
        ):
            raise AdministratorGroupAccessError(
                "Administrator group desired scope or route readiness changed"
            )
        self._used_plans.add(plan_id)
        self._used_approvals.add(approval.grant_id)
        if before["complete"]:
            return self._result(
                "verified_no_change", plan.route, plan.client_id, before, plan_id, [], 0, True
            )

        receipts: list[dict[str, Any]] = []
        if not before["clientAssigned"]:
            receipt = self._receipt(
                "group_client",
                capability.patch_group_clients(
                    route=plan.route,
                    group_id=plan.group_id,
                    operations=({"op": "add", "clientId": plan.client_id},),
                ),
            )
            if receipt["blocker"] is None and not self._has_id(
                list(
                    capability.read_group_clients(
                        route=plan.route, group_id=plan.group_id
                    )
                ),
                plan.client_id,
                ("id", "clientId", "number"),
            ):
                receipt["blocker"] = "positive_readback_failed:group_client"
            receipts.append(receipt)
        if not any(item["blocker"] for item in receipts) and before[
            "missingProductIds"
        ]:
            receipt = self._receipt(
                "group_products",
                capability.patch_group_products(
                    route=plan.route,
                    group_id=plan.group_id,
                    operations=tuple(
                        {"op": "add", "productId": product_id}
                        for product_id in before["missingProductIds"]
                    ),
                ),
            )
            assigned_products = list(
                capability.read_group_products(
                    route=plan.route, group_id=plan.group_id
                )
            )
            if receipt["blocker"] is None and any(
                not self._has_id(
                    assigned_products,
                    product_id,
                    ("ssoProductId", "productId", "id"),
                )
                for product_id in before["missingProductIds"]
            ):
                receipt["blocker"] = "positive_readback_failed:group_products"
            receipts.append(receipt)
        stop_writes = any(item["blocker"] for item in receipts)
        for product_id, paths in before["missingPermissionPathsByProduct"].items():
            if stop_writes:
                break
            for start in range(0, len(paths), MAX_PERMISSION_PATCH_OPERATIONS):
                chunk = paths[start : start + MAX_PERMISSION_PATCH_OPERATIONS]
                receipt = self._receipt(
                    f"permissions:{product_id}",
                    capability.patch_group_permissions(
                        route=plan.route,
                        group_id=plan.group_id,
                        operations=tuple({"op": "add", "path": path} for path in chunk),
                    ),
                )
                if receipt["blocker"] is None:
                    readback = list(
                        capability.read_group_permissions(
                            route=plan.route,
                            group_id=plan.group_id,
                            product_id=product_id,
                            client_id=plan.client_id,
                        )
                    )
                    enabled_paths = self._enabled_permission_paths(
                        readback, product_id, plan.client_id
                    )
                    if not set(chunk) <= enabled_paths:
                        receipt["blocker"] = (
                            f"positive_readback_failed:permissions:{product_id}"
                        )
                receipts.append(receipt)
                if receipt["blocker"]:
                    stop_writes = True
                    break

        failed = [item["blocker"] for item in receipts if item["blocker"]]
        after = self._snapshot(capability, plan.route, plan.client_id)
        membership_preserved = after["groupUserIds"] == before["groupUserIds"]
        if not membership_preserved:
            failed.append("group_user_assignments_changed_during_execution")
        verified = not failed and not after["blockers"] and after["complete"]
        blockers = [*failed, *after["blockers"]]
        if not after["complete"] and not blockers:
            blockers.append("Administrator_group_readback_did_not_match_desired_state")
        result = self._result(
            "verified" if verified else "verification_failed",
            plan.route,
            plan.client_id,
            after,
            plan_id,
            blockers,
            len(receipts),
            verified,
        )
        result["evidence"]["adapterReceipts"] = receipts
        result["evidence"]["groupUserAssignmentsReadbackVerified"] = (
            membership_preserved
        )
        return result

    def _snapshot(
        self,
        capability: AdministratorGroupAccessCapability,
        route: ClientVisibilityRoute,
        client_id: str,
    ) -> dict[str, Any]:
        readiness = dict(capability.readiness(route=route))
        tenant_route = bool(readiness.get("tenantRouteReady"))
        scope_ready = bool(readiness.get("scopeReady"))
        required_readiness = {
            "configured": bool(readiness.get("configured")),
            "workspaceRouteResolved": bool(
                readiness.get("workspaceRouteResolved", tenant_route)
            ),
            "workspaceKindReady": bool(
                readiness.get(
                    "workspaceKindReady", route.workspace_kind == "firm_engagement"
                )
            ),
            "correctTenantReady": bool(
                readiness.get("correctTenantReady", tenant_route)
            ),
            "tenantRouteReady": tenant_route,
            "entitlementReady": bool(readiness.get("entitlementReady")),
            "organizationsScopeReady": bool(
                readiness.get("organizationsScopeReady", scope_ready)
            ),
            "accessControlScopeReady": bool(
                readiness.get("accessControlScopeReady", scope_ready)
            ),
            "featureReady": bool(readiness.get("featureReady")),
            "machineReadPermissionReady": bool(
                readiness.get("machineReadPermissionReady", True)
            ),
            "machineManagePermissionReady": bool(
                readiness.get("machineManagePermissionReady", True)
            ),
        }
        blockers = [key for key, ready in required_readiness.items() if not ready]
        groups = [
            dict(row)
            for row in capability.search_groups(
                route=route, query=ADMINISTRATOR_GROUP_NAME, limit=100
            )
            if str(row.get("name") or "").strip() == ADMINISTRATOR_GROUP_NAME
        ]
        if len(groups) != 1:
            blockers.append(
                "Administrator_group_not_found" if not groups else "Administrator_group_is_ambiguous"
            )
            return self._blocked_snapshot(blockers)
        group_id = self._required_value(groups[0], ("id", "groupId"), "group identifier")
        group_clients = list(capability.read_group_clients(route=route, group_id=group_id))
        client_assigned = self._has_id(group_clients, client_id, ("id", "clientId", "number"))
        group_users = list(capability.read_group_users(route=route, group_id=group_id))
        group_user_ids = sorted(
            {
                value
                for row in group_users
                if (value := self._optional_value(row, ("id", "userId", "universalId")))
            }
        )

        products = [dict(row) for row in capability.list_products(route=route)]
        product_ids = sorted(
            {
                self._required_value(row, ("ssoProductId", "productId", "id"), "product identifier")
                for row in products
            }
        )
        if not product_ids:
            blockers.append("purchased_product_catalogue_is_empty_or_unavailable")
        assigned_products = list(
            capability.read_group_products(route=route, group_id=group_id)
        )
        assigned_ids = {
            value
            for row in assigned_products
            if (value := self._optional_value(row, ("ssoProductId", "productId", "id")))
        }
        missing_products = sorted(set(product_ids) - assigned_ids)
        all_paths: dict[str, list[str]] = {}
        missing_paths: dict[str, list[str]] = {}
        for product_id in product_ids:
            rows = list(
                capability.read_group_permissions(
                    route=route,
                    group_id=group_id,
                    product_id=product_id,
                    client_id=client_id,
                )
            )
            if not rows:
                blockers.append(f"permission_catalogue_unavailable:{product_id}")
                continue
            expected: list[str] = []
            missing: list[str] = []
            for row in rows:
                container = row.get("container")
                if not isinstance(container, Mapping):
                    raise AdministratorGroupAccessError("permission container is missing")
                container_id = self._required_value(
                    container, ("identifier",), "permission container identifier"
                )
                permission_id = self._required_value(
                    row, ("identifier",), "permission identifier"
                )
                path = self._permission_path(product_id, container_id, permission_id, client_id)
                expected.append(path)
                enabled = self._permission_value(row.get("value"))
                if enabled is None:
                    blockers.append(f"permission_value_is_not_boolean:{product_id}")
                elif not enabled:
                    missing.append(path)
            all_paths[product_id] = sorted(set(expected))
            if missing:
                missing_paths[product_id] = sorted(set(missing))
        digest = self._scope_digest(
            route, client_id, group_id, group_user_ids, product_ids, all_paths
        )
        return {
            "groupId": group_id,
            "groupName": ADMINISTRATOR_GROUP_NAME,
            "groupUserIds": group_user_ids,
            "clientAssigned": client_assigned,
            "productIds": product_ids,
            "missingProductIds": missing_products,
            "permissionPathsByProduct": all_paths,
            "missingPermissionPathsByProduct": missing_paths,
            "scopeDigest": digest,
            "blockers": sorted(set(blockers)),
            "complete": bool(
                not blockers and client_assigned and not missing_products and not missing_paths
            ),
        }

    @staticmethod
    def _blocked_snapshot(blockers: Sequence[str]) -> dict[str, Any]:
        return {
            "groupId": None,
            "groupName": ADMINISTRATOR_GROUP_NAME,
            "groupUserIds": [],
            "clientAssigned": False,
            "productIds": [],
            "missingProductIds": [],
            "permissionPathsByProduct": {},
            "missingPermissionPathsByProduct": {},
            "scopeDigest": None,
            "blockers": sorted(set(blockers)),
            "complete": False,
        }

    def _require_permissions(self, principal: AuthenticatedPrincipal) -> None:
        snapshot = self.authorizer.permission_snapshot(principal)
        if snapshot is None:
            raise PermissionError("permission provider is unavailable")
        machine = {grant for grants in snapshot.machine_permissions.values() for grant in grants}
        required_machine = {
            MACHINE_ADMIN_READ_PERMISSION,
            MACHINE_ACCESS_READ_PERMISSION,
            MACHINE_ACCESS_MANAGE_PERMISSION,
        }
        if HUMAN_MANAGE_PERMISSION not in snapshot.human_permissions or not required_machine <= machine:
            raise PermissionError("human and machine Administrator group permissions are required")

    def _require_capability(self) -> AdministratorGroupAccessCapability:
        if self.capability is None:
            raise AdministratorGroupAccessError(
                "canonical Administrator group deployment adapter is not configured"
            )
        return self.capability

    @staticmethod
    def _client_id(value: str) -> str:
        client_id = str(value).strip()
        if not client_id or client_id in {"0", "SYS_FIRM"} or "/" in client_id:
            raise AdministratorGroupAccessError("a non-firm client identifier is required")
        return client_id

    @staticmethod
    def _optional_value(row: Mapping[str, Any], keys: Sequence[str]) -> str | None:
        for key in keys:
            value = str(row.get(key) or "").strip()
            if value:
                return value
        return None

    def _required_value(
        self, row: Mapping[str, Any], keys: Sequence[str], label: str
    ) -> str:
        value = self._optional_value(row, keys)
        if value is None or "/" in value or len(value) > 255:
            raise AdministratorGroupAccessError(f"{label} is invalid")
        return value

    @staticmethod
    def _has_id(rows: Sequence[Mapping[str, Any]], wanted: str, keys: Sequence[str]) -> bool:
        return any(str(row.get(key) or "") == wanted for row in rows for key in keys)

    @staticmethod
    def _permission_value(value: Any) -> bool | None:
        if isinstance(value, bool):
            return value
        if isinstance(value, int) and value in {0, 1}:
            return bool(value)
        normalised = str(value).strip().casefold()
        if normalised in {"true", "1", "on", "enabled", "yes"}:
            return True
        if normalised in {"false", "0", "off", "disabled", "no"}:
            return False
        return None

    def _permission_path(
        self, product_id: str, container_id: str, permission_id: str, client_id: str
    ) -> str:
        parts = (product_id, container_id, permission_id, client_id)
        if any(not part or "/" in part or len(part) > 255 for part in parts):
            raise AdministratorGroupAccessError("canonical permission path segment is invalid")
        return "/" + "/".join(parts)

    def _enabled_permission_paths(
        self,
        rows: Sequence[Mapping[str, Any]],
        product_id: str,
        client_id: str,
    ) -> set[str]:
        result: set[str] = set()
        for row in rows:
            container = row.get("container")
            if not isinstance(container, Mapping):
                continue
            enabled = self._permission_value(row.get("value"))
            if enabled is not True:
                continue
            container_id = self._optional_value(container, ("identifier",))
            permission_id = self._optional_value(row, ("identifier",))
            if container_id and permission_id:
                result.add(
                    self._permission_path(
                        product_id, container_id, permission_id, client_id
                    )
                )
        return result

    @staticmethod
    def _scope_digest(
        route: ClientVisibilityRoute,
        client_id: str,
        group_id: str,
        group_user_ids: Sequence[str],
        product_ids: Sequence[str],
        permission_paths: Mapping[str, Sequence[str]],
    ) -> str:
        payload = {
            "actionId": ADMINISTRATOR_GROUP_ACTION_ID,
            "workspaceId": route.workspace_id,
            "workspaceConfigurationVersion": route.workspace_configuration_version,
            "workspaceProductRouteId": route.workspace_product_route_id,
            "tenantId": route.tenant_id,
            "groupId": group_id,
            "groupName": ADMINISTRATOR_GROUP_NAME,
            "groupUserIds": list(group_user_ids),
            "clientId": client_id,
            "productIds": list(product_ids),
            "permissionPaths": permission_paths,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _receipt(kind: str, raw: Mapping[str, Any]) -> dict[str, Any]:
        try:
            status = int(raw.get("httpStatus"))
        except (TypeError, ValueError):
            status = None
        if status == 207:
            blocker = f"partial_success_requires_review:{kind}"
        elif status != 204:
            blocker = f"canonical_patch_did_not_return_204:{kind}"
        else:
            blocker = None
        return {"kind": kind, "httpStatus": status, "blocker": blocker}

    @staticmethod
    def _result(
        state: str,
        route: ClientVisibilityRoute,
        client_id: str,
        snapshot: Mapping[str, Any],
        plan_id: str | None,
        blockers: Sequence[str],
        external_writes: int,
        verified: bool,
    ) -> dict[str, Any]:
        return {
            "actionId": ADMINISTRATOR_GROUP_ACTION_ID,
            "state": state,
            "planId": plan_id,
            "workspaceId": route.workspace_id,
            "tenantId": route.tenant_id,
            "clientId": client_id,
            "group": {"id": snapshot["groupId"], "name": ADMINISTRATOR_GROUP_NAME},
            "scopeDigest": snapshot["scopeDigest"],
            "productIds": snapshot["productIds"],
            "missingProductIds": snapshot["missingProductIds"],
            "missingPermissionCount": sum(
                len(paths) for paths in snapshot["missingPermissionPathsByProduct"].values()
            ),
            "blockers": list(blockers),
            "approval": {
                "required": state == "awaiting_exact_scope_approval",
                "kind": "exact_scope_single_use",
                "approvalIsPermission": False,
                "materialCatalogueChangeInvalidatesApproval": True,
            },
            "evidence": {
                "externalWritesPerformed": external_writes,
                "readbackVerified": verified,
                "groupResolvedByExactUniqueName": snapshot["groupId"] is not None,
                "allPurchasedProductsEvaluated": not any(
                    str(item).startswith("permission_catalogue_unavailable:")
                    for item in snapshot["blockers"]
                ),
                "existingUserAssignmentsChanged": False,
                "apiApplicationPermissionsChanged": False,
                "copyPermissionsToAllClientsUsed": False,
                "otpClassicAccessManagementUsed": False,
                "automaticRetryOrRollbackUsed": False,
            },
        }
