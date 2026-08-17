import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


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

    await dh_module.dh_create_extraction(
        name="Minimal extract",
        arguments={"companyCode": "1000"},
    )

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
