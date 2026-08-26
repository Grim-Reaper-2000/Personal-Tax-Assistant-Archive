from __future__ import annotations

import json
from pathlib import Path

import pytest

from portal_watcher.tool_library import (
    ToolLibraryValidationError,
    compile_tool_library,
    render_tool_library_report,
    validate_tool_library,
)


ROOT = Path(__file__).resolve().parents[1]
CAPABILITIES = ROOT / "specs/tr-public-portal/capability-registry/registry.json"
SEMANTIC_REVIEW = ROOT / "specs/tr-public-portal/semantic-review/review.json"
OVERLAYS = ROOT / "specs/agent-josh/tool-library/overlays.json"
TOOLS = ROOT / "specs/agent-josh/tool-library/registry.json"
COVERAGE = ROOT / "specs/agent-josh/tool-library/coverage.md"


def _operation(capability_id: str, *, method: str = "GET") -> dict:
    return {
        "capabilityId": capability_id,
        "products": ["ONESOURCE Corporate Tax"],
        "catalogue": {"title": "ONESOURCE Corporate Tax Datasets API", "url": "https://example.test"},
        "api": {"title": "Datasets API", "version": "v1"},
        "provenance": {"sha256": "a" * 64},
        "operationId": "DataSets_GetDatasetDetailsById",
        "method": method,
        "path": "/{id}",
        "servers": [{"url": "https://api.example.test/corporate-tax/v1/datasets", "variables": {}}],
        "summary": "Get dataset details",
        "description": "Gets one canonical Corporate Tax dataset.",
        "parameters": [{"name": "id", "in": "path", "required": True, "type": "string"}],
        "requestBody": {"present": False, "required": False, "contentTypes": [], "schemaReferences": [], "schemaTypes": []},
        "responses": [{"statusCode": "200", "description": "OK", "contentTypes": ["application/json"], "schemaReferences": ["#/Dataset"], "schemaTypes": ["object"], "schemaFormats": []}],
        "security": {"required": True, "alternatives": []},
        "indicators": {"binaryOrFileResponse": {"inferred": False}, "asyncOrJob": {"inferred": False}},
        "classification": {"readWrite": "read" if method == "GET" else "write", "destructive": False},
        "deprecated": False,
        "review": {"needed": False, "reasons": []},
    }


def _registry(*operations: dict) -> dict:
    return {"schemaVersion": 1, "operations": list(operations)}


def _overlay(**values) -> dict:
    return {
        "runtimeDefaults": {"globalWritesEnabled": False},
        "operations": [], "exclusions": [], **values,
    }


def test_compiler_preserves_canonical_primitive_and_governance_fields():
    registry = _registry(_operation("tr-public:one"))
    library = compile_tool_library(registry, _overlay())

    assert library["validation"]["oneRecordPerCanonicalOperation"] is True
    assert library["coverage"]["canonicalOperations"] == 1
    assert library["coverage"]["surfacedTools"] == 1
    tool = library["tools"][0]
    assert tool["canonicalOperationId"] == "tr-public:one"
    assert tool["name"] == "Get dataset details"
    assert tool["solution"] == "OCT / Corporate Tax"
    assert tool["domain"] == "Datasets"
    assert tool["requiredContext"][0]["name"] == "id"
    assert tool["requestSchema"]["parameters"][0]["in"] == "path"
    assert tool["responseSchema"]["successStatusCodes"] == ["200"]
    assert tool["oauth"]["scopes"] == ["urn:tr:onesource:auth:api:corporatetax"]
    assert tool["tenantRoute"]["contractServers"][0]["url"].endswith("/datasets")
    assert tool["requirements"]["separateGates"] == [
        "route", "oauth_scope", "entitlement", "feature_readiness", "machine_permission", "human_permission"
    ]
    assert tool["approval"]["required"] is False
    assert tool["verification"]["strategy"] == "bounded_response_schema_validation"
    assert tool["executionPosture"] == {
        "status": "read_only",
        "runnable": False,
        "accessMode": "read_only",
        "adapterInstalled": False,
        "adapter": None,
        "liveValidated": False,
        "runtimeEvidence": {
            "routeVerified": False,
            "oauthScopeVerified": False,
            "entitlementVerified": False,
            "featureVerified": False,
            "machinePermissionVerified": False,
            "humanPermissionCheckInstalled": False,
        },
        "blockers": ["direct_canonical_operation_adapter_not_installed"],
        "manualInstructions": None,
        "truthBasis": "compiler_fail_closed_default",
    }


