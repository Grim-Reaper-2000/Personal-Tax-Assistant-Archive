import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


class _FakeResponse:
    is_success = True
    status_code = 204
    text = ""

    def json(self):
        raise ValueError("no body")


class _FakeClient:
    def __init__(self, captured):
        self.captured = captured

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def patch(self, url, headers, json, timeout):
        self.captured.append((url, json))
        return _FakeResponse()


@pytest.mark.anyio
async def test_update_collection_version_description_uses_canonical_body(monkeypatch):
    captured = []

    async def fake_token():
        return "token"

    monkeypatch.setattr(dh_module, "_get_dh_token", fake_token)
    monkeypatch.setattr(dh_module, "_dh_base", lambda: "https://example.test")
    monkeypatch.setattr(dh_module.httpx, "AsyncClient", lambda *a, **k: _FakeClient(captured))

    result = await dh_module.dh_update_collection_version_description(
        6, 3, "Adjusted after reconciliation"
    )

    assert result == {"success": True, "status": 204}
    assert captured == [(
        "https://example.test/data-hub/v1/collections/6/versions/3",
        {"version_description": "Adjusted after reconciliation"},
    )]


@pytest.mark.anyio
async def test_update_collection_column_sort_order_uses_canonical_items(monkeypatch):
    captured = []

    async def fake_token():
        return "token"

    monkeypatch.setattr(dh_module, "_get_dh_token", fake_token)
    monkeypatch.setattr(dh_module, "_dh_base", lambda: "https://example.test")
    monkeypatch.setattr(dh_module.httpx, "AsyncClient", lambda *a, **k: _FakeClient(captured))

    items = [
        {"name": "account_code", "sort_order": 1},
        {"name": "ending_balance", "sort_order": 2},
    ]
    result = await dh_module.dh_update_collection_column_sort_order(6, 3, items)

    assert result == {"success": True, "status": 204}
    assert captured == [(
        "https://example.test/data-hub/v1/collections/6/versions/3/columns",
        {"items": items},
    )]


