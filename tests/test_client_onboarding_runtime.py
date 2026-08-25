from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from portal_watcher.client_onboarding_runtime import (
    ClientOnboardingCoordinator,
    ClientOnboardingRuntimeError,
    load_client_onboarding_skill,
)


ROOT = Path(__file__).resolve().parents[1]
SCENARIO_PATH = ROOT / "tests" / "fixtures" / "acme_onboarding_demo.json"
SKILL_PATH = ROOT / "specs" / "agent-josh" / "skills" / "client_onboarding.yaml"
SKILL_REGISTRY_PATH = ROOT / "specs" / "agent-josh" / "skills" / "registry.json"
WIRING_PATH = (
    ROOT / "specs" / "agent-josh" / "runtime" / "client_onboarding_runtime.json"
)
CONSTITUTION_PATH = ROOT / "specs" / "agent-josh" / "platform_constitution.json"
RUNTIME_PATH = ROOT / "specs" / "agent-josh" / "skill_runtime_contract.json"


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _scenario():
    return _load(SCENARIO_PATH)


def _plan(**overrides):
    arguments = {
        "requesting_principal_id": "user:practitioner@example.test",
        "executing_principal_id": "service:agent-josh",
        "workspace_id": "workspace:acme-firm-engagement",
        "workspace_kind": "firm_engagement",
        "workspace_configuration_version": "acme-firm-config-v1",
        "organisation_environment_id": "org-env:synthetic-acme",
        "tenant_id": "highq-site:248",
        "instance_id": "highq-instance:synthetic-acme",
        "human_permissions": (
            "client.onboarding.plan",
            "highq:client_acceptance:write",
        ),
        "machine_permissions": (
            "highq:isheet:item:read",
            "highq:isheet:item:write",
        ),
    }
    arguments.update(overrides)
    return ClientOnboardingCoordinator().plan(_scenario(), **arguments)


def test_definition_is_machine_loadable_and_satisfies_frozen_constitution():
    document = load_client_onboarding_skill()
    skill = document["skill"]
    constitution = _load(CONSTITUTION_PATH)

    assert document == _load(SKILL_PATH)
    assert document["status"] == "enabled_controlled_runtime"
    assert set(constitution["skill_contract"]["required_fields"]) <= set(skill)
    assert skill["id"] == "client.onboarding"
    assert skill["version"] == "1.2.0"
    assert skill["supported_workspace_kinds"] == ["firm_engagement"]
    assert skill["context_scope"]["client_context_required"] is True
    assert skill["context_scope"]["workspace_configuration_required"] is True
    assert skill["context_scope"]["corporate_tax_function_supported"] is False
    assert skill["trigger_types"] == ["engagement.signed"]
    assert skill["plan_constraints"]["onesource_execution_enabled"] is False
    assert skill["retry_policy"]["automatic_execution_retry"] is False
    assert skill["approval_policy"]["approval_is_permission"] is False
    assert all(
        (SKILL_PATH.parent / reference).resolve().is_file()
        for reference in skill["rule_refs"]
    )
    registry = _load(SKILL_REGISTRY_PATH)
    assert registry["selection_policy"] == "deterministic_registered_trigger"
    by_id = {item["id"]: item for item in registry["skills"]}
    assert by_id["client.onboarding"] == {
        "id": "client.onboarding",
        "version": "1.2.0",
        "status": "enabled_controlled_runtime",
        "definition": "client_onboarding.yaml",
        "supported_workspace_kinds": ["firm_engagement"],
        "trigger_types": ["engagement.signed"],
    }
    assert by_id["onesource.client_visibility.admin"] == {
        "id": "onesource.client_visibility.admin",
        "version": "1.0.0",
        "status": "enabled_controlled_deployment_seam",
        "definition": "onesource_client_visibility_admin.yaml",
        "supported_workspace_kinds": ["firm_engagement"],
        "trigger_types": ["admin.client_visibility.requested"],
    }