def test_runtime_overlay_cannot_make_global_write_runnable():
    operation = _operation("tr-public:write", method="POST")
    registry = _registry(operation)
    overlay = _overlay(operations=[{
        "canonicalOperationId": "tr-public:write",
        "runtime": {
            "directAdapterInstalled": True, "liveValidated": True, "adapter": "test.adapter",
            "routeVerified": True, "oauthScopeVerified": True, "entitlementVerified": True,
            "featureVerified": True, "machinePermissionVerified": True,
            "humanPermissionCheckInstalled": True,
        },
    }])

    tool = compile_tool_library(registry, overlay)["tools"][0]
    assert tool["approval"]["required"] is True
    assert tool["executionPosture"]["runnable"] is False
    assert tool["executionPosture"]["blockers"] == ["global_onesource_writes_disabled"]


def test_runtime_overlay_cannot_claim_runnable_without_every_separate_gate():
    registry = _registry(_operation("tr-public:read"))
    overlay = _overlay(operations=[{
        "canonicalOperationId": "tr-public:read",
        "runtime": {"directAdapterInstalled": True, "adapter": "test.adapter"},
    }])

    posture = compile_tool_library(registry, overlay)["tools"][0]["executionPosture"]

    assert posture["runnable"] is False
    assert posture["status"] == "blocked"
    assert set(posture["blockers"]) == {
        "workspace_tenant_route_not_verified", "oauth_scope_not_verified",
        "tenant_entitlement_not_verified", "product_feature_not_verified",
        "machine_permission_not_verified", "human_permission_check_not_installed",
    }


def test_validation_fails_if_a_canonical_operation_is_silently_omitted():
    registry = _registry(_operation("tr-public:one"), _operation("tr-public:two"))
    library = compile_tool_library(registry, _overlay())
    library["tools"].pop()

    with pytest.raises(ToolLibraryValidationError, match="silently omitted"):
        validate_tool_library(library, registry)


def test_exclusions_require_an_exact_canonical_id_and_documented_reason():
    registry = _registry(_operation("tr-public:one"))
    with pytest.raises(ToolLibraryValidationError, match="invalid tool exclusion"):
        compile_tool_library(registry, _overlay(exclusions=[{"capabilityId": "tr-public:one"}]))
    library = compile_tool_library(
        registry,
        _overlay(exclusions=[{"capabilityId": "tr-public:one", "reason": "Public authorization endpoint is not an end-user business tool."}]),
    )
    assert library["coverage"]["surfacedTools"] == 0
    assert library["coverage"]["excluded"] == 1


def test_committed_tool_library_is_complete_and_deterministic_with_oct_first_target():
    capabilities = json.loads(CAPABILITIES.read_text(encoding="utf-8"))
    semantic_review = json.loads(SEMANTIC_REVIEW.read_text(encoding="utf-8"))
    overlays = json.loads(OVERLAYS.read_text(encoding="utf-8"))
    committed = json.loads(TOOLS.read_text(encoding="utf-8"))
    rebuilt = compile_tool_library(capabilities, overlays, semantic_review=semantic_review)

    assert committed == rebuilt
    assert COVERAGE.read_text(encoding="utf-8") == render_tool_library_report(committed)
    assert committed["coverage"]["canonicalOperations"] == 1323
    assert committed["coverage"]["surfacedTools"] == 1323
    assert committed["coverage"]["excluded"] == 0
    oct_coverage = next(
        item for item in committed["coverage"]["applications"]
        if item["application"] == "ONESOURCE Corporate Tax"
    )
    assert oct_coverage == {
        "application": "ONESOURCE Corporate Tax",
        "canonicalOperations": 76,
        "surfacedTools": 76,
        "runnable": 0,
        "readOnly": 44,
        "blocked": 31,
        "manual": 1,
        "excluded": 0,
    }
    oct_tools = [item for item in committed["tools"] if item["application"] == "ONESOURCE Corporate Tax"]
    assert len(oct_tools) == 76
    assert {item["domain"] for item in oct_tools} >= {
        "Datasets", "Master Data", "Imports", "Reports", "Prints", "E-Filing"
    }


def test_unknown_overlay_never_creates_a_fake_tool_card():
    registry = _registry(_operation("tr-public:one"))
    overlay = _overlay(operations=[{"canonicalOperationId": "tr-public:fake", "name": "Fake tool"}])
    with pytest.raises(ToolLibraryValidationError, match="unknown operation"):
        compile_tool_library(registry, overlay)
