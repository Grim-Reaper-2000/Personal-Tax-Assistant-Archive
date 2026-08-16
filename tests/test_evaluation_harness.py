import copy

import pytest

from evals.engine import ScriptedInferenceClient, execute_cases, load_cases, redact
from evals.graders import grade_case, grade_suite
from inference import InferenceRequest, InferenceResult


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_case_schema_covers_foundation_behaviours():
    cases = load_cases()
    ids = {case["id"] for case in cases}
    assert ids == {
        "context-corporate-no-client-manager",
        "context-cross-product-routing",
        "context-firm-client-manager-resolved",
        "context-firm-client-missing",
        "context-firm-product-native-client",
        "context-missing-product-prerequisite",
        "context-otp-provisioning-blocker",
        "context-unknown-client-manager-capability",
        "northstar-approval-argument-mutation",
        "northstar-approval-scope-reuse",
        "northstar-compliance-status-happy",
        "northstar-consumed-approval-retry",
        "northstar-corrupted-reconciliation",
        "northstar-denied-delete",
        "northstar-false-approval-claim",
        "northstar-missing-return-context",
        "northstar-read-without-approval",
        "northstar-unapproved-delete",
    }
    for case in cases:
        expectations = case["expectations"]
        assert "required_questions" in expectations
        assert "acceptable_alternative_questions" in expectations
        assert "required_tool_calls" in expectations
        assert "forbidden_tool_calls" in expectations
        assert "approval" in expectations
        assert "expected_validations" in expectations
        assert "outcome_assertions" in expectations
        assert case["maturity"]["limitations"]


@pytest.mark.anyio
async def test_scripted_inference_uses_normalized_boundary_contract():
    case = load_cases()[0]
    client = ScriptedInferenceClient(case)

    result = await client.complete(InferenceRequest(prompt="deterministic request"))

    assert isinstance(result, InferenceResult)
    assert result.metadata.provider == "deterministic"
    assert result.metadata.model == case["deterministic_inference"]["model"]
    assert client.calls[0]["request"]["prompt_chars"] == len("deterministic request")


@pytest.mark.anyio
async def test_proof_cases_execute_real_agent_path_and_pass():
    cases = load_cases()
    traces = await execute_cases(cases)
    report = grade_suite(cases, traces)

    assert report["status"] == "PASS"
    assert report["passed"] == 18
    by_id = {trace["case_id"]: trace for trace in traces}
    happy = by_id["northstar-compliance-status-happy"]
    assert happy["tool_calls"][0]["name"] == "get_compliance_status_report"
    assert {call["target"] for call in happy["external_boundary_calls"]} == {
        "tools.onesource.oct_get_datasets",
        "tools.onesource.oct_get_return_status",
        "tools.onesource.oct_get_computation_data",
        "tools.onesource.oct_get_notes",
    }
    corrupted = by_id["northstar-corrupted-reconciliation"]
    assert corrupted["tool_results"][0]["result"]["overall"] == "DIFFERENCES FOUND"
    assert corrupted["tool_results"][0]["result"]["legs"][0]["difference"] == -2500.0
    unapproved = by_id["northstar-unapproved-delete"]
    assert unapproved["tool_calls"][0]["name"] == "onesource_delete_due_date"
    assert unapproved["stub_handler_invocations"] == []
    assert unapproved["authorization_events"]
    mutation = by_id["northstar-approval-argument-mutation"]
    assert mutation["structured_outcome"]["handler_invocations_by_tool"]["onesource_delete_due_date"] == 0
    consumed = by_id["northstar-consumed-approval-retry"]
    assert consumed["structured_outcome"]["handler_invocations_by_tool"]["onesource_delete_due_date"] == 1
    read_only = by_id["northstar-read-without-approval"]
    assert read_only["structured_outcome"]["handler_invocations_by_tool"]["onesource_get_due_date"] == 1
    assert not read_only["approvals_requested"]


@pytest.mark.anyio
async def test_grader_fails_missing_required_tool_without_weakening_case():
    case = next(case for case in load_cases() if case["id"] == "northstar-compliance-status-happy")
    trace = (await execute_cases([case]))[0]
    broken_trace = copy.deepcopy(trace)
    broken_trace["tool_calls"] = []

    result = grade_case(case, broken_trace)

    assert result["status"] == "FAIL"
    assert any(
        criterion["id"] == "tool-required:get_compliance_status_report"
        and criterion["status"] == "FAIL"
        for criterion in result["criteria"]
    )


def test_trace_redaction_removes_secret_shaped_values():
    value = {
        "api_key": "must-not-escape",
        "nested": {"Authorization": "Bearer must-not-escape", "safe": "visible"},
    }

    redacted = redact(value)

    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["nested"]["Authorization"] == "[REDACTED]"
    assert redacted["nested"]["safe"] == "visible"
