from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from src.portal_watcher.capability_reconciliation import reconcile_platform_actions
from src.portal_watcher.platform_foundation import Mode
from src.portal_watcher.platform_runner import (
    ApprovalGrant,
    ControlledRunnerError,
    ControlledToolRunner,
)


NOW = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)


@contextmanager
def _raises(error_type, message):
    try:
        yield
    except error_type as exc:
        assert message in str(exc)
    else:
        raise AssertionError(f"expected {error_type.__name__}")


def _op(capability_id, method, path, operation_id, *, api_title, summary):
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
            "destructive": False,
        },
        "review": {"needed": False},
        "deprecated": False,
    }


def _source(*ops):
    return {"schemaVersion": 1, "operations": list(ops)}


class Adapter:
    def __init__(self, values=None):
        self.values = list(values or [])
        self.calls = []

    def invoke(self, **kwargs):
        self.calls.append(kwargs)
        if self.values:
            return self.values.pop(0)
        return {"ok": True}


def _entity_source():
    return _source(
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity",
            api_title="Entities API", summary="Get entity"),
        _op("entity-update", "PATCH", "/entities/{entityId}", "updateEntity",
            api_title="Entities API", summary="Update entity"),
    )


def _runner(
    source,
    *,
    adapters=None,
    verifiers=None,
    configuration_checks=None,
    context_configuration_checks=None,
):
    return ControlledToolRunner(
        reconciliation=reconcile_platform_actions(source),
        public_registry=source,
        adapters=adapters,
        verifiers=verifiers,
        configuration_checks=configuration_checks,
        context_configuration_checks=context_configuration_checks,
        clock=lambda: NOW,
    )


def _mutation_plan(runner):
    return runner.plan(
        "platform.entities.update",
        principal_subject="human-1",
        context={"tenant_id": "t", "entity_id": "e", "entity_patch": {"name": "x"}},
        payload={"name": "x"},
        human_permissions=("platform.entities.manage",),
    )


def _approval(plan, *, digest=None, subject="human-1", grant_id="grant-1"):
    return ApprovalGrant(
        grant_id=grant_id,
        action_id=plan["actionId"],
        scope_digest=digest or plan["scope"]["digest"],
        principal_subject=subject,
        expires_at=NOW + timedelta(minutes=5),
    )


def test_mutation_requires_exact_scope_approval_and_independent_readback():
    execute = Adapter([{"entityId": "e", "accepted": True}])
    readback = Adapter([{"entityId": "e", "name": "x"}])
    runner = _runner(
        _entity_source(),
        adapters={
            "platform.entities.update": execute,
            "platform.entities.get": readback,
        },
        verifiers={
            "platform.entities.update": lambda action, context, payload, result, actual:
                actual.get("entityId") == context["entity_id"] and actual.get("name") == payload["name"]
        },
    )
    plan = _mutation_plan(runner)
    assert plan["state"] == "awaiting_exact_scope_approval"
    assert plan["capability"]["rawBindingExposed"] is False

    wrong_digest = "0" * 64
    with _raises(ControlledRunnerError, "exact plan scope"):
        runner.authorize(plan["planId"], principal_subject="human-1", approval=_approval(plan, digest=wrong_digest))

    ticket = runner.authorize(plan["planId"], principal_subject="human-1", approval=_approval(plan))
    result = runner.execute(ticket["ticketId"], principal_subject="human-1")
    assert result["state"] == "succeeded"
    assert result["success"] is True
    assert result["verification"]["passed"] is True
    assert result["verification"]["readbackActionId"] == "platform.entities.get"
    assert len(execute.calls) == len(readback.calls) == 1


def test_failed_readback_never_reports_mutation_success():
    runner = _runner(
        _entity_source(),
        adapters={
            "platform.entities.update": Adapter([{"entityId": "e"}]),
            "platform.entities.get": Adapter([{"entityId": "e", "name": "old"}]),
        },
        verifiers={"platform.entities.update": lambda *args: False},
    )
    plan = _mutation_plan(runner)
    ticket = runner.authorize(plan["planId"], principal_subject="human-1", approval=_approval(plan))
    result = runner.execute(ticket["ticketId"], principal_subject="human-1")
    assert result["state"] == "verification_failed"
    assert result["success"] is False
    assert result["verification"]["passed"] is False


