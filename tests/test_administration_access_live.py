from portal_watcher.administration_access_live import (
    ACCESS_CONTROL_SCOPE,
    ORGANIZATIONS_SCOPE,
    AdministrationAccessAdapterError,
    AdministrationAccessDeploymentPolicy,
    AdministrationAccessHttpResponse,
    OneSourceAdministrationAccessCapability,
)
from portal_watcher.client_visibility import ClientVisibilityRoute
from portal_watcher.configuration import OneSourceTenant, Region


WORKSPACE = "workspace:access-test"
TENANT = "gxj"


def route():
    return ClientVisibilityRoute(
        workspace_id=WORKSPACE,
        workspace_kind="firm_engagement",
        workspace_configuration_version="config:v1",
        workspace_product_route_id="route:platform-access-control",
        tenant_id=TENANT,
        region="EMEA",
        designation="test",
    )


class Tokens:
    def __init__(self):
        self.calls = []

    def configured(self, *, tenant):
        return tenant.id == TENANT

    def access_token(self, *, tenant, scopes):
        self.calls.append((tenant.id, tuple(scopes)))
        return "server-held-token"


class Transport:
    def __init__(self):
        self.calls = []
        self.group_clients = set()
        self.group_products = {"CorporateTax"}
        self.permissions = [
            {"identifier": "Admin", "value": False, "container": {"identifier": "Security"}},
        ]

    def request(self, **kwargs):
        self.calls.append(kwargs)
        method = kwargs["method"]
        url = kwargs["url"]
        if method == "PATCH":
            body = kwargs["body"]
            if url.endswith("/groups/group-1/clients"):
                for item in body:
                    if item["op"] == "add":
                        self.group_clients.add(item["clientId"])
            elif url.endswith("/groups/group-1/assigned-products/bulk"):
                for item in body:
                    if item["op"] == "add":
                        self.group_products.add(item["productId"])
            elif url.endswith("/groups/group-1/permissions"):
                for item in body:
                    if item["op"] == "add":
                        self.permissions[0]["value"] = True
            return AdministrationAccessHttpResponse(204, "", None)
        if url.endswith("/groups"):
            return AdministrationAccessHttpResponse(200, "application/json", {"items": [{"id": "group-1", "name": "Administrator"}]})
        if url.endswith("/v2/users"):
            return AdministrationAccessHttpResponse(200, "application/json", {"items": [{"id": "user-1", "email": "admin@example.test"}]})
        if url.endswith("/clients/101/assigned-users"):
            return AdministrationAccessHttpResponse(200, "application/json", {"items": [{"id": "user-1"}]})
        if url.endswith("/clients/101/assigned-groups"):
            return AdministrationAccessHttpResponse(200, "application/json", {"items": [{"id": "group-1"}] if "101" in self.group_clients else []})
        if url.endswith("/groups/group-1/assigned-clients"):
            return AdministrationAccessHttpResponse(200, "application/json", {"items": [{"clientId": value} for value in sorted(self.group_clients)]})
        if url.endswith("/groups/group-1/assigned-users"):
            return AdministrationAccessHttpResponse(200, "application/json", {"items": [{"userId": "user-1"}]})
        if url.endswith("/products"):
            return AdministrationAccessHttpResponse(200, "application/json", {"items": [{"ssoProductId": "CorporateTax"}, {"ssoProductId": "StatutoryReporting"}]})
        if url.endswith("/groups/group-1/assigned-products"):
            return AdministrationAccessHttpResponse(200, "application/json", {"items": [{"productId": value} for value in sorted(self.group_products)]})
        if url.endswith("/groups/group-1/permissions"):
            return AdministrationAccessHttpResponse(200, "application/json", {"items": list(self.permissions)})
        raise AssertionError(url)


def adapter(*, enabled=True):
    tokens = Tokens()
    transport = Transport()
    capability = OneSourceAdministrationAccessCapability(
        tenant_for_route=lambda current: OneSourceTenant(TENANT, "GXJ", "GXJ", Region.EMEA),
        token_provider=tokens,
        readiness_provider=lambda current: {
            "tenantRouteReady": True,
            "entitlementReady": True,
            "scopeReady": True,
            "featureReady": True,
            "effectivePermissionReady": True,
        },
        policy=AdministrationAccessDeploymentPolicy(
            writes_enabled=enabled,
            designation="test" if enabled else None,
            workspace_id=WORKSPACE if enabled else None,
            tenant_id=TENANT if enabled else None,
        ),
        transport=transport,
    )
    return capability, tokens, transport


def test_adapter_binds_organization_and_access_control_scopes_separately():
    capability, tokens, transport = adapter()
    assert capability.search_users(route=route(), query="admin", limit=50)[0]["id"] == "user-1"
    assert capability.search_groups(route=route(), query="Administrator", limit=50)[0]["id"] == "group-1"
    access = capability.read_client_access(route=route(), client_id="101")
    assert access["users"][0]["id"] == "user-1"
    assert {scope for _, (scope,) in tokens.calls} == {ORGANIZATIONS_SCOPE, ACCESS_CONTROL_SCOPE}
    assert all(call["url"].startswith("https://api-emea.onesourcetax.com/") for call in transport.calls)


def test_group_client_product_and_permission_writes_are_fixed_and_readable():
    capability, _, transport = adapter()
    capability.patch_group_clients(
        route=route(), group_id="group-1", operations=({"op": "add", "clientId": "101"},)
    )
    capability.patch_group_products(
        route=route(), group_id="group-1", operations=({"op": "add", "productId": "StatutoryReporting"},)
    )
    capability.patch_group_permissions(
        route=route(),
        group_id="group-1",
        operations=({"op": "add", "path": "/CorporateTax/Security/Admin/101"},),
    )
    assert capability.read_group_clients(route=route(), group_id="group-1") == [{"clientId": "101"}]
    assert {row["productId"] for row in capability.read_group_products(route=route(), group_id="group-1")} == {"CorporateTax", "StatutoryReporting"}
    assert capability.read_group_permissions(route=route(), group_id="group-1", product_id="CorporateTax", client_id="101")[0]["value"] is True
    patch_calls = [call for call in transport.calls if call["method"] == "PATCH"]
    assert [call["url"].split("/administration/access-control/v1", 1)[1] for call in patch_calls] == [
        "/groups/group-1/clients",
        "/groups/group-1/assigned-products/bulk",
        "/groups/group-1/permissions",
    ]


def test_write_policy_and_permission_chunking_fail_closed():
    capability, _, transport = adapter(enabled=False)
    try:
        capability.patch_group_clients(
            route=route(), group_id="group-1", operations=({"op": "add", "clientId": "101"},)
        )
    except AdministrationAccessAdapterError as error:
        assert str(error) == "administration_access_writes_disabled"
    else:
        raise AssertionError("disabled adapter policy must reject writes")
    assert transport.calls == []

    capability, _, _ = adapter()
    try:
        capability.patch_group_permissions(
            route=route(),
            group_id="group-1",
            operations=tuple({"op": "add", "path": f"/P/C/X{i}/101"} for i in range(101)),
        )
    except AdministrationAccessAdapterError as error:
        assert str(error) == "permission_patch_exceeds_100_operations"
    else:
        raise AssertionError("permission writes must be bounded to 100 operations")


def test_readiness_keeps_independent_gates_visible():
    capability, _, _ = adapter()
    status = capability.readiness(route=route())
    assert status == {
        "configured": True,
        "tenantRouteReady": True,
        "entitlementReady": True,
        "scopeReady": True,
        "featureReady": True,
        "effectivePermissionReady": True,
        "writesEnabledByAdapterPolicy": True,
    }