def test_runtime_wiring_resolves_every_input_and_only_allows_controlled_highq():
    wiring = _load(WIRING_PATH)
    runtime_root = WIRING_PATH.parent

    assert wiring["generic_live_executor_enabled"] is False
    assert wiring["live_onesource_execution_enabled"] is False
    assert wiring["runtime_contract_version"] == _load(RUNTIME_PATH)["contract_version"]
    assert wiring["supported_workspace_kinds"] == ["firm_engagement"]
    assert all((runtime_root / value).resolve().is_file() for value in wiring["inputs"].values())
    assert (runtime_root / wiring["definition"]).resolve().is_file()
    assert set(wiring["bindings"]) == {"highq.client_acceptance.enrich"}
    binding = wiring["bindings"]["highq.client_acceptance.enrich"]
    assert binding["operations"] == [
        "getISheetItem",
        "editIsheetItem",
        "getISheetItem",
    ]
    assert binding["target"] == {
        "sheet_id": 321,
        "allowed_column_ids": [5706, 5707],
    }
    assert binding["approval"] == "exact_scope_single_use"
    assert binding["positive_readback_required"] is True
    knowledge = wiring["process_knowledge_providers"]["help_support"]
    assert knowledge["source_capability_id"] == "onesource.help_support.search"
    assert knowledge["external_retrieval_default_enabled"] is False
    assert knowledge["live_adapter_installed"] is False
    assert knowledge["normalized_documents_only"] is True
    assert knowledge["authoritative_for_executable_semantics"] is False
    assert knowledge["may_satisfy_runtime_gates"] is False
    assert knowledge["supported_products"] == ["OSR", "OCT", "DataFlow"]
    handoff = wiring["controlled_execution_handoffs"][
        "onesource.firm.client_entity.provision"
    ]
    assert handoff["global_default_enabled"] is False
    assert handoff["workspace_designation_allowlist"] == ["demo", "test"]
    assert handoff["separate_readiness_gates"] == ["platform", "application"]
    assert handoff["operations"][-3:] == [
        "oct.master_data.entities.get",
        "oct.master_data.entities.update",
        "oct.master_data.entities.get",
    ]
    visibility = wiring["controlled_execution_handoffs"][
        "onesource.firm.client_visibility.provision"
    ]
    assert visibility["global_default_enabled"] is False
    assert visibility["live_adapter_installed"] is True
    assert visibility["separate_from_api_application_permissions"] is True
    assert visibility["precondition_and_positive_readback_required"] is True
    assert visibility["operations"][-3:] == [
        "onesource.access_control.group.products.change",
        "onesource.access_control.group.permissions.list",
        "onesource.access_control.group.permissions.change",
    ]
    product_setup = wiring["controlled_execution_handoffs"][
        "onesource.firm.product_setup.provision"
    ]
    assert product_setup["global_default_enabled"] is False
    assert product_setup["live_adapter_installed"] is True
    assert product_setup["workspace_designation_allowlist"] == ["demo", "test"]
    assert product_setup["fresh_application_readback_required"] is True
    assert product_setup["read_only_preflight_capability"] == (
        "osr.reporting_entity.resolve"
    )
    assert product_setup["read_only_preflight_writes_enabled"] is False
    assert product_setup["platform_association_inference_allowed"] is False
    assert product_setup["operations"][:2] == [
        "osr.reporting_entities.search",
        "osr.reporting_entities.get",
    ]
    assert product_setup["operations"][4:6] == [
        "osr.period.categories.list",
        "osr.period.currencies.list",
    ]
    assert product_setup["operations"][-2:] == [
        "oct.datasets.create",
        "oct.datasets.get",
    ]
    reporting_setup = wiring["controlled_execution_handoffs"][
        "onesource.firm.osr.reporting_setup.provision"
    ]
    assert reporting_setup["global_default_enabled"] is False
    assert reporting_setup["workspace_designation_allowlist"] == ["demo", "test"]
    assert reporting_setup["positive_financial_period_evidence_required"] is True
    assert reporting_setup["conflicting_account_updates_allowed"] is False
    assert reporting_setup["operations"][-3:] == [
        "osr.period.accounts.list",
        "osr.period.accounts.create",
        "osr.period.accounts.list",
    ]
    trial_balance = wiring["controlled_execution_handoffs"][
        "onesource.firm.osr.trial_balance.import"
    ]
    assert trial_balance["product_priority"] == (
        "follow_on_after_flagship_onboarding"
    )
    assert trial_balance["global_default_enabled"] is False
    assert trial_balance["workspace_designation_allowlist"] == ["demo", "test"]
    assert trial_balance["idempotency_key"] == "referenceId"
    assert trial_balance["financial_values_in_evidence_allowed"] is False
    assert trial_balance["operations"][-3:] == [
        "osr.period.report_attributes.list",
        "osr.period.journals.create",
        "osr.period.journals.list",
    ]
    calendar = wiring["controlled_execution_handoffs"][
        "onesource.firm.calendar.obligation.provision"
    ]
    assert calendar["global_default_enabled"] is False
    assert calendar["live_adapter_installed"] is False
    assert calendar["exact_obligation_and_deadline_basis_required"] is True
    assert calendar["generic_calendar_event_creation_allowed"] is False
    assert calendar["operations"] == []
    datahub = wiring["controlled_execution_handoffs"][
        "onesource.firm.datahub.readiness.assess"
    ]
    assert datahub["global_default_enabled"] is False
    assert datahub["live_adapter_installed"] is False
    assert datahub["query_apis_are_provisioning"] is False
    assert datahub["provisioning_write_supported"] is False
    assert datahub["operations"][-3:] == [
        "datahub.jobs.list",
        "datahub.templates.list",
        "datahub.topics.list",
    ]
    dataflow = wiring["controlled_execution_handoffs"][
        "onesource.firm.dataflow.request.provision"
    ]
    assert dataflow["global_default_enabled"] is False
    assert dataflow["workspace_designation_allowlist"] == ["demo", "test"]
    assert dataflow["server_owned_context_derivation_required"] is True
    assert dataflow["execution_time_context_drift_check_required"] is True
    assert dataflow["idempotency_read_required"] is True
    assert dataflow["region_gate"] == "runtime_evidence_and_live_gates"
    assert dataflow["app_api_only"] is True
    assert dataflow["platform_request_create_forbidden"] is True
    assert dataflow["operations"][-3:] == [
        "dataflow.requests.list",
        "dataflow.requests.create",
        "dataflow.requests.get",
    ]


