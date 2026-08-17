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
