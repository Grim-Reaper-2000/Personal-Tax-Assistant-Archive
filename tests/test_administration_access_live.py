import pytest

from portal_watcher.administration_access_live import (
    ACCESS_CONTROL_SCOPE,
    CANONICAL_CAPABILITY_IDS,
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


def adapter(*, enabled=True, readiness=None, transport=None):
    tokens = Tokens()
    transport = transport or Transport()
    capability = OneSourceAdministrationAccessCapability(
        tenant_for_route=lambda current: OneSourceTenant(TENANT, "GXJ", "GXJ", Region.EMEA),
        token_provider=tokens,
        readiness_provider=lambda current: readiness or {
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
            capability_ids=tuple(sorted(CANONICAL_CAPABILITY_IDS)) if enabled else (),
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
        "workspaceRouteResolved": True,
        "workspaceKindReady": True,
        "correctTenantReady": True,
        "tenantRouteReady": True,
        "entitlementReady": True,
        "organizationsScopeReady": True,
        "accessControlScopeReady": True,
        "scopeReady": True,
        "featureReady": True,
        "machineReadPermissionReady": True,
        "machineManagePermissionReady": True,
        "effectivePermissionReady": True,
        "writesEnabledByAdapterPolicy": True,
    }


def test_reads_remain_available_with_writes_disabled_and_scope_gates_are_specific():
    capability, tokens, transport = adapter(enabled=False)
    assert capability.search_users(route=route(), query="admin", limit=10)
    assert capability.list_products(route=route())
    assert transport.calls and tokens.calls

    missing_organizations, _, transport = adapter(
        enabled=False,
        readiness={
            "tenantRouteReady": True,
            "entitlementReady": True,
            "organizationsScopeReady": False,
            "accessControlScopeReady": True,
            "featureReady": True,
        },
    )
    with pytest.raises(AdministrationAccessAdapterError, match="organizationsScopeReady"):
        missing_organizations.search_users(route=route(), query="", limit=10)
    assert missing_organizations.list_products(route=route())

    missing_access, _, _ = adapter(
        enabled=False,
        readiness={
            "tenantRouteReady": True,
            "entitlementReady": True,
            "organizationsScopeReady": True,
            "accessControlScopeReady": False,
            "featureReady": True,
        },
    )
    assert missing_access.search_groups(route=route(), query="Administrator", limit=10)
    with pytest.raises(AdministrationAccessAdapterError, match="accessControlScopeReady"):
        missing_access.list_products(route=route())


@pytest.mark.parametrize(
    ("field", "message"),
    (("entitlementReady", "entitlementReady"), ("featureReady", "featureReady")),
)
def test_entitlement_and_feature_block_independently_of_scope(field, message):
    readiness = {
        "tenantRouteReady": True,
        "entitlementReady": True,
        "organizationsScopeReady": True,
        "accessControlScopeReady": True,
        "featureReady": True,
    }
    readiness[field] = False
    capability, tokens, transport = adapter(enabled=False, readiness=readiness)
    with pytest.raises(AdministrationAccessAdapterError, match=message):
        capability.list_products(route=route())
    assert tokens.calls == [] and transport.calls == []


def test_product_and_permission_pagination_exhausts_total_items():
    class PagedTransport(Transport):
        def request(self, **kwargs):
            if kwargs["method"] == "GET" and kwargs["url"].endswith("/products"):
                self.calls.append(kwargs)
                offset = kwargs["query"]["offset"]
                count = 100 if offset == 0 else 1
                return AdministrationAccessHttpResponse(
                    200,
                    "application/json",
                    [{"ssoProductId": f"P{offset + index}"} for index in range(count)],
                )
            if kwargs["method"] == "GET" and kwargs["url"].endswith("/groups/group-1/permissions"):
                self.calls.append(kwargs)
                offset = kwargs["query"]["offset"]
                count = 100 if offset == 0 else 1
                return AdministrationAccessHttpResponse(
                    200,
                    "application/json",
                    {
                        "_meta": {"totalItems": 101},
                        "items": [
                            {
                                "identifier": f"Permission{offset + index}",
                                "value": False,
                                "container": {"identifier": "Security"},
                            }
                            for index in range(count)
                        ],
                    },
                )
            return super().request(**kwargs)

    capability, _, transport = adapter(enabled=False, transport=PagedTransport())
    assert len(capability.list_products(route=route())) == 101
    assert len(
        capability.read_group_permissions(
            route=route(), group_id="group-1", product_id="P1", client_id="101"
        )
    ) == 101
    page_calls = [call for call in transport.calls if call["method"] == "GET"]
    assert [call["query"]["offset"] for call in page_calls] == [0, 100, 0, 100]


def test_write_allowlists_permission_paths_and_sensitive_token_failures_are_closed():
    capability, _, _ = adapter()
    with pytest.raises(AdministrationAccessAdapterError, match="permission_path"):
        capability.patch_group_permissions(
            route=route(),
            group_id="group-1",
            operations=({"op": "add", "path": "/P/C/Permission"},),
        )
    with pytest.raises(AdministrationAccessAdapterError, match="client_target"):
        capability.patch_group_clients(
            route=route(),
            group_id="group-1",
            operations=({"op": "add", "clientId": "SYS_FIRM"},),
        )

    class LeakingTokens(Tokens):
        def access_token(self, *, tenant, scopes):
            raise RuntimeError("Bearer highly-sensitive-token")

    safe = OneSourceAdministrationAccessCapability(
        tenant_for_route=lambda current: OneSourceTenant(TENANT, "GXJ", "GXJ", Region.EMEA),
        token_provider=LeakingTokens(),
        readiness_provider=lambda current: {
            "tenantRouteReady": True,
            "entitlementReady": True,
            "scopeReady": True,
            "featureReady": True,
        },
        transport=Transport(),
    )
    with pytest.raises(AdministrationAccessAdapterError) as failure:
        safe.search_users(route=route(), query="", limit=10)
    assert str(failure.value) == "administration_access_token_unavailable"
    assert "sensitive" not in str(failure.value)