def test_acme_run_is_deterministic_pinned_and_stops_at_approval():
    first = _plan()
    second = _plan()

    assert first == second
    envelope = first["run_envelope"]
    constitution = _load(CONSTITUTION_PATH)
    assert set(constitution["runtime"]["run_envelope_required_fields"]) <= set(envelope)
    assert envelope["skill_id"] == "client.onboarding"
    assert envelope["skill_version"] == "1.2.0"
    assert envelope["workspace_id"] == "workspace:acme-firm-engagement"
    assert envelope["workspace_kind"] == "firm_engagement"
    assert envelope["workspace_configuration_version"] == "acme-firm-config-v1"
    assert envelope["state"] == "awaiting_approval"
    assert first["prepared_controlled_action"]["capability"] == (
        "highq.client_acceptance.enrich"
    )
    assert first["prepared_controlled_action"]["status"] == "awaiting_approval"
    assert first["execution_boundary"] == {
        "generic_live_executor_enabled": False,
        "live_onesource_execution_enabled": False,
        "external_write_count": 0,
        "execution_authority_issued": False,
        "controlled_binding_id": "agent-josh.highq.client-acceptance.enrich.v1",
            "controlled_onesource_handoff_id": (
                "agent-josh.onesource.firm-client-entity.provision.v1"
            ),
            "api_application_client_access_handoff_id": (
                "agent-josh.onesource.api-application-client-access.manual-checkpoint.v1"
            ),
            "api_application_client_access_live_adapter_installed": False,
            "api_application_client_access_execution_authority_issued": False,
            "api_application_client_access_status": (
                "governed_manual_platform_admin_checkpoint"
            ),
            "controlled_client_visibility_handoff_id": (
                "agent-josh.onesource.firm-client-visibility.provision.v2"
            ),
            "client_visibility_live_adapter_installed": True,
            "human_visibility_separate_from_api_application_permissions": True,
        "controlled_product_setup_handoff_id": (
            "agent-josh.onesource.firm-product-setup.provision.v1"
        ),
        "controlled_reporting_setup_handoff_id": (
            "agent-josh.onesource.firm-osr-reporting-setup.provision.v1"
        ),
        "controlled_osr_trial_balance_handoff_id": (
            "agent-josh.onesource.firm-osr-trial-balance.import.v1"
        ),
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
        "conditional_calendar_provisioning_handoff_id": (
            "agent-josh.onesource.firm-calendar-obligation.provision.v1"
        ),
        "controlled_datahub_readiness_handoff_id": (
            "agent-josh.onesource.firm-datahub-readiness.assess.v1"
        ),
        "controlled_dataflow_handoff_id": (
            "agent-josh.onesource.firm-dataflow-request.provision.v1"
        ),
        "controlled_calendar_handoff_id": (
            "agent-josh.onesource.firm-calendar-obligation.plan.v1"
        ),
        "help_support_process_knowledge_status": "provider_not_installed",
        "help_support_authoritative_for_executable_semantics": False,
        "onesource_handoff_requires_workspace_allowlist": True,
        "separate_product_readiness_gates": True,
        "approval_disposition_id": first["execution_boundary"][
            "approval_disposition_id"
        ],
    }
    assert first["completion_eligible"] is False
    assert first["experience_projection"]["context"]["client"]["legal_name"] == (
        "Acme Global Ltd"
    )
    assert first["experience_projection"]["readiness"]["ready_for_provisioning"] is True
    assert first["planning_evidence"]["execution"]["external_write_count"] == 0
    assert first["planning_evidence"]["execution"]["onesource_write_performed"] is False
    product_readiness = first["experience_projection"]["product_readiness"]
    assert product_readiness["model"]["evidence_id"] == (
        "user-observed-onesource-product-readiness-2026-08-24"
    )
    assert product_readiness["model"]["products"]["osr"][
        "product_specific_completion"
    ] == "not_observed"
    assert product_readiness["model"]["products"]["oct"][
        "completion_capability"
    ] == "oct.master_data.entities.update"
    assert product_readiness["current"]["cross_product_inference_allowed"] is False
    assert product_readiness["current"]["platform_ready"] is False
    assert product_readiness["current"]["applications_ready"] is False
    assert product_readiness["current"]["overall_ready"] is False
    assert first["planning_evidence"]["sources"]["onesource_product_readiness"][
        "kind"
    ] == "user_observed_product_flow"
    chain = first["experience_projection"]["onboarding_chain"]
    assert chain["state"] == "planning_only"
    assert [item["id"] for item in chain["phases"]] == [
        "client_foundation",
        "client_access",
        "entity_foundation",
        "product_readiness",
    ]
    assert chain["current_stage_id"] == "platform_client"
    assert chain["current_phase_id"] == "client_foundation"
    assert chain["next_operator_action"] == (
        "Approve creation of the exact Platform client."
    )
    assert chain["cross_product_readiness_inference_allowed"] is False
    assert chain["execution_authority_issued"] is False
    assert [item["id"] for item in chain["stages"]] == [
        "platform_client",
        "api_application_client_access",
        "human_client_visibility",
        "platform_entity",
        "osr_readiness",
        "osr_period",
        "osr_accounts",
        "oct_hydration",
        "oct_dataset",
        "calendar_obligations",
        "datahub_readiness",
        "dataflow_requests",
    ]
    visibility_stage = next(
        item for item in chain["stages"] if item["id"] == "human_client_visibility"
    )
    assert visibility_stage["dependencies"] == [
        "ensure-api-application-client-access"
    ]
    assert visibility_stage["readiness"]["blockers"] == []
    assert visibility_stage["controlled_handoff"]["global_default_enabled"] is False
    assert all(
        item["controlled_handoff"]["global_default_enabled"] is False
        for item in chain["stages"]
    )
    machine_access_stage = next(
        item
        for item in chain["stages"]
        if item["id"] == "api_application_client_access"
    )
    assert machine_access_stage["readiness"] == {
        "status": "awaiting_verified_dependencies",
        "requirements": [
            "verified_platform_client",
            "workspace_configured_api_application_resolved_exactly",
            "routed_and_entitled_products_resolved",
            "manual_platform_admin_checkpoint_available",
        ],
        "blockers": [],
    }
    assert machine_access_stage["controlled_handoff"]["live_adapter_installed"] is False
    assert machine_access_stage["approval"] == {
        "required": False,
        "kind": None,
        "status": "not_available_until_client_verified",
        "execution_authority_issued": False,
    }
    assert machine_access_stage["operator_guidance"]["unlocks"] == [
        "human_client_visibility"
    ]
    assert "no API-application client-assignment" in (
        machine_access_stage["operator_guidance"]["why_manual"]
    )
    assert machine_access_stage["transition"] == {
        "current_state": "awaiting_verified_dependencies",
        "allowed_progression": [
            "awaiting_verified_dependencies",
            "manual_platform_admin_step_required",
            "awaiting_verification",
            "verified",
        ],
        "downstream_blocked_until_verified": True,
    }
    osr_readiness_stage = next(
        item for item in chain["stages"] if item["id"] == "osr_readiness"
    )
    assert osr_readiness_stage["capability"] == "osr.reporting_entity.resolve"
    assert osr_readiness_stage["approval"] == {
        "required": False,
        "kind": None,
        "status": "not_required_for_read_only_resolution",
        "execution_authority_issued": False,
    }
    assert osr_readiness_stage["operator_guidance"]["blocked_seam"]["status"] == (
        "blocked_insufficient_canonical_association_semantics"
    )
    assert osr_readiness_stage["operator_guidance"]["blocked_seam"][
        "automated_activation_available"
    ] is False
    assert "code/name-only create contract is therefore not used" in (
        osr_readiness_stage["operator_guidance"]["why_manual"]
    )
    assert all(
        item["approval"] == {
            "required": True,
            "kind": "exact_scope_single_use",
            "status": "not_requested",
            "execution_authority_issued": False,
        }
        for item in chain["stages"]
        if item["id"]
        not in {
            "api_application_client_access",
            "osr_readiness",
            "datahub_readiness",
            "calendar_obligations",
        }
    )
    datahub_stage = next(
        item for item in chain["stages"] if item["id"] == "datahub_readiness"
    )
    assert datahub_stage["approval"] == {
        "required": False,
        "kind": None,
        "status": "not_required_for_read_only_resolution",
        "execution_authority_issued": False,
    }
    assert datahub_stage["operator_guidance"]["blocked_seam"]["status"] == (
        "blocked_query_and_inventory_are_not_provisioning"
    )
    calendar_stage = next(
        item for item in chain["stages"] if item["id"] == "calendar_obligations"
    )
    assert "exact_unique_calendar_global_content_obligation_match" in (
        calendar_stage["readiness"]["requirements"]
    )
    assert calendar_stage["approval"]["required"] is False
    assert all(item["verification"]["status"] == "not_started" for item in chain["stages"])
    assert all(
        item["evidence"]["status"] == "planning_evidence_only"
        for item in chain["stages"]
    )
    account_stage = next(item for item in chain["stages"] if item["id"] == "osr_accounts")
    assert account_stage["plan_action_ids"] == []
    assert account_stage["readiness"]["status"] == "awaiting_approved_input"
    assert account_stage["readiness"]["blockers"] == [
        "approved_reporting_account_specification_required"
    ]
    assert "execution_authority" in first["pending_artifact_kinds"]
    assert "adapter_receipt" in first["pending_artifact_kinds"]
    assert "verification_record" in first["pending_artifact_kinds"]


