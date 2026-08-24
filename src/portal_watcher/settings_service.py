"""UX-ready settings service shared by web, mobile, and extension clients."""

from __future__ import annotations

from datetime import UTC, datetime
from dataclasses import replace
import re
from typing import Any, Callable, Mapping, Protocol

from .configuration import (
    AIProviderConfig,
    AppConfig,
    ClientManagerSupport,
    ConnectionTestRecord,
    ConfigurationError,
    DiscoveryMode,
    EntityCompletionMode,
    FeatureReadinessStatus,
    HighQConnection,
    OneSourceTenant,
    OAuthScopeInventoryStatus,
    PlatformOAuthMode,
    ProductFamily,
    PRODUCT_DEFINITIONS,
    PRODUCT_LABELS,
    AGENT_JOSH_ENABLED_PRODUCTS,
    ProductRoute,
    ProviderType,
    REGION_API_BASE_URLS,
    Region,
    SecretStore,
    SurfaceAvailability,
    TenantCapabilityAvailability,
    UserProfile,
    client_manager_route,
    classify_surface,
    ordered_providers,
    product_capability_validation,
    redact_secrets,
    sanitized_config_summary,
)


class ConfigStore(Protocol):
    def load(self) -> AppConfig: ...

    def save(self, config: AppConfig) -> None: ...


class ProviderConnectionTester(Protocol):
    def test(self, config: AIProviderConfig, credential: str) -> Mapping[str, Any]:
        """Perform a bounded provider-specific check and return non-secret facts."""


class HighQConnectionTester(Protocol):
    def test(self, config: HighQConnection, credential: str | None) -> Mapping[str, Any]:
        """Perform a bounded HighQ check and return non-secret facts."""


class OneSourceConnectionTester(Protocol):
    def test(self, config: OneSourceTenant, credential: str) -> Mapping[str, Any]:
        """Perform a bounded ONESOURCE authentication/readiness check."""


