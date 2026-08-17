import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_create_template_preserves_live_proven_body_with_integer_blueprint(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": "template-1"}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)

    mappings = [{"name": "account_code", "type": "string", "blueprint_pos": 0}]
    result = await dh_module.dh_create_template(
        "TB import",
        46,
        mappings,
        blueprint_version=5,
        delimiter=";",
        source_type="DELIMITED",
        offset=2,
        ignore_blank=True,
    )

    assert result == {"id": "template-1"}
    assert calls == [(
        "data-hub/v1/templates",
        {
            "name": "TB import",
            "blueprint": {"id": 46, "version": 5},
            "source": {"type": "DELIMITED", "delimiter": ";"},
            "pipeline": [
                {"offset": 2},
                {"ignore_blank": True},
                {"identify": mappings},
            ],
        },
    )]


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


def test_create_template_schema_uses_integer_blueprint_reference():
    tool = _tool("dh_create_template")
    props = tool["input_schema"]["properties"]

    assert set(props) == {
        "name", "blueprint_id", "blueprint_version", "column_mappings",
        "delimiter", "source_type", "offset", "ignore_blank"
    }
    assert tool["input_schema"]["required"] == ["name", "blueprint_id", "column_mappings"]
    assert props["blueprint_id"]["type"] == "integer"
    assert props["blueprint_version"]["type"] == "integer"
    assert props["blueprint_version"]["default"] == 1
    assert props["delimiter"]["default"] == ","
    assert props["source_type"]["default"] == "DELIMITED"
    assert props["offset"]["default"] == 1
    assert props["ignore_blank"]["default"] is False
    assert "confirmation" in tool["description"].lower()
    assert "dh_create_template" in ALL_HANDLERS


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
