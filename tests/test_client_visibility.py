from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
from pathlib import Path

import pytest

from portal_watcher.client_visibility import (
    CLIENT_VISIBILITY_ACTION_ID,
    HUMAN_MANAGE_PERMISSION,
    HUMAN_READ_PERMISSION,
    MACHINE_ACCESS_MANAGE_PERMISSION,
    MACHINE_ACCESS_READ_PERMISSION,
    MACHINE_ADMIN_READ_PERMISSION,
    ClientVisibilityApproval,
    ClientVisibilityDeploymentPolicy,
    ClientVisibilityError,
    ClientVisibilityRoute,
    GovernedClientVisibilityAdministration,
)
from portal_watcher.website_security import (
    AuthenticatedPrincipal,
    HostAuthorizer,
    PermissionSnapshot,
)


ROOT = Path(__file__).resolve().parents[1]


class PermissionProvider:
    def __init__(self, human=(), machine=()):
        self.human = frozenset(human)
        self.machine = frozenset(machine)

    def permissions_for(self, principal):
        return PermissionSnapshot(self.human, {"onesource": self.machine})


class Capability:
    def __init__(self):
        self.assignments = {
            ("user", "alice@example.test"): set(),
            ("group", "11111111-1111-1111-1111-111111111111"): {"101"},
        }
        self.products = [
            {"ssoProductId": "CorporateTax", "name": "Corporate Tax"}
        ]
        self.group_products = {"CorporateTax"}
        self.permissions = [
            {
                "identifier": "Admin",
                "value": False,
                "container": {"identifier": "Security"},
            }
        ]
        self.writes = []

    def readiness(self, *, route):
        return {
            "configured": True,
            "tenantRouteReady": True,
            "entitlementReady": True,
            "scopeReady": True,
            "featureReady": True,
        }

    def search_users(self, *, route, query, limit):
        return [{"id": "alice@example.test", "name": "Alice Example"}]

    def search_groups(self, *, route, query, limit):
        return [
            {
                "id": "11111111-1111-1111-1111-111111111111",
                "name": "Client Team",
            }
        ]

    def read_client_access(self, *, route, client_id):
        return {
            "users": [
                {"id": subject}
                for (kind, subject), clients in self.assignments.items()
                if kind == "user" and client_id in clients
            ],
            "groups": [
                {"id": subject}
                for (kind, subject), clients in self.assignments.items()
                if kind == "group" and client_id in clients
            ],
        }

    def read_subject_clients(self, *, route, subject_kind, subject_id):
        return [
            {"clientId": client_id}
            for client_id in sorted(self.assignments[(subject_kind, subject_id)])
        ]

    def patch_subject_clients(
        self, *, route, subject_kind, subject_id, operation, client_id
    ):
        self.writes.append((subject_kind, subject_id, operation, client_id))
        target = self.assignments[(subject_kind, subject_id)]
        if operation == "add":
            target.add(client_id)
        else:
            target.discard(client_id)
        return {"outcome": "accepted", "httpStatus": 204}

    def list_products(self, *, route):
        return self.products

    def read_group_products(self, *, route, group_id):
        return [{"productId": item} for item in sorted(self.group_products)]

    def read_group_permissions(
        self, *, route, group_id, product_id, client_id
    ):
        return self.permissions

    def patch_group_products(self, *, route, group_id, operations):
        self.writes.append(("products", list(operations)))
        for item in operations:
            if item["op"] == "add":
                self.group_products.add(item["productId"])
            else:
                self.group_products.discard(item["productId"])
        return {"httpStatus": 204}

    def patch_group_permissions(self, *, route, group_id, operations):
        self.writes.append(("permissions", list(operations)))
        for item in operations:
            self.permissions[0]["value"] = item["op"] == "add"
        return {"httpStatus": 204}


def _route():
    return ClientVisibilityRoute(
        workspace_id="workspace:acme-firm",
        workspace_kind="firm_engagement",
        workspace_configuration_version="config:v1",
        workspace_product_route_id="route:platform-access-control",
        tenant_id="gxj",
        region="EMEA",
        designation="test",
    )


def _permissions():
    return PermissionProvider(
        human=(HUMAN_READ_PERMISSION, HUMAN_MANAGE_PERMISSION),
        machine=(
            MACHINE_ADMIN_READ_PERMISSION,
            MACHINE_ACCESS_READ_PERMISSION,
            MACHINE_ACCESS_MANAGE_PERMISSION,
        ),
    )


