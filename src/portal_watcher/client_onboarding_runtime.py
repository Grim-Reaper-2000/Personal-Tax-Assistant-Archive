"""Runtime-contract coordinator for the production ``client.onboarding`` skill.

The coordinator adapts the deterministic Acme onboarding slice into immutable,
digest-addressed runtime artifacts.  Planning is side-effect free.  It exposes
the existing narrow HighQ runner as a separately controlled binding and keeps
every ONESOURCE and operational provisioning mutation disabled.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Mapping, Sequence

from .acme_onboarding import (
    assess_product_application_readiness,
    run_acme_onboarding_demo,
)
from .help_support_process_knowledge import (
    HelpSupportProcessKnowledgeProvider,
    HelpSupportWorkflowContextRetriever,
    product_evidence_ids,
)


ROOT = Path(__file__).resolve().parents[2]
SKILL_PATH = ROOT / "specs" / "agent-josh" / "skills" / "client_onboarding.yaml"
SKILL_REGISTRY_PATH = ROOT / "specs" / "agent-josh" / "skills" / "registry.json"
WIRING_PATH = (
    ROOT / "specs" / "agent-josh" / "runtime" / "client_onboarding_runtime.json"
)
RUNTIME_CONTRACT_PATH = (
    ROOT / "specs" / "agent-josh" / "skill_runtime_contract.json"
)
CONSTITUTION_PATH = ROOT / "specs" / "agent-josh" / "platform_constitution.json"

_SECRET_FIELD = re.compile(
    r"(?:authorization|bearer|password|private.?key|client.?secret|app.?secret|access.?token)",
    re.IGNORECASE,
)


class ClientOnboardingRuntimeError(ValueError):
    """Raised when a run cannot satisfy the frozen runtime contract."""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _stable_id(prefix: str, value: Any) -> str:
    return f"{prefix}-{_digest(value)[:16]}"


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ClientOnboardingRuntimeError(f"cannot load runtime asset {path.name}") from exc
    if not isinstance(value, dict):
        raise ClientOnboardingRuntimeError(f"runtime asset {path.name} must be an object")
    return value


def load_client_onboarding_skill() -> dict[str, Any]:
    """Load and constitutionally validate the pinned skill definition."""

    document = _load_json(SKILL_PATH)
    constitution = _load_json(CONSTITUTION_PATH)
    skill = document.get("skill")
    if not isinstance(skill, dict):
        raise ClientOnboardingRuntimeError("client.onboarding skill object is required")
    required = set(constitution["skill_contract"]["required_fields"])
    missing = sorted(required - set(skill))
    if missing:
        raise ClientOnboardingRuntimeError(
            f"client.onboarding definition is missing constitutional fields: {missing}"
        )
    if skill.get("id") != "client.onboarding" or not skill.get("version"):
        raise ClientOnboardingRuntimeError("client.onboarding identity and version are required")
    registry = _load_json(SKILL_REGISTRY_PATH)
    registered = [
        item
        for item in registry.get("skills") or []
        if item.get("id") == skill["id"] and item.get("version") == skill["version"]
    ]
    if len(registered) != 1 or registered[0].get("status") != document.get("status"):
        raise ClientOnboardingRuntimeError(
            "client.onboarding must have one matching enabled registry entry"
        )
    if registered[0].get("definition") != SKILL_PATH.name:
        raise ClientOnboardingRuntimeError("client.onboarding registry path is invalid")
    if registered[0].get("trigger_types") != skill.get("trigger_types"):
        raise ClientOnboardingRuntimeError("client.onboarding registry trigger drifted")
    if registered[0].get("supported_workspace_kinds") != skill.get(
        "supported_workspace_kinds"
    ):
        raise ClientOnboardingRuntimeError(
            "client.onboarding registry workspace compatibility drifted"
        )
    missing_rules = [
        reference
        for reference in skill.get("rule_refs") or []
        if not (SKILL_PATH.parent / reference).resolve().is_file()
    ]
    if missing_rules:
        raise ClientOnboardingRuntimeError(
            f"client.onboarding rule references are missing: {missing_rules}"
        )
    if skill["plan_constraints"].get("onesource_execution_enabled") is not False:
        raise ClientOnboardingRuntimeError("live ONESOURCE execution must remain disabled")
    return deepcopy(document)


@dataclass(frozen=True)
class RuntimeArtifact:
    """One immutable hand-off artifact with the runtime's common envelope."""

    kind: str
    value: Mapping[str, Any]

    @classmethod
    def build(
        cls,
        kind: str,
        body: Mapping[str, Any],
        *,
        run_id: str,
        producer_component: str,
        created_at: str,
        correlation_id: str,
        causation_id: str,
    ) -> "RuntimeArtifact":
        payload = deepcopy(dict(body))
        identity = {"kind": kind, "run_id": run_id, "body": payload}
        payload.update(
            {
                "artifact_id": _stable_id(kind, identity),
                "run_id": run_id,
                "schema_version": 1,
                "contract_version": "1.1.0",
                "producer_component": producer_component,
                "created_at": created_at,
                "correlation_id": correlation_id,
                "causation_id": causation_id,
            }
        )
        payload["content_digest"] = _digest(payload)
        return cls(kind=kind, value=payload)

    def as_dict(self) -> dict[str, Any]:
        return deepcopy(dict(self.value))


def validate_runtime_artifact(artifact: RuntimeArtifact) -> None:
    """Validate an emitted artifact against required frozen-contract fields."""

    contract = _load_json(RUNTIME_CONTRACT_PATH)["artifact_contract"]
    common = set(contract["common_required_fields"])
    shape = contract["artifacts"].get(artifact.kind)
    if shape is None:
        raise ClientOnboardingRuntimeError(f"unknown runtime artifact: {artifact.kind}")
    required = common | set(shape.get("required_fields") or [])
    nested_reference = shape.get("nested_schema_ref")
    if nested_reference == "platform_constitution.json#/routing/route_decision_required_fields":
        required |= set(
            _load_json(CONSTITUTION_PATH)["routing"]["route_decision_required_fields"]
        )
    missing = sorted(required - set(artifact.value))
    if missing:
        raise ClientOnboardingRuntimeError(
            f"{artifact.kind} is missing runtime fields: {missing}"
        )
    expected_digest = _digest(
        {key: value for key, value in artifact.value.items() if key != "content_digest"}
    )
    if artifact.value["content_digest"] != expected_digest:
        raise ClientOnboardingRuntimeError(f"{artifact.kind} content digest is invalid")


def _context_node_ids(
    demo: Mapping[str, Any], *, workspace_id: str
) -> tuple[list[str], list[str]]:
    context = demo["context"]
    intelligence = demo["entity_intelligence"]
    node_ids = [
        _stable_id("context-node", ["workspace", workspace_id]),
        _stable_id("context-node", ["client", context["client"].get("legal_name")]),
        _stable_id("context-node", ["engagement", demo["provisioning_plan"]["source"]]),
    ]
    evidence_ids = [
        str(item)
        for item in demo["provisioning_plan"]["source"].get("evidence_references") or []
        if item
    ]
    evidence_ids.append(
        "highq-mapping:highq.isheet.agent-josh-context.v1:"
        + demo["evidence"]["sources"]["highq"]["provenance_fingerprint"]
    )
    evidence_ids.extend(demo["evidence"]["sources"]["companies_house"]["references"])
    for entity in intelligence.get("entities") or []:
        node_ids.append(
            _stable_id("context-node", ["entity", entity.get("company_number")])
        )
    return node_ids, evidence_ids


