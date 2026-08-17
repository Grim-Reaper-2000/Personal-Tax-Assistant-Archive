import inspect

import pytest

import request_context
import tenant_config
import tools.common_entities as ce_module
import tools.onesource_platform as platform_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _clear_request_context():
    request_context.set_structured_context({})
    yield
    request_context.set_structured_context({})


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_ce_list_entities_paginates_canonically_and_filters_locally(monkeypatch):
    calls = []
    pages = {
        0: {
            "_meta": {"total_results": 4, "items_count": 2, "data_type": "EntityDTO"},
            "items": [
                {"id": "entity-1", "name": "Alpha Holdings", "code": "ALPHA", "status": "ACTIVE"},
                {"id": "entity-2", "name": "Dormant Beta", "code": "BETA-OLD", "status": "DISABLED"},
            ],
        },
        2: {
            "_meta": {"total_results": 4, "items_count": 2, "data_type": "EntityDTO"},
            "items": [
                {"id": "entity-3", "name": "Beta Trading Ltd", "code": "BETA", "status": "ACTIVE"},
                {"id": "entity-4", "name": "Gamma Ltd", "code": "GAMMA", "status": "ACTIVE"},
            ],
        },
    }

    async def fake_get(path, params=None):
        calls.append((path, params))
        return pages[params["offset"]]

    monkeypatch.setattr(ce_module, "_ce_get", fake_get)

    result = await ce_module.ce_list_entities(search="beta", status="active", limit=2)

    assert result["items"] == [
        {"id": "entity-3", "name": "Beta Trading Ltd", "code": "BETA", "status": "ACTIVE"}
    ]
    assert result["_meta"] == {
        "total_results": 1,
        "items_count": 1,
        "data_type": "EntityDTO",
        "source_total_results": 4,
        "pages_fetched": 2,
    }
    assert calls == [
        (
            "administration/v1/entities",
            {"offset": 0, "limit": 2, "sort": "id", "include_disabled": True},
        ),
        (
            "administration/v1/entities",
            {"offset": 2, "limit": 2, "sort": "id", "include_disabled": True},
        ),
    ]
    assert all("search" not in params and "status" not in params for _, params in calls)


@pytest.mark.anyio
async def test_ce_list_entities_maps_fields_with_exact_canonical_casing(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"_meta": {"total_results": 1, "items_count": 1}, "items": [{"id": "e-1"}]}

    monkeypatch.setattr(ce_module, "_ce_get", fake_get)

    result = await ce_module.ce_list_entities(
        offset=10,
        limit=25,
        sort="-name",
        fields="id,name,code",
        include_disabled=True,
    )

    assert result["items"] == [{"id": "e-1"}]
    assert calls == [(
        "administration/v1/entities",
        {
            "offset": 10,
            "limit": 25,
            "sort": "-name",
            "Fields": "id,name,code",
            "include_disabled": True,
        },
    )]
    assert set(calls[0][1]) <= {"offset", "limit", "sort", "Fields", "include_disabled"}


@pytest.mark.anyio
async def test_ce_list_entities_handler_uses_installed_discovery_contract(monkeypatch):
    async def fake_get(path, params=None):
        return {"_meta": {"total_results": 0, "items_count": 0}, "items": []}

    monkeypatch.setattr(ce_module, "_ce_get", fake_get)

    result = await ALL_HANDLERS["ce_list_entities"]({"search": "Acme"})

    assert result["items"] == []
    assert result["_meta"]["pages_fetched"] == 1


def test_ce_list_entities_schema_separates_canonical_paging_from_local_filters():
    tool = _tool("ce_list_entities")
    props = tool["input_schema"]["properties"]

    assert set(props) == {
        "search",
        "status",
        "offset",
        "limit",
        "sort",
        "fields",
        "include_disabled",
    }
    assert "locally" in tool["description"].lower()
    assert "entity ids internally" in tool["description"].lower()
    assert "ce_list_entities" in ALL_HANDLERS


def test_common_entities_entity_type_contract_remains_model_visible():
    assert "entity_type" in _tool("ce_create_entity")["input_schema"]["properties"]
    assert "entity_type" in _tool("ce_update_entity")["input_schema"]["properties"]


@pytest.mark.anyio
async def test_ce_create_entity_omits_unknown_country_and_sends_resolved_client_headers(monkeypatch):
    calls = []

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"items": [{"id": "entity-7"}]}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, **kwargs):
            calls.append((url, kwargs))
            return FakeResponse()

    async def fake_token():
        return "entities-token"

    request_context.set_resolved_product_context("platform", {
        "client_manager": {
            "mode": "required",
            "client": {"id": 321, "number": "CLIENT-321"},
        }
    })
    monkeypatch.setattr(ce_module, "_get_ce_token", fake_token)
    monkeypatch.setattr(ce_module, "_ce_base", lambda: "https://api.example.test")
    monkeypatch.setattr(ce_module.httpx, "AsyncClient", FakeAsyncClient)

    result = await ce_module.ce_create_entity(
        name="Example Holdings Ltd",
        code="EXAMPLE",
        entity_type="Company",
    )

    assert result == {"items": [{"id": "entity-7"}]}
    assert calls == [(
        "https://api.example.test/administration/v1/entities",
        {
            "headers": {
                "Authorization": "Bearer entities-token",
                "Accept": "application/json",
                "Content-Type": "application/json",
                "X-ONESOURCE-Client-Id": "321",
                "X-ONESOURCE-Client-Number": "CLIENT-321",
            },
            "json": [{"name": "Example Holdings Ltd", "code": "EXAMPLE", "entity_type": "Company"}],
            "timeout": 30,
        },
    )]