def _service(capability=None, *, write_enabled=False, permissions=None):
    route = _route()
    policy = ClientVisibilityDeploymentPolicy(
        global_write_enabled=write_enabled,
        workspace_allowlist=(route.workspace_id,),
        tenant_allowlist=(route.tenant_id,),
    )
    return GovernedClientVisibilityAdministration(
        authorizer=HostAuthorizer(permissions or _permissions()),
        capability=capability,
        deployment_policy=policy,
        clock=lambda: datetime(2026, 8, 24, 12, 0, tzinfo=UTC),
    )


def test_uninstalled_catalogue_is_truthful_and_keeps_machine_permissions_separate():
    catalogue = _service().catalogue()
    assert catalogue["configured"] is False
    assert catalogue["globalWriteDefaultEnabled"] is False
    assert catalogue["humanVisibilitySeparateFromApiApplicationPermissions"] is True
    assert catalogue["otpClassicAccessManagementUsed"] is False
    assert catalogue["deploymentSeam"] == (
        "canonical_client_visibility_adapter_not_configured"
    )
    assert {item["effect"] for item in catalogue["operations"]} == {"read", "write"}
    assert all(item["configured"] is False for item in catalogue["operations"])


def test_standalone_search_and_client_access_inspection_are_bounded_reads():
    capability = Capability()
    service = _service(capability)
    principal = AuthenticatedPrincipal("admin@example.test")

    users = service.search_users(principal, route=_route(), query="alice")
    groups = service.search_groups(principal, route=_route(), query="client")
    access = service.inspect_client_access(principal, route=_route(), client_id="101")

    assert users["items"] == [{"id": "alice@example.test", "name": "Alice Example"}]
    assert groups["items"][0]["name"] == "Client Team"
    assert access["users"] == []
    assert access["groups"] == [
        {"id": "11111111-1111-1111-1111-111111111111"}
    ]
    assert access["evidence"]["positiveReadback"] is True
    assert capability.writes == []


def test_global_write_default_blocks_change_after_precondition_read():
    capability = Capability()
    result = _service(capability).plan_change(
        AuthenticatedPrincipal("admin@example.test"),
        route=_route(),
        subject_kind="user",
        subject_id="alice@example.test",
        client_id="101",
        operation="add",
    )
    assert result["state"] == "blocked"
    assert result["blockers"] == ["global_or_route_write_policy_disabled"]
    assert result["evidence"]["externalWritesPerformed"] == 0
    assert result["evidence"]["apiApplicationPermissionsChanged"] is False


def test_idempotent_existing_assignment_needs_no_approval_or_write():
    capability = Capability()
    result = _service(capability, write_enabled=True).plan_change(
        AuthenticatedPrincipal("admin@example.test"),
        route=_route(),
        subject_kind="group",
        subject_id="11111111-1111-1111-1111-111111111111",
        client_id="101",
        operation="add",
    )
    assert result["state"] == "verified_no_change"
    assert result["approval"]["required"] is False
    assert result["evidence"]["readbackVerified"] is True
    assert capability.writes == []


def test_exact_scope_approval_executes_once_and_requires_positive_readback():
    capability = Capability()
    service = _service(capability, write_enabled=True)
    principal = AuthenticatedPrincipal("admin@example.test")
    plan = service.plan_change(
        principal,
        route=_route(),
        subject_kind="user",
        subject_id="alice@example.test",
        client_id="101",
        operation="add",
    )
    assert plan["state"] == "awaiting_exact_scope_approval"
    approval = ClientVisibilityApproval(
        grant_id="grant-1",
        scope_digest=plan["scopeDigest"],
        principal_subject=principal.subject,
        expires_at=datetime(2026, 8, 24, 12, 5, tzinfo=UTC),
    )
    result = service.execute_change(
        principal, plan_id=plan["planId"], approval=approval
    )
    assert result["state"] == "verified"
    assert result["evidence"]["externalWritesPerformed"] == 1
    assert result["evidence"]["readbackVerified"] is True
    assert result["evidence"]["adapterReceipt"]["partialSuccessAccepted"] is False
    assert result["evidence"]["adapterReceipt"]["httpStatus"] == 204
    assert capability.writes == [
        ("user", "alice@example.test", "add", "101")
    ]
    with pytest.raises(ClientVisibilityError, match="unknown or consumed"):
        service.execute_change(principal, plan_id=plan["planId"], approval=approval)


