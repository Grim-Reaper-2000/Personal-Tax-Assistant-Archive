import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("handler_name", "path"),
    [
        ("dh_list_ingestions", "data-hub/v1/ingest/ingestions"),
        ("dh_list_integrations", "data-hub/v1/ingest/integrations"),
        ("dh_list_extractions", "data-hub/v1/ingest/extractions"),
    ],
)
async def test_ingest_discovery_uses_canonical_query_controls(monkeypatch, handler_name, path):
    calls = []

    async def fake_get(actual_path, params=None):
        calls.append((actual_path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await getattr(dh_module, handler_name)(
        filter="status eq 'COMPLETE'", sort="created_at desc", offset=50, limit=25
    )

    assert result == {"items": []}
    assert calls == [(
        path,
        {"offset": 50, "limit": 25, "filter": "status eq 'COMPLETE'", "sort": "created_at desc"},
    )]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("handler_name", "expected_path"),
    [
        (
            "dh_get_xlsx_named_ranges",
            "data-hub/v1/ingest/extensions/readers/xlsx-ingestions/ing-1/named-ranges",
        ),
        (
            "dh_get_xlsx_worksheets",
            "data-hub/v1/ingest/extensions/readers/xlsx-ingestions/ing-1/worksheets",
        ),
    ],
)
async def test_xlsx_structure_reads_use_canonical_paths(monkeypatch, handler_name, expected_path):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await getattr(dh_module, handler_name)("ing-1")

    assert result == {"items": []}
    assert calls == [(expected_path, None)]


@pytest.mark.anyio
async def test_delimited_ingestion_preview_uses_canonical_pagination(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": [["4000", "1250.50"]]}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_get_delimited_ingestion_records("ing-1", offset=20, limit=10)

    assert result["items"][0][0] == "4000"
    assert calls == [(
        "data-hub/v1/ingest/extensions/readers/delimited-ingestions/ing-1/records",
        {"offset": 20, "limit": 10},
    )]


def test_ingest_discovery_schemas_are_canonical_and_read_only():
    for name in ("dh_list_ingestions", "dh_list_integrations", "dh_list_extractions"):
        tool = _tool(name)
        props = tool["input_schema"]["properties"]
        assert set(props) == {"filter", "sort", "offset", "limit"}
        assert props["offset"]["minimum"] == 0
        assert props["limit"]["minimum"] == 1
        assert name in ALL_HANDLERS
        assert tool.get("authorization", {}).get("risk") != "externally_consequential"


def test_ingest_reader_tools_are_read_only_and_model_usable():
    for name in ("dh_get_xlsx_named_ranges", "dh_get_xlsx_worksheets"):
        tool = _tool(name)
        assert tool["input_schema"]["required"] == ["ingestion_id"]
        assert tool["input_schema"]["properties"]["ingestion_id"]["minLength"] == 1
        assert name in ALL_HANDLERS
        assert tool.get("authorization", {}).get("risk") != "externally_consequential"

    tool = _tool("dh_get_delimited_ingestion_records")
    props = tool["input_schema"]["properties"]
    assert set(props) == {"ingestion_id", "offset", "limit"}
    assert props["offset"]["minimum"] == 0
    assert props["limit"]["minimum"] == 1
    assert "dh_get_delimited_ingestion_records" in ALL_HANDLERS
    assert tool.get("authorization", {}).get("risk") != "externally_consequential"
