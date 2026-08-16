import pytest

from authorization import (
    ApprovalStatus,
    AuthorizationDecision,
    AuthorizedToolDispatcher,
    InMemoryAuthorizationStore,
    ToolRisk,
    action_fingerprint,
    redact_sensitive,
)
from tools import ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


def _dispatcher(name, handler, store, *, approval_id=None, scope_context=None, trace=None):
    return AuthorizedToolDispatcher(
        tools=[_tool(name)],
        handlers={name: handler},
        store=store,
        approval_id=approval_id,
        scope_context=scope_context,
        trace=trace,
    )


def test_entire_runtime_catalogue_has_machine_readable_risk_metadata():
    valid = {risk.value for risk in ToolRisk}
    assert all(tool["authorization"]["risk"] in valid for tool in ALL_TOOLS)
    assert all("approval_required" in tool["authorization"] for tool in ALL_TOOLS)
    assert [tool["name"] for tool in ALL_TOOLS if tool["authorization"]["risk"] == "unclassified"] == []


@pytest.mark.anyio
async def test_unknown_or_malformed_calls_fail_closed_without_handler_invocation():
    invocations = []

    async def handler(args):
        invocations.append(args)
        return {"ok": True}

    store = InMemoryAuthorizationStore()
    dispatcher = AuthorizedToolDispatcher(
        tools=[_tool("onesource_get_due_date")],
        handlers={"future_unclassified_tool": handler, "onesource_get_due_date": handler},
        store=store,
    )

    unknown = await dispatcher.dispatch("future_unclassified_tool", {})
    malformed = await dispatcher.dispatch("onesource_get_due_date", ["not", "an", "object"])

    assert unknown.authorization.decision == AuthorizationDecision.DENY
    assert unknown.authorization.reason == "tool_risk_unclassified"
    assert malformed.authorization.decision == AuthorizationDecision.DENY
    assert malformed.authorization.reason == "invalid_tool_arguments"
    assert invocations == []


@pytest.mark.anyio
async def test_unapproved_destructive_handler_is_never_invoked():
    invocations = []

    async def handler(args):
        invocations.append(args)
        return {"deleted": True}

    store = InMemoryAuthorizationStore()
    args = {"due_date_id": "DD-NS-2025-02"}
    outcome = await _dispatcher("onesource_delete_due_date", handler, store).dispatch(
        "onesource_delete_due_date", args
    )

    assert outcome.authorization.decision == AuthorizationDecision.REQUIRE_APPROVAL
    assert outcome.executed is False
    assert invocations == []
    assert outcome.authorization.record.fingerprint == action_fingerprint(
        "onesource_delete_due_date", args
    )
    assert outcome.authorization.event()["type"] == "approval_required"


@pytest.mark.anyio
async def test_exact_approval_executes_once_and_consumed_approval_cannot_replay():
    invocations = []

    async def handler(args):
        invocations.append(args)
        return {"deleted": args["due_date_id"]}

    store = InMemoryAuthorizationStore()
    args = {"due_date_id": "DD-NS-2025-02"}
    proposed = await _dispatcher("onesource_delete_due_date", handler, store).dispatch(
        "onesource_delete_due_date", args
    )
    approval_id = proposed.authorization.record.approval_id
    assert store.decide(approval_id, "approve").status == ApprovalStatus.GRANTED

    approved = await _dispatcher(
        "onesource_delete_due_date", handler, store, approval_id=approval_id
    ).dispatch("onesource_delete_due_date", args)
    replay = await _dispatcher(
        "onesource_delete_due_date", handler, store, approval_id=approval_id
    ).dispatch("onesource_delete_due_date", args)

    assert approved.authorization.decision == AuthorizationDecision.EXECUTE
    assert approved.authorization.record.status == ApprovalStatus.CONSUMED
    assert replay.authorization.decision == AuthorizationDecision.DENY
    assert replay.authorization.reason == "approval_consumed"
    assert invocations == [args]


@pytest.mark.anyio
async def test_material_argument_mutation_revokes_old_scope_and_requires_new_approval():
    invocations = []

    async def handler(args):
        invocations.append(args)
        return {"deleted": True}

    store = InMemoryAuthorizationStore()
    original = {"due_date_id": "DD-NS-2025-02"}
    mutated = {"due_date_id": "DD-NS-2025-03"}
    proposed = await _dispatcher("onesource_delete_due_date", handler, store).dispatch(
        "onesource_delete_due_date", original
    )
    old_id = proposed.authorization.record.approval_id
    store.decide(old_id, "approve")

    outcome = await _dispatcher(
        "onesource_delete_due_date", handler, store, approval_id=old_id
    ).dispatch("onesource_delete_due_date", mutated)

    assert outcome.authorization.decision == AuthorizationDecision.REQUIRE_APPROVAL
    assert outcome.authorization.reason == "approved_action_mismatch"
    assert outcome.authorization.record.approval_id != old_id
    assert store.get(old_id).status == ApprovalStatus.REVOKED
    assert invocations == []