def test_expired_and_reused_approval_grants_are_rejected():
    principal = AuthenticatedPrincipal("admin@example.test")
    expired_service = _service(Capability(), write_enabled=True)
    expired_plan = expired_service.plan_change(
        principal,
        route=_route(),
        subject_kind="user",
        subject_id="alice@example.test",
        client_id="101",
        operation="add",
    )
    with pytest.raises(ClientVisibilityError, match="approval scope"):
        expired_service.execute_change(
            principal,
            plan_id=expired_plan["planId"],
            approval=ClientVisibilityApproval(
                grant_id="expired-grant",
                scope_digest=expired_plan["scopeDigest"],
                principal_subject=principal.subject,
                expires_at=datetime(2026, 8, 24, 12, 0, tzinfo=UTC),
            ),
        )

    capability = Capability()
    service = _service(capability, write_enabled=True)
    first = service.plan_change(
        principal,
        route=_route(),
        subject_kind="user",
        subject_id="alice@example.test",
        client_id="101",
        operation="add",
    )
    service.execute_change(
        principal,
        plan_id=first["planId"],
        approval=ClientVisibilityApproval(
            grant_id="single-use-grant",
            scope_digest=first["scopeDigest"],
            principal_subject=principal.subject,
            expires_at=datetime(2026, 8, 24, 12, 5, tzinfo=UTC),
        ),
    )
    second = service.plan_change(
        principal,
        route=_route(),
        subject_kind="group",
        subject_id="11111111-1111-1111-1111-111111111111",
        client_id="101",
        operation="remove",
    )
    with pytest.raises(ClientVisibilityError, match="approval scope"):
        service.execute_change(
            principal,
            plan_id=second["planId"],
            approval=ClientVisibilityApproval(
                grant_id="single-use-grant",
                scope_digest=second["scopeDigest"],
                principal_subject=principal.subject,
                expires_at=datetime(2026, 8, 24, 12, 5, tzinfo=UTC),
            ),
        )


def test_wrong_workspace_or_tenant_allowlist_and_workspace_kind_fail_closed():
    capability = Capability()
    principal = AuthenticatedPrincipal("admin@example.test")
    for policy in (
        ClientVisibilityDeploymentPolicy(
            global_write_enabled=True,
            workspace_allowlist=("workspace:different",),
            tenant_allowlist=(_route().tenant_id,),
        ),
        ClientVisibilityDeploymentPolicy(
            global_write_enabled=True,
            workspace_allowlist=(_route().workspace_id,),
            tenant_allowlist=("different-tenant",),
        ),
    ):
        service = GovernedClientVisibilityAdministration(
            authorizer=HostAuthorizer(_permissions()),
            capability=capability,
            deployment_policy=policy,
            clock=lambda: datetime(2026, 8, 24, 12, 0, tzinfo=UTC),
        )
        result = service.plan_change(
            principal,
            route=_route(),
            subject_kind="user",
            subject_id="alice@example.test",
            client_id="101",
            operation="add",
        )
        assert result["state"] == "blocked"
        assert "global_or_route_write_policy_disabled" in result["blockers"]
    with pytest.raises(ValueError, match="firm workspace"):
        ClientVisibilityRoute(
            workspace_id="workspace:corporate",
            workspace_kind="corporate_tax_function",
            workspace_configuration_version="config:v1",
            workspace_product_route_id="route:platform-access-control",
            tenant_id="gxj",
            region="EMEA",
            designation="test",
        )


def test_application_subject_and_missing_machine_permission_fail_closed():
    capability = Capability()
    service = _service(capability, write_enabled=True)
    principal = AuthenticatedPrincipal("admin@example.test")
    with pytest.raises(ClientVisibilityError, match="human user or group"):
        service.plan_change(
            principal,
            route=_route(),
            subject_kind="application",
            subject_id="agent-josh-api",
            client_id="101",
            operation="add",
        )

    denied = _service(
        capability,
        write_enabled=True,
        permissions=PermissionProvider(
            human=(HUMAN_READ_PERMISSION, HUMAN_MANAGE_PERMISSION), machine=()
        ),
    )
    with pytest.raises(PermissionError, match="human and machine"):
        denied.plan_change(
            principal,
            route=_route(),
            subject_kind="user",
            subject_id="alice@example.test",
            client_id="101",
            operation="add",
        )


def test_partial_success_response_is_not_promoted_even_when_readback_matches():
    class PartialCapability(Capability):
        def patch_subject_clients(self, **kwargs):
            super().patch_subject_clients(**kwargs)
            return {"outcome": "partial", "httpStatus": 207}

    capability = PartialCapability()
    service = _service(capability, write_enabled=True)
    principal = AuthenticatedPrincipal("admin@example.test")
    plan = service.plan_change(
        principal,
        route=_route(),
        subject_kind="user",
        subject_id="alice@example.test",
        client_id="101",
        operation="add",
    )
    result = service.execute_change(
        principal,
        plan_id=plan["planId"],
        approval=ClientVisibilityApproval(
            grant_id="grant-partial",
            scope_digest=plan["scopeDigest"],
            principal_subject=principal.subject,
            expires_at=datetime(2026, 8, 24, 12, 5, tzinfo=UTC),
        ),
    )
    assert result["state"] == "verification_failed"
    assert result["blockers"] == ["partial_success_requires_item_level_review"]
    assert result["evidence"]["adapterReceipt"]["partialSuccessAccepted"] is False


