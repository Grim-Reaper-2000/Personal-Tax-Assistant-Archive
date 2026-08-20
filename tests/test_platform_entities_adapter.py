from __future__ import annotations

import json
from portal_watcher.configuration import (
    AppConfig,
    ClientManagerSupport,
    ConnectionTestRecord,
    DiscoveryMode,
    OneSourceTenant,
    ProductFamily,
    ProductRoute,
    Region,
    SecretReference,
)
from portal_watcher.platform_entities_adapter import (
    COMMON_ENTITIES_CAPABILITY_ID,
    COMMON_ENTITIES_PATH,
    PLATFORM_ENTITIES_ACTION_ID,
    PlatformEntitiesAdapterError,
    PlatformEntitiesHttpResponse,
    build_platform_entities_deployment,
    platform_entities_scopes,
)
from portal_watcher.settings_service import SettingsService
from portal_watcher.website_security import AuthenticatedPrincipal, HostAuthorizer, PermissionSnapshot


SECRET = "synthetic-platform-credential"
TOKEN = "synthetic-access-token"


class MemoryStore:
    def __init__(self, config):
        self.config = config

    def load(self):
        return self.config

    def save(self, config):
        self.config = config


class MemorySecrets:
    def __init__(self, value=SECRET):
        self.value = value

    def resolve(self, reference):
        return self.value if reference and reference.name == "agent-josh/onesource/gxj" else None


class TokenProvider:
    def __init__(self, configured=True):
        self.calls = []
        self.ready = configured

    def configured(self, *, tenant):
        return self.ready and bool(tenant.client_assertion_ref)

    def configuration_blocker(self, *, tenant):
        return None if self.configured(tenant=tenant) else "client_assertion_required"

    def auth_mode(self, *, tenant):
        return "client_assertion"

    def access_token(self, *, tenant, scopes):
        self.calls.append({"tenant": tenant.id, "scopes": tuple(scopes)})
        return TOKEN


class HttpTransport:
    def __init__(self):
        self.calls = []

    def get_entities(self, **request):
        self.calls.append(dict(request))
        return PlatformEntitiesHttpResponse(
            200,
            "application/json; charset=utf-8",
            {
                "_meta": {"total_results": 2, "items_count": 2},
                "items": [
                    {
                        "id": "entity-1",
                        "unit_guid": "unit-1",
                        "code": "UK001",
                        "name": "Northstar UK",
                        "status": "ACTIVE",
                        "country": "GB",
                        "effective_date": "2026-01-01",
                        "related_apps": ["CorporateTax"],
                        "ein": "must-not-cross-normalization-boundary",
                    },
                    {
                        "id": "entity-2",
                        "unit_guid": "unit-2",
                        "code": "DE001",
                        "name": "Northstar DE",
                        "status": "ACTIVE",
                        "country": "DE",
                        "effective_date": "2026-01-01",
                        "related_apps": ["StatutoryReporting"],
                    },
                ],
            },
        )


class ClientDirectory:
    def snapshot(self, *, tenant, product):
        assert tenant.id == "gxj"
        assert product is ProductFamily.PLATFORM
        return {
            "detected": True,
            "items": [
                {"id": 42, "number": "NORTHSTAR", "label": "Northstar Group"},
                {"id": 84, "number": "SECOND", "label": "Second Client"},
            ],
        }


class PermissionProvider:
    def __init__(self, *, machine=True):
        self.machine = machine

    def permissions_for(self, principal):
        return PermissionSnapshot(
            human_permissions=frozenset({"platform.entities.read"}),
            machine_permissions={
                "platform": frozenset({"platform.entities.read"}) if self.machine else frozenset()
            },
        )


class ActivitySink:
    def __init__(self):
        self.events = []

    def append(self, event):
        self.events.append(dict(event))


def _config():
    reference = SecretReference("credential_store", "agent-josh/onesource/gxj")
    tenant = OneSourceTenant(
        id="gxj",
        label="GXJ EMEA",
        code="GXJ",
        region=Region.EMEA,
        client_id="oauth-client-id",
        client_assertion_ref=reference,
        is_default=True,
        client_manager_enabled=True,
    )
    route = ProductRoute(
        product=ProductFamily.PLATFORM,
        tenant_id="gxj",
        client_manager_support=ClientManagerSupport.SUPPORTED,
        discovery_mode=DiscoveryMode.CLIENT_MANAGER,
    )
    test = ConnectionTestRecord("onesource_tenant", "gxj", "2026-08-20T10:00:00Z", "connected", True)
    return AppConfig(
        tenants={"gxj": tenant},
        product_routes={ProductFamily.PLATFORM: route},
        connection_tests={test.key: test},
    )