@pytest.mark.anyio
async def test_column_sort_order_rejects_duplicate_names_or_positions_before_http(monkeypatch):
    called = False

    class ShouldNotCreateClient:
        def __init__(self, *args, **kwargs):
            nonlocal called
            called = True

    monkeypatch.setattr(dh_module.httpx, "AsyncClient", ShouldNotCreateClient)

    duplicate_name = await dh_module.dh_update_collection_column_sort_order(
        6, 3,
        [
            {"name": "account_code", "sort_order": 1},
            {"name": "account_code", "sort_order": 2},
        ],
    )
    duplicate_order = await dh_module.dh_update_collection_column_sort_order(
        6, 3,
        [
            {"name": "account_code", "sort_order": 1},
            {"name": "ending_balance", "sort_order": 1},
        ],
    )

    assert duplicate_name["error"] == "duplicate_sort_order"
    assert duplicate_order["error"] == "duplicate_sort_order"
    assert called is False


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("handler_name", "args", "path", "params"),
    [
        (
            "dh_get_collection_columns",
            {"collection_id": 6, "offset": 10, "limit": 25},
            "data-hub/v1/collections/6/columns",
            {"offset": 10, "limit": 25},
        ),
        (
            "dh_get_collection_version_columns",
            {"collection_id": 6, "version": 3, "offset": 10, "limit": 25},
            "data-hub/v1/collections/6/versions/3/columns",
            {"offset": 10, "limit": 25},
        ),
        (
            "dh_get_admin_collection_records",
            {"collection_id": 6, "filter": "topic_id eq 'abc'", "offset": 20, "limit": 10},
            "data-hub/v1/collections/6/records",
            {"offset": 20, "limit": 10, "filter": "topic_id eq 'abc'"},
        ),
        (
            "dh_get_collection_version_records",
            {"collection_id": 6, "version": 3, "filter": "topic_id eq 'abc'", "offset": 20, "limit": 10},
            "data-hub/v1/collections/6/versions/3/records",
            {"offset": 20, "limit": 10, "filter": "topic_id eq 'abc'"},
        ),
        (
            "dh_get_collection_recordsets",
            {"collection_id": 6, "filter": "status eq 'Complete'", "sort": "name asc", "offset": 5, "limit": 15},
            "data-hub/v1/collections/6/recordsets",
            {"offset": 5, "limit": 15, "filter": "status eq 'Complete'", "sort": "name asc"},
        ),
        (
            "dh_get_collection_version_recordsets",
            {"collection_id": 6, "version": 3, "filter": "status eq 'Complete'", "sort": "name asc", "offset": 5, "limit": 15},
            "data-hub/v1/collections/6/versions/3/recordsets",
            {"offset": 5, "limit": 15, "filter": "status eq 'Complete'", "sort": "name asc"},
        ),
    ],
)
async def test_collection_inspection_reads_use_canonical_paths(monkeypatch, handler_name, args, path, params):
    calls = []

    async def fake_get(actual_path, params=None):
        calls.append((actual_path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)
    result = await getattr(dh_module, handler_name)(**args)

    assert result == {"items": []}
    assert calls == [(path, params)]


@pytest.mark.anyio
async def test_collection_download_exposes_only_canonical_content_types(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"download_url": "https://example.test/file"}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_download_collection_version(6, 3, "XLSX")
    invalid = await dh_module.dh_download_collection_version(6, 3, "pdf")

    assert result["download_url"].endswith("/file")
    assert calls == [(
        "data-hub/v1/collections/6/versions/3/download",
        {"content_type": "xlsx"},
    )]
    assert invalid["error"] == "invalid_content_type"
    assert len(calls) == 1


def test_collection_metadata_tool_schemas_are_exact_and_consequential():
    description_tool = _tool("dh_update_collection_version_description")
    description_props = description_tool["input_schema"]["properties"]
    assert set(description_props) == {"collection_id", "version", "version_description"}
    assert description_props["collection_id"]["type"] == "integer"
    assert description_props["version"]["type"] == "integer"
    assert description_tool["authorization"]["risk"] == "externally_consequential"

    sort_tool = _tool("dh_update_collection_column_sort_order")
    sort_props = sort_tool["input_schema"]["properties"]
    assert set(sort_props) == {"collection_id", "version", "items"}
    item_schema = sort_props["items"]["items"]
    assert set(item_schema["properties"]) == {"name", "sort_order"}
    assert item_schema["required"] == ["name", "sort_order"]
    assert item_schema["additionalProperties"] is False
    assert sort_tool["authorization"]["risk"] == "externally_consequential"

    assert "dh_update_collection_version_description" in ALL_HANDLERS
    assert "dh_update_collection_column_sort_order" in ALL_HANDLERS


def test_collection_inspection_schemas_are_read_only_and_distinct_from_query_service():
    expected = {
        "dh_get_collection_columns": {"collection_id", "offset", "limit"},
        "dh_get_collection_version_columns": {"collection_id", "version", "offset", "limit"},
        "dh_get_admin_collection_records": {"collection_id", "filter", "offset", "limit"},
        "dh_get_collection_version_records": {"collection_id", "version", "filter", "offset", "limit"},
        "dh_get_collection_recordsets": {"collection_id", "filter", "sort", "offset", "limit"},
        "dh_get_collection_version_recordsets": {"collection_id", "version", "filter", "sort", "offset", "limit"},
        "dh_download_collection_version": {"collection_id", "version", "content_type"},
    }
    for name, properties in expected.items():
        tool = _tool(name)
        assert set(tool["input_schema"]["properties"]) == properties
        assert name in ALL_HANDLERS
        assert tool.get("authorization", {}).get("risk") != "externally_consequential"

    assert _tool("dh_get_collection_records")["description"] != _tool("dh_get_admin_collection_records")["description"]
    assert _tool("dh_download_collection_version")["input_schema"]["properties"]["content_type"]["enum"] == ["csv", "xlsx"]
