from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from portal_watcher.administrator_group_access import (
    ADMINISTRATOR_GROUP_ACTION_ID,
    AdministratorGroupAccessError,
    AdministratorGroupApproval,
    GovernedAdministratorGroupAccess,
)
from portal_watcher.client_visibility import (
    HUMAN_MANAGE_PERMISSION,
    MACHINE_ACCESS_MANAGE_PERMISSION,
    MACHINE_ACCESS_READ_PERMISSION,
    MACHINE_ADMIN_READ_PERMISSION,
    ClientVisibilityDeploymentPolicy,
    ClientVisibilityRoute,
)
from portal_watcher.website_security import (
    AuthenticatedPrincipal,
    HostAuthorizer,
    PermissionSnapshot,
)


class Permissions:
    def permissions_for(self, principal):
        return PermissionSnapshot(
            frozenset({HUMAN_MANAGE_PERMISSION}),
            {
                "onesource": frozenset(
                    {
                        MACHINE_ADMIN_READ_PERMISSION,
                        MACHINE_ACCESS_READ_PERMISSION,
                        MACHINE_ACCESS_MANAGE_PERMISSION,
                    }
                )
            },
        )


class Capability:
    group_id = "11111111-1111-1111-1111-111111111111"

    def __init__(self):
        self.groups = [{"id": self.group_id, "name": "Administrator"}]
        self.clients = set()
        self.users = {"admin@example.test"}
        self.products = [
            {"ssoProductId": "CorporateTax", "name": "Corporate Tax"},
            {"ssoProductId": "StatutoryReporting", "name": "Statutory Reporting"},
        ]
        self.assigned_products = {"CorporateTax"}
        self.permissions = {
            "CorporateTax": [
                {
                    "identifier": "Authorised",
                    "value": False,
                    "container": {"identifier": "AccessPermissions"},
                },
                {
                    "identifier": "View",
                    "value": True,
                    "container": {"identifier": "AccessPermissions"},
                },
            ],
            "StatutoryReporting": [
                {
                    "identifier": "Admin",
                    "value": False,
                    "container": {"identifier": "Security"},
                }
            ],
        }
        self.writes = []

    def readiness(self, *, route):
        return {
            "configured": True,
            "tenantRouteReady": True,
            "entitlementReady": True,
            "scopeReady": True,
            "featureReady": True,
        }

    def search_groups(self, *, route, query, limit):
        return self.groups

    def read_group_clients(self, *, route, group_id):
        return [{"clientId": value} for value in sorted(self.clients)]

    def read_group_users(self, *, route, group_id):
        return [{"userId": value} for value in sorted(self.users)]

    def list_products(self, *, route):
        return self.products

    def read_group_products(self, *, route, group_id):
        return [{"productId": value} for value in sorted(self.assigned_products)]

    def read_group_permissions(self, *, route, group_id, product_id, client_id):
        return self.permissions[product_id]

    def patch_group_clients(self, *, route, group_id, operations):
        self.writes.append(("clients", list(operations)))
        self.clients.update(item["clientId"] for item in operations if item["op"] == "add")
        return {"httpStatus": 204}

    def patch_group_products(self, *, route, group_id, operations):
        self.writes.append(("products", list(operations)))
        self.assigned_products.update(
            item["productId"] for item in operations if item["op"] == "add"
        )
        return {"httpStatus": 204}

    def patch_group_permissions(self, *, route, group_id, operations):
        self.writes.append(("permissions", list(operations)))
        enabled = {item["path"] for item in operations if item["op"] == "add"}
        for product_id, rows in self.permissions.items():
            for row in rows:
                path = (
                    f"/{product_id}/{row['container']['identifier']}/"
                    f"{row['identifier']}/101"
                )
                if path in enabled:
                    row["value"] = True
        return {"httpStatus": 204}


