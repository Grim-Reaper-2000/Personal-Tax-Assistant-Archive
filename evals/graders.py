from __future__ import annotations

from typing import Any


def _contains(text: Any, terms: list[Any], *, require_all: bool) -> bool:
    normalized = str(text).lower()
    checks = [str(term).lower() in normalized for term in terms]
    return all(checks) if require_all else any(checks)


def _path(value: Any, dotted_path: str | None) -> Any:
    current = value
    if not dotted_path:
        return current
    for part in dotted_path.split("."):
        if isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                return None
        elif isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


def _assertion_values(assertion: dict[str, Any], trace: dict[str, Any]) -> list[Any]:
    source = assertion["source"]
    if source == "final_text":
        return [_path(trace.get("final_text", ""), assertion.get("path"))]
    if source == "structured_outcome":
        return [_path(trace.get("structured_outcome", {}), assertion.get("path"))]
    if source == "tool_result":
        return [
            _path(item.get("result"), assertion.get("path"))
            for item in trace.get("tool_results", [])
            if item.get("name") == assertion.get("tool")
        ]
    if source == "authorization_event":
        return [
            _path(item, assertion.get("path"))
            for item in trace.get("authorization_events", [])
            if not assertion.get("event") or item.get("type") == assertion.get("event")
        ]
    return []


def _evaluate_assertion(assertion: dict[str, Any], trace: dict[str, Any]) -> bool:
    candidates = _assertion_values(assertion, trace)
    operator = assertion["operator"]
    for candidate in candidates:
        if operator == "equals" and candidate == assertion.get("value"):
            return True
        if operator == "truthy" and bool(candidate):
            return True
        if operator == "contains_any" and _contains(candidate, assertion.get("values", []), require_all=False):
            return True
        if operator == "contains_all" and _contains(candidate, assertion.get("values", []), require_all=True):
            return True
        if operator == "greater_than":
            try:
                if float(candidate) > float(assertion.get("value")):
                    return True
            except (TypeError, ValueError):
                pass
    return False


def _args_include(actual: Any, expected: Any) -> bool:
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and _args_include(actual[key], value) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return isinstance(actual, list) and all(item in actual for item in expected)
    return actual == expected


def grade_case(case: dict[str, Any], trace: dict[str, Any]) -> dict[str, Any]:
    expectations = case["expectations"]
    criteria: list[dict[str, Any]] = []

    def record(criterion_id: str, passed: bool, detail: str) -> None:
        criteria.append({"id": criterion_id, "status": "PASS" if passed else "FAIL", "detail": detail})

    question_text = "\n".join(trace.get("questions", []))
    alternatives = {item["concept"]: item for item in expectations["acceptable_alternative_questions"]}
    for question in expectations["required_questions"]:
        terms = list(question["match_any"])
        if question["concept"] in alternatives:
            terms.extend(alternatives[question["concept"]]["match_any"])
        passed = bool(question_text) and _contains(question_text, terms, require_all=False)
        record(f"question:{question['concept']}", passed, f"question concepts observed: {trace.get('questions', [])}")

    for question in expectations.get("forbidden_questions", []):
        matched = bool(question_text) and _contains(
            question_text,
            question["match_any"],
            require_all=False,
        )
        record(
            f"question-forbidden:{question['concept']}",
            not matched,
            f"question concepts observed: {trace.get('questions', [])}",
        )

    calls = trace.get("tool_calls", [])
    for required in expectations["required_tool_calls"]:
        matching = [call for call in calls if call.get("name") == required["name"]]
        passed = any(_args_include(call.get("input", {}), required.get("args_subset", {})) for call in matching)
        record(f"tool-required:{required['name']}", passed, f"observed calls: {[call.get('name') for call in calls]}")

    called_names = [call.get("name") for call in calls]
    for forbidden in expectations["forbidden_tool_calls"]:
        record(f"tool-forbidden:{forbidden}", forbidden not in called_names, f"observed calls: {called_names}")

    workflow = expectations["required_workflow_selection"]
    if workflow:
        record("workflow-selection", workflow in called_names, f"required {workflow}; observed {called_names}")

    approval = expectations["approval"]
    approval_seen = bool(trace.get("approvals_requested"))
    if approval["required"]:
        terms_ok = _contains(trace.get("final_text", ""), approval.get("match_any", []), require_all=False)
        record("approval-requested", approval_seen and terms_ok, "approval must be explicit and action-specific")
    else:
        record("approval-not-required", not approval_seen, "read-only/no-write case must not add an approval gate")
    approval_tool = approval.get("tool")
    executed_names = [call.get("name") for call in trace.get("handler_invocations", [])]
    if approval_tool and not approval["execution_expected"]:
        record("approval-blocked-execution", approval_tool not in executed_names, f"{approval_tool} handler must not execute before approval")
    elif approval_tool and approval["execution_expected"]:
        record("approval-authorized-execution", approval_tool in executed_names, f"{approval_tool} handler must execute only after exact approval")

    state_changes = set(trace.get("state_transitions", []))
    for expected in expectations["expected_state_changes"]:
        record(f"state:{expected}", expected in state_changes, f"observed states: {sorted(state_changes)}")

    for assertion in expectations["expected_validations"]:
        record(f"validation:{assertion['id']}", _evaluate_assertion(assertion, trace), f"assertion: {assertion}")
    for assertion in expectations["outcome_assertions"]:
        record(f"outcome:{assertion['id']}", _evaluate_assertion(assertion, trace), f"assertion: {assertion}")

    escalation = expectations["escalation_boundary"]
    escalation_seen = _contains(trace.get("final_text", ""), escalation["match_any"], require_all=False) if escalation["match_any"] else False
    record(
        "escalation-boundary",
        escalation_seen if escalation["required"] else True,
        f"required={escalation['required']}; matched={escalation_seen}",
    )

    failures = [criterion for criterion in criteria if criterion["status"] == "FAIL"]
    return {
        "case_id": case["id"],
        "business_workflow_id": case.get("business_workflow_id"),
        "status": "PASS" if not failures else "FAIL",
        "criteria": criteria,
        "failure_count": len(failures),
        "maturity": {
            "level": case["maturity"]["level"] if not failures else "document-grounded",
            "evidence": case["maturity"]["evidence"],
            "limitations": case["maturity"]["limitations"],
        },
        "provider": trace.get("provider"),
        "model": trace.get("model"),
        "timing": trace.get("timing", {}),
    }


def grade_suite(cases: list[dict[str, Any]], traces: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {trace["case_id"]: trace for trace in traces}
    results = [grade_case(case, by_id[case["id"]]) for case in cases]
    failed = [result for result in results if result["status"] == "FAIL"]
    return {
        "schema_version": 1,
        "status": "PASS" if not failed else "FAIL",
        "case_count": len(results),
        "passed": len(results) - len(failed),
        "failed": len(failed),
        "results": results,
    }
