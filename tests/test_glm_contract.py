import sys
from pathlib import Path
from typing import get_type_hints

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import tools.glm as glm_module
import tools.onesource as onesource_module
from tools import ALL_HANDLERS, ALL_TOOLS
from tools.glm_contract import UNSUPPORTED_GLM_TOOL_NAMES


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


def test_unsupported_glm_operations_are_not_runtime_tools():
    names = {tool["name"] for tool in ALL_TOOLS}
    assert UNSUPPORTED_GLM_TOOL_NAMES.isdisjoint(names)
    assert UNSUPPORTED_GLM_TOOL_NAMES.isdisjoint(ALL_HANDLERS)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("function_name", "path"),
    [
        ("glm_list_templates", "templates"),
        ("glm_list_ingestions", "ingest/ingestions"),
        ("glm_list_files", "ingest/files"),
        ("glm_list_trial_balances", "topics"),
        ("glm_list_master_tbs", "collections"),
        ("glm_list_jobs", "jobs"),
        ("glm_query_list_collections", "query/collections"),
        ("glm_list_all_versions", "collections/collection-versions"),
    ],
)
async def test_glm_catalogues_forward_exact_filter_sort_paging(
    monkeypatch, function_name, path
):
    calls = []

    async def fake_get(actual_path, params=None):
        calls.append((actual_path, params))
        return {"items": []}

    monkeypatch.setattr(glm_module, "_glm_get", fake_get)

    result = await getattr(glm_module, function_name)(
        filter="name eq 'Acme'", sort="year desc", offset=20, limit=10
    )

    assert result == {"items": []}
    assert calls == [(
        path,
        {
            "offset": 20,
            "limit": 10,
            "filter": "name eq 'Acme'",
            "sort": "year desc",
        },
    )]


