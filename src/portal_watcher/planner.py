"""Deterministic intent selection and plan-only workflow orchestration."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Protocol, Sequence


PLANNER_SCHEMA_VERSION = 1
PLAN_SCHEMA_VERSION = 1
UNRESOLVED_STATUSES = {"ambiguous", "needs_manual_review"}
RUNTIME_STATES = (
    "planned",
    "discovering",
    "awaiting_input",
    "awaiting_approval",
    "ready_to_execute",
    "executing",
    "awaiting_async_completion",
    "verifying",
    "completed",
    "partial_failure",
    "failed",
    "blocked",
)
STATE_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "planned": ("discovering", "awaiting_input", "awaiting_approval", "ready_to_execute", "blocked", "failed"),
    "discovering": ("awaiting_input", "awaiting_approval", "ready_to_execute", "blocked", "failed"),
    "awaiting_input": ("discovering", "awaiting_approval", "ready_to_execute", "blocked", "failed"),
    "awaiting_approval": ("ready_to_execute", "blocked", "failed"),
    "ready_to_execute": ("executing", "blocked", "failed"),
    "executing": ("awaiting_async_completion", "verifying", "partial_failure", "failed"),
    "awaiting_async_completion": ("verifying", "partial_failure", "failed"),
    "verifying": ("completed", "partial_failure", "failed"),
    "completed": (),
    "partial_failure": ("executing", "failed"),
    "failed": (),
    "blocked": (),
}
PHASE_ORDER = (
    "discovery",
    "user_input",
    "approval",
    "execution",
    "async_completion",
    "verification",
    "outcome_reporting",
)
TECHNICAL_QUESTION_MARKERS = (
    "which endpoint",
    "what endpoint",
    "which api",
    "what api",
    "api operation",
    "capability id",
    "operation id",
    "explain the api",
    "how does the api",
)


class PlannerValidationError(ValueError):
    """Raised when a planner artifact or runtime plan violates policy."""


class CandidateRanker(Protocol):
    """Extension point for future ranking; safety never depends on an implementation."""

    def rank(
        self, request: str, candidates: Sequence[dict[str, Any]]
    ) -> Sequence[dict[str, Any]]:
        """Return candidates in preferred order without adding new candidates."""


def generate_planner_registry(
    *,
    workflow_registry_path: Path,
    semantic_review_path: Path,
    output_json: Path,
    output_report: Path,
) -> dict[str, Any]:
    """Build and write the deterministic runtime-planner registry."""

    workflow_registry = _read_json(workflow_registry_path)
    semantic_review = _read_json(semantic_review_path)
    registry = build_planner_registry(workflow_registry, semantic_review)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(_pretty_json(registry), encoding="utf-8", newline="\n")
    output_report.parent.mkdir(parents=True, exist_ok=True)
    output_report.write_text(render_planner_report(registry), encoding="utf-8", newline="\n")
    return registry


def build_planner_registry(
    workflow_registry: dict[str, Any], semantic_review: dict[str, Any]
) -> dict[str, Any]:
    """Compose intent profiles, evaluations, and state policy over workflows."""

    workflows = {item["id"]: item for item in workflow_registry.get("workflows") or []}
    profiles = _intent_profiles()
    if {item["workflow_id"] for item in profiles} != set(workflows):
        raise PlannerValidationError("intent profiles do not cover the workflow registry exactly")
    evaluations = _intent_evaluations()
    dependency_index = _planner_dependency_index(profiles, evaluations, workflows)
    registry: dict[str, Any] = {
        "schema_version": PLANNER_SCHEMA_VERSION,
        "derivation": {
            "kind": "deterministic plan-only orchestration over clean-room public workflow metadata",
            "source_workflow_registry_canonical_sha256": _sha256_canonical(workflow_registry),
            "source_semantic_review_canonical_sha256": _sha256_canonical(semantic_review),
            "source_workflow_count": len(workflows),
            "live_execution_enabled": False,
            "llm_required_for_correctness": False,
        },
        "policy": {
            "selection": "rule_registry_driven",
            "discovery_first": True,
            "ask_for_technical_ids_when_discovery_exists": False,
            "exact_scope_single_use_approval_required": True,
            "unresolved_semantics_hard_blocked": True,
            "verification_required_before_success": True,
            "automatic_retry_requires_explicit_workflow_evidence": True,
            "live_execution_enabled": False,
        },
        "extension_points": {
            "candidate_ranking": "CandidateRanker protocol; may reorder only rule-derived candidates",
            "live_adapter": "future provider-neutral adapter; absent from this plan-only layer",
        },
        "state_machine": {
            "states": list(RUNTIME_STATES),
            "transitions": {state: list(STATE_TRANSITIONS[state]) for state in RUNTIME_STATES},
            "guards": {
                "executing": "all business context resolved and exact-scope approvals granted",
                "completed": "all registered verification criteria passed",
                "partial_failure_retry": "workflow explicitly permits retry or continuation",
            },
        },
        "intent_profiles": profiles,
        "evaluations": evaluations,
        "dependency_index": dependency_index,
    }
    registry["summary"] = _planner_summary(registry, workflow_registry, semantic_review)
    registry["validation"] = validate_planner_registry(
        registry, workflow_registry, semantic_review
    )
    return registry


def select_workflow(
    request: str,
    planner_registry: dict[str, Any],
    workflow_registry: dict[str, Any],
    *,
    ranker: CandidateRanker | None = None,
) -> dict[str, Any]:
    """Select one registered workflow, or return a non-executable decision."""

    normalized = _normalize(request)
    if not normalized:
        return _selection("no_match", request, reason="The request contains no business intent.")
    if _is_technical_question(normalized):
        return _selection(
            "informational",
            request,
            reason="The request is a technical question, so it must not trigger execution planning.",
        )
    workflow_by_id = {
        item["id"]: item for item in workflow_registry.get("workflows") or []
    }
    candidates: list[dict[str, Any]] = []
    for profile in planner_registry.get("intent_profiles") or []:
        score, reasons = _profile_score(normalized, profile)
        if score >= profile["minimum_score"]:
            workflow = workflow_by_id[profile["workflow_id"]]
            candidates.append(
                {
                    "workflow_id": profile["workflow_id"],
                    "profile_id": profile["id"],
                    "score": score,
                    "reasons": reasons,
                    "runnable": workflow["runnable"],
                    "product": workflow["product"],
                }
            )
    candidates.sort(key=lambda item: (-item["score"], item["workflow_id"]))
    if ranker is not None and candidates:
        ranked = list(ranker.rank(request, tuple(candidates)))
        if sorted(item["workflow_id"] for item in ranked) != sorted(
            item["workflow_id"] for item in candidates
        ):
            raise PlannerValidationError("candidate ranker added, removed, or duplicated candidates")
        candidates = ranked
    if not candidates:
        return _selection(
            "no_match",
            request,
            reason="No registered business workflow met the deterministic matching threshold.",
        )
    best = candidates[0]
    tied = [item for item in candidates if item["score"] == best["score"]]
    if len(tied) > 1:
        return _selection(
            "ambiguous",
            request,
            reason="Multiple registered workflows matched equally; product or business scope is required.",
            candidates=tied,
        )
    workflow = workflow_by_id[best["workflow_id"]]
    decision = "selected" if workflow["runnable"] else "blocked"
    reason = "; ".join(best["reasons"])
    if not workflow["runnable"]:
        reason = f"{reason}. The best-matching workflow is blocked by unresolved public semantics."
    return _selection(
        decision,
        request,
        reason=reason,
        workflow_id=best["workflow_id"],
        candidates=candidates,
    )


def build_runtime_plan(
    request: str,
    *,
    planner_registry: dict[str, Any],
    workflow_registry: dict[str, Any],
    semantic_review: dict[str, Any],
    known_context: dict[str, Any] | None = None,
    approval_grants: dict[str, Any] | None = None,
    ranker: CandidateRanker | None = None,
) -> dict[str, Any]:
    """Build a deterministic, serializable plan without making live API calls."""

    context = dict(known_context or {})
    grants = dict(approval_grants or {})
    selection = select_workflow(
        request, planner_registry, workflow_registry, ranker=ranker
    )
    plan_id = "runtime-plan:" + _sha256_canonical(
        {"request": request, "known_context": context, "approval_grants": grants}
    )
    base: dict[str, Any] = {
        "schema_version": PLAN_SCHEMA_VERSION,
        "plan_id": plan_id,
        "request": request,
        "selection": selection,
        "execution_mode": "plan_only_no_live_api_calls",
        "live_execution_enabled": False,
    }
    if selection["decision"] not in {"selected", "blocked"}:
        base.update(
            {
                "state": "blocked",
                "execution_enabled": False,
                "blockers": [
                    {
                        "code": selection["decision"],
                        "description": selection["reason"],
                    }
                ],
                "phases": [],
                "ordered_capabilities": [],
            }
        )
        return base

    workflows = {item["id"]: item for item in workflow_registry["workflows"]}
    workflow = workflows[selection["workflow_id"]]
    provenance = {item["capability_id"]: item for item in workflow["evidence"]}
    context_resolution = _resolve_context(workflow, context)
    approval_resolution = _resolve_approvals(workflow, context, grants)
    unresolved = {
        item["capabilityId"]
        for item in semantic_review.get("items") or []
        if item.get("status") in UNRESOLVED_STATUSES
    }
    unresolved_dependencies = sorted(set(workflow["required_capabilities"]) & unresolved)
    blockers = list(workflow["blockers"])
    if unresolved_dependencies and not blockers:
        blockers.append(
            {
                "code": "unresolved_semantic_capability",
                "description": "One or more required capabilities have unresolved public semantics.",
                "capability_ids": unresolved_dependencies,
            }
        )
    state = _initial_state(
        workflow,
        context_resolution,
        approval_resolution,
        blockers,
    )
    phases = _expand_phases(
        workflow, context_resolution, approval_resolution, provenance
    )
    ordered_capabilities = [
        {
            "ordinal": index,
            "phase": phase["id"],
            "step_id": activity["id"],
            "capability_id": capability_id,
            "source_type": provenance[capability_id].get("source_type", "REST"),
            "selection_role": (
                "primary"
                if capability_id
                == activity.get("primary_capability_id", activity["capability_ids"][0])
                else "fallback"
            ),
        }
        for index, (phase, activity, capability_id) in enumerate(
            (
                (phase, activity, capability_id)
                for phase in phases
                for activity in phase["activities"]
                for capability_id in activity["capability_ids"]
            ),
            start=1,
        )
    ]
    execution_authorized = state == "ready_to_execute"
    plan = {
        **base,
        "workflow": {
            "id": workflow["id"],
            "product": workflow["product"],
            "business_goal": workflow["business_goal"],
            "runnable": workflow["runnable"],
            "workflow_maturity": workflow["workflow_maturity"],
            "verification_maturity": workflow["verification_maturity"],
        },
        "state": state,
        "execution_enabled": execution_authorized,
        "context_resolution": context_resolution,
        "approval_resolution": approval_resolution,
        "phases": phases,
        "ordered_capabilities": ordered_capabilities,
        "execution_sources": {
            "available_source_types": sorted(
                {item.get("source_type", "REST") for item in workflow["evidence"]}
            ),
            "mcp_preferred_step_ids": sorted(
                item["id"]
                for field in ("discovery_steps", "execution_steps", "verification_steps")
                for item in workflow[field]
                if item.get("source_preference") == "prefer_mcp_with_rest_fallback"
            ),
            "rest_fallback_capability_ids": sorted(
                {
                    capability_id
                    for field in ("discovery_steps", "execution_steps", "verification_steps")
                    for item in workflow[field]
                    for capability_id in item.get("fallback_capability_ids") or []
                    if capability_id.startswith("tr-public:")
                }
            ),
            "live_adapters_validated": False,
        },
        "verification_criteria": [
            {
                "step_id": item["id"],
                "capability_id": item["capability_id"],
                "fallback_capability_ids": item.get("fallback_capability_ids", []),
                "source_preference": item.get("source_preference"),
                "success_criteria": item["success_criteria"],
                "verification_level": item["verification_level"],
            }
            for item in workflow["verification_steps"]
        ],
        "async_policy": workflow["async_behaviour"],
        "failure_policy": {
            **workflow["partial_failure_behaviour"],
            "permitted_operator_actions": _permitted_failure_actions(workflow),
        },
        "blockers": blockers,
        "maturity": {
            "planning": workflow["workflow_maturity"],
            "verification": workflow["verification_maturity"],
            "live_execution": "not_implemented_or_validated",
            "success_validated": False,
        },
        "provenance": [
            _provenance_record(provenance[capability_id])
            for capability_id in workflow["required_capabilities"]
        ],
        "safety": {
            "unresolved_capabilities": unresolved_dependencies,
            "all_required_context_resolved": context_resolution["complete"],
            "all_exact_scope_approvals_granted": approval_resolution["complete"],
            "verification_required_before_success": True,
            "execution_authorized": execution_authorized,
        },
    }
    validate_runtime_plan(plan, workflow, semantic_review)
    return plan


def validate_runtime_plan(
    plan: dict[str, Any], workflow: dict[str, Any], semantic_review: dict[str, Any]
) -> dict[str, Any]:
    """Validate canonical traceability and hard planning gates."""

    if plan.get("workflow", {}).get("id") != workflow["id"]:
        raise PlannerValidationError("runtime plan workflow identity mismatch")
    phases = plan.get("phases") or []
    if [item["id"] for item in phases] != list(PHASE_ORDER):
        raise PlannerValidationError("runtime plan phases are absent or out of order")
    required = set(workflow["required_capabilities"])
    evidence_by_capability = {
        item["capability_id"]: item for item in workflow.get("evidence") or []
    }
    for phase in phases:
        for activity in phase["activities"]:
            capability_ids = activity.get("capability_ids") or []
            if not capability_ids:
                raise PlannerValidationError(
                    f"runtime activity lacks canonical capability traceability: {activity.get('id')}"
                )
            if any(
                not item.startswith(("tr-public:", "mcp-public:"))
                for item in capability_ids
            ):
                raise PlannerValidationError("runtime plan contains a non-canonical capability")
            if not set(capability_ids).issubset(required):
                raise PlannerValidationError("runtime plan uses a capability outside the workflow")
            provenance_ids = {
                item["capability_id"] for item in activity.get("provenance") or []
            }
            if not set(capability_ids).issubset(provenance_ids):
                raise PlannerValidationError("runtime activity provenance is incomplete")
            if not set(capability_ids).issubset(evidence_by_capability):
                raise PlannerValidationError("workflow evidence is incomplete")
    unresolved = {
        item["capabilityId"]
        for item in semantic_review.get("items") or []
        if item.get("status") in UNRESOLVED_STATUSES
    }
    unresolved_dependencies = required & unresolved
    if plan.get("execution_enabled") and unresolved_dependencies:
        raise PlannerValidationError("runnable plan contains unresolved semantic capabilities")
    if not workflow["runnable"] and plan.get("state") != "blocked":
        raise PlannerValidationError("blocked workflow was promoted to a runnable state")
    execution_activities = {
        item["id"]: item
        for phase in phases
        if phase["id"] == "execution"
        for item in phase["activities"]
    }
    for step in workflow["execution_steps"]:
        runtime_step = execution_activities.get(f"execution:{step['id']}")
        if runtime_step is None:
            raise PlannerValidationError("runtime plan omits a registered execution step")
        if runtime_step.get("capability_ids") != [step["capability_id"]]:
            raise PlannerValidationError("runtime execution capability does not match workflow")
        if runtime_step.get("approval_boundary_id") != step.get("approval_boundary_id"):
            raise PlannerValidationError("runtime execution step changed its approval boundary")
        semantic_classes = evidence_by_capability[step["capability_id"]].get(
            "semantic_classes"
        ) or []
        consequential = any(
            marker in semantic_class.lower()
            for semantic_class in semantic_classes
            for marker in ("approval-worthy", "destructive", "privileged", "write")
        )
        if consequential and not step.get("approval_boundary_id"):
            raise PlannerValidationError("consequential execution step lacks approval boundary")
    expected_verification = [
        {
            "step_id": item["id"],
            "capability_id": item["capability_id"],
            "fallback_capability_ids": item.get("fallback_capability_ids", []),
            "source_preference": item.get("source_preference"),
            "success_criteria": item["success_criteria"],
            "verification_level": item["verification_level"],
        }
        for item in workflow["verification_steps"]
    ]
    if not expected_verification or plan.get("verification_criteria") != expected_verification:
        raise PlannerValidationError("runtime plan omits required verification semantics")
    if plan.get("execution_enabled"):
        if not plan["approval_resolution"]["complete"]:
            raise PlannerValidationError("execution enabled without exact-scope approval")
        if not plan["context_resolution"]["complete"]:
            raise PlannerValidationError("execution enabled with unresolved business context")
        if not workflow.get("verification_steps"):
            raise PlannerValidationError("execution enabled without required verification")
    if plan.get("state") == "completed":
        raise PlannerValidationError("a plan-only artifact cannot initially report completion")
    return {
        "valid": True,
        "phase_count": len(phases),
        "activity_count": sum(len(item["activities"]) for item in phases),
        "canonical_capability_references": len(plan["ordered_capabilities"]),
    }


def validate_state_transition(
    current: str,
    target: str,
    *,
    plan: dict[str, Any] | None = None,
    verification_passed: bool = False,
) -> None:
    """Reject invalid lifecycle transitions and unsafe guarded transitions."""

    if current not in STATE_TRANSITIONS or target not in RUNTIME_STATES:
        raise PlannerValidationError(f"unknown runtime state transition: {current} -> {target}")
    if target not in STATE_TRANSITIONS[current]:
        raise PlannerValidationError(f"invalid runtime state transition: {current} -> {target}")
    if current == "partial_failure" and target == "executing" and plan is not None:
        policy = plan.get("failure_policy") or {}
        if not (policy.get("automatic_retry") or policy.get("continue_after_failure")):
            raise PlannerValidationError("workflow evidence does not permit retry or continuation")
    if target == "executing" and plan is not None:
        safety = plan.get("safety") or {}
        if not safety.get("execution_authorized"):
            raise PlannerValidationError("execution transition lacks context or exact-scope approval")
    if target == "completed":
        if not verification_passed:
            raise PlannerValidationError("completion requires all verification criteria to pass")
        if plan is not None and not plan.get("verification_criteria"):
            raise PlannerValidationError("completion requires registered verification semantics")


def partial_outcome(
    plan: dict[str, Any],
    *,
    completed_step_ids: Sequence[str],
    failed_step_id: str,
    unattempted_step_ids: Sequence[str],
) -> dict[str, Any]:
    """Model a conservative partial result without fabricating rollback or retry."""

    known_steps = {
        item["id"] for phase in plan.get("phases") or [] for item in phase["activities"]
    }
    supplied = {*completed_step_ids, failed_step_id, *unattempted_step_ids}
    if not supplied.issubset(known_steps):
        raise PlannerValidationError("partial outcome references an unknown runtime step")
    policy = plan.get("failure_policy") or {}
    return {
        "state": "partial_failure",
        "completed_step_ids": list(completed_step_ids),
        "failed_step_id": failed_step_id,
        "unattempted_step_ids": list(unattempted_step_ids),
        "retry_allowed": bool(policy.get("automatic_retry")),
        "continue_allowed": bool(policy.get("continue_after_failure")),
        "stop_and_report_required": not (
            policy.get("automatic_retry") or policy.get("continue_after_failure")
        ),
        "required_report": policy.get("required_report"),
        "rollback_inferred": False,
        "idempotency_inferred": False,
    }


def explain_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Return a stable UX/Claude reconciliation view of a runtime plan."""

    workflow = plan.get("workflow") or {}
    context = plan.get("context_resolution") or {}
    approvals = plan.get("approval_resolution") or {}
    return {
        "plan_id": plan["plan_id"],
        "decision": plan["selection"]["decision"],
        "selected_workflow": workflow.get("id"),
        "product": workflow.get("product"),
        "why_it_matched": plan["selection"]["reason"],
        "state": plan["state"],
        "discovered_or_known_context": context.get("resolved", []),
        "discovery_first_context": context.get("to_discover", []),
        "required_business_inputs": context.get("required_business_inputs", []),
        "technical_identifiers_requested": context.get("technical_identifiers_requested", []),
        "approval_scope": approvals.get("boundaries", []),
        "ordered_capabilities": plan.get("ordered_capabilities", []),
        "verification_criteria": plan.get("verification_criteria", []),
        "blockers": plan.get("blockers", []),
        "maturity": plan.get("maturity", {}),
        "provenance": plan.get("provenance", []),
    }