def test_emitted_artifacts_have_common_and_shape_specific_contract_fields():
    result = _plan()
    runtime = _load(RUNTIME_PATH)
    common = set(runtime["artifact_contract"]["common_required_fields"])
    shapes = runtime["artifact_contract"]["artifacts"]

    assert result["runtime_artifacts"]
    for artifact in result["runtime_artifacts"]:
        kind = artifact["kind"]
        assert kind in shapes
        assert common <= set(artifact)
        assert set(shapes[kind].get("required_fields") or []) <= set(artifact)
        assert artifact["run_id"] == result["run_envelope"]["run_id"]

    route = next(
        artifact
        for artifact in result["runtime_artifacts"]
        if artifact["kind"] == "route_decision"
    )
    constitution = _load(CONSTITUTION_PATH)
    assert set(constitution["routing"]["route_decision_required_fields"]) <= set(route)
    assert route["adapter_binding_id"] == (
        "agent-josh.highq.client-acceptance.enrich.v1"
    )
    assert route["credential_reference_id"] == "deployment-owned:highq"
    assert route["workspace_id"] == "workspace:acme-firm-engagement"
    assert route["workspace_configuration_version"] == "acme-firm-config-v1"
    assert route["workspace_product_route_id"]


def test_skill_capabilities_cover_plan_and_controlled_action_without_invention():
    result = _plan()
    declared = set(load_client_onboarding_skill()["skill"]["capability_refs"])
    planned = {
        action["capability"] for action in result["provisioning_plan"]["actions"]
    }
    planned.update(
        action["inputs"]["read_capability"]
        for action in result["provisioning_plan"]["actions"]
        if action.get("inputs", {}).get("read_capability")
    )
    planned.add(result["prepared_controlled_action"]["capability"])
    planned.add("onesource.help_support.search")

    assert planned == declared
    resolutions = [
        artifact
        for artifact in result["runtime_artifacts"]
        if artifact["kind"] == "capability_resolution"
    ]
    assert {item["business_capability_id"] for item in resolutions} == declared
    for resolution in resolutions:
        if resolution["business_capability_id"] == "highq.client_acceptance.enrich":
            assert resolution["resolution_status"] == "resolved_controlled_runner"
            assert resolution["binding_id"]
        elif resolution["business_capability_id"] == "oct.master_data.entities.get":
            assert resolution["resolution_status"] == (
                "documented_plan_only_readiness"
            )
        elif resolution["business_capability_id"] == "onesource.help_support.search":
            assert resolution["resolution_status"] == "optional_provider_not_installed"
            assert resolution["binding_id"] is None
            assert resolution["route_decision_id"] is None
        elif (
            resolution["business_capability_id"]
            == "onesource.human_client_visibility.ensure"
        ):
            assert resolution["resolution_status"] == (
                "blocked_controlled_deployment_seam_uninstalled"
            )
            assert resolution["binding_id"] is None
        elif (
            resolution["business_capability_id"]
            == "onesource.api_application.client_access.ensure"
        ):
            assert resolution["resolution_status"] == (
                "manual_platform_admin_step_required"
            )
            assert resolution["binding_id"] is None
        elif resolution["business_capability_id"] == "osr.reporting_entity.resolve":
            assert resolution["resolution_status"] == (
                "resolved_read_only_exact_resolution"
            )
            assert resolution["binding_id"] == (
                "agent-josh.onesource.firm-product-setup.provision.v1"
            )
            assert resolution["route_decision_id"] is None
        else:
            assert resolution["resolution_status"] == "blocked_plan_only"
            assert resolution["binding_id"] is None
            assert resolution["route_decision_id"] is None


