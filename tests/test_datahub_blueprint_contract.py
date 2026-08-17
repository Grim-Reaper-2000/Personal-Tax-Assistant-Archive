import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_create_blueprint_requires_columns_and_omits_unsupplied_type(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": 46, "version": 1}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)
    columns = [
        {"name": "account_code", "type": "string", "required": True, "ontology_id": 4},
        {"name": "ending_balance", "type": "currency", "required": True, "ontology_id": 5},
    ]

    result = await dh_module.dh_create_blueprint("Trial balance output", columns)

    assert result == {"id": 46, "version": 1}
    assert calls == [(
        "data-hub/v1/blueprints",
        {"name": "Trial balance output", "columns": columns},
    )]


@pytest.mark.anyio
async def test_create_blueprint_includes_optional_type_id(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": 47, "version": 1}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)

    await dh_module.dh_create_blueprint(
        "Typed blueprint",
        [{"name": "account", "type": "string"}],
        blueprint_type_id=2,
    )

    assert calls[0][1]["type_id"] == 2


@pytest.mark.anyio
async def test_list_custom_views_uses_integer_blueprint_id_and_query_controls(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_get_blueprint_custom_views(
        46, filter="name eq 'By account'", sort="name asc", offset=10, limit=25
    )

    assert result == {"items": []}
    assert calls == [(
        "data-hub/v1/blueprints/46/custom-views",
        {"offset": 10, "limit": 25, "filter": "name eq 'By account'", "sort": "name asc"},
    )]


@pytest.mark.anyio
async def test_create_custom_view_uses_integer_parent_and_canonical_body(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": 6}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)

    aggregation = [{"source_column": "balance", "name": "Total balance", "operator": "SUM"}]
    group_by = [{"source_column": "account_code"}]
    result = await dh_module.dh_create_blueprint_custom_view(
        46, "By account", aggregation, group_by
    )

    assert result == {"id": 6}
    assert calls == [(
        "data-hub/v1/blueprints/46/custom-views",
        {"name": "By account", "aggregation": aggregation, "group_by": group_by},
    )]


@pytest.mark.anyio
async def test_get_custom_view_uses_integer_ids(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"id": 6, "name": "By account"}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_get_blueprint_custom_view(46, 6)

    assert result["id"] == 6
    assert calls == [("data-hub/v1/blueprints/46/custom-views/6", None)]


def test_blueprint_tool_schemas_match_canonical_required_fields():
    create_tool = _tool("dh_create_blueprint")
    create_props = create_tool["input_schema"]["properties"]
    assert set(create_props) == {"name", "columns", "blueprint_type_id"}
    assert create_tool["input_schema"]["required"] == ["name", "columns"]
    column_props = create_props["columns"]["items"]["properties"]
    assert set(column_props) == {"name", "type", "required", "index", "ontology_id"}
    assert column_props["type"]["enum"] == ["currency", "date", "number", "string"]
    assert "confirmation" in create_tool["description"].lower()

    list_tool = _tool("dh_get_blueprint_custom_views")
    list_props = list_tool["input_schema"]["properties"]
    assert set(list_props) == {"blueprint_id", "filter", "sort", "offset", "limit"}
    assert list_props["blueprint_id"]["type"] == "integer"
    assert list_props["offset"]["minimum"] == 0
    assert list_props["limit"]["minimum"] == 1

    view_tool = _tool("dh_create_blueprint_custom_view")
    view_props = view_tool["input_schema"]["properties"]
    assert set(view_props) == {"blueprint_id", "name", "aggregation", "group_by"}
    assert view_props["blueprint_id"]["type"] == "integer"
    assert view_tool["input_schema"]["required"] == [
        "blueprint_id", "name", "aggregation", "group_by"
    ]
    assert "columns" not in view_props
    assert view_props["aggregation"]["items"]["required"] == [
        "source_column", "name", "operator"
    ]
    assert view_props["group_by"]["items"]["required"] == ["source_column"]
    assert "confirmation" in view_tool["description"].lower()

    get_tool = _tool("dh_get_blueprint_custom_view")
    get_props = get_tool["input_schema"]["properties"]
    assert set(get_props) == {"blueprint_id", "custom_view_id"}
    assert get_props["blueprint_id"]["type"] == "integer"
    assert get_props["custom_view_id"]["type"] == "integer"

    assert "dh_create_blueprint" in ALL_HANDLERS
    assert "dh_get_blueprint_custom_views" in ALL_HANDLERS
    assert "dh_create_blueprint_custom_view" in ALL_HANDLERS
    assert "dh_get_blueprint_custom_view" in ALL_HANDLERS
