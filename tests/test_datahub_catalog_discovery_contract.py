import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("handler_name", "path", "default_limit"),
    [
        ("dh_list_collections", "data-hub/v1/query/collections", 200),
        ("dh_list_collections_all", "data-hub/v1/collections", 100),
        ("dh_list_blueprints", "data-hub/v1/blueprints", 100),
        ("dh_list_templates", "data-hub/v1/templates", 100),
    ],
)
async def test_catalog_discovery_uses_canonical_query_controls(monkeypatch, handler_name, path, default_limit):
    calls = []

    async def fake_get(actual_path, params=None):
        calls.append((actual_path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await getattr(dh_module, handler_name)(
        filter="name eq 'FY25'", sort="name asc", offset=25, limit=40
    )

    assert result == {"items": []}
    assert calls == [(
        path,
        {"offset": 25, "limit": 40, "filter": "name eq 'FY25'", "sort": "name asc"},
    )]
    assert _tool(handler_name)["input_schema"]["properties"]["limit"]["default"] == default_limit


def test_catalog_discovery_schemas_are_canonical_and_read_only():
    for name in (
        "dh_list_collections",
        "dh_list_collections_all",
        "dh_list_blueprints",
        "dh_list_templates",
    ):
        tool = _tool(name)
        props = tool["input_schema"]["properties"]
        assert set(props) == {"filter", "sort", "offset", "limit"}
        assert props["offset"]["minimum"] == 0
        assert props["limit"]["minimum"] == 1
        assert name in ALL_HANDLERS
        assert tool.get("authorization", {}).get("risk") != "externally_consequential"
