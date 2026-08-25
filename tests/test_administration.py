from __future__ import annotations

import json

from portal_watcher.administration import (
    AdministrationDependencies,
    AdministrationService,
)
from portal_watcher.configuration import AppConfig, SecretReference
from portal_watcher.settings_service import SettingsService
from portal_watcher.settings_transport import SettingsTransport
from portal_watcher.website_security import (
    ADMINISTRATION_PERMISSION,
    SETTINGS_READ_PERMISSION,
    SETTINGS_SECRET_PERMISSION,
    SETTINGS_TEST_PERMISSION,
    SETTINGS_WRITE_PERMISSION,
    AuthenticatedPrincipal,
    HostAuthorizer,
    PermissionSnapshot,
)


class MemoryStore:
    def __init__(self):
        self.config = AppConfig()

    def load(self):
        return self.config

    def save(self, config):
        self.config = config


class MemorySecrets:
    def __init__(self):
        self.values = {}

    def resolve(self, reference):
        return self.values.get((reference.kind, reference.name))


class PermissionProvider:
    def permissions_for(self, principal):
        return PermissionSnapshot(
            human_permissions=frozenset({
                ADMINISTRATION_PERMISSION,
                SETTINGS_READ_PERMISSION,
                SETTINGS_WRITE_PERMISSION,
                SETTINGS_SECRET_PERMISSION,
                SETTINGS_TEST_PERMISSION,
            }),
            machine_permissions={"platform": frozenset({"platform.api_permissions.read"})},
        )


class SecretSink:
    def __init__(self, secrets):
        self.secrets = secrets

    def available(self):
        return True

    def store(self, *, target_type, target_id, secret):
        reference = SecretReference("credential_store", f"agent-josh/{target_type}/{target_id}")
        self.secrets.values[(reference.kind, reference.name)] = secret
        return reference


class ConnectionTester:
    def test(self, config, credential):
        return {"status": "connected", "connected": True, "unsafe_echo": credential}


class ToolProvider:
    def catalogue(self, *, human_permissions=(), machine_permissions=()):
        domains = ("accounts", "clients", "entities", "reference_data", "users", "groups", "permissions", "api_permissions")
        tools = []
        for domain in domains:
            tools.append({
                "domain": domain,
                "maturity": {
                    "configured": False,
                    "executionReady": False,
                    "liveValidated": False,
                },
            })
        return {
            "summary": {
                "declared": 65,
                "implemented": 65,
                "configured": 0,
                "authorised": 0,
                "contractExecutionReady": 1,
                "executionReady": 0,
                "liveValidated": 0,
            },
            "tools": tools,
        }


class ActivitySink:
    def __init__(self):
        self.events = []

    def append(self, event):
        self.events.append(dict(event))


class LiveReadinessProvider:
    def snapshot(self, **kwargs):
        return {
            "status": "succeeded",
            "live": True,
            "tenant_id": kwargs["tenant_id"],
            "product": kwargs["product"].value,
            "entitlement": "confirmed_available",
            "confirmed_scopes": list(kwargs["required_scopes"]),
            "feature_readiness": "confirmed_ready",
            "observed_at": "2026-08-24T10:00:00Z",
            "evidence_id": "onesource-readiness:live-test",
            "capability_id": "tr-public:bounded-product-probe",
            "credentials_or_tokens_returned": False,
        }


def _configured():
    store = MemoryStore()
    secrets = MemorySecrets()
    authorizer = HostAuthorizer(PermissionProvider())
    tester = ConnectionTester()
    service = SettingsService(
        store,
        secrets,
        provider_testers={},
        onesource_tester=tester,
    )
    transport = SettingsTransport(service, authorizer, secret_sink=SecretSink(secrets))
    principal = AuthenticatedPrincipal("admin-1")
    transport.dispatch(
        "profile.update",
        principal=principal,
        payload={"commander_name": "Alex", "enabled_products": ["corporate_tax"]},
    )
    transport.dispatch(
        "tenants.upsert",
        principal=principal,
        payload={
            "id": "gxj",
            "label": "GXJ",
            "code": "GXJ",
            "region": "EMEA",
            "client_id": "public-client-id",
            "client_manager_enabled": True,
            "is_default": True,
            "secret": "synthetic-tenant-secret",
        },
    )
    transport.dispatch(
        "product_routes.set",
        principal=principal,
        payload={
            "product": "corporate_tax",
            "tenant_id": "gxj",
            "client_manager_support": "runtime_detect",
            "discovery_mode": "runtime_detect",
        },
    )
    return store, secrets, authorizer, service, transport, principal


