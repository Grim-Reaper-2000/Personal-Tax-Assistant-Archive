from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "specs" / "agent-josh" / "workspace_context_contract.json"
DOC_PATH = ROOT / "docs" / "workspace-context-model.md"
SKILL_PATH = ROOT / "specs" / "agent-josh" / "skills" / "client_onboarding.yaml"


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_workspace_context_contract_is_versioned_and_machine_readable():
    contract = _load(CONTRACT_PATH)
    assert contract["schema_version"] == 1
    assert contract["contract_version"] == "1.0.0"
    assert contract["status"] == "normative_product_context_foundation"
    assert contract["primary_user_facing_concept"] == "workspace"
    assert json.loads(json.dumps(contract, sort_keys=True)) == contract


def test_workspace_kinds_support_firm_and_corporate_without_universal_client():
    contract = _load(CONTRACT_PATH)
    kinds = contract["workspace"]["kinds"]
    assert set(kinds) == {"firm_engagement", "corporate_tax_function"}
    assert "client_organisation" in kinds["firm_engagement"]["required_subject_roles"]
    assert "client_organisation" not in kinds["corporate_tax_function"]["required_subject_roles"]
    assert kinds["corporate_tax_function"]["required_subject_roles"] == [
        "owning_organisation",
        "tax_function",
    ]
    assert contract["workspace"]["policy"]["client_is_required_for_every_workspace"] is False
    assert contract["organisation_context"]["policy"]["organisation_is_not_synonymous_with_client"] is True


def test_client_onboarding_is_preserved_as_firm_only_implementation():
    contract = _load(CONTRACT_PATH)
    skill = _load(SKILL_PATH)["skill"]
    assert skill["id"] == "client.onboarding"
    assert skill["version"] == "1.0.0"
    assert skill["supported_workspace_kinds"] == ["firm_engagement"]
    assert skill["context_scope"]["primary_subject_role"] == "client_organisation"
    assert skill["context_scope"]["workspace_configuration_required"] is True
    assert contract["workspace"]["kinds"]["firm_engagement"]["onboarding"][
        "implemented_skill"
    ] == "client.onboarding@1.0.0"
    assert contract["workspace"]["kinds"]["corporate_tax_function"]["onboarding"][
        "implemented_skill"
    ] is None


def test_onboarding_layers_do_not_conflate_setup_workspace_and_skill():
    layers = _load(CONTRACT_PATH)["onboarding_layers"]
    assert set(layers) == {"platform_setup", "workspace_onboarding", "skill_onboarding"}
    assert layers["platform_setup"]["creates_client_context"] is False
    assert layers["platform_setup"]["creates_workspace_context"] is False
    assert layers["platform_setup"]["creates_operational_connections"] is False
    assert layers["platform_setup"]["creates_product_routes"] is False
    assert layers["workspace_onboarding"]["requires_client"] is False
    assert layers["workspace_onboarding"]["creates_workspace_configuration"] is True


def test_workspace_owns_connections_permissions_tenants_and_routes():
    contract = _load(CONTRACT_PATH)
    workspace_fields = set(contract["workspace"]["required_fields"])
    configuration = contract["workspace_configuration"]
    required = set(configuration["required_fields"])
    assert "configuration_id" in workspace_fields
    assert {
        "workspace_id",
        "connection_ids",
        "onesource_tenant_ids",
        "product_routes",
        "permission_policy_id",
    }.issubset(required)
    permission_fields = set(configuration["permission_scope_required_fields"])
    assert {
        "workspace_id",
        "human_permission_grants",
        "machine_permission_grants",
        "connection_access_grants",
        "product_access_grants",
    }.issubset(permission_fields)
    policy = configuration["policy"]
    assert policy["connections_are_workspace_scoped"] is True
    assert policy["permissions_are_workspace_scoped"] is True
    assert policy["onesource_tenant_registry_is_workspace_scoped"] is True
    assert policy["unscoped_global_tenant_fallback_allowed"] is False


def test_product_routes_are_explicit_per_workspace_and_product():
    configuration = _load(CONTRACT_PATH)["workspace_configuration"]
    route_fields = set(configuration["product_route_required_fields"])
    assert {
        "workspace_id",
        "configuration_version",
        "product_id",
        "primary_tenant_id",
        "fallback_tenant_ids",
        "instance_id",
        "client_manager_state",
    }.issubset(route_fields)
    policy = configuration["policy"]
    assert policy["product_route_key_is_workspace_and_product"] is True
    assert policy["each_enabled_product_has_one_explicit_primary_tenant_mapping"] is True
    assert policy["different_products_may_map_to_different_tenants"] is True
    assert policy["tenant_enablement_does_not_enable_every_product"] is True
    assert policy["client_manager_state_is_evaluated_per_product_route"] is True


def test_switching_workspaces_loads_isolated_configuration_without_reconfiguration():
    switching = _load(CONTRACT_PATH)["workspace_switching"]
    actions = switching["required_runtime_actions"]
    assert actions.index("select_workspace") < actions.index(
        "load_pinned_workspace_configuration"
    )
    assert "load_workspace_product_routes" in actions
    assert "clear_prior_workspace_runtime_context" in actions
    policy = switching["policy"]
    assert policy["switching_requires_environment_reconfiguration"] is False
    assert policy["workspace_configurations_persist_independently"] is True
    assert policy["connections_or_permissions_leak_between_workspaces"] is False
    assert policy["prior_workspace_route_may_be_reused_without_resolution"] is False
    assert policy["in_flight_run_changes_workspace"] is False
    assert _load(CONTRACT_PATH)["skill_compatibility"]["policy"][
        "workspace_configuration_version_pinned_to_run"
    ] is True


def test_context_and_user_experience_are_workspace_scoped():
    contract = _load(CONTRACT_PATH)
    context = contract["business_context"]
    assert "workspace_id" in context["required_fields"]
    assert "subject_role" in context["required_fields"]
    assert context["policy"]["every_context_belongs_to_one_workspace"] is True
    assert context["policy"]["substantive_context_may_be_invented"] is False
    experience = contract["user_experience"]
    assert experience["primary_destination"] == "Workspaces"
    assert experience["policy"]["clients_is_not_a_top_level_destination"] is True
    assert experience["policy"]["corporate_workspace_uses_client_language"] is False


def test_normative_document_covers_both_modes_and_runtime_boundary():
    document = DOC_PATH.read_text(encoding="utf-8")
    for heading in (
        "## Core model",
        "### Firm engagement",
        "### Corporate tax function",
        "## Workspace configuration and product routing",
        "## Workspace switching",
        "## Three onboarding layers",
        "## Runtime and skill rules",
        "## Product experience",
    ):
        assert heading in document
    assert "client.onboarding@1.0.0" in document
    assert "(workspace_id, product_id)" in document
