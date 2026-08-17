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


@pytest.mark.anyio
async def test_create_xlsx_preview_sends_only_supplied_canonical_fields(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": 77}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)

    result = await dh_module.dh_create_xlsx_preview(
        "ing-1", worksheet_index=0, cell_range="A1:F20"
    )

    assert result == {"id": 77}
    assert calls == [(
        "data-hub/v1/ingest/extensions/readers/xlsx-ingestions/ing-1/previews",
        {"worksheet_index": 0, "cell_range": "A1:F20"},
    )]


@pytest.mark.anyio
async def test_create_xlsx_preview_allows_canonical_empty_request(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": 78}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)

    await dh_module.dh_create_xlsx_preview("ing-1")

    assert calls == [(
        "data-hub/v1/ingest/extensions/readers/xlsx-ingestions/ing-1/previews",
        {},
    )]


@pytest.mark.anyio
async def test_get_xlsx_preview_and_records_use_canonical_paths(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []} if path.endswith("/records") else {"id": 77, "status": "READY"}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    preview = await dh_module.dh_get_xlsx_preview(77)
    records = await dh_module.dh_get_xlsx_preview_records(77, offset=10, limit=5)

    assert preview["id"] == 77
    assert records == {"items": []}
    assert calls == [
        ("data-hub/v1/ingest/extensions/readers/xlsx-ingestions/previews/77", None),
        (
            "data-hub/v1/ingest/extensions/readers/xlsx-ingestions/previews/77/records",
            {"offset": 10, "limit": 5},
        ),
    ]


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


def test_xlsx_preview_schemas_match_canonical_request_and_risk():
    create = _tool("dh_create_xlsx_preview")
    props = create["input_schema"]["properties"]
    assert set(props) == {
        "ingestion_id", "worksheet_index", "worksheet_name", "named_range", "cell_range"
    }
    assert create["input_schema"]["required"] == ["ingestion_id"]
    assert create["authorization"]["risk"] == "externally_consequential"
    assert "confirmation" in create["description"].lower()

    get_preview = _tool("dh_get_xlsx_preview")
    assert get_preview["input_schema"]["required"] == ["preview_id"]
    assert get_preview.get("authorization", {}).get("risk") != "externally_consequential"

    records = _tool("dh_get_xlsx_preview_records")
    record_props = records["input_schema"]["properties"]
    assert set(record_props) == {"preview_id", "offset", "limit"}
    assert records.get("authorization", {}).get("risk") != "externally_consequential"

    for name in ("dh_create_xlsx_preview", "dh_get_xlsx_preview", "dh_get_xlsx_preview_records"):
        assert name in ALL_HANDLERS
