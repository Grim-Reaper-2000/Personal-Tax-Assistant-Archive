import pytest
from urllib.error import HTTPError, URLError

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
WORKSPACE = "workspace:dataflow-test"
TENANT = "gxj"
CLIENT = "oauth-client-1"
REQUEST_ID = "11111111-1111-4111-8111-111111111111"
ENTITY_ID = "22222222-2222-4222-8222-222222222222"
TEMPLATE_ID = "33333333-3333-4333-8333-333333333333"


def _config():
    tenant = OneSourceTenant(TENANT, "GXJ", "GXJ", Region.AMER)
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
        self.last_kwargs = {}
        self.created_body = None

    @staticmethod
    def _page(items):
        return DataFlowHttpResponse(200, "application/json", {"items": items, "_meta": {"totalCount": len(items)}})

    def list_clients(self, **kwargs):
        self.calls.append("list_clients")
        self.last_kwargs["list_clients"] = kwargs
        return self._page([{"clientId": "client-guid-1", "clientName": "Acme Ltd", "clientNumber": "ACME"}])

    def list_entities(self, **kwargs):
        self.calls.append("list_entities")
        self.last_kwargs["list_entities"] = kwargs
        return self._page([{"entityGUID": ENTITY_ID, "entityName": "Acme UK", "entityShortName": "UK001"}])

    def list_periods(self, **kwargs):
        self.calls.append("list_periods")
        self.last_kwargs["list_periods"] = kwargs
        return self._page([{"listName": "Period", "objectId": {"value": "2026-03-31"}}])

    def list_years(self, **kwargs):
        self.calls.append("list_years")
        self.last_kwargs["list_years"] = kwargs
        return self._page([{"year": 2026}])

    def list_codes(self, **kwargs):
        self.calls.append("list_codes")
        self.last_kwargs["list_codes"] = kwargs
        return self._page([{"listName": "Tax Type", "objectId": {"value": "Corporation Tax"}}])

    def list_providers(self, **kwargs):
        self.calls.append("list_providers")
        self.last_kwargs["list_providers"] = kwargs
        return self._page([{"id": "owner-1", "login": "manager@example.test", "name": "Engagement Manager", "active": "true"}])

    def list_templates(self, **kwargs):
        self.calls.append("list_templates")
        self.last_kwargs["list_templates"] = kwargs
        return self._page([{"templateId": TEMPLATE_ID, "templateName": "Trial balance", "templateVersion": 7, "isArchive": False, "notAvailable": False}])

    def list_requests(self, **kwargs):
        self.calls.append("list_requests")
        self.last_kwargs["list_requests"] = kwargs
        if not (self.existing or self.conflict):
            return self._page([])
        item = self._request_item()
        if self.conflict:
            item["assignedToList"] = [{"loginName": "someone-else"}]
        return self._page([item])

    def create_request(self, **kwargs):
        self.calls.append("create_request")
        self.last_kwargs["create_request"] = kwargs
        self.created_body = dict(kwargs["body"])
        return DataFlowHttpResponse(201, "application/json", {"status": "Success", "response": {"id": REQUEST_ID}})

    def get_request(self, **kwargs):
        self.calls.append("get_request")
        self.last_kwargs["get_request"] = kwargs
        item = self._request_item()
        if not self.matching_readback:
            item["period"] = "wrong"
        return self._page([item])

    def get_request_history(self, **kwargs):
        self.calls.append("get_request_history")
        self.last_kwargs["get_request_history"] = kwargs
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
    assert readback["positive_readback_confirmed"] is True
    assert "get_request_history" not in transport.calls
    assert transport.created_body["requestSource"] == "Agent Josh client.onboarding"
    assert transport.last_kwargs["list_clients"]["url"] == (
        "https://api.onesourcetax.com/dataflow/app/v1/clients"
    )
    assert transport.last_kwargs["create_request"]["url"] == (
        "https://api.onesourcetax.com/dataflow/app/v1/requests"
    )
    assert tokens.calls[-1][1] == ("urn:tr:onesource:auth:api:nextgendataflow",)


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
    with pytest.raises(DataFlowAdapterError, match="unsupported_dataflow_url"):
        UrllibDataFlowHttpTransport().create_request(
            url="https://api.onesourcetax.com/requests", token="hidden", body={}
        )


def test_dataflow_current_public_contract_rejects_unpublished_regions():
    tenant = OneSourceTenant(TENANT, "GXJ", "GXJ", Region.EMEA)
    config = AppConfig(
        tenants={TENANT: tenant},
        product_routes={
            ProductFamily.DATAFLOW: ProductRoute(ProductFamily.DATAFLOW, TENANT)
        },
    )
    capability = OneSourceDataFlowRequestCapability(
        config_for_workspace=lambda workspace_id: config,
        token_provider=Tokens(),
        policy=_policy(),
        transport=Transport(),
    )
    assert capability.readiness(workspace_id=WORKSPACE, tenant_id=TENANT) == {
        "ready": False,
        "blocker": "dataflow_current_public_region_unsupported",
        "capability_id": DATAFLOW_REQUEST_CREATE,
        "capability_ids": sorted(DATAFLOW_CAPABILITIES),
        "writes_enabled_globally": False,
        "workspace_allowlisted": False,
    }
    with pytest.raises(
        DataFlowAdapterError, match="dataflow_current_public_region_unsupported"
    ):
        capability.prepare_request(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            requirement=_requirement(),
        )


