import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_update_template_uses_only_canonical_patch_fields(monkeypatch):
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
    monkeypatch.setattr(dh_module.httpx, "AsyncClient", lambda *args, **kwargs: FakeClient())

    pipeline = [{"offset": 1}, {"identify": [{"name": "account", "type": "string"}]}]
    source = {"type": "DELIMITED", "delimiter": ","}
    result = await dh_module.dh_update_template(
        "template-1",
        name="Updated",
        pipeline=pipeline,
        source=source,
        is_hidden=False,
    )

    assert result == {"success": True, "status": 204}
    assert captured == {
        "url": "https://example.test/data-hub/v1/templates/template-1",
        "json": {
            "name": "Updated",
            "pipeline": pipeline,
            "source": source,
            "is_hidden": False,
        },
    }


@pytest.mark.anyio
async def test_update_template_without_fields_fails_before_http(monkeypatch):
    called = False

    class ShouldNotCreateClient:
        def __init__(self, *args, **kwargs):
            nonlocal called
            called = True

    monkeypatch.setattr(dh_module.httpx, "AsyncClient", ShouldNotCreateClient)

    result = await dh_module.dh_update_template("template-1")

    assert result["error"] == "no_template_fields"
    assert called is False


def test_update_template_schema_removes_noncanonical_column_mappings():
    tool = _tool("dh_update_template")
    props = tool["input_schema"]["properties"]

    assert set(props) == {"template_id", "name", "pipeline", "source", "is_hidden"}
    assert "column_mappings" not in props
    assert tool["input_schema"]["required"] == ["template_id"]
    source_props = props["source"]["properties"]
    assert set(source_props) == {
        "type", "delimiter", "named_range", "worksheet_name", "worksheet_index", "cell_range"
    }
    assert "pipeline" in tool["description"].lower()
    assert "confirmation" in tool["description"].lower()
    assert "dh_update_template" in ALL_HANDLERS