_ONBOARDING_CHAIN_STAGES: tuple[dict[str, Any], ...] = (
    {
        "id": "platform_client",
        "label": "Platform client",
        "product": "Platform",
        "capability": "client.create",
        "handoff": "onesource.firm.client_entity.provision",
        "readiness_requirements": [
            "firm_workspace_route_ready",
            "platform_entitlement_and_scope_ready",
            "exact_client_context_resolved",
        ],
        "verification_assertions": ["client_exists", "client_readback_matches"],
        "evidence_requirements": ["adapter_receipt", "verification_record"],
    },
    {
        "id": "api_application_client_access",
        "label": "ONESOURCE API application client access",
        "product": "ONESOURCE API Administration",
        "capability": "onesource.api_application.client_access.ensure",
        "handoff": "onesource.firm.api_application_client_access.provision",
        "readiness_requirements": [
            "verified_platform_client",
            "workspace_configured_api_application_resolved_exactly",
            "routed_and_entitled_products_resolved",
            "manual_platform_admin_checkpoint_available",
        ],
        "verification_assertions": [
            "api_application_has_new_client_assignment",
            "all_available_permissions_for_routed_and_entitled_products_are_enabled",
            "assignment_and_permission_readback_matches_approved_scope",
        ],
        "evidence_requirements": [
            "idempotent_precondition_readback",
            "permission_catalogue",
            "operator_change_disposition",
            "manual_evidence_checkpoint_receipt",
            "positive_assignment_and_permission_readback",
        ],
    },
    {
        "id": "human_client_visibility",
        "label": "Administrator group client access",
        "product": "Platform Access Control",
        "capability": "onesource.human_client_visibility.ensure",
        "handoff": "onesource.firm.client_visibility.provision",
        "readiness_requirements": [
            "verified_platform_client",
            "verified_api_application_client_access",
            "exact_unique_Administrator_group_resolved",
            "administration_and_access_control_route_ready",
            "tenant_entitlement_scope_and_feature_ready",
            "separate_human_and_machine_permissions_ready",
            "complete_purchased_product_and_permission_catalogue_available",
        ],
        "verification_assertions": [
            "Administrator_group_has_new_client_assignment",
            "all_purchased_products_are_assigned_to_Administrator_group",
            "all_returned_product_permissions_are_enabled_for_new_client",
            "existing_group_user_assignments_are_unchanged",
            "api_application_permissions_unchanged",
        ],
        "evidence_requirements": [
            "precondition_readback",
            "approval_disposition_if_change_required",
            "adapter_receipt_if_executed",
            "assigned_clients_readback",
            "assigned_products_and_permissions_readback",
        ],
    },
    {
        "id": "platform_entity",
        "label": "Platform entity and product association",
        "product": "Platform",
        "capability": "entity.create",
        "handoff": "onesource.firm.client_entity.provision",
        "readiness_requirements": [
            "verified_human_client_visibility",
            "exact_entity_context_resolved",
            "requested_product_associations_resolved",
        ],
        "verification_assertions": [
            "entity_exists",
            "client_entity_relationship_confirmed",
            "product_associations_read_back",
        ],
        "evidence_requirements": ["adapter_receipt", "verification_record"],
    },
    {
        "id": "osr_readiness",
        "label": "OSR reporting-entity readiness",
        "product": "OSR",
        "capability": "osr.reporting_entity.resolve",
        "handoff": "onesource.firm.product_setup.provision",
        "readiness_requirements": [
            "verified_platform_entity_association",
            "operator_approved_exact_reporting_entity_code_and_name",
            "canonical_reporting_entity_search_route_ready",
            "fresh_osr_reporting_entity_readback",
            "exact_reporting_entity_id_resolved",
        ],
        "verification_assertions": [
            "exact_unique_reporting_entity_exists",
            "reporting_entity_identifier_detail_readback_matches",
            "non_template_reporting_entity_confirmed",
            "platform_association_not_inferred_from_search_or_detail_readback",
        ],
        "evidence_requirements": [
            "operator_approved_exact_identity",
            "canonical_search_and_detail_readback",
            "blocked_seam_diagnostic",
            "authoritative_platform_association_evidence_before_downstream_write",
        ],
    },
    {
        "id": "osr_period",
        "label": "OSR financial period",
        "product": "OSR",
        "capability": "osr.period.configure",
        "handoff": "onesource.firm.product_setup.provision",
        "readiness_requirements": [
            "verified_osr_application_readiness",
            "exact_financial_period_resolved",
            "fresh_reporting_entity_readback",
        ],
        "verification_assertions": [
            "financial_period_operation_succeeded",
            "financial_period_identifiers_confirmed",
            "reporting_categories_and_currency_read_back",
        ],
        "evidence_requirements": ["adapter_receipt", "verification_record"],
    },
    {
        "id": "osr_accounts",
        "label": "OSR reporting accounts",
        "product": "OSR",
        "capability": "osr.reporting_setup.accounts.ensure",
        "handoff": "onesource.firm.osr.reporting_setup.provision",
        "readiness_requirements": [
            "positive_financial_period_evidence",
            "approved_reporting_account_specification",
            "fresh_period_categories_currencies_and_accounts_readback",
        ],
        "verification_assertions": [
            "only_absent_approved_accounts_created",
            "conflicting_existing_accounts_rejected",
            "account_identifiers_and_attributes_read_back",
        ],
        "evidence_requirements": [
            "financial_period_evidence",
            "adapter_receipt",
            "verification_record",
        ],
        "presentation_blockers": ["approved_reporting_account_specification_required"],
    },
    {
        "id": "oct_hydration",
        "label": "OCT readiness and supported hydration",
        "product": "OCT",
        "capability": "oct.master_data.entities.update",
        "handoff": "onesource.firm.client_entity.provision",
        "readiness_requirements": [
            "verified_platform_entity_association",
            "fresh_oct_entity_manager_readback",
            "all_required_field_mappings_documented",
        ],
        "verification_assertions": [
            "mandatory_oct_fields_complete",
            "oct_application_readiness_read_back",
            "unresolved_field_mappings_rejected",
        ],
        "evidence_requirements": ["adapter_receipt", "verification_record"],
    },
    {
        "id": "oct_dataset",
        "label": "OCT dataset",
        "product": "OCT",
        "capability": "oct.dataset.create",
        "handoff": "onesource.firm.product_setup.provision",
        "readiness_requirements": [
            "verified_oct_application_readiness",
            "exact_dataset_purpose_template_and_period_resolved",
            "fresh_oct_entity_readback",
        ],
        "verification_assertions": [
            "dataset_exists",
            "entity_period_purpose_and_template_match_readback",
        ],
        "evidence_requirements": ["adapter_receipt", "verification_record"],
    },
    {
        "id": "calendar_obligations",
        "label": "Calendar obligation basis",
        "product": "Calendar",
        "capability": "calendar.obligation.create",
        "handoff": "onesource.firm.calendar.obligation.plan",
        "readiness_requirements": [
            "approved_service_scope_from_highq",
            "verified_platform_client_entity_and_jurisdiction",
            "verified_osr_or_oct_period_context",
            "exact_unique_calendar_global_content_obligation_match",
            "calendar_content_and_due_dates_operation_scopes_live_validated",
        ],
        "verification_assertions": [
            "obligation_basis_derived_without_manual_reentry",
            "calendar_calculated_dates_correlate_to_verified_period",
            "scheduled_due_dates_match_exact_obligation_entity_client_and_year",
        ],
        "evidence_requirements": [
            "highq_scope_lineage",
            "platform_entity_and_jurisdiction_readback",
            "osr_or_oct_period_evidence",
            "canonical_obligation_discovery_result",
            "positive_due_date_readback_before_execution_success",
        ],
        "presentation_blockers": [
            "calendar_content_taxonomy_match_not_bound",
            "calendar_operation_scopes_not_live_validated",
            "calendar_create_and_readback_adapter_not_installed",
        ],
    },
    {
        "id": "datahub_readiness",
        "label": "Data Hub onboarding readiness",
        "product": "Data Hub",
        "capability": "datahub.onboarding.readiness.assess",
        "handoff": "onesource.firm.datahub.readiness.assess",
        "readiness_requirements": [
            "verified_platform_entity_association",
            "exact_datahub_route_entitlement_scope_and_permission_ready",
            "read_only_existing_state_discovery_available",
        ],
        "verification_assertions": [
            "existing_blueprint_and_collection_inventory_read_back",
            "existing_integration_ingestion_job_template_and_topic_inventory_read_back",
            "query_or_discovery_results_not_reported_as_provisioning",
            "missing_client_or_entity_scoping_retained_as_a_limitation",
        ],
        "evidence_requirements": [
            "route_and_effective_access_evidence",
            "read_only_inventory_identifiers_and_counts",
            "explicit_non_provisioning_disposition",
        ],
    },
    {
        "id": "dataflow_requests",
        "label": "DataFlow requests",
        "product": "DataFlow",
        "capability": "dataflow.request.create",
        "handoff": "onesource.firm.dataflow.request.provision",
        "readiness_requirements": [
            "approved_data_collection_scope",
            "explicit_document_or_prior_year_evidence",
            "exact_client_entity_period_year_tax_type_template_and_owner",
            "routed_tenant_region_supported_by_runtime_evidence",
            "DataFlow_app_API_route_selected",
            "idempotency_read_complete",
        ],
        "verification_assertions": [
            "request_detail_matches_approved_scope",
            "request_ownership_confirmed",
            "positive_request_readback_confirmed",
        ],
        "evidence_requirements": ["adapter_receipt", "verification_record"],
    },
)

_ONBOARDING_PHASES: tuple[dict[str, str], ...] = (
    {
        "id": "client_foundation",
        "label": "Create the client",
        "description": "Create and positively read back the Platform client.",
    },
    {
        "id": "client_access",
        "label": "Establish client access",
        "description": (
            "Verify API-application access, then provision human user/group access "
            "through its separate governed path."
        ),
    },
    {
        "id": "entity_foundation",
        "label": "Create and associate entities",
        "description": "Create the common entity and verify every requested product association.",
    },
    {
        "id": "product_readiness",
        "label": "Prepare routed products",
        "description": (
            "Advance OSR, OCT, Calendar, Data Hub and DataFlow independently, "
            "using only each product's supported readiness or provisioning boundary."
        ),
    },
)

