"""Governed Administration projection over settings, permissions, and Platform Tools.

This module owns no credentials, identity records, organisation guesses, or vendor
HTTP clients. It composes existing server-owned boundaries and reports unavailable
providers truthfully when a deployment has not installed them.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence

from .capability_reconciliation import reconcile_platform_actions
from .configuration import (
    EXPECTED_OAUTH_SCOPES_BY_PRODUCT,
    OneSourceTenant,
    ProductFamily,
    ProductRoute,
    product_capability_validation,
    redact_secrets,
)
from .onesource_readiness import OneSourceReadinessProvider
from .platform_tools import build_tool_catalogue
from .settings_transport import SettingsTransport
from .website_security import AuthenticatedPrincipal, HostAuthorizer, PermissionSnapshot


ADMINISTRATION_SCHEMA_VERSION = 1
ADMINISTRATION_CONTRACT = "agent_josh_administration_v1"


class OrganizationProvider(Protocol):
    """Deployment-owned organisation/tenancy directory seam."""

    def snapshot(self, principal: AuthenticatedPrincipal) -> Mapping[str, Any]: ...


class AdministrationActivitySink(Protocol):
    """Future canonical Activity store seam; this module does not invent storage."""

    def append(self, event: Mapping[str, Any]) -> None: ...


class PlatformToolCatalogueProvider(Protocol):
    """Return the canonical server-owned Platform Tool projection."""

    def catalogue(
        self,
        *,
        human_permissions: Sequence[str] = (),
        machine_permissions: Sequence[str] = (),
    ) -> Mapping[str, Any]: ...


class PlatformVerticalSliceProvider(Protocol):
    """Return action-specific deployment readiness without exposing credentials."""

    def readiness(self, principal: AuthenticatedPrincipal) -> Mapping[str, Any]: ...


class ClientVisibilityCatalogueProvider(Protocol):
    """Standalone governed human client-visibility tool/skill projection."""

    def catalogue(self) -> Mapping[str, Any]: ...


class CommittedPlatformToolCatalogue:
    """Read the committed public registry without installing a live adapter."""

    def __init__(self, repository_root: Path) -> None:
        registry_path = repository_root / "specs" / "tr-public-portal" / "capability-registry" / "registry.json"
        public_registry = json.loads(registry_path.read_text(encoding="utf-8"))
        self.public_registry = public_registry
        self.reconciliation = reconcile_platform_actions(public_registry)

    def catalogue(
        self,
        *,
        human_permissions: Sequence[str] = (),
        machine_permissions: Sequence[str] = (),
    ) -> Mapping[str, Any]:
        return build_tool_catalogue(
            self.reconciliation,
            self.public_registry,
            human_permissions=human_permissions,
            machine_permissions=machine_permissions,
            configured_action_ids=(),
            live_validated_action_ids=(),
        )


@dataclass(frozen=True)
class AdministrationDependencies:
    organization_provider: OrganizationProvider | None = None
    activity_sink: AdministrationActivitySink | None = None
    tool_catalogue: PlatformToolCatalogueProvider | None = None
    platform_vertical_slice: PlatformVerticalSliceProvider | None = None
    onesource_readiness: OneSourceReadinessProvider | None = None
    client_visibility: ClientVisibilityCatalogueProvider | None = None


class AdministrationService:
    """Build one secret-free, permission-gated operational configuration view."""

    def __init__(
        self,
        transport: SettingsTransport,
        authorizer: HostAuthorizer,
        *,
        dependencies: AdministrationDependencies | None = None,
        repository_root: Path | None = None,
    ) -> None:
        if transport.authorizer is not authorizer:
            raise ValueError("Administration and SettingsTransport must share one authorizer")
        self.transport = transport
        self.authorizer = authorizer
        supplied = dependencies or AdministrationDependencies()
        tool_catalogue = supplied.tool_catalogue
        if tool_catalogue is None:
            try:
                root = repository_root or Path(__file__).resolve().parents[2]
                tool_catalogue = CommittedPlatformToolCatalogue(root)
            except Exception:
                tool_catalogue = None
        self.dependencies = AdministrationDependencies(
            organization_provider=supplied.organization_provider,
            activity_sink=supplied.activity_sink,
            tool_catalogue=tool_catalogue,
            platform_vertical_slice=supplied.platform_vertical_slice,
            onesource_readiness=supplied.onesource_readiness,
            client_visibility=supplied.client_visibility,
        )

    def snapshot(self, principal: AuthenticatedPrincipal) -> dict[str, Any]:
        if not self.authorizer.authorize_surface(principal, "administration"):
            raise PermissionError("Administration is not authorised")
        summary = self._dispatch("summary", principal)
        schema = self._dispatch("schema", principal)
        readiness = self._dispatch("onboarding.readiness", principal)
        permissions = self.authorizer.permission_snapshot(principal)
        if permissions is None:
            raise PermissionError("permission provider is unavailable")

        organization = self._organization(principal)
        tools = self._tools(permissions)
        routes = self._routes(principal, summary)
        operation_states = self._operation_states(principal)
        connections = self._connections(summary, operation_states)
        platform = self._platform(tools, principal)
        access = self._access(
            permissions,
            platform,
            self._client_visibility(),
        )

        connection_ready = all(
            item["connectionReady"]
            for group in (connections["onesource"], connections["intelligence"])
            for item in group
        ) and bool(connections["onesource"] and connections["intelligence"])
        route_ready = bool(routes["items"]) and all(item["routeReady"] for item in routes["items"])
        capability_ready = bool(routes["items"]) and all(
            item.get("capabilityExecutable") for item in routes["items"]
        )
        tool_summary = platform["summary"]
        operationally_available = bool(
            connection_ready
            and route_ready
            and capability_ready
            and tool_summary["executionReady"]
            and tool_summary["liveValidated"]
        )
        stages = {
            "onboardingComplete": bool(readiness.get("setup_complete")),
            "connectionReady": connection_ready,
            "routeReady": route_ready,
            "capabilityReady": capability_ready,
            "contractBound": bool(tool_summary["contractExecutionReady"]),
            "authorised": bool(tool_summary["authorised"]),
            "executionReady": bool(tool_summary["executionReady"]),
            "liveValidated": bool(tool_summary["liveValidated"]),
            "operationallyAvailable": operationally_available,
        }
        blockers, next_steps = self._blockers_and_steps(
            organization=organization,
            connections=connections,
            routes=routes,
            platform=platform,
            stages=stages,
        )
        return {
            "schemaVersion": ADMINISTRATION_SCHEMA_VERSION,
            "contract": ADMINISTRATION_CONTRACT,
            "configurationVersion": summary.get(
                "workspace_configuration_version", summary.get("schema_version")
            ),
            "workspaceId": summary.get("workspace_id"),
            "workspaceScoped": bool(summary.get("workspace_id")),
            "permissionGated": True,
            "authority": {
                "principalSubject": principal.subject,
                "personaOrCommanderGrantsAuthority": False,
                "humanAndMachinePermissionsSeparate": True,
                "settingsMutationsUseSettingsTransport": True,
                "platformMutationsUseCanonicalTools": True,
                "rawCredentialsEchoed": False,
            },
            "overview": {
                "stages": stages,
                "configuredCounts": {
                    "organizations": len(organization.get("items", [])),
                    "onesourceTenants": len(connections["onesource"]),
                    "intelligenceProviders": len(connections["intelligence"]),
                    "highqConnections": len(connections["highq"]),
                    "productRoutes": len(routes["items"]),
                },
                "blockers": blockers,
                "nextSafeSteps": next_steps,
            },
            "organization": organization,
            "connections": connections,
            "routing": routes,
            "platform": platform,
            "access": access,
            "preferences": {
                "profile": summary.get("profile", {}),
                "schema": {
                    "productFamilies": schema.get("product_families", []),
                    "productLabels": schema.get("product_labels", {}),
                    "productCatalog": schema.get("product_catalog", []),
                    "providerTypes": schema.get("provider_types", []),
                    "regions": schema.get("regions", []),
                    "clientManagerSupport": schema.get("client_manager_support", []),
                    "discoveryModes": schema.get("discovery_modes", []),
                    "featureReadinessStatuses": schema.get(
                        "feature_readiness_statuses", []
                    ),
                },
            },
            "operations": operation_states,
            "activity": {
                "providerConfigured": self.dependencies.activity_sink is not None,
                "eventsAreAppendOnly": True,
                "settingsEventPayloadContainsSecrets": False,
                "state": "available" if self.dependencies.activity_sink is not None else "unavailable",
                "blocker": None if self.dependencies.activity_sink is not None else "canonical_activity_store_not_configured",
            },
        }

    def record_settings_activity(
        self,
        principal: AuthenticatedPrincipal,
        operation: str,
        result: Any,
    ) -> bool:
        sink = self.dependencies.activity_sink
        if sink is None:
            return False
        resource = self._resource_reference(result)
        try:
            summary = self._dispatch("summary", principal)
        except Exception:
            summary = {}
        event = {
            "schemaVersion": 1,
            "eventType": "settings.configuration.changed",
            "actor": {"subject": principal.subject, "principalType": "human"},
            "operation": operation,
            "outcome": "succeeded",
            "resource": resource,
            "workspace": {
                "workspaceId": summary.get("workspace_id"),
                "configurationVersion": summary.get("workspace_configuration_version"),
            },
            "safeSummary": "A governed configuration operation completed through SettingsTransport.",
            "containsCredentialValues": False,
            "personaOrCommanderAuthorityUsed": False,
        }
        sink.append(event)
        return True

    def _dispatch(self, operation: str, principal: AuthenticatedPrincipal, payload: Mapping[str, Any] | None = None) -> Any:
        return self.transport.dispatch(operation, principal=principal, payload=payload or {})

    def _organization(self, principal: AuthenticatedPrincipal) -> dict[str, Any]:
        provider = self.dependencies.organization_provider
        if provider is None:
            return {
                "state": self._state(True, True, False, True, "organization_provider_not_configured"),
                "items": [],
                "inferredFromEmailOrTenant": False,
                "nextSafeStep": "Install a versioned organisation provider backed by an authoritative directory.",
            }
        try:
            raw = provider.snapshot(principal)
            safe = redact_secrets(dict(raw))
            items = list(safe.get("items", [])) if isinstance(safe, Mapping) else []
            return {
                "state": self._state(True, True, True, True, None),
                "items": items,
                "inferredFromEmailOrTenant": False,
                "nextSafeStep": None,
            }
        except Exception:
            return {
                "state": self._state(True, True, False, False, "organization_provider_unavailable"),
                "items": [],
                "inferredFromEmailOrTenant": False,
                "nextSafeStep": "Restore the configured organisation provider; do not infer organisation context.",
            }

    def _tools(self, permissions: PermissionSnapshot) -> Mapping[str, Any]:
        provider = self.dependencies.tool_catalogue
        if provider is None:
            return {"summary": {}, "tools": [], "providerUnavailable": True}
        machine = sorted({grant for values in permissions.machine_permissions.values() for grant in values})
        try:
            return provider.catalogue(
                human_permissions=sorted(permissions.human_permissions),
                machine_permissions=machine,
            )
        except Exception:
            return {"summary": {}, "tools": [], "providerUnavailable": True}

    def _routes(self, principal: AuthenticatedPrincipal, summary: Mapping[str, Any]) -> dict[str, Any]:
        items = []
        configured = {
            str(route.get("product")): dict(route)
            for route in summary.get("product_routes", [])
            if route.get("product")
        }
        enabled = list((summary.get("profile") or {}).get("enabled_products") or [])
        products = list(dict.fromkeys((*enabled, *configured)))
        for product in products:
            route = configured.get(product)
            if route is None:
                items.append({
                    "product": product,
                    "configured": False,
                    "configuredRoute": None,
                    "routeReady": False,
                    "connectionReady": False,
                    "capabilityExecutable": False,
                    "capabilityValidation": None,
                    "clientManagerReady": False,
                    "blocker": "explicit_product_route_required",
                    "nextSafeStep": "Select this product's tenant and discovery semantics. No workspace-global tenant fallback will be used.",
                })
                continue
            try:
                resolved = self._dispatch("product_routes.resolve", principal, {"product": product})
                client_manager = resolved.get("client_manager", {})
                tenant = resolved.get("tenant", {})
                # resolve_product intentionally never exposes secret state; join it from the sanitized tenant summary.
                configured_tenant = next(
                    (item for item in summary.get("tenants", []) if item.get("id") == tenant.get("id")),
                    {},
                )
                if product == ProductFamily.PLATFORM.value:
                    mode = configured_tenant.get("platform_oauth_mode")
                    if mode == "client_assertion":
                        credential_ready = bool(configured_tenant.get("client_assertion_configured"))
                    elif mode == "client_secret":
                        credential_ready = bool(configured_tenant.get("client_secret_configured"))
                    else:
                        credential_ready = bool(
                            configured_tenant.get("client_secret_configured")
                            or configured_tenant.get("client_assertion_configured")
                        )
                else:
                    credential_ready = bool(configured_tenant.get("client_secret_configured"))
                route_ready = bool(tenant.get("id") and credential_ready)
                connection_ready = bool(
                    credential_ready
                    and (configured_tenant.get("connection_test") or {}).get("connected")
                )
                validation = dict(resolved.get("capability_validation") or {})
                live_discovery = self._live_discovery(
                    principal,
                    summary,
                    product,
                    tenant.get("id"),
                )
                if live_discovery is not None:
                    validation = product_capability_validation(
                        OneSourceTenant.from_dict(configured_tenant),
                        ProductRoute.from_dict(route),
                        explicit_workspace_route=True,
                        live_discovery=live_discovery,
                    )
                capability_executable = bool(
                    route_ready
                    and connection_ready
                    and validation.get("prerequisites_ready")
                )
                if not route_ready:
                    blocker = "tenant_or_credential_not_ready"
                    next_step = "Configure the routed tenant credential, then test the connection."
                elif not connection_ready:
                    blocker = "routed_tenant_connection_not_ready"
                    next_step = "Run the bounded tenant connection test."
                elif not validation.get("prerequisites_ready"):
                    blocker = (validation.get("blockers") or ["capability_validation_failed"])[0]
                    next_step = "Confirm tenant entitlement, required scopes, and feature readiness independently."
                else:
                    blocker = None
                    next_step = None
                items.append({
                    **resolved,
                    "configured": True,
                    "configuredRoute": route,
                    "routeReady": route_ready,
                    "connectionReady": connection_ready,
                    "capabilityExecutable": capability_executable,
                    "capabilityValidation": validation,
                    "liveDiscovery": live_discovery,
                    "clientManagerReady": self._client_manager_ready(client_manager),
                    "blocker": blocker,
                    "nextSafeStep": next_step,
                })
            except Exception:
                items.append({
                    "product": product,
                    "configured": True,
                    "configuredRoute": route,
                    "routeReady": False,
                    "connectionReady": False,
                    "capabilityExecutable": False,
                    "capabilityValidation": None,
                    "clientManagerReady": False,
                    "blocker": "route_resolution_failed",
                    "nextSafeStep": "Correct the product-specific route using the existing settings contract.",
                })
        return {
            "items": items,
            "enabledProductCount": len(enabled),
            "configuredRouteCount": len(configured),
            "unresolvedProducts": [
                product for product in enabled if product not in configured
            ],
            "explicitRoutesRequired": True,
            "workspaceGlobalFallbackAllowed": False,
            "productSpecificClientManagerSemantics": True,
        }

    def _live_discovery(
        self,
        principal: AuthenticatedPrincipal,
        summary: Mapping[str, Any],
        product: str,
        tenant_id: Any,
    ) -> dict[str, Any] | None:
        provider = self.dependencies.onesource_readiness
        if provider is None or not isinstance(tenant_id, str) or not tenant_id:
            return None
        try:
            family = ProductFamily(product)
            result = provider.snapshot(
                workspace_id=(
                    str(summary.get("workspace_id"))
                    if summary.get("workspace_id") is not None
                    else None
                ),
                tenant_id=tenant_id,
                product=family,
                required_scopes=EXPECTED_OAUTH_SCOPES_BY_PRODUCT.get(family, ()),
            )
            return redact_secrets(dict(result))
        except Exception:
            return {
                "schema_version": 1,
                "status": "failed",
                "live": False,
                "tenant_id": tenant_id,
                "product": product,
                "observed_at": None,
                "evidence_id": None,
                "credentials_or_tokens_returned": False,
                "blocker": "live_readiness_discovery_unavailable",
            }

    def _connections(self, summary: Mapping[str, Any], operation_states: list[dict[str, Any]]) -> dict[str, Any]:
        operation_by_name = {item["name"]: item["state"] for item in operation_states}
        return {
            "onesource": [
                self._connection_item(
                    item,
                    "tenants.test",
                    "client_secret_configured",
                    operation_by_name,
                    self._tester_descriptor("onesource", item),
                )
                for item in summary.get("tenants", [])
            ],
            "intelligence": [
                self._connection_item(
                    item,
                    "providers.test",
                    "secret_configured",
                    operation_by_name,
                    self._tester_descriptor("provider", item),
                )
                for item in summary.get("ai_providers", [])
            ],
            "highq": [
                {
                    **self._connection_item(
                        item,
                        "highq.test",
                        "auth_configured",
                        operation_by_name,
                        self._tester_descriptor("highq", item),
                    ),
                    "optional": True,
                }
                for item in summary.get("highq_connections", [])
            ],
            "highqOptional": True,
        }

    @staticmethod
    def _connection_item(
        item: Mapping[str, Any],
        test_operation: str,
        secret_key: str,
        operation_states: Mapping[str, Mapping[str, Any]],
        tester: Mapping[str, Any],
    ) -> dict[str, Any]:
        test = dict(item.get("connection_test") or {})
        configured = bool(item.get(secret_key))
        ready = configured and bool(test.get("connected"))
        if not configured:
            blocker = "credential_not_configured"
            next_step = "Store a credential through the write-only secret boundary."
        elif not test.get("connected"):
            blocker = test.get("status") or "connection_not_tested"
            next_step = "Run the bounded connection test and inspect its safe result code."
        else:
            blocker = None
            next_step = None
        safe_item = dict(item)
        safe_item.update({
            "configured": configured,
            "connectionReady": ready,
            "blocker": blocker,
            "nextSafeStep": next_step,
            "testOperation": test_operation,
            "testAuthorised": bool(operation_states.get(test_operation, {}).get("available")),
            "tester": dict(tester),
            "boundedTestAvailable": bool(
                tester.get("installed")
                and operation_states.get(test_operation, {}).get("available")
            ),
        })
        return safe_item

    def _tester_descriptor(
        self, kind: str, item: Mapping[str, Any]
    ) -> dict[str, Any]:
        service = self.transport.service
        if kind == "onesource":
            tester = getattr(service, "onesource_tester", None)
        elif kind == "highq":
            tester = getattr(service, "highq_tester", None)
        else:
            provider_type = item.get("provider_type")
            tester = getattr(service, "provider_testers", {}).get(provider_type)
            if tester is None:
                tester = next(
                    (
                        value
                        for key, value in getattr(service, "provider_testers", {}).items()
                        if getattr(key, "value", key) == provider_type
                    ),
                    None,
                )
        if tester is None:
            return {
                "installed": False,
                "mode": "unavailable",
                "externalCallPossible": False,
                "readOnly": True,
            }
        return {
            "installed": True,
            "mode": str(getattr(tester, "mode", "deployment_adapter")),
            "externalCallPossible": bool(
                getattr(tester, "external_calls_possible", True)
            ),
            "readOnly": bool(getattr(tester, "read_only", True)),
        }

    def _platform(self, catalogue: Mapping[str, Any], principal: AuthenticatedPrincipal) -> dict[str, Any]:
        summary = catalogue.get("summary") or {}
        normalized = {
            "declared": int(summary.get("declared", 65)),
            "implemented": int(summary.get("implemented", 65 if catalogue.get("tools") else 0)),
            "configured": int(summary.get("configured", 0)),
            "authorised": int(summary.get("authorised", 0)),
            "contractExecutionReady": int(summary.get("contractExecutionReady", 0)),
            "executionReady": int(summary.get("executionReady", 0)),
            "liveValidated": int(summary.get("liveValidated", 0)),
        }
        domains: dict[str, dict[str, Any]] = {}
        for tool in catalogue.get("tools", []):
            domain = str(tool.get("domain") or "unknown")
            row = domains.setdefault(domain, {"domain": domain, "declared": 0, "configured": 0, "executionReady": 0, "liveValidated": 0})
            row["declared"] += 1
            maturity = tool.get("maturity") or {}
            row["configured"] += int(bool(maturity.get("configured")))
            row["executionReady"] += int(bool(maturity.get("executionReady")))
            row["liveValidated"] += int(bool(maturity.get("liveValidated")))
        covered = {
            "accounts": "Platform accounts",
            "clients": "Clients",
            "entities": "Entities",
            "reference_data": "Reference data",
            "users": "Users",
            "groups": "Groups",
            "permissions": "Human permissions",
            "api_permissions": "Machine / API permissions",
        }
        domain_items = []
        for key, label in covered.items():
            row = domains.get(key, {"domain": key, "declared": 0, "configured": 0, "executionReady": 0, "liveValidated": 0})
            blocker = None if row["executionReady"] else "supported_adapter_or_contract_evidence_missing"
            domain_items.append({
                **row,
                "label": label,
                "blocker": blocker,
                "nextSafeStep": None if blocker is None else "Configure an evidenced adapter and required permission/readback policy.",
            })
        slice_provider = self.dependencies.platform_vertical_slice
        if slice_provider is None:
            vertical_slices = [{
                "actionId": "platform.entities.list",
                "declared": True,
                "implemented": True,
                "configured": False,
                "authorised": False,
                "contractExecutionReady": True,
                "executionReady": False,
                "liveValidated": False,
                "blocker": "platform_entities_adapter_not_configured",
            }]
        else:
            try:
                vertical_slices = [dict(redact_secrets(dict(slice_provider.readiness(principal))))]
            except Exception:
                vertical_slices = [{
                    "actionId": "platform.entities.list",
                    "declared": True,
                    "implemented": True,
                    "configured": False,
                    "authorised": False,
                    "contractExecutionReady": True,
                    "executionReady": False,
                    "liveValidated": False,
                    "blocker": "platform_entities_readiness_unavailable",
                }]
        return {
            "summary": normalized,
            "domains": domain_items,
            "verticalSlices": vertical_slices,
            "rawHttpEscapeHatchAvailable": False,
            "unsupportedCapabilityInvented": False,
        }

    def _client_visibility(self) -> dict[str, Any]:
        provider = self.dependencies.client_visibility
        if provider is None:
            return {
                "configured": False,
                "globalWriteDefaultEnabled": False,
                "humanVisibilitySeparateFromApiApplicationPermissions": True,
                "otpClassicAccessManagementUsed": False,
                "operations": [],
                "deploymentSeam": "canonical_client_visibility_adapter_not_configured",
            }
        try:
            return dict(redact_secrets(dict(provider.catalogue())))
        except Exception:
            return {
                "configured": False,
                "globalWriteDefaultEnabled": False,
                "humanVisibilitySeparateFromApiApplicationPermissions": True,
                "otpClassicAccessManagementUsed": False,
                "operations": [],
                "deploymentSeam": "client_visibility_catalogue_unavailable",
            }

    @staticmethod
    def _access(
        permissions: PermissionSnapshot,
        platform: Mapping[str, Any],
        client_visibility: Mapping[str, Any],
    ) -> dict[str, Any]:
        domain_by_name = {item["domain"]: item for item in platform.get("domains", [])}
        return {
            "users": domain_by_name.get("users", {}),
            "groups": domain_by_name.get("groups", {}),
            "humanPermissions": {
                "effective": sorted(permissions.human_permissions),
                "platform": domain_by_name.get("permissions", {}),
                "source": "host_permission_provider",
            },
            "machineApiPermissions": {
                "byProduct": {key: sorted(value) for key, value in sorted(permissions.machine_permissions.items())},
                "platform": domain_by_name.get("api_permissions", {}),
                "canBeSatisfiedByHumanGrant": False,
            },
            "humanClientVisibility": dict(client_visibility),
        }

    def _operation_states(self, principal: AuthenticatedPrincipal) -> list[dict[str, Any]]:
        availability = getattr(self.transport.secret_sink, "available", None)
        secret_storage_available = bool(availability and availability())
        return [
            {
                "name": item.name,
                "mutation": item.mutation,
                "handlesSecret": item.handles_secret,
                "state": self.authorizer.operation_state(
                    principal,
                    item.name,
                    mutation=item.mutation,
                    handles_secret=item.handles_secret,
                    secret_storage_available=secret_storage_available,
                ),
            }
            for item in self.transport.operations()
        ]

    @staticmethod
    def _client_manager_ready(value: Mapping[str, Any]) -> bool:
        effective = value.get("effective_discovery_mode")
        support = value.get("product_support")
        if effective == "client_manager":
            return bool(value.get("tenant_enabled") and support != "unsupported")
        return effective == "native"

    @staticmethod
    def _state(declared: bool, implemented: bool, configured: bool, authorised: bool, blocker: str | None) -> dict[str, Any]:
        return {
            "declared": declared,
            "implemented": implemented,
            "configured": configured,
            "authorised": authorised,
            "available": implemented and configured and authorised and blocker is None,
            "blocker": blocker,
        }

    @staticmethod
    def _resource_reference(result: Any) -> dict[str, Any]:
        if not isinstance(result, Mapping):
            return {"type": "settings", "id": None}
        for field, resource_type in (
            ("id", "settings"),
            ("tenant_id", "onesource_tenant"),
            ("provider_id", "ai_provider"),
            ("connection_id", "highq_connection"),
            ("product", "product_route"),
        ):
            value = result.get(field)
            if value is not None:
                return {"type": resource_type, "id": str(value)}
        return {"type": "settings", "id": None}

    @staticmethod
    def _blockers_and_steps(
        *,
        organization: Mapping[str, Any],
        connections: Mapping[str, Any],
        routes: Mapping[str, Any],
        platform: Mapping[str, Any],
        stages: Mapping[str, bool],
    ) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
        blockers: list[dict[str, str]] = []
        steps: list[dict[str, str]] = []
        if not organization.get("state", {}).get("available"):
            blockers.append({"code": str(organization.get("state", {}).get("blocker")), "area": "organization"})
            steps.append({"code": "configure_organization_provider", "area": "organization"})
        if not stages["connectionReady"]:
            blockers.append({"code": "required_connection_not_ready", "area": "connections"})
            steps.append({"code": "configure_and_test_required_connections", "area": "connections"})
        if not stages["routeReady"]:
            blockers.append({"code": "product_route_not_ready", "area": "routing"})
            steps.append({"code": "resolve_product_routes", "area": "routing"})
        if not stages["capabilityReady"]:
            blockers.append({"code": "capability_validation_incomplete", "area": "routing"})
            steps.append({"code": "confirm_entitlement_scopes_and_features", "area": "routing"})
        if not platform.get("summary", {}).get("executionReady"):
            blockers.append({"code": "no_platform_tool_execution_ready", "area": "platform"})
            steps.append({"code": "install_supported_platform_adapters", "area": "platform"})
        if not platform.get("summary", {}).get("liveValidated"):
            blockers.append({"code": "no_platform_tool_live_validated", "area": "platform"})
            steps.append({"code": "perform_scoped_live_validation", "area": "platform"})
        return blockers, steps
