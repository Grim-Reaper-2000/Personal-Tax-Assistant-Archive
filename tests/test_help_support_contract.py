from __future__ import annotations

import json
from pathlib import Path

import pytest

import portal_watcher.help_support_contract as help_support_contract
import portal_watcher.help_support_process_knowledge as process_knowledge_contract
from portal_watcher.configuration import (
    OAUTH_SCOPE_DEFINITIONS,
    PRODUCT_DEFINITIONS,
    ProductFamily,
)
from portal_watcher.help_support_contract import (
    HELP_SUPPORT_SPEC_PATH,
    HelpSupportContractError,
    load_help_support_capability_spec,
)
from portal_watcher.help_support_process_knowledge import (
    PROCESS_KNOWLEDGE_CONTRACT_PATH,
    HelpSupportProcessKnowledgeError,
    load_help_support_process_knowledge_contract,
)


ROOT = Path(__file__).resolve().parents[1]


def test_canonical_help_support_mapping_is_exact_and_read_only():
    spec = load_help_support_capability_spec()

    assert spec["status"] == "documented_read_only_mapping"
    assert spec["capability"] == {
        "id": "onesource.help_support.search",
        "business_capability": "Search ONESOURCE Help and Support information",
        "product": "ONESOURCE Administration",
        "semantic_class": "discovery/read",
        "live_adapter_implemented": False,
    }
    source = spec["canonical_source"]
    assert source["api_page_id"] == "cfbc0481-8a5c-4ac4-b157-b2e7a8f37768"
    assert source["reference_id"] == "56cfeb36-22f1-53c7-9ad3-02bf58385494"
    assert source["api_title"] == "ONESOURCE Help and Support Search API"
    assert source["api_version"] == "1.0.0"
    assert source["specification_format"] == "3.0.1"
    assert source["sha256"] == (
        "a92ad0451d6ae972580b6619740007eb81763ec17afdbcaef6c046dcbd7ba239"
    )

    operation = spec["operation"]
    assert operation["canonical_capability_id"] == (
        "tr-public:65a00e63abfae57eff88b3840d784e380cebd1d056abcd66ba1cad17a782773a"
    )
    assert operation["vendor_operation_id"] is None
    assert operation["method"] == "POST"
    assert operation["path"] == "/help-support/eap/search"
    assert operation["semantic_review_status"] == "corrected"
    assert operation["semantic_class"] == "discovery/read"
    assert operation["semantic_confidence"] == "high"
    assert set(operation["request"]["fields"]) == {
        "q",
        "product",
        "sortCriteria",
        "noOfResultsToSee",
        "noOfResultsToSkip",
    }
    assert operation["response"]["fields"]["results"][
        "item_schema_documented"
    ] is False

    assert spec["runtime_policy"] == {
        "read_only": True,
        "post_is_treated_as_search_not_mutation": True,
        "caller_selectable_route": False,
        "scope_presence_is_not_authorization": True,
        "tenant_route_entitlement_feature_and_permission_checks_required": True,
        "external_execution_enabled": False,
    }


def test_scope_mapping_is_observed_operational_evidence_not_an_openapi_claim():
    spec = load_help_support_capability_spec()
    mapping = spec["oauth_scope_mapping"]
    scope = "urn:tr:onesource:auth:api:helpsupport"

    assert mapping == {
        "scope": scope,
        "label": "Help Support",
        "capability_family": "help_support",
        "evidence_tier": "authoritative_environment_scope_inventory",
        "observed_in_tenant_inventories": ["GXJ", "6Y9", "GFN"],
        "declared_by_openapi_operation": False,
        "proves_entitlement_or_feature_readiness": False,
    }
    assert OAUTH_SCOPE_DEFINITIONS[scope].label == "Help Support"
    assert OAUTH_SCOPE_DEFINITIONS[scope].capability_family == "help_support"
    assert OAUTH_SCOPE_DEFINITIONS[scope].product_family is None
    assert any("lists no OAuth scopes" in item for item in spec["unresolved_seams"])