def test_standalone_product_and_permission_reads_work_while_writes_are_disabled():
    capability = Capability()
    service = _service(capability)
    principal = AuthenticatedPrincipal("admin@example.test")
    products = service.list_products(principal, route=_route())
    assigned = service.inspect_group_products(
        principal,
        route=_route(),
        group_id="11111111-1111-1111-1111-111111111111",
    )
    permissions = service.inspect_group_permissions(
        principal,
        route=_route(),
        group_id="11111111-1111-1111-1111-111111111111",
        product_id="CorporateTax",
        client_id="101",
    )
    assert products["items"][0]["ssoProductId"] == "CorporateTax"
    assert assigned["items"] == [{"productId": "CorporateTax"}]
    assert permissions["items"][0]["value"] is False
    plan = service.plan_group_permission_change(
        principal,
        route=_route(),
        group_id="11111111-1111-1111-1111-111111111111",
        product_id="CorporateTax",
        container_identifier="Security",
        permission_identifier="Admin",
        client_id="101",
        operation="add",
    )
    assert plan["state"] == "blocked"
    assert plan["blockers"] == ["global_or_route_write_policy_disabled"]
    assert capability.writes == []


def test_standalone_group_permission_change_has_exact_approval_and_readback():
    capability = Capability()
    service = _service(capability, write_enabled=True)
    principal = AuthenticatedPrincipal("admin@example.test")
    plan = service.plan_group_permission_change(
        principal,
        route=_route(),
        group_id="11111111-1111-1111-1111-111111111111",
        product_id="CorporateTax",
        container_identifier="Security",
        permission_identifier="Admin",
        client_id="101",
        operation="add",
    )
    assert plan["permissionPath"] == "/CorporateTax/Security/Admin/101"
    with pytest.raises(ClientVisibilityError, match="approval scope"):
        service.execute_group_access_change(
            principal,
            plan_id=plan["planId"],
            approval=ClientVisibilityApproval(
                grant_id="wrong-grant",
                scope_digest="0" * 64,
                principal_subject=principal.subject,
                expires_at=datetime(2026, 8, 24, 12, 5, tzinfo=UTC),
            ),
        )
    result = service.execute_group_access_change(
        principal,
        plan_id=plan["planId"],
        approval=ClientVisibilityApproval(
            grant_id="permission-grant",
            scope_digest=plan["scopeDigest"],
            principal_subject=principal.subject,
            expires_at=datetime(2026, 8, 24, 12, 5, tzinfo=UTC),
        ),
    )
    assert result["state"] == "verified"
    assert result["evidence"]["readbackVerified"] is True
    assert capability.writes == [
        (
            "permissions",
            [{"op": "add", "path": "/CorporateTax/Security/Admin/101"}],
        )
    ]


@pytest.mark.parametrize("client_id", ["0", "SYS_FIRM"])
def test_standalone_client_targets_block_firm_context(client_id):
    with pytest.raises(ClientVisibilityError, match="non-firm"):
        _service(Capability(), write_enabled=True).plan_change(
            AuthenticatedPrincipal("admin@example.test"),
            route=_route(),
            subject_kind="user",
            subject_id="alice@example.test",
            client_id=client_id,
            operation="add",
        )


def test_skill_and_runtime_pin_canonical_deployment_seam_without_endpoint_invention():
    skill = json.loads(
        (ROOT / "specs/agent-josh/skills/onesource_client_visibility_admin.yaml").read_text(
            encoding="utf-8"
        )
    )["skill"]
    runtime = json.loads(
        (ROOT / "specs/agent-josh/runtime/client_visibility_runtime.json").read_text(
            encoding="utf-8"
        )
    )
    adapter = (
        ROOT / "specs/agent-josh/adapters/client_visibility_capabilities.yaml"
    ).read_text(encoding="utf-8")

    assert skill["id"] == "onesource.client_visibility.admin"
    assert skill["plan_constraints"]["global_write_default_enabled"] is False
    assert skill["plan_constraints"]["api_application_permissions_out_of_scope"] is True
    assert runtime["live_adapter_installed"] is True
    assert runtime["generic_live_executor_enabled"] is False
    assert "operation_id: null" in adapter
    assert "ONESOURCE-Access-Control-API.json" in adapter
    assert "OTP Classic Access Management is never used" in adapter
    assert CLIENT_VISIBILITY_ACTION_ID == "onesource.human_client_visibility.change"
