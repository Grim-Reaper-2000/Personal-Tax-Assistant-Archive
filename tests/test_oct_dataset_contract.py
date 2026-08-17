import pytest

import tools.onesource as oct_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_dataset_purposes_return_only_tenant_api_values(monkeypatch):
    calls = []
    payload = {
        "items": [
            {"id": "purpose-1", "name": "Tenant Purpose", "isActive": True},
        ]
    }

    async def fake_get(path, params=None):
        calls.append((path, params))
        return payload

    monkeypatch.setattr(oct_module, "_oct_get", fake_get)

    result = await oct_module.oct_get_dataset_purposes()

    assert result == payload
    assert calls == [
        ("master-data/dataset-purposes", {"onlyActive": "true"}),
    ]
    assert "Tax return" not in str(result)
    assert "Compliance" not in str(result)
    assert "Provision" not in str(result)


@pytest.mark.anyio
async def test_update_dataset_uses_only_documented_edit_fields(monkeypatch):
    calls = []

    async def fake_put(path, body):
        calls.append((path, body))
        return {"status": "accepted"}

    monkeypatch.setattr(oct_module, "_oct_put", fake_put)

    return_details = [{"add": [{"entityId": "entity-1"}], "remove": []}]
    result = await oct_module.oct_update_dataset(
        "dataset-1",
        name="Renamed",
        purpose="Tenant Purpose",
        return_details=return_details,
    )

    assert result == {"status": "accepted"}
    assert calls == [(
        "datasets/dataset-1",
        {
            "name": "Renamed",
            "purpose": "Tenant Purpose",
            "returnDetails": return_details,
        },
    )]


@pytest.mark.anyio
async def test_update_dataset_rejects_empty_edit_without_network(monkeypatch):
    called = False

    async def fake_put(path, body):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(oct_module, "_oct_put", fake_put)

    result = await oct_module.oct_update_dataset("dataset-1")

    assert result["error"].startswith("At least one editable dataset field")
    assert result["allowed_fields"] == ["name", "purpose", "return_details"]
    assert called is False


@pytest.mark.anyio
@pytest.mark.parametrize("archive, expected", [(False, "no"), (True, "yes")])
async def test_delete_dataset_translates_archive_boolean_to_documented_yes_no(
    monkeypatch, archive, expected
):
    calls = []

    async def fake_delete(path, params=None):
        calls.append((path, params))
        return {"success": True}

    monkeypatch.setattr(oct_module, "_oct_delete", fake_delete)

    result = await oct_module.oct_delete_dataset("dataset-1", archive=archive)

    assert result == {"success": True}
    assert calls == [("datasets/dataset-1", {"archive": expected})]


def test_runtime_schema_does_not_advertise_unsupported_dataset_year_edit():
    update = _tool("oct_update_dataset")
    properties = update["input_schema"]["properties"]

    assert set(properties) == {"dataset_id", "name", "purpose", "return_details"}
    assert "year" not in properties
    assert "return_details" in properties
    assert "oct_update_dataset" in ALL_HANDLERS


def test_runtime_descriptions_do_not_invent_dataset_purposes():
    purposes = _tool("oct_get_dataset_purposes")
    description = purposes["description"]

    assert "returned by the tenant" in description
    assert "Do not assume" in description
