"""Runtime gating for canonical Platform actions.

This layer composes the canonical Platform foundation with conservative public-contract
reconciliation. It remains plan-only: returning ``ready_to_execute`` authorizes a
future adapter to execute the reconciled capability; it never performs a live call.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from .capability_reconciliation import validate_reconciliation
from .platform_foundation import Mode, registry as platform_registry, resolve_context

PLATFORM_RUNTIME_SCHEMA_VERSION = 1

_TERMINAL_BLOCKING_STATES = {
    "blocked_unresolved_capability",
    "blocked_permission",
    "blocked_context",
}


def _rows_by_id(reconciliation: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(row["actionId"]): dict(row)
        for row in reconciliation.get("actions", ())
        if row.get("actionId")
    }


def _permission_status(
    action,
    granted_human: set[str],
    granted_machine: set[str],
) -> dict[str, Any]:
    required = [
        {"name": item.name, "principal": item.principal, "scope": item.scope}
        for item in action.permissions
    ]
    human_required = [item for item in required if item["principal"] == "human"]
    machine_required = [item for item in required if item["principal"] == "machine"]
    human_missing = [item for item in human_required if item["name"] not in granted_human]
    machine_missing = [item for item in machine_required if item["name"] not in granted_machine]
    missing = [*human_missing, *machine_missing]
    return {
        "required": required,
        "granted": sorted(granted_human | granted_machine),
        "missing": missing,
        "complete": not missing,
        "human": {
            "required": human_required,
            "granted": sorted(granted_human),
            "missing": human_missing,
            "complete": not human_missing,
        },
        "machine": {
            "required": machine_required,
            "granted": sorted(granted_machine),
            "missing": machine_missing,
            "complete": not machine_missing,
        },
        "separatePrincipalEvaluation": True,
    }


def _resolver_steps(
    action_id: str,
    known_context: Mapping[str, Any],
    mode: Mode,
    rows: Mapping[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    foundation_plan = resolve_context(action_id, known_context, mode)
    steps: list[dict[str, Any]] = []
    capability_blockers: list[str] = []
    for item in foundation_plan.steps:
        row = rows.get(item.action) if item.action else None
        executable = None
        binding_status = None
        if row is not None:
            executable = bool(row.get("executionReady"))
            binding_status = row.get("bindingStatus")
            if item.operation in {"create_synthetic", "readback_verify"} and not executable:
                capability_blockers.append(
                    f"{item.key}: resolver action {item.action} is not execution-ready"
                )
        steps.append(
            {
                "key": item.key,
                "operation": item.operation,
                "actionId": item.action,
                "reason": item.reason,
                "bindingStatus": binding_status,
                "executionReady": executable,
            }
        )
    return steps, [*foundation_plan.blockers, *capability_blockers]


def plan_platform_action(
    action_id: str,
    *,
    reconciliation: Mapping[str, Any],
    public_registry: Mapping[str, Any],
    known_context: Mapping[str, Any] | None = None,
    mode: Mode = Mode.NORMAL,
    granted_permissions: Sequence[str] | None = None,
    granted_human_permissions: Sequence[str] = (),
    granted_machine_permissions: Sequence[str] = (),
    approval_granted: bool = False,
) -> dict[str, Any]:
    """Build a deterministic, non-executing plan for one canonical Platform action."""
    actions = platform_registry()
    action = actions.get(action_id)
    if action is None:
        raise ValueError(f"unknown canonical Platform action: {action_id}")

    # Re-run reconciliation validation at the consumption boundary so stale or
    # hand-edited mappings cannot be promoted by the runtime layer.
    validate_reconciliation(dict(reconciliation), dict(public_registry))
    rows = _rows_by_id(reconciliation)
    row = rows[action_id]

    context = dict(known_context or {})
    resolver_steps, context_blockers = _resolver_steps(action_id, context, mode, rows)
    human_grants = set(granted_human_permissions)
    machine_grants = set(granted_machine_permissions)
    if granted_permissions is not None:
        # Backward-compatible callers still receive principal-correct evaluation:
        # each legacy grant is copied only into the bucket required by the
        # canonical ActionContract, never treated as cross-principal authority.
        legacy = set(granted_permissions)
        if any(item.principal == "human" for item in action.permissions):
            human_grants.update(legacy)
        if any(item.principal == "machine" for item in action.permissions):
            machine_grants.update(legacy)
    permissions = _permission_status(action, human_grants, machine_grants)

    unresolved_context_keys = sorted(
        {
            step["key"]
            for step in resolver_steps
            if step["operation"] in {"discover", "select_existing", "await_selection"}
        }
    )
    action_ready = bool(row.get("executionReady"))
    approval_complete = (not action.approval) or bool(approval_granted)

    blockers: list[dict[str, Any]] = []
    if not action_ready:
        blockers.append(
            {
                "code": "unresolved_platform_capability",
                "description": row.get("reason"),
                "actionId": action_id,
                "bindingStatus": row.get("bindingStatus"),
            }
        )
    if context_blockers:
        blockers.append(
            {
                "code": "context_blocked",
                "description": "One or more required values cannot be discovered or safely synthesized.",
                "details": context_blockers,
            }
        )
    if not permissions["complete"]:
        blockers.append(
            {
                "code": "permission_missing",
                "description": "The effective principal lacks a required Platform permission.",
                "missing": permissions["missing"],
            }
        )

    if any(item["code"] == "unresolved_platform_capability" for item in blockers):
        state = "blocked_unresolved_capability"
    elif any(item["code"] == "context_blocked" for item in blockers):
        state = "blocked_context"
    elif any(item["code"] == "permission_missing" for item in blockers):
        state = "blocked_permission"
    elif unresolved_context_keys:
        state = "resolving_context"
    elif not approval_complete:
        state = "awaiting_approval"
    else:
        state = "ready_to_execute"

    execution_authorized = state == "ready_to_execute"
    result = {
        "schemaVersion": PLATFORM_RUNTIME_SCHEMA_VERSION,
        "mode": mode.value,
        "actionId": action_id,
        "state": state,
        "executionAuthorized": execution_authorized,
        "canonical": {
            "domain": action.domain,
            "verb": action.verb,
            "objectType": action.object_type,
            "mutating": action.mutating,
            "approvalRequired": action.approval,
            "verificationActionId": action.verify,
        },
        "capability": {
            "bindingStatus": row.get("bindingStatus"),
            "executionReady": action_ready,
            "execute": row.get("execute"),
            "readback": row.get("readback"),
            "liveBehaviorValidated": False,
        },
        "context": {
            "known": context,
            "resolverSteps": resolver_steps,
            "unresolvedKeys": unresolved_context_keys,
            "complete": not unresolved_context_keys and not context_blockers,
        },
        "permissions": permissions,
        "approval": {
            "required": action.approval,
            "granted": bool(approval_granted),
            "complete": approval_complete,
        },
        "blockers": blockers,
        "safety": {
            "normalModeInventsSubstantiveContext": False,
            "testSyntheticCreationRequiresExecutionReadyCreateAndReadback": True,
            "reconciliationValidatedAtConsumptionBoundary": True,
            "verificationRequiredForMutation": bool(action.mutating),
            "liveExecutionPerformed": False,
            "humanAndMachinePermissionsEvaluatedSeparately": True,
        },
    }
    validate_platform_runtime_plan(result)
    return result


def validate_platform_runtime_plan(plan: Mapping[str, Any]) -> dict[str, Any]:
    """Reject contradictory runtime readiness."""
    state = plan.get("state")
    authorized = bool(plan.get("executionAuthorized"))
    if authorized != (state == "ready_to_execute"):
        raise ValueError("Platform runtime authorization/state mismatch")
    capability = plan.get("capability") or {}
    context = plan.get("context") or {}
    permissions = plan.get("permissions") or {}
    approval = plan.get("approval") or {}
    canonical = plan.get("canonical") or {}
    if authorized:
        if not capability.get("executionReady"):
            raise ValueError("execution authorized without reconciled capability readiness")
        if not context.get("complete"):
            raise ValueError("execution authorized with unresolved context")
        if not permissions.get("complete"):
            raise ValueError("execution authorized without effective permission")
        if not approval.get("complete"):
            raise ValueError("execution authorized without required approval")
        if canonical.get("mutating") and not capability.get("readback"):
            raise ValueError("mutation authorized without reconciled readback")
    if state in _TERMINAL_BLOCKING_STATES and authorized:
        raise ValueError("blocked Platform runtime plan cannot authorize execution")
    return {"valid": True, "state": state, "executionAuthorized": authorized}