def test_permission_and_approval_are_separate_and_fail_closed():
    blocked = _plan(human_permissions=(), machine_permissions=())
    assert blocked["run_envelope"]["state"] == "blocked"
    highq_policy = next(
        artifact
        for artifact in blocked["runtime_artifacts"]
        if artifact["kind"] == "policy_decision"
        and artifact["action_id"] == blocked["prepared_controlled_action"]["id"]
    )
    assert highq_policy["outcome"] == "deny"
    assert set(highq_policy["reason_codes"]) >= {
        "missing_skill_permission",
        "missing_human_permission",
        "missing_machine_permission",
    }
    assert blocked["execution_boundary"]["execution_authority_issued"] is False

    awaiting_approval = _plan()
    highq_policy = next(
        artifact
        for artifact in awaiting_approval["runtime_artifacts"]
        if artifact["kind"] == "policy_decision"
        and artifact["action_id"] == awaiting_approval["prepared_controlled_action"]["id"]
    )
    approval = next(
        artifact
        for artifact in awaiting_approval["runtime_artifacts"]
        if artifact["kind"] == "approval_disposition"
        and artifact["action_id"] == awaiting_approval["prepared_controlled_action"]["id"]
    )
    assert highq_policy["human_permission_result"] == "allow"
    assert highq_policy["machine_permission_result"] == "allow"
    assert highq_policy["outcome"] == "needs_approval"
    assert approval["status"] == "pending"
    assert approval["requirement"] == "exact_scope_single_use"