@pytest.mark.anyio
async def test_consolidation_catalogue_forwards_exact_query_controls(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(glm_module, "_glm_get", fake_get)

    await glm_module.glm_list_blueprint_custom_views(
        46, filter="name eq 'Group view'", sort="name asc", offset=5, limit=25
    )

    assert calls == [(
        "blueprints/46/custom-views",
        {
            "offset": 5,
            "limit": 25,
            "filter": "name eq 'Group view'",
            "sort": "name asc",
        },
    )]


def test_catalogue_schemas_expose_only_canonical_controls():
    names = {
        "glm_list_blueprints",
        "glm_list_templates",
        "glm_list_ingestions",
        "glm_list_files",
        "glm_list_trial_balances",
        "glm_list_master_tbs",
        "glm_list_jobs",
        "glm_query_list_collections",
        "glm_list_all_versions",
    }
    for name in names:
        schema = _tool(name)["input_schema"]
        assert set(schema["properties"]) == {"filter", "sort", "offset", "limit"}
        assert schema["required"] == []

    consolidation = _tool("glm_list_blueprint_custom_views")["input_schema"]
    assert set(consolidation["properties"]) == {
        "blueprint_id", "filter", "sort", "offset", "limit"
    }
    assert consolidation["properties"]["blueprint_id"]["type"] == "integer"


def test_master_tb_model_schemas_use_operation_specific_integer_ids():
    collection_tools = {
        "glm_get_master_tb",
        "glm_update_master_tb",
        "glm_get_master_tb_columns",
        "glm_get_master_tb_records",
        "glm_publish_master_tb",
        "glm_unpublish_master_tb",
        "glm_list_master_tb_versions",
        "glm_delete_latest_version",
        "glm_get_version",
        "glm_update_version_description",
        "glm_get_version_records",
        "glm_get_version_recordsets",
        "glm_get_version_columns",
        "glm_update_version_columns",
        "glm_get_version_associations",
        "glm_create_version_association",
        "glm_delete_version_association",
        "glm_download_version",
        "glm_download_version_filtered",
        "glm_get_recordsets",
        "glm_add_recordset",
        "glm_update_recordset",
        "glm_remove_recordset",
        "glm_query_get_collection",
        "glm_query_get_results",
        "glm_query_get_records",
        "glm_query_download_results",
        "glm_query_get_custom_view_columns",
        "glm_query_get_custom_view_records",
        "glm_query_get_custom_view_results",
        "glm_query_download_custom_view",
        "glm_push_tb_to_oct",
        "glm_push_tb_to_osr",
        "glm_compare_two_periods",
    }
    for name in collection_tools:
        props = _tool(name)["input_schema"]["properties"]
        assert props["collection_id"]["type"] == "integer", name

    for name in {
        "glm_get_version",
        "glm_update_version_description",
        "glm_get_version_records",
        "glm_get_version_recordsets",
        "glm_get_version_columns",
        "glm_update_version_columns",
        "glm_get_version_associations",
        "glm_create_version_association",
        "glm_delete_version_association",
        "glm_download_version",
        "glm_download_version_filtered",
    }:
        props = _tool(name)["input_schema"]["properties"]
        assert props["version_number"]["type"] == "integer", name

    for name in ("glm_update_recordset", "glm_remove_recordset"):
        props = _tool(name)["input_schema"]["properties"]
        assert props["recordset_id"]["type"] == "integer"

    for name in ("glm_query_get_results", "glm_query_get_records"):
        version = _tool(name)["input_schema"]["properties"]["version"]
        assert version["oneOf"] == [
            {"type": "integer"},
            {"type": "string", "enum": ["latest"]},
        ]

    for name in (
        "glm_query_get_custom_view_columns",
        "glm_query_get_custom_view_records",
        "glm_query_get_custom_view_results",
        "glm_query_download_custom_view",
    ):
        assert _tool(name)["input_schema"]["properties"]["custom_view_id"]["type"] == "integer"

    assert _tool("glm_create_blueprint_custom_view")["input_schema"]["properties"]["blueprint_id"]["type"] == "integer"
    get_custom_view = _tool("glm_get_blueprint_custom_view")["input_schema"]["properties"]
    assert get_custom_view["blueprint_id"]["type"] == "integer"
    assert get_custom_view["custom_view_id"]["type"] == "integer"

    # Unrelated canonical identifiers retain their source-declared string types.
    assert _tool("glm_get_trial_balance")["input_schema"]["properties"]["topic_id"]["type"] == "string"
    assert _tool("glm_get_template")["input_schema"]["properties"]["template_id"]["type"] == "string"
    assert _tool("glm_get_job")["input_schema"]["properties"]["job_id"]["type"] == "string"


def test_master_tb_runtime_annotations_are_integers():
    assert get_type_hints(glm_module.glm_get_version) == {
        "collection_id": int,
        "version_number": int,
        "return": dict,
    }
    update_hints = get_type_hints(glm_module.glm_update_recordset)
    assert update_hints["collection_id"] is int
    assert update_hints["recordset_id"] is int
    query_hints = get_type_hints(glm_module.glm_query_get_custom_view_records)
    assert query_hints["collection_id"] is int
    assert query_hints["version"] is int
    assert query_hints["custom_view_id"] is int


@pytest.mark.anyio
async def test_integer_master_tb_paths_and_paging_are_exact(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(glm_module, "_glm_get", fake_get)

    await glm_module.glm_get_version_records(
        6, 3, offset=40, limit=20, filter="status eq 'READY'"
    )
    await glm_module.glm_get_version_recordsets(6, 3, offset=10, limit=15)
    await glm_module.glm_query_get_custom_view_records(
        6, 3, 9, filter="entity eq 'Acme UK'", offset=5, limit=25
    )

    assert calls == [
        (
            "collections/6/versions/3/records",
            {"offset": 40, "limit": 20, "filter": "status eq 'READY'"},
        ),
        (
            "collections/6/versions/3/recordsets",
            {"offset": 10, "limit": 15},
        ),
        (
            "query/collections/6/versions/3/custom-views/9/records",
            {"offset": 5, "limit": 25, "filter": "entity eq 'Acme UK'"},
        ),
    ]


@pytest.mark.anyio
async def test_native_multi_recordset_add_uses_one_canonical_patch(monkeypatch):
    calls = []

    async def fake_patch(path, body):
        calls.append((path, body))
        return {"items": [{"id": 1}, {"id": 2}]}

    monkeypatch.setattr(glm_module, "_glm_patch", fake_patch)

    result = await glm_module.glm_add_recordsets(
        6,
        [
            {"topic_id": "a" * 24, "name": "Acme UK FY25"},
            {"topic_id": "b" * 24, "name": "Acme France FY25"},
        ],
    )

    assert calls == [(
        "collections/6/recordsets",
        {
            "recordsets": [
                {"topic_id": "a" * 24, "name": "Acme UK FY25"},
                {"topic_id": "b" * 24, "name": "Acme France FY25"},
            ]
        },
    )]
    assert result["selected_recordset_count"] == 2
    assert result["operation_shape"] == "native_list_request"


def test_recordset_descriptions_make_no_false_bulk_claims():
    single = _tool("glm_add_recordset")["description"].lower()
    native = _tool("glm_add_recordsets")["description"].lower()

    assert "single-item post" in single
    assert "does not claim or simulate multi-recordset" in single
    assert "native multi-recordset patch" in native
    assert "addrecordsetsrequest" in native
    assert "one glm call" in native
    assert "glm_add_recordsets" in ALL_HANDLERS


@pytest.mark.anyio
async def test_oct_association_is_discovered_and_uses_canonical_body(monkeypatch):
    post_calls = []
    discovery_calls = []

    async def fake_datasets(search="", **kwargs):
        discovery_calls.append(search)
        return [{"id": "oct-dataset-25", "name": "Acme UK FY25 CT"}]

    async def fake_post(path, body):
        post_calls.append((path, body))
        return {"success": True}

    monkeypatch.setattr(onesource_module, "oct_get_datasets", fake_datasets)
    monkeypatch.setattr(glm_module, "_glm_post", fake_post)

    result = await glm_module.glm_create_version_association(
        6, 3, "OCT", target_name="Acme UK FY25 CT"
    )

    assert result == {"success": True}
    assert discovery_calls == ["Acme UK FY25 CT"]
    assert post_calls == [(
        "collections/6/versions/3/associations",
        {"association": "oct-dataset-25"},
    )]
    schema = _tool("glm_create_version_association")["input_schema"]
    assert set(schema["properties"]) == {
        "collection_id", "version_number", "product", "target_name"
    }
    assert schema["properties"]["product"]["enum"] == ["OCT", "OSR"]
    assert "external_id" not in schema["properties"]


def test_discovery_first_business_intent_guidance_is_present():
    expectations = {
        "glm_create_template": ("glm_list_blueprints", "source columns", "internally"),
        "glm_create_job": ("ingestion/file discovery", "glm_get_job", "glm_list_trial_balances"),
        "glm_reprocess_trial_balance": ("unavailable/error", "affected record", "confirmation"),
        "glm_create_master_tb": ("read-only data field", "blueprint_version=1", "unresolved"),
        "glm_create_blueprint_custom_view": ("consolidation", "data field metadata", "distinct"),
        "glm_query_get_records": ("master-tb selection", "version discovery", "filter syntax internally"),
        "glm_push_tb_to_oct": ("oct_get_datasets", "retain", "validate"),
        "glm_push_tb_to_osr": ("sr_get_reporting_entities", "retain", "validate"),
    }
    for name, terms in expectations.items():
        description = _tool(name)["description"].lower()
        assert all(term in description for term in terms), name


def test_new_query_reads_are_registered_and_integer_typed():
    for name in (
        "glm_query_get_custom_view_columns",
        "glm_query_get_custom_view_records",
    ):
        assert name in ALL_HANDLERS
        tool = _tool(name)
        props = tool["input_schema"]["properties"]
        assert props["collection_id"]["type"] == "integer"
        assert props["version"]["type"] == "integer"
        assert props["custom_view_id"]["type"] == "integer"
        assert tool["authorization"]["risk"] == "read_only"