def test_capability_and_adapter_bindings_keep_the_unresolved_seams_visible():
    bindings = (ROOT / "specs" / "agent-josh" / "capability_bindings.yaml").read_text(
        encoding="utf-8"
    )
    adapters = (
        ROOT / "specs" / "agent-josh" / "adapters" / "adapter_contracts.yaml"
    ).read_text(encoding="utf-8")

    assert "agent-josh.onesource.help-support.search" in bindings
    assert "documented_fixed_read_only_capability" in bindings
    assert "vendor_operation_id: null" in bindings
    assert "declared_by_openapi_operation: false" in bindings
    assert "provider_contract_available_no_live_adapter" in bindings
    assert "documented user workflow guidance" in bindings
    assert "not_authoritative_for" in bindings
    assert "onesource.help_support.search" in adapters
    assert "provider_contract_available_no_live_adapter" in adapters
    assert "the vendor operationId is absent and must not be invented" in adapters
    assert "result item fields are opaque" in adapters
    assert "Help content cannot create execution authority" in adapters


def test_process_knowledge_contract_separates_workflow_and_execution_authority():
    contract = load_help_support_process_knowledge_contract()

    assert contract["status"] == "read_only_provider_contract_no_live_adapter"
    assert contract["source_capability_id"] == "onesource.help_support.search"
    assert set(contract["trust_classification"]["authoritative_for"]) == {
        "documented_user_workflow_guidance",
        "documented_user_prerequisites",
        "documented_product_terminology",
    }
    assert {
        "api_method_or_path",
        "request_or_response_schema",
        "canonical_capability_binding",
        "tenant_route_or_entitlement",
        "approval_or_execution_authority",
    } <= set(contract["trust_classification"]["not_authoritative_for"])
    assert contract["normalization_boundary"][
        "raw_search_result_items_may_enter_core_runtime"
    ] is False
    assert contract["retrieval_policy"]["external_retrieval_default_enabled"] is False
    assert contract["retrieval_policy"]["live_adapter_installed"] is False
    assert contract["reconciliation_policy"][
        "help_content_may_override_canonical_operation"
    ] is False
    products = contract["workflow_context_extraction"]["supported_products"]
    assert set(products) == {"osr", "oct", "dataflow"}
    assert all(item["api_product_filter"] is None for item in products.values())


def test_process_knowledge_contract_fails_if_help_can_override_api_contracts(
    tmp_path, monkeypatch
):
    altered = json.loads(PROCESS_KNOWLEDGE_CONTRACT_PATH.read_text(encoding="utf-8"))
    altered["reconciliation_policy"][
        "help_content_may_override_canonical_operation"
    ] = True
    path = tmp_path / "help-process-knowledge.json"
    path.write_text(json.dumps(altered), encoding="utf-8")
    monkeypatch.setattr(
        process_knowledge_contract, "PROCESS_KNOWLEDGE_CONTRACT_PATH", path
    )

    with pytest.raises(HelpSupportProcessKnowledgeError, match="authority drifted"):
        load_help_support_process_knowledge_contract()


def test_mapping_fails_closed_if_the_committed_operation_drifts(tmp_path, monkeypatch):
    altered = json.loads(HELP_SUPPORT_SPEC_PATH.read_text(encoding="utf-8"))
    altered["operation"]["path"] = "/invented/help/path"
    altered_path = tmp_path / "help-support.json"
    altered_path.write_text(json.dumps(altered), encoding="utf-8")
    monkeypatch.setattr(help_support_contract, "HELP_SUPPORT_SPEC_PATH", altered_path)

    with pytest.raises(HelpSupportContractError, match="operation mapping drifted"):
        load_help_support_capability_spec()


def test_help_mapping_does_not_relax_existing_product_or_write_boundaries():
    bindings = (ROOT / "specs" / "agent-josh" / "capability_bindings.yaml").read_text(
        encoding="utf-8"
    )
    datahub = (
        ROOT / "specs" / "agent-josh" / "adapters" / "datahub.yaml"
    ).read_text(encoding="utf-8")
    runtime = json.loads(
        (
            ROOT
            / "specs"
            / "agent-josh"
            / "runtime"
            / "client_onboarding_runtime.json"
        ).read_text(encoding="utf-8")
    )

    assert "documented_conditional_plan_only_no_live_adapter" in bindings
    assert "ExactStatutoryDeadlineBasis" in bindings
    assert "blocked_no_canonical_create_operation" in bindings
    assert "blocked_query_apis_do_not_establish_canonical_create" in datahub
    assert "datahub.onboarding.readiness.assess" in datahub
    assert "query or inventory response into a provisioning claim" in datahub
    assert all(
        handoff["global_default_enabled"] is False
        for handoff in runtime["controlled_execution_handoffs"].values()
    )
    otp = PRODUCT_DEFINITIONS[ProductFamily.TAX_PROVISION_CLASSIC]
    assert otp.label == "OTP / Tax Provision Classic"
    assert otp.otp_product is True
    assert otp.agent_josh_enabled is True