_ONBOARDING_STAGE_EXPERIENCE: Mapping[str, dict[str, Any]] = {
    "platform_client": {
        "phase": "client_foundation",
        "operator_action": "Approve creation of the exact Platform client.",
        "unlocks": ["api_application_client_access"],
    },
    "api_application_client_access": {
        "phase": "client_access",
        "operator_action": (
            "After client readback, use API Administration to confirm or complete the "
            "exact API-application assignment and every routed product/module permission."
        ),
        "why_manual": (
            "The public canonical API exposes no API-application client-assignment or "
            "product/module permission write or authoritative readback operation."
        ),
        "unlocks": ["human_client_visibility"],
    },
    "human_client_visibility": {
        "phase": "client_access",
        "operator_action": "Review and approve the exact Administrator-group client-access plan.",
        "unlocks": ["platform_entity"],
    },
    "platform_entity": {
        "phase": "entity_foundation",
        "operator_action": "Create the common entity and verify its routed-product associations.",
        "unlocks": [
            "osr_readiness",
            "oct_hydration",
            "calendar_obligations",
            "datahub_readiness",
            "dataflow_requests",
        ],
    },
    "osr_readiness": {
        "phase": "product_readiness",
        "operator_action": (
            "Supply the exact OSR reporting-entity code and name for read-only resolution; "
            "if found, provide authoritative Platform-association evidence before period setup."
        ),
        "why_manual": (
            "Canonical OSR search and detail readback prove exact identity and non-template "
            "status, but expose no Platform common-entity association. The code/name-only "
            "create contract is therefore not used."
        ),
        "blocked_seam": {
            "id": "osr_reporting_entity_activation_association",
            "status": "blocked_insufficient_canonical_association_semantics",
            "automated_activation_available": False,
            "safe_read_only_capability": "osr.reporting_entity.resolve",
            "canonical_operations": [
                "GET /statutory-reporting/v1/reporting-entities",
                "GET /statutory-reporting/v1/reporting-entities/{entity-id}",
            ],
            "not_proved_by_readback": [
                "platform_common_entity_association",
                "client_association",
                "application_readiness",
            ],
            "unblock_evidence": [
                "canonical_common_entity_association_operation_or_field",
                "authoritative_supported-equivalence_guidance_plus_unique_pre-read_and_positive_association_readback",
            ],
        },
        "unlocks": ["osr_period"],
    },
    "osr_period": {
        "phase": "product_readiness",
        "operator_action": "Approve the exact OSR financial-period specification.",
        "unlocks": ["osr_accounts"],
    },
    "osr_accounts": {
        "phase": "product_readiness",
        "operator_action": "Provide and approve the exact reporting-account specification.",
        "unlocks": [],
    },
    "oct_hydration": {
        "phase": "product_readiness",
        "operator_action": "Verify OCT readiness and approve supported field completion if required.",
        "unlocks": ["oct_dataset"],
    },
    "oct_dataset": {
        "phase": "product_readiness",
        "operator_action": "Approve the exact OCT dataset purpose, template and period.",
        "unlocks": [],
    },
    "calendar_obligations": {
        "phase": "product_readiness",
        "operator_action": (
            "Review the server-derived Calendar basis; bind and live-validate the exact "
            "Calendar obligation/scopes before any due date can be scheduled."
        ),
        "why_manual": (
            "HighQ scope, Platform jurisdiction and OSR/OCT period context are derived "
            "without re-entry, but the exact Calendar content taxonomy and operation-"
            "specific scopes do not yet have positive live evidence."
        ),
        "unlocks": [],
    },
    "datahub_readiness": {
        "phase": "product_readiness",
        "operator_action": (
            "Inspect the routed Data Hub blueprints, collections, integrations, "
            "ingestions, jobs, templates and topics as read-only readiness evidence."
        ),
        "why_manual": (
            "The supported inventory and query surfaces expose existing state; they "
            "do not prove that a client, entity or data workflow was provisioned."
        ),
        "blocked_seam": {
            "id": "datahub_provisioning_semantics",
            "status": "blocked_query_and_inventory_are_not_provisioning",
            "automated_activation_available": False,
            "safe_read_only_capability": "datahub.onboarding.readiness.assess",
            "canonical_operations": [
                "GET /blueprint-types",
                "GET /blueprints",
                "GET /collections",
                "GET /integrations",
                "GET /ingestions",
                "GET /jobs",
                "GET /templates",
                "GET /topics",
            ],
            "not_proved_by_readback": [
                "client_or_entity_provisioning",
                "data_workflow_creation",
                "onboarding_completion",
            ],
            "unblock_evidence": [
                "canonical_business_provisioning_operation",
                "exact_client_and_entity_scoping_contract",
                "positive_provisioning_readback",
            ],
        },
        "unlocks": [],
    },
    "dataflow_requests": {
        "phase": "product_readiness",
        "operator_action": (
            "In an eligible runtime-evidenced route, approve each exact DataFlow app "
            "request after governed client, entity, period, tax type, template and "
            "owner discovery."
        ),
        "unlocks": [],
    },
}


def _onboarding_chain_projection(
    *,
    plan: Mapping[str, Any],
    handoffs: Mapping[str, Any],
    planning_evidence_id: str,
    source_evidence_ids: Sequence[str],
    process_knowledge: Mapping[str, Any],
) -> dict[str, Any]:
    """Project governed downstream handoffs without claiming execution state."""

    actions = [item for item in plan.get("actions") or [] if isinstance(item, Mapping)]
    stages: list[dict[str, Any]] = []
    for sequence, definition in enumerate(_ONBOARDING_CHAIN_STAGES, start=1):
        experience = _ONBOARDING_STAGE_EXPERIENCE[definition["id"]]
        matching = [
            item for item in actions if item.get("capability") == definition["capability"]
        ]
        action_ids = [str(item.get("id")) for item in matching if item.get("id")]
        dependencies = sorted(
            {
                str(dependency)
                for item in matching
                for dependency in item.get("dependencies") or []
                if dependency
            }
        )
        presentation_blockers = list(definition.get("presentation_blockers") or [])
        manual_platform_admin_required = any(
            item.get("status") == "manual_platform_admin_step_required"
            for item in matching
        )
        manual_platform_admin_available = manual_platform_admin_required and not dependencies
        if manual_platform_admin_available:
            presentation_blockers.append("manual_platform_admin_step_required")
        if any(item.get("status") == "blocked" for item in matching):
            presentation_blockers.append("plan_action_blocked")
        handoff = handoffs[definition["handoff"]]
        product_context = (process_knowledge.get("products") or {}).get(
            str(definition["product"]).casefold()
        )
        help_evidence_ids = product_evidence_ids(
            process_knowledge, str(definition["product"])
        )
        readiness_status = (
            "manual_platform_admin_step_required"
            if manual_platform_admin_available
            else "blocked"
            if "plan_action_blocked" in presentation_blockers
            else "awaiting_approved_input"
            if presentation_blockers
            else "ready_for_gate_evaluation"
            if not dependencies
            else "awaiting_verified_dependencies"
        )
        stages.append(
            {
                "sequence": sequence,
                "id": definition["id"],
                "phase": experience["phase"],
                "label": definition["label"],
                "product": definition["product"],
                "capability": definition["capability"],
                "plan_action_ids": action_ids,
                "dependencies": dependencies,
                "controlled_handoff": {
                    "action_id": definition["handoff"],
                    "binding_id": handoff["binding_id"],
                    "global_default_enabled": handoff["global_default_enabled"],
                    "workspace_designation_allowlist": deepcopy(
                        handoff["workspace_designation_allowlist"]
                    ),
                    "live_adapter_installed": handoff.get(
                        "live_adapter_installed"
                    ),
                    "status": handoff.get("status"),
                    "execution_authority_issued": handoff.get(
                        "execution_authority_issued", False
                    ),
                },
                "readiness": {
                    "status": readiness_status,
                    "requirements": deepcopy(definition["readiness_requirements"]),
                    "blockers": list(dict.fromkeys(presentation_blockers)),
                },
                "approval": (
                    {
                        "required": False,
                        "kind": None,
                        "status": (
                            "operator_completion_and_evidence_required"
                            if manual_platform_admin_available
                            else "not_available_until_client_verified"
                        ),
                        "execution_authority_issued": False,
                    }
                    if definition["capability"]
                    == "onesource.api_application.client_access.ensure"
                    else {
                        "required": False,
                        "kind": None,
                        "status": "not_required_for_read_only_resolution",
                        "execution_authority_issued": False,
                    }
                    if definition["capability"]
                    in {
                        "osr.reporting_entity.resolve",
                        "datahub.onboarding.readiness.assess",
                        "calendar.obligation.create",
                    }
                    else {
                        "required": True,
                        "kind": "exact_scope_single_use",
                        "status": "not_requested",
                        "execution_authority_issued": False,
                    }
                ),
                "verification": {
                    "required": True,
                    "status": "not_started",
                    "assertions": deepcopy(definition["verification_assertions"]),
                },
                "evidence": {
                    "status": "planning_evidence_only",
                    "planning_evidence_id": planning_evidence_id,
                    "source_evidence_ids": list(
                        dict.fromkeys([*source_evidence_ids, *help_evidence_ids])
                    ),
                    "required_artifacts": deepcopy(
                        definition["evidence_requirements"]
                    ),
                },
                "operator_guidance": {
                    "action": experience["operator_action"],
                    "why_manual": experience.get("why_manual"),
                    "blocked_seam": deepcopy(experience.get("blocked_seam")),
                    "blocked_by": list(dict.fromkeys(presentation_blockers)),
                    "unblocks_when": deepcopy(definition["verification_assertions"]),
                    "unlocks": deepcopy(experience["unlocks"]),
                },
                "transition": {
                    "current_state": readiness_status,
                    "allowed_progression": [
                        "awaiting_verified_dependencies",
                        (
                            "manual_platform_admin_step_required"
                            if manual_platform_admin_required
                            else "ready_for_gate_evaluation"
                        ),
                        "awaiting_verification",
                        "verified",
                    ],
                    "downstream_blocked_until_verified": True,
                },
                "process_knowledge": (
                    {
                        "status": product_context["status"],
                        "provider_contract_id": process_knowledge[
                            "provider_contract_id"
                        ],
                        "authoritative_for_user_workflow_guidance": bool(
                            help_evidence_ids
                        ),
                        "authoritative_for_executable_semantics": False,
                        "workflow_steps": deepcopy(
                            product_context["workflow_steps"]
                        ),
                        "prerequisites": deepcopy(
                            product_context["prerequisites"]
                        ),
                        "terminology": deepcopy(product_context["terminology"]),
                        "source_evidence_ids": help_evidence_ids,
                    }
                    if product_context is not None
                    else {
                        "status": "not_supported_initially",
                        "provider_contract_id": process_knowledge[
                            "provider_contract_id"
                        ],
                        "authoritative_for_user_workflow_guidance": False,
                        "authoritative_for_executable_semantics": False,
                        "workflow_steps": [],
                        "prerequisites": [],
                        "terminology": [],
                        "source_evidence_ids": [],
                    }
                ),
            }
        )
    current_stage = next(
        (
            item
            for item in stages
            if item["readiness"]["status"]
            not in {"verified", "awaiting_approved_input"}
        ),
        stages[0] if stages else None,
    )
    return {
        "contract_version": "1.0.0",
        "state": "planning_only",
        "phases": [deepcopy(item) for item in _ONBOARDING_PHASES],
        "current_stage_id": current_stage["id"] if current_stage else None,
        "current_phase_id": current_stage["phase"] if current_stage else None,
        "next_operator_action": (
            current_stage["operator_guidance"]["action"] if current_stage else None
        ),
        "cross_product_readiness_inference_allowed": False,
        "execution_authority_issued": False,
        "stages": stages,
    }