def test_dataflow_transport_sends_fixed_current_path_version_and_no_secret_errors():
    class Response:
        status = 201
        headers = {"Content-Type": "application/json"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self, size):
            return b'{"response":{"id":"' + REQUEST_ID.encode() + b'"}}'

    class Opener:
        request = None

        def open(self, request, timeout):
            self.request = request
            return Response()

    transport = UrllibDataFlowHttpTransport()
    opener = Opener()
    transport._opener = opener
    response = transport.create_request(
        url="https://api.onesourcetax.com/dataflow/app/v1/requests",
        token="server-held-secret",
        body={"entityId": ENTITY_ID},
    )
    assert response.status == 201
    assert opener.request.full_url == (
        "https://api.onesourcetax.com/dataflow/app/v1/requests"
    )
    assert opener.request.get_header("Api-version") == "1.0"
    assert opener.request.get_header("Accept") == "application/json"

    class FailingOpener:
        def open(self, request, timeout):
            raise URLError("server-held-secret")

    transport._opener = FailingOpener()
    with pytest.raises(DataFlowAdapterError) as error:
        transport.create_request(
            url="https://api.onesourcetax.com/dataflow/app/v1/requests",
            token="server-held-secret",
            body={},
        )
    assert "server-held-secret" not in str(error.value)


def test_dataflow_policy_requires_exact_capability_allowlist():
    with pytest.raises(ValueError, match="allowlist must be exact"):
        DataFlowDeploymentPolicy(
            writes_enabled=True,
            designation="test",
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            capability_ids=frozenset({DATAFLOW_REQUEST_CREATE}),
        )


def test_dataflow_creation_uses_documented_201_and_response_id_not_status_enum():
    class CurrentStatusTransport(Transport):
        def create_request(self, **kwargs):
            self.calls.append("create_request")
            self.created_body = dict(kwargs["body"])
            return DataFlowHttpResponse(
                201,
                "application/json",
                {"status": "vendor-defined", "response": {"id": REQUEST_ID}},
            )

    capability, _ = _capability(CurrentStatusTransport())
    prepared = capability.prepare_request(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        requirement=_requirement(),
    )
    assert capability.create_request(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        prepared=prepared,
    )["request_id"] == REQUEST_ID

    class MissingIdentifierTransport(CurrentStatusTransport):
        def create_request(self, **kwargs):
            return DataFlowHttpResponse(
                201, "application/json", {"status": "created", "response": {}}
            )

    capability, _ = _capability(MissingIdentifierTransport())
    prepared = capability.prepare_request(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        requirement=_requirement(),
    )
    with pytest.raises(DataFlowAdapterError, match="dataflow_request_id_required"):
        capability.create_request(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            prepared=prepared,
        )


def test_dataflow_odata_pagination_exhausts_and_filter_fields_are_fixed():
    capability, _ = _capability(Transport())
    calls = []

    def operation(*, url, token, query):
        calls.append(dict(query))
        start = query["$skip"]
        items = [{"id": str(index)} for index in range(start, min(start + 100, 205))]
        return DataFlowHttpResponse(
            200,
            "application/json",
            {"items": items, "_meta": {"totalCount": 205}},
        )

    items = capability._all(
        operation,
        "https://api.onesourcetax.com/dataflow/app/v1/clients",
        "server-held-token",
        {"$filter": "clientNumber eq 'ACME'"},
    )
    assert len(items) == 205
    assert [call["$skip"] for call in calls] == [0, 100, 200]
    assert all(call["$top"] == 100 for call in calls)
    with pytest.raises(DataFlowAdapterError, match="unsupported_dataflow_filter_field"):
        capability._eq("hostname", "example.test")


def test_dataflow_redirect_response_is_not_followed_or_accepted():
    class RedirectingOpener:
        calls = 0

        def open(self, request, timeout):
            self.calls += 1
            raise HTTPError(
                request.full_url,
                302,
                "Found",
                {"Location": "https://example.com/redirected"},
                None,
            )

    transport = UrllibDataFlowHttpTransport()
    opener = RedirectingOpener()
    transport._opener = opener
    response = transport.create_request(
        url="https://api.onesourcetax.com/dataflow/app/v1/requests",
        token="server-held-token",
        body={},
    )
    assert response.status == 302
    assert opener.calls == 1
