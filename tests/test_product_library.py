from pathlib import Path

from portal_watcher.product_library import ProductLibrary


ROOT = Path(__file__).resolve().parents[1]


def test_product_library_projects_canonical_registries_without_readiness_claims():
    result = ProductLibrary(ROOT).projection(favorite_skill_ids=("client.onboarding",))

    assert result["contract"] == "agent_josh_product_library_v1"
    assert result["tools"]["summary"]["operationCount"] == 1323
    assert result["tools"]["summary"]["surfacedToolCount"] == 1323
    assert result["tools"]["summary"]["runnableCount"] == 0
    assert len(result["tools"]["products"]) == 14
    assert len(result["tools"]["items"]) == 1323
    assert result["workflows"]["summary"]["workflowCount"] == 14
    assert len(result["workflows"]["items"]) == 14
    assert len(result["workflows"]["candidates"]) == 21
    assert all(
        item["status"] == "candidate_evidenced_not_registered"
        and item["runnable"] is False
        and item["liveExecutionValidated"] is False
        and item["evidenceOperationCount"] > 0
        for item in result["workflows"]["candidates"]
    )
    assert len(result["skills"]["items"]) == 2
    assert result["skills"]["items"][0]["favorite"] is True
    assert all(item["available"] is False for item in result["work"]["sources"])
    assert result["sources"]["tools"]["authority"] == "repository_registry"
    assert result["sources"]["tools"]["path"] == "specs/agent-josh/tool-library/registry.json"
    oct_product = next(item for item in result["tools"]["products"] if item["product"] == "ONESOURCE Corporate Tax")
    assert oct_product["operationCount"] == oct_product["surfacedCount"] == 76
    assert oct_product["manualCount"] == 1
    oct_tools = [item for item in result["tools"]["items"] if item["product"] == "ONESOURCE Corporate Tax"]
    assert len(oct_tools) == 76
    assert all(item["canonicalOperationId"] == item["id"] for item in oct_tools)


def test_product_library_distinguishes_contract_runnable_from_live_validated():
    workflows = ProductLibrary(ROOT).projection()["workflows"]["items"]
    dataflow = next(item for item in workflows if item["id"] == "dataflow.create_request.v1")

    assert dataflow["runnable"] is True
    assert dataflow["liveExecutionValidated"] is False
    assert dataflow["maturity"] == "contract_tested_synthetic"


def test_workflow_candidates_include_cross_product_tie_out_without_promoting_it():
    result = ProductLibrary(ROOT).projection()
    candidate = next(
        item
        for item in result["workflows"]["candidates"]
        if item["id"] == "candidate.cross_product.osr_oct_period_tie_out.v1"
    )

    assert candidate["products"] == [
        "OSR / Statutory Reporting",
        "OCT / Corporate Tax",
    ]
    assert candidate["runnable"] is False
    assert candidate["evidenceOperationCount"] == 3
    assert {item["operationId"] for item in candidate["evidence"]} == {
        "Get List of Accounts",
        "ChartOfAccounts_GetChartOfAccounts",
        "Reports_GetData",
    }
    assert "common key" in candidate["gap"]
