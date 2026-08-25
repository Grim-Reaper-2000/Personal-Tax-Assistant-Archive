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

