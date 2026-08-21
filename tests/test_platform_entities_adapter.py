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
    CLIENT_MANAGER_DIRECTORY_PATH,
    COMMON_ENTITIES_CAPABILITY_ID,
    COMMON_ENTITIES_PATH,
    PLATFORM_ENTITIES_ACTION_ID,
    PLATFORM_ENTITIES_SCOPE,
    PLATFORM_ORGANIZATIONS_SCOPE,
    ClientManagerDirectoryHttpResponse,
    OneSourceClientManagerDirectory,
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
                {"id": "42", "number": "NORTHSTAR", "label": "Northstar Group"},
                {"id": "84", "number": "SECOND", "label": "Second Client"},
            ],
        }


class FailingClientDirectory:
    def __init__(self, error):
        self.error = error

    def snapshot(self, *, tenant, product):
        raise self.error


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


def _config(*, gxj_connected=True, gfn_connected=True):
    reference = SecretReference("credential_store", "agent-josh/onesource/gxj")
    gxj = OneSourceTenant(
        id="gxj",
        label="GXJ EMEA",
        code="GXJ",
        region=Region.EMEA,
        client_id="oauth-client-id",
        client_assertion_ref=reference,
        is_default=True,
        client_manager_enabled=True,
    )
    gfn = OneSourceTenant(
        id="gfn",
        label="GFN EMEA",
        code="GFN",
        region=Region.EMEA,
        client_id="gfn-oauth-client-id",
        client_assertion_ref=SecretReference("credential_store", "agent-josh/onesource/gfn"),
        is_fallback=True,
        client_manager_enabled=False,
    )
    route = ProductRoute(
        product=ProductFamily.PLATFORM,
        tenant_id="gxj",
        fallback_tenant_ids=("gfn",),
        client_manager_support=ClientManagerSupport.SUPPORTED,
        discovery_mode=DiscoveryMode.CLIENT_MANAGER,
    )
    gxj_test = ConnectionTestRecord("onesource_tenant", "gxj", "2026-08-20T10:00:00Z", "connected", True)
    gfn_test = ConnectionTestRecord("onesource_tenant", "gfn", "2026-08-20T10:00:00Z", "connected", True)
    connection_tests = {}
    if gxj_connected:
        connection_tests[gxj_test.key] = gxj_test
    if gfn_connected:
        connection_tests[gfn_test.key] = gfn_test
    return AppConfig(
        tenants={"gxj": gxj, "gfn": gfn},
        product_routes={ProductFamily.PLATFORM: route},
        connection_tests=connection_tests,
    )


def _slice(*, machine=True, credential=SECRET, config=None, client_manager_directory=None):
    store = MemoryStore(config or _config())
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
        client_manager_directory=client_manager_directory or ClientDirectory(),
        activity_sink=sink,
    )
    dependencies = deployment.administration_dependencies(activity_sink=sink)
    assert dependencies.tool_catalogue is deployment.runner
    assert dependencies.platform_vertical_slice is deployment.vertical_slice
    return deployment.vertical_slice, token_provider, transport, sink


def test_scope_binding_does_not_invent_account_or_client_manager_context():
    tenant = _config().tenants["gxj"]
    assert PLATFORM_ENTITIES_SCOPE == "urn:tr:onesource:auth:api:administration.entities"
    assert PLATFORM_ORGANIZATIONS_SCOPE == "urn:tr:onesource:auth:api:administration.organizations"
    assert platform_entities_scopes(tenant) == ("urn:tr:onesource:auth:api:administration.entities",)
    assert platform_entities_scopes(tenant, "NORTHSTAR") == (
        "urn:tr:onesource:auth:api:administration.entities",
        "urn:tr:onesourcetax:auth:client:NORTHSTAR",
    )