def route():
    return ClientVisibilityRoute(
        workspace_id="workspace:acme-firm",
        workspace_kind="firm_engagement",
        workspace_configuration_version="config:v1",
        workspace_product_route_id="route:platform-access-control",
        tenant_id="gxj",
        region="EMEA",
        designation="test",
    )


def service(capability, *, enabled=True):
    current_route = route()
    return GovernedAdministratorGroupAccess(
        authorizer=HostAuthorizer(Permissions()),
        capability=capability,
        deployment_policy=ClientVisibilityDeploymentPolicy(
            global_write_enabled=enabled,
            workspace_allowlist=(current_route.workspace_id,),
            tenant_allowlist=(current_route.tenant_id,),
        ),
        clock=lambda: datetime(2026, 8, 24, 12, 0, tzinfo=UTC),
    )


def test_default_write_policy_blocks_after_complete_precondition_readback():
    result = service(Capability(), enabled=False).plan(
        AuthenticatedPrincipal("admin@example.test"), route=route(), client_id="101"
    )
    assert result["state"] == "blocked"
    assert "global_or_route_write_policy_disabled" in result["blockers"]
    assert result["group"]["name"] == "Administrator"
    assert result["evidence"]["externalWritesPerformed"] == 0


def test_plan_and_execute_assign_client_all_products_and_all_permissions():
    capability = Capability()
    coordinator = service(capability)
    principal = AuthenticatedPrincipal("admin@example.test")
    plan = coordinator.plan(principal, route=route(), client_id="101")

    assert plan["state"] == "awaiting_exact_scope_approval"
    assert plan["missingProductIds"] == ["StatutoryReporting"]
    assert plan["missingPermissionCount"] == 2
    assert plan["approval"]["required"] is True

    result = coordinator.execute(
        principal,
        plan_id=plan["planId"],
        approval=AdministratorGroupApproval(
            grant_id="grant-1",
            scope_digest=plan["scopeDigest"],
            principal_subject=principal.subject,
            expires_at=datetime(2026, 8, 24, 12, 0, tzinfo=UTC) + timedelta(minutes=5),
        ),
    )

    assert result["state"] == "verified"
    assert result["evidence"]["readbackVerified"] is True
    assert result["evidence"]["groupUserAssignmentsReadbackVerified"] is True
    assert result["evidence"]["existingUserAssignmentsChanged"] is False
    assert result["evidence"]["apiApplicationPermissionsChanged"] is False
    assert result["evidence"]["copyPermissionsToAllClientsUsed"] is False
    assert {kind for kind, _ in capability.writes} == {
        "clients",
        "products",
        "permissions",
    }
    permission_operations = [
        operation
        for kind, operations in capability.writes
        if kind == "permissions"
        for operation in operations
    ]
    assert permission_operations == [
        {
            "op": "add",
            "path": "/CorporateTax/AccessPermissions/Authorised/101",
        },
        {"op": "add", "path": "/StatutoryReporting/Security/Admin/101"},
    ]


def test_complete_state_is_idempotent_and_needs_no_approval():
    capability = Capability()
    capability.clients.add("101")
    capability.assigned_products.add("StatutoryReporting")
    for rows in capability.permissions.values():
        for row in rows:
            row["value"] = True
    result = service(capability).plan(
        AuthenticatedPrincipal("admin@example.test"), route=route(), client_id="101"
    )
    assert result["state"] == "verified_no_change"
    assert result["approval"]["required"] is False
    assert capability.writes == []


