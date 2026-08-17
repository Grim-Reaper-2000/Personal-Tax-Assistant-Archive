import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_list_files_uses_canonical_query_controls(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_list_files(
        filter="name eq 'FY25.csv'", sort="created_at desc", offset=25, limit=25
    )

    assert result == {"items": []}
    assert calls == [(
        "data-hub/v1/ingest/files",
        {"offset": 25, "limit": 25, "filter": "name eq 'FY25.csv'", "sort": "created_at desc"},
    )]


@pytest.mark.anyio
async def test_create_extraction_uses_canonical_post_extracts_request(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": 102}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)

    result = await dh_module.dh_create_extraction(
        name="SAP FY25 extract",
        arguments={"companyCode": "1000", "ledger": "0L"},
        year=2025,
        period=12,
        integration_id=7,
    )

    assert result == {"id": 102}
    assert calls == [(
        "data-hub/v1/ingest/extractions",
        {
            "name": "SAP FY25 extract",
            "arguments": {"companyCode": "1000", "ledger": "0L"},
            "year": 2025,
            "period": 12,
            "integration_id": 7,
        },
    )]


@pytest.mark.anyio
async def test_create_extraction_omits_unsupplied_optional_fields(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": 103}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)

    await dh_module.dh_create_extraction(name="Minimal extract", arguments={"companyCode": "1000"})

    assert calls == [(
        "data-hub/v1/ingest/extractions",
        {"name": "Minimal extract", "arguments": {"companyCode": "1000"}},
    )]


@pytest.mark.anyio
async def test_upload_json_records_sends_raw_array_to_json_save(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"status": "READY"}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)
    records = [
        {"account": "4000", "balance": 1250.5},
        {"account": "5000", "balance": -220.0},
    ]

    result = await dh_module.dh_upload_json_records(42, records)

    assert result == {"status": "READY"}
    assert calls == [("data-hub/v1/ingest/files/42/json-save", records)]
    assert calls[0][1] is records


@pytest.mark.anyio
async def test_upload_json_records_rejects_empty_or_non_object_records(monkeypatch):
    called = False

    async def fake_post(path, body):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)

    empty = await dh_module.dh_upload_json_records(42, [])
    invalid = await dh_module.dh_upload_json_records(42, [{"ok": True}, "not-an-object"])

    assert empty["error"] == "empty_records"
    assert invalid["error"] == "invalid_records"
    assert called is False


@pytest.mark.anyio
async def test_update_file_metadata_uses_only_canonical_patch_fields(monkeypatch):
    captured = {}

    class FakeResponse:
        is_success = True
        status_code = 204
        text = ""
        def json(self):
            raise ValueError("no body")

    class FakeClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def patch(self, url, headers, json, timeout):
            captured.update({"url": url, "json": json})
            return FakeResponse()

    async def fake_token():
        return "token"

    monkeypatch.setattr(dh_module, "_get_dh_token", fake_token)
    monkeypatch.setattr(dh_module, "_dh_base", lambda: "https://example.test")
    monkeypatch.setattr(dh_module.httpx, "AsyncClient", lambda *a, **k: FakeClient())

    result = await dh_module.dh_update_file_metadata(
        42, name="FY25.csv", delimiter="|", year=2025, period=12
    )

    assert result == {"success": True, "status": 204}
    assert captured == {
        "url": "https://example.test/data-hub/v1/ingest/files/42",
        "json": {"name": "FY25.csv", "delimiter": "|", "year": 2025, "period": 12},
    }


@pytest.mark.anyio
async def test_update_file_metadata_rejects_empty_or_invalid_delimiter_before_http(monkeypatch):
    called = False

    class ShouldNotCreateClient:
        def __init__(self, *args, **kwargs):
            nonlocal called
            called = True

    monkeypatch.setattr(dh_module.httpx, "AsyncClient", ShouldNotCreateClient)

    empty = await dh_module.dh_update_file_metadata(42)
    bad_delimiter = await dh_module.dh_update_file_metadata(42, delimiter="||||")

    assert empty["error"] == "no_file_metadata_fields"
    assert bad_delimiter["error"] == "invalid_delimiter"
    assert called is False


def test_create_extraction_schema_removes_phantom_collection_fields():
    tool = _tool("dh_create_extraction")
    props = tool["input_schema"]["properties"]
    assert set(props) == {"name", "arguments", "year", "period", "integration_id"}
    assert tool["input_schema"]["required"] == ["name", "arguments"]
    assert "collection_id" not in props
    assert "filters" not in props
    assert "dh_list_integrations" in tool["description"]
    assert "confirmation" in tool["description"].lower()
    assert "dh_create_extraction" in ALL_HANDLERS


def test_file_discovery_schema_is_canonical_and_read_only():
    tool = _tool("dh_list_files")
    props = tool["input_schema"]["properties"]
    assert set(props) == {"filter", "sort", "offset", "limit"}
    assert props["offset"]["minimum"] == 0
    assert props["limit"]["minimum"] == 1
    assert tool.get("authorization", {}).get("risk") != "externally_consequential"
    assert "dh_list_files" in ALL_HANDLERS


def test_json_ingest_schema_is_canonical_and_consequential():
    tool = _tool("dh_upload_json_records")
    props = tool["input_schema"]["properties"]
    assert set(props) == {"file_id", "records"}
    assert tool["input_schema"]["required"] == ["file_id", "records"]
    assert props["file_id"]["type"] == "integer"
    assert props["records"]["type"] == "array"
    assert props["records"]["minItems"] == 1
    assert props["records"]["items"]["type"] == "object"
    assert "raw json request array" in props["records"]["description"].lower()
    assert "confirmation" in tool["description"].lower()
    assert tool["authorization"]["risk"] == "externally_consequential"
    assert "dh_upload_json_records" in ALL_HANDLERS


def test_file_metadata_schema_is_exact_and_consequential():
    tool = _tool("dh_update_file_metadata")
    props = tool["input_schema"]["properties"]
    assert set(props) == {"file_id", "name", "delimiter", "year", "period"}
    assert tool["input_schema"]["required"] == ["file_id"]
    assert props["file_id"]["type"] == "integer"
    assert props["delimiter"]["maxLength"] == 3
    assert tool["authorization"]["risk"] == "externally_consequential"
    assert "confirmation" in tool["description"].lower()
    assert "dh_update_file_metadata" in ALL_HANDLERS
