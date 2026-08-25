from __future__ import annotations

import inspect

import pytest

from portal_watcher.administration_access_composition import (
    AdministrationAccessCompositionError,
    build_administration_access_deployment,
)
from portal_watcher.administration_access_live import (
    ACCESS_CONTROL_SCOPE,
    CANONICAL_CAPABILITY_IDS,
    ORGANIZATIONS_SCOPE,
    AdministrationAccessAdapterError,
    AdministrationAccessHttpResponse,
)
from portal_watcher.client_visibility import (
    HUMAN_MANAGE_PERMISSION,
    HUMAN_READ_PERMISSION,
    MACHINE_ACCESS_MANAGE_PERMISSION,
    MACHINE_ACCESS_READ_PERMISSION,
    MACHINE_ADMIN_READ_PERMISSION,
)
from portal_watcher.configuration import (
    AppConfig,
    FeatureReadinessStatus,
    OAuthScopeInventoryStatus,
    OneSourceTenant,
    ProductFamily,
    ProductRoute,
    Region,
    TenantCapabilityAvailability,
)
from portal_watcher.website_security import (
    AuthenticatedPrincipal,
    HostAuthorizer,
    PermissionSnapshot,
)
from portal_watcher.workspace_service import MemoryWorkspaceStore, WorkspaceService


WORKSPACE = "workspace:production-composition"
TENANT = "tenant-emea"


