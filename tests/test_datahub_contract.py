import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_collection_results_latest_sends_filter_offset_limit(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": [{"account": "4000"}]}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_get_collection_results(
        "123",
        filter="index[1] eq 'Revenue'",
        offset=20,
        limit=75,
    )

    assert result == {"items": [{"account": "4000"}]}
    assert calls == [(
        "data-hub/v1/query/collections/123/results",
        {"offset": 20, "limit": 75, "filter": "index[1] eq 'Revenue'"},
    )]


@pytest.mark.anyio
async def test_collection_records_specific_version_sends_query_controls(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    await dh_module.dh_get_collection_records("123", version="4", offset=5, limit=10)

    assert calls == [(
        "data-hub/v1/query/collections/123/versions/4/records",
        {"offset": 5, "limit": 10},
    )]


def test_collection_result_and_record_schemas_expose_canonical_query_controls():
    for name in ("dh_get_collection_results", "dh_get_collection_records"):
        tool = _tool(name)
        props = tool["input_schema"]["properties"]
        assert set(props) == {"collection_id", "version", "filter", "offset", "limit"}
        assert tool["input_schema"]["required"] == ["collection_id"]
        assert "trial balance" in tool["description"].lower()
        assert "financial-hierarchy" in props["filter"]["description"].lower()
        assert name in ALL_HANDLERS
