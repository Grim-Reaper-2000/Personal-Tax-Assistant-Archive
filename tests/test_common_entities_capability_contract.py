import pytest

import tools.common_entities as ce_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


def _props(name: str) -> dict:
    return _tool(name)["input_schema"]["properties"]


@pytest.mark.anyio
async def test_entity_latest_and_version_writes_share_exact_entity_base_bodies(monkeypatch):
    calls = []

    async def fake_put(path, body):
        calls.append(("PUT", path, body))
        return {"ok": True}

    async def fake_post(path, body):
        calls.append(("POST", path, body))
        return {"ok": True}

    monkeypatch.setattr(ce_module, "_ce_put", fake_put)
    monkeypatch.setattr(ce_module, "_ce_post", fake_post)

    fields = {
        "name": "Example Holdings",
        "country": "United Kingdom",
        "effective_date": "2026-01-01",
        "dba_name": "Example Trading",
        "related_apps": ["NextGenCalendar", "CorporateTax"],
    }
    await ce_module.ce_update_entity(entity_id="entity-7", **fields)
    await ce_module.ce_create_entity_version(entity_id="entity-7", **fields)
    await ce_module.ce_update_entity_version(version_id="version-19", **fields)

    assert calls == [
        ("PUT", "administration/v1/entities/entity-7", fields),
        ("POST", "administration/v1/entities/entity-7/versions", fields),
        ("PUT", "administration/v1/entities/versions/version-19", fields),
    ]


def test_entity_write_schemas_share_source_backed_surface_and_truthful_country_guidance():
    latest = _props("ce_update_entity")
    create_version = _props("ce_create_entity_version")
    update_version = _props("ce_update_entity_version")

    assert {k: v for k, v in latest.items() if k != "entity_id"} == {
        k: v for k, v in create_version.items() if k != "entity_id"
    }
    assert {k: v for k, v in latest.items() if k != "entity_id"} == {
        k: v for k, v in update_version.items() if k != "version_id"
    }
    assert {
        "effective_date",
        "dba_id",
        "branch_office_id",
        "notes",
        "authorities",
        "registrations",
        "custom_field_10",
    } <= set(latest)
    country = latest["country"]["description"].lower()
    assert "no iso format" in country
    assert "default" in country and "translation" in country
    assert "supports all entitybasedto fields" not in _tool("ce_update_entity")["description"].lower()
    assert "mm-dd" in latest["tax_year_beginning_date"]["description"]
    assert "iri" in latest["related_apps"]["description"].lower()


