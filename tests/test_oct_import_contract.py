import pytest

import tools.onesource as oct_module
from tools import ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_single_cell_import_uses_documented_payload_without_workbook_id(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"importId": "op-1"}

    monkeypatch.setattr(oct_module, "_oct_post", fake_post)

    line_items = [{
        "entityId": "entity-1",
        "sheetContext": "Income Statement",
        "cellContext": "TurnoverCurrentYear",
        "cellContextType": "Range Name",
        "cellValue": 500000,
    }]
    result = await oct_module.oct_single_cell_import(
        "dataset-1",
        line_items,
        protect="yes",
        source_value="ERP",
        source_currency="GBP",
    )

    assert result == {"importId": "op-1"}
    assert calls == [(
        "imports",
        {
            "datasetId": "dataset-1",
            "singleCellsImport": True,
            "lineItems": line_items,
            "protect": "yes",
            "sourceValue": "ERP",
            "sourceCurrency": "GBP",
        },
    )]


@pytest.mark.anyio
async def test_single_cell_import_rejects_legacy_range_name_value_shape(monkeypatch):
    called = False

    async def fake_post(path, body):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(oct_module, "_oct_post", fake_post)

    result = await oct_module.oct_single_cell_import(
        "dataset-1", [{"rangeName": "A1", "value": 10}]
    )

    assert "unsupported fields" in result["error"]
    assert called is False


def test_single_cell_runtime_schema_matches_required_api_fields():
    tool = _tool("oct_single_cell_import")
    props = tool["input_schema"]["properties"]

    assert "workbook_id" not in props
    assert "cells" not in props
    assert set(tool["input_schema"]["required"]) == {"dataset_id", "line_items"}
    item = props["line_items"]["items"]
    assert set(item["required"]) == {
        "entityId", "sheetContext", "cellContext", "cellContextType", "cellValue"
    }
    assert item["properties"]["cellContextType"]["enum"] == ["Range Name", "XML Name"]


def test_block_import_schema_exposes_routing_mode_and_context_guidance():
    tool = _tool("oct_post_import")
    props = tool["input_schema"]["properties"]

    assert "import_based_on" in props
    assert props["import_based_on"]["default"] == "Target"
    assert "SheetContext" in tool["description"]
    assert "UniqueSheetId" in tool["description"]
    assert "mapping" in tool["description"].lower()


def test_import_metadata_schema_exposes_routing_mode():
    tool = _tool("oct_get_import_metadata")
    props = tool["input_schema"]["properties"]

    assert "import_based_on" in props
    assert props["import_based_on"]["default"] == "Target"
    assert "UniqueSheetId" in tool["description"]
    assert "RowColContext" in tool["description"]
