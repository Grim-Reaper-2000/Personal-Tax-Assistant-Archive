import pytest

import tools.onesource as oct_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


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


def test_create_entity_schema_tells_model_to_use_master_data_id():
    tool = _tool("oct_create_entity")
    description = tool["input_schema"]["properties"]["jurisdiction"]["description"]

    assert "oct_get_jurisdictions" in description
    assert "exact" in description.lower()
    assert "oct_create_entity" in ALL_HANDLERS
