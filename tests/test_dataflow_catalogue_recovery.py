from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RECOVERY = (
    ROOT
    / "specs"
    / "tr-public-portal"
    / "recovered-2026-08-25"
    / "dataflow-current"
)
SLUG = "api-onesource-dataflow-onesource-dataflow-apis"
DOCUMENT_ID = "s57eugh46jla8qqjwufod70k"
RAW_OPENAPI_SHA256 = "e4869d8f85e16ec48f9e1d1d566d06242f12f7d219277215a72366346ff959d9"
CANONICAL_OPENAPI_SHA256 = (
    "943fd60630aa8321499a02cf37e9b540619b9500d425f8013640d712239dba62"
)
LEGACY_CATALOGUE_ID = "ABB631B6-A022-161F-3C50-EE5BB225865E"
LEGACY_REFERENCE_ID = "47c3282a-f442-4327-a5a1-b031f40ffae8"


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _spec():
    manifest = _load(RECOVERY / "manifest.json")
    document = manifest["catalogue"]["documents"][0]
    return _load(RECOVERY / document["raw_openapi_file"])


def test_current_dataflow_artifacts_match_manifest_hashes_and_counts():
    manifest = _load(RECOVERY / "manifest.json")
    catalogue = manifest["catalogue"]
    assert manifest["credentials_used"] is False
    assert catalogue["catalogue_slug"] == SLUG
    assert catalogue["api_id"] == "ftsty5q9uxn5rcevhs9634w9"
    assert catalogue["reference"]["reference_id"] == SLUG
    assert len(catalogue["documents"]) == 1
    document = catalogue["documents"][0]
    assert document["document_id"] == DOCUMENT_ID
    assert document["openapi_version"] == "3.0.1"
    assert document["api_version"] == "1.0"
    assert (document["path_count"], document["operation_count"]) == (41, 53)

    for source in (catalogue["metadata"], catalogue["reference"]):
        payload = (RECOVERY / source["file"]).read_bytes()
        assert len(payload) == source["bytes"]
        assert hashlib.sha256(payload).hexdigest() == source["sha256"]
    payload = (RECOVERY / document["raw_openapi_file"]).read_bytes()
    assert len(payload) == document["raw_openapi_bytes"]
    assert hashlib.sha256(payload).hexdigest() == document["raw_openapi_sha256"]


def test_current_servers_security_scope_and_version_header_are_exact():
    manifest = _load(RECOVERY / "manifest.json")
    evidence = _load(RECOVERY / "evidence.json")
    document = manifest["catalogue"]["documents"][0]
    assert [item["url"] for item in document["servers"]] == [
        "https://api.onesourcetax.com/dataflow/app/v1",
        "https://api.onesourcetax.com/dataflow/datacollection/v1",
    ]
    assert document["security"] == [{"bearerAuth": []}]
    assert document["security_schemes"]["bearerAuth"] == {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
    }
    assert evidence["metadata"]["documented_urns"] == [
        "urn:tr:onesource:auth:api:nextgendataflow"
    ]
    spec = _spec()
    for path in (
        "/clients",
        "/entities",
        "/periods",
        "/years",
        "/codes",
        "/dataproviders",
        "/templates",
        "/requests",
        "/requests/{id}",
        "/requests/{id}/history",
    ):
        for operation in spec["paths"][path].values():
            if not isinstance(operation, dict) or "responses" not in operation:
                continue
            headers = {
                item["name"]: item
                for item in operation.get("parameters") or []
                if item.get("in") == "header"
            }
            assert headers["api-version"]["schema"]["default"] == "1.0"


def test_current_governed_operation_bindings_are_exact():
    index = _load(RECOVERY / "operation-index.json")
    operations = {
        (item["method"], item["path"]): item["operation_id"]
        for item in index["operations"]
    }
    assert {
        ("GET", "/clients"): "GetAppClients",
        ("GET", "/entities"): "GetAppEntities",
        ("GET", "/periods"): "GetAppPeriods",
        ("GET", "/years"): "GetAppYears",
        ("GET", "/codes"): "GetAppCodes",
        ("GET", "/dataproviders"): "GetAppDataProviders",
        ("GET", "/templates"): "GetTemplates",
        ("GET", "/requests"): "GetRequests",
        ("POST", "/requests"): "CreateRequest",
        ("GET", "/requests/{id}"): "GetRequestDetails",
        ("GET", "/requests/{id}/history"): "GetHistory",
    }.items() <= operations.items()


