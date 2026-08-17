import pytest

import tools.onesource as oct_module
from tools import ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_export_notes_uses_server_side_offset_take_and_sheet_name(monkeypatch):
    calls = []

    async def fake_filter(dataset_id, entity_id=""):
        assert dataset_id == "dataset-1"
        assert entity_id == "entity-1"
        return {"dataSetName": "Demo Dataset", "entityName": "Demo Entity"}

    async def fake_post_with_params(path, body, params):
        calls.append((path, body, params))
        return [{"id": "note-1"}]

    monkeypatch.setattr(oct_module, "_oct_export_filter", fake_filter)
    monkeypatch.setattr(oct_module, "_oct_post_with_params", fake_post_with_params)

    result = await oct_module.oct_export_notes(
        "dataset-1",
        entity_id="entity-1",
        sheet_name="Income statement",
        status="Open",
        page=3,
        page_size=25,
    )

    assert calls == [(
        "exports/notes",
        {
            "dataSetName": "Demo Dataset",
            "entityName": "Demo Entity",
            "sheetName": "Income statement",
            "status": "Open",
        },
        {"offset": 50, "take": 25},
    )]
    assert result["page"] == 3
    assert result["page_size"] == 25
    assert result["offset"] == 50
    assert result["returned_count"] == 1
    assert result["items"] == [{"id": "note-1"}]


@pytest.mark.anyio
async def test_export_queries_uses_server_side_offset_take(monkeypatch):
    calls = []

    async def fake_filter(dataset_id, entity_id=""):
        return {"dataSetName": "Demo Dataset"}

    async def fake_post_with_params(path, body, params):
        calls.append((path, body, params))
        return []

    monkeypatch.setattr(oct_module, "_oct_export_filter", fake_filter)
    monkeypatch.setattr(oct_module, "_oct_post_with_params", fake_post_with_params)

    result = await oct_module.oct_export_queries("dataset-1", page=2, page_size=10)

    assert calls == [(
        "exports/queries",
        {"dataSetName": "Demo Dataset"},
        {"offset": 10, "take": 10},
    )]
    assert result["items"] == []


def test_report_status_description_uses_canonical_vocabulary():
    description = _tool("oct_get_report_operation_status")["description"]
    assert "In-Progress" in description
    assert "Ready" in description
    assert "Invalid" in description
    assert "Completed" not in description


def test_report_definition_and_execute_ids_are_integers():
    assert _tool("oct_get_report_definition")["input_schema"]["properties"]["report_id"]["type"] == "integer"
    assert _tool("oct_execute_report")["input_schema"]["properties"]["report_id"]["type"] == "integer"


def test_export_notes_schema_asks_for_sheet_name_not_sheet_id():
    properties = _tool("oct_export_notes")["input_schema"]["properties"]
    assert "sheet_name" in properties
    assert "sheet_id" not in properties
    assert "not a UUID" in properties["sheet_name"]["description"]
