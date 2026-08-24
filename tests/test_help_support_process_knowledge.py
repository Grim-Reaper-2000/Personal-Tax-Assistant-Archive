from __future__ import annotations

import json
from pathlib import Path

from portal_watcher.client_onboarding_runtime import ClientOnboardingCoordinator
from portal_watcher.help_support_process_knowledge import (
    HelpSupportDocument,
    HelpSupportSearchPage,
    HelpSupportSearchRequest,
    HelpSupportWorkflowContextRetriever,
)


ROOT = Path(__file__).resolve().parents[1]
SCENARIO_PATH = ROOT / "tests" / "fixtures" / "acme_onboarding_demo.json"


class NormalizedProvider:
    def __init__(self) -> None:
        self.requests: list[HelpSupportSearchRequest] = []

    def search(self, request: HelpSupportSearchRequest) -> HelpSupportSearchPage:
        self.requests.append(request)
        content = {
            "OSR": """# Configure statutory reporting
## Prerequisites
- Select the reporting entity.
- Complete the financial period before configuring accounts.
## Workflow
1. Open the reporting entity.
2. Add the financial period.
3. Review reporting accounts.
## Terminology
- Reporting entity: the organisation selected in Statutory Reporting.
""",
            "OCT": """# Prepare Corporate Tax
## Prerequisites
- Complete required Entity Manager fields.
## Steps
1. Select the entity.
2. Create the dataset.
## Terminology
- Dataset: the tax work area for an entity and period.
""",
            "DataFlow": """# Request information
## Prerequisites
- Confirm the request owner and due date.
## Workflow
1. Choose the client and entity.
2. Create the information request.
## Terminology
- Request owner: the user responsible for the request.
""",
        }[request.target_product]
        document = HelpSupportDocument.build(
            source_id=f"article-{request.target_product.casefold()}",
            title=f"{request.target_product} onboarding help",
            product=request.target_product,
            content=content,
            source_uri=f"https://help.example/{request.target_product.casefold()}",
            published_at="2026-08-20T00:00:00Z",
        )
        return HelpSupportSearchPage(
            provider_id="normalized-test-provider",
            retrieved_at="2026-08-24T09:00:00Z",
            documents=(document,),
            total_count=1,
        )


class RawResultProvider:
    def search(self, request: HelpSupportSearchRequest):
        return {"totalCount": 1, "results": [{"undocumented": "raw"}]}


def _scenario():
    return json.loads(SCENARIO_PATH.read_text(encoding="utf-8"))


def _runtime_plan(provider=None):
    return ClientOnboardingCoordinator(provider).plan(
        _scenario(),
        requesting_principal_id="user:practitioner@example.test",
        executing_principal_id="service:agent-josh",
        workspace_id="workspace:acme-firm-engagement",
        workspace_kind="firm_engagement",
        workspace_configuration_version="acme-firm-config-v1",
        organisation_environment_id="org-env:synthetic-acme",
        tenant_id="highq-site:248",
        instance_id="highq-instance:synthetic-acme",
        human_permissions=(
            "client.onboarding.plan",
            "highq:client_acceptance:write",
        ),
        machine_permissions=(
            "highq:isheet:item:read",
            "highq:isheet:item:write",
        ),
    )


def test_extracts_exact_workflow_context_with_claim_level_provenance():
    provider = NormalizedProvider()
    intelligence = HelpSupportWorkflowContextRetriever(provider).retrieve(
        observed_at="2026-08-24T09:00:00Z"
    )

    assert intelligence["status"] == "available"
    assert [request.target_product for request in provider.requests] == [
        "OSR",
        "OCT",
        "DataFlow",
    ]
    assert all(request.api_product_filter is None for request in provider.requests)
    assert all(request.maximum_documents == 10 for request in provider.requests)
    osr = intelligence["products"]["osr"]
    assert [item["text"] for item in osr["workflow_steps"]] == [
        "Open the reporting entity.",
        "Add the financial period.",
        "Review reporting accounts.",
    ]
    assert osr["prerequisites"][1]["text"] == (
        "Complete the financial period before configuring accounts."
    )
    evidence_id = osr["sources"][0]["evidence_id"]
    assert osr["workflow_steps"][0]["source_evidence_ids"] == [evidence_id]
    assert "content" not in osr["sources"][0]
    assert "source_uri" not in osr["sources"][0]
    assert intelligence["execution_boundary"] == {
        "authoritative_for_executable_semantics": False,
        "may_create_or_change_capabilities": False,
        "may_override_api_contracts": False,
        "may_satisfy_route_permission_readiness_or_approval": False,
        "execution_authority_issued": False,
    }


