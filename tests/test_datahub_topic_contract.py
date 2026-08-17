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
    text = ""

    def __init__(self, json_body=None, status_code=204):
        self.json_body = json_body
        self.status_code = status_code

    def json(self):
        if self.json_body is None:
            raise ValueError("no body")
        return self.json_body


class _FakeClient:
    def __init__(self, captured):
        self.captured = captured

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def patch(self, url, headers, json, timeout):
        self.captured.append(("PATCH", url, {}, json))
        return _FakeResponse()

    async def post(self, url, headers, params, json, timeout):
        self.captured.append(("POST", url, params, json))
        return _FakeResponse({"id": "task-123"}, status_code=200)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("handler_name", "args", "path", "params"),
    [
        (
            "dh_list_topics",
            {"filter": "name eq 'FY25 TB'", "sort": "created_at desc", "offset": 10, "limit": 25},
            "data-hub/v1/topics",
            {"offset": 10, "limit": 25, "filter": "name eq 'FY25 TB'", "sort": "created_at desc"},
        ),
        (
            "dh_get_topic_records",
            {"topic_id": "topic-a", "filter": "status eq 'UNAVAILABLE'", "sort": "number asc", "offset": 20, "limit": 10},
            "data-hub/v1/topics/topic-a/records",
            {"offset": 20, "limit": 10, "filter": "status eq 'UNAVAILABLE'", "sort": "number asc"},
        ),
        (
            "dh_get_topic_unavailable_values",
            {"topic_id": "topic-a", "offset": 5, "limit": 15},
            "data-hub/v1/topics/topic-a/records/unavailable-values",
            {"offset": 5, "limit": 15},
        ),
        (
            "dh_list_topic_download_tasks",
            {"topic_id": "topic-a", "offset": 0, "limit": 200},
            "data-hub/v1/topics/topic-a/tasks/download",
            {"offset": 0, "limit": 200},
        ),
    ],
)
async def test_topic_paginated_reads_use_canonical_paths(monkeypatch, handler_name, args, path, params):
    calls = []

    async def fake_get(actual_path, params=None):
        calls.append((actual_path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)
    assert await getattr(dh_module, handler_name)(**args) == {"items": []}
    assert calls == [(path, params)]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("handler_name", "args", "path"),
    [
        ("dh_get_topic", {"topic_id": "topic-a"}, "data-hub/v1/topics/topic-a"),
        ("dh_get_topic_columns", {"topic_id": "topic-a"}, "data-hub/v1/topics/topic-a/columns"),
        (
            "dh_get_topic_download_status",
            {"topic_id": "topic-a", "task_id": "task-123"},
            "data-hub/v1/topics/topic-a/tasks/download/task-123",
        ),
        (
            "dh_get_collection_version_download_task",
            {"collection_id": 6, "version": 3, "task_id": "task-123"},
            "data-hub/v1/6/versions/3/download/task/task-123",
        ),
    ],
)
async def test_detail_reads_use_canonical_paths(monkeypatch, handler_name, args, path):
    calls = []

    async def fake_get(actual_path, params=None):
        calls.append((actual_path, params))
        return {"id": "result"}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)
    assert await getattr(dh_module, handler_name)(**args) == {"id": "result"}
    assert calls == [(path, None)]


@pytest.mark.anyio
async def test_visibility_and_recordset_rename_use_exact_patch_bodies(monkeypatch):
    captured = []

    async def fake_token():
        return "token"

    monkeypatch.setattr(dh_module, "_get_dh_token", fake_token)
    monkeypatch.setattr(dh_module, "_dh_base", lambda: "https://example.test")
    monkeypatch.setattr(dh_module.httpx, "AsyncClient", lambda *a, **k: _FakeClient(captured))

    assert await dh_module.dh_update_topic_visibility("topic-a", True) == {
        "success": True,
        "status": 204,
    }
    assert await dh_module.dh_rename_collection_recordset(6, 42, "SAP FY25") == {
        "success": True,
        "status": 204,
    }
    assert captured == [
        ("PATCH", "https://example.test/data-hub/v1/topics/topic-a", {}, {"is_hidden": True}),
        (
            "PATCH",
            "https://example.test/data-hub/v1/collections/6/recordsets/42",
            {},
            {"name": "SAP FY25"},
        ),
    ]