@pytest.mark.anyio
async def test_ce_create_entity_fails_closed_before_http_when_required_client_is_missing(monkeypatch):
    called = False

    class UnexpectedAsyncClient:
        def __init__(self, *args, **kwargs):
            nonlocal called
            called = True

    async def fake_token():
        return "entities-token"

    request_context.set_resolved_product_context("platform", {
        "client_manager": {"mode": "required", "client": None}
    })
    monkeypatch.setattr(ce_module, "_get_ce_token", fake_token)
    monkeypatch.setattr(ce_module.httpx, "AsyncClient", UnexpectedAsyncClient)

    result = await ce_module.ce_create_entity(name="Example Ltd", code="EXAMPLE")

    assert "requires Client Manager context" in result["error"]
    assert called is False


@pytest.mark.anyio
async def test_platform_entities_read_uses_platform_auth_contract(monkeypatch):
    platform = {
        "id": "platform-tenant",
        "base_url": "https://api-platform.example.test",
        "client_id": "platform-machine-app",
        "client_secret": "platform-secret",
        "entities_scope": "urn:tr:onesource:auth:api:administration.entities",
        "client_manager_enabled": False,
    }
    oct_tenant = {
        "id": "oct-tenant",
        "base_url": "https://api-oct.example.test",
        "client_id": "oct-machine-app",
        "client_secret": "oct-secret",
        "client_manager_enabled": True,
    }
    monkeypatch.setattr(tenant_config, "_data", {
        "onesource_tenants": [oct_tenant, platform],
        "active_onesource": "oct-tenant",
        "active_by_region": {},
        "product_region_overrides": {},
        "product_additional_instances": {
            "oct": ["oct-tenant"],
            "platform": ["platform-tenant"],
        },
    })
    request_context.set_resolved_product_context("platform", {
        "client_manager": {"mode": "not_used", "client": None},
    })
    request_context.set_resolved_product_context("oct", {
        "client_manager": {
            "mode": "required",
            "client": {"id": "oct-client", "number": "OCT-001"},
        },
    })
    calls = []

    class FakeResponse:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, **kwargs):
            calls.append(("POST", url, kwargs))
            return FakeResponse({"access_token": "platform-token"})

        async def get(self, url, **kwargs):
            calls.append(("GET", url, kwargs))
            return FakeResponse({"items": []})

    monkeypatch.setattr(ce_module.httpx, "AsyncClient", FakeAsyncClient)
    ce_module._ce_token_cache.clear()

    result = await ce_module._ce_get(
        "administration/v1/entities", params={"offset": 0, "limit": 1}
    )

    assert result == {"items": []}
    assert calls == [
        (
            "POST",
            "https://api-platform.example.test/oauth2/v1/token",
            {
                "data": {
                    "grant_type": "client_credentials",
                    "client_id": "platform-machine-app",
                    "client_secret": "platform-secret",
                    "scope": "urn:tr:onesource:auth:api:administration.entities",
                },
            },
        ),
        (
            "GET",
            "https://api-platform.example.test/administration/v1/entities",
            {
                "headers": {
                    "Authorization": "Bearer platform-token",
                    "Accept": "application/json",
                },
                "params": {"offset": 0, "limit": 1},
                "timeout": 20,
            },
        ),
    ]
    assert ce_module._ce_token_cache["key"] == (
        "platform-machine-app:urn:tr:onesource:auth:api:administration.entities:"
        "https://api-platform.example.test"
    )
    assert tenant_config.resolve_service_base("entities") == "https://api-platform.example.test"


def test_ce_create_schema_does_not_invent_country_or_client_semantics():
    tool = _tool("ce_create_entity")
    props = tool["input_schema"]["properties"]

    assert "client_id" not in props
    assert "default" not in props["country"]
    assert "iso" in props["country"]["description"].lower()
    assert "does not publish" in props["country"]["description"].lower()
    assert "client id" in tool["description"].lower()


def test_ch_provisioning_keeps_client_out_of_body_and_rejects_unknown_country_mapping():
    source = inspect.getsource(platform_module.onesource_provision_entity_from_ch)
    tool = next(t for t in platform_module.TOOLS if t["name"] == "onesource_provision_entity_from_ch")

    assert 'entity_body[0]["client_id"]' not in source
    assert ".upper()[:3]" not in source
    assert "unsupported_common_entities_country_mapping" in source
    assert "X-ONESOURCE-Client-Id" in source
    assert "X-ONESOURCE-Client-Number" in source
    assert "client_id" not in tool["input_schema"]["properties"]