class SettingsService:
    """Transactional CRUD boundary over the versioned application settings."""

    def __init__(
        self,
        store: ConfigStore,
        secrets: SecretStore,
        *,
        provider_testers: Mapping[ProviderType, ProviderConnectionTester] | None = None,
        highq_tester: HighQConnectionTester | None = None,
        onesource_tester: OneSourceConnectionTester | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.store = store
        self.secrets = secrets
        self.provider_testers = dict(provider_testers or {})
        self.highq_tester = highq_tester
        self.onesource_tester = onesource_tester
        self.clock = clock or (lambda: datetime.now(UTC))

    def summary(self) -> dict[str, Any]:
        return sanitized_config_summary(self.store.load(), self.secrets)

    def schema(self) -> dict[str, Any]:
        """Return stable enum/options metadata for any responsive client."""

        return {
            "schema_version": 1,
            "client_contract": "shared_backend_settings_v1",
            "regions": [item.value for item in Region],
            "region_api_base_urls": dict(REGION_API_BASE_URLS),
            "product_families": [item.value for item in AGENT_JOSH_ENABLED_PRODUCTS],
            "product_labels": {item.value: PRODUCT_LABELS[item] for item in ProductFamily},
            "product_catalog": [
                PRODUCT_DEFINITIONS[item].to_dict(item) for item in ProductFamily
            ],
            "provider_types": [item.value for item in ProviderType],
            "platform_oauth_modes": [item.value for item in PlatformOAuthMode],
            "client_manager_support": [item.value for item in ClientManagerSupport],
            "discovery_modes": [item.value for item in DiscoveryMode],
            "entity_completion_modes": [item.value for item in EntityCompletionMode],
            "feature_readiness_statuses": [item.value for item in FeatureReadinessStatus],
            "oauth_scope_inventory_statuses": [item.value for item in OAuthScopeInventoryStatus],
            "tenant_capability_availability_statuses": [
                item.value for item in TenantCapabilityAvailability
            ],
            "surface_availability": [item.value for item in SurfaceAvailability],
            "secret_reference_kinds": ["env", "keyring", "credential_store"],
            "operations": {
                "profile": ["get", "update"],
                "onboarding": ["readiness", "resume"],
                "tenants": ["list", "create", "upsert", "update", "delete", "set_default", "test_connection"],
                "product_routes": ["list", "set", "delete", "resolve"],
                "highq_connections": ["list", "create", "upsert", "update", "delete", "set_default", "select", "test_connection"],
                "ai_providers": ["list", "create", "upsert", "update", "delete", "set_default", "select", "test_connection"],
            },
        }

    def update_profile(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Idempotently update durable first-run/profile choices."""

        def change(config: AppConfig) -> AppConfig:
            merged = {**config.profile.to_dict(), **dict(payload)}
            return replace(config, profile=UserProfile.from_dict(merged))

        updated = self._change(change)
        return updated.profile.to_dict()

    def onboarding_readiness(self) -> dict[str, Any]:
        """Return a secret-free, derivable resume contract for a first-run client."""

        config = self.store.load()
        summary = sanitized_config_summary(config, self.secrets)
        commander_ready = bool(config.profile.commander_name)
        enabled_products = list(config.profile.enabled_products)

        enabled_providers = [item for item in summary["ai_providers"] if item["enabled"]]
        default_provider = next((item for item in enabled_providers if item["is_default"]), None)
        provider_ready = bool(
            default_provider
            and default_provider["secret_configured"]
            and default_provider["connection_test"]["connected"]
        )

        default_tenant = next((item for item in summary["tenants"] if item["is_default"]), None)
        tenant_ready = bool(default_tenant and default_tenant["client_secret_configured"])
        unresolved_routes = [
            product.value for product in enabled_products if product not in config.product_routes
        ]
        route_ready = bool(enabled_products) and not unresolved_routes

        highq_default = next((item for item in summary["highq_connections"] if item["is_default"]), None)
        highq_configured = bool(summary["highq_connections"])
        highq_ready = bool(
            not highq_configured
            or (
                highq_default
                and (not highq_default["auth_reference_configured"] or highq_default["auth_configured"])
                and highq_default["connection_test"]["connected"]
            )
        )

        setup_complete = commander_ready and provider_ready and tenant_ready and route_ready
        next_step = self._next_onboarding_step(
            commander_ready=commander_ready,
            enabled_providers=enabled_providers,
            default_provider=default_provider,
            provider_ready=provider_ready,
            tenant_count=len(summary["tenants"]),
            default_tenant=default_tenant,
            tenant_ready=tenant_ready,
            enabled_products=enabled_products,
            unresolved_routes=unresolved_routes,
        )
        return {
            "configuration_version": config.schema_version,
            "profile": {
                "configured": commander_ready,
                "commander_name_configured": commander_ready,
                "enabled_product_count": len(enabled_products),
            },
            "ai_provider": {
                "configured_count": len(enabled_providers),
                "default_configured": default_provider is not None,
                "default_provider_id": default_provider["id"] if default_provider else None,
                "secret_reference_configured": bool(default_provider and default_provider["secret_reference_configured"]),
                "secret_configured": bool(default_provider and default_provider["secret_configured"]),
                "last_tested_at": default_provider["connection_test"]["last_tested_at"] if default_provider else None,
                "test_result": default_provider["connection_test"]["status"] if default_provider else "not_tested",
                "test_succeeded": bool(default_provider and default_provider["connection_test"]["connected"]),
                "ready": provider_ready,
            },
            "onesource": {
                "tenant_count": len(summary["tenants"]),
                "default_configured": default_tenant is not None,
                "default_tenant_id": default_tenant["id"] if default_tenant else None,
                "secret_reference_configured": bool(default_tenant and default_tenant["client_secret_reference_configured"]),
                "secret_configured": bool(default_tenant and default_tenant["client_secret_configured"]),
                "ready": tenant_ready,
            },
            "product_routes": {
                "required_count": len(enabled_products),
                "configured_count": len(enabled_products) - len(unresolved_routes),
                "complete": route_ready,
                "unresolved_routes": unresolved_routes,
            },
            "highq": {
                "optional": True,
                "configured_count": len(summary["highq_connections"]),
                "default_configured": highq_default is not None,
                "default_connection_id": highq_default["id"] if highq_default else None,
                "secret_reference_configured": bool(highq_default and highq_default["auth_reference_configured"]),
                "secret_configured": bool(highq_default and highq_default["auth_configured"]),
                "last_tested_at": highq_default["connection_test"]["last_tested_at"] if highq_default else None,
                "test_result": highq_default["connection_test"]["status"] if highq_default else "not_tested",
                "test_succeeded": bool(highq_default and highq_default["connection_test"]["connected"]),
                "ready": highq_ready,
            },
            "setup_complete": setup_complete,
            "next_required_step": next_step,
            "resume": {
                "supported": True,
                "state": "complete" if setup_complete else "incomplete",
                "resume_from": next_step,
                "derived_from_persisted_configuration": True,
                "uses_normal_settings_operations": True,
            },
        }

    def resume_onboarding(self) -> dict[str, Any]:
        """Idempotent alias used by first-run clients after reload or interruption."""

        return self.onboarding_readiness()

    def list_tenants(self) -> list[dict[str, Any]]:
        return self.summary()["tenants"]

    def list_product_routes(self) -> list[dict[str, Any]]:
        return self.summary()["product_routes"]

    def list_highq(self) -> list[dict[str, Any]]:
        return self.summary()["highq_connections"]

    def list_providers(self) -> list[dict[str, Any]]:
        return self.summary()["ai_providers"]

    def create_tenant(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        tenant = OneSourceTenant.from_dict(payload)

        def change(config: AppConfig) -> AppConfig:
            if tenant.id in config.tenants:
                raise ConfigurationError("tenant already exists")
            tenants = dict(config.tenants)
            tenants[tenant.id] = tenant
            if tenant.is_default:
                tenants = {key: replace(item, is_default=key == tenant.id) for key, item in tenants.items()}
            return replace(config, tenants=tenants)

        self._change(change)
        return self._tenant_summary(tenant.id)

    def upsert_tenant(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        tenant_id = str(payload.get("id", ""))
        return self.update_tenant(tenant_id, payload) if tenant_id in self.store.load().tenants else self.create_tenant(payload)

    def update_tenant(self, tenant_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        def change(config: AppConfig) -> AppConfig:
            if tenant_id not in config.tenants:
                raise ConfigurationError("unknown tenant")
            merged = {**config.tenants[tenant_id].to_dict(), **dict(payload), "id": tenant_id}
            tenant = OneSourceTenant.from_dict(merged)
            tenants = dict(config.tenants)
            if tenant == tenants[tenant_id]:
                return config
            tenants[tenant_id] = tenant
            if tenant.is_default:
                tenants = {key: replace(item, is_default=key == tenant_id) for key, item in tenants.items()}
            tests = dict(config.connection_tests)
            tests.pop(f"onesource_tenant:{tenant_id}", None)
            return replace(config, tenants=tenants, connection_tests=tests)

        self._change(change)
        return self._tenant_summary(tenant_id)

    def delete_tenant(self, tenant_id: str) -> None:
        def change(config: AppConfig) -> AppConfig:
            if tenant_id not in config.tenants:
                raise ConfigurationError("unknown tenant")
            used_by = [route.product.value for route in config.product_routes.values() if tenant_id in (route.tenant_id, *route.fallback_tenant_ids)]
            if used_by:
                raise ConfigurationError("tenant is referenced by product routes: " + ", ".join(sorted(used_by)))
            tenants = dict(config.tenants)
            del tenants[tenant_id]
            tests = dict(config.connection_tests)
            tests.pop(f"onesource_tenant:{tenant_id}", None)
            return replace(config, tenants=tenants, connection_tests=tests)

        self._change(change)

    def set_default_tenant(self, tenant_id: str) -> dict[str, Any]:
        self._set_default("tenants", tenant_id)
        return self._tenant_summary(tenant_id)

    def test_tenant(self, tenant_id: str) -> dict[str, Any]:
        config = self.store.load()
        tenant = config.tenants.get(tenant_id)
        if tenant is None:
            raise ConfigurationError("unknown ONESOURCE tenant")
        if not tenant.client_id:
            return self._finalize_test(
                "onesource_tenant", tenant_id, {"status": "client_id_not_configured", "connected": False}
            )
        credential = self.secrets.resolve(tenant.client_secret_ref) if tenant.client_secret_ref else None
        if not credential:
            return self._finalize_test(
                "onesource_tenant", tenant_id, {"status": "secret_not_configured", "connected": False}
            )
        if self.onesource_tester is None:
            return self._finalize_test(
                "onesource_tenant", tenant_id, {"status": "connection_tester_not_installed", "connected": False}
            )
        try:
            result = dict(self.onesource_tester.test(tenant, credential))
        except Exception as error:
            result = {"status": "connection_failed", "connected": False, "error": str(error)}
        return self._finalize_test("onesource_tenant", tenant_id, result, (credential,))

    def dependency_impact(self, resource_type: str, resource_id: str) -> dict[str, Any]:
        """Preview safe dependency impact before a governed settings deletion."""
        config = self.store.load()
        if resource_type == "onesource_tenant":
            tenant = config.tenants.get(resource_id)
            if tenant is None:
                raise ConfigurationError("unknown ONESOURCE tenant")
            routes = sorted(
                route.product.value
                for route in config.product_routes.values()
                if resource_id in (route.tenant_id, *route.fallback_tenant_ids)
            )
            blockers = ["referenced_by_product_route"] if routes else []
            effects = ["default_tenant_will_be_removed"] if tenant.is_default else []
            if f"onesource_tenant:{resource_id}" in config.connection_tests:
                effects.append("connection_test_evidence_will_be_removed")
        elif resource_type == "ai_provider":
            item = config.ai_providers.get(resource_id)
            if item is None:
                raise ConfigurationError("unknown AI provider")
            routes = []
            blockers = []
            effects = ["default_provider_will_be_removed"] if item.is_default else []
            if f"ai_provider:{resource_id}" in config.connection_tests:
                effects.append("connection_test_evidence_will_be_removed")
        elif resource_type == "highq":
            item = config.highq_connections.get(resource_id)
            if item is None:
                raise ConfigurationError("unknown HighQ connection")
            routes = []
            blockers = []
            effects = ["default_highq_connection_will_be_removed"] if item.is_default else []
            if f"highq:{resource_id}" in config.connection_tests:
                effects.append("connection_test_evidence_will_be_removed")
        elif resource_type == "product_route":
            product = ProductFamily(resource_id)
            if product not in config.product_routes:
                raise ConfigurationError("unknown product route")
            routes = [product.value]
            blockers = []
            effects = ["product_will_fall_back_to_default_tenant_or_become_unrouted"]
        else:
            raise ConfigurationError("unsupported dependency impact resource type")
        return {
            "resource_type": resource_type,
            "resource_id": resource_id,
            "blockers": blockers,
            "affected_product_routes": routes,
            "effects": effects,
            "destructiveChangeAllowed": not blockers,
            "valuesEchoed": False,
        }

    def set_product_route(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        family = ProductFamily(str(payload.get("product", "")))

        def change(config: AppConfig) -> AppConfig:
            existing = config.product_routes.get(family)
            merged = {
                **(existing.to_dict() if existing else {}),
                **dict(payload),
                "product": family.value,
            }
            route = ProductRoute.from_dict(merged)
            routes = dict(config.product_routes)
            routes[route.product] = route
            return replace(config, product_routes=routes)

        self._change(change)
        return self.resolve_product(family)

    def delete_product_route(self, product: ProductFamily | str) -> None:
        family = ProductFamily(product)

        def change(config: AppConfig) -> AppConfig:
            routes = dict(config.product_routes)
            routes.pop(family, None)
            return replace(config, product_routes=routes)

        self._change(change)

    def resolve_product(
        self,
        product: ProductFamily | str,
        *,
        runtime_client_manager_detected: bool | None = None,
    ) -> dict[str, Any]:
        family = ProductFamily(product)
        config = self.store.load()
        route = config.product_routes.get(family)
        source = "product_route"
        if route is None:
            tenant = next((item for item in config.tenants.values() if item.is_default), None)
            if tenant is None:
                raise ConfigurationError("no product route or default ONESOURCE tenant is configured")
            fallback_ids = tuple(
                item.id
                for item in sorted(
                    (value for value in config.tenants.values() if value.is_fallback and value.id != tenant.id),
                    key=lambda value: (value.fallback_order is None, value.fallback_order or 0, value.id),
                )
            )
            route = ProductRoute(product=family, tenant_id=tenant.id, fallback_tenant_ids=fallback_ids)
            source = "global_default"
        tenant = config.tenants[route.tenant_id]
        candidate_ids = (route.tenant_id, *route.fallback_tenant_ids)
        validation = product_capability_validation(
            tenant,
            route,
            explicit_workspace_route=source == "product_route",
        )
        return {
            "source": source,
            "product": family.value,
            "tenant": {**tenant.to_dict(include_derived=True), "client_secret_ref": None},
            "instance_id": route.instance_id,
            "edition": route.edition,
            "mode": route.mode,
            "features": {
                "platform_entities_enabled": route.platform_entities_enabled,
                "entity_completion_mode": route.entity_completion_mode.value,
                "readiness_status": route.feature_readiness_status.value,
            },
            "capability_validation": validation,
            "fallback_tenant_ids": list(route.fallback_tenant_ids),
            "tenant_candidates": [
                {
                    "id": config.tenants[item_id].id,
                    "label": config.tenants[item_id].label,
                    "region": config.tenants[item_id].region.value,
                    "api_base_url": config.tenants[item_id].api_base_url,
                }
                for item_id in candidate_ids
            ],
            "client_manager": {
                "tenant_enabled": tenant.client_manager_enabled,
                "product_support": route.client_manager_support.value,
                "configured_discovery_mode": route.discovery_mode.value,
                "effective_discovery_mode": client_manager_route(
                    tenant, route, runtime_detected=runtime_client_manager_detected
                ),
            },
            "surfaces": {
                name: {"availability": availability.value, "classification": classify_surface(route, name)}
                for name, availability in sorted(route.surfaces.items())
            },
        }

    def create_highq(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        item = HighQConnection.from_dict(payload)
        self._create_keyed("highq_connections", item)
        return self._highq_summary(item.id)

    def upsert_highq(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        item_id = str(payload.get("id", ""))
        return self.update_highq(item_id, payload) if item_id in self.store.load().highq_connections else self.create_highq(payload)

    def update_highq(self, connection_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        self._update_keyed("highq_connections", connection_id, payload, HighQConnection.from_dict)
        return self._highq_summary(connection_id)

    def delete_highq(self, connection_id: str) -> None:
        self._delete_keyed("highq_connections", connection_id)

    def set_default_highq(self, connection_id: str) -> dict[str, Any]:
        self._set_default("highq_connections", connection_id)
        return self._highq_summary(connection_id)

    def select_highq(self) -> list[dict[str, Any]]:
        config = self.store.load()
        selected = sorted(
            (item for item in config.highq_connections.values() if item.is_default or item.is_fallback),
            key=lambda item: (not item.is_default, item.fallback_order is None, item.fallback_order or 0, item.id),
        )
        summary = self.summary()
        by_id = {item["id"]: item for item in summary["highq_connections"]}
        return [by_id[item.id] for item in selected]

    def test_highq(self, connection_id: str) -> dict[str, Any]:
        config = self.store.load()
        connection = config.highq_connections.get(connection_id)
        if connection is None:
            raise ConfigurationError("unknown HighQ connection")
        credential = self.secrets.resolve(connection.auth_ref) if connection.auth_ref else None
        if connection.auth_ref and not credential:
            return self._finalize_test("highq", connection_id, {"status": "secret_not_configured", "connected": False})
        if self.highq_tester is None:
            return self._finalize_test("highq", connection_id, {"status": "connection_tester_not_installed", "connected": False})
        try:
            result = dict(self.highq_tester.test(connection, credential))
        except Exception as error:
            result = {"status": "connection_failed", "connected": False, "error": str(error)}
        return self._finalize_test("highq", connection_id, result, (credential,) if credential else ())

    def create_provider(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        item = AIProviderConfig.from_dict(payload)
        self._create_keyed("ai_providers", item)
        return self._provider_summary(item.id)

    def upsert_provider(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        item_id = str(payload.get("id", ""))
        return self.update_provider(item_id, payload) if item_id in self.store.load().ai_providers else self.create_provider(payload)

    def update_provider(self, provider_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        self._update_keyed("ai_providers", provider_id, payload, AIProviderConfig.from_dict)
        return self._provider_summary(provider_id)

    def delete_provider(self, provider_id: str) -> None:
        self._delete_keyed("ai_providers", provider_id)

    def set_default_provider(self, provider_id: str) -> dict[str, Any]:
        self._set_default("ai_providers", provider_id)
        return self._provider_summary(provider_id)

    def select_providers(self) -> list[dict[str, Any]]:
        summary = self.summary()
        by_id = {item["id"]: item for item in summary["ai_providers"]}
        return [by_id[item.id] for item in ordered_providers(self.store.load())]

    def test_provider(self, provider_id: str) -> dict[str, Any]:
        config = self.store.load()
        provider = config.ai_providers.get(provider_id)
        if provider is None:
            raise ConfigurationError("unknown AI provider")
        if not provider.enabled:
            return self._finalize_test("ai_provider", provider_id, {"status": "disabled", "connected": False})
        credential = self.secrets.resolve(provider.secret_ref) if provider.secret_ref else None
        if not credential:
            return self._finalize_test("ai_provider", provider_id, {"status": "secret_not_configured", "connected": False})
        tester = self.provider_testers.get(provider.provider_type)
        if tester is None:
            return self._finalize_test("ai_provider", provider_id, {"status": "connection_tester_not_installed", "connected": False})
        try:
            result = dict(tester.test(provider, credential))
        except Exception as error:  # adapter exceptions cross a redacted boundary
            result = {"status": "connection_failed", "connected": False, "error": str(error)}
        return self._finalize_test("ai_provider", provider_id, result, (credential,))

    def _change(self, operation: Callable[[AppConfig], AppConfig]) -> AppConfig:
        updated = operation(self.store.load())
        updated.validate()
        self.store.save(updated)
        return updated

    def _create_keyed(self, attribute: str, item: Any) -> None:
        def change(config: AppConfig) -> AppConfig:
            values = dict(getattr(config, attribute))
            if item.id in values:
                raise ConfigurationError(f"{attribute} item already exists")
            values[item.id] = item
            if item.is_default:
                values = {key: replace(value, is_default=key == item.id) for key, value in values.items()}
            return replace(config, **{attribute: values})

        self._change(change)

    def _update_keyed(self, attribute: str, item_id: str, payload: Mapping[str, Any], factory: Callable[[Mapping[str, Any]], Any]) -> None:
        def change(config: AppConfig) -> AppConfig:
            values = dict(getattr(config, attribute))
            if item_id not in values:
                raise ConfigurationError(f"unknown {attribute} item")
            merged = {**values[item_id].to_dict(), **dict(payload), "id": item_id}
            item = factory(merged)
            if item == values[item_id]:
                return config
            values[item_id] = item
            if item.is_default:
                values = {key: replace(value, is_default=key == item_id) for key, value in values.items()}
            tests = dict(config.connection_tests)
            target_type = "ai_provider" if attribute == "ai_providers" else "highq"
            tests.pop(f"{target_type}:{item_id}", None)
            return replace(config, connection_tests=tests, **{attribute: values})

        self._change(change)

    def _delete_keyed(self, attribute: str, item_id: str) -> None:
        def change(config: AppConfig) -> AppConfig:
            values = dict(getattr(config, attribute))
            if item_id not in values:
                raise ConfigurationError(f"unknown {attribute} item")
            del values[item_id]
            tests = dict(config.connection_tests)
            target_type = "ai_provider" if attribute == "ai_providers" else "highq"
            tests.pop(f"{target_type}:{item_id}", None)
            return replace(config, connection_tests=tests, **{attribute: values})

        self._change(change)

    def _set_default(self, attribute: str, item_id: str) -> None:
        def change(config: AppConfig) -> AppConfig:
            values = dict(getattr(config, attribute))
            if item_id not in values:
                raise ConfigurationError(f"unknown {attribute} item")
            values = {key: replace(value, is_default=key == item_id) for key, value in values.items()}
            return replace(config, **{attribute: values})

        self._change(change)

    def _tenant_summary(self, item_id: str) -> dict[str, Any]:
        return next(item for item in self.summary()["tenants"] if item["id"] == item_id)

    def _highq_summary(self, item_id: str) -> dict[str, Any]:
        return next(item for item in self.summary()["highq_connections"] if item["id"] == item_id)

    def _provider_summary(self, item_id: str) -> dict[str, Any]:
        return next(item for item in self.summary()["ai_providers"] if item["id"] == item_id)

    def _finalize_test(
        self,
        target_type: str,
        target_id: str,
        result: Mapping[str, Any],
        secret_values: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        safe = dict(redact_secrets(dict(result), secret_values))
        status = _status_code(safe.get("status", "connected" if safe.get("connected") else "connection_failed"))
        connected = bool(safe.get("connected", False))
        tested_at = self.clock().astimezone(UTC).isoformat().replace("+00:00", "Z")
        record = ConnectionTestRecord(target_type, target_id, tested_at, status, connected)

        def change(config: AppConfig) -> AppConfig:
            tests = dict(config.connection_tests)
            tests[record.key] = record
            return replace(config, connection_tests=tests)

        self._change(change)
        identifier = {
            "ai_provider": "provider_id",
            "highq": "connection_id",
            "onesource_tenant": "tenant_id",
        }[target_type]
        return {identifier: target_id, **safe, "status": status, "connected": connected, "last_tested_at": tested_at}

    @staticmethod
    def _next_onboarding_step(
        *,
        commander_ready: bool,
        enabled_providers: list[dict[str, Any]],
        default_provider: dict[str, Any] | None,
        provider_ready: bool,
        tenant_count: int,
        default_tenant: dict[str, Any] | None,
        tenant_ready: bool,
        enabled_products: list[ProductFamily],
        unresolved_routes: list[str],
    ) -> str:
        if not commander_ready:
            return "configure_profile"
        if not enabled_providers:
            return "configure_ai_provider"
        if default_provider is None:
            return "set_default_ai_provider"
        if not default_provider["secret_configured"]:
            return "configure_ai_provider_secret"
        if not provider_ready:
            return "test_ai_provider"
        if not tenant_count:
            return "configure_onesource_tenant"
        if default_tenant is None:
            return "set_default_onesource_tenant"
        if not tenant_ready:
            return "configure_onesource_secret"
        if not enabled_products:
            return "select_products"
        if unresolved_routes:
            return "route_products"
        return "complete"


def _status_code(value: Any) -> str:
    status = str(value or "connection_failed").strip().lower()
    status = "_".join(part for part in re.split(r"[^a-z0-9]+", status) if part)
    return (status or "connection_failed")[:64]