def test_failed_readiness_requests_context_and_never_promotes_the_run():
    scenario = _scenario()
    scenario["companies_house"][1]["company_name"] = "Different Company Limited"
    arguments = {
        "requesting_principal_id": "user:practitioner@example.test",
        "executing_principal_id": "service:agent-josh",
        "workspace_id": "workspace:acme-firm-engagement",
        "workspace_kind": "firm_engagement",
        "workspace_configuration_version": "acme-firm-config-v1",
        "organisation_environment_id": "org-env:synthetic-acme",
        "tenant_id": "highq-site:248",
        "instance_id": "highq-instance:synthetic-acme",
        "human_permissions": ("highq:client_acceptance:write",),
        "machine_permissions": (
            "highq:isheet:item:read",
            "highq:isheet:item:write",
        ),
    }
    result = ClientOnboardingCoordinator().plan(scenario, **arguments)

    assert result["run_envelope"]["state"] == "awaiting_input"
    assert result["provisioning_plan"]["status"] == "blocked"
    report = next(
        artifact
        for artifact in result["runtime_artifacts"]
        if artifact["kind"] == "context_resolution_report"
        and artifact["invocation"] == "execution_context"
    )
    assert report["outcome"] == "needs_context"
    assert "companies_house_identity_verified" in report["missing"]
    assert result["execution_boundary"]["execution_authority_issued"] is False


