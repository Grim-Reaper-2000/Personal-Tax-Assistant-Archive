import pytest

import tools.onesource as oct_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_list_entities_does_not_send_unsupported_search_query(monkeypatch):
    calls = []

    async def fake_get(path, params=None, client_manager_client_id=None):
        calls.append((path, params))
        return {"items": [
            {"id": "e1", "name": "ACME Imports Ltd", "shortName": "ACME", "identifier": "GB123"},
            {"id": "e2", "name": "Beta Ltd", "shortName": "BETA", "identifier": "GB999"},
        ]}

    monkeypatch.setattr(oct_module, "_oct_get", fake_get)

    result = await oct_module.oct_list_entities(search="acme")

    assert calls == [("master-data/entities", None)]
    assert result["items"] == [
        {"id": "e1", "name": "ACME Imports Ltd", "shortName": "ACME", "identifier": "GB123"}
    ]
    assert result["filter"] == "acme"
    assert result["returned_count"] == 1


@pytest.mark.anyio
async def test_create_entity_uses_exact_live_jurisdiction_id(monkeypatch):
    calls = []

    async def fake_get(path, params=None, client_manager_client_id=None):
        assert path == "master-data/jurisdictions"
        return {"items": [{"id": "gb", "name": "United Kingdom"}, {"id": "hu", "name": "Hungary"}]}

    async def fake_post(path, body):
        calls.append((path, body))
        return {"items": [{"id": "entity-1"}]}

    monkeypatch.setattr(oct_module, "_oct_get", fake_get)
    monkeypatch.setattr(oct_module, "_oct_post", fake_post)

    result = await oct_module.oct_create_entity(
        "ACME Ltd",
        "ACME",
        "GB",
        legal_entity_type="Company",
    )

    assert result == {"items": [{"id": "entity-1"}]}
    assert calls == [(
        "master-data/entities",
        {"entities": [{
            "name": "ACME Ltd",
            "shortName": "ACME",
            "jurisdictionId": "gb",
            "legalEntityType": "Company",
        }]},
    )]


@pytest.mark.anyio
async def test_create_entity_rejects_guessed_jurisdiction_without_write(monkeypatch):
    posted = False

    async def fake_get(path, params=None, client_manager_client_id=None):
        return {"items": [{"id": "gb", "name": "United Kingdom"}]}

    async def fake_post(path, body):
        nonlocal posted
        posted = True
        return {}

    monkeypatch.setattr(oct_module, "_oct_get", fake_get)
    monkeypatch.setattr(oct_module, "_oct_post", fake_post)

    result = await oct_module.oct_create_entity("ACME Ltd", "ACME", "uk")

    assert result["error"] == "invalid_jurisdiction_id"
    assert result["jurisdictions"] == [{"id": "gb", "name": "United Kingdom"}]
    assert posted is False


def test_master_data_tool_descriptions_match_canonical_behaviour():
    create_tool = _tool("oct_create_entity")
    create_description = create_tool["input_schema"]["properties"]["jurisdiction"]["description"]
    list_description = _tool("oct_list_entities")["description"]

    assert "oct_get_jurisdictions" in create_description
    assert "exact" in create_description.lower()
    assert "locally" in list_description.lower()
    assert "oct_create_entity" in ALL_HANDLERS
    assert "oct_list_entities" in ALL_HANDLERS
