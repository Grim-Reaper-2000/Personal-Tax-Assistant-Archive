"""Production composition for canonical human Administration / Access Control.

The composition resolves workspace, tenant, region, OAuth scope inventory,
entitlement, feature status, token provider, policies, and machine permissions
from server-owned dependencies.  Browser/tool callers receive no transport or
endpoint selection seam.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Any, Mapping

from .administration_access_live import (
    ACCESS_CONTROL_SCOPE,
    CANONICAL_CAPABILITY_IDS,
    ORGANIZATIONS_SCOPE,
    AdministrationAccessDeploymentPolicy,
    AdministrationAccessHttpTransport,
    OneSourceAdministrationAccessCapability,
    ScopedTokenProvider,
)
from .administrator_group_access import GovernedAdministratorGroupAccess
from .client_visibility import (
    ClientVisibilityDeploymentPolicy,
    ClientVisibilityRoute,
    GovernedClientVisibilityAdministration,
)
from .configuration import (
    FeatureReadinessStatus,
    OAuthScopeInventoryStatus,
    OneSourceTenant,
    ProductFamily,
    TenantCapabilityAvailability,
)
from .onesource_readiness import OneSourceReadinessProvider
from .website_security import AuthenticatedPrincipal, HostAuthorizer
from .workspace_service import WorkspaceService


class AdministrationAccessCompositionError(RuntimeError):
    """Safe deployment-composition failure."""


class ServerOwnedAdministrationAccessRoutes:
    """Resolve immutable access routes from the selected workspace configuration."""

    def __init__(self, workspaces: WorkspaceService, *, designation: str) -> None:
        if not designation or len(designation) > 64:
            raise ValueError("administration access deployment designation is invalid")
        self._workspaces = workspaces
        self._designation = designation

    def for_principal(self, principal: AuthenticatedPrincipal) -> ClientVisibilityRoute:
        active = self._workspaces.active(principal.subject)
        if active is None:
            raise AdministrationAccessCompositionError("active_workspace_required")
        return self._route(active)

    def for_workspace(self, workspace_id: str) -> ClientVisibilityRoute:
        return self._route(self._workspaces.describe(workspace_id))

    def tenant(self, route: ClientVisibilityRoute) -> OneSourceTenant:
        current = self.for_workspace(route.workspace_id)
        if current != route:
            raise AdministrationAccessCompositionError(
                "administration_access_workspace_route_changed"
            )
        config = self._workspaces.configuration(route.workspace_id)
        return config.tenants[route.tenant_id]

    def _route(self, workspace: Mapping[str, Any]) -> ClientVisibilityRoute:
        workspace_id = str(workspace.get("workspaceId") or "")
        workspace_kind = str(workspace.get("workspaceKind") or "")
        if workspace_kind != "firm_engagement":
            raise AdministrationAccessCompositionError("firm_workspace_required")
        config = self._workspaces.configuration(workspace_id)
        product_route = config.product_routes.get(ProductFamily.PLATFORM)
        if product_route is None or product_route.tenant_id not in config.tenants:
            raise AdministrationAccessCompositionError(
                "platform_administration_workspace_route_required"
            )
        tenant = config.tenants[product_route.tenant_id]
        version = int(workspace.get("configurationVersion") or 0)
        route_digest = hashlib.sha256(
            json.dumps(
                {
                    "workspaceId": workspace_id,
                    "configurationVersion": version,
                    "productRoute": product_route.to_dict(),
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()[:24]
        return ClientVisibilityRoute(
            workspace_id=workspace_id,
            workspace_kind=workspace_kind,
            workspace_configuration_version=f"config:v{version}",
            workspace_product_route_id=f"route:platform-access-control:{route_digest}",
            tenant_id=tenant.id,
            region=tenant.region.value,
            designation=self._designation,
        )


class AdministrationAccessReadiness:
    """Evaluate route, entitlement, both scopes, and feature readiness separately."""

    def __init__(
        self,
        routes: ServerOwnedAdministrationAccessRoutes,
        *,
        live_readiness: OneSourceReadinessProvider | None = None,
    ) -> None:
        self._routes = routes
        self._live_readiness = live_readiness

    def __call__(self, route: ClientVisibilityRoute) -> Mapping[str, Any]:
        empty = {
            "workspaceRouteResolved": False,
            "workspaceKindReady": route.workspace_kind == "firm_engagement",
            "correctTenantReady": False,
            "tenantRouteReady": False,
            "entitlementReady": False,
            "organizationsScopeReady": False,
            "accessControlScopeReady": False,
            "featureReady": False,
        }
        try:
            tenant = self._routes.tenant(route)
            config = self._routes._workspaces.configuration(route.workspace_id)
            product_route = config.product_routes[ProductFamily.PLATFORM]
        except Exception:
            return empty

        live: dict[str, Any] = {}
        if self._live_readiness is not None:
            try:
                live = dict(
                    self._live_readiness.snapshot(
                        workspace_id=route.workspace_id,
                        tenant_id=tenant.id,
                        product=ProductFamily.PLATFORM,
                        required_scopes=(ORGANIZATIONS_SCOPE, ACCESS_CONTROL_SCOPE),
                    )
                )
            except Exception:
                live = {}
        live_valid = bool(
            live.get("status") == "succeeded"
            and live.get("live") is True
            and live.get("tenant_id") == tenant.id
            and live.get("product") == ProductFamily.PLATFORM.value
            and live.get("credentials_or_tokens_returned") is False
        )
        confirmed_scopes = {
            str(item) for item in live.get("confirmed_scopes", ())
        } if live_valid else set()
        authoritative = (
            tenant.oauth_scope_inventory_status
            is OAuthScopeInventoryStatus.AUTHORITATIVE_USER_SUPPLIED
        )
        configured_scopes = set(tenant.oauth_scope_urns) if authoritative else set()
        scopes = confirmed_scopes or configured_scopes

        configured_entitlement = TenantCapabilityAvailability(
            tenant.capability_availability.get(
                ProductFamily.PLATFORM.value,
                TenantCapabilityAvailability.UNKNOWN,
            )
        )
        try:
            entitlement = (
                TenantCapabilityAvailability(str(live.get("entitlement")))
                if live_valid and live.get("entitlement") is not None
                else configured_entitlement
            )
        except ValueError:
            entitlement = configured_entitlement
        configured_feature = FeatureReadinessStatus(
            product_route.feature_readiness_status
        )
        try:
            feature = (
                FeatureReadinessStatus(str(live.get("feature_readiness")))
                if live_valid and live.get("feature_readiness") is not None
                else configured_feature
            )
        except ValueError:
            feature = configured_feature
        return {
            "workspaceRouteResolved": True,
            "workspaceKindReady": True,
            "correctTenantReady": tenant.id == route.tenant_id,
            "tenantRouteReady": product_route.tenant_id == tenant.id,
            "entitlementReady": (
                entitlement is TenantCapabilityAvailability.CONFIRMED_AVAILABLE
            ),
            "organizationsScopeReady": ORGANIZATIONS_SCOPE in scopes,
            "accessControlScopeReady": ACCESS_CONTROL_SCOPE in scopes,
            "featureReady": feature is FeatureReadinessStatus.CONFIRMED_READY,
            "entitlementStatus": entitlement.value,
            "featureStatus": feature.value,
            "scopeInventoryAuthoritative": authoritative,
            "liveReadinessUsed": live_valid,
            "scopeIsNotEntitlement": True,
        }


@dataclass(frozen=True)
class AdministrationAccessDeployment:
    routes: ServerOwnedAdministrationAccessRoutes
    capability: OneSourceAdministrationAccessCapability
    standalone: GovernedClientVisibilityAdministration
    administrator_group: GovernedAdministratorGroupAccess

    def route_for(self, principal: AuthenticatedPrincipal) -> ClientVisibilityRoute:
        return self.routes.for_principal(principal)

    def administration_dependencies(self, *, activity_sink: Any = None):
        from .administration import AdministrationDependencies

        return AdministrationDependencies(
            activity_sink=activity_sink,
            client_visibility=self.standalone,
        )


def build_administration_access_deployment(
    workspaces: WorkspaceService,
    authorizer: HostAuthorizer,
    *,
    token_provider: ScopedTokenProvider,
    live_readiness: OneSourceReadinessProvider | None = None,
    deployment_designation: str = "production",
    writes_enabled: bool = False,
    workspace_allowlist: tuple[str, ...] = (),
    tenant_allowlist: tuple[str, ...] = (),
    capability_allowlist: tuple[str, ...] = (),
    transport: AdministrationAccessHttpTransport | None = None,
) -> AdministrationAccessDeployment:
    """Build one shared adapter for standalone access admin and client onboarding."""

    if writes_enabled and (
        deployment_designation not in {"demo", "test"}
        or len(workspace_allowlist) != 1
        or len(tenant_allowlist) != 1
        or frozenset(capability_allowlist) != CANONICAL_CAPABILITY_IDS
    ):
        raise AdministrationAccessCompositionError(
            "administration_access_write_policy_not_exact"
        )
    routes = ServerOwnedAdministrationAccessRoutes(
        workspaces, designation=deployment_designation
    )
    adapter_policy = AdministrationAccessDeploymentPolicy(
        writes_enabled=writes_enabled,
        designation=deployment_designation if writes_enabled else None,
        workspace_id=workspace_allowlist[0] if writes_enabled else None,
        tenant_id=tenant_allowlist[0] if writes_enabled else None,
        capability_ids=capability_allowlist if writes_enabled else (),
    )
    coordinator_policy = ClientVisibilityDeploymentPolicy(
        global_write_enabled=writes_enabled,
        enabled_designations=("demo", "test"),
        workspace_allowlist=workspace_allowlist,
        tenant_allowlist=tenant_allowlist,
    )
    capability = OneSourceAdministrationAccessCapability(
        tenant_for_route=routes.tenant,
        token_provider=token_provider,
        readiness_provider=AdministrationAccessReadiness(
            routes, live_readiness=live_readiness
        ),
        policy=adapter_policy,
        transport=transport,
    )
    standalone = GovernedClientVisibilityAdministration(
        authorizer=authorizer,
        capability=capability,
        deployment_policy=coordinator_policy,
    )
    administrator_group = GovernedAdministratorGroupAccess(
        authorizer=authorizer,
        capability=capability,
        deployment_policy=coordinator_policy,
    )
    return AdministrationAccessDeployment(
        routes, capability, standalone, administrator_group
    )
