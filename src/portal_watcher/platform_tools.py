"""Server-owned Tool DTOs for the canonical Platform ActionContracts.

The catalogue deliberately publishes business semantics and canonical action IDs,
never vendor routes. Reconciled route bindings stay private to the controlled runner.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from .capability_reconciliation import validate_reconciliation
from .platform_foundation import CONTEXT, ActionContract, Mode, registry as platform_registry
from .platform_runtime import plan_platform_action

PLATFORM_TOOL_CATALOGUE_SCHEMA_VERSION = 1
_DESTRUCTIVE_VERBS = {"archive", "disable", "remove", "revoke", "rotate"}


def _rows_by_id(reconciliation: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {
        str(row["actionId"]): row
        for row in reconciliation.get("actions", ())
        if row.get("actionId")
    }


def _business_label(action: ActionContract) -> str:
    return f"{action.verb.replace('_', ' ').title()} {action.object_type.replace('_', ' ').title()}"


def _purpose(action: ActionContract) -> str:
    verb = action.verb.replace("_", " ")
    object_label = action.object_type.replace("_", " ")
    if action.discovery:
        return f"Discover or read {object_label} records through the governed Platform boundary."
    return f"{verb.title()} the selected {object_label} within exact resolved Platform scope."


def _context_dto(action: ActionContract, known: Mapping[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for key in action.context:
        node = CONTEXT.get(key)
        item = {
            "key": key,
            "resolved": key in known and known[key] is not None,
            "source": "server_context_or_explicit_request",
            "discoverable": bool(node and node.discover),
            "substantiveBusinessContext": bool(node and node.substantive),
            "resolver": node.resolver.value if node else "explicit_input",
            "discoveryActionIds": list(node.discover) if node else [],
            "testOnlyCreateActionId": node.create if node else None,
            "testOnlyReadbackActionId": node.readback if node else None,
        }
        result.append(item)
    return result


def _permissions_dto(action: ActionContract, human: set[str], machine: set[str]) -> dict[str, Any]:
    human_required = sorted(item.name for item in action.permissions if item.principal == "human")
    machine_required = sorted(item.name for item in action.permissions if item.principal == "machine")
    human_missing = sorted(set(human_required) - human)
    machine_missing = sorted(set(machine_required) - machine)
    return {
        "human": {
            "required": human_required,
            "missing": human_missing,
            "complete": not human_missing,
        },
        "machineApi": {
            "required": machine_required,
            "missing": machine_missing,
            "complete": not machine_missing,
        },
        "separatePrincipalEvaluation": True,
        "complete": not human_missing and not machine_missing,
    }


def _provenance(row: Mapping[str, Any]) -> dict[str, Any]:
    binding = row.get("execute") or {}
    source = binding.get("provenance") or {}
    return {
        "canonical": {
            "kind": "platform_action_contract",
            "actionId": row.get("actionId"),
        },
        "reconciliation": {
            "bindingStatus": row.get("bindingStatus"),
            "capabilityId": binding.get("capabilityId"),
            "specKey": source.get("specKey"),
            "referenceId": source.get("referenceId"),
            "sha256": source.get("sha256"),
        },
        "rawEndpointExposed": False,
    }


def _next_step(
    *,
    action: ActionContract,
    row: Mapping[str, Any],
    runtime_plan: Mapping[str, Any],
    configured: bool,
    permission_complete: bool,
) -> dict[str, Any]:
    state = runtime_plan.get("state")
    if not row.get("executionReady"):
        return {"code": "reconcile_capability", "actionId": action.id}
    if state == "blocked_context":
        return {"code": "supply_explicit_business_input", "actionId": action.id}
    if state == "resolving_context":
        return {"code": "resolve_or_select_existing_context", "actionId": action.id}
    if not configured:
        return {"code": "configure_supported_adapter", "actionId": action.id}
    if not permission_complete:
        return {"code": "obtain_effective_permission", "actionId": action.id}
    if action.approval:
        return {"code": "request_exact_scope_approval", "actionId": action.id}
    return {"code": "authorize_controlled_execution", "actionId": action.id}


def build_tool_catalogue(
    reconciliation: Mapping[str, Any],
    public_registry: Mapping[str, Any],
    *,
    known_context: Mapping[str, Any] | None = None,
    mode: Mode = Mode.NORMAL,
    human_permissions: Sequence[str] = (),
    machine_permissions: Sequence[str] = (),
    configured_action_ids: Sequence[str] = (),
    live_validated_action_ids: Sequence[str] = (),
) -> dict[str, Any]:
    """Return the complete 65-action business catalogue and current runtime state."""
    validate_reconciliation(dict(reconciliation), dict(public_registry))
    actions = platform_registry()
    rows = _rows_by_id(reconciliation)
    known = dict(known_context or {})
    human = set(human_permissions)
    machine = set(machine_permissions)
    configured_ids = set(configured_action_ids)
    live_validated_ids = set(live_validated_action_ids)
    tools: list[dict[str, Any]] = []

    for action_id, action in sorted(actions.items()):
        row = rows[action_id]
        runtime_plan = plan_platform_action(
            action_id,
            reconciliation=reconciliation,
            public_registry=public_registry,
            known_context=known,
            mode=mode,
            granted_human_permissions=human,
            granted_machine_permissions=machine,
            approval_granted=False,
        )
        permissions = _permissions_dto(action, human, machine)
        configured = action_id in configured_ids
        contract_ready = bool(row.get("executionReady"))
        context_complete = bool(runtime_plan["context"]["complete"])
        invocation_ready = (
            contract_ready
            and configured
            and permissions["complete"]
            and context_complete
            and not action.approval
        )
        next_step = _next_step(
            action=action,
            row=row,
            runtime_plan=runtime_plan,
            configured=configured,
            permission_complete=permissions["complete"],
        )
        tools.append(
            {
                "schemaVersion": PLATFORM_TOOL_CATALOGUE_SCHEMA_VERSION,
                "actionId": action_id,
                "businessLabel": _business_label(action),
                "purpose": _purpose(action),
                "domain": action.domain,
                "owner": action.owner,
                "boundary": action.boundary,
                "adapterBoundary": action.adapter_boundary,
                "context": _context_dto(action, known),
                "permissions": permissions,
                "effect": {
                    "readWrite": "write" if action.mutating else "read",
                    "mutating": action.mutating,
                    "destructive": action.verb in _DESTRUCTIVE_VERBS,
                },
                "approval": {
                    "required": action.approval,
                    "exactScope": action.approval,
                    "singleUse": action.approval,
                    "personaOrCommanderCanGrant": False,
                },
                "readback": {
                    "required": action.mutating,
                    "independent": action.mutating,
                    "actionId": action.verify,
                    "reconciled": bool(row.get("readback")),
                    "successRequiresVerification": action.mutating,
                },
                "provenance": _provenance(row),
                "maturity": {
                    "declared": True,
                    "implemented": True,
                    "configured": configured,
                    "authorised": permissions["complete"],
                    "contractExecutionReady": contract_ready,
                    "executionReady": invocation_ready,
                    "liveValidated": action_id in live_validated_ids,
                },
                "availability": {
                    "available": invocation_ready,
                    "state": "execution_ready" if invocation_ready else next_step["code"],
                    "reconciliationStatus": row.get("bindingStatus"),
                    "reason": row.get("reason"),
                },
                "nextStep": next_step,
            }
        )

    return {
        "schemaVersion": PLATFORM_TOOL_CATALOGUE_SCHEMA_VERSION,
        "owner": "server",
        "canonicalActionCount": len(tools),
        "rawEndpointsExposed": False,
        "mode": mode.value,
        "tools": tools,
        "summary": {
            "declared": len(tools),
            "implemented": sum(tool["maturity"]["implemented"] for tool in tools),
            "configured": sum(tool["maturity"]["configured"] for tool in tools),
            "authorised": sum(tool["maturity"]["authorised"] for tool in tools),
            "contractExecutionReady": sum(tool["maturity"]["contractExecutionReady"] for tool in tools),
            "executionReady": sum(tool["maturity"]["executionReady"] for tool in tools),
            "liveValidated": sum(tool["maturity"]["liveValidated"] for tool in tools),
        },
        "safety": {
            "canonicalIdsOnly": True,
            "unresolvedReconciliationRunnable": False,
            "mutationWithoutIndependentReadbackRunnable": False,
            "normalModeInventsBusinessContext": False,
            "personaOrCommanderGrantsAuthority": False,
        },
    }