def test_gxj_known_client_manager_route_discovers_context_before_entities():
    vertical, token_provider, transport, sink = _slice()
    principal = AuthenticatedPrincipal("reader-1")

    tenant_step = vertical.resolve_context(principal)
    assert tenant_step["state"] == "awaiting_tenant_selection"
    assert tenant_step["resolver"] == {
        "operation": "select_existing",
        "key": "tenant_id",
        "items": [
            {"id": "gxj", "label": "GXJ EMEA", "region": "EMEA"},
            {"id": "gfn", "label": "GFN EMEA", "region": "EMEA"},
        ],
    }
    selection = vertical.resolve_context(principal, tenant_id="gxj")
    assert selection["state"] == "awaiting_client_selection"
    assert selection["resolver"]["items"][0] == {
        "id": "42",
        "number": "NORTHSTAR",
        "label": "Northstar Group",
    }
    assert selection["permissionEvidence"] == {"human": True, "machine": True, "separate": True}

    plan = vertical.plan(
        principal,
        tenant_id="gxj",
        client_id="42",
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
        "clientManagerMode": "client_manager",
        "clientId": "42",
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
            "urn:tr:onesourcetax:auth:client:NORTHSTAR",
        ),
    }]
    request = transport.calls[0]
    assert request["url"] == "https://api-emea.onesourcetax.com" + COMMON_ENTITIES_PATH
    assert request["token"] == TOKEN
    assert request["client_id"] == "42"
    assert request["client_number"] == "NORTHSTAR"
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


def test_gxj_client_id_and_client_number_remain_distinct_during_resolution():
    vertical, _, _, _ = _slice()
    principal = AuthenticatedPrincipal("reader-1")

    selection = vertical.resolve_context(
        principal,
        tenant_id="gxj",
    )
    assert selection["state"] == "awaiting_client_selection"
    assert selection["resolver"]["operation"] == "select_existing"

    resolved = vertical.resolve_context(
        principal,
        tenant_id="gxj",
        client_id="42",
    )
    assert resolved["state"] == "ready"
    assert resolved["context"] == {
        "tenant_id": "gxj",
        "client_manager_mode": "client_manager",
        "client_id": "42",
        "client_number": "NORTHSTAR",
    }


def test_gfn_non_client_manager_route_uses_product_scope_and_no_client_headers():
    vertical, token_provider, transport, _ = _slice()
    principal = AuthenticatedPrincipal("reader-1")

    resolved = vertical.resolve_context(principal, tenant_id="gfn")
    assert resolved["state"] == "ready"
    assert resolved["context"] == {
        "tenant_id": "gfn",
        "client_manager_mode": "native",
    }
    plan = vertical.plan(principal, tenant_id="gfn", query={"limit": 1})
    authorization = vertical.authorize(principal, plan["planId"])
    outcome = vertical.execute(principal, authorization["ticketId"])

    assert outcome["state"] == "succeeded"
    assert token_provider.calls == [{
        "tenant": "gfn",
        "scopes": ("urn:tr:onesource:auth:api:administration.entities",),
    }]
    request = transport.calls[0]
    assert request["url"] == "https://api-emea.onesourcetax.com" + COMMON_ENTITIES_PATH
    assert request["client_id"] is None
    assert request["client_number"] is None


def test_gfn_fallback_plans_when_connected_and_primary_gxj_is_untested():
    vertical, _, _, _ = _slice(config=_config(gxj_connected=False))
    principal = AuthenticatedPrincipal("reader-1")

    resolved = vertical.resolve_context(principal, tenant_id="gfn")
    assert resolved["state"] == "ready"
    assert resolved["context"] == {
        "tenant_id": "gfn",
        "client_manager_mode": "native",
    }
    plan = vertical.plan(principal, tenant_id="gfn", query={"limit": 1})

    assert plan["state"] == "ready_to_authorize"
    assert plan["configured"] is True
    gxj = vertical.resolve_context(principal, tenant_id="gxj")
    assert gxj["state"] == "blocked_configuration"
    assert gxj["blocker"] == "connected_tenant_test_required"


