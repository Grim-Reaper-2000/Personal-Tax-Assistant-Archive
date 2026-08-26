from __future__ import annotations

import hashlib
import json
from pathlib import Path

from portal_watcher.client_visibility import CANONICAL_OPERATIONS


ROOT = Path(__file__).resolve().parents[1]
RECOVERY = (
    ROOT
    / "specs"
    / "tr-public-portal"
    / "recovered-2026-08-24"
    / "administration-current"
)
API_ADMINISTRATION = (
    ROOT
    / "specs"
    / "tr-public-portal"
    / "recovered-2026-08-24"
    / "onesource-api-administration__1__b47ce9de.json"
)
CAPABILITY_REGISTRY = (
    ROOT / "specs" / "tr-public-portal" / "capability-registry" / "registry.json"
)


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _operations(spec):
    return {
        (method.upper(), path): operation
        for path, item in spec["paths"].items()
        for method, operation in item.items()
        if method.lower()
        in {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
    }


def test_recovered_public_artifacts_match_manifest_hashes_and_counts():
    manifest = _load(RECOVERY / "manifest.json")
    assert len(manifest["entries"]) == 2
    for entry in manifest["entries"]:
        for source in (entry["metadata"], entry["reference"]):
            payload = (RECOVERY / source["file"]).read_bytes()
            assert len(payload) == source["bytes"]
            assert hashlib.sha256(payload).hexdigest() == source["sha256"]
        for document in entry["documents"]:
            payload = (RECOVERY / document["raw_openapi_file"]).read_bytes()
            assert len(payload) == document["raw_openapi_bytes"]
            assert hashlib.sha256(payload).hexdigest() == document["raw_openapi_sha256"]
            assert len(_load(RECOVERY / document["raw_openapi_file"])["paths"]) == document[
                "path_count"
            ]


def test_operation_ids_security_and_documented_scopes_are_exact():
    manifest = _load(RECOVERY / "manifest.json")
    evidence_by_name = {
        entry["api_name"]: _load(RECOVERY / f"{entry['slug']}.evidence.json")
        for entry in manifest["entries"]
    }
    users = evidence_by_name[
        "ONESOURCE Administration - Users / Groups / Clients"
    ]
    access = evidence_by_name["ONESOURCE Administration - Access Control"]
    assert (users["openapi"]["path_count"], users["openapi"]["operation_count"]) == (
        12,
        25,
    )
    assert users["openapi"]["operation_id_present_count"] == 0
    assert users["openapi"]["operation_id_absent_count"] == 25
    assert users["openapi"]["security_schemes"]["Bearer"] == {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
        "description": "JWT Authorization header using the Bearer scheme. Example: Authorization: Bearer {token}",
    }
    assert users["metadata"]["documented_oauth_scopes"] == [
        "urn:tr:onesource:auth:api:administration.organizations"
    ]
    assert (access["openapi"]["path_count"], access["openapi"]["operation_count"]) == (
        40,
        53,
    )
    assert access["openapi"]["operation_id_present_count"] == 19
    assert access["openapi"]["operation_id_absent_count"] == 34
    assert access["metadata"]["documented_oauth_scopes"] == [
        "urn:tr:onesource:auth:api:administration.accesscontrol"
    ]
    assert access["openapi"]["openapi_declared_oauth_scopes"] == []


def test_every_governed_human_visibility_binding_exists_in_current_public_specs():
    manifest = _load(RECOVERY / "manifest.json")
    all_operations = {}
    for entry in manifest["entries"]:
        for document in entry["documents"]:
            all_operations.update(
                _operations(_load(RECOVERY / document["raw_openapi_file"]))
            )
    bound = {(item["method"], item["path"]) for item in CANONICAL_OPERATIONS}
    assert len(bound) == len(CANONICAL_OPERATIONS) == 14
    assert bound <= set(all_operations)
    assert all(all_operations[key].get("operationId") is None for key in bound)


def test_human_assignment_permission_and_readback_surface_is_complete():
    manifest = _load(RECOVERY / "manifest.json")
    specs = [
        _load(RECOVERY / document["raw_openapi_file"])
        for entry in manifest["entries"]
        for document in entry["documents"]
    ]
    operations = {}
    for spec in specs:
        operations.update(_operations(spec))
    required = {
        ("GET", "/v2/users"),
        ("GET", "/groups"),
        ("GET", "/clients"),
        ("PATCH", "/groups/{id}/users"),
        ("PATCH", "/groups/{id}/clients"),
        ("GET", "/groups/{id}/assigned-clients"),
        ("PATCH", "/users/{universalId}/clients"),
        ("GET", "/users/{universalId}/assigned-clients"),
        ("GET", "/products"),
        ("PATCH", "/groups/{id}/assigned-products/bulk"),
        ("GET", "/groups/{id}/assigned-products"),
        ("PATCH", "/groups/{id}/permissions"),
        ("GET", "/groups/{id}/permissions"),
    }
    assert required <= set(operations)


def test_machine_application_and_event_authority_remain_absent():
    manifest = _load(RECOVERY / "manifest.json")
    evidence = [
        _load(RECOVERY / f"{entry['slug']}.evidence.json")
        for entry in manifest["entries"]
    ]
    assert all(item["openapi"]["machine_application_operations"] == [] for item in evidence)
    assert all(item["openapi"]["event_or_subscription_operations"] == [] for item in evidence)
    machine_contract = (
        ROOT / "specs/agent-josh/adapters/api_application_client_access.yaml"
    ).read_text(encoding="utf-8")
    assert "status: governed_manual_platform_admin_checkpoint" in machine_contract
    assert "automated_assignment_or_permission_change_supported: false" in machine_contract
    assert "classification: help-supported_but_API-unproven" in machine_contract
    assert "event_or_subscription_operations_in_recovered_contracts: []" in machine_contract
    human_contract = (
        ROOT / "specs/agent-josh/adapters/client_visibility_capabilities.yaml"
    ).read_text(encoding="utf-8")
    assert "live_adapter_installed: true" in human_contract
    assert "global_write_default: disabled" in human_contract


def test_complete_registered_administration_surface_has_only_three_api_application_operations():
    registry = _load(CAPABILITY_REGISTRY)
    administration = [
        item
        for item in registry["operations"]
        if "ONESOURCE Administration" in item.get("products", [])
    ]
    assert len(administration) == 179
    assert len(
        {
            (item["catalogue"]["title"], item["api"]["title"])
            for item in administration
        }
    ) == 16
    api_administration = [
        item
        for item in administration
        if item["catalogue"]["title"] == "ONESOURCE API Administration"
    ]
    assert {
        (item["method"], item["path"], item["capabilityId"])
        for item in api_administration
    } == {
        (
            "GET",
            "/applications",
            "tr-public:f361c9f04c6e8081f3e6674cdd1f009d874af5bd2319dfc19a4ff19a6eb0b2da",
        ),
        (
            "GET",
            "/applications/{applicationName}",
            "tr-public:dcd3c3c2ef46f2b35f8d42f78140cc596782172c28c649e054a74e80c90e8f04",
        ),
        (
            "PATCH",
            "/applications/{applicationName}",
            "tr-public:f8bd268aa4b24644d856588cb613583b6804dbfb1a4b2ee38bda19eb14fc9a38",
        ),
    }
    other_application_paths = {
        (item["catalogue"]["title"], item["method"], item["path"])
        for item in administration
        if "application" in item["path"].lower()
        and item["catalogue"]["title"] != "ONESOURCE API Administration"
    }
    assert other_application_paths == {
        (
            "Accounts API",
            method,
            "/{chart_of_accounts_id}/associations/applications",
        )
        for method in ("GET", "PATCH", "POST")
    }


def test_api_administration_identifiers_and_schemas_do_not_imply_client_permissions():
    specification = _load(API_ADMINISTRATION)
    operations = _operations(specification)
    detail = operations[("GET", "/applications/{applicationName}")]
    renewal = operations[("PATCH", "/applications/{applicationName}")]
    assert detail["parameters"] == [
        {
            "name": "applicationName",
            "in": "path",
            "description": "Application name.",
            "required": True,
            "schema": {
                "maxLength": 100,
                "minLength": 0,
                "type": "string",
            },
        }
    ]
    assert renewal["requestBody"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/PatchApplicationRequest"
    }
    schemas = specification["components"]["schemas"]
    assert schemas["PatchApplicationCredentialsStatus"]["enum"] == ["Renew"]
    assert set(schemas["ExternalApiApplicationDetails"]["properties"]) == {
        "credentials",
        "applicationName",
        "applicationType",
        "authenticationType",
        "flowTypes",
    }
    assert not {
        "clientId",
        "clientNumber",
        "productId",
        "moduleId",
        "permissionId",
    } & set(schemas["ExternalApiApplicationDetails"]["properties"])
