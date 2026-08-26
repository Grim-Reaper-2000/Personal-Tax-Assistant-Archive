from __future__ import annotations

from src.portal_watcher.capability_reconciliation import reconcile_platform_actions
from src.portal_watcher.platform_foundation import Mode
from src.portal_watcher.platform_runtime import plan_platform_action


def _op(capability_id, method, path, operation_id, *, api_title, summary,
        destructive=False, review=False):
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
        "classification": {"readWrite": "read" if method == "GET" else "write",
                           "destructive": destructive},
        "review": {"needed": review},
        "deprecated": False,
    }


def _source(*ops):
    return {"schemaVersion": 1, "operations": list(ops)}


def _plan(action_id, source, **kwargs):
    reconciliation = reconcile_platform_actions(source)
    return plan_platform_action(
        action_id,
        reconciliation=reconciliation,
        public_registry=source,
        **kwargs,
    )


def test_unresolved_canonical_action_is_hard_blocked():
    plan = _plan(
        "platform.entities.get",
        _source(),
        known_context={"tenant_id": "t", "entity_id": "e"},
        granted_permissions=("platform.entities.read",),
    )
    assert plan["state"] == "blocked_unresolved_capability"
    assert plan["executionAuthorized"] is False


def test_direct_read_with_context_and_permission_is_ready():
    source = _source(
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity",
            api_title="Entities API", summary="Get entity")
    )
    plan = _plan(
        "platform.entities.get",
        source,
        known_context={"tenant_id": "t", "entity_id": "e"},
        granted_permissions=("platform.entities.read",),
    )
    assert plan["state"] == "ready_to_execute"
    assert plan["executionAuthorized"] is True
    assert plan["capability"]["execute"]["capabilityId"] == "entity-get"


def test_discoverable_missing_context_resolves_instead_of_becoming_business_blocker():
    source = _source(
        _op("entity-list", "GET", "/entities", "listEntities",
            api_title="Entities API", summary="List entities"),
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity",
            api_title="Entities API", summary="Get entity"),
    )
    plan = _plan(
        "platform.entities.get",
        source,
        known_context={"tenant_id": "t"},
        granted_permissions=("platform.entities.read",),
    )
    assert plan["state"] == "resolving_context"
    assert plan["blockers"] == []
    assert "entity_id" in plan["context"]["unresolvedKeys"]


def test_missing_explicit_business_payload_is_blocked_not_invented():
    source = _source(
        _op("entity-create", "POST", "/entities", "createEntity",
            api_title="Entities API", summary="Create entity"),
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity",
            api_title="Entities API", summary="Get entity"),
    )
    plan = _plan(
        "platform.entities.create",
        source,
        known_context={"tenant_id": "t", "client_id": "c"},
        granted_permissions=("platform.entities.manage",),
        approval_granted=True,
    )
    assert plan["state"] == "blocked_context"
    assert any("entity_spec" in detail for b in plan["blockers"]
               if b["code"] == "context_blocked" for detail in b["details"])


def test_mutation_requires_exact_approval_after_other_gates_pass():
    source = _source(
        _op("entity-update", "PATCH", "/entities/{entityId}", "updateEntity",
            api_title="Entities API", summary="Update entity"),
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity",
            api_title="Entities API", summary="Get entity"),
    )
    base = {
        "known_context": {"tenant_id": "t", "entity_id": "e", "entity_patch": {"name": "x"}},
        "granted_permissions": ("platform.entities.manage",),
    }
    waiting = _plan("platform.entities.update", source, **base)
    assert waiting["state"] == "awaiting_approval"
    ready = _plan("platform.entities.update", source, approval_granted=True, **base)
    assert ready["state"] == "ready_to_execute"
    assert ready["capability"]["readback"]["capabilityId"] == "entity-get"


def test_missing_permission_blocks_even_when_capability_and_context_are_ready():
    source = _source(
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity",
            api_title="Entities API", summary="Get entity")
    )
    plan = _plan(
        "platform.entities.get",
        source,
        known_context={"tenant_id": "t", "entity_id": "e"},
    )
    assert plan["state"] == "blocked_permission"
    assert plan["permissions"]["missing"][0]["name"] == "platform.entities.read"


def test_human_grant_cannot_satisfy_machine_api_requirement():
    source = _source(
        _op("api-client-get", "GET", "/api-clients/{apiClientId}", "getApiClient",
            api_title="API Administration", summary="Get API client")
    )
    reconciliation = reconcile_platform_actions(source)
    plan = plan_platform_action(
        "platform.api_permissions.get_client",
        reconciliation=reconciliation,
        public_registry=source,
        known_context={"tenant_id": "t", "api_client_id": "a"},
        granted_human_permissions=("platform.api_permissions.read",),
    )
    assert plan["state"] == "blocked_permission"
    assert plan["permissions"]["human"]["complete"] is True
    assert plan["permissions"]["machine"]["complete"] is False
    assert plan["permissions"]["separatePrincipalEvaluation"] is True


def test_test_mode_synthetic_resolver_requires_real_ready_create_and_readback():
    source = _source(
        _op("entity-create", "POST", "/entities", "createEntity",
            api_title="Entities API", summary="Create entity"),
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity",
            api_title="Entities API", summary="Get entity"),
    )
    plan = _plan(
        "platform.entities.create",
        source,
        mode=Mode.TEST,
        known_context={"tenant_id": "t", "entity_spec": {"name": "synthetic"}},
        granted_permissions=("platform.entities.manage",),
        approval_granted=True,
    )
    assert plan["executionAuthorized"] is False
    assert any(
        "platform.clients.create is not execution-ready" in detail
        for blocker in plan["blockers"] if blocker["code"] == "context_blocked"
        for detail in blocker["details"]
    )


def test_normal_mode_never_offers_synthetic_context_creation():
    source = _source(
        _op("entity-create", "POST", "/entities", "createEntity",
            api_title="Entities API", summary="Create entity"),
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity",
            api_title="Entities API", summary="Get entity"),
    )
    plan = _plan(
        "platform.entities.create",
        source,
        mode=Mode.NORMAL,
        known_context={"tenant_id": "t", "entity_spec": {"name": "real"}},
        granted_permissions=("platform.entities.manage",),
        approval_granted=True,
    )
    operations = [s["operation"] for s in plan["context"]["resolverSteps"] if s["key"] == "client_id"]
    assert "create_synthetic" not in operations
    assert operations[-1] == "await_selection"