def test_runner_configuration_gate_keeps_gfn_and_gxj_connection_evidence_independent():
    vertical, _, _, _ = _slice(config=_config(gfn_connected=False))
    principal = AuthenticatedPrincipal("reader-1")

    gfn_plan = vertical.runner.plan(
        PLATFORM_ENTITIES_ACTION_ID,
        principal_subject=principal.subject,
        context={"tenant_id": "gfn", "client_manager_mode": "native"},
        human_permissions=("platform.entities.read",),
        machine_permissions=("platform.entities.read",),
    )
    gxj_plan = vertical.plan(principal, tenant_id="gxj", client_id="42")

    assert gfn_plan["state"] == "blocked_not_configured"
    assert gfn_plan["configured"] is False
    assert gxj_plan["state"] == "ready_to_authorize"
    assert gxj_plan["configured"] is True


def test_supported_client_directory_uses_organizations_scope_and_active_filter():
    tenant = _config().tenants["gxj"]
    token_provider = TokenProvider()

    class DirectoryTransport:
        def __init__(self):
            self.calls = []

        def get_clients(self, **request):
            self.calls.append(dict(request))
            return ClientManagerDirectoryHttpResponse(
                200,
                "application/json",
                {
                    "items": [
                        {"id": "114", "number": "GXJ-DEMO", "name": "GXJ Demo", "status": 1},
                        {"id": "115", "number": "INACTIVE", "name": "Inactive", "status": 0},
                    ]
                },
            )

    transport = DirectoryTransport()
    directory = OneSourceClientManagerDirectory(token_provider, transport=transport)
    snapshot = directory.snapshot(tenant=tenant, product=ProductFamily.PLATFORM)
    assert snapshot == {
        "detected": True,
        "items": [{"id": "114", "number": "GXJ-DEMO", "label": "GXJ Demo"}],
    }
    assert token_provider.calls == [{
        "tenant": "gxj",
        "scopes": (PLATFORM_ORGANIZATIONS_SCOPE,),
    }]
    assert transport.calls == [{
        "url": "https://api-emea.onesourcetax.com" + CLIENT_MANAGER_DIRECTORY_PATH,
        "token": TOKEN,
        "query": {"offset": 0, "limit": 200, "sortBy": "name asc", "status": 1},
        "timeout_seconds": 15.0,
        "max_response_bytes": 1_048_576,
    }]


def test_safe_client_directory_http_blocker_survives_context_resolution():
    vertical, _, _, _ = _slice(
        client_manager_directory=FailingClientDirectory(
            PlatformEntitiesAdapterError("client_manager_directory_http_404")
        )
    )

    resolved = vertical.resolve_context(AuthenticatedPrincipal("reader-1"), tenant_id="gxj")

    assert resolved["state"] == "blocked_client_manager_readiness"
    assert resolved["blocker"] == "client_manager_directory_http_404"


def test_unexpected_client_directory_failure_remains_redacted():
    vertical, _, _, _ = _slice(
        client_manager_directory=FailingClientDirectory(
            RuntimeError("sensitive remote failure detail")
        )
    )

    resolved = vertical.resolve_context(AuthenticatedPrincipal("reader-1"), tenant_id="gxj")

    assert resolved["state"] == "blocked_client_manager_readiness"
    assert resolved["blocker"] == "client_manager_readiness_unavailable"
    assert "sensitive remote failure detail" not in json.dumps(resolved)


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
    plan = missing_machine.plan(principal, tenant_id="gxj", client_id="42")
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
        client_id="42",
        query={"limit": 101},
    )
    authorization = vertical.authorize(AuthenticatedPrincipal("reader-1"), plan["planId"])
    outcome = vertical.execute(AuthenticatedPrincipal("reader-1"), authorization["ticketId"])
    assert outcome["state"] == "execution_failed"
    assert outcome["success"] is False
