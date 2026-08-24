from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from portal_watcher.configuration import (
    AIProviderConfig,
    AppConfig,
    ClientManagerSupport,
    ConfigurationError,
    DiscoveryMode,
    EntityCompletionMode,
    EnvironmentSecretStore,
    FeatureReadinessStatus,
    JsonConfigStore,
    OneSourceTenant,
    OAuthScopeInventoryStatus,
    ProductFamily,
    ProductRoute,
    ProviderType,
    Region,
    SecretReference,
    SurfaceAvailability,
    TenantCapabilityAvailability,
    assert_commit_safe_config,
    classify_surface,
    client_manager_route,
    ordered_providers,
    oauth_scope_inventory,
    product_capability_validation,
    redact_secrets,
)
from portal_watcher.planner import select_workflow
from portal_watcher.providers import (
    ModelRequest,
    ModelResponse,
    ProviderRuntime,
    ProviderUnavailable,
)
from portal_watcher.settings_service import SettingsService


class SettingsServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.store = JsonConfigStore(Path(self.temporary.name) / "app-config.json")
        self.secrets = EnvironmentSecretStore(
            {
                "GXJ_CLIENT_SECRET": "synthetic-gxj-secret",
                "OPENAI_API_KEY": "synthetic-openai-secret",
                "HIGHQ_AUTH": "synthetic-highq-secret",
            }
        )
        self.service = SettingsService(self.store, self.secrets)

    def add_tenant(
        self,
        tenant_id: str,
        region: str,
        *,
        default: bool = False,
        client_manager: bool = False,
        fallback_order: int | None = None,
        fallback: bool = False,
    ) -> dict:
        return self.service.create_tenant(
            {
                "id": tenant_id,
                "label": tenant_id.upper(),
                "code": tenant_id.upper(),
                "region": region,
                "client_secret_ref": {"kind": "env", "name": "GXJ_CLIENT_SECRET"},
                "is_default": default,
                "fallback_order": fallback_order,
                "is_fallback": fallback,
                "client_manager_enabled": client_manager,
            }
        )

    def test_region_derives_uneditable_api_base_url(self) -> None:
        expected = {
            Region.EMEA: "https://api-emea.onesourcetax.com",
            Region.AMER: "https://api.onesourcetax.com",
            Region.APAC: "https://api-apac.onesourcetax.com",
        }
        for region, base_url in expected.items():
            tenant = OneSourceTenant(id=f"tenant-{region.value.lower()}", label="Tenant", code="TEST", region=region)
            self.assertEqual(base_url, tenant.api_base_url)
        with self.assertRaisesRegex(ConfigurationError, "must match"):
            OneSourceTenant.from_dict(
                {
                    "id": "bad-emea", "label": "Bad", "code": "BAD", "region": "EMEA",
                    "api_base_url": "https://api.onesourcetax.com",
                }
            )
        summary = self.add_tenant("gxj", "EMEA", default=True)
        self.assertEqual("https://api-emea.onesourcetax.com", summary["api_base_url"])
        self.assertFalse(summary["api_base_url_editable"])

    def test_split_region_product_routing_overrides_global_default(self) -> None:
        self.add_tenant("gxj", "EMEA", default=True)
        self.add_tenant("six9", "AMER", fallback_order=1, fallback=True)
        self.service.set_product_route(
            {"product": "corporate_tax", "tenant_id": "gxj", "client_manager_support": "runtime_detect"}
        )
        self.service.set_product_route(
            {"product": "income_tax", "tenant_id": "six9", "edition": "oit", "mode": "native"}
        )
        corporate = self.service.resolve_product(ProductFamily.CORPORATE_TAX)
        income = self.service.resolve_product(ProductFamily.INCOME_TAX)
        calendar = self.service.resolve_product(ProductFamily.CALENDAR)
        self.assertEqual("gxj", corporate["tenant"]["id"])
        self.assertEqual("six9", income["tenant"]["id"])
        self.assertEqual("product_route", income["source"])
        self.assertEqual("gxj", calendar["tenant"]["id"])
        self.assertEqual("global_default", calendar["source"])
        self.assertEqual(["gxj", "six9"], [item["id"] for item in calendar["tenant_candidates"]])
        self.assertEqual(2, len(self.service.list_tenants()))
        self.assertEqual(2, len(self.service.list_product_routes()))

    def test_tenant_client_manager_does_not_imply_product_support(self) -> None:
        self.add_tenant("gxj", "EMEA", default=True, client_manager=True)
        osr = {
            "product": "statutory_reporting",
            "tenant_id": "gxj",
            "client_manager_support": "unsupported",
            "discovery_mode": "native",
        }
        resolved = self.service.set_product_route(osr)
        self.assertTrue(resolved["client_manager"]["tenant_enabled"])
        self.assertEqual("unsupported", resolved["client_manager"]["product_support"])
        self.assertEqual("native", resolved["client_manager"]["effective_discovery_mode"])

        route = ProductRoute(
            product=ProductFamily.CORPORATE_TAX,
            tenant_id="gxj",
            client_manager_support=ClientManagerSupport.RUNTIME_DETECT,
            discovery_mode=DiscoveryMode.RUNTIME_DETECT,
        )
        tenant = self.store.load().tenants["gxj"]
        self.assertEqual("native", client_manager_route(tenant, route))
        self.assertEqual("client_manager", client_manager_route(tenant, route, runtime_detected=True))

    def test_authoritative_scope_inventory_flags_only_established_expected_gaps(self) -> None:
        tenant = OneSourceTenant.from_dict(
            {
                "id": "gxj",
                "label": "GXJ",
                "code": "GXJ",
                "region": "EMEA",
                "oauth_scope_inventory_status": "authoritative_user_supplied",
                "oauth_scope_inventory_observed_at": "2026-08-24",
                "oauth_scope_urns": [
                    "urn:tr:onesource:auth:api:corporatetax",
                    "urn:tr:onesource:auth:api:taxprovisionclassic",
                    "urn:tr:onesource:auth:api:dataqueryreporting",
                ],
                "capability_availability": {
                    "data_query_reporting": "confirmed_unavailable",
                },
            }
        )
        routes = {
            ProductFamily.CORPORATE_TAX: ProductRoute(
                product=ProductFamily.CORPORATE_TAX, tenant_id="gxj"
            ),
            ProductFamily.STATUTORY_REPORTING: ProductRoute(
                product=ProductFamily.STATUTORY_REPORTING, tenant_id="gxj"
            ),
            ProductFamily.WORKFLOW: ProductRoute(
                product=ProductFamily.WORKFLOW, tenant_id="gxj"
            ),
        }
        inventory = oauth_scope_inventory(
            AppConfig(tenants={"gxj": tenant}, product_routes=routes), tenant
        )
        self.assertEqual(
            OAuthScopeInventoryStatus.AUTHORITATIVE_USER_SUPPLIED,
            tenant.oauth_scope_inventory_status,
        )
        self.assertEqual(
            ["urn:tr:onesource:auth:api:statutory-reporting"],
            [item["urn"] for item in inventory["missing_expected_scopes"]],
        )
        classic = next(
            item
            for item in inventory["available_scopes"]
            if item["urn"] == "urn:tr:onesource:auth:api:taxprovisionclassic"
        )
        self.assertEqual("tax_provision_classic", classic["product_family"])
        self.assertEqual([], classic["expected_for_routed_products"])
        data_query = next(
            item
            for item in inventory["available_scopes"]
            if item["urn"] == "urn:tr:onesource:auth:api:dataqueryreporting"
        )
        self.assertEqual("confirmed_unavailable", data_query["tenant_availability"])
        self.assertTrue(data_query["future_capability_hint"])
        self.assertFalse(data_query["scope_proves_entitlement"])
        self.assertEqual(["workflow"], inventory["routed_products_without_known_scope_mapping"])
        self.assertFalse(inventory["product_support_inferred_from_scopes"])
        self.assertFalse(inventory["entitlement_inferred_from_scopes"])

        with self.assertRaisesRegex(ConfigurationError, "must not contain duplicates"):
            OneSourceTenant.from_dict(
                {
                    "id": "duplicate",
                    "label": "Duplicate",
                    "code": "DUP",
                    "region": "EMEA",
                    "oauth_scope_urns": [
                        "urn:tr:onesource:auth:api:corporatetax",
                        "urn:tr:onesource:auth:api:corporatetax",
                    ],
                }
            )

    def test_executable_validation_requires_entitlement_scope_feature_and_route(self) -> None:
        route = ProductRoute(
            product=ProductFamily.CORPORATE_TAX,
            tenant_id="gxj",
            feature_readiness_status=FeatureReadinessStatus.CONFIRMED_READY,
        )
        scope_only = OneSourceTenant.from_dict(
            {
                "id": "gxj",
                "label": "GXJ",
                "code": "GXJ",
                "region": "EMEA",
                "oauth_scope_inventory_status": "authoritative_user_supplied",
                "oauth_scope_urns": ["urn:tr:onesource:auth:api:corporatetax"],
            }
        )
        blocked = product_capability_validation(
            scope_only, route, explicit_workspace_route=True
        )
        self.assertFalse(blocked["prerequisites_ready"])
        self.assertEqual("unknown", blocked["tenant_availability"]["status"])
        self.assertIn("tenant_availability_unknown", blocked["blockers"])

        confirmed = OneSourceTenant.from_dict(
            {
                **scope_only.to_dict(),
                "capability_availability": {
                    "corporate_tax": "confirmed_available",
                },
            }
        )
        ready = product_capability_validation(
            confirmed, route, explicit_workspace_route=True
        )
        self.assertTrue(ready["prerequisites_ready"])
        self.assertTrue(ready["tenant_availability"]["ready"])
        self.assertTrue(ready["oauth_scopes"]["ready"])
        self.assertTrue(ready["feature_readiness"]["ready"])
        self.assertFalse(ready["tenant_availability"]["inferred_from_scopes"])

        limited = OneSourceTenant.from_dict(
            {
                **confirmed.to_dict(),
                "capability_availability": {"corporate_tax": "limited"},
            }
        )
        limited_result = product_capability_validation(
            limited, route, explicit_workspace_route=True
        )
        self.assertFalse(limited_result["prerequisites_ready"])
        self.assertEqual(
            TenantCapabilityAvailability.LIMITED,
            limited.capability_availability["corporate_tax"],
        )

    def test_product_entity_metadata_is_explicit_and_preserved_when_route_is_edited(self) -> None:
        self.add_tenant("gxj", "EMEA", default=True, client_manager=True)
        self.add_tenant("alternate", "EMEA")
        resolved = self.service.set_product_route(
            {
                "product": "corporate_tax",
                "tenant_id": "gxj",
                "client_manager_support": "supported",
                "discovery_mode": "client_manager",
                "platform_entities_enabled": True,
                "entity_completion_mode": "edit_entities_from_platform_entity",
            }
        )
        self.assertEqual(
            {
                "platform_entities_enabled": True,
                "entity_completion_mode": "edit_entities_from_platform_entity",
                "readiness_status": "unknown",
            },
            resolved["features"],
        )

        self.service.set_product_route(
            {"product": "corporate_tax", "tenant_id": "alternate"}
        )
        edited = self.store.load().product_routes[ProductFamily.CORPORATE_TAX]
        self.assertTrue(edited.platform_entities_enabled)
        self.assertEqual(
            EntityCompletionMode.EDIT_ENTITIES_FROM_PLATFORM_ENTITY,
            edited.entity_completion_mode,
        )
        with self.assertRaisesRegex(ConfigurationError, "requires Platform Entities"):
            ProductRoute.from_dict(
                {
                    "product": "corporate_tax",
                    "tenant_id": "gxj",
                    "entity_completion_mode": "edit_entities_from_platform_entity",
                }
            )

    def test_otp_instance_is_required_and_odata_disabled_is_skipped(self) -> None:
        self.add_tenant("gxj", "EMEA", default=True, client_manager=True)
        with self.assertRaisesRegex(ConfigurationError, "instance_id"):
            ProductRoute(product=ProductFamily.TAX_PROVISION_CLASSIC, tenant_id="gxj")
        resolved = self.service.set_product_route(
            {
                "product": "tax_provision_classic",
                "tenant_id": "gxj",
                "instance_id": "otp-synthetic-01",
                "edition": "classic",
                "mode": "native_instance",
                "client_manager_support": "unsupported",
                "surfaces": {"odata": "disabled", "rest": "enabled"},
            }
        )
        self.assertEqual("otp-synthetic-01", resolved["instance_id"])
        self.assertEqual("skipped_by_tenant_configuration", resolved["surfaces"]["odata"]["classification"])
        route = self.store.load().product_routes[ProductFamily.TAX_PROVISION_CLASSIC]
        self.assertEqual("skipped_by_tenant_configuration", classify_surface(route, "odata"))
        self.assertEqual("eligible", classify_surface(route, "rest"))

        self.service.set_product_route(
            {
                "product": "tax_provision_classic",
                "tenant_id": "gxj",
                "instance_id": "otp-synthetic-02",
                "client_manager_support": "unsupported",
                "discovery_mode": "native",
            }
        )
        edited = self.store.load().product_routes[ProductFamily.TAX_PROVISION_CLASSIC]
        self.assertEqual("otp-synthetic-02", edited.instance_id)
        self.assertEqual("classic", edited.edition)
        self.assertEqual("native_instance", edited.mode)
        self.assertEqual(SurfaceAvailability.DISABLED, edited.surfaces["odata"])

    def test_highq_registry_default_and_fallback_order(self) -> None:
        self.service.create_highq(
            {
                "id": "highq-fallback", "label": "Fallback", "base_url": "https://fallback.example.test",
                "site_id": "200", "is_fallback": True, "fallback_order": 1,
                "rest_available": True, "mcp_available": False,
            }
        )
        self.service.create_highq(
            {
                "id": "highq-primary", "label": "Primary", "base_url": "https://primary.example.test",
                "site_id": "100", "is_default": True, "rest_available": True, "mcp_available": True,
                "auth_ref": {"kind": "env", "name": "HIGHQ_AUTH"},
            }
        )
        selected = self.service.select_highq()
        self.assertEqual(["highq-primary", "highq-fallback"], [item["id"] for item in selected])
        self.assertTrue(selected[0]["auth_configured"])
        self.assertNotIn("synthetic-highq-secret", json.dumps(selected))
        self.assertEqual(2, len(self.service.list_highq()))

    def test_provider_selection_and_runtime_fallback(self) -> None:
        default = AIProviderConfig(
            id="openai-primary", label="OpenAI", provider_type=ProviderType.OPENAI,
            model="gpt-synthetic", secret_ref=SecretReference("env", "OPENAI_API_KEY"), is_default=True,
        )
        fallback = AIProviderConfig(
            id="anthropic-fallback", label="Anthropic", provider_type=ProviderType.ANTHROPIC,
            model="claude-synthetic", secret_ref=SecretReference("env", "ANTHROPIC_API_KEY"), fallback_order=1,
        )
        disabled = AIProviderConfig(
            id="custom-disabled", label="Custom", provider_type=ProviderType.OPENAI_COMPATIBLE,
            model="custom", base_url="https://models.example.test", enabled=False,
        )
        config = AppConfig(ai_providers={item.id: item for item in (fallback, disabled, default)})
        self.assertEqual(["openai-primary", "anthropic-fallback"], [item.id for item in ordered_providers(config)])

        unavailable_factory = _Factory(unavailable=True)
        fallback_factory = _Factory(unavailable=False)
        runtime = ProviderRuntime(
            config,
            EnvironmentSecretStore({"OPENAI_API_KEY": "one", "ANTHROPIC_API_KEY": "two"}),
            {ProviderType.OPENAI: unavailable_factory, ProviderType.ANTHROPIC: fallback_factory},
        )
        response = runtime.complete(ModelRequest(messages=({"role": "user", "content": "hello"},), purpose="optional_ranking"))
        self.assertEqual("anthropic-fallback", response.provider_id)

    def test_connection_test_redacts_adapter_output(self) -> None:
        tester = _LeakyTester()
        service = SettingsService(self.store, self.secrets, provider_testers={ProviderType.OPENAI: tester})
        service.create_provider(
            {
                "id": "openai", "label": "OpenAI", "provider_type": "openai", "model": "gpt-synthetic",
                "secret_ref": {"kind": "env", "name": "OPENAI_API_KEY"}, "is_default": True,
            }
        )
        result = service.test_provider("openai")
        encoded = json.dumps(result)
        self.assertTrue(result["connected"])
        self.assertNotIn("synthetic-openai-secret", encoded)
        self.assertIn("[REDACTED]", encoded)

    def test_onboarding_readiness_is_secret_free_resumable_and_idempotent(self) -> None:
        service = SettingsService(
            self.store,
            self.secrets,
            provider_testers={ProviderType.OPENAI: _LeakyTester()},
        )
        initial = service.onboarding_readiness()
        self.assertFalse(initial["setup_complete"])
        self.assertEqual("configure_profile", initial["next_required_step"])
        self.assertTrue(initial["resume"]["supported"])

        service.update_profile(
            {"commander_name": "Synthetic Commander", "enabled_products": ["corporate_tax"]}
        )
        service.upsert_provider(
            {
                "id": "openai", "label": "OpenAI", "provider_type": "openai", "model": "gpt-synthetic",
                "secret_ref": {"kind": "env", "name": "OPENAI_API_KEY"}, "is_default": True,
            }
        )
        service.test_provider("openai")
        service.upsert_tenant(
            {
                "id": "gxj", "label": "GXJ", "code": "GXJ", "region": "EMEA", "is_default": True,
                "client_secret_ref": {"kind": "env", "name": "GXJ_CLIENT_SECRET"},
            }
        )
        service.set_product_route(
            {"product": "corporate_tax", "tenant_id": "gxj", "discovery_mode": "native"}
        )

        ready = service.resume_onboarding()
        self.assertTrue(ready["setup_complete"])
        self.assertEqual("complete", ready["next_required_step"])
        self.assertEqual("connected", ready["ai_provider"]["test_result"])
        self.assertIsNotNone(ready["ai_provider"]["last_tested_at"])
        self.assertEqual([], ready["product_routes"]["unresolved_routes"])
        self.assertTrue(ready["highq"]["optional"])
        encoded = json.dumps(ready)
        self.assertNotIn("Synthetic Commander", encoded)
        self.assertNotIn("OPENAI_API_KEY", encoded)
        self.assertNotIn("GXJ_CLIENT_SECRET", encoded)
        self.assertNotIn("synthetic-openai-secret", encoded)

        service.upsert_provider(
            {
                "id": "openai", "label": "OpenAI", "provider_type": "openai", "model": "gpt-synthetic",
                "secret_ref": {"kind": "env", "name": "OPENAI_API_KEY"}, "is_default": True,
            }
        )
        service.upsert_tenant(
            {
                "id": "gxj", "label": "GXJ", "code": "GXJ", "region": "EMEA", "is_default": True,
                "client_secret_ref": {"kind": "env", "name": "GXJ_CLIENT_SECRET"},
            }
        )
        self.assertEqual(1, len(service.list_providers()))
        self.assertEqual(1, len(service.list_tenants()))
        self.assertEqual("complete", service.resume_onboarding()["next_required_step"])

    def test_optional_highq_readiness_tracks_sanitized_test_metadata(self) -> None:
        service = SettingsService(self.store, self.secrets, highq_tester=_HighQTester())
        service.upsert_highq(
            {
                "id": "highq-primary", "label": "Primary", "base_url": "https://primary.example.test",
                "site_id": "100", "is_default": True,
                "auth_ref": {"kind": "env", "name": "HIGHQ_AUTH"},
            }
        )
        result = service.test_highq("highq-primary")
        self.assertTrue(result["connected"])
        readiness = service.onboarding_readiness()["highq"]
        self.assertTrue(readiness["ready"])
        self.assertEqual("connected", readiness["test_result"])
        self.assertIsNotNone(readiness["last_tested_at"])
        self.assertNotIn("HIGHQ_AUTH", json.dumps(readiness))

    def test_persistence_and_responses_never_serialize_secrets(self) -> None:
        self.add_tenant("gxj", "EMEA", default=True)
        persisted = self.store.path.read_text(encoding="utf-8")
        self.assertIn("GXJ_CLIENT_SECRET", persisted)
        self.assertNotIn("synthetic-gxj-secret", persisted)
        summary = json.dumps(self.service.summary())
        self.assertNotIn("GXJ_CLIENT_SECRET", summary)
        self.assertNotIn("synthetic-gxj-secret", summary)
        with self.assertRaisesRegex(ConfigurationError, "raw secret field"):
            assert_commit_safe_config({"client_secret": "must-not-persist"})
        with self.assertRaisesRegex(ConfigurationError, "secret material"):
            assert_commit_safe_config({"description": "sk-proj-syntheticsecretvalue"})
        redacted = redact_secrets(
            {"client_secret": "value", "log": "Authorization: Bearer synthetic-token"},
            ("synthetic-token",),
        )
        self.assertEqual("[REDACTED]", redacted["client_secret"])
        self.assertNotIn("synthetic-token", json.dumps(redacted))

    def test_schema_exposes_all_provider_types_to_shared_clients(self) -> None:
        schema = self.service.schema()
        self.assertEqual(
            {"openai", "anthropic", "openarena", "azure_openai", "openai_compatible"},
            set(schema["provider_types"]),
        )
        self.assertEqual("shared_backend_settings_v1", schema["client_contract"])
        self.assertIn("tax_provision_classic", schema["product_families"])
        self.assertNotIn("tax_provision", schema["product_families"])
        provision = next(
            item for item in schema["product_catalog"] if item["id"] == "tax_provision"
        )
        self.assertFalse(provision["agent_josh_enabled"])
        self.assertFalse(provision["routeable"])
        self.assertIn("unavailable", provision["label"])
        self.assertEqual(
            {"not_required", "edit_entities_from_platform_entity"},
            set(schema["entity_completion_modes"]),
        )
        self.assertIn("test_connection", schema["operations"]["ai_providers"])
        self.assertEqual([], self.service.list_providers())

    def test_new_tax_provision_is_catalogued_but_cannot_be_enabled_routed_or_resolved(self) -> None:
        self.add_tenant("gxj", "EMEA", default=True)
        with self.assertRaisesRegex(ConfigurationError, "disabled and out of scope"):
            self.service.update_profile({"enabled_products": ["tax_provision"]})
        with self.assertRaisesRegex(ConfigurationError, "disabled and out of scope"):
            self.service.set_product_route(
                {"product": "tax_provision", "tenant_id": "gxj"}
            )
        with self.assertRaisesRegex(ConfigurationError, "disabled and out of scope"):
            self.service.resolve_product("tax_provision")
        with self.assertRaisesRegex(ConfigurationError, "disabled and out of scope"):
            ProductRoute(product=ProductFamily.TAX_PROVISION, tenant_id="gxj")
        with self.assertRaisesRegex(ConfigurationError, "instance_id"):
            ProductRoute(product=ProductFamily.TAX_PROVISION_CLASSIC, tenant_id="gxj")

    def test_committed_synthetic_example_validates(self) -> None:
        example = Path(__file__).parents[1] / "config" / "settings.example.json"
        config = JsonConfigStore(example).load()
        self.assertEqual(1, config.schema_version)
        self.assertEqual("example-emea", config.product_routes[ProductFamily.CORPORATE_TAX].tenant_id)
        self.assertEqual(
            SurfaceAvailability.DISABLED,
            config.product_routes[ProductFamily.TAX_PROVISION_CLASSIC].surfaces["odata"],
        )

    def test_deterministic_planner_works_without_any_llm_provider(self) -> None:
        self.assertEqual([], ordered_providers(AppConfig()))
        workflow_registry = {"workflows": [{"id": "dataflow.create_request.v1", "runnable": True, "product": "DataFlow"}]}
        planner_registry = {
            "intent_profiles": [
                {
                    "id": "intent:dataflow", "workflow_id": "dataflow.create_request.v1",
                    "patterns": ["create dataflow request"], "product_terms": ["dataflow"],
                    "action_terms": ["create"], "object_terms": ["request"], "minimum_score": 8,
                }
            ]
        }
        result = select_workflow("Create a DataFlow request", planner_registry, workflow_registry)
        self.assertEqual("selected", result["decision"])


class _Provider:
    def __init__(self, config: AIProviderConfig, unavailable: bool) -> None:
        self.config = config
        self.unavailable = unavailable

    def complete(self, request: ModelRequest) -> ModelResponse:
        if self.unavailable:
            raise ProviderUnavailable("synthetic outage")
        return ModelResponse("ok", self.config.id, self.config.model)

    def test_connection(self) -> dict:
        return {"connected": not self.unavailable}


class _Factory:
    def __init__(self, unavailable: bool) -> None:
        self.unavailable = unavailable

    def build(self, config: AIProviderConfig, credential: str) -> _Provider:
        self.assert_secret_not_empty(credential)
        return _Provider(config, self.unavailable)

    @staticmethod
    def assert_secret_not_empty(credential: str) -> None:
        if not credential:
            raise AssertionError("credential missing")


class _LeakyTester:
    def test(self, config: AIProviderConfig, credential: str) -> dict:
        return {"status": "connected", "connected": True, "debug": f"Authorization: Bearer {credential}"}


class _HighQTester:
    def test(self, config, credential: str | None) -> dict:
        return {"status": "connected", "connected": True, "debug": f"Bearer {credential}"}


if __name__ == "__main__":
    unittest.main()