def _slice(*, machine=True, credential=SECRET):
    store = MemoryStore(_config())
    secrets = MemorySecrets(credential)
    settings = SettingsService(store, secrets)
    token_provider = TokenProvider(configured=bool(credential))
    transport = HttpTransport()
    sink = ActivitySink()
    authorizer = HostAuthorizer(PermissionProvider(machine=machine))
    deployment = build_platform_entities_deployment(
        settings,
        authorizer,
        secrets,
        token_provider=token_provider,
        transport=transport,
        client_manager_directory=ClientDirectory(),
        activity_sink=sink,
    )
    dependencies = deployment.administration_dependencies(activity_sink=sink)
    assert dependencies.tool_catalogue is deployment.runner
    assert dependencies.platform_vertical_slice is deployment.vertical_slice
    return deployment.vertical_slice, token_provider, transport, sink


def test_scope_binding_does_not_invent_account_or_client_manager_context():
    tenant = _config().tenants["gxj"]
    assert platform_entities_scopes(tenant) == (
        "urn:tr:onesource:auth:api:administration.entities",
    )
    assert platform_entities_scopes(tenant, 42) == (
        "urn:tr:onesource:auth:api:administration.entities",
        "urn:tr:onesourcetax:auth:client:42",
    )


def test_vertical_slice_attempts_tenant_level_entities_before_client_manager_resolution():
    vertical, token_provider, transport, sink = _slice()
    principal = AuthenticatedPrincipal("reader-1")

    tenant_step = vertical.resolve_context(principal)
    assert tenant_step["state"] == "awaiting_tenant_selection"
    assert tenant_step["resolver"] == {
        "operation": "select_existing",
        "key": "tenant_id",
        "items": [{"id": "gxj", "label": "GXJ EMEA", "region": "EMEA"}],
    }
    tenant_level = vertical.resolve_context(principal, tenant_id="gxj")
    assert tenant_level["state"] == "ready"
    assert tenant_level["context"] == {
        "tenant_id": "gxj",
        "client_manager_mode": "native",
    }
    assert tenant_level["clientManager"] == {
        "mode": "native",
        "ready": True,
        "resolution": "tenant_level_first",
    }
    assert tenant_level["permissionEvidence"] == {"human": True, "machine": True, "separate": True}

    plan = vertical.plan(
        principal,
        tenant_id="gxj",
        query={"offset": 0, "limit": 2, "sort": "code", "include_disabled": False},
    )
    assert plan["state"] == "ready_to_authorize"
    assert plan["configured"] is True
    assert plan["permissions"]["complete"] is True
    assert plan["approval"]["required"] is False
    authorization = vertical.authorize(principal, plan["planId"])
    assert authorization["state"] == "authorized"
    outcome = vertical.execute(principal, authorization["ticketId"])

    assert outcome["state"] == "succeeded"
    assert outcome["verification"] == {
        "required": True,
        "attempted": True,
        "passed": True,
        "basis": "bounded_read_contract",
    }
    assert outcome["maturity"]["contractExecutionReady"] is True
    assert outcome["maturity"]["executionReady"] is True
    assert outcome["maturity"]["liveValidated"] is False
    assert outcome["safety"]["liveExecutionClaimed"] is False
    assert outcome["result"]["route"] == {
        "tenantId": "gxj",
        "clientManagerMode": "native",
        "clientId": None,
    }
    assert [item["code"] for item in outcome["result"]["items"]] == ["UK001", "DE001"]
    encoded = json.dumps(outcome)
    assert SECRET not in encoded
    assert TOKEN not in encoded
    assert "must-not-cross-normalization-boundary" not in encoded
    assert outcome["provenance"]["capabilityId"] == COMMON_ENTITIES_CAPABILITY_ID
    assert outcome["provenance"]["sourceSha256"] == "c9d82819224d856ff087bf7544b0a4f2fa50b64c74697d407473108502648d0d"
    assert outcome["provenance"]["rawMethodOrPathExposed"] is False

    assert token_provider.calls == [{
        "tenant": "gxj",
        "scopes": (
            "urn:tr:onesource:auth:api:administration.entities",
        ),
    }]
    request = transport.calls[0]
    assert request["url"] == "https://api-emea.onesourcetax.com" + COMMON_ENTITIES_PATH
    assert request["token"] == TOKEN
    assert request["client_id"] is None
    assert request["client_number"] is None
    assert request["query"] == {"offset": 0, "limit": 2, "sort": "code", "include_disabled": False}
    assert sink.events == [{
        "schemaVersion": 1,
        "eventType": "platform.tool.executed",
        "actor": {"subject": "reader-1", "principalType": "human"},
        "actionId": PLATFORM_ENTITIES_ACTION_ID,
        "outcome": "succeeded",
        "success": True,
        "scopeDigest": plan["scope"]["digest"],
        "containsResultValues": False,
        "containsCredentials": False,
        "personaOrCommanderAuthorityUsed": False,
    }]


