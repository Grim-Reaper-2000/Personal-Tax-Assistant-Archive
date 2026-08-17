import pytest

import tools.common_entities as ce_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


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
