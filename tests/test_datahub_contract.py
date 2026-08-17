import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_get_collection_uses_canonical_integer_id(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"id": 123}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_get_collection(123)

    assert result == {"id": 123}
    assert calls == [("data-hub/v1/query/collections/123", None)]


@pytest.mark.anyio
async def test_collection_results_latest_sends_filter_offset_limit(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": [{"account": "4000"}]}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_get_collection_results(
        123,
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
async def test_collection_records_specific_integer_version_sends_query_controls(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    await dh_module.dh_get_collection_records(123, version=4, offset=5, limit=10)

    assert calls == [(
        "data-hub/v1/query/collections/123/versions/4/records",
        {"offset": 5, "limit": 10},
    )]


@pytest.mark.anyio
async def test_arbitrary_string_collection_version_fails_before_http(monkeypatch):
    called = False

    async def fake_get(path, params=None):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_get_collection_results(123, version="four")

    assert result["error"] == "invalid_collection_version"
    assert called is False


@pytest.mark.anyio
async def test_results_download_uses_integer_ids_and_optional_financial_hierarchy_filter(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"download_url": "https://example.test/results"}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_get_results_download_url(
        123, 4, filter="index[1] eq 'Revenue'"
    )

    assert result["download_url"].endswith("/results")
    assert calls == [(
        "data-hub/v1/query/collections/123/versions/4/results/download",
        {"filter": "index[1] eq 'Revenue'"},
    )]


@pytest.mark.anyio
async def test_custom_view_results_use_exact_path_and_controls(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": [{"entity": "GB01", "tax": 42}]}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_get_custom_view_results(
        123, 4, 9, offset=10, limit=25, all_columns=True
    )

    assert result["items"][0]["tax"] == 42
    assert calls == [(
        "data-hub/v1/query/collections/123/versions/4/custom-views/9/results",
        {"offset": 10, "limit": 25, "all_columns": True},
    )]


@pytest.mark.anyio
async def test_custom_view_results_download_uses_all_columns(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"download_url": "https://example.test/custom-view"}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_get_custom_view_results_download_url(
        123, 4, 9, all_columns=False
    )

    assert result["download_url"].endswith("/custom-view")
    assert calls == [(
        "data-hub/v1/query/collections/123/versions/4/custom-views/9/results/download",
        {"all_columns": False},
    )]


def test_query_collection_schemas_use_canonical_integer_ids():
    collection = _tool("dh_get_collection")
    assert collection["input_schema"]["properties"]["collection_id"]["type"] == "integer"

    for name in ("dh_get_collection_results", "dh_get_collection_records"):
        tool = _tool(name)
        props = tool["input_schema"]["properties"]
        assert set(props) == {"collection_id", "version", "filter", "offset", "limit"}
        assert tool["input_schema"]["required"] == ["collection_id"]
        assert props["collection_id"]["type"] == "integer"
        assert props["version"]["oneOf"] == [
            {"type": "string", "enum": ["latest"]},
            {"type": "integer"},
        ]
        assert props["version"]["default"] == "latest"
        assert "trial balance" in tool["description"].lower()
        assert "financial hierarchy" in props["filter"]["description"].lower()
        assert name in ALL_HANDLERS

    download = _tool("dh_get_results_download_url")
    download_props = download["input_schema"]["properties"]
    assert set(download_props) == {"collection_id", "version", "filter"}
    assert download["input_schema"]["required"] == ["collection_id", "version"]
    assert download_props["collection_id"]["type"] == "integer"
    assert download_props["version"]["type"] == "integer"
    assert "financial-hierarchy" in download_props["filter"]["description"].lower()
    assert "dh_get_results_download_url" in ALL_HANDLERS


def test_custom_view_query_tools_are_exact_and_read_only():
    results = _tool("dh_get_custom_view_results")
    props = results["input_schema"]["properties"]
    assert set(props) == {
        "collection_id", "version", "custom_view_id", "offset", "limit", "all_columns"
    }
    assert results["input_schema"]["required"] == [
        "collection_id", "version", "custom_view_id"
    ]
    assert props["collection_id"]["type"] == "integer"
    assert props["version"]["type"] == "integer"
    assert props["custom_view_id"]["type"] == "integer"
    assert props["all_columns"]["default"] is False
    assert results["authorization"]["risk"] == "read_only"

    download = _tool("dh_get_custom_view_results_download_url")
    download_props = download["input_schema"]["properties"]
    assert set(download_props) == {
        "collection_id", "version", "custom_view_id", "all_columns"
    }
    assert download["input_schema"]["required"] == [
        "collection_id", "version", "custom_view_id"
    ]
    assert download_props["all_columns"]["default"] is False
    assert download["authorization"]["risk"] == "read_only"

    assert "filter" not in props
    assert "filter" not in download_props
    assert "dh_get_custom_view_results" in ALL_HANDLERS
    assert "dh_get_custom_view_results_download_url" in ALL_HANDLERS
