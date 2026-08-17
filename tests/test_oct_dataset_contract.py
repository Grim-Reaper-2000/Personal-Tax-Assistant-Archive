import pytest

import tools.onesource as oct_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_get_datasets_uses_documented_offset_take(monkeypatch):
    calls = []

    async def fake_get(path, params=None, client_manager_client_id=None):
        calls.append((path, params, client_manager_client_id))
        return {"items": [{"id": "d1", "name": "ACME 2025"}, {"id": "d2", "name": "Other"}]}

    monkeypatch.setattr(oct_module, "_oct_get", fake_get)

    result = await oct_module.oct_get_datasets(
        search="acme",
        offset=100,
        take=25,
        client_manager_client_id="client-1",
    )

    assert result == [{"id": "d1", "name": "ACME 2025"}]
    assert calls == [("datasets", {"offset": 100, "take": 25}, "client-1")]


def test_get_datasets_schema_exposes_server_pagination():
    schema = _tool("oct_get_datasets")["input_schema"]
    props = schema["properties"]

    assert set(props) == {"search", "offset", "take", "tax_purpose", "year"}
    assert props["offset"]["default"] == 0
    assert props["take"]["default"] == 100
    assert "oct_get_datasets" in ALL_HANDLERS


def test_create_dataset_schema_exposes_canonical_creation_controls():
    schema = _tool("oct_create_dataset")["input_schema"]
    props = schema["properties"]

    assert set(props) == {
        "name",
        "year",
        "start_date",
        "end_date",
        "purpose",
        "entity_id",
        "template_family",
        "template_id",
        "return_name",
        "dataset_type",
    }
    assert "period_type" not in props
    assert props["template_family"]["default"] == "United Kingdom Corporate Tax"
    assert "oct_get_template_families" in props["template_family"]["description"]
    assert "oct_get_templates_in_family" in props["template_id"]["description"]
    assert "oct_get_dataset_purposes" in props["purpose"]["description"]
    assert schema["required"] == ["name", "year", "start_date", "end_date", "purpose", "entity_id"]


@pytest.mark.anyio
async def test_rollforward_sends_documented_purpose_and_return_details(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": "new-dataset"}

    monkeypatch.setattr(oct_module, "_oct_post", fake_post)
    monkeypatch.setattr(oct_module, "_oct_dataset_link", lambda dataset_id: f"link:{dataset_id}")

    return_details = {
        "ADD": [{
            "ENTITYID": "entity-add",
            "RETURNNAME": "New Co",
            "TEMPLATEID": "template-1",
            "TEMPLATEFAMILYNAME": "United Kingdom Corporate Tax",
        }],
        "REMOVE": [{"ENTITYID": "entity-remove"}],
    }
    result = await oct_module.oct_rollforward_dataset(
        "old-dataset",
        "FY2026",
        "2026-01-01",
        "2026-12-31",
        purpose="Tax return",
        return_details=return_details,
    )

    assert calls == [(
        "datasets/rollforward/old-dataset",
        {
            "name": "FY2026",
            "period": {"startDate": "2026-01-01", "endDate": "2026-12-31"},
            "purpose": "Tax return",
            "RETURNDETAILS": return_details,
        },
    )]
    assert result["id"] == "new-dataset"
    assert result["oct_link"] == "link:new-dataset"


@pytest.mark.anyio
async def test_rollforward_dry_run_does_not_write(monkeypatch):
    called = False

    async def fake_post(path, body):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(oct_module, "_oct_post", fake_post)

    result = await oct_module.oct_rollforward_dataset(
        "old-dataset",
        "FY2026",
        "2026-01-01",
        "2026-12-31",
        purpose="Other",
        dry_run=True,
    )

    assert result["dry_run"] is True
    assert result["body"]["purpose"] == "Other"
    assert called is False


def test_rollforward_schema_exposes_canonical_return_changes():
    schema = _tool("oct_rollforward_dataset")["input_schema"]
    props = schema["properties"]

    assert set(props) == {
        "dataset_id",
        "new_name",
        "start_date",
        "end_date",
        "purpose",
        "return_details",
        "dry_run",
    }
    assert set(props["return_details"]["properties"]) == {"ADD", "REMOVE", "UPDATE"}
    assert "oct_get_dataset_purposes" in props["purpose"]["description"]
    assert "oct_rollforward_dataset" in ALL_HANDLERS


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
