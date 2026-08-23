from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_PATH = ROOT / "specs" / "agent-josh" / "skill_runtime_contract.json"
CONSTITUTION_PATH = ROOT / "specs" / "agent-josh" / "platform_constitution.json"
DOC_PATH = ROOT / "docs" / "skill-runtime-contract.md"


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_pointer(document, pointer: str):
    value = document
    for token in pointer.lstrip("/").split("/"):
        value = value[token.replace("~1", "/").replace("~0", "~")]
    return value


def _schema_references(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if key.endswith("_ref"):
                yield child
            yield from _schema_references(child)
    elif isinstance(value, list):
        for child in value:
            yield from _schema_references(child)


def test_skill_runtime_is_versioned_plan_only_and_json_round_trips():
    contract = _load(RUNTIME_PATH)
    assert contract["schema_version"] == 1
    assert contract["contract_version"] == "1.1.0"
    assert contract["status"] == "normative_architecture_plan_only"
    assert contract["generic_live_executor_enabled"] is False
    assert contract["live_onesource_execution_enabled"] is False
    assert json.loads(json.dumps(contract, sort_keys=True)) == contract


def test_every_constitution_dependency_resolves_and_version_is_pinned():
    runtime = _load(RUNTIME_PATH)
    constitution = _load(CONSTITUTION_PATH)
    dependency = runtime["constitution"]
    assert dependency["path"] == "platform_constitution.json"
    assert dependency["required_contract_version"] == constitution["contract_version"]
    assert len(dependency["dependencies"]) == len(set(dependency["dependencies"]))
    for pointer in dependency["dependencies"]:
        assert _resolve_pointer(constitution, pointer) is not None


def test_runtime_reuses_constitutional_phases_and_keeps_component_order_fixed():
    runtime = _load(RUNTIME_PATH)
    constitution = _load(CONSTITUTION_PATH)
    protocol = runtime["runtime_protocol"]
    assert protocol["constitutional_phases"] == constitution["runtime"]["phases"]
    assert protocol["component_order"] == [
        "context_resolver",
        "skill_definition",
        "capability_resolver",
        "policy_approval_checks",
        "executor_boundary",
        "verifier",
        "evidence_output",
    ]
    assert set(protocol["component_order"]) == set(runtime["components"])
    invocation_order = [
        (invocation["component"], invocation["operation"])
        for invocation in protocol["invocation_order"]
    ]
    assert invocation_order == [
        ("context_resolver", "selection_context"),
        ("skill_definition", "select"),
        ("capability_resolver", "abstract_planning"),
        ("context_resolver", "execution_context"),
        ("capability_resolver", "binding_and_route_resolution"),
        ("policy_approval_checks", "evaluate"),
        ("policy_approval_checks", "approval"),
        ("executor_boundary", "execute"),
        ("verifier", "verify"),
        ("evidence_output", "persist"),
        ("evidence_output", "memory_eligibility"),
    ]
    assert all(
        invocation["phase"] in constitution["runtime"]["phases"]
        for invocation in protocol["invocation_order"]
    )
    operated_phases = {
        phase
        for component in runtime["components"].values()
        for phase in component["operates_in_phases"]
    }
    assert operated_phases == set(constitution["runtime"]["phases"]) - {"event_validation"}
    assert protocol["policy"]["coordinator_owns_state_transitions"] is True
    assert protocol["policy"]["components_may_directly_change_run_state"] is False
    assert protocol["policy"]["ambient_authority_allowed"] is False


def test_component_schema_references_point_to_constitution_owned_shapes():
    runtime = _load(RUNTIME_PATH)
    components = runtime["components"]
    assert components["skill_definition"]["definition_schema_ref"].endswith(
        "#/skill_contract/required_fields"
    )
    assert components["context_resolver"]["context_node_schema_ref"].endswith(
        "#/context_model/node_required_fields"
    )
    assert components["capability_resolver"]["route_schema_ref"].endswith(
        "#/routing/route_decision_required_fields"
    )
    assert components["policy_approval_checks"]["authorization_evidence_ref"].endswith(
        "#/security_model/authorization_required_evidence"
    )
    assert components["policy_approval_checks"]["approval_bindings_ref"].endswith(
        "#/security_model/approval_required_bindings"
    )


def test_every_machine_schema_reference_resolves_to_a_declared_dependency():
    runtime = _load(RUNTIME_PATH)
    constitution = _load(CONSTITUTION_PATH)
    dependencies = set(runtime["constitution"]["dependencies"])
    references = list(_schema_references(runtime))
    assert references
    for reference in references:
        path, pointer = reference.split("#", maxsplit=1)
        assert path == runtime["constitution"]["path"]
        assert pointer in dependencies
        assert _resolve_pointer(constitution, pointer) is not None


def test_every_handoff_has_an_artifact_contract_and_common_trace_fields():
    contract = _load(RUNTIME_PATH)
    artifact_contract = contract["artifact_contract"]
    artifacts = artifact_contract["artifacts"]
    assert set(contract["runtime_protocol"]["handoff_artifacts"]) == set(artifacts)
    for artifact in artifacts.values():
        assert "required_fields" in artifact or "nested_schema_ref" in artifact
    assert {
        "artifact_id",
        "run_id",
        "producer_component",
        "correlation_id",
        "causation_id",
        "content_digest",
    }.issubset(set(artifact_contract["common_required_fields"]))
    assert {
        "workspace_id",
        "workspace_kind",
        "workspace_configuration_version",
        "plan_version",
        "action_id",
        "skill_version",
        "context_digest",
        "payload_digest",
        "route_digest",
        "binding_digest",
        "policy_snapshot_id",
        "approval_disposition_id",
        "nonce",
        "single_use",
    }.issubset(set(artifacts["execution_authority"]["required_fields"]))
    assert {"workspace_id", "workspace_kind"}.issubset(
        set(artifacts["context_snapshot"]["required_fields"])
    )


def test_permissions_approval_execution_and_verification_remain_separate():
    contract = _load(RUNTIME_PATH)
    components = contract["components"]
    policy_outputs = set(components["policy_approval_checks"]["produces"])
    assert {"policy_decision", "approval_disposition", "execution_authority"}.issubset(
        policy_outputs
    )
    assert "treat_approval_as_permission" in components["policy_approval_checks"]["may_not"]
    assert components["policy_approval_checks"]["execution_authority_condition"] == (
        "resolved_action_and_route_with_allow_policy_and_satisfied_approval_disposition"
    )
    assert "claim_verified_success" in components["executor_boundary"]["may_not"]
    assert "translate_missing_readback_to_success" in components["verifier"]["may_not"]
    assert contract["completion"]["policy"]["adapter_receipt_can_complete_run"] is False
    assert (
        contract["completion"]["policy"]["evidence_acknowledgement_required_before_completed"]
        is True
    )


def test_runtime_preserves_constitutional_fail_closed_and_secret_boundaries():
    runtime = _load(RUNTIME_PATH)
    constitution = _load(CONSTITUTION_PATH)
    assert (
        runtime["outcomes"]["policy"]["missing_or_inconsistent_dependency_fails_closed"]
        is True
    )
    assert runtime["outcomes"]["policy"]["compensation_requires_new_governed_action"] is True
    assert "store_credentials_or_hidden_model_reasoning" in (
        runtime["components"]["evidence_output"]["may_not"]
    )
    assert constitution["security_model"]["policy"]["default_allow"] is False
    assert constitution["security_model"]["policy"]["approval_is_permission_grant"] is False
    assert constitution["runtime"]["guards"]["verification_required_before_completed"] is True
    assert constitution["runtime"]["guards"]["evidence_persisted_before_completed"] is True


def test_normative_document_covers_every_runtime_component_and_boundary():
    document = DOC_PATH.read_text(encoding="utf-8")
    for heading in (
        "### Skill definition boundary",
        "### Context resolver boundary",
        "### Capability resolver boundary",
        "### Policy and approval boundary",
        "### Executor boundary",
        "### Verifier boundary",
        "### Evidence output boundary",
        "## Completion rule and implementation boundary",
    ):
        assert heading in document
