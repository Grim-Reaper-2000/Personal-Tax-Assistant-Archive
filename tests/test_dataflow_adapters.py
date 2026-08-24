import pytest

from portal_watcher.configuration import AppConfig, OneSourceTenant, ProductFamily, ProductRoute, Region
from portal_watcher.dataflow_adapters import (
    DATAFLOW_CAPABILITIES,
    DATAFLOW_REQUEST_CREATE,
    DataFlowAdapterError,
    DataFlowDeploymentPolicy,
    DataFlowHttpResponse,
    OneSourceDataFlowRequestCapability,
    UrllibDataFlowHttpTransport,
)
from portal_watcher.firm_onesource_adapters import OAUTH_CLIENT_SCOPE_PREFIX


WORKSPACE = "workspace:dataflow-test"
TENANT = "gxj"
CLIENT = "oauth-client-1"
REQUEST_ID = "11111111-1111-4111-8111-111111111111"
ENTITY_ID = "22222222-2222-4222-8222-222222222222"
TEMPLATE_ID = "33333333-3333-4333-8333-333333333333"


def _config():
    tenant = OneSourceTenant(TENANT, "GXJ", "GXJ", Region.EMEA)
    return AppConfig(
        tenants={TENANT: tenant},
        product_routes={ProductFamily.DATAFLOW: ProductRoute(ProductFamily.DATAFLOW, TENANT)},
    )


def _policy():
    return DataFlowDeploymentPolicy(
        writes_enabled=True,
        designation="test",
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        capability_ids=DATAFLOW_CAPABILITIES,
    )


class Tokens:
    def __init__(self):
        self.calls = []

    def configured(self, *, tenant):
        return True

    def access_token(self, *, tenant, scopes):
        self.calls.append((tenant.id, tuple(scopes)))
        return "server-held-token"


class Transport:
    def __init__(self, *, existing=False, conflict=False, matching_readback=True):
        self.existing = existing
        self.conflict = conflict
        self.matching_readback = matching_readback
        self.calls = []
        self.created_body = None

    @staticmethod
    def _page(items):
        return DataFlowHttpResponse(200, "application/json", {"items": items, "_meta": {"totalCount": len(items)}})

    def list_clients(self, **kwargs):
        self.calls.append("list_clients")
        return self._page([{"clientId": "client-guid-1", "clientName": "Acme Ltd", "clientNumber": "ACME"}])

    def list_entities(self, **kwargs):
        self.calls.append("list_entities")
        return self._page([{"entityGUID": ENTITY_ID, "entityName": "Acme UK", "entityShortName": "UK001"}])

    def list_periods(self, **kwargs):
        self.calls.append("list_periods")
        return self._page([{"listName": "Period", "objectId": {"value": "2026-03-31"}}])

    def list_years(self, **kwargs):
        self.calls.append("list_years")
        return self._page([{"year": 2026}])

    def list_codes(self, **kwargs):
        self.calls.append("list_codes")
        return self._page([{"listName": "Tax Type", "objectId": {"value": "Corporation Tax"}}])

    def list_providers(self, **kwargs):
        self.calls.append("list_providers")
        return self._page([{"id": "owner-1", "login": "manager@example.test", "name": "Engagement Manager", "active": "true"}])

    def list_templates(self, **kwargs):
        self.calls.append("list_templates")
        return self._page([{"templateId": TEMPLATE_ID, "templateName": "Trial balance", "templateVersion": 7, "isArchive": False, "notAvailable": False}])

    def list_requests(self, **kwargs):
        self.calls.append("list_requests")
        if not (self.existing or self.conflict):
            return self._page([])
        item = self._request_item()
        if self.conflict:
            item["assignedToList"] = [{"loginName": "someone-else"}]
        return self._page([item])

    def create_request(self, **kwargs):
        self.calls.append("create_request")
        self.created_body = dict(kwargs["body"])
        return DataFlowHttpResponse(201, "application/json", {"status": "Success", "response": {"id": REQUEST_ID}})

    def get_request(self, **kwargs):
        self.calls.append("get_request")
        item = self._request_item()
        if not self.matching_readback:
            item["period"] = "wrong"
        return self._page([item])

    def get_request_history(self, **kwargs):
        self.calls.append("get_request_history")
        return self._page([{"auditId": "audit-1", "actionName": "Created", "updateObjectId": REQUEST_ID}])

    @staticmethod
    def _request_item():
        return {
            "requestId": REQUEST_ID,
            "entityId": ENTITY_ID,
            "entityName": "Acme UK",
            "entityShortName": "UK001",
            "templateId": TEMPLATE_ID,
            "templateName": "Trial balance",
            "templateVersion": 7,
            "period": "2026-03-31",
            "taxType": "Corporation Tax",
            "year": 2026,
            "clientName": "Acme Ltd",
            "clientNumber": "ACME",
            "scenario": "Trial balance",
            "assignedToList": [{"loginName": "manager@example.test", "user": "Engagement Manager"}],
        }