def test_client_manager_directory_is_used_only_after_explicit_onesource_requirement():
    vertical, _, _, _ = _slice()
    principal = AuthenticatedPrincipal("reader-1")

    blocked = vertical.resolve_context(principal, tenant_id="gxj", client_id=42)
    assert blocked["state"] == "blocked_context"
    assert blocked["blocker"] == "tenant_level_entities_must_be_attempted_first"

    selection = vertical.resolve_context(
        principal,
        tenant_id="gxj",
        client_context_required=True,
    )
    assert selection["state"] == "awaiting_client_selection"
    assert selection["resolver"]["operation"] == "select_existing"

    resolved = vertical.resolve_context(
        principal,
        tenant_id="gxj",
        client_id=42,
        client_context_required=True,
    )
    assert resolved["state"] == "ready"
    assert resolved["context"] == {
        "tenant_id": "gxj",
        "client_manager_mode": "client_manager",
        "client_id": 42,
        "client_number": "NORTHSTAR",
    }


def test_missing_client_assertion_and_machine_permission_remain_distinct_blockers():
    principal = AuthenticatedPrincipal("reader-1")
    missing_credentials, _, transport, _ = _slice(credential=None)
    blocked = missing_credentials.resolve_context(principal, tenant_id="gxj")
    assert blocked["state"] == "blocked_configuration"
    assert blocked["blocker"] == "client_assertion_required"
    assert not transport.calls
    readiness = missing_credentials.readiness(principal)
    assert readiness["configured"] is False
    assert readiness["liveValidated"] is False

    missing_machine, _, transport, _ = _slice(machine=False)
    plan = missing_machine.plan(principal, tenant_id="gxj")
    assert plan["state"] == "blocked_permission"
    assert plan["permissions"]["human"]["complete"] is True
    assert plan["permissions"]["machine"]["complete"] is False
    assert not transport.calls


def test_adapter_rejects_any_binding_or_unbounded_input_outside_the_documented_operation():
    vertical, _, _, _ = _slice()
    adapter = vertical.adapter
    try:
        adapter.invoke(
            action_id=PLATFORM_ENTITIES_ACTION_ID,
            binding={
                "capabilityId": COMMON_ENTITIES_CAPABILITY_ID,
                "method": "GET",
                "path": "/arbitrary",
                "apiTitle": "Common Entities service",
                "apiVersion": "1.0",
            },
            context={"tenant_id": "gxj", "client_manager_mode": "native"},
            payload={},
        )
    except PlatformEntitiesAdapterError as error:
        assert str(error) == "platform_entities_binding_mismatch"
    else:
        raise AssertionError("an arbitrary binding must fail closed")

    plan = vertical.plan(
        AuthenticatedPrincipal("reader-1"),
        tenant_id="gxj",
        query={"limit": 101},
    )
    authorization = vertical.authorize(AuthenticatedPrincipal("reader-1"), plan["planId"])
    outcome = vertical.execute(AuthenticatedPrincipal("reader-1"), authorization["ticketId"])
    assert outcome["state"] == "execution_failed"
    assert outcome["success"] is False