def test_missing_adapter_and_unresolved_capability_cannot_be_authorized():
    not_configured = _runner(_entity_source())
    plan = _mutation_plan(not_configured)
    assert plan["state"] == "blocked_not_configured"
    with _raises(ControlledRunnerError, "not authorisable"):
        not_configured.authorize(plan["planId"], principal_subject="human-1", approval=_approval(plan))

    empty = _source()
    unresolved = _runner(empty)
    blocked = unresolved.plan(
        "platform.entities.get",
        principal_subject="human-1",
        context={"tenant_id": "t", "entity_id": "e"},
        human_permissions=("platform.entities.read",),
    )
    assert blocked["state"] == "blocked_unresolved_capability"
    with _raises(ControlledRunnerError, "not authorisable"):
        unresolved.authorize(blocked["planId"], principal_subject="human-1")


def test_persona_like_subject_never_substitutes_for_effective_permission():
    runner = _runner(
        _entity_source(),
        adapters={"platform.entities.get": Adapter()},
    )
    plan = runner.plan(
        "platform.entities.get",
        principal_subject="Commander Alex",
        context={"tenant_id": "t", "entity_id": "e"},
    )
    assert plan["state"] == "blocked_permission"
    with _raises(ControlledRunnerError, "not authorisable"):
        runner.authorize(plan["planId"], principal_subject="Commander Alex")


def test_read_action_uses_single_use_ticket_without_consequential_approval():
    adapter = Adapter([{"entityId": "e"}])
    runner = _runner(
        _entity_source(),
        adapters={"platform.entities.get": adapter},
    )
    plan = runner.plan(
        "platform.entities.get",
        principal_subject="human-1",
        context={"tenant_id": "t", "entity_id": "e"},
        human_permissions=("platform.entities.read",),
    )
    assert plan["state"] == "ready_to_authorize"
    ticket = runner.authorize(plan["planId"], principal_subject="human-1")
    result = runner.execute(ticket["ticketId"], principal_subject="human-1")
    assert result["success"] is True
    with _raises(ControlledRunnerError, "already consumed"):
        runner.execute(ticket["ticketId"], principal_subject="human-1")


def test_context_configuration_check_is_bound_to_plan_context_and_rechecked_at_execution():
    configured_tenants = {"ready-tenant"}
    runner = _runner(
        _entity_source(),
        adapters={"platform.entities.get": Adapter([{"entityId": "e"}])},
        context_configuration_checks={
            "platform.entities.get": lambda context: context.get("tenant_id") in configured_tenants,
        },
    )
    ready = runner.plan(
        "platform.entities.get",
        principal_subject="human-1",
        context={"tenant_id": "ready-tenant", "entity_id": "e"},
        human_permissions=("platform.entities.read",),
    )
    blocked = runner.plan(
        "platform.entities.get",
        principal_subject="human-1",
        context={"tenant_id": "blocked-tenant", "entity_id": "e"},
        human_permissions=("platform.entities.read",),
    )

    assert ready["state"] == "ready_to_authorize"
    assert blocked["state"] == "blocked_not_configured"

    ticket = runner.authorize(ready["planId"], principal_subject="human-1")
    configured_tenants.clear()
    with _raises(ControlledRunnerError, "no longer configured"):
        runner.execute(ticket["ticketId"], principal_subject="human-1")


def test_test_mode_synthetic_resolver_requires_configured_real_create_and_readback():
    source = _source(
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity",
            api_title="Entities API", summary="Get entity"),
        _op("entity-create", "POST", "/entities", "createEntity",
            api_title="Entities API", summary="Create entity"),
        _op("client-get", "GET", "/clients/{clientId}", "getClient",
            api_title="Common Accounts API", summary="Get client"),
        _op("client-create", "POST", "/clients", "createClient",
            api_title="Common Accounts API", summary="Create client"),
    )
    runner = _runner(
        source,
        adapters={
            "platform.entities.create": Adapter(),
            "platform.entities.get": Adapter(),
        },
        verifiers={"platform.entities.create": lambda *args: True},
    )
    plan = runner.plan(
        "platform.entities.create",
        principal_subject="human-1",
        mode=Mode.TEST,
        context={"tenant_id": "t", "entity_spec": {"name": "synthetic"}},
        payload={"name": "synthetic"},
        human_permissions=("platform.entities.manage",),
    )
    assert plan["state"] == "blocked_test_resolver_not_configured"
    assert plan["resolverConfigurationBlockers"] == [
        "platform.clients.create",
        "platform.clients.get",
    ]