class Permissions:
    def permissions_for(self, principal):
        return PermissionSnapshot(
            frozenset({HUMAN_READ_PERMISSION, HUMAN_MANAGE_PERMISSION}),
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


class Tokens:
    def __init__(self):
        self.calls = []

    def configured(self, *, tenant):
        return tenant.id == TENANT

    def access_token(self, *, tenant, scopes):
        self.calls.append((tenant.id, tuple(scopes)))
        return "server-token"


class Transport:
    def __init__(self):
        self.calls = []

    def request(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs["method"] == "PATCH":
            return AdministrationAccessHttpResponse(204, "", None)
        return AdministrationAccessHttpResponse(200, "application/json", [])


def config(
    *,
    scopes=(ORGANIZATIONS_SCOPE, ACCESS_CONTROL_SCOPE),
    availability=TenantCapabilityAvailability.CONFIRMED_AVAILABLE,
    feature=FeatureReadinessStatus.CONFIRMED_READY,
):
    tenant = OneSourceTenant(
        TENANT,
        "EMEA tenant",
        "EMEA",
        Region.EMEA,
        oauth_scope_inventory_status=OAuthScopeInventoryStatus.AUTHORITATIVE_USER_SUPPLIED,
        oauth_scope_urns=tuple(scopes),
        capability_availability={ProductFamily.PLATFORM.value: availability},
    )
    return AppConfig(
        tenants={TENANT: tenant},
        product_routes={
            ProductFamily.PLATFORM: ProductRoute(
                ProductFamily.PLATFORM,
                TENANT,
                feature_readiness_status=feature,
            )
        },
    )


def workspaces(current=None, *, kind="firm_engagement"):
    service = WorkspaceService(MemoryWorkspaceStore())
    service.seed(
        "human-1",
        workspace_id=WORKSPACE,
        workspace_kind=kind,
        display_name="Production composition",
        owning_organisation="Example firm",
        configuration=current or config(),
    )
    return service


def deployment(current=None, *, writes=False, transport=None):
    workspace_service = workspaces(current)
    tokens = Tokens()
    http = transport or Transport()
    built = build_administration_access_deployment(
        workspace_service,
        HostAuthorizer(Permissions()),
        token_provider=tokens,
        deployment_designation="test" if writes else "production",
        writes_enabled=writes,
        workspace_allowlist=(WORKSPACE,) if writes else (),
        tenant_allowlist=(TENANT,) if writes else (),
        capability_allowlist=(
            tuple(sorted(CANONICAL_CAPABILITY_IDS)) if writes else ()
        ),
        transport=http,
    )
    return built, workspace_service, tokens, http


def test_composition_resolves_server_workspace_route_tenant_region_and_shared_adapter():
    built, _, tokens, transport = deployment()
    principal = AuthenticatedPrincipal("human-1")
    route = built.route_for(principal)
    assert route.workspace_id == WORKSPACE
    assert route.tenant_id == TENANT
    assert route.region == "EMEA"
    assert route.workspace_product_route_id.startswith(
        "route:platform-access-control:"
    )
    assert built.standalone.capability is built.capability
    assert built.administrator_group.capability is built.capability
    assert built.administration_dependencies().client_visibility is built.standalone

    built.standalone.search_users(principal, route=route, query="admin")
    built.standalone.list_products(principal, route=route)
    assert [call[1] for call in tokens.calls] == [
        (ORGANIZATIONS_SCOPE,),
        (ACCESS_CONTROL_SCOPE,),
    ]
    assert all(
        call["url"].startswith("https://api-emea.onesourcetax.com/")
        for call in transport.calls
    )


@pytest.mark.parametrize(
    ("current", "missing"),
    (
        (config(scopes=(ACCESS_CONTROL_SCOPE,)), "organizationsScopeReady"),
        (config(scopes=(ORGANIZATIONS_SCOPE,)), "accessControlScopeReady"),
        (
            config(availability=TenantCapabilityAvailability.CONFIRMED_UNAVAILABLE),
            "entitlementReady",
        ),
        (config(feature=FeatureReadinessStatus.NOT_READY), "featureReady"),
    ),
)
def test_composed_readiness_keeps_scope_entitlement_and_feature_independent(
    current, missing
):
    built, _, _, _ = deployment(current)
    route = built.route_for(AuthenticatedPrincipal("human-1"))
    readiness = built.capability.readiness(route=route)
    assert readiness[missing] is False
    assert readiness["scopeReady"] is (
        readiness["organizationsScopeReady"]
        and readiness["accessControlScopeReady"]
    )


def test_composition_rejects_non_firm_route_stale_route_and_inexact_write_policy():
    corporate = workspaces(config(), kind="corporate_tax_function")
    built = build_administration_access_deployment(
        corporate,
        HostAuthorizer(Permissions()),
        token_provider=Tokens(),
    )
    with pytest.raises(AdministrationAccessCompositionError, match="firm_workspace"):
        built.route_for(AuthenticatedPrincipal("human-1"))

    built, workspace_service, _, transport = deployment()
    route = built.route_for(AuthenticatedPrincipal("human-1"))
    workspace_service.save_configuration(WORKSPACE, config())
    with pytest.raises(AdministrationAccessAdapterError, match="not_ready"):
        built.capability.list_products(route=route)
    assert transport.calls == []

    with pytest.raises(
        AdministrationAccessCompositionError, match="write_policy_not_exact"
    ):
        build_administration_access_deployment(
            workspaces(),
            HostAuthorizer(Permissions()),
            token_provider=Tokens(),
            deployment_designation="test",
            writes_enabled=True,
            workspace_allowlist=(WORKSPACE,),
            tenant_allowlist=(TENANT,),
            capability_allowlist=("onesource.access_control.group.clients.change",),
        )


def test_public_runtime_methods_expose_no_caller_selectable_transport_fields():
    forbidden = {"url", "hostname", "path", "method", "scope", "tenant", "token"}
    methods = (
        "search_users",
        "search_groups",
        "inspect_client_access",
        "inspect_subject_clients",
        "list_products",
        "inspect_group_products",
        "inspect_group_permissions",
        "plan_change",
        "plan_group_product_change",
        "plan_group_permission_change",
    )
    for name in methods:
        parameters = set(
            inspect.signature(
                getattr(
                    build_administration_access_deployment(
                        workspaces(),
                        HostAuthorizer(Permissions()),
                        token_provider=Tokens(),
                    ).standalone,
                    name,
                )
            ).parameters
        )
        assert not (parameters & forbidden)