def assess_planner_impact(
    workflow_impact: dict[str, Any], planner_registry: dict[str, Any]
) -> dict[str, Any]:
    """Map watcher/workflow impact to planner profiles and intent evaluations."""

    impacted_workflows = {
        item["workflow_id"] for item in workflow_impact.get("impacted_workflows") or []
    }
    by_workflow = {
        item["workflow_id"]: item
        for item in (planner_registry.get("dependency_index") or {}).get("by_workflow") or []
    }
    affected = []
    for workflow_id in sorted(impacted_workflows):
        entry = by_workflow.get(workflow_id)
        if entry:
            affected.append(
                {
                    "workflow_id": workflow_id,
                    "intent_profile_ids": entry["intent_profile_ids"],
                    "evaluation_ids": entry["evaluation_ids"],
                }
            )
    return {
        "review_required": bool(affected),
        "impacted_workflow_count": len(affected),
        "impacted_intent_profile_count": sum(len(item["intent_profile_ids"]) for item in affected),
        "impacted_evaluation_count": sum(len(item["evaluation_ids"]) for item in affected),
        "impacted_planner_assets": affected,
    }


def validate_planner_registry(
    planner_registry: dict[str, Any],
    workflow_registry: dict[str, Any],
    semantic_review: dict[str, Any],
) -> dict[str, Any]:
    """Run every committed intent evaluation and structural invariant."""

    derivation = planner_registry.get("derivation") or {}
    if derivation.get("source_workflow_registry_canonical_sha256") != _sha256_canonical(
        workflow_registry
    ):
        raise PlannerValidationError("planner source workflow hash mismatch")
    if derivation.get("source_semantic_review_canonical_sha256") != _sha256_canonical(
        semantic_review
    ):
        raise PlannerValidationError("planner source semantic-review hash mismatch")
    profiles = planner_registry.get("intent_profiles") or []
    if profiles != sorted(profiles, key=lambda item: item["workflow_id"]):
        raise PlannerValidationError("intent profiles are not deterministically sorted")
    evaluations = planner_registry.get("evaluations") or []
    if evaluations != sorted(evaluations, key=lambda item: item["id"]):
        raise PlannerValidationError("intent evaluations are not deterministically sorted")
    outcomes: dict[str, int] = {}
    for case in evaluations:
        plan = build_runtime_plan(
            case["request"],
            planner_registry=planner_registry,
            workflow_registry=workflow_registry,
            semantic_review=semantic_review,
            known_context=case.get("known_context"),
            approval_grants=case.get("approval_grants"),
        )
        actual = {
            "decision": plan["selection"]["decision"],
            "workflow_id": plan["selection"].get("workflow_id"),
            "state": plan["state"],
        }
        expected = case["expected"]
        if actual != expected:
            raise PlannerValidationError(
                f"intent evaluation mismatch: {case['id']} expected {expected}, got {actual}"
            )
        outcomes[actual["decision"]] = outcomes.get(actual["decision"], 0) + 1
        if case.get("assert_no_technical_id_question"):
            requested = (plan.get("context_resolution") or {}).get(
                "technical_identifiers_requested", []
            )
            if requested:
                raise PlannerValidationError(
                    f"evaluation requested technical identifiers: {case['id']}"
                )
    expected_index = _planner_dependency_index(
        profiles,
        evaluations,
        {item["id"]: item for item in workflow_registry["workflows"]},
    )
    if planner_registry.get("dependency_index") != expected_index:
        raise PlannerValidationError("planner dependency index is incomplete")
    state_machine = planner_registry.get("state_machine") or {}
    if state_machine.get("states") != list(RUNTIME_STATES):
        raise PlannerValidationError("runtime state inventory mismatch")
    if state_machine.get("transitions") != {
        state: list(STATE_TRANSITIONS[state]) for state in RUNTIME_STATES
    }:
        raise PlannerValidationError("runtime transition table mismatch")
    return {
        "valid": True,
        "intent_profiles_validated": len(profiles),
        "intent_evaluations_passed": len(evaluations),
        "evaluation_outcomes": dict(sorted(outcomes.items())),
        "runtime_states_validated": len(RUNTIME_STATES),
        "runtime_transition_edges_validated": sum(len(items) for items in STATE_TRANSITIONS.values()),
        "deterministic_ordering_verified": True,
        "live_calls_made": 0,
    }