def test_raw_opaque_results_are_rejected_without_blocking_the_onboarding_plan():
    intelligence = HelpSupportWorkflowContextRetriever(RawResultProvider()).retrieve(
        observed_at="2026-08-24T09:00:00Z"
    )

    assert intelligence["status"] == "retrieval_failed"
    assert all(
        item["status"] == "retrieval_failed"
        for item in intelligence["products"].values()
    )
    assert intelligence["source_evidence_ids"] == []
    assert intelligence["execution_boundary"]["execution_authority_issued"] is False

    runtime = _runtime_plan(RawResultProvider())
    assert runtime["run_envelope"]["state"] == "awaiting_approval"
    assert runtime["experience_projection"]["process_knowledge"]["status"] == (
        "retrieval_failed"
    )
    resolution = next(
        item
        for item in runtime["runtime_artifacts"]
        if item["kind"] == "capability_resolution"
        and item["business_capability_id"] == "onesource.help_support.search"
    )
    assert resolution["resolution_status"] == "normalized_provider_retrieval_failed"
    assert resolution["source_evidence_ids"] == []


def test_onboarding_surfaces_process_intelligence_without_changing_execution_semantics():
    baseline = _runtime_plan()
    enriched = _runtime_plan(NormalizedProvider())

    assert enriched["provisioning_plan"] == baseline["provisioning_plan"]
    baseline_actions = next(
        item
        for item in baseline["runtime_artifacts"]
        if item["kind"] == "capability_plan"
    )["ordered_actions"]
    enriched_actions = next(
        item
        for item in enriched["runtime_artifacts"]
        if item["kind"] == "capability_plan"
    )["ordered_actions"]
    assert enriched_actions == baseline_actions
    assert next(
        item
        for item in enriched_actions
        if item["business_capability_id"] == "onesource.help_support.search"
    )["execution_mode"] == "optional_read_only_process_knowledge"

    intelligence = enriched["experience_projection"]["process_knowledge"]
    assert intelligence["status"] == "available"
    stages = enriched["experience_projection"]["onboarding_chain"]["stages"]
    platform = next(item for item in stages if item["id"] == "platform_entity")
    osr = next(item for item in stages if item["id"] == "osr_period")
    dataflow = next(item for item in stages if item["id"] == "dataflow_requests")
    assert platform["process_knowledge"]["status"] == "not_supported_initially"
    assert platform["process_knowledge"]["source_evidence_ids"] == []
    assert not (
        set(platform["evidence"]["source_evidence_ids"])
        & set(intelligence["source_evidence_ids"])
    )
    assert osr["process_knowledge"]["status"] == "context_extracted"
    assert osr["process_knowledge"]["authoritative_for_executable_semantics"] is False
    assert osr["process_knowledge"]["source_evidence_ids"]
    assert dataflow["process_knowledge"]["workflow_steps"][1]["text"] == (
        "Create the information request."
    )

    for base_stage, enriched_stage in zip(
        baseline["experience_projection"]["onboarding_chain"]["stages"],
        stages,
        strict=True,
    ):
        assert enriched_stage["capability"] == base_stage["capability"]
        assert enriched_stage["readiness"] == base_stage["readiness"]
        assert enriched_stage["approval"] == base_stage["approval"]
        assert enriched_stage["verification"] == base_stage["verification"]
    assert enriched["execution_boundary"]["execution_authority_issued"] is False
    assert enriched["execution_boundary"][
        "help_support_authoritative_for_executable_semantics"
    ] is False
    source = enriched["planning_evidence"]["sources"]["onesource_help_support"]
    assert source["status"] == "available"
    assert source["source_evidence_ids"]
    assert source["source_records"] == intelligence["sources"]
    assert all("content" not in item for item in source["source_records"])
    assert source["authoritative_for_executable_semantics"] is False

    resolution = next(
        item
        for item in enriched["runtime_artifacts"]
        if item["kind"] == "capability_resolution"
        and item["business_capability_id"] == "onesource.help_support.search"
    )
    assert resolution["resolution_status"] == "resolved_normalized_read_only_provider"
    assert resolution["route_decision_id"] is None