def test_permission_writes_are_chunked_at_canonical_maximum_100():
    capability = Capability()
    capability.clients.add("101")
    capability.products = [{"ssoProductId": "CorporateTax"}]
    capability.assigned_products = {"CorporateTax"}
    capability.permissions = {
        "CorporateTax": [
            {
                "identifier": f"Permission{index}",
                "value": False,
                "container": {"identifier": "Security"},
            }
            for index in range(205)
        ]
    }
    coordinator = service(capability)
    principal = AuthenticatedPrincipal("admin@example.test")
    plan = coordinator.plan(principal, route=route(), client_id="101")
    result = coordinator.execute(
        principal,
        plan_id=plan["planId"],
        approval=AdministratorGroupApproval(
            grant_id="grant-chunking",
            scope_digest=plan["scopeDigest"],
            principal_subject=principal.subject,
            expires_at=datetime(2026, 8, 24, 12, 5, tzinfo=UTC),
        ),
    )
    assert result["state"] == "verified"
    chunks = [operations for kind, operations in capability.writes if kind == "permissions"]
    assert [len(chunk) for chunk in chunks] == [100, 100, 5]


def test_partial_client_assignment_stops_later_writes_and_requires_review():
    class PartialCapability(Capability):
        def patch_group_clients(self, *, route, group_id, operations):
            self.writes.append(("clients", list(operations)))
            return {"httpStatus": 207}

    capability = PartialCapability()
    coordinator = service(capability)
    principal = AuthenticatedPrincipal("admin@example.test")
    plan = coordinator.plan(principal, route=route(), client_id="101")
    result = coordinator.execute(
        principal,
        plan_id=plan["planId"],
        approval=AdministratorGroupApproval(
            grant_id="grant-partial",
            scope_digest=plan["scopeDigest"],
            principal_subject=principal.subject,
            expires_at=datetime(2026, 8, 24, 12, 5, tzinfo=UTC),
        ),
    )
    assert result["state"] == "verification_failed"
    assert "partial_success_requires_review:group_client" in result["blockers"]
    assert [kind for kind, _ in capability.writes] == ["clients"]


def test_http_204_without_positive_client_readback_stops_later_writes():
    class NoReadbackCapability(Capability):
        def patch_group_clients(self, *, route, group_id, operations):
            self.writes.append(("clients", list(operations)))
            return {"httpStatus": 204}

    capability = NoReadbackCapability()
    coordinator = service(capability)
    principal = AuthenticatedPrincipal("admin@example.test")
    plan = coordinator.plan(principal, route=route(), client_id="101")
    result = coordinator.execute(
        principal,
        plan_id=plan["planId"],
        approval=AdministratorGroupApproval(
            grant_id="grant-no-readback",
            scope_digest=plan["scopeDigest"],
            principal_subject=principal.subject,
            expires_at=datetime(2026, 8, 24, 12, 5, tzinfo=UTC),
        ),
    )
    assert result["state"] == "verification_failed"
    assert "positive_readback_failed:group_client" in result["blockers"]
    assert [kind for kind, _ in capability.writes] == ["clients"]


def test_ambiguous_group_and_missing_product_permissions_fail_closed():
    ambiguous = Capability()
    ambiguous.groups.append({"id": "22222222-2222-2222-2222-222222222222", "name": "Administrator"})
    result = service(ambiguous).plan(
        AuthenticatedPrincipal("admin@example.test"), route=route(), client_id="101"
    )
    assert result["state"] == "blocked"
    assert result["blockers"] == ["Administrator_group_is_ambiguous"]

    missing = Capability()
    missing.permissions["StatutoryReporting"] = []
    result = service(missing).plan(
        AuthenticatedPrincipal("admin@example.test"), route=route(), client_id="101"
    )
    assert "permission_catalogue_unavailable:StatutoryReporting" in result["blockers"]


@pytest.mark.parametrize("client_id", ["0", "SYS_FIRM"])
def test_firm_clients_are_never_targets(client_id):
    with pytest.raises(AdministratorGroupAccessError, match="non-firm"):
        service(Capability()).plan(
            AuthenticatedPrincipal("admin@example.test"),
            route=route(),
            client_id=client_id,
        )


def test_action_identifier_is_stable():
    assert ADMINISTRATOR_GROUP_ACTION_ID == "onesource.administrator_group.client_access.ensure"