def render_planner_report(planner_registry: dict[str, Any]) -> str:
    """Render planner coverage, outcomes, products, and contract gaps."""

    summary = planner_registry["summary"]
    lines = [
        "# Deterministic workflow runtime planner",
        "",
        "This registry maps business intent to canonical workflows and expands them into plan-only runtime phases. It makes no live API calls.",
        "",
        f"- Intent profiles: **{summary['intent_profile_count']}**",
        f"- Intent evaluations: **{summary['intent_evaluation_count']}**",
        f"- Runtime states: **{summary['runtime_state_count']}**",
        f"- Allowed transition edges: **{summary['runtime_transition_edge_count']}**",
        f"- Live adapters: **0**",
        "",
        "## Evaluation outcomes",
        "",
        "| Decision | Cases |",
        "|---|---:|",
    ]
    for decision, count in summary["evaluation_outcomes"].items():
        lines.append(f"| `{decision}` | {count} |")
    lines.extend(
        [
            "",
            "## Product coverage",
            "",
            "| Product | Intent profiles | Runnable | Blocked | Evaluation cases |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for product in summary["products"]:
        lines.append(
            f"| {product['product']} | {product['intent_profile_count']} | "
            f"{product['runnable_profile_count']} | {product['blocked_profile_count']} | "
            f"{product['evaluation_count']} |"
        )
    lines.extend(
        [
            "",
            "## Safety and maturity",
            "",
            "- Discovery-backed selections are resolved before user questions; the planner does not ask for technical IDs when registered discovery steps can obtain them.",
            "- Consequential execution remains disabled until every approval boundary has an exact matching scope.",
            "- Blocked workflows and unresolved semantic capabilities cannot become runnable plans.",
            "- Completion is unavailable until every registered verification criterion passes.",
            "- Partial failures stop and report unless workflow metadata explicitly permits retry or continuation.",
            "- The output is contract-tested/synthetic planning evidence, not live execution or success maturity.",
            "",
            "## Remaining public-contract gaps",
            "",
        ]
    )
    for gap in summary["contract_gaps"]:
        lines.append(f"- {gap}")
    return "\n".join(lines) + "\n"


def _selection(
    decision: str,
    request: str,
    *,
    reason: str,
    workflow_id: str | None = None,
    candidates: Sequence[dict[str, Any]] = (),
) -> dict[str, Any]:
    result = {
        "decision": decision,
        "normalized_request": _normalize(request),
        "reason": reason,
        "candidates": list(candidates),
    }
    if workflow_id is not None:
        result["workflow_id"] = workflow_id
    return result


def _profile_score(normalized: str, profile: dict[str, Any]) -> tuple[int, list[str]]:
    tokens = set(normalized.split())
    pattern_hits = [item for item in profile["patterns"] if item in normalized]
    product_hits = [item for item in profile["product_terms"] if item in normalized]
    action_hits = [item for item in profile["action_terms"] if item in tokens or item in normalized]
    object_hits = [item for item in profile["object_terms"] if item in tokens or item in normalized]
    if not pattern_hits and (not action_hits or not object_hits):
        return 0, []
    score = sum(40 + len(item.split()) for item in pattern_hits)
    score += 12 * len(product_hits) + 6 * len(action_hits) + 4 * len(object_hits)
    reasons = []
    if pattern_hits:
        reasons.append("matched registered intent phrase(s): " + ", ".join(pattern_hits))
    if product_hits:
        reasons.append("matched product scope: " + ", ".join(product_hits))
    if action_hits or object_hits:
        reasons.append(
            "matched business action/object terms: "
            + ", ".join([*action_hits, *object_hits])
        )
    return score, reasons


def _resolve_context(workflow: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    discovery_capabilities = [
        capability_id
        for item in workflow["discovery_steps"]
        for capability_id in [
            item["capability_id"],
            *(item.get("fallback_capability_ids") or []),
        ]
    ]
    execution_capabilities = [item["capability_id"] for item in workflow["execution_steps"]]
    resolved = []
    to_discover = []
    required_business_inputs = []
    for item in workflow["user_inputs"]:
        name = item["name"]
        kind = "discovery_selection" if item["source"] == "discovery" else "business_input"
        if name in context:
            resolved.append({"name": name, "kind": kind, "source": "known_context"})
        elif item["source"] == "discovery":
            to_discover.append(
                {
                    "name": name,
                    "kind": kind,
                    "description": item["description"],
                    "resolution": "discover_then_confirm_business_selection",
                    "capability_ids": discovery_capabilities,
                }
            )
        else:
            required_business_inputs.append(
                {
                    "name": name,
                    "kind": kind,
                    "description": item["description"],
                    "question": f"Please provide {item['description'].rstrip('.').lower()}.",
                    "capability_ids": execution_capabilities,
                }
            )
    supplied_technical = sorted(
        key for key in context if key.lower().endswith(("_id", "_ids", "identifier", "identifiers"))
    )
    return {
        "complete": not to_discover and not required_business_inputs,
        "resolved": sorted(resolved, key=lambda item: item["name"]),
        "to_discover": sorted(to_discover, key=lambda item: item["name"]),
        "required_business_inputs": sorted(required_business_inputs, key=lambda item: item["name"]),
        "technical_identifiers_supplied": supplied_technical,
        "technical_identifiers_requested": [],
    }


def _resolve_approvals(
    workflow: dict[str, Any], context: dict[str, Any], grants: dict[str, Any]
) -> dict[str, Any]:
    boundaries = []
    for boundary in workflow["approval_boundaries"]:
        expected_scope = {
            name: context[name] for name in boundary["scope_inputs"] if name in context
        }
        missing_scope = sorted(set(boundary["scope_inputs"]) - set(expected_scope))
        grant = grants.get(boundary["id"])
        supplied_scope = grant.get("scope") if isinstance(grant, dict) else None
        if missing_scope:
            status = "awaiting_context"
        elif not isinstance(supplied_scope, dict):
            status = "required"
        elif supplied_scope != expected_scope:
            status = "invalid_scope"
        else:
            status = "granted_exact_scope"
        boundaries.append(
            {
                "id": boundary["id"],
                "kind": boundary["kind"],
                "status": status,
                "exact_action_scope": boundary["exact_action_scope"],
                "scope_inputs": boundary["scope_inputs"],
                "missing_scope_inputs": missing_scope,
                "capability_ids": boundary["capability_ids"],
                "approval_is_single_use": boundary["approval_is_single_use"],
            }
        )
    return {
        "complete": all(item["status"] == "granted_exact_scope" for item in boundaries),
        "boundaries": boundaries,
    }


def _initial_state(
    workflow: dict[str, Any],
    context_resolution: dict[str, Any],
    approval_resolution: dict[str, Any],
    blockers: Sequence[dict[str, Any]],
) -> str:
    if not workflow["runnable"] or blockers:
        return "blocked"
    if context_resolution["to_discover"]:
        return "discovering"
    if context_resolution["required_business_inputs"]:
        return "awaiting_input"
    if not approval_resolution["complete"]:
        return "awaiting_approval"
    return "ready_to_execute"


def _expand_phases(
    workflow: dict[str, Any],
    context_resolution: dict[str, Any],
    approval_resolution: dict[str, Any],
    provenance: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    def activity(
        activity_id: str,
        kind: str,
        description: str,
        capability_ids: Sequence[str],
        **extra: Any,
    ) -> dict[str, Any]:
        ids = list(dict.fromkeys(capability_ids))
        return {
            "id": activity_id,
            "kind": kind,
            "description": description,
            "capability_ids": ids,
            "provenance": [_provenance_record(provenance[item]) for item in ids],
            **extra,
        }

    discovery = [
        activity(
            f"discovery:{item['id']}",
            "capability",
            item["intent"],
            [item["capability_id"], *(item.get("fallback_capability_ids") or [])],
            primary_capability_id=item["capability_id"],
            fallback_capability_ids=item.get("fallback_capability_ids", []),
            source_preference=item.get("source_preference"),
        )
        for item in workflow["discovery_steps"]
    ]
    input_by_name = {
        item["name"]: item
        for item in [
            *context_resolution["resolved"],
            *context_resolution["to_discover"],
            *context_resolution["required_business_inputs"],
        ]
    }
    user_input = []
    for item in workflow["user_inputs"]:
        resolution = input_by_name[item["name"]]
        ids = resolution.get("capability_ids") or (
            [step["capability_id"] for step in workflow["discovery_steps"]]
            if item["source"] == "discovery"
            else [step["capability_id"] for step in workflow["execution_steps"]]
        )
        user_input.append(
            activity(
                f"input:{item['name']}",
                "context_resolution",
                item["description"],
                ids,
                input_name=item["name"],
                source=item["source"],
                resolution=(
                    "known"
                    if item["name"] in {entry["name"] for entry in context_resolution["resolved"]}
                    else "discovery_first"
                    if item["source"] == "discovery"
                    else "ask_business_input"
                ),
            )
        )
    approval_by_id = {item["id"]: item for item in approval_resolution["boundaries"]}
    approvals = [
        activity(
            f"approval:{item['id']}",
            "exact_scope_approval",
            item["exact_action_scope"],
            item["capability_ids"],
            approval_boundary_id=item["id"],
            status=approval_by_id[item["id"]]["status"],
            scope_inputs=item["scope_inputs"],
            single_use=item["approval_is_single_use"],
        )
        for item in workflow["approval_boundaries"]
    ]
    execution = [
        activity(
            f"execution:{item['id']}",
            "capability",
            item["intent"],
            [item["capability_id"]],
            approval_boundary_id=item.get("approval_boundary_id"),
            on_failure=item.get("on_failure"),
        )
        for item in workflow["execution_steps"]
    ]
    async_data = workflow["async_behaviour"]
    status_ids = set(async_data.get("status_capability_ids") or [])
    async_steps = [
        activity(
            f"async:{item['id']}",
            "bounded_poll",
            item["intent"],
            [item["capability_id"]],
            poll_policy=async_data.get("poll"),
            success_criteria=item["success_criteria"],
        )
        for item in workflow["verification_steps"]
        if item["capability_id"] in status_ids
    ]
    verification = [
        activity(
            f"verification:{item['id']}",
            "readback",
            item["intent"],
            [item["capability_id"], *(item.get("fallback_capability_ids") or [])],
            primary_capability_id=item["capability_id"],
            fallback_capability_ids=item.get("fallback_capability_ids", []),
            source_preference=item.get("source_preference"),
            success_criteria=item["success_criteria"],
            verification_level=item["verification_level"],
        )
        for item in workflow["verification_steps"]
    ]
    verification_ids = [
        capability_id
        for item in workflow["verification_steps"]
        for capability_id in [
            item["capability_id"],
            *(item.get("fallback_capability_ids") or []),
        ]
    ]
    outcome = [
        activity(
            "outcome:report",
            "final_outcome",
            "Report completed, failed, and unattempted steps; claim success only after every verification criterion passes.",
            verification_ids,
            success_requires_all_verification=True,
        )
    ]
    return [
        {"id": "discovery", "activities": discovery},
        {"id": "user_input", "activities": user_input},
        {"id": "approval", "activities": approvals},
        {"id": "execution", "activities": execution},
        {"id": "async_completion", "activities": async_steps},
        {"id": "verification", "activities": verification},
        {"id": "outcome_reporting", "activities": outcome},
    ]


def _provenance_record(evidence: dict[str, Any]) -> dict[str, Any]:
    return {
        key: evidence[key]
        for key in (
            "capability_id",
            "reference_id",
            "reference_page_url",
            "spec_key",
            "spec_family_key",
            "sha256",
            "semantic_review_id",
            "semantic_review_status",
            "source_type",
            "source_id",
            "hash_scope",
        )
        if key in evidence
    }


def _permitted_failure_actions(workflow: dict[str, Any]) -> list[str]:
    policy = workflow["partial_failure_behaviour"]
    actions = []
    if policy.get("automatic_retry"):
        actions.append("retry")
    if policy.get("continue_after_failure"):
        actions.append("continue")
    actions.append("stop_and_report")
    return actions


def _planner_dependency_index(
    profiles: Sequence[dict[str, Any]],
    evaluations: Sequence[dict[str, Any]],
    workflows: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    return {
        "by_workflow": [
            {
                "workflow_id": workflow_id,
                "intent_profile_ids": sorted(
                    item["id"] for item in profiles if item["workflow_id"] == workflow_id
                ),
                "evaluation_ids": sorted(
                    item["id"]
                    for item in evaluations
                    if item.get("expected", {}).get("workflow_id") == workflow_id
                ),
                "capability_ids": workflows[workflow_id]["required_capabilities"],
            }
            for workflow_id in sorted(workflows)
        ]
    }


def _planner_summary(
    planner_registry: dict[str, Any],
    workflow_registry: dict[str, Any],
    semantic_review: dict[str, Any],
) -> dict[str, Any]:
    workflows = {item["id"]: item for item in workflow_registry["workflows"]}
    evaluations = planner_registry["evaluations"]
    outcomes: dict[str, int] = {}
    for item in evaluations:
        decision = item["expected"]["decision"]
        outcomes[decision] = outcomes.get(decision, 0) + 1
    products = []
    for product in sorted({item["product"] for item in workflows.values()}, key=str.lower):
        ids = {item["id"] for item in workflows.values() if item["product"] == product}
        products.append(
            {
                "product": product,
                "intent_profile_count": sum(
                    item["workflow_id"] in ids for item in planner_registry["intent_profiles"]
                ),
                "runnable_profile_count": sum(workflows[item_id]["runnable"] for item_id in ids),
                "blocked_profile_count": sum(not workflows[item_id]["runnable"] for item_id in ids),
                "evaluation_count": sum(
                    item.get("expected", {}).get("workflow_id") in ids for item in evaluations
                ),
            }
        )
    unresolved = sum(
        item.get("status") in UNRESOLVED_STATUSES
        for item in semantic_review.get("items") or []
    )
    return {
        "intent_profile_count": len(planner_registry["intent_profiles"]),
        "intent_evaluation_count": len(evaluations),
        "evaluation_outcomes": dict(sorted(outcomes.items())),
        "runtime_state_count": len(RUNTIME_STATES),
        "runtime_transition_edge_count": sum(len(items) for items in STATE_TRANSITIONS.values()),
        "products": products,
        "unresolved_semantic_capability_count": unresolved,
        "contract_gaps": [
            "Exact asynchronous terminal values are often absent or not normalized in the public contracts.",
            "Tax Provision sync exposes state observation, not proof of synchronized data correctness.",
            "Public contracts do not establish credentials, licensing, tenant availability, idempotency, or live success.",
            "Five workflows remain blocked by unresolved semantic capabilities.",
        ],
    }


def _intent_profiles() -> list[dict[str, Any]]:
    definitions = [
        ("calendar.calculate_obligation_due_dates.v1", ["calculate obligation due dates", "calculate due dates"], ["calendar"], ["calculate"], ["due date", "due dates", "obligation"]),
        ("calendar.schedule_due_date.v1", ["schedule due date", "create due date"], ["calendar"], ["schedule", "create", "add"], ["due date", "deadline", "obligation"]),
        ("corporate_tax.download_generated_print.v1", ["download generated print", "retrieve generated print"], ["corporate tax"], ["download", "retrieve"], ["generated print", "print"]),
        ("corporate_tax.run_report.v1", ["run corporate tax report"], ["corporate tax"], ["run", "generate", "start"], ["report"]),
        ("corporate_tax.submit_return_for_efiling.v1", ["submit return for e filing", "efile corporate tax return"], ["corporate tax"], ["submit", "efile", "file"], ["return", "e filing", "efiling"]),
        ("dataflow.create_request.v1", ["create dataflow request"], ["dataflow"], ["create", "open", "start"], ["request"]),
        ("general_ledger_manager.publish_master_trial_balance.v1", ["publish master trial balance", "create master trial balance"], ["general ledger manager", "glm"], ["publish", "create"], ["master trial balance", "trial balance"]),
        ("highq.create_isheet_record.v1", ["create highq isheet record", "add isheet record"], ["highq"], ["create", "add"], ["isheet record", "isheet", "record"]),
        ("highq.generate_impersonation_context.v1", ["generate impersonation context", "impersonate highq user"], ["highq"], ["impersonate", "generate"], ["impersonation", "user", "context"]),
        ("income_tax.generate_tax_return_document.v1", ["generate tax return document", "create income tax document"], ["income tax"], ["generate", "create", "print"], ["tax return document", "return document", "document"]),
        ("tax_provision.trigger_datalake_sync.v1", ["trigger datalake sync", "start datalake sync"], ["tax provision"], ["trigger", "start", "sync", "synchronize"], ["datalake", "sync"]),
        ("tax_provision_classic.assign_units_to_subconsolidation.v1", ["assign units to subconsolidation"], ["tax provision classic"], ["assign"], ["units", "subconsolidation"]),
        ("tax_provision_classic.export_single_data_type.v1", ["export single data type"], ["tax provision classic"], ["export"], ["data type", "dataset"]),
        ("tax_provision_classic.run_bridge_import.v1", ["run bridge import", "import bridge csv"], ["tax provision classic"], ["run", "import", "upload"], ["bridge import", "bridge", "csv"]),
        ("tax_provision_classic.run_report.v1", ["run tax provision classic report"], ["tax provision classic"], ["run", "generate", "submit"], ["report"]),
    ]
    return sorted(
        [
            {
                "id": f"intent-profile:{workflow_id}",
                "workflow_id": workflow_id,
                "patterns": sorted(patterns),
                "product_terms": sorted(products),
                "action_terms": sorted(actions),
                "object_terms": sorted(objects),
                "minimum_score": 8,
            }
            for workflow_id, patterns, products, actions, objects in definitions
        ],
        key=lambda item: item["workflow_id"],
    )


def _intent_evaluations() -> list[dict[str, Any]]:
    cases = [
        _case("positive-calendar", "Schedule the due date for this calendar obligation", "selected", "calendar.schedule_due_date.v1", "discovering", category="positive_runnable"),
        _case("positive-dataflow", "Create a DataFlow request for the client period", "selected", "dataflow.create_request.v1", "discovering", category="positive_runnable"),
        _case("positive-glm", "Publish a master trial balance in GLM", "selected", "general_ledger_manager.publish_master_trial_balance.v1", "discovering", category="positive_runnable"),
        _case("positive-corporate-report", "Run the Corporate Tax report", "selected", "corporate_tax.run_report.v1", "discovering", category="positive_runnable"),
        _case("positive-efile", "Submit this Corporate Tax return for e-filing", "selected", "corporate_tax.submit_return_for_efiling.v1", "discovering", category="positive_runnable"),
        _case("positive-income-document", "Generate the Income Tax return document", "selected", "income_tax.generate_tax_return_document.v1", "discovering", category="positive_runnable"),
        _case("positive-tax-provision-sync", "Trigger the Tax Provision Datalake sync", "selected", "tax_provision.trigger_datalake_sync.v1", "discovering", category="positive_runnable"),
        _case("positive-tpc-import", "Run the Tax Provision Classic bridge import", "selected", "tax_provision_classic.run_bridge_import.v1", "discovering", category="positive_runnable"),
        _case("positive-tpc-report", "Run the Tax Provision Classic report", "selected", "tax_provision_classic.run_report.v1", "discovering", category="positive_runnable"),
        _case("positive-highq", "Create a HighQ iSheet record", "selected", "highq.create_isheet_record.v1", "discovering", category="positive_runnable"),
        _case("blocked-calendar-calculation", "Calculate obligation due dates", "blocked", "calendar.calculate_obligation_due_dates.v1", "blocked", category="blocked_workflow"),
        _case("blocked-print", "Download the generated Corporate Tax print", "blocked", "corporate_tax.download_generated_print.v1", "blocked", category="blocked_workflow"),
        _case("blocked-tpc-export", "Export a single Tax Provision Classic data type", "blocked", "tax_provision_classic.export_single_data_type.v1", "blocked", category="blocked_workflow"),
        _case("blocked-tpc-assignment", "Assign units to a Tax Provision Classic subconsolidation", "blocked", "tax_provision_classic.assign_units_to_subconsolidation.v1", "blocked", category="blocked_workflow"),
        _case("blocked-highq-impersonation", "Impersonate a HighQ user", "blocked", "highq.generate_impersonation_context.v1", "blocked", category="blocked_workflow"),
        _case("ambiguous-report", "Run a report", "ambiguous", None, "blocked", category="ambiguous"),
        _case("no-match-analysis", "Prepare a transfer pricing analysis", "no_match", None, "blocked", category="no_match"),
        _case("no-match-weather", "Tell me tomorrow's weather", "no_match", None, "blocked", category="no_match"),
        _case("technical-endpoint", "Which endpoint creates a DataFlow request?", "informational", None, "blocked", category="technical_question"),
        _case("technical-capability", "What capability ID runs a Corporate Tax report?", "informational", None, "blocked", category="technical_question"),
        _case("missing-discovery", "Create a DataFlow request", "selected", "dataflow.create_request.v1", "discovering", category="missing_context", assert_no_technical_id_question=True),
        _case("missing-business-input", "Create a HighQ iSheet record", "selected", "highq.create_isheet_record.v1", "awaiting_input", category="missing_context", known_context={"isheet_selection": "synthetic permitted site and sheet"}, assert_no_technical_id_question=True),
        _case("awaiting-approval", "Schedule a calendar due date", "selected", "calendar.schedule_due_date.v1", "awaiting_approval", category="skipped_approval", known_context={"obligation_selection": "synthetic obligation", "due_date_scope": "2026-09-30"}),
        _case("invalid-approval-scope", "Schedule a calendar due date", "selected", "calendar.schedule_due_date.v1", "awaiting_approval", category="approval_scope", known_context={"obligation_selection": "synthetic obligation", "due_date_scope": "2026-09-30"}, approval_grants={"approve-due-date-create": {"scope": {"obligation_selection": "different obligation", "due_date_scope": "2026-09-30"}}}),
        _case("ready-calendar", "Schedule a calendar due date", "selected", "calendar.schedule_due_date.v1", "ready_to_execute", category="approval_scope", known_context={"obligation_selection": "synthetic obligation", "due_date_scope": "2026-09-30"}, approval_grants={"approve-due-date-create": {"scope": {"obligation_selection": "synthetic obligation", "due_date_scope": "2026-09-30"}}}),
        _case("discovery-id-avoidance", "Create a DataFlow request for Acme", "selected", "dataflow.create_request.v1", "discovering", category="discovery_first", known_context={"request_properties": "synthetic request properties"}, assert_no_technical_id_question=True),
        _case("blocked-unresolved-explicit", "Generate a HighQ impersonation context", "blocked", "highq.generate_impersonation_context.v1", "blocked", category="unresolved_capability_attempt"),
        _case("blocked-unresolved-calculation", "Calculate calendar obligation due dates", "blocked", "calendar.calculate_obligation_due_dates.v1", "blocked", category="unresolved_capability_attempt"),
        _case("product-disambiguation-corporate", "Generate a Corporate Tax report", "selected", "corporate_tax.run_report.v1", "discovering", category="product_disambiguation"),
        _case("product-disambiguation-tpc", "Generate a Tax Provision Classic report", "selected", "tax_provision_classic.run_report.v1", "discovering", category="product_disambiguation"),
    ]
    return sorted(cases, key=lambda item: item["id"])


def _case(
    case_id: str,
    request: str,
    decision: str,
    workflow_id: str | None,
    state: str,
    *,
    category: str,
    known_context: dict[str, Any] | None = None,
    approval_grants: dict[str, Any] | None = None,
    assert_no_technical_id_question: bool = False,
) -> dict[str, Any]:
    return {
        "id": f"planner-eval:{case_id}",
        "category": category,
        "request": request,
        "known_context": known_context or {},
        "approval_grants": approval_grants or {},
        "expected": {"decision": decision, "workflow_id": workflow_id, "state": state},
        "assert_no_technical_id_question": assert_no_technical_id_question,
    }


def _is_technical_question(normalized: str) -> bool:
    return any(marker in normalized for marker in TECHNICAL_QUESTION_MARKERS)


def _normalize(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(value).lower()))


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise PlannerValidationError(f"expected a JSON object: {path}")
    return value


def _pretty_json(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256_canonical(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()