def test_unregistered_event_and_missing_server_scope_are_rejected():
    scenario = _scenario()
    scenario["event"] = deepcopy(scenario["event"])
    scenario["event"]["type"] = "document.uploaded"
    coordinator = ClientOnboardingCoordinator()
    with pytest.raises(ClientOnboardingRuntimeError, match="engagement.signed"):
        coordinator.plan(
            scenario,
            requesting_principal_id="user:test",
            executing_principal_id="service:test",
            workspace_id="workspace:test",
            workspace_kind="firm_engagement",
            workspace_configuration_version="test-config-v1",
            organisation_environment_id="org:test",
            tenant_id="tenant:test",
            instance_id="instance:test",
        )
    with pytest.raises(ClientOnboardingRuntimeError, match="server-owned"):
        coordinator.plan(
            _scenario(),
            requesting_principal_id="user:test",
            executing_principal_id="service:test",
            workspace_id="workspace:test",
            workspace_kind="firm_engagement",
            workspace_configuration_version="test-config-v1",
            organisation_environment_id="",
            tenant_id="tenant:test",
            instance_id="instance:test",
        )


def test_client_onboarding_rejects_corporate_workspace_kind():
    with pytest.raises(ClientOnboardingRuntimeError, match="not compatible"):
        _plan(workspace_kind="corporate_tax_function")
