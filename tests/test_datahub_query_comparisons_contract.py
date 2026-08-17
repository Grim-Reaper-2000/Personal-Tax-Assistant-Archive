import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_list_query_comparisons_uses_canonical_query_controls(monkeypatch):
    calls = []
    async def fake_get(path, params=None):
        calls.append((path, params)); return {"items": []}
    monkeypatch.setattr(dh_module, "_dh_get", fake_get)
    result = await dh_module.dh_list_query_comparisons(filter="status eq 'READY'", sort="name asc", offset=20, limit=50)
    assert result == {"items": []}
    assert calls == [("data-hub/v1/query/v2/comparisons", {"offset": 20, "limit": 50, "filter": "status eq 'READY'", "sort": "name asc"})]


@pytest.mark.anyio
async def test_get_query_comparison_uses_canonical_id_path(monkeypatch):
    calls = []
    async def fake_get(path, params=None):
        calls.append((path, params)); return {"id": "cmp-1"}
    monkeypatch.setattr(dh_module, "_dh_get", fake_get)
    result = await dh_module.dh_get_query_comparison("cmp-1")
    assert result == {"id": "cmp-1"}
    assert calls == [("data-hub/v1/query/v2/comparisons/cmp-1", None)]


@pytest.mark.anyio
async def test_get_query_comparison_results_uses_filter_and_pagination(monkeypatch):
    calls = []
    async def fake_get(path, params=None):
        calls.append((path, params)); return {"items": [{"status": "DIFFERENT"}]}
    monkeypatch.setattr(dh_module, "_dh_get", fake_get)
    result = await dh_module.dh_get_query_comparison_results("cmp-1", filter="status eq 'DIFFERENT'", offset=100, limit=25)
    assert result["items"][0]["status"] == "DIFFERENT"
    assert calls == [("data-hub/v1/query/v2/comparisons/cmp-1/results", {"offset": 100, "limit": 25, "filter": "status eq 'DIFFERENT'"})]


@pytest.mark.anyio
async def test_get_query_comparison_download_uses_canonical_path(monkeypatch):
    calls = []
    async def fake_get(path, params=None):
        calls.append((path, params)); return {"download_url": "https://download.example.test/cmp-1.csv"}
    monkeypatch.setattr(dh_module, "_dh_get", fake_get)
    result = await dh_module.dh_get_query_comparison_download("cmp-1")
    assert result["download_url"].endswith("cmp-1.csv")
    assert calls == [("data-hub/v1/query/v2/comparisons/cmp-1/download", None)]


def test_query_comparison_tools_are_read_only_and_canonical():
    assert set(_tool("dh_list_query_comparisons")["input_schema"]["properties"]) == {"filter", "sort", "offset", "limit"}
    for name in ("dh_get_query_comparison", "dh_get_query_comparison_results", "dh_get_query_comparison_download"):
        tool = _tool(name)
        assert tool["input_schema"]["properties"]["comparison_id"]["minLength"] == 1
        assert name in ALL_HANDLERS
        assert tool.get("authorization", {}).get("risk") != "externally_consequential"
    assert "download url" in _tool("dh_get_query_comparison_download")["description"].lower()