def _requirement():
    return {
        "client_name": "Acme Ltd",
        "client_number": "ACME",
        "entity_name": "Acme UK",
        "entity_short_name": "UK001",
        "template_name": "Trial balance",
        "period": "2026-03-31",
        "tax_type": "Corporation Tax",
        "year": 2026,
        "request_name": "Trial balance",
        "assigned_to": "Engagement Manager",
        "source_evidence_ids": ["document-evidence-1"],
    }


def _capability(transport):
    tokens = Tokens()
    capability = OneSourceDataFlowRequestCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=tokens,
        policy=_policy(),
        transport=transport,
    )
    return capability, tokens


def test_dataflow_adapter_discovers_creates_and_verifies_exact_request():
    transport = Transport()
    capability, tokens = _capability(transport)
    prepared = capability.prepare_request(
        workspace_id=WORKSPACE, tenant_id=TENANT, client_id=CLIENT, requirement=_requirement()
    )
    assert prepared["existing_request_id"] is None
    assert prepared["request_body"]["assignedTo"] == [
        {"loginName": "manager@example.test", "user": "Engagement Manager", "isGroup": False, "notify": False}
    ]
    created = capability.create_request(
        workspace_id=WORKSPACE, tenant_id=TENANT, client_id=CLIENT, prepared=prepared
    )
    readback = capability.read_request(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        prepared=prepared,
        request_id=created["request_id"],
    )
    assert readback["ownership_confirmed"] is True
    assert readback["history_confirmed"] is True
    assert transport.created_body["requestSource"] == "Agent Josh client.onboarding"
    assert tokens.calls[-1][1] == (
        "urn:tr:onesource:auth:api:nextgendataflow",
        OAUTH_CLIENT_SCOPE_PREFIX + CLIENT,
    )


def test_dataflow_adapter_returns_exact_existing_request_without_write():
    transport = Transport(existing=True)
    capability, _ = _capability(transport)
    prepared = capability.prepare_request(
        workspace_id=WORKSPACE, tenant_id=TENANT, client_id=CLIENT, requirement=_requirement()
    )
    assert prepared["existing_request_id"] == REQUEST_ID
    assert "create_request" not in transport.calls


def test_dataflow_adapter_fails_closed_on_idempotency_conflict_and_readback_mismatch():
    capability, _ = _capability(Transport(conflict=True))
    with pytest.raises(DataFlowAdapterError, match="dataflow_idempotency_conflict"):
        capability.prepare_request(
            workspace_id=WORKSPACE, tenant_id=TENANT, client_id=CLIENT, requirement=_requirement()
        )

    capability, _ = _capability(Transport(matching_readback=False))
    prepared = capability.prepare_request(
        workspace_id=WORKSPACE, tenant_id=TENANT, client_id=CLIENT, requirement=_requirement()
    )
    with pytest.raises(DataFlowAdapterError, match="dataflow_request_readback_mismatch"):
        capability.read_request(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            prepared=prepared,
            request_id=REQUEST_ID,
        )


def test_dataflow_policy_and_transport_keep_global_default_and_origins_closed():
    disabled = OneSourceDataFlowRequestCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=Tokens(),
    )
    readiness = disabled.readiness(workspace_id=WORKSPACE, tenant_id=TENANT)
    assert readiness["ready"] is False
    assert readiness["writes_enabled_globally"] is False
    assert readiness["blocker"] == "dataflow_request_writes_globally_disabled"

    with pytest.raises(DataFlowAdapterError, match="unsupported_dataflow_url"):
        UrllibDataFlowHttpTransport().create_request(
            url="https://example.com/requests", token="hidden", body={}
        )


def test_dataflow_policy_requires_exact_capability_allowlist():
    with pytest.raises(ValueError, match="allowlist must be exact"):
        DataFlowDeploymentPolicy(
            writes_enabled=True,
            designation="test",
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            capability_ids=frozenset({DATAFLOW_REQUEST_CREATE}),
        )