@pytest.mark.anyio
async def test_version_discovery_and_get_use_exact_fields_query_casing(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(ce_module, "_ce_get", fake_get)

    await ALL_HANDLERS["ce_get_entity_versions"](
        {"entity_id": "entity-7", "fields": "id,effective_date,name"}
    )
    await ALL_HANDLERS["ce_get_entity_version"](
        {"version_id": "version-19", "fields": "id,effective_date"}
    )

    assert calls == [
        (
            "administration/v1/entities/entity-7/versions",
            {"Fields": "id,effective_date,name"},
        ),
        (
            "administration/v1/entities/versions/version-19",
            {"Fields": "id,effective_date"},
        ),
    ]
    guidance = _tool("ce_get_entity_versions")["description"].lower()
    assert "recognizable" in guidance and "effective-date" in guidance
    assert "retain" in guidance and "version ids internally" in guidance


@pytest.mark.anyio
async def test_status_setter_and_disable_compatibility_use_canonical_patch_body(monkeypatch):
    calls = []

    async def fake_patch(path, body):
        calls.append((path, body))
        return {"ok": True}

    monkeypatch.setattr(ce_module, "_ce_patch", fake_patch)

    await ce_module.ce_set_entity_status(entity_id="entity-7", status="active")
    await ce_module.ce_disable_entity(entity_id="entity-8")
    invalid = await ce_module.ce_set_entity_status(entity_id="entity-9", status="deleted")

    assert calls == [
        ("administration/v1/entities/entity-7", {"status": "ACTIVE"}),
        ("administration/v1/entities/entity-8", {"status": "DISABLED"}),
    ]
    assert invalid == {"error": "status must be ACTIVE or DISABLED"}
    assert _props("ce_set_entity_status")["status"]["enum"] == ["ACTIVE", "DISABLED"]
    assert "ce_set_entity_status" in _tool("ce_disable_entity")["description"]
    delete_guidance = _tool("ce_delete_entity")["description"].lower()
    assert "soft-delete" in delete_guidance and "no undo" in delete_guidance


@pytest.mark.anyio
async def test_custom_field_discovery_follows_canonical_pages(monkeypatch):
    calls = []
    pages = {
        10: {
            "_meta": {"total_results": 13, "items_count": 2},
            "items": [
                {"id": "cf-1", "display_name": "Region"},
                {"id": "cf-2", "display_name": "Business line"},
            ],
        },
        12: {
            "_meta": {"total_results": 13, "items_count": 1},
            "items": [{"id": "cf-3", "display_name": "Reviewer"}],
        },
    }

    async def fake_get(path, params=None):
        calls.append((path, params))
        return pages[params["offset"]]

    monkeypatch.setattr(ce_module, "_ce_get", fake_get)

    result = await ce_module.ce_list_custom_fields(offset=10, limit=2, sort="display_name")

    assert [item["id"] for item in result["items"]] == ["cf-1", "cf-2", "cf-3"]
    assert result["_meta"]["pages_fetched"] == 2
    assert calls == [
        (
            "administration/v1/entities/custom-field",
            {"offset": 10, "limit": 2, "sort": "display_name"},
        ),
        (
            "administration/v1/entities/custom-field",
            {"offset": 12, "limit": 2, "sort": "display_name"},
        ),
    ]
    assert _props("ce_list_custom_fields")["limit"]["default"] == 200


@pytest.mark.anyio
async def test_custom_field_get_create_update_contract_and_model_schema(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append(("GET", path, params))
        return {"id": "cf-7"}

    async def fake_post(path, body):
        calls.append(("POST", path, body))
        return {"id": "cf-8"}

    async def fake_patch(path, body):
        calls.append(("PATCH", path, body))
        return {"ok": True}

    monkeypatch.setattr(ce_module, "_ce_get", fake_get)
    monkeypatch.setattr(ce_module, "_ce_post", fake_post)
    monkeypatch.setattr(ce_module, "_ce_patch", fake_patch)

    await ce_module.ce_get_custom_field(custom_field_id="cf-7")
    await ce_module.ce_create_custom_field(
        name="Region",
        field_type="Dropdown",
        values=["EMEA", "AMER"],
    )
    await ce_module.ce_update_custom_field(
        custom_field_id="cf-7",
        display_name="Tax region",
        type_id=3,
        values=["EMEA", "AMER", "APAC"],
    )

    assert calls == [
        ("GET", "administration/v1/entities/custom-field/cf-7", None),
        (
            "POST",
            "administration/v1/entities/custom-field",
            {"display_name": "Region", "type_id": 3, "values": ["EMEA", "AMER"]},
        ),
        (
            "PATCH",
            "administration/v1/entities/custom-field/cf-7",
            {
                "display_name": "Tax region",
                "type_id": 3,
                "values": ["EMEA", "AMER", "APAC"],
            },
        ),
    ]
    create_props = _props("ce_create_custom_field")
    assert "description" not in create_props
    assert create_props["values"] == {
        "type": "array",
        "items": {"type": "string"},
        "description": "Dropdown values where required by the selected type.",
    }
    update_guidance = _tool("ce_update_custom_field")["description"].lower()
    assert "ce_get_custom_field_types" in update_guidance
    assert "retains type_id internally" in update_guidance


@pytest.mark.anyio
async def test_rollup_discovery_create_and_update_exact_contract(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append(("GET", path, params))
        return {"items": []}

    async def fake_post(path, body):
        calls.append(("POST", path, body))
        return {"id": 41}

    async def fake_patch(path, body):
        calls.append(("PATCH", path, body))
        return {"id": 41}

    monkeypatch.setattr(ce_module, "_ce_get", fake_get)
    monkeypatch.setattr(ce_module, "_ce_post", fake_post)
    monkeypatch.setattr(ce_module, "_ce_patch", fake_patch)

    await ce_module.ce_list_rollups(
        filter="name==UK ownership",
        sort="-year",
        offset=20,
        limit=10,
    )
    await ce_module.ce_create_rollup(
        name="UK ownership",
        description="2026 group",
        year=2026,
    )
    await ce_module.ce_update_rollup(
        rollup_id=41,
        name="UK legal ownership",
        description="Approved structure",
        status="Published",
    )

    assert calls == [
        (
            "GET",
            "entities/entities-rollup/v1/rollups",
            {"filter": "name==UK ownership", "sort": "-year", "offset": 20, "limit": 10},
        ),
        (
            "POST",
            "entities/entities-rollup/v1/rollups",
            {"name": "UK ownership", "description": "2026 group", "year": 2026},
        ),
        (
            "PATCH",
            "entities/entities-rollup/v1/rollups/41",
            {
                "name": "UK legal ownership",
                "description": "Approved structure",
                "status": "Published",
            },
        ),
    ]
    assert _props("ce_list_rollups")["limit"]["type"] == "integer"
    assert _props("ce_create_rollup")["year"]["type"] == "integer"
    assert _props("ce_get_rollup")["rollup_id"]["type"] == "integer"


@pytest.mark.anyio
async def test_rollup_node_discovery_available_entities_and_patch_exact_contract(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append(("GET", path, params))
        return {"items": []}

    async def fake_patch(path, body):
        calls.append(("PATCH", path, body))
        return {"id": 9}

    monkeypatch.setattr(ce_module, "_ce_get", fake_get)
    monkeypatch.setattr(ce_module, "_ce_patch", fake_patch)

    await ce_module.ce_get_rollup_nodes(
        rollup_id=41,
        filter="name==Parent Ltd",
        sort="name",
        offset=5,
        limit=25,
    )
    await ce_module.ce_get_available_entities_for_rollup(
        rollup_id=41,
        filter="code==UK001",
        sort="name",
        offset=0,
        limit=50,
        include_disabled=True,
    )
    await ce_module.ce_update_rollup_node(
        rollup_id=41,
        node_id=9,
        version_id=434564,
        percentage_share=75.5,
    )

    assert calls == [
        (
            "GET",
            "entities/entities-rollup/v1/rollups/41/nodes",
            {"filter": "name==Parent Ltd", "sort": "name", "offset": 5, "limit": 25},
        ),
        (
            "GET",
            "entities/entities-rollup/v1/rollups/41/available-entities",
            {
                "filter": "code==UK001",
                "sort": "name",
                "offset": 0,
                "limit": 50,
                "include_disabled": True,
            },
        ),
        (
            "PATCH",
            "entities/entities-rollup/v1/rollups/41/nodes/9",
            {"version_id": 434564, "percentage_share": 75.5},
        ),
    ]
    available = _tool("ce_get_available_entities_for_rollup")["description"].lower()
    assert all(field in available for field in ("name", "code", "country", "status"))
    assert "actual integer version_id internally" in available
    assert _props("ce_get_rollup_nodes")["rollup_id"]["type"] == "integer"
    assert _props("ce_update_rollup_node")["node_id"]["type"] == "integer"


@pytest.mark.anyio
async def test_add_rollup_node_uses_discovered_actual_version_and_parent_ids(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": 10}

    monkeypatch.setattr(ce_module, "_ce_post", fake_post)

    await ce_module.ce_add_entity_to_rollup(
        rollup_id=41,
        entity_id="entity-7",
        version_id=434564,
        percentage_share=62.5,
        parent_id=9,
    )

    assert calls == [
        (
            "entities/entities-rollup/v1/rollups/41/nodes",
            {
                "id": "entity-7",
                "version_id": 434564,
                "percentage_share": 62.5,
                "parent_id": 9,
            },
        )
    ]
    props = _props("ce_add_entity_to_rollup")
    assert props["rollup_id"]["type"] == "integer"
    assert props["version_id"]["type"] == "integer"
    assert props["parent_id"]["type"] == "integer"
    assert "percentage_share" in props
    assert {"rollup_id", "entity_id", "version_id"} <= set(
        _tool("ce_add_entity_to_rollup")["input_schema"]["required"]
    )
    guidance = _tool("ce_add_entity_to_rollup")["description"].lower()
    assert "actual version_id" in guidance and "never ask the user to remember ids" in guidance


@pytest.mark.anyio
async def test_remove_rollup_node_declares_and_calls_destructive_child_cascade(monkeypatch):
    calls = []

    async def fake_delete(path):
        calls.append(path)
        return {"ok": True}

    monkeypatch.setattr(ce_module, "_ce_delete", fake_delete)

    await ce_module.ce_remove_entity_from_rollup(rollup_id=41, node_id=9)

    assert calls == ["entities/entities-rollup/v1/rollups/41/nodes/9"]
    tool = _tool("ce_remove_entity_from_rollup")
    assert "all of its child nodes" in tool["description"].lower()
    assert tool["authorization"]["risk"] == "destructive"
    assert tool["authorization"]["approval_required"] is True


def test_bulk_entity_patch_remains_unimplemented_and_single_node_add_is_not_multiselect():
    assert not any(tool["name"] == "ce_bulk_update_entities" for tool in ALL_TOOLS)
    add_schema = _tool("ce_add_entity_to_rollup")["input_schema"]
    assert add_schema["properties"]["entity_id"]["type"] == "string"
    assert "entity_ids" not in add_schema["properties"]
    related_apps = _props("ce_update_entity")["related_apps"]["description"].lower()
    assert "never silently loop" in related_apps
