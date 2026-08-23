from __future__ import annotations

import json
from pathlib import Path

from portal_watcher.planner import RUNTIME_STATES, STATE_TRANSITIONS


ROOT = Path(__file__).resolve().parents[1]
CONSTITUTION_PATH = ROOT / "specs" / "agent-josh" / "platform_constitution.json"
DOC_PATH = ROOT / "docs" / "agent-josh-platform-contract.md"


def _constitution():
    return json.loads(CONSTITUTION_PATH.read_text(encoding="utf-8"))


def test_constitution_is_versioned_plan_only_and_json_round_trips():
    contract = _constitution()
    assert contract["schema_version"] == 1
    assert contract["contract_version"] == "1.1.0"
    assert contract["status"] == "normative_architecture_plan_only"
    assert contract["live_onesource_execution_enabled"] is False
    assert json.loads(json.dumps(contract, sort_keys=True)) == contract


def test_constitution_adopts_existing_planner_state_machine_exactly():
    runtime = _constitution()["runtime"]
    assert tuple(runtime["states"]) == RUNTIME_STATES
    assert {
        state: tuple(targets)
        for state, targets in runtime["transitions"].items()
    } == STATE_TRANSITIONS
    assert runtime["transitions"]["completed"] == []
    assert runtime["guards"]["verification_required_before_completed"] is True
    assert runtime["guards"]["evidence_persisted_before_completed"] is True


def test_run_envelope_pins_every_decision_that_can_change_execution():
    required = set(_constitution()["runtime"]["run_envelope_required_fields"])
    assert {
        "event_id",
        "correlation_id",
        "causation_id",
        "requesting_principal_id",
        "executing_principal_id",
        "workspace_id",
        "workspace_kind",
        "workspace_configuration_version",
        "skill_id",
        "skill_version",
        "context_snapshot_id",
        "plan_version",
        "route_decision_ids",
        "policy_snapshot_id",
    }.issubset(required)


def test_route_is_workspace_first_product_explicit_and_never_silently_fails_over():
    routing = _constitution()["routing"]
    order = routing["resolution_order"]
    assert order.index("workspace") < order.index("workspace_configuration")
    assert order.index("workspace_configuration") < order.index("business_capability")
    assert order.index("product") < order.index("workspace_product_route")
    assert order.index("workspace_product_route") < order.index(
        "workspace_tenant_connection"
    )
    assert order.index("workspace_tenant_connection") < order.index("credential_reference")
    assert order.index("credential_reference") < order.index("client_manager_readiness")
    assert order[-1] == "adapter_binding"
    policy = routing["policy"]
    assert policy["workspace_scoped_configuration_required"] is True
    assert policy["unscoped_global_route_fallback_allowed"] is False
    assert policy["workspace_and_product_route_key_required"] is True
    assert policy["different_products_may_route_to_different_tenants"] is True
    assert policy["workspace_switch_requires_fresh_route_resolution"] is True
    assert policy["route_pinned_before_approval"] is True
    assert policy["mutation_silent_failover_allowed"] is False
    assert policy["cross_tenant_failover_after_approval_allowed"] is False
    assert policy["route_change_invalidates_approval"] is True
    assert policy["tenant_enablement_implies_product_enablement"] is False


def test_route_decision_pins_workspace_configuration_and_product_mapping():
    required = set(_constitution()["routing"]["route_decision_required_fields"])
    assert {
        "workspace_id",
        "workspace_configuration_version",
        "workspace_product_route_id",
        "product_id",
        "tenant_id",
        "credential_reference_id",
        "route_digest",
    }.issubset(required)


def test_skill_contract_is_implementation_complete_and_model_bounded():
    skill = _constitution()["skill_contract"]
    assert {
        "id",
        "version",
        "outcome",
        "supported_workspace_kinds",
        "context_scope",
        "required_context",
        "capability_refs",
        "human_permissions",
        "machine_permissions",
        "approval_policy",
        "verification_assertions",
        "idempotency_policy",
        "retry_policy",
        "memory_reads",
        "memory_writes",
    }.issubset(set(skill["required_fields"]))
    assert skill["policy"]["direct_adapter_invocation"] is False
    assert skill["policy"]["model_may_add_capabilities"] is False
    assert skill["policy"]["unsupported_workspace_kind_blocks_selection"] is True
    assert skill["policy"]["client_context_is_universally_required"] is False
    assert skill["policy"]["missing_binding_blocks_execution"] is True


def test_context_and_memory_keep_provenance_verification_and_secrets_safe():
    contract = _constitution()
    node_fields = set(contract["context_model"]["node_required_fields"])
    assert {
        "source_id",
        "workspace_id",
        "subject_role",
        "evidence_ids",
        "observed_at",
        "effective_at",
        "confidence",
        "verification_state",
        "sensitivity",
        "freshness_policy",
    }.issubset(node_fields)
    assert contract["context_model"]["policy"]["conflicts_preserved_with_provenance"] is True
    assert contract["context_model"]["policy"]["organisation_is_not_synonymous_with_client"] is True
    assert contract["context_model"]["policy"]["client_role_is_conditional_on_workspace_kind"] is True
    memory = contract["memory_model"]["policy"]
    assert memory["automatic_promotion_requires_verified_output_or_accepted_human_decision"] is True
    assert memory["corrections_supersede_and_preserve_lineage"] is True
    assert memory["secrets_allowed"] is False
    assert memory["hidden_model_reasoning_allowed"] is False


def test_security_separates_permissions_approval_and_model_output():
    security = _constitution()["security_model"]
    assert {
        "effective_human_permissions",
        "effective_machine_permissions",
        "workspace_id",
        "workspace_membership",
        "workspace_connection_access",
        "route_decision",
        "separation_of_duties_policy",
    }.issubset(set(security["authorization_required_evidence"]))
    assert {"human_subject", "payload_context_digest", "route_digest", "expiry", "single_use"}.issubset(
        set(security["approval_required_bindings"])
    )
    policy = security["policy"]
    assert policy["default_allow"] is False
    assert policy["permissions_scoped_to_workspace"] is True
    assert policy["connections_scoped_to_workspace"] is True
    assert policy["permissions_inherited_between_workspaces"] is False
    assert policy["human_and_machine_principals_separate"] is True
    assert policy["approval_is_permission_grant"] is False
    assert policy["model_has_authorization_authority"] is False
    assert policy["model_has_policy_override_authority"] is False
    assert policy["credentials_in_plans_context_memory_logs_or_evidence"] is False


def test_normative_document_covers_all_five_constitution_areas():
    document = DOC_PATH.read_text(encoding="utf-8")
    for heading in (
        "## Runtime lifecycle model",
        "## Tenant and product routing model",
        "## Skill contract",
        "## Context and memory model",
        "## Security and permission model",
    ):
        assert heading in document
    assert "docs/workspace-context-model.md" in document