@pytest.mark.anyio
async def test_reprocess_uses_exact_dto_and_rejects_invalid_selection(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": "reprocess-task"}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)
    assert await dh_module.dh_reprocess_topic_records("topic-a", "4, 6, 25-30") == {
        "id": "reprocess-task"
    }
    invalid = await dh_module.dh_reprocess_topic_records("topic-a", "failed rows")
    assert calls == [("data-hub/v1/topics/topic-a/reprocess", {"records": "4,6,25-30"})]
    assert invalid["error"] == "invalid_record_selection"


@pytest.mark.anyio
async def test_topic_download_uses_exact_status_query_dto(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": "download-task"}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)
    statuses = ["READY", "UNAVAILABLE", "INVALID", "IGNORED"]
    assert await dh_module.dh_download_topic("topic-a", statuses) == {"id": "download-task"}
    invalid = await dh_module.dh_download_topic("topic-a", ["COMPLETE"])
    assert calls == [(
        "data-hub/v1/topics/topic-a/tasks/download",
        {"query": {"in": ["status", statuses]}},
    )]
    assert invalid["error"] == "invalid_topic_download_status"


@pytest.mark.anyio
async def test_selective_download_uses_exact_task_path_query_and_columns(monkeypatch):
    captured = []

    async def fake_token():
        return "token"

    monkeypatch.setattr(dh_module, "_get_dh_token", fake_token)
    monkeypatch.setattr(dh_module, "_dh_base", lambda: "https://example.test")
    monkeypatch.setattr(dh_module.httpx, "AsyncClient", lambda *a, **k: _FakeClient(captured))

    result = await dh_module.dh_create_collection_version_column_download(
        6, 3, ["account_code", "ending_balance", "account_code"], "XLSX"
    )
    assert result == {"id": "task-123"}
    assert captured == [(
        "POST",
        "https://example.test/data-hub/v1/6/versions/3/download/task",
        {"content_type": "xlsx"},
        {"columns": ["account_code", "ending_balance"]},
    )]


def test_topic_schemas_are_discovery_first_and_unique():
    expected = {
        "dh_list_topics": {"filter", "sort", "offset", "limit"},
        "dh_get_topic": {"topic_id"},
        "dh_get_topic_columns": {"topic_id"},
        "dh_get_topic_records": {"topic_id", "filter", "sort", "offset", "limit"},
        "dh_get_topic_unavailable_values": {"topic_id", "offset", "limit"},
        "dh_update_topic_visibility": {"topic_id", "is_hidden"},
        "dh_reprocess_topic_records": {"topic_id", "records"},
        "dh_download_topic": {"topic_id", "statuses"},
        "dh_list_topic_download_tasks": {"topic_id", "offset", "limit"},
        "dh_get_topic_download_status": {"topic_id", "task_id"},
    }
    for name, properties in expected.items():
        tool = _tool(name)
        assert set(tool["input_schema"]["properties"]) == properties
        assert name in ALL_HANDLERS
        assert sum(candidate["name"] == name for candidate in ALL_TOOLS) == 1

    status_items = _tool("dh_download_topic")["input_schema"]["properties"]["statuses"]["items"]
    assert status_items["enum"] == ["READY", "UNAVAILABLE", "INVALID", "IGNORED"]
    assert "never ask" in _tool("dh_list_topics")["description"].lower()
    assert "dh_list_topics" in _tool("dh_get_topic")["description"]
    assert "do not invent free-text" in _tool("dh_get_topic_records")["description"].lower()
    assert "never ask" in _tool("dh_get_topic_download_status")["description"].lower()


def test_writes_preserve_confirmation_and_collection_ids_are_integers():
    for name in (
        "dh_update_topic_visibility",
        "dh_reprocess_topic_records",
        "dh_download_topic",
        "dh_rename_collection_recordset",
        "dh_create_collection_version_column_download",
    ):
        tool = _tool(name)
        assert tool["authorization"]["risk"] == "externally_consequential"
        assert tool["authorization"]["approval_required"] is True
        assert "confirmation" in tool["description"].lower()

    rename = _tool("dh_rename_collection_recordset")["input_schema"]
    assert rename["required"] == ["collection_id", "recordset_id", "name"]
    assert rename["properties"]["collection_id"]["type"] == "integer"
    assert rename["properties"]["recordset_id"]["type"] == "integer"

    selective = _tool("dh_create_collection_version_column_download")["input_schema"]
    assert selective["required"] == ["collection_id", "version", "columns"]
    assert selective["properties"]["collection_id"]["type"] == "integer"
    assert selective["properties"]["version"]["type"] == "integer"
    assert selective["properties"]["content_type"]["enum"] == ["csv", "xlsx"]

    poll = _tool("dh_get_collection_version_download_task")
    assert poll["authorization"]["risk"] == "read_only"
    assert poll["input_schema"]["properties"]["collection_id"]["type"] == "integer"
    assert "never ask" in poll["description"].lower()
    assert _tool("dh_download_collection_version")["authorization"]["risk"] == "read_only"