def test_current_create_response_readback_and_pagination_schemas_are_exact():
    spec = _spec()
    schemas = spec["components"]["schemas"]
    create = schemas["CreateDataFlowRequest"]
    assert set(create["required"]) == {
        "entityId",
        "entityName",
        "period",
        "taxType",
        "templateId",
        "year",
    }
    assert set(create["properties"]) == {
        "year",
        "codes",
        "period",
        "dueDate",
        "taxType",
        "entityId",
        "scenario",
        "assignedTo",
        "clientName",
        "entityName",
        "templateId",
        "clientNumber",
        "templateName",
        "requestSource",
        "entityShortName",
        "templateVersion",
        "jurisdictionCode",
    }
    assigned = schemas["AssignedUser"]
    assert assigned["properties"] == {
        "user": {"type": "string", "nullable": True},
        "notify": {"type": "boolean"},
        "isGroup": {"type": "boolean"},
        "loginName": {"type": "string", "nullable": True},
    }
    assert spec["paths"]["/requests"]["post"]["responses"] == {
        "201": {
            "content": {
                "application/json": {"schema": {"$ref": "#/components/schemas/APIResponse"}}
            },
            "description": "Created",
        },
        "400": {
            "content": {
                "application/json": {"schema": {"$ref": "#/components/schemas/ProblemDetails"}}
            },
            "description": "Bad Request",
        },
    }
    assert schemas["Response"]["properties"]["id"]["type"] == "string"
    assert schemas["GetDataFlowRequestModelGetAPIResponse"]["properties"]["items"][
        "items"
    ]["$ref"] == "#/components/schemas/GetDataFlowRequestModel"
    assert schemas["_meta"]["properties"] == {
        "pageSize": {"type": "integer", "format": "int32"},
        "totalCount": {"type": "integer", "format": "int64"},
        "currentPage": {"type": "integer", "format": "int32"},
    }


def test_execution_authority_and_workflow_use_only_current_dataflow_source():
    capability_registry = _load(
        ROOT / "specs/tr-public-portal/capability-registry/registry.json"
    )
    workflow_registry = _load(
        ROOT / "specs/tr-public-portal/business-workflows/registry.json"
    )
    planner_registry = _load(
        ROOT / "specs/tr-public-portal/runtime-planner/registry.json"
    )
    migration = capability_registry["derivation"]["dataflowMigration"]
    assert migration == {
        "removedCatalogueId": LEGACY_CATALOGUE_ID,
        "removedReferenceId": LEGACY_REFERENCE_ID,
        "currentCatalogueSlug": SLUG,
        "currentReferenceId": SLUG,
        "currentDocumentId": DOCUMENT_ID,
        "currentRawOpenapiSha256": RAW_OPENAPI_SHA256,
    }

    dataflow_specs = [
        item
        for item in capability_registry["specifications"]
        if item["apiPageId"] == SLUG
    ]
    assert len(dataflow_specs) == 1
    assert dataflow_specs[0]["referenceId"] == SLUG
    assert dataflow_specs[0]["sourceRecordId"] == DOCUMENT_ID
    assert dataflow_specs[0]["sha256"] == CANONICAL_OPENAPI_SHA256

    workflow = next(
        item
        for item in workflow_registry["workflows"]
        if item["id"] == "dataflow.create_request.v1"
    )
    assert workflow["runnable"] is True
    assert workflow["blockers"] == []
    assert len(workflow["required_capabilities"]) == 10
    assert {item["reference_id"] for item in workflow["evidence"]} == {SLUG}
    assert {item["sha256"] for item in workflow["evidence"]} == {
        CANONICAL_OPENAPI_SHA256
    }

    dependency = next(
        item
        for item in planner_registry["dependency_index"]["by_workflow"]
        if item["workflow_id"] == "dataflow.create_request.v1"
    )
    assert set(dependency["capability_ids"]) == set(
        workflow["required_capabilities"]
    )
    assert len(dependency["evaluation_ids"]) == 3

    execution_authority = {
        "specifications": capability_registry["specifications"],
        "operations": capability_registry["operations"],
    }
    for artifact in (execution_authority, workflow_registry, planner_registry):
        serialized = json.dumps(artifact)
        assert LEGACY_CATALOGUE_ID not in serialized
        assert LEGACY_REFERENCE_ID not in serialized
