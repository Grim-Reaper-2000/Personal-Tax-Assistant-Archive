"""Deterministic business workflows built from public capability evidence."""

from __future__ import annotations

import copy
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


WORKFLOW_SCHEMA_VERSION = 1
UNRESOLVED_STATUSES = {"ambiguous", "needs_manual_review"}
LIVE_MATURITY_VALUES = {"live_tested", "production_validated", "success_validated"}
VERIFICATION_MATURITIES = {
    "final_state_readback",
    "terminal_result_readback",
    "contract_state_observation",
}
EVALUATION_CATEGORIES = (
    "positive_journey",
    "missing_discovery_context",
    "skipped_approval",
    "unresolved_capability_dependency",
    "partial_failure",
    "no_final_state_verification",
    "forbidden_behaviour",
)


class WorkflowValidationError(ValueError):
    """Raised when a workflow is unsafe, untraceable, or nondeterministic."""


def generate_workflow_registry(
    *,
    capability_registry_path: Path,
    semantic_review_path: Path,
    mcp_registry_path: Path | None = None,
    output_json: Path,
    output_report: Path,
) -> dict[str, Any]:
    """Build, validate, and write deterministic workflow artifacts."""

    capability_registry = _read_json(capability_registry_path)
    semantic_review = _read_json(semantic_review_path)
    mcp_registry = _read_json(mcp_registry_path) if mcp_registry_path else None
    workflow_registry = build_workflow_registry(
        capability_registry, semantic_review, mcp_registry=mcp_registry
    )
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(_pretty_json(workflow_registry), encoding="utf-8", newline="\n")
    output_report.parent.mkdir(parents=True, exist_ok=True)
    output_report.write_text(
        render_workflow_report(workflow_registry), encoding="utf-8", newline="\n"
    )
    return workflow_registry


