import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_create_query_comparison_uses_exact_canonical_body(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": "cmp-1"}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)

    selected = {
        "source": "DATAHUB_TOPIC",
        "name": "TB source",
        "key": "5eed28cee5d5882c0bbefe5c",
        "index_columns": [0, 1],
        "compare_columns": [2, 3],
        "context_columns": [4],
    }
    compared = {
        "source": "DATAHUB_COLLECTION_VERSION",
        "name": "TB target",
        "key": "6:3",
        "index_columns": [0, 1],
        "compare_columns": [2, 3],
        "context_columns": [4],
    }

    result = await dh_module.dh_create_query_comparison("STAGED", selected, compared)

    assert result == {"id": "cmp-1"}
    assert calls == [(
        "data-hub/v1/query/v2/comparisons",
        {"status": "STAGED", "selected": selected, "compared": compared},
    )]


@pytest.mark.anyio
async def test_update_query_comparison_status_is_status_only(monkeypatch):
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

    result = await dh_module.dh_update_query_comparison_status("cmp-1", "STARTED")

    assert result == {"success": True, "status": 204}
    assert captured == {
        "url": "https://example.test/data-hub/v1/query/v2/comparisons/cmp-1",
        "json": {"status": "STARTED"},
    }


def test_query_comparison_write_schemas_match_canonical_dtos():
    create_tool = _tool("dh_create_query_comparison")
    create_props = create_tool["input_schema"]["properties"]
    assert set(create_props) == {"status", "selected", "compared"}
    assert create_props["status"]["enum"] == ["STAGED", "STARTED", "PROCESSING", "COMPLETE"]

    for side in ("selected", "compared"):
        schema = create_props[side]
        assert schema["required"] == ["source", "name", "key"]
        assert schema["properties"]["source"]["enum"] == [
            "DATAHUB_TOPIC", "DATAHUB_COLLECTION_VERSION"
        ]
        assert set(schema["properties"]) == {
            "source", "name", "key", "index_columns", "compare_columns", "context_columns"
        }
        assert schema["additionalProperties"] is False

    update_tool = _tool("dh_update_query_comparison_status")
    update_props = update_tool["input_schema"]["properties"]
    assert set(update_props) == {"comparison_id", "status"}
    assert update_tool["input_schema"]["required"] == ["comparison_id", "status"]
    assert update_props["status"]["enum"] == ["STAGED", "STARTED", "PROCESSING", "COMPLETE"]

    for name in ("dh_create_query_comparison", "dh_update_query_comparison_status"):
        tool = _tool(name)
        assert tool["authorization"]["risk"] == "externally_consequential"
        assert "confirmation" in tool["description"].lower()
        assert name in ALL_HANDLERS
