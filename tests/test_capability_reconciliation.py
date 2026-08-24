from __future__ import annotations

from src.portal_watcher.capability_reconciliation import (
    reconcile_platform_actions,
    validate_reconciliation,
)


def _op(capability_id, method, path, operation_id, *, api_title, summary,
        destructive=False, review=False, deprecated=False):
    return {
        "capabilityId": capability_id,
        "products": ["ONESOURCE Administration"],
        "catalogue": {"title": api_title},
        "api": {"title": api_title, "version": "1"},
        "provenance": {"specKey": "synthetic", "sha256": "abc", "referenceId": "ref"},
        "operationId": operation_id,
        "method": method,
        "path": path,
        "summary": summary,
        "description": summary,
        "classification": {"readWrite": "read" if method == "GET" else "write", "destructive": destructive},
        "review": {"needed": review},
        "deprecated": deprecated,
    }


def _registry(*ops): return {"schemaVersion": 1, "operations": list(ops)}
def _row(result, action_id): return next(r for r in result["actions"] if r["actionId"] == action_id)


def test_unique_entity_read_binds_directly():
    result = reconcile_platform_actions(_registry(
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity", api_title="Entities API", summary="Get entity")
    ))
    row = _row(result, "platform.entities.get")
    assert row["bindingStatus"] == "direct"
    assert row["executionReady"] is True
    assert row["execute"]["capabilityId"] == "entity-get"
    assert result["validation"]["valid"] is True


def test_mutation_requires_independent_readback():
    result = reconcile_platform_actions(_registry(
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity", api_title="Entities API", summary="Get entity"),
        _op("entity-update", "PATCH", "/entities/{entityId}", "updateEntity", api_title="Entities API", summary="Update entity"),
    ))
    row = _row(result, "platform.entities.update")
    assert row["bindingStatus"] == "direct"
    assert row["executionReady"] is True
    assert row["readbackActionId"] == "platform.entities.get"
    assert row["readback"]["capabilityId"] == "entity-get"


def test_mutation_without_readback_is_not_execution_ready():
    result = reconcile_platform_actions(_registry(
        _op("entity-update", "PATCH", "/entities/{entityId}", "updateEntity", api_title="Entities API", summary="Update entity")
    ))
    row = _row(result, "platform.entities.update")
    assert row["bindingStatus"] == "direct"
    assert row["executionReady"] is False
    assert "lacks deterministic readback" in row["reason"]


def test_ambiguous_equal_candidates_remain_unresolved():
    result = reconcile_platform_actions(_registry(
        _op("entity-get-a", "GET", "/entities/{entityId}", "getEntity", api_title="Entities API", summary="Get entity"),
        _op("entity-get-b", "GET", "/entities/{entityKey}", "getEntity", api_title="Entities API", summary="Get entity"),
    ))
    row = _row(result, "platform.entities.get")
    assert row["bindingStatus"] == "unresolved"
    assert row["executionReady"] is False
    assert "ambiguous" in row["reason"]


def test_review_needed_and_deprecated_operations_are_not_promoted():
    result = reconcile_platform_actions(_registry(
        _op("entity-get-review", "GET", "/entities/{entityId}", "getEntity", api_title="Entities API", summary="Get entity", review=True),
        _op("entity-list-deprecated", "GET", "/entities", "listEntities", api_title="Entities API", summary="List entities", deprecated=True),
    ))
    assert _row(result, "platform.entities.get")["bindingStatus"] == "unresolved"
    assert _row(result, "platform.entities.list")["bindingStatus"] == "unresolved"


def test_validator_rejects_execution_ready_mutation_without_readback():
    source = _registry(
        _op("entity-update", "PATCH", "/entities/{entityId}", "updateEntity", api_title="Entities API", summary="Update entity")
    )
    result = reconcile_platform_actions(source)
    _row(result, "platform.entities.update")["executionReady"] = True
    try:
        validate_reconciliation(result, source)
    except ValueError as exc:
        assert "without readback" in str(exc)
    else:
        raise AssertionError("validation should reject unsafe mutation readiness")


def test_committed_registry_prefers_entity_collection_and_rejects_custom_field_false_positive():
    import json
    from pathlib import Path

    source = json.loads(
        (Path(__file__).resolve().parents[1] / "specs" / "tr-public-portal" / "capability-registry" / "registry.json")
        .read_text(encoding="utf-8")
    )
    result = reconcile_platform_actions(source)
    entity_list = _row(result, "platform.entities.list")
    assert entity_list["bindingStatus"] == "direct"
    assert entity_list["executionReady"] is True
    assert entity_list["execute"]["method"] == "GET"
    assert entity_list["execute"]["path"] == "/administration/v1/entities"
    relationships = _row(result, "platform.entities.list_relationships")
    assert relationships["bindingStatus"] == "unresolved"
    assert relationships["execute"] is None
    entity_get = _row(result, "platform.entities.get")
    assert entity_get["executionReady"] is True
    assert entity_get["execute"]["path"] == "/administration/v1/entities/{entityId}"
    entity_create = _row(result, "platform.entities.create")
    assert entity_create["executionReady"] is True
    assert entity_create["execute"]["path"] == "/administration/v1/entities"
    assert entity_create["readback"]["path"] == "/administration/v1/entities/{entityId}"