def test_administration_projection_keeps_readiness_stages_and_provider_gaps_distinct():
    _, _, authorizer, _, transport, principal = _configured()
    administration = AdministrationService(
        transport,
        authorizer,
        dependencies=AdministrationDependencies(tool_catalogue=ToolProvider()),
    ).snapshot(principal)
    assert administration["contract"] == "agent_josh_administration_v1"
    assert administration["authority"]["personaOrCommanderGrantsAuthority"] is False
    assert administration["authority"]["humanAndMachinePermissionsSeparate"] is True
    assert administration["organization"]["state"]["blocker"] == "organization_provider_not_configured"
    assert administration["organization"]["inferredFromEmailOrTenant"] is False
    assert administration["overview"]["stages"] == {
        "onboardingComplete": False,
        "connectionReady": False,
        "routeReady": True,
        "capabilityReady": False,
        "contractBound": True,
        "authorised": False,
        "executionReady": False,
        "liveValidated": False,
        "operationallyAvailable": False,
    }
    assert administration["platform"]["summary"]["declared"] == 65
    assert administration["platform"]["rawHttpEscapeHatchAvailable"] is False
    assert {item["domain"] for item in administration["platform"]["domains"]} == {
        "accounts", "clients", "entities", "reference_data", "users", "groups", "permissions", "api_permissions"
    }
    assert administration["access"]["machineApiPermissions"]["canBeSatisfiedByHumanGrant"] is False
    client_visibility = administration["access"]["humanClientVisibility"]
    assert client_visibility["configured"] is False
    assert client_visibility["globalWriteDefaultEnabled"] is False
    assert client_visibility["humanVisibilitySeparateFromApiApplicationPermissions"] is True
    assert client_visibility["otpClassicAccessManagementUsed"] is False
    assert client_visibility["deploymentSeam"] == (
        "canonical_client_visibility_adapter_not_configured"
    )
    encoded = json.dumps(administration)
    assert "synthetic-tenant-secret" not in encoded
    assert "agent-josh/onesource_tenant/gxj" not in encoded
    connection = administration["connections"]["onesource"][0]
    assert connection["boundedTestAvailable"] is True
    assert connection["tester"] == {
        "installed": True,
        "mode": "deployment_adapter",
        "externalCallPossible": True,
        "readOnly": True,
    }


def test_administration_lists_enabled_unrouted_products_without_default_fallback():
    _, _, authorizer, _, transport, principal = _configured()
    transport.dispatch(
        "profile.update",
        principal=principal,
        payload={
            "commander_name": "Alex",
            "enabled_products": ["corporate_tax", "data_hub"],
        },
    )
    administration = AdministrationService(
        transport,
        authorizer,
        dependencies=AdministrationDependencies(tool_catalogue=ToolProvider()),
    ).snapshot(principal)
    routes = {item["product"]: item for item in administration["routing"]["items"]}
    assert routes["corporate_tax"]["configured"] is True
    assert routes["data_hub"] == {
        "product": "data_hub",
        "configured": False,
        "configuredRoute": None,
        "routeReady": False,
        "connectionReady": False,
        "capabilityExecutable": False,
        "capabilityValidation": None,
        "clientManagerReady": False,
        "connectionReady": False,
        "capabilityExecutable": False,
        "capabilityValidation": None,
        "blocker": "explicit_product_route_required",
        "nextSafeStep": "Select this product's tenant and discovery semantics. No workspace-global tenant fallback will be used.",
    }
    assert administration["routing"]["unresolvedProducts"] == ["data_hub"]
    assert administration["routing"]["workspaceGlobalFallbackAllowed"] is False