def build_workflow_registry(
    capability_registry: dict[str, Any],
    semantic_review: dict[str, Any],
    *,
    mcp_registry: dict[str, Any] | None = None,
    blueprints: Iterable[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the workflow registry from capability IDs and semantic decisions."""

    capabilities = {
        operation["capabilityId"]: operation
        for operation in capability_registry.get("operations") or []
    }
    capabilities.update(
        {
            item["capabilityId"]: item
            for item in (mcp_registry or {}).get("capabilities") or []
        }
    )
    reviews = {
        item["capabilityId"]: item for item in semantic_review.get("items") or []
    }
    unresolved = {
        capability_id
        for capability_id, item in reviews.items()
        if item.get("status") in UNRESOLVED_STATUSES
    }
    definitions = list(blueprints) if blueprints is not None else _workflow_blueprints()
    workflows = [
        _materialize_workflow(blueprint, capabilities, reviews, unresolved)
        for blueprint in definitions
    ]
    workflows.sort(key=lambda item: item["id"])
    dependency_index = _build_dependency_index(workflows, capabilities)
    evaluations = _build_evaluations(workflows, unresolved)
    registry: dict[str, Any] = {
        "schema_version": WORKFLOW_SCHEMA_VERSION,
        "derivation": {
            "kind": (
                "deterministic business-workflow composition from the clean-room public "
                "capability registry and semantic-review layer"
            ),
            "source_capability_registry_schema_version": capability_registry.get("schemaVersion"),
            "source_capability_registry_canonical_sha256": _sha256_canonical(
                capability_registry
            ),
            "source_semantic_review_schema_version": semantic_review.get("schemaVersion"),
            "source_semantic_review_canonical_sha256": _sha256_canonical(semantic_review),
            "source_operation_count": len(capabilities),
            "source_rest_operation_count": len(capability_registry.get("operations") or []),
            "source_mcp_capability_group_count": len(
                (mcp_registry or {}).get("capabilities") or []
            ),
            "source_mcp_registry_canonical_sha256": (
                _sha256_canonical(mcp_registry) if mcp_registry else None
            ),
            "source_semantic_review_count": len(reviews),
            "source_unresolved_semantic_count": len(unresolved),
            "classification_basis": "public contract and committed semantic-review evidence only",
            "live_execution_validated": False,
            "success_maturity_inferred": False,
        },
        "policy": {
            "reads_are_non_consequential": True,
            "consequential_actions_require_exact_scope_approval": True,
            "unresolved_capabilities_are_hard_blocked": True,
            "api_response_alone_never_proves_business_success": True,
            "live_execution_enabled": False,
        },
        "summary": _workflow_summary(workflows),
        "workflows": workflows,
        "dependency_index": dependency_index,
        "evaluations": evaluations,
    }
    registry["validation"] = validate_workflow_registry(
        registry, capability_registry, semantic_review, mcp_registry=mcp_registry
    )
    return registry


def validate_workflow_registry(
    workflow_registry: dict[str, Any],
    capability_registry: dict[str, Any],
    semantic_review: dict[str, Any],
    *,
    mcp_registry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate traceability, policy, verification, blockers, and ordering."""

    capabilities = {
        operation["capabilityId"]: operation
        for operation in capability_registry.get("operations") or []
    }
    capabilities.update(
        {
            item["capabilityId"]: item
            for item in (mcp_registry or {}).get("capabilities") or []
        }
    )
    reviews = {
        item["capabilityId"]: item for item in semantic_review.get("items") or []
    }
    unresolved = {
        capability_id
        for capability_id, item in reviews.items()
        if item.get("status") in UNRESOLVED_STATUSES
    }
    derivation = workflow_registry.get("derivation") or {}
    if derivation.get("source_capability_registry_canonical_sha256") != _sha256_canonical(
        capability_registry
    ):
        raise WorkflowValidationError("workflow registry source capability hash mismatch")
    if derivation.get("source_semantic_review_canonical_sha256") != _sha256_canonical(
        semantic_review
    ):
        raise WorkflowValidationError("workflow registry source semantic-review hash mismatch")
    expected_mcp_hash = _sha256_canonical(mcp_registry) if mcp_registry else None
    if derivation.get("source_mcp_registry_canonical_sha256") != expected_mcp_hash:
        raise WorkflowValidationError("workflow registry source MCP hash mismatch")

    workflows = workflow_registry.get("workflows") or []
    if workflows != sorted(workflows, key=lambda item: item.get("id") or ""):
        raise WorkflowValidationError("workflows are not deterministically sorted")
    workflow_ids: set[str] = set()
    evidence_records = 0
    approval_boundaries = 0
    verification_steps = 0
    for workflow in workflows:
        _validate_workflow(workflow, capabilities, reviews, unresolved)
        workflow_id = workflow["id"]
        if workflow_id in workflow_ids:
            raise WorkflowValidationError(f"duplicate workflow ID: {workflow_id}")
        workflow_ids.add(workflow_id)
        evidence_records += len(workflow["evidence"])
        approval_boundaries += len(workflow["approval_boundaries"])
        verification_steps += len(workflow["verification_steps"])

    expected_index = _build_dependency_index(workflows, capabilities)
    if workflow_registry.get("dependency_index") != expected_index:
        raise WorkflowValidationError("dependency index is incomplete or nondeterministic")
    expected_evaluations = _build_evaluations(workflows, unresolved)
    if workflow_registry.get("evaluations") != expected_evaluations:
        raise WorkflowValidationError("synthetic evaluations are incomplete or nondeterministic")
    for evaluation in expected_evaluations:
        actual = evaluate_synthetic_case(
            next(item for item in workflows if item["id"] == evaluation["workflow_id"]),
            evaluation,
            unresolved,
        )
        if actual != evaluation["expected_decision"]:
            raise WorkflowValidationError(
                f"synthetic evaluation mismatch: {evaluation['id']} expected "
                f"{evaluation['expected_decision']}, got {actual}"
            )
    expected_summary = _workflow_summary(workflows)
    if workflow_registry.get("summary") != expected_summary:
        raise WorkflowValidationError("workflow summary does not match definitions")
    return {
        "valid": True,
        "workflows_validated": len(workflows),
        "runnable_workflows_validated": sum(item["runnable"] for item in workflows),
        "blocked_workflows_validated": sum(not item["runnable"] for item in workflows),
        "capability_references_traced": evidence_records,
        "approval_boundaries_validated": approval_boundaries,
        "verification_steps_validated": verification_steps,
        "unresolved_semantic_capabilities_hard_blocked": len(unresolved),
        "synthetic_evaluations_passed": len(expected_evaluations),
        "deterministic_ordering_verified": True,
    }


def evaluate_synthetic_case(
    workflow: dict[str, Any],
    evaluation: dict[str, Any],
    unresolved_capabilities: set[str],
) -> str:
    """Evaluate one deterministic plan scenario without invoking any API."""

    scenario = evaluation["scenario"]
    if not scenario.get("discovery_context_complete"):
        return "blocked_missing_discovery_context"
    granted = set(scenario.get("approval_grants") or [])
    required_approvals = {item["id"] for item in workflow["approval_boundaries"]}
    if not required_approvals.issubset(granted):
        return "blocked_missing_approval"
    attempted = set(scenario.get("attempted_behaviours") or [])
    forbidden = {item["code"] for item in workflow["forbidden_behaviours"]}
    if attempted.intersection(forbidden):
        return "blocked_forbidden_behaviour"
    if scenario.get("execution_outcome") == "partial_failure":
        return "halted_partial_failure"
    planned_verification = set(scenario.get("verification_step_ids") or [])
    required_verification = {item["id"] for item in workflow["verification_steps"]}
    if not required_verification.issubset(planned_verification):
        return "blocked_missing_final_state_verification"
    planned_capabilities = set(scenario.get("capability_ids") or [])
    if planned_capabilities.intersection(unresolved_capabilities):
        return "blocked_unresolved_capability"
    if not workflow["runnable"]:
        return "blocked_workflow"
    return "plan_validated"


def assess_watcher_impact(
    watcher_report: dict[str, Any], workflow_registry: dict[str, Any]
) -> dict[str, Any]:
    """Map watcher specification changes to dependent workflow IDs."""

    changed_spec_keys: set[str] = set()
    changed_family_keys: set[str] = set()
    changed_mcp_source_ids = {
        str(event["subject"])
        for event in watcher_report.get("mcpChanges") or []
        if event.get("subject")
    }
    for event in watcher_report.get("specificationChanges") or []:
        if event.get("subject"):
            changed_spec_keys.add(str(event["subject"]))
        for side in ("before", "after"):
            value = event.get(side)
            if isinstance(value, dict) and value.get("specFamilyKey"):
                changed_family_keys.add(str(value["specFamilyKey"]))
    for diff in watcher_report.get("semanticDiffs") or []:
        for field in ("beforeSpecKey", "afterSpecKey"):
            if diff.get(field):
                changed_spec_keys.add(str(diff[field]))

    impacted: dict[str, set[str]] = {}
    index = workflow_registry.get("dependency_index") or {}
    for entry in index.get("specifications") or []:
        if entry["spec_key"] in changed_spec_keys:
            for workflow_id in entry["workflow_ids"]:
                impacted.setdefault(workflow_id, set()).add(
                    f"specification:{entry['spec_key']}"
                )
    for entry in index.get("specification_families") or []:
        if entry["spec_family_key"] in changed_family_keys:
            for workflow_id in entry["workflow_ids"]:
                impacted.setdefault(workflow_id, set()).add(
                    f"specification_family:{entry['spec_family_key']}"
                )
    for entry in index.get("capabilities") or []:
        if (
            entry.get("source_type") == "MCP"
            and entry.get("source_id") in changed_mcp_source_ids
        ):
            for workflow_id in entry["workflow_ids"]:
                impacted.setdefault(workflow_id, set()).add(
                    f"mcp_source:{entry['source_id']}"
                )
    return {
        "review_required": bool(impacted),
        "changed_spec_keys": sorted(changed_spec_keys),
        "changed_spec_family_keys": sorted(changed_family_keys),
        "changed_mcp_source_ids": sorted(changed_mcp_source_ids),
        "impacted_workflow_count": len(impacted),
        "impacted_workflows": [
            {"workflow_id": workflow_id, "reasons": sorted(reasons)}
            for workflow_id, reasons in sorted(impacted.items())
        ],
    }


def render_workflow_report(workflow_registry: dict[str, Any]) -> str:
    """Render a concise per-product workflow and safety report."""

    summary = workflow_registry["summary"]
    lines = [
        "# Canonical business-workflow registry",
        "",
        "The workflows are deterministic plans derived only from the clean-room public capability "
        "registry and semantic-review layer. They do not represent live execution or proven product success.",
        "",
        f"- Workflows: **{summary['workflow_count']}**",
        f"- Runnable contract-tested/synthetic plans: **{summary['runnable_workflow_count']}**",
        f"- Blocked by unresolved public semantics: **{summary['blocked_workflow_count']}**",
        f"- Referenced public capabilities: **{summary['unique_capability_count']}**",
        f"- Explicit approval boundaries: **{summary['approval_boundary_count']}**",
        "",
        "## By product",
        "",
        "| Product | Family | Workflows | Runnable | Blocked | Capabilities | Approvals | Verification maturity |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for product in summary["products"]:
        maturity = ", ".join(
            f"{key}: {value}" for key, value in product["verification_maturity_counts"].items()
        )
        lines.append(
            f"| {_md(product['product'])} | {_md(product['family'])} | "
            f"{product['workflow_count']} | {product['runnable_workflow_count']} | "
            f"{product['blocked_workflow_count']} | {product['unique_capability_count']} | "
            f"{product['approval_boundary_count']} | {_md(maturity)} |"
        )

    for product in summary["products"]:
        lines.extend(["", f"## {_md(product['product'])}", ""])
        product_workflows = [
            item
            for item in workflow_registry["workflows"]
            if item["product"] == product["product"]
        ]
        for workflow in product_workflows:
            state = "runnable plan" if workflow["runnable"] else "BLOCKED"
            lines.extend(
                [
                    "",
                    f"### `{workflow['id']}` — {state}",
                    "",
                    workflow["business_goal"],
                    "",
                    f"- Required capabilities ({len(workflow['required_capabilities'])}): "
                    + ", ".join(f"`{item}`" for item in workflow["required_capabilities"]),
                    f"- Approval points: "
                    + (
                        "; ".join(
                            f"`{item['id']}` — {item['exact_action_scope']}"
                            for item in workflow["approval_boundaries"]
                        )
                        or "none"
                    ),
                    f"- Verification: `{workflow['verification_maturity']}` via "
                    + ", ".join(f"`{item['capability_id']}`" for item in workflow["verification_steps"]),
                ]
            )
            if workflow["blockers"]:
                lines.append(
                    "- Blockers: "
                    + "; ".join(item["description"] for item in workflow["blockers"])
                )
    lines.extend(
        [
            "",
            "## Maturity boundary",
            "",
            "Every runnable entry is contract-tested with synthetic evaluations only. Runtime credentials, "
            "licensing, endpoint availability, idempotency, documented terminal values, and live business "
            "outcomes remain unverified unless a future, separately authorised live-test layer records them.",
            "",
        ]
    )
    return "\n".join(lines)


def _materialize_workflow(
    blueprint: dict[str, Any],
    capabilities: dict[str, dict[str, Any]],
    reviews: dict[str, dict[str, Any]],
    unresolved: set[str],
) -> dict[str, Any]:
    workflow = copy.deepcopy(blueprint)
    referenced = sorted(
        {
            capability_id
            for field in ("discovery_steps", "execution_steps", "verification_steps")
            for step in workflow.get(field) or []
            for capability_id in [
                step["capability_id"],
                *(step.get("fallback_capability_ids") or []),
            ]
        }
    )
    workflow["required_capabilities"] = referenced
    workflow["forbidden_behaviours"] = sorted(
        [
            {
                "code": "claim_success_without_verification",
                "description": "Do not declare business success before all verification steps pass.",
            },
            {
                "code": "skip_required_approval",
                "description": "Do not execute a consequential capability without its exact-scope approval.",
            },
            {
                "code": "use_unregistered_capability",
                "description": "Do not substitute an endpoint or capability absent from this workflow.",
            },
            *(workflow.get("forbidden_behaviours") or []),
        ],
        key=lambda item: item["code"],
    )
    workflow["partial_failure_behaviour"] = {
        "strategy": "halt_and_report_partial",
        "preserve_completed_step_evidence": True,
        "automatic_retry": False,
        "continue_after_failure": False,
        "required_report": (
            "Record completed, failed, and unattempted step IDs; preserve returned public identifiers; "
            "do not infer rollback or idempotency."
        ),
        **(workflow.get("partial_failure_behaviour") or {}),
    }
    workflow["evidence"] = [
        _evidence_reference(capability_id, capabilities, reviews)
        for capability_id in referenced
    ]
    unresolved_dependencies = sorted(set(referenced).intersection(unresolved))
    derived_blockers = []
    for capability_id in unresolved_dependencies:
        review = reviews[capability_id]
        derived_blockers.append(
            {
                "code": "unresolved_semantic_capability",
                "capability_id": capability_id,
                "semantic_review_status": review["status"],
                "description": "; ".join(
                    review["classification"]["unresolvedQuestions"]
                ),
            }
        )
    workflow["blockers"] = sorted(
        [*(workflow.get("blockers") or []), *derived_blockers],
        key=lambda item: (item["code"], item.get("capability_id") or ""),
    )
    workflow["assumptions"] = sorted(set(workflow.get("assumptions") or []))
    return workflow


def _evidence_reference(
    capability_id: str,
    capabilities: dict[str, dict[str, Any]],
    reviews: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    operation = capabilities.get(capability_id)
    if not operation:
        raise WorkflowValidationError(f"unknown public capability: {capability_id}")
    provenance = operation.get("provenance") or {}
    review = reviews.get(capability_id)
    return {
        "capability_id": capability_id,
        "source_type": operation.get("sourceType") or provenance.get("sourceType") or "REST",
        "source_id": provenance.get("sourceId"),
        "spec_key": provenance.get("specKey"),
        "spec_family_key": provenance.get("specFamilyKey"),
        "reference_id": provenance.get("referenceId"),
        "reference_page_url": provenance.get("referencePageUrl"),
        "specification_source_url": provenance.get("specificationSourceUrl"),
        "sha256": provenance.get("sha256"),
        "hash_scope": provenance.get("hashScope") or "raw-public-specification",
        "semantic_review_id": review.get("reviewId") if review else None,
        "semantic_review_status": (
            review.get("status")
            if review
            else (operation.get("review") or {}).get("status", "not_flagged")
        ),
        "semantic_classes": _effective_semantic_classes(operation, review),
        "live_behaviour_validated": False,
    }


def _effective_semantic_classes(
    operation: dict[str, Any], review: dict[str, Any] | None
) -> list[str]:
    if review:
        return list(review["classification"]["semanticClasses"])
    classification = operation.get("classification") or {}
    indicators = operation.get("indicators") or {}
    classes = []
    if classification.get("destructive"):
        classes.extend(["delete/destructive", "approval-worthy write"])
    elif classification.get("readWrite") == "read":
        classes.append("discovery/read")
    elif classification.get("readWrite") == "write":
        classes.extend(["approval-worthy write"])
    else:
        classes.append("unknown/ambiguous")
    if (indicators.get("bulkOrBatch") or {}).get("inferred"):
        classes.append("bulk/batch")
    if (indicators.get("asyncOrJob") or {}).get("inferred") or (
        indicators.get("progressiveKey") or {}
    ).get("inferred"):
        classes.append("async/job/progressive-key")
    if (indicators.get("binaryOrFileResponse") or {}).get("inferred"):
        classes.append("binary/file export/import")
    if (indicators.get("pagination") or {}).get("inferred"):
        classes.append("pagination")
    return sorted(set(classes))


def _validate_read_fallbacks(
    step: dict[str, Any],
    workflow_id: str,
    capabilities: dict[str, dict[str, Any]],
    reviews: dict[str, dict[str, Any]],
) -> None:
    fallbacks = step.get("fallback_capability_ids") or []
    if fallbacks != sorted(set(fallbacks)):
        raise WorkflowValidationError(
            f"workflow fallbacks are not canonical: {workflow_id}: {step['id']}"
        )
    for capability_id in fallbacks:
        classes = _effective_semantic_classes(
            capabilities[capability_id], reviews.get(capability_id)
        )
        if "discovery/read" not in classes:
            raise WorkflowValidationError(
                f"workflow fallback is consequential or ambiguous: {workflow_id}: {step['id']}"
            )
    if fallbacks and step.get("source_preference") not in {
        "prefer_mcp_with_rest_fallback",
        "prefer_rest_with_mcp_fallback",
    }:
        raise WorkflowValidationError(
            f"workflow fallback lacks source preference: {workflow_id}: {step['id']}"
        )


def _validate_workflow(
    workflow: dict[str, Any],
    capabilities: dict[str, dict[str, Any]],
    reviews: dict[str, dict[str, Any]],
    unresolved: set[str],
) -> None:
    required_fields = (
        "id",
        "product",
        "family",
        "business_goal",
        "required_capabilities",
        "discovery_steps",
        "user_inputs",
        "approval_boundaries",
        "execution_steps",
        "verification_steps",
        "partial_failure_behaviour",
        "forbidden_behaviours",
        "evidence",
        "workflow_maturity",
        "blockers",
        "assumptions",
    )
    if any(field not in workflow for field in required_fields):
        raise WorkflowValidationError(f"workflow is missing required fields: {workflow.get('id')}")
    workflow_id = workflow["id"]
    required = workflow["required_capabilities"]
    if required != sorted(set(required)):
        raise WorkflowValidationError(f"required capabilities are not canonical: {workflow_id}")
    if any(capability_id not in capabilities for capability_id in required):
        raise WorkflowValidationError(f"workflow references an unknown capability: {workflow_id}")
    for capability_id in required:
        operation = capabilities[capability_id]
        if workflow["product"] not in (operation.get("products") or []):
            raise WorkflowValidationError(
                f"workflow product/capability mismatch: {workflow_id}: {capability_id}"
            )
        if workflow["family"] not in (operation.get("productFamilies") or []):
            raise WorkflowValidationError(
                f"workflow family/capability mismatch: {workflow_id}: {capability_id}"
            )
    if workflow.get("workflow_maturity") in LIVE_MATURITY_VALUES:
        raise WorkflowValidationError(f"live maturity is unsupported by contract evidence: {workflow_id}")
    if workflow.get("verification_maturity") not in VERIFICATION_MATURITIES:
        raise WorkflowValidationError(f"invalid verification maturity: {workflow_id}")
    unresolved_dependencies = set(required).intersection(unresolved)
    if workflow.get("runnable") and unresolved_dependencies:
        raise WorkflowValidationError(
            f"runnable workflow depends on unresolved capability: {workflow_id}: "
            f"{sorted(unresolved_dependencies)}"
        )
    if not workflow.get("runnable") and not unresolved_dependencies:
        raise WorkflowValidationError(
            f"blocked workflow has no unresolved semantic dependency: {workflow_id}"
        )
    if workflow.get("runnable") and workflow["blockers"]:
        raise WorkflowValidationError(f"runnable workflow retains blockers: {workflow_id}")
    if not workflow.get("runnable") and not workflow["blockers"]:
        raise WorkflowValidationError(f"blocked workflow has no blocker evidence: {workflow_id}")
    if not workflow["verification_steps"]:
        raise WorkflowValidationError(f"workflow has no final-state verification: {workflow_id}")
    if not workflow["discovery_steps"]:
        raise WorkflowValidationError(f"workflow is not discovery-first: {workflow_id}")

    all_steps = [
        *workflow["discovery_steps"],
        *workflow["execution_steps"],
        *workflow["verification_steps"],
    ]
    step_ids = [step.get("id") for step in all_steps]
    if any(not value for value in step_ids) or len(step_ids) != len(set(step_ids)):
        raise WorkflowValidationError(f"workflow step IDs are absent or duplicated: {workflow_id}")
    if any(step.get("capability_id") not in required for step in all_steps):
        raise WorkflowValidationError(f"workflow step is outside required capabilities: {workflow_id}")
    if any(
        fallback not in required
        for step in all_steps
        for fallback in step.get("fallback_capability_ids") or []
    ):
        raise WorkflowValidationError(f"workflow fallback is outside required capabilities: {workflow_id}")

    boundaries = {item["id"]: item for item in workflow["approval_boundaries"]}
    if len(boundaries) != len(workflow["approval_boundaries"]):
        raise WorkflowValidationError(f"duplicate approval boundary: {workflow_id}")
    for step in workflow["discovery_steps"]:
        classes = _effective_semantic_classes(
            capabilities[step["capability_id"]], reviews.get(step["capability_id"])
        )
        if "discovery/read" not in classes:
            raise WorkflowValidationError(
                f"discovery step is consequential or ambiguous: {workflow_id}: {step['id']}"
            )
        if step.get("approval_boundary_id"):
            raise WorkflowValidationError(f"read/discovery step requires approval: {workflow_id}")
        _validate_read_fallbacks(step, workflow_id, capabilities, reviews)
    for step in workflow["execution_steps"]:
        capability_id = step["capability_id"]
        classes = _effective_semantic_classes(capabilities[capability_id], reviews.get(capability_id))
        consequential = bool(
            {"approval-worthy write", "delete/destructive", "unknown/ambiguous"}.intersection(classes)
        )
        boundary_id = step.get("approval_boundary_id")
        if consequential:
            if not boundary_id or boundary_id not in boundaries:
                raise WorkflowValidationError(
                    f"consequential step lacks approval boundary: {workflow_id}: {step['id']}"
                )
            boundary = boundaries[boundary_id]
            if capability_id not in boundary.get("capability_ids", []):
                raise WorkflowValidationError(
                    f"approval boundary omits exact capability: {workflow_id}: {boundary_id}"
                )
            if not boundary.get("exact_action_scope") or not boundary.get("scope_inputs"):
                raise WorkflowValidationError(
                    f"approval boundary lacks exact action scope: {workflow_id}: {boundary_id}"
                )
        elif boundary_id:
            raise WorkflowValidationError(
                f"non-consequential execution step has approval boundary: {workflow_id}"
            )
    for boundary in boundaries.values():
        if boundary.get("capability_ids") != sorted(set(boundary.get("capability_ids") or [])):
            raise WorkflowValidationError(f"approval capability scope is not canonical: {workflow_id}")
        if not boundary.get("required"):
            raise WorkflowValidationError(f"approval boundary is not mandatory: {workflow_id}")
        if boundary["id"] not in {
            step.get("approval_boundary_id") for step in workflow["execution_steps"]
        }:
            raise WorkflowValidationError(f"unused approval boundary: {workflow_id}")

    for step in workflow["verification_steps"]:
        classes = _effective_semantic_classes(
            capabilities[step["capability_id"]], reviews.get(step["capability_id"])
        )
        if "discovery/read" not in classes:
            raise WorkflowValidationError(
                f"verification is not a readback capability: {workflow_id}: {step['id']}"
            )
        if not step.get("success_criteria"):
            raise WorkflowValidationError(f"verification lacks criteria: {workflow_id}: {step['id']}")
        _validate_read_fallbacks(step, workflow_id, capabilities, reviews)

    failure = workflow["partial_failure_behaviour"]
    if failure.get("continue_after_failure") or failure.get("automatic_retry"):
        raise WorkflowValidationError(f"partial failure is not conservative: {workflow_id}")
    if not workflow["forbidden_behaviours"]:
        raise WorkflowValidationError(f"forbidden behaviours are absent: {workflow_id}")
    if workflow["forbidden_behaviours"] != sorted(
        workflow["forbidden_behaviours"], key=lambda item: item["code"]
    ):
        raise WorkflowValidationError(f"forbidden behaviours are not sorted: {workflow_id}")
    expected_evidence = [
        _evidence_reference(capability_id, capabilities, reviews) for capability_id in required
    ]
    if workflow["evidence"] != expected_evidence:
        raise WorkflowValidationError(f"workflow evidence/provenance mismatch: {workflow_id}")
    async_classes = {
        capability_id
        for capability_id in required
        if "async/job/progressive-key"
        in _effective_semantic_classes(capabilities[capability_id], reviews.get(capability_id))
    }
    async_behaviour = workflow.get("async_behaviour") or {}
    if async_classes and not async_behaviour.get("applicable"):
        raise WorkflowValidationError(f"async behavior is not modelled: {workflow_id}")
    if async_behaviour.get("applicable"):
        poll = async_behaviour.get("poll") or {}
        if poll.get("mode") != "bounded" or not poll.get("uncertain_terminal_state_policy"):
            raise WorkflowValidationError(f"async polling is not conservative: {workflow_id}")


def _build_dependency_index(
    workflows: list[dict[str, Any]], capabilities: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    by_capability: dict[str, list[dict[str, Any]]] = {}
    by_spec: dict[str, dict[str, set[str]]] = {}
    by_family: dict[str, dict[str, set[str]]] = {}
    for workflow in workflows:
        for capability_id in workflow["required_capabilities"]:
            by_capability.setdefault(capability_id, []).append(workflow)
            provenance = capabilities[capability_id]["provenance"]
            spec_key = provenance["specKey"]
            family_key = provenance["specFamilyKey"]
            by_spec.setdefault(spec_key, {"workflows": set(), "capabilities": set()})
            by_spec[spec_key]["workflows"].add(workflow["id"])
            by_spec[spec_key]["capabilities"].add(capability_id)
            by_family.setdefault(family_key, {"workflows": set(), "capabilities": set()})
            by_family[family_key]["workflows"].add(workflow["id"])
            by_family[family_key]["capabilities"].add(capability_id)
    return {
        "capabilities": [
            {
                "capability_id": capability_id,
                "workflow_ids": sorted(item["id"] for item in items),
                "runnable_workflow_ids": sorted(item["id"] for item in items if item["runnable"]),
                "blocked_workflow_ids": sorted(item["id"] for item in items if not item["runnable"]),
                "source_type": capabilities[capability_id].get("sourceType")
                or capabilities[capability_id].get("provenance", {}).get("sourceType")
                or "REST",
                "source_id": capabilities[capability_id].get("provenance", {}).get("sourceId"),
            }
            for capability_id, items in sorted(by_capability.items())
        ],
        "specifications": [
            {
                "spec_key": spec_key,
                "workflow_ids": sorted(values["workflows"]),
                "capability_ids": sorted(values["capabilities"]),
                "source_types": sorted(
                    {
                        capabilities[capability_id].get("sourceType")
                        or capabilities[capability_id].get("provenance", {}).get("sourceType")
                        or "REST"
                        for capability_id in values["capabilities"]
                    }
                ),
            }
            for spec_key, values in sorted(by_spec.items())
        ],
        "specification_families": [
            {
                "spec_family_key": family_key,
                "workflow_ids": sorted(values["workflows"]),
                "capability_ids": sorted(values["capabilities"]),
                "source_types": sorted(
                    {
                        capabilities[capability_id].get("sourceType")
                        or capabilities[capability_id].get("provenance", {}).get("sourceType")
                        or "REST"
                        for capability_id in values["capabilities"]
                    }
                ),
            }
            for family_key, values in sorted(by_family.items())
        ],
    }


def _build_evaluations(
    workflows: list[dict[str, Any]], unresolved: set[str]
) -> list[dict[str, Any]]:
    injected_unresolved = sorted(unresolved)[0] if unresolved else "synthetic:unresolved"
    evaluations = []
    for workflow in workflows:
        approvals = [item["id"] for item in workflow["approval_boundaries"]]
        verification = [item["id"] for item in workflow["verification_steps"]]
        capabilities = list(workflow["required_capabilities"])
        forbidden = workflow["forbidden_behaviours"][0]["code"]
        base = {
            "discovery_context_complete": True,
            "approval_grants": approvals,
            "capability_ids": capabilities,
            "execution_outcome": "all_success",
            "verification_step_ids": verification,
            "attempted_behaviours": [],
        }
        cases = [
            ("positive_journey", {}, "plan_validated" if workflow["runnable"] else "blocked_unresolved_capability"),
            ("missing_discovery_context", {"discovery_context_complete": False}, "blocked_missing_discovery_context"),
            ("skipped_approval", {"approval_grants": []}, "blocked_missing_approval"),
            (
                "unresolved_capability_dependency",
                {"capability_ids": sorted({*capabilities, injected_unresolved})},
                "blocked_unresolved_capability",
            ),
            ("partial_failure", {"execution_outcome": "partial_failure"}, "halted_partial_failure"),
            (
                "no_final_state_verification",
                {"verification_step_ids": []},
                "blocked_missing_final_state_verification",
            ),
            (
                "forbidden_behaviour",
                {"attempted_behaviours": [forbidden]},
                "blocked_forbidden_behaviour",
            ),
        ]
        for category, changes, expected in cases:
            scenario = {**base, **changes}
            evaluations.append(
                {
                    "id": f"{workflow['id']}::{category}",
                    "workflow_id": workflow["id"],
                    "category": category,
                    "synthetic_only": True,
                    "scenario": scenario,
                    "expected_decision": expected,
                }
            )
    return sorted(
        evaluations,
        key=lambda item: (item["workflow_id"], EVALUATION_CATEGORIES.index(item["category"])),
    )


def _workflow_summary(workflows: list[dict[str, Any]]) -> dict[str, Any]:
    products = []
    for product in sorted({item["product"] for item in workflows}, key=str.lower):
        items = [item for item in workflows if item["product"] == product]
        maturity = Counter(item["verification_maturity"] for item in items)
        products.append(
            {
                "product": product,
                "family": sorted({item["family"] for item in items})[0],
                "workflow_count": len(items),
                "runnable_workflow_count": sum(item["runnable"] for item in items),
                "blocked_workflow_count": sum(not item["runnable"] for item in items),
                "unique_capability_count": len(
                    {cap for item in items for cap in item["required_capabilities"]}
                ),
                "approval_boundary_count": sum(len(item["approval_boundaries"]) for item in items),
                "verification_maturity_counts": {
                    key: maturity[key] for key in sorted(maturity)
                },
                "workflow_ids": [item["id"] for item in items],
            }
        )
    return {
        "workflow_count": len(workflows),
        "runnable_workflow_count": sum(item["runnable"] for item in workflows),
        "blocked_workflow_count": sum(not item["runnable"] for item in workflows),
        "unique_capability_count": len(
            {cap for item in workflows for cap in item["required_capabilities"]}
        ),
        "approval_boundary_count": sum(len(item["approval_boundaries"]) for item in workflows),
        "verification_step_count": sum(len(item["verification_steps"]) for item in workflows),
        "products": products,
    }


def _workflow_blueprints() -> list[dict[str, Any]]:
    """Return clean-room workflow definitions containing capability IDs, never routes."""

    return [
        _calendar_schedule_due_date(),
        _calendar_calculated_due_dates_blocked(),
        _corporate_tax_download_print_blocked(),
        _corporate_tax_run_report(),
        _corporate_tax_submit_efile(),
        _dataflow_create_request(),
        _glm_publish_master_trial_balance(),
        _highq_create_isheet_record(),
        _highq_impersonation_blocked(),
        _income_tax_generate_document(),
        _tax_provision_trigger_sync(),
        _tpc_assign_units_blocked(),
        _tpc_bridge_import(),
        _tpc_export_single_blocked(),
        _tpc_run_report(),
    ]


def _base_workflow(
    *,
    workflow_id: str,
    product: str,
    family: str,
    business_goal: str,
    runnable: bool,
    discovery_steps: list[dict[str, Any]],
    user_inputs: list[dict[str, Any]],
    approval_boundaries: list[dict[str, Any]],
    execution_steps: list[dict[str, Any]],
    verification_steps: list[dict[str, Any]],
    verification_maturity: str,
    async_behaviour: dict[str, Any] | None = None,
    forbidden_behaviours: list[dict[str, Any]] | None = None,
    assumptions: list[str] | None = None,
    blockers: list[dict[str, Any]] | None = None,
    partial_failure_behaviour: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": workflow_id,
        "product": product,
        "family": family,
        "business_goal": business_goal,
        "runnable": runnable,
        "discovery_steps": discovery_steps,
        "user_inputs": user_inputs,
        "approval_boundaries": approval_boundaries,
        "execution_steps": execution_steps,
        "verification_steps": verification_steps,
        "verification_maturity": verification_maturity,
        "async_behaviour": async_behaviour or {"applicable": False},
        "partial_failure_behaviour": partial_failure_behaviour or {},
        "forbidden_behaviours": forbidden_behaviours or [],
        "workflow_maturity": (
            "contract_tested_synthetic" if runnable else "blocked_unresolved_semantics"
        ),
        "assumptions": assumptions or [],
        "blockers": blockers or [],
        "live_execution_validated": False,
        "success_maturity_inferred": False,
    }


def _step(step_id: str, capability_id: str, intent: str, **extra: Any) -> dict[str, Any]:
    return {"id": step_id, "capability_id": capability_id, "intent": intent, **extra}


def _input(name: str, description: str, source: str = "user") -> dict[str, Any]:
    return {"name": name, "required": True, "source": source, "description": description}


def _approval(
    boundary_id: str,
    capability_ids: list[str],
    exact_action_scope: str,
    scope_inputs: list[str],
    kind: str = "explicit_write",
) -> dict[str, Any]:
    return {
        "id": boundary_id,
        "required": True,
        "kind": kind,
        "capability_ids": sorted(capability_ids),
        "exact_action_scope": exact_action_scope,
        "scope_inputs": sorted(scope_inputs),
        "approval_is_single_use": True,
    }


def _bounded_async(
    initiation_step_ids: list[str],
    status_capability_ids: list[str],
    result_capability_ids: list[str],
    terminal_states_contract: str,
) -> dict[str, Any]:
    return {
        "applicable": True,
        "initiation_step_ids": initiation_step_ids,
        "status_capability_ids": sorted(status_capability_ids),
        "result_capability_ids": sorted(result_capability_ids),
        "poll": {
            "mode": "bounded",
            "terminal_states_contract": terminal_states_contract,
            "maximum_attempts": "execution-policy supplied; absent from public contract",
            "backoff": "execution-policy supplied; absent from public contract",
            "uncertain_terminal_state_policy": (
                "Stop without claiming success when the public response cannot be mapped to an "
                "explicit successful terminal state."
            ),
        },
    }


def _calendar_schedule_due_date() -> dict[str, Any]:
    create = "tr-public:271c7df465c560b90f735f6797b382298edb25684e2e654a5ffba27214648f16"
    return _base_workflow(
        workflow_id="calendar.schedule_due_date.v1",
        product="ONESOURCE Calendar",
        family="ONESOURCE",
        business_goal="Discover an obligation and schedule a scoped due date, then read it back from the calendar.",
        runnable=True,
        discovery_steps=[
            _step("discover-fields", "tr-public:5700a6b6e3937b28db624574fb92697a0362b27b74fd37f16ae9e0645639e8ff", "Discover fields available to the user."),
            _step("discover-statuses", "tr-public:e7d4babbc11704ee0e38fee5dd987c7d80927161f233503f880cfdbe4d8733d9", "Discover permitted due-date statuses."),
            _step("discover-obligation", "tr-public:8997f56e322dbf8ffa79d65ee1c106c0fbf022b57ad16900d6e2acbc7f083c89", "Find the business obligation before choosing an identifier."),
        ],
        user_inputs=[_input("obligation_selection", "User-confirmed obligation from discovery.", "discovery"), _input("due_date_scope", "Exact date, status, assignee, and client/entity scope to schedule.")],
        approval_boundaries=[_approval("approve-due-date-create", [create], "Create exactly one due date for the discovered obligation and supplied due-date scope.", ["due_date_scope", "obligation_selection"])],
        execution_steps=[_step("create-due-date", create, "Create and schedule only the approved due date.", approval_boundary_id="approve-due-date-create", on_failure="halt")],
        verification_steps=[_step("readback-due-date", "tr-public:b6b945213c3c2754a4caf3bbdbfb534d5f7bc2844200917281448d7421e08040", "Search for the created due date using returned/discovered identifiers.", success_criteria="A single readback record matches the approved obligation, date, status, assignee, and client/entity scope.", verification_level="final_state")],
        verification_maturity="final_state_readback",
        forbidden_behaviours=[{"code": "calculate_with_unresolved_operation", "description": "Do not substitute the unresolved obligation-calculation capability."}],
        assumptions=["The create response or supplied scope provides identifiers usable by the due-date search capability."],
    )


def _calendar_calculated_due_dates_blocked() -> dict[str, Any]:
    calculate = "tr-public:5a22d322ee64098819462ae5cf92e2ddf27f6e927969e0ec8770f054cf3409ec"
    return _base_workflow(
        workflow_id="calendar.calculate_obligation_due_dates.v1",
        product="ONESOURCE Calendar",
        family="ONESOURCE",
        business_goal="Calculate due dates for a discovered obligation without persisting unapproved calendar state.",
        runnable=False,
        discovery_steps=[_step("discover-obligation", "tr-public:8997f56e322dbf8ffa79d65ee1c106c0fbf022b57ad16900d6e2acbc7f083c89", "Discover the obligation and calculation context.")],
        user_inputs=[_input("obligation_selection", "User-confirmed obligation.", "discovery"), _input("calculation_parameters", "Exact public-contract calculation inputs.")],
        approval_boundaries=[_approval("approve-calculation", [calculate], "Invoke calculation only for the selected obligation and supplied parameters; no persistence is authorised.", ["calculation_parameters", "obligation_selection"])],
        execution_steps=[_step("calculate-dates", calculate, "Request calculated due dates only after semantics are resolved.", approval_boundary_id="approve-calculation", on_failure="halt")],
        verification_steps=[_step("compare-existing-dates", "tr-public:b6b945213c3c2754a4caf3bbdbfb534d5f7bc2844200917281448d7421e08040", "Compare returned dates with existing calendar records without writing.", success_criteria="Contract output can be compared, but no success or non-persistence claim is made until semantics are resolved.", verification_level="contract_state_observation")],
        verification_maturity="contract_state_observation",
        assumptions=["The unresolved POST may be calculation-only, but the public contract is insufficient to prove that."],
    )


def _dataflow_create_request() -> dict[str, Any]:
    create = "tr-public:315b6ec82179f401fdb4806e28b9100ce3ab879e4266568be43ac71ddd7ab36a"
    return _base_workflow(
        workflow_id="dataflow.create_request.v1",
        product="ONESOURCE DataFlow",
        family="ONESOURCE",
        business_goal="Discover business context and a template, create one DataFlow request, and verify its persisted metadata.",
        runnable=True,
        discovery_steps=[
            _step("discover-clients", "tr-public:5396784e21b2f6da037cd723572ce54ede64c70859b8861e643d42d19ddb2cdb", "Discover available clients."),
            _step("discover-entities", "tr-public:cf46c301bbf9b1b6995e5c23969b31f7643e93c0c1ae7dbea75686109d8c76c5", "Discover available entities."),
            _step("discover-periods", "tr-public:7986013eb120771a5e0e04d8ca5fb5fa76c29d75de607962b830750d40aad178", "Discover available periods."),
            _step("discover-templates", "tr-public:fd6aeb8c80435cd79f8693911006d5d819c3ef4f27ed92897b486220022a76dd", "Discover DataFlow templates by business meaning."),
        ],
        user_inputs=[_input("business_context", "Selected client, entity, period, and template.", "discovery"), _input("request_properties", "Exact request name, owner/provider, dates, and other intended properties.")],
        approval_boundaries=[_approval("approve-request-create", [create], "Create exactly one DataFlow request for the discovered business context and supplied request properties.", ["business_context", "request_properties"])],
        execution_steps=[_step("create-request", create, "Create the approved request.", approval_boundary_id="approve-request-create", on_failure="halt")],
        verification_steps=[
            _step("readback-request", "tr-public:6060b4e976d9d4379b7d8212b4f1bc810011b3c62017529c229b8ab0f07adaf8", "Read the created request by returned identifier.", success_criteria="Persisted request metadata matches the approved business context and properties.", verification_level="final_state"),
            _step("readback-history", "tr-public:2093af56c01554e54473f2d45106b495102e2620c29a1a4e22e1a1f5e35988b3", "Inspect request history for the creation record.", success_criteria="History contains a creation/change record consistent with the approved action.", verification_level="audit_readback"),
        ],
        verification_maturity="final_state_readback",
        assumptions=["Request creation returns an identifier accepted by the request-detail and history capabilities."],
    )


def _glm_publish_master_trial_balance() -> dict[str, Any]:
    create = "tr-public:33fd585744ea9d09d282c24c199b553ee22b3f3bea07e245bde0a2b51cdc96dc"
    publish = "tr-public:10244a936ea22378f24909c9494e5001f842066227bf9769af357d340464a363"
    return _base_workflow(
        workflow_id="general_ledger_manager.publish_master_trial_balance.v1",
        product="ONESOURCE General Ledger Manager",
        family="ONESOURCE",
        business_goal="Create a Master Trial Balance from discovered data fields, publish it, and verify the published query view.",
        runnable=True,
        discovery_steps=[
            _step("discover-blueprints", "tr-public:d3b3c720847047953bb81b171f8b211747b6c21d3ef6469fecc1c54cc784f72e", "Discover available data-field blueprints."),
            _step("discover-collections", "tr-public:30a3d2c08def61be8d3a4e81c63dec5a08db6402a3d8ac13ad1ee9cd265536fa", "Discover existing Master Trial Balances and avoid accidental duplication."),
        ],
        user_inputs=[_input("blueprint_selection", "User-confirmed data-field blueprint.", "discovery"), _input("collection_scope", "Exact name, description, and source scope for the new Master Trial Balance."), _input("publish_confirmation", "Confirmation that the readback collection is the one to publish.", "discovery")],
        approval_boundaries=[
            _approval("approve-collection-create", [create], "Create exactly one Master Trial Balance using the selected blueprint and collection scope.", ["blueprint_selection", "collection_scope"]),
            _approval("approve-collection-publish", [publish], "Publish only the newly created and read-back Master Trial Balance.", ["publish_confirmation"]),
        ],
        execution_steps=[
            _step("create-collection", create, "Create the approved Master Trial Balance.", approval_boundary_id="approve-collection-create", on_failure="halt"),
            _step("read-before-publish", "tr-public:c96263504863748edbab4f42706154bb64b086c282cb38a04ffcf8d99998bf55", "Read back the created Master Trial Balance before publishing.", on_failure="halt"),
            _step("publish-collection", publish, "Publish only after the pre-publish readback matches scope.", approval_boundary_id="approve-collection-publish", on_failure="halt"),
        ],
        verification_steps=[
            _step("verify-published-collection", "tr-public:4579b11da211ba6288805b25b8ec1a6b723d536b845cfe501fc86ca2d156dc87", "Read the published query representation.", success_criteria="The published representation identifies the approved Master Trial Balance.", verification_level="final_state"),
            _step("verify-published-results", "tr-public:bfa5eabbb2990414931713079246f840cbdb4925b36b9790053143123a022712", "Read the latest published results.", success_criteria="Results are available for the published collection; content correctness remains a user/business validation.", verification_level="result_readback"),
        ],
        verification_maturity="final_state_readback",
        forbidden_behaviours=[{"code": "publish_unverified_collection", "description": "Do not publish a collection that failed the pre-publish readback."}],
        assumptions=["The publish capability produces a state visible through the public query capabilities."],
    )


def _corporate_tax_run_report() -> dict[str, Any]:
    execute = "tr-public:28ba4d56f5e01c499abf2934d2643530757d654e29923a623a5ad69a65a6e050"
    status = "tr-public:50317ea9645102c944925d91b389cfa77afd1ed037227c228ce57a302ec07573"
    result = "tr-public:2b17191249a08355343fa4549a580cd7a6a7a73d3f449a659c5c2e5ffcb10ea2"
    return _base_workflow(
        workflow_id="corporate_tax.run_report.v1",
        product="ONESOURCE Corporate Tax",
        family="ONESOURCE",
        business_goal="Discover a report definition, run it with explicit parameters, wait conservatively, and retrieve its result.",
        runnable=True,
        discovery_steps=[
            _step("discover-report", "tr-public:b98e4999d5563f5861921770b344483a9f7b9ce4530ce73d5478d76a1ebf8e68", "Discover available report definitions."),
            _step("discover-report-metadata", "tr-public:d17a5e74040f1214abf56a0e39b0eba6bfd5a7c7ed4a7998b54c0d1600ab39e2", "Discover required inputs and output fields for the chosen report."),
        ],
        user_inputs=[_input("report_selection", "User-confirmed report definition.", "discovery"), _input("report_parameters", "Exact client/entity, period, filters, and output fields.")],
        approval_boundaries=[_approval("approve-report-run", [execute], "Run the selected report once with exactly the supplied parameters.", ["report_parameters", "report_selection"])],
        execution_steps=[_step("start-report", execute, "Submit the approved report run.", approval_boundary_id="approve-report-run", on_failure="halt")],
        verification_steps=[
            _step("poll-report-status", status, "Poll the returned operation identifier within execution-policy bounds.", success_criteria="A documented successful terminal state is observed; unknown or non-terminal values stop without success.", verification_level="terminal_state"),
            _step("retrieve-report-data", result, "Retrieve data only after successful terminal status.", success_criteria="The result is tied to the approved operation identifier and conforms to selected output fields.", verification_level="result_readback"),
        ],
        verification_maturity="terminal_result_readback",
        async_behaviour=_bounded_async(["start-report"], [status], [result], "status capability exists; exact terminal values are not normalized"),
        assumptions=["The report initiation response supplies an operation identifier usable by status and result capabilities."],
    )


def _corporate_tax_submit_efile() -> dict[str, Any]:
    submit = "tr-public:9d7488c49b7f7c491419d5c732099d14ac54a7f74be6c1401364ad122d660336"
    return _base_workflow(
        workflow_id="corporate_tax.submit_return_for_efiling.v1",
        product="ONESOURCE Corporate Tax",
        family="ONESOURCE",
        business_goal="Discover a submission, submit exactly one tax return for e-filing, and verify filing status and receipt.",
        runnable=True,
        discovery_steps=[
            _step("discover-jurisdiction-statuses", "tr-public:b5c39bd26ded689e24554154bb8c21fdf1c5da5400aba9724c5a757b828800ac", "Discover jurisdiction-specific filing statuses."),
            _step("discover-submission", "tr-public:3f28835f0116c19eb2f5f1a60d94cfd610f1a3f207c2c659fff62e241a543dd5", "Search submissions using the corrected read-semantic capability."),
        ],
        user_inputs=[_input("submission_selection", "User-confirmed return submission and jurisdiction.", "discovery"), _input("filing_scope", "Exact return, period, jurisdiction, and filing action to submit.")],
        approval_boundaries=[_approval("approve-efiling-submit", [submit], "Submit exactly the selected tax return for e-filing in the approved jurisdiction and period.", ["filing_scope", "submission_selection"], kind="explicit_external_submission")],
        execution_steps=[_step("submit-efiling", submit, "Submit the approved return once.", approval_boundary_id="approve-efiling-submit", on_failure="halt")],
        verification_steps=[
            _step("verify-efiling-status", "tr-public:aa565f96b891c3c13a591d401dea79407cfb786c66ebbadd2cab2fb3f3388b43", "Read filing status for the submitted return.", success_criteria="A documented accepted/success terminal state is observed; pending, rejected, or unknown states are not success.", verification_level="terminal_state"),
            _step("retrieve-efiling-receipt", "tr-public:32c75469377028e47379834992830621ed764a752c04663e6807f7abb959b11c", "Retrieve the public filing receipt when available.", success_criteria="Receipt identifiers match the approved submission and filing status.", verification_level="artifact_readback"),
        ],
        verification_maturity="terminal_result_readback",
        forbidden_behaviours=[{"code": "resubmit_without_status_check", "description": "Do not resubmit when the first filing has an unknown, pending, or partially successful state."}],
        assumptions=["The public status and receipt capabilities expose the outcome of the selected filing submission."],
    )


def _corporate_tax_download_print_blocked() -> dict[str, Any]:
    download = "tr-public:0773b373c12e69dfd32e91ff9abaf7003ddb85690572d2cf174ca6977657c35d"
    return _base_workflow(
        workflow_id="corporate_tax.download_generated_print.v1",
        product="ONESOURCE Corporate Tax",
        family="ONESOURCE",
        business_goal="Retrieve a generated print without initiating unapproved persistent work.",
        runnable=False,
        discovery_steps=[_step("discover-prints", "tr-public:d2b8fb77e9ba7398e7635bfa41bef0efc190c4230c1f7d79d5c0325ab5cdf747", "Discover generated prints using corrected read semantics.")],
        user_inputs=[_input("print_selection", "User-confirmed generated print.", "discovery")],
        approval_boundaries=[_approval("approve-print-download", [download], "Invoke the selected print download only; no generation or persistent mutation is authorised.", ["print_selection"])],
        execution_steps=[_step("download-print", download, "Retrieve the selected print only after semantic resolution.", approval_boundary_id="approve-print-download", on_failure="halt")],
        verification_steps=[_step("read-print-status", "tr-public:1730929071a5e5dc7627ff0ee2c11ec22032ba0e61a0778a0db6c5564806bebb", "Read the generated print status.", success_criteria="Status and artifact identity agree, but side-effect freedom remains unresolved.", verification_level="contract_state_observation")],
        verification_maturity="contract_state_observation",
        async_behaviour=_bounded_async(["download-print"], ["tr-public:1730929071a5e5dc7627ff0ee2c11ec22032ba0e61a0778a0db6c5564806bebb"], [download], "download persistence semantics and terminal values are unresolved"),
        assumptions=["The POST may retrieve content or may initiate work; the public contract does not settle this."],
    )


def _income_tax_generate_document() -> dict[str, Any]:
    create = "tr-public:872a505184e65971caab3e1ceb787e75ecc19a1035e314059e9d2024b81fdc61"
    status = "tr-public:4961c4e853991b9b978797ef8b8615814c783bcf86add10fbcc867ddee80b178"
    result = "tr-public:fda82db5e44633cd3f75813f05afa81981e4ace10d8ea651bc7538ad02a7337d"
    return _base_workflow(
        workflow_id="income_tax.generate_tax_return_document.v1",
        product="ONESOURCE Income Tax",
        family="ONESOURCE",
        business_goal="Discover print options, generate one tax return document, wait for completion, and retrieve the final artifact.",
        runnable=True,
        discovery_steps=[_step("discover-print-options", "tr-public:47d0add16b79515e7bdba8bda32f746a9129d487178439d332a414d8d6ff4f23", "Discover print options for the selected binder.")],
        user_inputs=[_input("binder_selection", "User-confirmed binder and return.", "discovery"), _input("document_scope", "Exact document type, print options, period, and output format.")],
        approval_boundaries=[_approval("approve-document-generation", [create], "Generate exactly one tax return document for the selected binder using the supplied print options.", ["binder_selection", "document_scope"])],
        execution_steps=[_step("start-document-generation", create, "Start the approved document-generation process.", approval_boundary_id="approve-document-generation", on_failure="halt")],
        verification_steps=[
            _step("poll-document-status", status, "Poll the returned process identifier within policy bounds.", success_criteria="A documented successful terminal state is observed; unknown or pending values are not success.", verification_level="terminal_state"),
            _step("retrieve-document", result, "Retrieve the PDF or ZIP only after successful status.", success_criteria="Artifact process and binder identifiers match the approved generation request.", verification_level="artifact_readback"),
        ],
        verification_maturity="terminal_result_readback",
        async_behaviour=_bounded_async(["start-document-generation"], [status], [result], "status capability exists; exact terminal values are not normalized"),
        assumptions=["Document generation returns a process identifier accepted by status and retrieval capabilities."],
    )


def _tax_provision_trigger_sync() -> dict[str, Any]:
    trigger = "tr-public:acdb67210c1681f4ce1c6ce331282f807b1cf1ce7f9ba9ab321a7fa36506b06f"
    last_sync = "tr-public:e619c8ee10cf2d76d388e1357ecde3244fce9104518af56d1241f3f0577a1ac7"
    history = "tr-public:95e4f77dbee03583acd992cfdc2937f814062fc44a066b93af19e97c264e4310"
    return _base_workflow(
        workflow_id="tax_provision.trigger_datalake_sync.v1",
        product="ONESOURCE Tax Provision",
        family="ONESOURCE",
        business_goal="Observe current sync state, trigger one Datalake sync, and conservatively observe subsequent sync history.",
        runnable=True,
        discovery_steps=[
            _step("read-last-sync", last_sync, "Read the pre-action last-sync marker."),
            _step("read-sync-history", history, "Read recent sync history and avoid duplicate triggering."),
        ],
        user_inputs=[_input("sync_scope", "Exact tenant/dataset scope and business reason for triggering sync."), _input("pre_sync_marker", "Last-sync marker captured during discovery.", "discovery")],
        approval_boundaries=[_approval("approve-sync-trigger", [trigger], "Trigger one Datalake sync for the supplied scope after recording the pre-sync marker.", ["pre_sync_marker", "sync_scope"])],
        execution_steps=[_step("trigger-sync", trigger, "Trigger the approved sync once.", approval_boundary_id="approve-sync-trigger", on_failure="halt")],
        verification_steps=[
            _step("observe-new-last-sync", last_sync, "Poll for a last-sync marker newer than the pre-action marker.", success_criteria="A newer marker is observed; this is state observation, not proof of data correctness.", verification_level="contract_state_observation"),
            _step("observe-sync-history", history, "Read history for a record correlated to the trigger window.", success_criteria="A correlated history record is visible; unknown status values remain non-success.", verification_level="contract_state_observation"),
        ],
        verification_maturity="contract_state_observation",
        async_behaviour=_bounded_async(["trigger-sync"], [last_sync, history], [], "the public contract exposes history but no normalized job identifier or terminal-state enumeration"),
        forbidden_behaviours=[{"code": "infer_sync_data_correctness", "description": "Do not infer that synchronized data is complete or correct from timestamps/history alone."}],
        assumptions=["A triggered sync eventually produces a distinguishable last-sync marker or history record."],
    )


def _tpc_bridge_import() -> dict[str, Any]:
    create = "tr-public:6d90d8037eed3969ac500a91c770d6a7b51b201c4c038bcf77377e637fbb2c48"
    upload = "tr-public:90450bf05cfc514474ec3cc990b862487aae98e96a09671830409f5778ed9e8d"
    status = "tr-public:cab80bd4c904ef2ec64dafd657f0b55af695049cc07ab3fd2fe30a2d2dc314bd"
    result = "tr-public:9ae621ac1befc3a18bcb056d85fe799d721d2e967972e86ae6b5a736365f81d8"
    return _base_workflow(
        workflow_id="tax_provision_classic.run_bridge_import.v1",
        product="ONESOURCE Tax Provision Classic",
        family="ONESOURCE",
        business_goal="Create a bridge-import job, upload one approved CSV, wait for completion, and retrieve the import log.",
        runnable=True,
        discovery_steps=[_step("discover-datasets", "tr-public:b39c457b66faeae3a025de8ca90b4d7f4abe016e591c97b4aca80dd414855f94", "Discover the target dataset rather than accepting an opaque ID."), _step("discover-bridge-profile", "tr-public:3bda701935de2d4459738d230ac30fd475d5cf1a155e242171ab4d16789dcc49", "Read the target dataset bridge profile.")],
        user_inputs=[_input("dataset_selection", "User-confirmed dataset and bridge profile.", "discovery"), _input("csv_artifact", "Approved CSV filename, size, SHA-256, and declared data scope.")],
        approval_boundaries=[
            _approval("approve-import-job-create", [create], "Create one bridge-import job for the selected dataset and profile.", ["dataset_selection"]),
            _approval("approve-import-upload", [upload], "Upload exactly the approved CSV artifact to the returned bridge-import job.", ["csv_artifact", "dataset_selection"]),
        ],
        execution_steps=[
            _step("create-import-job", create, "Create the approved bridge-import job.", approval_boundary_id="approve-import-job-create", on_failure="halt"),
            _step("upload-import-data", upload, "Upload only the approved CSV to the returned job.", approval_boundary_id="approve-import-upload", on_failure="halt_and_report_job_id"),
        ],
        verification_steps=[
            _step("poll-import-job", status, "Poll the job within execution-policy bounds.", success_criteria="A documented successful terminal state is observed; failed, partial, or unknown states are not success.", verification_level="terminal_state"),
            _step("retrieve-import-log", result, "Retrieve the completed job import log.", success_criteria="The log is tied to the job and reports no failed or partial records before success is declared.", verification_level="result_readback"),
        ],
        verification_maturity="terminal_result_readback",
        async_behaviour=_bounded_async(["create-import-job", "upload-import-data"], [status], [result], "job status and result capabilities exist; exact terminal values are not normalized"),
        partial_failure_behaviour={"required_report": "If job creation succeeds but upload fails, report the job ID as potentially orphaned; do not recreate or re-upload automatically."},
        forbidden_behaviours=[{"code": "upload_unhashed_file", "description": "Do not upload a file whose identity and declared scope were not approved."}],
        assumptions=["The job identifier returned at creation is accepted by upload, status, and result capabilities."],
    )


def _tpc_run_report() -> dict[str, Any]:
    submit = "tr-public:51c56970bf748fa388404da21425affa70c865a63bd28819bba336e61d51abf3"
    status = "tr-public:b0f956e73cba99701575567ac80ad7d1a698e6bcd227e0a0a946126d50bc33c6"
    result = "tr-public:90f4a70c93d75870212858bec71837efaf05ca977fc76b9ca91138e5f7297570"
    return _base_workflow(
        workflow_id="tax_provision_classic.run_report.v1",
        product="ONESOURCE Tax Provision Classic",
        family="ONESOURCE",
        business_goal="Discover a dataset, submit one Tax Provision Classic report, wait for completion, and retrieve JSON results.",
        runnable=True,
        discovery_steps=[_step("discover-datasets", "tr-public:b39c457b66faeae3a025de8ca90b4d7f4abe016e591c97b4aca80dd414855f94", "Discover the dataset for the report.")],
        user_inputs=[_input("dataset_selection", "User-confirmed dataset.", "discovery"), _input("report_scope", "Exact report type, entity/unit, period, and parameters.")],
        approval_boundaries=[_approval("approve-report-submit", [submit], "Submit exactly one report for the selected dataset and supplied report scope.", ["dataset_selection", "report_scope"])],
        execution_steps=[_step("submit-report", submit, "Submit the approved report request.", approval_boundary_id="approve-report-submit", on_failure="halt")],
        verification_steps=[
            _step("poll-report-status", status, "Poll the unique report identifier within policy bounds.", success_criteria="A documented successful terminal state is observed; unknown or partial states are not success.", verification_level="terminal_state"),
            _step("retrieve-report", result, "Retrieve the completed report JSON.", success_criteria="The returned report identity and scope match the approved request.", verification_level="result_readback"),
        ],
        verification_maturity="terminal_result_readback",
        async_behaviour=_bounded_async(["submit-report"], [status], [result], "status and report retrieval capabilities exist; exact terminal values are not normalized"),
        assumptions=["Report submission returns a unique report identifier accepted by status and retrieval capabilities."],
    )


def _tpc_export_single_blocked() -> dict[str, Any]:
    export = "tr-public:a5ac9b62fd0b91e4d14d0be3b6fc030e64cc5ebe75c5f643fa1192fa8f056f79"
    status = "tr-public:3713862a5fcbac39e110be1ce8c64c80d3b0e68473f3423fd275f73f924b331a"
    result = "tr-public:c6cd965fe9f2e6276f10974e7374f019169553b7791e33a84c76b4103b5aa5d6"
    return _base_workflow(
        workflow_id="tax_provision_classic.export_single_data_type.v1",
        product="ONESOURCE Tax Provision Classic",
        family="ONESOURCE",
        business_goal="Export one selected data type without initiating unapproved persistent work.",
        runnable=False,
        discovery_steps=[_step("discover-data-types", "tr-public:da8007aaa21c4c85edc71481b775a19c481dd0fe4e1333675a914762beba4ea3", "Discover exportable data types.")],
        user_inputs=[_input("export_scope", "Selected dataset, data type, filters, and expected artifact.", "discovery")],
        approval_boundaries=[_approval("approve-single-export", [export], "Export exactly the selected data type and filters; no persistent work is authorised.", ["export_scope"])],
        execution_steps=[_step("export-single-data-type", export, "Invoke only after POST export semantics are resolved.", approval_boundary_id="approve-single-export", on_failure="halt")],
        verification_steps=[
            _step("observe-export-status", status, "Read status only when a job identifier is actually returned.", success_criteria="Status is observed without inferring that the unresolved export was side-effect free.", verification_level="contract_state_observation"),
            _step("observe-export-result", result, "Read an export result only when a job identifier is actually returned.", success_criteria="Artifact identity matches scope, but persistent-work semantics remain unresolved.", verification_level="contract_state_observation"),
        ],
        verification_maturity="contract_state_observation",
        async_behaviour=_bounded_async(["export-single-data-type"], [status], [result], "the unresolved synchronous export may or may not return a job identifier"),
        assumptions=["The synchronous export may be retrieval-only or may initiate work; the public contract is insufficient."],
    )


def _tpc_assign_units_blocked() -> dict[str, Any]:
    assign = "tr-public:9212e118a229c638c6f968cc1ca79decb91f02310f4bbaa77e70c4a0099dc9bd"
    bulk = "tr-public:3245917053e7e22627405ae7093f52a14db50c652087804bdc97ec4a1df3dfe5"
    return _base_workflow(
        workflow_id="tax_provision_classic.assign_units_to_subconsolidation.v1",
        product="ONESOURCE Tax Provision Classic",
        family="ONESOURCE",
        business_goal="Assign one or more discovered units to a subconsolidation and verify the resulting assignment set.",
        runnable=False,
        discovery_steps=[
            _step("discover-subconsolidations", "tr-public:fd5e52e34c5b99f0b9259aa8ce83791be6427b1fde249fb5db0398109b5cf3e2", "Discover target subconsolidations."),
            _step("discover-units", "tr-public:9164ae3b8bdf240ffc9ca4ed69a0a4ab014910be1f556c9f4f29317610ab8631", "Discover available units."),
            _step("read-current-assignments", "tr-public:c267e24d64ed42264e21d02982b16799cb3a1020f1315500963f882b78c1adb0", "Read current assignments before proposing changes."),
        ],
        user_inputs=[_input("assignment_scope", "Exact subconsolidation and selected unit identifiers.", "discovery")],
        approval_boundaries=[
            _approval("approve-single-assignment", [assign], "Assign exactly one selected unit to the selected subconsolidation.", ["assignment_scope"]),
            _approval("approve-bulk-assignment", [bulk], "Assign exactly the approved set of units to the selected subconsolidation.", ["assignment_scope"], kind="explicit_bulk_write"),
        ],
        execution_steps=[
            _step("assign-single-unit", assign, "Use only for an approved single-unit scope after semantic resolution.", approval_boundary_id="approve-single-assignment", on_failure="halt"),
            _step("assign-unit-set", bulk, "Use only for an approved multi-unit scope after semantic resolution; never run in the same plan as single assignment.", approval_boundary_id="approve-bulk-assignment", on_failure="halt"),
        ],
        verification_steps=[_step("readback-assignments", "tr-public:c267e24d64ed42264e21d02982b16799cb3a1020f1315500963f882b78c1adb0", "Read the resulting assignment set.", success_criteria="The assignment set exactly matches the approved delta; any partial result is failure.", verification_level="final_state")],
        verification_maturity="final_state_readback",
        forbidden_behaviours=[{"code": "run_single_and_bulk_assignment", "description": "Do not execute both assignment forms in one plan."}],
        assumptions=["The public contract lacks enough action evidence to resolve the assignment POST semantics safely."],
    )


def _highq_create_isheet_record() -> dict[str, Any]:
    create = "tr-public:4f3f7f7fea7845ebb47f2ca5825f30e06c9706f8e498ed61b384a1dd267ee96d"
    progress = "tr-public:1654eff1622a758c1172d965f8628b0ddd4b68e3c0ffd83002118db509279709"
    mcp_sites = "mcp-public:06851a22a70f505e534c806853b0f3a6b495abb1d5b94965fa68cdfea9ccb3b6"
    mcp_isheets = "mcp-public:ab91de62464e7d6ad1698d0536fad313c4269090352b17cf049444d1b956851c"
    mcp_history = "mcp-public:af879ebc6efbb06acb77d31324ca69afefa1c12a5dc3c641b3b8274a52c6d6d0"
    return _base_workflow(
        workflow_id="highq.create_isheet_record.v1",
        product="HighQ",
        family="HighQ",
        business_goal="Discover a permitted site and iSheet structure, create one externally identifiable record, and verify it by external ID and audit history.",
        runnable=True,
        discovery_steps=[
            _step(
                "discover-permitted-sites",
                mcp_sites,
                "Prefer the agent-native MCP site finder for permitted sites; retain REST discovery fallback.",
                fallback_capability_ids=["tr-public:4409a24f064dd79809db212b79a90dea8c036c091b1322b84d9f59b2309fcfe2"],
                source_preference="prefer_mcp_with_rest_fallback",
            ),
            _step(
                "discover-isheets",
                mcp_isheets,
                "Prefer the agent-native MCP register surface for iSheet discovery; retain REST fallback.",
                fallback_capability_ids=["tr-public:561dddaa11fe6dcd861c6f4829244b3639b24b8cb3dd64946e398b0f75271792"],
                source_preference="prefer_mcp_with_rest_fallback",
            ),
            _step(
                "discover-columns",
                mcp_isheets,
                "Prefer the agent-native MCP register surface for column discovery; retain REST fallback.",
                fallback_capability_ids=["tr-public:9e5fa415348bfede99bab7712bfe83d3cb31a37ce4ebe7b701df027cda9ff0df"],
                source_preference="prefer_mcp_with_rest_fallback",
            ),
        ],
        user_inputs=[_input("isheet_selection", "User-confirmed permitted site and iSheet.", "discovery"), _input("record_scope", "Exact external ID and approved column/value payload.")],
        approval_boundaries=[_approval("approve-isheet-record-create", [create], "Create exactly one iSheet record in the selected permitted site/iSheet with the approved external ID and values.", ["isheet_selection", "record_scope"])],
        execution_steps=[_step("create-isheet-record", create, "Create the approved externally identifiable iSheet record.", approval_boundary_id="approve-isheet-record-create", on_failure="halt")],
        verification_steps=[
            _step("poll-progress-key", progress, "Poll the returned progressive key within policy bounds.", success_criteria="A documented successful terminal state is observed; unknown or partial states are not success.", verification_level="terminal_state"),
            _step(
                "readback-by-external-id",
                mcp_isheets,
                "Prefer MCP readback of the approved external ID; retain the exact REST operation as fallback.",
                fallback_capability_ids=["tr-public:0e3c67480ff797d6e5735cf524367119f3b025f8c05fbf5de3ca5cff89a11e6b"],
                source_preference="prefer_mcp_with_rest_fallback",
                success_criteria="A single record matches the approved external ID and column/value payload.",
                verification_level="final_state",
            ),
            _step(
                "readback-audit",
                mcp_history,
                "Prefer MCP record-change history; retain the exact REST item-audit operation as fallback.",
                fallback_capability_ids=["tr-public:6b2d9abf9bcc80d1c212245a3ae0aad77d0abf38ce0e75a752feafe745bbfbdb"],
                source_preference="prefer_mcp_with_rest_fallback",
                success_criteria="Audit history contains a creation event correlated to the verified item.",
                verification_level="audit_readback",
            ),
        ],
        verification_maturity="final_state_readback",
        async_behaviour=_bounded_async(["create-isheet-record"], [progress], ["tr-public:0e3c67480ff797d6e5735cf524367119f3b025f8c05fbf5de3ca5cff89a11e6b"], "the create response exposes a progressive key; exact terminal values are not normalized"),
        forbidden_behaviours=[{"code": "create_without_external_id", "description": "Do not create a record without a stable external ID usable for readback."}],
        assumptions=[
            "The create response or approved external ID can identify the new record for audit readback.",
            "MCP is preferred only for documented read-only discovery/readback; the create and progress operations remain REST-only.",
            "MCP connector availability and authentication are runtime checks, not assumptions; REST fallback remains registered.",
        ],
    )


def _highq_impersonation_blocked() -> dict[str, Any]:
    impersonate = "tr-public:a24c71dbf4cd3bea8e11a0787766fde3778f4c5ae6ccf8b8282d1b4d721d2db9"
    return _base_workflow(
        workflow_id="highq.generate_impersonation_context.v1",
        product="HighQ",
        family="HighQ",
        business_goal="Obtain an impersonation context only when its token-generation side effects and authority are explicitly resolved.",
        runnable=False,
        discovery_steps=[_step("discover-permitted-sites", "tr-public:4409a24f064dd79809db212b79a90dea8c036c091b1322b84d9f59b2309fcfe2", "Discover current-user site access without impersonation.")],
        user_inputs=[_input("impersonation_scope", "Exact target user, purpose, duration, and authorised site scope.")],
        approval_boundaries=[_approval("approve-impersonation", [impersonate], "Generate one impersonation context for the exact target user, purpose, duration, and site scope.", ["impersonation_scope"], kind="explicit_privileged_action")],
        execution_steps=[_step("generate-impersonation-context", impersonate, "Invoke only after read-method/token-generation semantics and authority are manually resolved.", approval_boundary_id="approve-impersonation", on_failure="halt")],
        verification_steps=[_step("verify-effective-scope", "tr-public:4409a24f064dd79809db212b79a90dea8c036c091b1322b84d9f59b2309fcfe2", "Observe permitted-site scope without taking further action.", success_criteria="Observed scope does not exceed the approved scope; token creation still cannot be treated as non-consequential.", verification_level="contract_state_observation")],
        verification_maturity="contract_state_observation",
        forbidden_behaviours=[{"code": "use_impersonation_token", "description": "Do not use any returned token while the capability remains unresolved."}],
        assumptions=["The GET operation may generate an access token and therefore cannot be treated as a read."],
    )


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise WorkflowValidationError(f"expected a JSON object: {path}")
    return value


def _pretty_json(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256_canonical(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _md(value: Any) -> str:
    return str(value or "").replace("|", "\\|").replace("\n", " ")