class ClientOnboardingCoordinator:
    """Build the first governed skill run without performing external writes."""

    def __init__(
        self,
        process_knowledge_provider: HelpSupportProcessKnowledgeProvider | None = None,
    ) -> None:
        self.skill_document = load_client_onboarding_skill()
        self.wiring = _load_json(WIRING_PATH)
        self.process_knowledge_retriever = HelpSupportWorkflowContextRetriever(
            process_knowledge_provider
        )
        skill = self.skill_document["skill"]
        if (self.wiring.get("skill_id"), self.wiring.get("skill_version")) != (
            skill["id"],
            skill["version"],
        ):
            raise ClientOnboardingRuntimeError("runtime wiring does not pin the skill version")
        runtime_contract = _load_json(RUNTIME_CONTRACT_PATH)
        if self.wiring.get("runtime_contract_version") != runtime_contract.get(
            "contract_version"
        ):
            raise ClientOnboardingRuntimeError(
                "runtime wiring does not pin the Skill Runtime contract version"
            )
        if self.wiring.get("supported_workspace_kinds") != skill.get(
            "supported_workspace_kinds"
        ):
            raise ClientOnboardingRuntimeError(
                "runtime wiring workspace compatibility drifted"
            )
        if self.wiring.get("live_onesource_execution_enabled") is not False:
            raise ClientOnboardingRuntimeError("runtime wiring enabled ONESOURCE execution")
        if self.wiring.get("generic_live_executor_enabled") is not False:
            raise ClientOnboardingRuntimeError("runtime wiring enabled a generic executor")
        bindings = self.wiring.get("bindings") or {}
        if set(bindings) != {"highq.client_acceptance.enrich"}:
            raise ClientOnboardingRuntimeError("runtime wiring contains an unapproved binding")
        highq_binding = bindings["highq.client_acceptance.enrich"]
        if highq_binding.get("operations") != [
            "getISheetItem",
            "editIsheetItem",
            "getISheetItem",
        ] or highq_binding.get("target") != {
            "sheet_id": 321,
            "allowed_column_ids": [5706, 5707],
        }:
            raise ClientOnboardingRuntimeError("controlled HighQ binding scope drifted")
        knowledge_providers = self.wiring.get("process_knowledge_providers") or {}
        if set(knowledge_providers) != {"help_support"}:
            raise ClientOnboardingRuntimeError(
                "runtime wiring contains an unapproved process-knowledge provider"
            )
        help_provider = knowledge_providers["help_support"]
        if (
            help_provider.get("binding_id")
            != "agent-josh.onesource.help-support.process-knowledge.v1"
            or help_provider.get("source_capability_id")
            != "onesource.help_support.search"
            or help_provider.get("external_retrieval_default_enabled") is not False
            or help_provider.get("live_adapter_installed") is not False
            or help_provider.get("authoritative_for_executable_semantics") is not False
            or help_provider.get("may_satisfy_runtime_gates") is not False
        ):
            raise ClientOnboardingRuntimeError(
                "Help Support process-knowledge provider authority drifted"
            )
        handoffs = self.wiring.get("controlled_execution_handoffs") or {}
        if set(handoffs) != {
            "onesource.firm.api_application_client_access.provision",
            "onesource.firm.client_entity.provision",
            "onesource.firm.client_visibility.provision",
            "onesource.firm.product_setup.provision",
            "onesource.firm.osr.reporting_setup.provision",
            "onesource.firm.osr.trial_balance.import",
            "onesource.firm.calendar.obligation.provision",
            "onesource.firm.datahub.readiness.assess",
            "onesource.firm.dataflow.request.provision",
            "onesource.firm.calendar.obligation.plan",
        }:
            raise ClientOnboardingRuntimeError(
                "runtime wiring contains an unapproved controlled handoff"
            )
        machine_access_handoff = handoffs[
            "onesource.firm.api_application_client_access.provision"
        ]
        if (
            machine_access_handoff.get("global_default_enabled") is not False
            or machine_access_handoff.get("live_adapter_installed") is not False
            or machine_access_handoff.get("workspace_designation_allowlist") != []
            or machine_access_handoff.get("implementation")
            != "portal_watcher.firm_onesource_execution.GovernedFirmOneSourceProvisioning.continue_after_manual_api_application_access"
            or machine_access_handoff.get("execution_authority_issued") is not False
            or machine_access_handoff.get("status")
            != "governed_manual_platform_admin_checkpoint"
            or machine_access_handoff.get(
                "automated_assignment_or_permission_change_supported"
            )
            is not False
            or machine_access_handoff.get(
                "operator_completion_required_for_unsupported_changes"
            )
            is not True
            or machine_access_handoff.get("manual_evidence_intake_installed")
            is not True
            or machine_access_handoff.get("permission_mode")
            != "all_available_permissions_for_routed_and_entitled_products"
            or machine_access_handoff.get("idempotent_pre_read_required") is not True
            or machine_access_handoff.get(
                "exact_scope_single_use_approval_required"
            )
            is not False
            or machine_access_handoff.get(
                "positive_assignment_and_permission_readback_required"
            )
            is not True
            or machine_access_handoff.get(
                "exact_product_or_module_target_set_required"
            )
            is not True
            or machine_access_handoff.get(
                "downstream_execution_blocked_until_verified"
            )
            is not True
            or machine_access_handoff.get(
                "separate_from_human_user_or_group_visibility"
            )
            is not True
            or machine_access_handoff.get("operations") != []
        ):
            raise ClientOnboardingRuntimeError(
                "API application client-access handoff authority drifted"
            )
        onesource_handoff = handoffs["onesource.firm.client_entity.provision"]
        if (
            onesource_handoff.get("global_default_enabled") is not False
            or onesource_handoff.get("workspace_designation_allowlist")
            != ["demo", "test"]
            or onesource_handoff.get("exact_scope_single_use_approval_required")
            is not True
            or onesource_handoff.get("separate_readiness_gates")
            != ["platform", "application"]
        ):
            raise ClientOnboardingRuntimeError(
                "controlled ONESOURCE handoff safety scope drifted"
            )
        visibility_handoff = handoffs[
            "onesource.firm.client_visibility.provision"
        ]
        if (
            visibility_handoff.get("global_default_enabled") is not False
            or visibility_handoff.get("live_adapter_installed") is not True
            or visibility_handoff.get("workspace_designation_allowlist")
            != ["demo", "test"]
            or visibility_handoff.get(
                "exact_workspace_and_tenant_allowlist_required"
            )
            is not True
            or visibility_handoff.get("exact_scope_single_use_approval_required")
            is not True
            or visibility_handoff.get(
                "separate_human_and_machine_permissions_required"
            )
            is not True
            or visibility_handoff.get("separate_from_api_application_permissions")
            is not True
            or visibility_handoff.get("precondition_and_positive_readback_required")
            is not True
            or visibility_handoff.get("operations")
            != [
                "onesource.administration.groups.search",
                "onesource.access_control.group.assigned_clients.list",
                "onesource.access_control.group.clients.change",
                "onesource.access_control.group.assigned_users.list",
                "onesource.access_control.products.list",
                "onesource.access_control.group.assigned_products.list",
                "onesource.access_control.group.products.change",
                "onesource.access_control.group.permissions.list",
                "onesource.access_control.group.permissions.change",
            ]
        ):
            raise ClientOnboardingRuntimeError(
                "controlled client visibility handoff safety scope drifted"
            )
        product_setup_handoff = handoffs[
            "onesource.firm.product_setup.provision"
        ]
        if (
            product_setup_handoff.get("global_default_enabled") is not False
            or product_setup_handoff.get("workspace_designation_allowlist")
            != ["demo", "test"]
            or product_setup_handoff.get("exact_scope_single_use_approval_required")
            is not True
            or product_setup_handoff.get("separate_readiness_gates")
            != ["osr_application", "oct_application"]
            or product_setup_handoff.get("fresh_application_readback_required")
            is not True
            or product_setup_handoff.get("read_only_preflight_capability")
            != "osr.reporting_entity.resolve"
            or product_setup_handoff.get("read_only_preflight_implementation")
            != "portal_watcher.product_setup_adapters.OneSourceOsrReportingEntityResolver"
            or product_setup_handoff.get("read_only_preflight_writes_enabled")
            is not False
            or product_setup_handoff.get("platform_association_inference_allowed")
            is not False
            or product_setup_handoff.get("operations")
            != [
                "osr.reporting_entities.search",
                "osr.reporting_entities.get",
                "osr.financial_periods.create",
                "osr.operations.get",
                "osr.period.categories.list",
                "osr.period.currencies.list",
                "oct.master_data.entities.get",
                "oct.master_data.dataset_purposes.list",
                "oct.master_data.template_families.list",
                "oct.master_data.templates.list",
                "oct.datasets.create",
                "oct.datasets.get",
            ]
        ):
            raise ClientOnboardingRuntimeError(
                "controlled product setup handoff safety scope drifted"
            )
        reporting_setup_handoff = handoffs[
            "onesource.firm.osr.reporting_setup.provision"
        ]
        if (
            reporting_setup_handoff.get("global_default_enabled") is not False
            or reporting_setup_handoff.get("workspace_designation_allowlist")
            != ["demo", "test"]
            or reporting_setup_handoff.get("exact_scope_single_use_approval_required")
            is not True
            or reporting_setup_handoff.get("positive_financial_period_evidence_required")
            is not True
            or reporting_setup_handoff.get("fresh_period_readback_required") is not True
            or reporting_setup_handoff.get("conflicting_account_updates_allowed")
            is not False
            or reporting_setup_handoff.get("operations")
            != [
                "osr.reporting_entities.get",
                "osr.period.categories.list",
                "osr.period.currencies.list",
                "osr.period.accounts.list",
                "osr.period.accounts.create",
                "osr.period.accounts.list",
            ]
        ):
            raise ClientOnboardingRuntimeError(
                "controlled reporting setup handoff safety scope drifted"
            )
        trial_balance_handoff = handoffs[
            "onesource.firm.osr.trial_balance.import"
        ]
        if (
            trial_balance_handoff.get("implementation")
            != "portal_watcher.osr_trial_balance_execution.GovernedOneSourceOsrTrialBalance"
            or trial_balance_handoff.get("product_priority")
            != "follow_on_after_flagship_onboarding"
            or trial_balance_handoff.get("global_default_enabled") is not False
            or trial_balance_handoff.get("workspace_designation_allowlist")
            != ["demo", "test"]
            or trial_balance_handoff.get(
                "exact_workspace_tenant_and_capability_allowlist_required"
            )
            is not True
            or trial_balance_handoff.get("exact_scope_single_use_approval_required")
            is not True
            or trial_balance_handoff.get("positive_financial_period_evidence_required")
            is not True
            or trial_balance_handoff.get("fresh_lifecycle_diagnostic_required")
            is not True
            or trial_balance_handoff.get("separate_human_and_machine_permission_required")
            is not True
            or trial_balance_handoff.get("idempotency_key") != "referenceId"
            or trial_balance_handoff.get("positive_collection_readback_required")
            is not True
            or trial_balance_handoff.get("financial_values_in_evidence_allowed")
            is not False
            or trial_balance_handoff.get("operations")
            != [
                "osr.reporting_entities.get",
                "osr.period.accounts.list",
                "osr.period.categories.list",
                "osr.period.currencies.list",
                "osr.period.currency_links.list",
                "osr.period.entity_structure.list",
                "osr.period.regional_settings.get",
                "osr.period.control_paths.list",
                "osr.period.journal_classifications.list",
                "osr.period.journals.list",
                "osr.period.report_attributes.list",
                "osr.period.journals.create",
                "osr.period.journals.list",
            ]
        ):
            raise ClientOnboardingRuntimeError(
                "controlled OSR trial-balance handoff safety scope drifted"
            )
        calendar_handoff = handoffs[
            "onesource.firm.calendar.obligation.provision"
        ]
        if (
            calendar_handoff.get("implementation") is not None
            or calendar_handoff.get("global_default_enabled") is not False
            or calendar_handoff.get("live_adapter_installed") is not False
            or calendar_handoff.get("workspace_designation_allowlist") != []
            or calendar_handoff.get("status")
            != "conditional_plan_only_no_live_adapter"
            or calendar_handoff.get("execution_authority_issued") is not False
            or calendar_handoff.get(
                "exact_obligation_and_deadline_basis_required"
            )
            is not True
            or calendar_handoff.get("generic_calendar_event_creation_allowed")
            is not False
            or calendar_handoff.get("exact_scope_single_use_approval_required")
            is not True
            or calendar_handoff.get("positive_readback_required") is not True
            or calendar_handoff.get("operations") != []
        ):
            raise ClientOnboardingRuntimeError(
                "conditional Calendar handoff safety scope drifted"
            )
        datahub_handoff = handoffs[
            "onesource.firm.datahub.readiness.assess"
        ]
        if (
            datahub_handoff.get("implementation") is not None
            or datahub_handoff.get("global_default_enabled") is not False
            or datahub_handoff.get("live_adapter_installed") is not False
            or datahub_handoff.get("workspace_designation_allowlist") != []
            or datahub_handoff.get("status")
            != "read_only_contract_available_no_runtime_adapter"
            or datahub_handoff.get("execution_authority_issued") is not False
            or datahub_handoff.get("query_apis_are_provisioning") is not False
            or datahub_handoff.get("provisioning_write_supported") is not False
            or datahub_handoff.get(
                "financial_or_business_values_in_evidence_allowed"
            )
            is not False
            or datahub_handoff.get("operations")
            != [
                "datahub.blueprint_types.list",
                "datahub.blueprints.list",
                "datahub.collections.list",
                "datahub.integrations.list",
                "datahub.ingestions.list",
                "datahub.jobs.list",
                "datahub.templates.list",
                "datahub.topics.list",
            ]
        ):
            raise ClientOnboardingRuntimeError(
                "read-only Data Hub readiness handoff safety scope drifted"
            )
        dataflow_handoff = handoffs[
            "onesource.firm.dataflow.request.provision"
        ]
        if (
            dataflow_handoff.get("global_default_enabled") is not False
            or dataflow_handoff.get("workspace_designation_allowlist")
            != ["demo", "test"]
            or dataflow_handoff.get("exact_scope_single_use_approval_required")
            is not True
            or dataflow_handoff.get("server_owned_context_derivation_required")
            is not True
            or dataflow_handoff.get("execution_time_context_drift_check_required")
            is not True
            or dataflow_handoff.get("idempotency_read_required") is not True
            or dataflow_handoff.get("positive_detail_readback_required")
            is not True
            or dataflow_handoff.get("region_gate")
            != "runtime_evidence_and_live_gates"
            or dataflow_handoff.get("app_api_only") is not True
            or dataflow_handoff.get("platform_request_create_forbidden")
            is not True
            or dataflow_handoff.get("operations")
            != [
                "dataflow.clients.list",
                "dataflow.entities.list",
                "dataflow.periods.list",
                "dataflow.years.list",
                "dataflow.codes.list",
                "dataflow.dataproviders.list",
                "dataflow.templates.list",
                "dataflow.requests.list",
                "dataflow.requests.create",
                "dataflow.requests.get",
            ]
        ):
            raise ClientOnboardingRuntimeError(
                "controlled DataFlow handoff safety scope drifted"
            )
        calendar_handoff = handoffs[
            "onesource.firm.calendar.obligation.plan"
        ]
        if (
            calendar_handoff.get("global_default_enabled") is not False
            or calendar_handoff.get("live_adapter_installed") is not False
            or calendar_handoff.get("workspace_designation_allowlist") != []
            or calendar_handoff.get("status") != "server_derived_plan_only"
            or calendar_handoff.get("execution_authority_issued") is not False
            or calendar_handoff.get("server_owned_context_derivation_required")
            is not True
            or calendar_handoff.get("manual_reentry_allowed") is not False
            or calendar_handoff.get("caller_supplied_obligation_id_allowed")
            is not False
            or calendar_handoff.get("exact_unique_canonical_obligation_match_required")
            is not True
            or calendar_handoff.get(
                "calendar_content_and_due_dates_scopes_live_validation_required"
            )
            is not True
            or calendar_handoff.get("external_create_and_readback_adapter_installed")
            is not False
            or calendar_handoff.get("operations")
            != [
                "calendar.obligations.list",
                "calendar.obligations.calculate_due_dates",
                "calendar.due_dates.list",
                "calendar.due_dates.create",
            ]
        ):
            raise ClientOnboardingRuntimeError(
                "controlled Calendar planning handoff safety scope drifted"
            )
        missing_inputs = [
            reference
            for reference in (self.wiring.get("inputs") or {}).values()
            if not (WIRING_PATH.parent / reference).resolve().is_file()
        ]
        if missing_inputs:
            raise ClientOnboardingRuntimeError(
                f"runtime wiring input references are missing: {missing_inputs}"
            )

    def plan(
        self,
        scenario: Mapping[str, Any],
        *,
        requesting_principal_id: str,
        executing_principal_id: str,
        workspace_id: str,
        workspace_kind: str,
        workspace_configuration_version: str,
        organisation_environment_id: str,
        tenant_id: str,
        instance_id: str,
        human_permissions: Sequence[str] = (),
        machine_permissions: Sequence[str] = (),
        policy_snapshot_id: str = "agent-josh-policy-v1",
    ) -> dict[str, Any]:
        """Produce pinned planning/policy artifacts and a controlled action hand-off."""

        required_identifiers = {
            "requesting_principal_id": requesting_principal_id,
            "executing_principal_id": executing_principal_id,
            "workspace_id": workspace_id,
            "workspace_kind": workspace_kind,
            "workspace_configuration_version": workspace_configuration_version,
            "organisation_environment_id": organisation_environment_id,
            "tenant_id": tenant_id,
            "instance_id": instance_id,
            "policy_snapshot_id": policy_snapshot_id,
        }
        missing_identifiers = [key for key, value in required_identifiers.items() if not value]
        if missing_identifiers:
            raise ClientOnboardingRuntimeError(
                f"server-owned run identifiers are required: {missing_identifiers}"
            )

        event = scenario.get("event")
        if not isinstance(event, Mapping) or event.get("type") != "engagement.signed":
            raise ClientOnboardingRuntimeError("validated engagement.signed event is required")
        created_at = str(scenario.get("observed_at") or "")
        if not created_at:
            raise ClientOnboardingRuntimeError("an observed_at timestamp is required")

        demo = run_acme_onboarding_demo(scenario)
        process_knowledge = self.process_knowledge_retriever.retrieve(
            observed_at=created_at
        )
        product_flow_path = (
            WIRING_PATH.parent
            / self.wiring["inputs"]["product_readiness_evidence"]
        ).resolve()
        product_flow_evidence = _load_json(product_flow_path)
        if (
            product_flow_evidence.get("kind") != "user_observed_product_flow"
            or set((product_flow_evidence.get("products") or {})) != {"osr", "oct"}
        ):
            raise ClientOnboardingRuntimeError(
                "ONESOURCE product-readiness evidence contract is invalid"
            )
        product_readiness = assess_product_application_readiness(
            platform_common_entity_association_verified=False,
            osr_reporting_entity_addition_verified=False,
            oct_product_specific_completion_verified=False,
        )
        demo["evidence"]["sources"]["onesource_product_readiness"] = {
            "evidence_id": product_flow_evidence["evidence_id"],
            "kind": product_flow_evidence["kind"],
            "observed_at": product_flow_evidence["observed_at"],
            "evidence_digest": _digest(product_flow_evidence),
            "limitations": deepcopy(product_flow_evidence.get("limitations") or []),
        }
        demo["evidence"]["sources"]["onesource_help_support"] = {
            "provider_contract_id": process_knowledge["provider_contract_id"],
            "provider_contract_version": process_knowledge[
                "provider_contract_version"
            ],
            "source_capability_id": process_knowledge["source_capability_id"],
            "status": process_knowledge["status"],
            "intelligence_digest": process_knowledge["intelligence_digest"],
            "source_evidence_ids": deepcopy(
                process_knowledge["source_evidence_ids"]
            ),
            "source_records": deepcopy(process_knowledge["sources"]),
            "authoritative_for": deepcopy(
                process_knowledge["trust_classification"]["authoritative_for"]
            ),
            "authoritative_for_executable_semantics": False,
            "execution_authority_issued": False,
        }
        demo["evidence"]["decisions"]["product_application_readiness"] = deepcopy(
            product_readiness
        )
        skill = self.skill_document["skill"]
        if workspace_kind not in set(skill["supported_workspace_kinds"]):
            raise ClientOnboardingRuntimeError(
                f"client.onboarding is not compatible with workspace kind: {workspace_kind}"
            )
        skill_digest = _digest(skill)
        registry_digest = _digest(_load_json(SKILL_REGISTRY_PATH))
        wiring_digest = _digest(self.wiring)
        event_id = str(event.get("id") or "")
        correlation_id = _stable_id(
            "correlation",
            [event_id, workspace_id, workspace_configuration_version, tenant_id],
        )
        run_id = _stable_id(
            "skill-run",
            [
                event_id,
                workspace_id,
                workspace_configuration_version,
                skill["id"],
                skill["version"],
                tenant_id,
            ],
        )
        node_ids, source_evidence_ids = _context_node_ids(
            demo, workspace_id=workspace_id
        )
        source_evidence_ids.append(str(product_flow_evidence["evidence_id"]))
        source_evidence_ids = list(dict.fromkeys(source_evidence_ids))

        artifacts: list[RuntimeArtifact] = []

        def emit(kind: str, producer: str, body: Mapping[str, Any]) -> RuntimeArtifact:
            artifact = RuntimeArtifact.build(
                kind,
                body,
                run_id=run_id,
                producer_component=producer,
                created_at=created_at,
                correlation_id=correlation_id,
                causation_id=event_id,
            )
            validate_runtime_artifact(artifact)
            artifacts.append(artifact)
            return artifact

        selection_snapshot = emit(
            "context_snapshot",
            "context_resolver",
            {
                "snapshot_id": _stable_id("selection-context", event),
                "invocation": "selection_context",
                "workspace_id": workspace_id,
                "workspace_kind": workspace_kind,
                "node_ids": [
                    _stable_id("context-node", ["workspace", workspace_id]),
                    _stable_id("context-node", ["event_type", event["type"]]),
                ],
                "source_policy_digest": _digest("engagement.signed.selection.v1"),
                "snapshot_digest": _digest({"type": event["type"], "event_id": event_id}),
                "frozen_at": created_at,
            },
        )
        emit(
            "context_resolution_report",
            "context_resolver",
            {
                "invocation": "selection_context",
                "requirements_digest": _digest(["validated_engagement_event"]),
                "snapshot_id": selection_snapshot.value["snapshot_id"],
                "snapshot_digest": selection_snapshot.value["snapshot_digest"],
                "satisfied": ["validated_engagement_event"],
                "missing": [],
                "stale": [],
                "conflicting": [],
                "prohibited": [],
                "outcome": "resolved",
            },
        )
        selection = emit(
            "selection_decision",
            "skill_definition",
            {
                "event_id": event_id,
                "selection_context_snapshot_id": selection_snapshot.value["snapshot_id"],
                "eligible_skill_versions": [f"{skill['id']}@{skill['version']}"],
                "selected_skill_id": skill["id"],
                "selected_skill_version": skill["version"],
                "selection_method": "deterministic_registered_trigger",
                "reason_codes": ["registered_engagement_signed_trigger"],
                "outcome": "selected",
            },
        )
        emit(
            "pinned_skill_definition",
            "skill_definition",
            {
                "skill_id": skill["id"],
                "skill_version": skill["version"],
                "registry_digest": registry_digest,
                "definition_digest": skill_digest,
                "selection_decision_id": selection.value["artifact_id"],
            },
        )

        readiness = demo["readiness"]
        execution_snapshot = emit(
            "context_snapshot",
            "context_resolver",
            {
                "snapshot_id": _stable_id("execution-context", [node_ids, readiness]),
                "invocation": "execution_context",
                "workspace_id": workspace_id,
                "workspace_kind": workspace_kind,
                "node_ids": node_ids,
                "source_policy_digest": _digest(
                    ["highq.isheet.agent-josh-context.v1", "companies_house"]
                ),
                "snapshot_digest": _digest(
                    {
                        "node_ids": node_ids,
                        "readiness": readiness,
                        "source_evidence_ids": source_evidence_ids,
                    }
                ),
                "frozen_at": created_at,
            },
        )
        missing_context = list(readiness.get("blockers") or [])
        emit(
            "context_resolution_report",
            "context_resolver",
            {
                "invocation": "execution_context",
                "requirements_digest": _digest(skill["required_context"]),
                "snapshot_id": execution_snapshot.value["snapshot_id"],
                "snapshot_digest": execution_snapshot.value["snapshot_digest"],
                "satisfied": [
                    item for item in skill["required_context"] if not missing_context
                ],
                "missing": missing_context,
                "stale": [],
                "conflicting": [],
                "prohibited": [],
                "outcome": "resolved" if not missing_context else "needs_context",
            },
        )

        provision_actions = demo["provisioning_plan"]["actions"]
        highq_action = demo["prepared_highq_action"]
        planned_capabilities = {
            action["capability"] for action in provision_actions
        } | {highq_action["capability"]}
        planned_capabilities.add("onesource.help_support.search")
        planned_capabilities.update(
            str(action["inputs"]["read_capability"])
            for action in provision_actions
            if isinstance(action.get("inputs"), Mapping)
            and action["inputs"].get("read_capability")
        )
        if planned_capabilities != set(skill["capability_refs"]):
            raise ClientOnboardingRuntimeError(
                "planned capabilities do not exactly match the pinned skill definition"
            )
        ordered_actions: list[dict[str, Any]] = []
        for action in provision_actions:
            read_capability = (action.get("inputs") or {}).get("read_capability")
            read_action_id = None
            if read_capability:
                read_action_id = f"{action['id']}:readiness"
                ordered_actions.append(
                    {
                        "action_id": read_action_id,
                        "business_capability_id": str(read_capability),
                        "dependencies": list(action["dependencies"]),
                        "execution_mode": "plan_only_readiness",
                    }
                )
            ordered_actions.append(
                {
                    "action_id": action["id"],
                    "business_capability_id": action["capability"],
                    "dependencies": [
                        *list(action["dependencies"]),
                        *([read_action_id] if read_action_id else []),
                    ],
                    "execution_mode": "plan_only",
                }
            )
        ordered_actions.append(
            {
                "action_id": "process-knowledge:help-support",
                "business_capability_id": "onesource.help_support.search",
                "dependencies": [],
                "execution_mode": "optional_read_only_process_knowledge",
            }
        )
        ordered_actions.append(
            {
                "action_id": highq_action["id"],
                "business_capability_id": highq_action["capability"],
                "dependencies": [],
                "execution_mode": "controlled_runner",
            }
        )
        plan_digest = _digest(ordered_actions)
        capability_plan = emit(
            "capability_plan",
            "capability_resolver",
            {
                "plan_id": demo["provisioning_plan"]["id"],
                "plan_version": 1,
                "skill_definition_digest": skill_digest,
                "context_snapshot_id": execution_snapshot.value["snapshot_id"],
                "ordered_actions": ordered_actions,
                "dependency_digest": _digest(
                    {item["action_id"]: item["dependencies"] for item in ordered_actions}
                ),
                "plan_digest": plan_digest,
            },
        )

        highq_binding = self.wiring["bindings"]["highq.client_acceptance.enrich"]
        onesource_handoff = self.wiring["controlled_execution_handoffs"][
            "onesource.firm.client_entity.provision"
        ]
        api_application_access_handoff = self.wiring[
            "controlled_execution_handoffs"
        ]["onesource.firm.api_application_client_access.provision"]
        client_visibility_handoff = self.wiring["controlled_execution_handoffs"][
            "onesource.firm.client_visibility.provision"
        ]
        product_setup_handoff = self.wiring["controlled_execution_handoffs"][
            "onesource.firm.product_setup.provision"
        ]
        reporting_setup_handoff = self.wiring["controlled_execution_handoffs"][
            "onesource.firm.osr.reporting_setup.provision"
        ]
        trial_balance_handoff = self.wiring["controlled_execution_handoffs"][
            "onesource.firm.osr.trial_balance.import"
        ]
        calendar_provisioning_handoff = self.wiring["controlled_execution_handoffs"][
            "onesource.firm.calendar.obligation.provision"
        ]
        datahub_handoff = self.wiring["controlled_execution_handoffs"][
            "onesource.firm.datahub.readiness.assess"
        ]
        dataflow_handoff = self.wiring["controlled_execution_handoffs"][
            "onesource.firm.dataflow.request.provision"
        ]
        calendar_plan_handoff = self.wiring["controlled_execution_handoffs"][
            "onesource.firm.calendar.obligation.plan"
        ]
        binding_digest = _digest(highq_binding)
        workspace_product_route_id = _stable_id(
            "workspace-product-route",
            [workspace_id, workspace_configuration_version, "highq"],
        )
        route_body = {
            "route_decision_id": _stable_id(
                "route",
                [
                    workspace_product_route_id,
                    tenant_id,
                    instance_id,
                    highq_binding["binding_id"],
                ],
            ),
            "workspace_id": workspace_id,
            "workspace_configuration_version": workspace_configuration_version,
            "business_capability_id": "highq.client_acceptance.enrich",
            "product_id": "highq",
            "workspace_product_route_id": workspace_product_route_id,
            "organisation_environment_id": organisation_environment_id,
            "tenant_id": tenant_id,
            "instance_id": instance_id,
            "surface_id": "highq-rest-v14-isheet-item",
            "credential_reference_id": "deployment-owned:highq",
            "client_manager_state": "not_applicable",
            "adapter_binding_id": highq_binding["binding_id"],
            "source_evidence_ids": source_evidence_ids,
            "resolved_at": created_at,
        }
        route_body["route_digest"] = _digest(route_body)
        route = emit("route_decision", "capability_resolver", route_body)

        for action in provision_actions:
            read_capability = (action.get("inputs") or {}).get("read_capability")
            if read_capability:
                emit(
                    "capability_resolution",
                    "capability_resolver",
                    {
                        "action_id": f"{action['id']}:readiness",
                        "business_capability_id": str(read_capability),
                        "resolution_status": "documented_plan_only_readiness",
                        "binding_id": None,
                        "binding_digest": None,
                        "route_decision_id": None,
                        "route_digest": None,
                        "source_evidence_ids": source_evidence_ids,
                        "resolved_at": created_at,
                    },
                )
            emit(
                "capability_resolution",
                "capability_resolver",
                {
                    "action_id": action["id"],
                    "business_capability_id": action["capability"],
                    "resolution_status": (
                        "manual_platform_admin_step_required"
                        if action["capability"]
                        == "onesource.api_application.client_access.ensure"
                        else "resolved_read_only_exact_resolution"
                        if action["capability"] == "osr.reporting_entity.resolve"
                        else "blocked_controlled_deployment_seam_uninstalled"
                        if action["capability"]
                        == "onesource.human_client_visibility.ensure"
                        else "blocked_plan_only"
                    ),
                    "binding_id": (
                        product_setup_handoff["binding_id"]
                        if action["capability"] == "osr.reporting_entity.resolve"
                        else None
                    ),
                    "binding_digest": (
                        _digest(product_setup_handoff)
                        if action["capability"] == "osr.reporting_entity.resolve"
                        else None
                    ),
                    "route_decision_id": None,
                    "route_digest": None,
                    "source_evidence_ids": source_evidence_ids,
                    "resolved_at": created_at,
                },
            )
        emit(
            "capability_resolution",
            "capability_resolver",
            {
                "action_id": "process-knowledge:help-support",
                "business_capability_id": "onesource.help_support.search",
                "resolution_status": (
                    "optional_provider_not_installed"
                    if process_knowledge["status"] == "provider_not_installed"
                    else "normalized_provider_retrieval_failed"
                    if process_knowledge["status"] == "retrieval_failed"
                    else "resolved_normalized_read_only_provider"
                ),
                "binding_id": (
                    self.wiring["process_knowledge_providers"]["help_support"][
                        "binding_id"
                    ]
                    if process_knowledge["status"] != "provider_not_installed"
                    else None
                ),
                "binding_digest": (
                    _digest(
                        self.wiring["process_knowledge_providers"]["help_support"]
                    )
                    if process_knowledge["status"] != "provider_not_installed"
                    else None
                ),
                "route_decision_id": None,
                "route_digest": None,
                "source_evidence_ids": process_knowledge["source_evidence_ids"],
                "resolved_at": created_at,
            },
        )
        emit(
            "capability_resolution",
            "capability_resolver",
            {
                "action_id": highq_action["id"],
                "business_capability_id": highq_action["capability"],
                "resolution_status": "resolved_controlled_runner",
                "binding_id": highq_binding["binding_id"],
                "binding_digest": binding_digest,
                "route_decision_id": route.value["route_decision_id"],
                "route_digest": route.value["route_digest"],
                "source_evidence_ids": source_evidence_ids,
                "resolved_at": created_at,
            },
        )

        human_grants = set(human_permissions)
        machine_grants = set(machine_permissions)
        highq_human_required = {
            "client.onboarding.plan",
            "highq:client_acceptance:write",
        }
        highq_machine_required = {
            "highq:isheet:item:read",
            "highq:isheet:item:write",
        }
        human_allowed = highq_human_required.issubset(human_grants)
        machine_allowed = highq_machine_required.issubset(machine_grants)
        context_allowed = not missing_context
        changes_prepared = bool(highq_action.get("changes"))
        highq_policy_outcome = (
            "needs_approval"
            if human_allowed and machine_allowed and context_allowed and changes_prepared
            else "allow"
            if human_allowed and machine_allowed and context_allowed
            else "deny"
        )
        reason_codes = []
        if "client.onboarding.plan" not in human_grants:
            reason_codes.append("missing_skill_permission")
        if "highq:client_acceptance:write" not in human_grants:
            reason_codes.append("missing_human_permission")
        if not machine_allowed:
            reason_codes.append("missing_machine_permission")
        if not context_allowed:
            reason_codes.append("context_not_ready")
        if highq_policy_outcome == "needs_approval":
            reason_codes.append("exact_scope_approval_required")
        if not changes_prepared:
            reason_codes.append("no_change_required")

        for action in provision_actions:
            policy = emit(
                "policy_decision",
                "policy_approval_checks",
                {
                    "decision_id": _stable_id("policy", [run_id, action["id"]]),
                    "action_id": action["id"],
                    "policy_snapshot_id": policy_snapshot_id,
                    "policy_version": "1.0.0",
                    "evaluated_evidence": source_evidence_ids,
                    "human_permission_result": "not_evaluated_execution_disabled",
                    "machine_permission_result": "not_evaluated_execution_disabled",
                    "risk_result": "blocked",
                    "separation_of_duties_result": "not_evaluated_execution_disabled",
                    "adapter_readiness_result": "unavailable_plan_only",
                    "outcome": "blocked",
                    "reason_codes": ["live_execution_disabled"],
                    "decided_at": created_at,
                },
            )
            emit(
                "approval_disposition",
                "policy_approval_checks",
                {
                    "action_id": action["id"],
                    "requirement": "required_before_execution",
                    "status": "not_evaluated_execution_disabled",
                    "approval_evidence_id": None,
                    "approval_bindings_digest": _digest(
                        [action["id"], execution_snapshot.value["snapshot_digest"]]
                    ),
                    "evaluated_at": created_at,
                    "policy_decision_id": policy.value["decision_id"],
                },
            )

        highq_policy = emit(
            "policy_decision",
            "policy_approval_checks",
            {
                "decision_id": _stable_id("policy", [run_id, highq_action["id"]]),
                "action_id": highq_action["id"],
                "policy_snapshot_id": policy_snapshot_id,
                "policy_version": "1.0.0",
                "evaluated_evidence": source_evidence_ids,
                "human_permission_result": "allow" if human_allowed else "deny",
                "machine_permission_result": "allow" if machine_allowed else "deny",
                "risk_result": "needs_approval" if changes_prepared else "allow",
                "separation_of_duties_result": "requires_distinct_approver",
                "adapter_readiness_result": "controlled_runner_available",
                "outcome": highq_policy_outcome,
                "reason_codes": reason_codes,
                "decided_at": created_at,
            },
        )
        approval = emit(
            "approval_disposition",
            "policy_approval_checks",
            {
                "action_id": highq_action["id"],
                "requirement": "exact_scope_single_use" if changes_prepared else "not_required",
                "status": (
                    "pending"
                    if highq_policy_outcome == "needs_approval"
                    else "not_required"
                    if highq_policy_outcome == "allow"
                    else "blocked_by_policy"
                ),
                "approval_evidence_id": None,
                "approval_bindings_digest": _digest(
                    {
                        "human_subject": requesting_principal_id,
                        "action_id": highq_action["id"],
                        "payload_context_digest": _digest(
                            [
                                highq_action["approval"]["scope"],
                                execution_snapshot.value["snapshot_digest"],
                            ]
                        ),
                        "route_digest": route.value["route_digest"],
                        "policy_version": "1.0.0",
                        "single_use": True,
                    }
                ),
                "evaluated_at": created_at,
                "policy_decision_id": highq_policy.value["decision_id"],
            },
        )

        if missing_context:
            state = "awaiting_input"
        elif highq_policy_outcome == "needs_approval":
            state = "awaiting_approval"
        else:
            state = "blocked"

        onboarding_chain = _onboarding_chain_projection(
            plan=demo["provisioning_plan"],
            handoffs=self.wiring["controlled_execution_handoffs"],
            planning_evidence_id=str(demo["evidence"]["evidence_id"]),
            source_evidence_ids=source_evidence_ids,
            process_knowledge=process_knowledge,
        )

        emitted = [artifact.kind for artifact in artifacts]
        pending_artifacts = [
            kind
            for kind in _load_json(RUNTIME_CONTRACT_PATH)["runtime_protocol"][
                "handoff_artifacts"
            ]
            if kind not in set(emitted)
        ]
        result = {
            "run_envelope": {
                "run_id": run_id,
                "event_id": event_id,
                "correlation_id": correlation_id,
                "causation_id": event_id,
                "requesting_principal_id": requesting_principal_id,
                "executing_principal_id": executing_principal_id,
                "workspace_id": workspace_id,
                "workspace_kind": workspace_kind,
                "workspace_configuration_version": workspace_configuration_version,
                "skill_id": skill["id"],
                "skill_version": skill["version"],
                "context_snapshot_id": execution_snapshot.value["snapshot_id"],
                "plan_id": capability_plan.value["plan_id"],
                "plan_version": capability_plan.value["plan_version"],
                "route_decision_ids": [route.value["route_decision_id"]],
                "policy_snapshot_id": policy_snapshot_id,
                "state": state,
                "created_at": created_at,
            },
            "skill_definition_digest": skill_digest,
            "runtime_wiring_digest": wiring_digest,
            "provisioning_plan": deepcopy(demo["provisioning_plan"]),
            "prepared_controlled_action": deepcopy(highq_action),
            "planning_evidence": deepcopy(demo["evidence"]),
            "experience_projection": {
                "scenario_id": demo["scenario_id"],
                "workspace": {
                    "workspace_id": workspace_id,
                    "workspace_kind": workspace_kind,
                },
                "context": deepcopy(demo["context"]),
                "entity_intelligence": deepcopy(demo["entity_intelligence"]),
                "readiness": deepcopy(demo["readiness"]),
                "product_readiness": {
                    "current": deepcopy(product_readiness),
                    "model": {
                        "evidence_id": product_flow_evidence["evidence_id"],
                        "kind": product_flow_evidence["kind"],
                        "platform": deepcopy(product_flow_evidence["platform"]),
                        "products": deepcopy(product_flow_evidence["products"]),
                        "limitations": deepcopy(product_flow_evidence["limitations"]),
                    },
                },
                "process_knowledge": deepcopy(process_knowledge),
                "onboarding_chain": onboarding_chain,
            },
            "runtime_artifacts": [
                {"kind": artifact.kind, **artifact.as_dict()} for artifact in artifacts
            ],
            "emitted_artifact_kinds": emitted,
            "pending_artifact_kinds": pending_artifacts,
            "execution_boundary": {
                "generic_live_executor_enabled": False,
                "live_onesource_execution_enabled": False,
                "external_write_count": 0,
                "execution_authority_issued": False,
                "controlled_binding_id": highq_binding["binding_id"],
                "controlled_onesource_handoff_id": onesource_handoff["binding_id"],
                "api_application_client_access_handoff_id": (
                    api_application_access_handoff["binding_id"]
                ),
                "api_application_client_access_live_adapter_installed": False,
                "api_application_client_access_execution_authority_issued": False,
                "api_application_client_access_status": (
                    api_application_access_handoff["status"]
                ),
                "controlled_client_visibility_handoff_id": client_visibility_handoff[
                    "binding_id"
                ],
                "client_visibility_live_adapter_installed": True,
                "human_visibility_separate_from_api_application_permissions": True,
                "controlled_product_setup_handoff_id": product_setup_handoff[
                    "binding_id"
                ],
                "controlled_reporting_setup_handoff_id": reporting_setup_handoff[
                    "binding_id"
                ],
                "controlled_osr_trial_balance_handoff_id": trial_balance_handoff[
                    "binding_id"
                ],
                "primary_implementation_priority": (
                    "highq_to_onesource_five_product_onboarding"
                ),
                "flagship_product_branches": [
                    "OSR",
                    "OCT",
                    "Calendar",
                    "Data Hub",
                    "DataFlow",
                ],
                "highest_priority_blocked_seam": (
                    "osr_reporting_entity_activation_association"
                ),
                "conditional_calendar_provisioning_handoff_id": calendar_provisioning_handoff[
                    "binding_id"
                ],
                "controlled_datahub_readiness_handoff_id": datahub_handoff[
                    "binding_id"
                ],
                "controlled_dataflow_handoff_id": dataflow_handoff["binding_id"],
                "controlled_calendar_handoff_id": calendar_plan_handoff["binding_id"],
                "help_support_process_knowledge_status": process_knowledge[
                    "status"
                ],
                "help_support_authoritative_for_executable_semantics": False,
                "onesource_handoff_requires_workspace_allowlist": True,
                "separate_product_readiness_gates": True,
                "approval_disposition_id": approval.value["artifact_id"],
            },
            "completion_eligible": False,
        }
        if _SECRET_FIELD.search(_canonical(result)):
            raise ClientOnboardingRuntimeError("runtime output contains a secret-bearing field")
        return result
