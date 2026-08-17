import pytest

import tools.onesource as oct_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_dataset_purposes_preserve_api_values_and_label_standard_fallbacks(monkeypatch):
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

    assert calls == [
        ("master-data/dataset-purposes", {"onlyActive": "true"}),
    ]
    assert result["apiReturnedPurposes"] == payload["items"]
    assert result["standardPurposesNotReturnedByApi"] == ["Tax return", "Other"]
    names = [item["name"] for item in result["items"]]
    assert names == ["Tenant Purpose", "Tax return", "Other"]
    fallback = {item["name"]: item for item in result["items"] if item.get("apiReturned") is False}
    assert fallback["Tax return"]["source"] == "oct_product_standard"
    assert fallback["Other"]["isStandardPurpose"] is True
    assert "Compliance" not in names
    assert "Provision" not in names


@pytest.mark.anyio
async def test_dataset_purposes_do_not_duplicate_standard_value_returned_by_api(monkeypatch):
    payload = {"items": [{"id": "tax", "name": "Tax return", "isActive": True}]}

    async def fake_get(path, params=None):
        return payload

    monkeypatch.setattr(oct_module, "_oct_get", fake_get)
    result = await oct_module.oct_get_dataset_purposes()

    assert [item["name"] for item in result["items"]].count("Tax return") == 1
    assert result["standardPurposesNotReturnedByApi"] == ["Other"]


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
        purpose="Tax return",
        return_details=return_details,
    )

    assert result == {"status": "accepted"}
    assert calls == [(
        "datasets/dataset-1",
        {
            "name": "Renamed",
            "purpose": "Tax return",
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


def test_runtime_description_explains_standard_purpose_fallback():
    purposes = _tool("oct_get_dataset_purposes")
    description = purposes["description"]

    assert "Tax return" in description
    assert "Other" in description
    assert "master-data API" in description