def test_onesource_connection_test_is_bounded_redacted_and_separate_from_onboarding():
    _, _, _, service, transport, principal = _configured()
    before = service.onboarding_readiness()
    assert before["onesource"]["ready"] is True
    assert service.list_tenants()[0]["connection_test"]["status"] == "not_tested"
    result = transport.dispatch("tenants.test", principal=principal, payload={"tenant_id": "gxj"})
    assert result["connected"] is True
    assert result["status"] == "connected"
    assert "synthetic-tenant-secret" not in json.dumps(result)
    assert "[REDACTED]" in json.dumps(result)
    assert service.list_tenants()[0]["connection_test"]["connected"] is True
    assert service.onboarding_readiness()["onesource"]["ready"] is True


def test_dependency_impact_blocks_referenced_tenant_deletion_and_allows_route_first():
    store, _, _, _, transport, principal = _configured()
    impact = transport.dispatch(
        "dependency_impact",
        principal=principal,
        payload={"resource_type": "onesource_tenant", "resource_id": "gxj"},
    )
    assert impact["destructiveChangeAllowed"] is False
    assert impact["affected_product_routes"] == ["corporate_tax"]
    assert impact["blockers"] == ["referenced_by_product_route"]
    try:
        transport.dispatch("tenants.delete", principal=principal, payload={"tenant_id": "gxj"})
    except ValueError as error:
        assert "referenced by product routes" in str(error)
    else:
        raise AssertionError("referenced tenant deletion must fail closed")
    transport.dispatch("product_routes.delete", principal=principal, payload={"product": "corporate_tax"})
    transport.dispatch("tenants.delete", principal=principal, payload={"tenant_id": "gxj"})
    assert not store.load().tenants


def test_activity_event_uses_safe_canonical_metadata_and_never_payload_values():
    _, _, authorizer, _, transport, principal = _configured()
    sink = ActivitySink()
    service = AdministrationService(
        transport,
        authorizer,
        dependencies=AdministrationDependencies(tool_catalogue=ToolProvider(), activity_sink=sink),
    )
    assert service.record_settings_activity(
        principal,
        "tenants.upsert",
        {"id": "gxj", "label": "Sensitive client label", "client_secret_configured": True},
    ) is True
    assert sink.events == [{
        "schemaVersion": 1,
        "eventType": "settings.configuration.changed",
        "actor": {"subject": "admin-1", "principalType": "human"},
        "operation": "tenants.upsert",
        "outcome": "succeeded",
        "resource": {"type": "settings", "id": "gxj"},
        "workspace": {"workspaceId": None, "configurationVersion": None},
        "safeSummary": "A governed configuration operation completed through SettingsTransport.",
        "containsCredentialValues": False,
        "personaOrCommanderAuthorityUsed": False,
    }]
    assert "Sensitive client label" not in json.dumps(sink.events)


def test_live_onesource_discovery_feeds_the_four_workspace_capability_gates():
    _, _, authorizer, _, transport, principal = _configured()
    transport.dispatch("tenants.test", principal=principal, payload={"tenant_id": "gxj"})
    administration = AdministrationService(
        transport,
        authorizer,
        dependencies=AdministrationDependencies(
            tool_catalogue=ToolProvider(),
            onesource_readiness=LiveReadinessProvider(),
        ),
    ).snapshot(principal)
    route = administration["routing"]["items"][0]
    validation = route["capabilityValidation"]
    assert route["capabilityExecutable"] is True
    assert validation["workspace_routing"]["ready"] is True
    assert validation["tenant_availability"] == {
        "status": "confirmed_available",
        "confirmed": True,
        "ready": True,
        "inferred_from_scopes": False,
        "source": "live_capability_probe",
    }
    assert validation["oauth_scopes"]["status"] == "confirmed_by_live_probe"
    assert validation["feature_readiness"] == {
        "status": "confirmed_ready",
        "ready": True,
        "source": "live_capability_probe",
    }
    assert validation["live_discovery"]["evidence_id"] == "onesource-readiness:live-test"
    assert route["liveDiscovery"]["credentials_or_tokens_returned"] is False
