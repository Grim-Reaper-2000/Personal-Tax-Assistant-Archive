from __future__ import annotations

from src.portal_watcher.capability_reconciliation import (
    reconcile_platform_actions,
    validate_reconciliation,
)


def _op(
    capability_id: str,
    method: str,
    path: str,
    operation_id: str,
    *,
    api_title: str,
    summary: str,
    destructive: bool = False,
    review: bool = False,
    deprecated: bool = False,
):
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
        "classification": {
            "readWrite": "read" if method == "GET" else "write",
            "destructive": destructive,
        },
        "review": {"needed": review},
        "deprecated": deprecated,
    }


def _registry(*ops):
    return {"schemaVersion": 1, "operations": list(ops)}


def _row(result, action_id):
    return next(row for row in result["actions"] if row["actionId"] == action_id)


def test_unique_entity_read_binds_directly():
    result = reconcile_platform_actions(
        _registry(
            _op(
                "entity-get",
                "GET",
                "/entities/{entityId}",
                "getEntity",
                api_title="Entities API",
                summary="Get entity",
            )
        )
    )
    row = _row(result, "platform.entity.get")
    assert row["bindingStatus"] == "direct"
    assert row["executionReady"] is True
    assert row["execute"]["capability_id"] == "entity-get"
    assert result["validation"]["valid"] is True


def test_mutation_requires_independent_readback():
    result = reconcile_platform_actions(
        _registry(
            _op(
                "entity-get",
                "GET",
                "/entities/{entityId}",
                "getEntity",
                api_title="Entities API",
                summary="Get entity",
            ),
            _op(
                "entity-update",
                "PATCH",
                "/entities/{entityId}",
                "updateEntity",
                api_title="Entities API",
                summary="Update entity",
            ),
        )
    )
    row = _row(result, "platform.entity.update")
    assert row["bindingStatus"] == "direct"
    assert row["executionReady"] is True
    assert row["readbackActionId"] == "platform.entity.get"
    assert row["readback"]["capability_id"] == "entity-get"


def test_mutation_without_readback_is_not_execution_ready():
    result = reconcile_platform_actions(
        _registry(
            _op(
                "entity-update",
                "PATCH",
                "/entities/{entityId}",
                "updateEntity",
                api_title="Entities API",
                summary="Update entity",
            )
        )
    )
    row = _row(result, "platform.entity.update")
    assert row["bindingStatus"] == "direct"
    assert row["executionReady"] is False
    assert "lacks deterministic readback" in row["reason"]


def test_ambiguous_equal_candidates_remain_unresolved():
    result = reconcile_platform_actions(
        _registry(
            _op(
                "entity-get-a",
                "GET",
                "/entities/{entityId}",
                "getEntity",
                api_title="Entities API",
                summary="Get entity",
            ),
            _op(
                "entity-get-b",
                "GET",
                "/entities/{entityId}/details",
                "getEntity",
                api_title="Entities API",
                summary="Get entity",
            ),
        )
    )
    row = _row(result, "platform.entity.get")
    assert row["bindingStatus"] == "unresolved"
    assert row["executionReady"] is False
    assert "ambiguous" in row["reason"]


def test_review_needed_and_deprecated_operations_are_not_promoted():
    result = reconcile_platform_actions(
        _registry(
            _op(
                "entity-get-review",
                "GET",
                "/entities/{entityId}",
                "getEntity",
                api_title="Entities API",
                summary="Get entity",
                review=True,
            ),
            _op(
                "entity-search-deprecated",
                "GET",
                "/entities",
                "searchEntities",
                api_title="Entities API",
                summary="Search entities",
                deprecated=True,
            ),
        )
    )
    assert _row(result, "platform.entity.get")["bindingStatus"] == "unresolved"
    assert _row(result, "platform.entity.search")["bindingStatus"] == "unresolved"


def test_validator_rejects_execution_ready_mutation_without_readback():
    source = _registry(
        _op(
            "entity-update",
            "PATCH",
            "/entities/{entityId}",
            "updateEntity",
            api_title="Entities API",
            summary="Update entity",
        )
    )
    result = reconcile_platform_actions(source)
    row = _row(result, "platform.entity.update")
    row["executionReady"] = True
    try:
        validate_reconciliation(result, source)
    except ValueError as exc:
        assert "without readback" in str(exc)
    else:
        raise AssertionError("validation should reject unsafe mutation readiness")