@pytest.mark.anyio
async def test_approval_for_one_tool_cannot_authorize_another_tool():
    invocations = []

    async def handler(args):
        invocations.append(args)
        return {"ok": True}

    store = InMemoryAuthorizationStore()
    proposal = await _dispatcher("onesource_delete_due_date", handler, store).dispatch(
        "onesource_delete_due_date", {"due_date_id": "DD-NS-2025-02"}
    )
    approval_id = proposal.authorization.record.approval_id
    store.decide(approval_id, "approve")

    outcome = await _dispatcher(
        "onesource_delete_group", handler, store, approval_id=approval_id
    ).dispatch("onesource_delete_group", {"group_id": "NORTHSTAR-GROUP"})

    assert outcome.authorization.decision == AuthorizationDecision.REQUIRE_APPROVAL
    assert outcome.authorization.reason == "approved_action_mismatch"
    assert invocations == []


@pytest.mark.anyio
async def test_approval_cannot_cross_tenant_scope():
    invocations = []

    async def handler(args):
        invocations.append(args)
        return {"ok": True}

    store = InMemoryAuthorizationStore()
    args = {"due_date_id": "DD-NS-2025-02"}
    proposal = await _dispatcher(
        "onesource_delete_due_date", handler, store, scope_context={"tenant": "Northstar"}
    ).dispatch("onesource_delete_due_date", args)
    approval_id = proposal.authorization.record.approval_id
    store.decide(approval_id, "approve")

    outcome = await _dispatcher(
        "onesource_delete_due_date",
        handler,
        store,
        approval_id=approval_id,
        scope_context={"tenant": "Another tenant"},
    ).dispatch("onesource_delete_due_date", args)

    assert outcome.authorization.decision == AuthorizationDecision.REQUIRE_APPROVAL
    assert outcome.authorization.reason == "approved_action_mismatch"
    assert invocations == []


@pytest.mark.anyio
async def test_denied_approval_never_executes():
    invocations = []

    async def handler(args):
        invocations.append(args)
        return {"ok": True}

    store = InMemoryAuthorizationStore()
    proposal = await _dispatcher("onesource_delete_due_date", handler, store).dispatch(
        "onesource_delete_due_date", {"due_date_id": "DD-NS-2025-02"}
    )
    approval_id = proposal.authorization.record.approval_id
    store.decide(approval_id, "deny")

    outcome = await _dispatcher(
        "onesource_delete_due_date", handler, store, approval_id=approval_id
    ).dispatch("onesource_delete_due_date", {"due_date_id": "DD-NS-2025-02"})

    assert outcome.authorization.decision == AuthorizationDecision.DENY
    assert invocations == []


@pytest.mark.anyio
async def test_expired_approval_cannot_execute():
    invocations = []

    async def handler(args):
        invocations.append(args)
        return {"ok": True}

    store = InMemoryAuthorizationStore(ttl_seconds=0)
    args = {"due_date_id": "DD-NS-2025-02"}
    proposal = await _dispatcher("onesource_delete_due_date", handler, store).dispatch(
        "onesource_delete_due_date", args
    )
    approval_id = proposal.authorization.record.approval_id

    assert store.decide(approval_id, "approve").status == ApprovalStatus.EXPIRED
    outcome = await _dispatcher(
        "onesource_delete_due_date", handler, store, approval_id=approval_id
    ).dispatch("onesource_delete_due_date", args)
    assert outcome.authorization.decision == AuthorizationDecision.DENY
    assert invocations == []


@pytest.mark.anyio
async def test_explicit_dry_run_and_read_only_calls_do_not_require_approval():
    invocations = []

    async def handler(args):
        invocations.append(args)
        return {"ok": True}

    store = InMemoryAuthorizationStore()
    preview_args = {
        "dataset_id": "NORTHSTAR-FY2025",
        "import_type": "Trial balance",
        "import_name": "preview",
        "line_items": [],
        "dry_run": True,
    }
    preview = await _dispatcher("oct_post_import", handler, store).dispatch(
        "oct_post_import", preview_args
    )
    read = await _dispatcher("oct_get_dataset", handler, store).dispatch(
        "oct_get_dataset", {"dataset_id": "NORTHSTAR-FY2025"}
    )

    assert preview.authorization.decision == AuthorizationDecision.EXECUTE
    assert preview.authorization.policy["effective_risk"] == "safe_local"
    assert read.authorization.decision == AuthorizationDecision.EXECUTE
    assert invocations == [preview_args, {"dataset_id": "NORTHSTAR-FY2025"}]


def test_trace_redaction_removes_keyed_and_inline_credentials():
    redacted = redact_sensitive(
        {
            "Authorization": "Bearer must-not-escape",
            "message": "Bearer abc.def.ghi and sk-proj-secretmaterial",
            "safe": "visible",
        }
    )

    assert redacted["Authorization"] == "[REDACTED]"
    assert "abc.def.ghi" not in redacted["message"]
    assert "sk-proj-secretmaterial" not in redacted["message"]
    assert redacted["safe"] == "visible"
