import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_template_revisions_use_canonical_discovery_controls(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)
    result = await dh_module.dh_get_template_revisions(
        "tpl-1", filter="name eq 'FY25'", sort="revision desc", offset=10, limit=25
    )

    assert result == {"items": []}
    assert calls == [(
        "data-hub/v1/templates/tpl-1/revisions",
        {"offset": 10, "limit": 25, "filter": "name eq 'FY25'", "sort": "revision desc"},
    )]


@pytest.mark.anyio
async def test_collection_versions_use_canonical_pagination(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)
    result = await dh_module.dh_list_collection_versions(42, offset=20, limit=15)

    assert result == {"items": []}
    assert calls == [(
        "data-hub/v1/collections/42/versions",
        {"offset": 20, "limit": 15},
    )]


def test_template_history_schemas_use_canonical_controls_and_revision_type():
    revisions = _tool("dh_get_template_revisions")
    props = revisions["input_schema"]["properties"]
    assert set(props) == {"template_id", "filter", "sort", "offset", "limit"}
    assert revisions["input_schema"]["required"] == ["template_id"]
    assert props["offset"]["minimum"] == 0
    assert props["limit"]["minimum"] == 1
    assert revisions.get("authorization", {}).get("risk") != "externally_consequential"

    revision = _tool("dh_get_template_revision")
    assert revision["input_schema"]["properties"]["revision_id"]["type"] == "integer"
    assert "dh_get_template_revisions" in ALL_HANDLERS
    assert "dh_get_template_revision" in ALL_HANDLERS


def test_collection_history_schemas_use_canonical_integer_ids_and_pagination():
    versions = _tool("dh_list_collection_versions")
    props = versions["input_schema"]["properties"]
    assert set(props) == {"collection_id", "offset", "limit"}
    assert versions["input_schema"]["required"] == ["collection_id"]
    assert props["collection_id"]["type"] == "integer"
    assert props["offset"]["minimum"] == 0
    assert props["limit"]["minimum"] == 1
    assert versions.get("authorization", {}).get("risk") != "externally_consequential"

    version = _tool("dh_get_collection_version")
    assert version["input_schema"]["properties"]["collection_id"]["type"] == "integer"
    assert version["input_schema"]["properties"]["version"]["type"] == "integer"
    assert "dh_list_collection_versions" in ALL_HANDLERS
    assert "dh_get_collection_version" in ALL_HANDLERS
