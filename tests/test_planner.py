from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from portal_watcher.planner import (
    PHASE_ORDER,
    RUNTIME_STATES,
    STATE_TRANSITIONS,
    PlannerValidationError,
    assess_planner_impact,
    build_planner_registry,
    build_runtime_plan,
    explain_plan,
    generate_planner_registry,
    partial_outcome,
    render_planner_report,
    select_workflow,
    validate_planner_registry,
    validate_runtime_plan,
    validate_state_transition,
)


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / "specs/tr-public-portal/business-workflows/registry.json"
SEMANTIC_REVIEW = ROOT / "specs/tr-public-portal/semantic-review/review.json"
PLANNER = ROOT / "specs/tr-public-portal/runtime-planner/registry.json"
PLANNER_REPORT = ROOT / "specs/tr-public-portal/runtime-planner/report.md"


class RuntimePlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.workflows = json.loads(WORKFLOWS.read_text(encoding="utf-8"))
        cls.semantic_review = json.loads(SEMANTIC_REVIEW.read_text(encoding="utf-8"))
        cls.planner = json.loads(PLANNER.read_text(encoding="utf-8"))

    def build_plan(self, request: str, **kwargs: object) -> dict[str, object]:
        return build_runtime_plan(
            request,
            planner_registry=self.planner,
            workflow_registry=self.workflows,
            semantic_review=self.semantic_review,
            **kwargs,
        )

    def test_committed_registry_rebuilds_and_all_30_intent_cases_pass(self) -> None:
        validation = validate_planner_registry(
            self.planner, self.workflows, self.semantic_review
        )
        self.assertEqual(validation["intent_profiles_validated"], 14)
        self.assertEqual(validation["intent_evaluations_passed"], 30)
        self.assertEqual(validation["runtime_states_validated"], 12)
        self.assertEqual(validation["runtime_transition_edges_validated"], 34)
        self.assertEqual(validation["live_calls_made"], 0)
        self.assertEqual(
            self.planner,
            build_planner_registry(self.workflows, self.semantic_review),
        )
        self.assertEqual(
            PLANNER_REPORT.read_text(encoding="utf-8"),
            render_planner_report(self.planner),
        )

    def test_representative_prompt_selects_every_runnable_workflow(self) -> None:
        positive_cases = [
            item
            for item in self.planner["evaluations"]
            if item["category"] == "positive_runnable"
        ]
        selected = {
            self.build_plan(item["request"])["selection"]["workflow_id"]
            for item in positive_cases
        }
        runnable = {
            item["id"] for item in self.workflows["workflows"] if item["runnable"]
        }
        self.assertEqual(selected, runnable)

    def test_ambiguous_no_match_and_technical_question_do_not_execute(self) -> None:
        cases = {
            "Run a report": "ambiguous",
            "Prepare a transfer pricing analysis": "no_match",
            "Which endpoint creates a DataFlow request?": "informational",
        }
        for request, expected in cases.items():
            plan = self.build_plan(request)
            self.assertEqual(plan["selection"]["decision"], expected)
            self.assertEqual(plan["state"], "blocked")
            self.assertFalse(plan["execution_enabled"])
            self.assertEqual(plan["phases"], [])

    def test_otp_and_tax_provision_mean_classic_while_new_product_sync_is_disabled(self) -> None:
        for request in ("Run the OTP report", "Run the Tax Provision report"):
            plan = self.build_plan(request)
            self.assertEqual(
                plan["selection"]["workflow_id"],
                "tax_provision_classic.run_report.v1",
            )
        disabled = self.build_plan("Trigger the Tax Provision Datalake sync")
        self.assertEqual(disabled["selection"]["decision"], "no_match")
        self.assertEqual(disabled["state"], "blocked")
        self.assertFalse(disabled["execution_enabled"])
        self.assertFalse(
            any(
                item["id"].startswith("tax_provision.")
                for item in self.workflows["workflows"]
            )
        )

    def test_discovery_first_asks_only_for_missing_business_inputs(self) -> None:
        discovering = self.build_plan(
            "Create a DataFlow request",
            known_context={"request_properties": "synthetic properties"},
        )
        resolution = discovering["context_resolution"]
        self.assertEqual(discovering["state"], "discovering")
        self.assertTrue(resolution["to_discover"])
        self.assertFalse(resolution["required_business_inputs"])
        self.assertEqual(resolution["technical_identifiers_requested"], [])
        for item in resolution["to_discover"]:
            self.assertEqual(item["resolution"], "discover_then_confirm_business_selection")
            self.assertTrue(item["capability_ids"])

        awaiting = self.build_plan(
            "Create a HighQ iSheet record",
            known_context={"isheet_selection": "synthetic permitted site and sheet"},
        )
        self.assertEqual(awaiting["state"], "awaiting_input")
        questions = awaiting["context_resolution"]["required_business_inputs"]
        self.assertEqual([item["name"] for item in questions], ["record_scope"])
        self.assertEqual(
            awaiting["context_resolution"]["technical_identifiers_requested"], []
        )
        self.assertTrue(all(item["kind"] == "business_input" for item in questions))

    def test_exact_scope_single_use_approval_is_required(self) -> None:
        context = {
            "obligation_selection": "synthetic obligation",
            "due_date_scope": "2026-09-30",
        }
        skipped = self.build_plan("Schedule a calendar due date", known_context=context)
        self.assertEqual(skipped["state"], "awaiting_approval")
        self.assertFalse(skipped["safety"]["execution_authorized"])

        wrong = self.build_plan(
            "Schedule a calendar due date",
            known_context=context,
            approval_grants={
                "approve-due-date-create": {
                    "scope": {**context, "obligation_selection": "other obligation"}
                }
            },
        )
        self.assertEqual(wrong["state"], "awaiting_approval")
        self.assertEqual(
            wrong["approval_resolution"]["boundaries"][0]["status"],
            "invalid_scope",
        )

        approved = self.build_plan(
            "Schedule a calendar due date",
            known_context=context,
            approval_grants={"approve-due-date-create": {"scope": context}},
        )
        self.assertEqual(approved["state"], "ready_to_execute")
        self.assertTrue(approved["safety"]["execution_authorized"])
        self.assertTrue(
            approved["approval_resolution"]["boundaries"][0][
                "approval_is_single_use"
            ]
        )

    def test_runtime_phases_are_ordered_and_fully_traceable(self) -> None:
        plan = self.build_plan("Run the Corporate Tax report")
        self.assertEqual([item["id"] for item in plan["phases"]], list(PHASE_ORDER))
        for phase in plan["phases"]:
            for activity in phase["activities"]:
                self.assertTrue(activity["capability_ids"])
                self.assertEqual(
                    set(activity["capability_ids"]),
                    {item["capability_id"] for item in activity["provenance"]},
                )
        self.assertTrue(plan["phases"][4]["activities"])
        self.assertTrue(plan["phases"][5]["activities"])
        self.assertTrue(plan["verification_criteria"])
        workflow = next(
            item
            for item in self.workflows["workflows"]
            if item["id"] == plan["workflow"]["id"]
        )
        validation = validate_runtime_plan(plan, workflow, self.semantic_review)
        self.assertGreater(validation["canonical_capability_references"], 0)

        tampered = copy.deepcopy(plan)
        tampered["phases"][3]["activities"][0]["approval_boundary_id"] = None
        with self.assertRaisesRegex(PlannerValidationError, "approval boundary"):
            validate_runtime_plan(tampered, workflow, self.semantic_review)

        missing_verification = copy.deepcopy(plan)
        missing_verification["verification_criteria"] = []
        with self.assertRaisesRegex(PlannerValidationError, "verification semantics"):
            validate_runtime_plan(missing_verification, workflow, self.semantic_review)

    def test_highq_plan_exposes_mcp_first_with_rest_fallback_and_rest_write(self) -> None:
        plan = self.build_plan("Create a HighQ iSheet record")
        self.assertEqual(plan["execution_sources"]["available_source_types"], ["MCP", "REST"])
        self.assertTrue(plan["execution_sources"]["mcp_preferred_step_ids"])
        self.assertTrue(plan["execution_sources"]["rest_fallback_capability_ids"])
        for activity in plan["phases"][0]["activities"]:
            self.assertTrue(activity["primary_capability_id"].startswith("mcp-public:"))
            self.assertEqual(activity["source_preference"], "prefer_mcp_with_rest_fallback")
            self.assertTrue(
                all(item.startswith("tr-public:") for item in activity["fallback_capability_ids"])
            )
        execution = plan["phases"][3]["activities"]
        self.assertTrue(execution)
        self.assertTrue(
            all(
                capability_id.startswith("tr-public:")
                for activity in execution
                for capability_id in activity["capability_ids"]
            )
        )
        self.assertEqual(
            {item["source_type"] for item in plan["ordered_capabilities"]},
            {"MCP", "REST"},
        )

    def test_blocked_and_unresolved_workflows_cannot_be_promoted(self) -> None:
        plan = self.build_plan("Impersonate a HighQ user")
        self.assertEqual(plan["selection"]["decision"], "blocked")
        self.assertEqual(plan["state"], "blocked")
        self.assertFalse(plan["execution_enabled"])
        self.assertTrue(plan["safety"]["unresolved_capabilities"])

        tampered = copy.deepcopy(plan)
        tampered["state"] = "ready_to_execute"
        tampered["execution_enabled"] = True
        workflow = next(
            item
            for item in self.workflows["workflows"]
            if item["id"] == plan["workflow"]["id"]
        )
        with self.assertRaisesRegex(
            PlannerValidationError, "unresolved semantic capabilities"
        ):
            validate_runtime_plan(tampered, workflow, self.semantic_review)

    def test_all_transition_edges_and_invalid_pairs_are_validated(self) -> None:
        checked = 0
        for current in RUNTIME_STATES:
            for target in RUNTIME_STATES:
                if target in STATE_TRANSITIONS[current]:
                    validate_state_transition(
                        current, target, verification_passed=(target == "completed")
                    )
                    checked += 1
                else:
                    with self.assertRaises(PlannerValidationError):
                        validate_state_transition(current, target)
        self.assertEqual(checked, 34)

    def test_execution_and_completion_transition_guards_cannot_be_skipped(self) -> None:
        unapproved = self.build_plan(
            "Schedule a calendar due date",
            known_context={
                "obligation_selection": "synthetic obligation",
                "due_date_scope": "2026-09-30",
            },
        )
        with self.assertRaisesRegex(PlannerValidationError, "exact-scope approval"):
            validate_state_transition(
                "ready_to_execute", "executing", plan=unapproved
            )
        with self.assertRaisesRegex(PlannerValidationError, "verification criteria"):
            validate_state_transition("verifying", "completed", plan=unapproved)
        validate_state_transition(
            "verifying", "completed", plan=unapproved, verification_passed=True
        )

    def test_partial_failure_stops_without_invented_retry_or_idempotency(self) -> None:
        plan = self.build_plan("Run the Tax Provision Classic bridge import")
        execution_steps = plan["phases"][3]["activities"]
        result = partial_outcome(
            plan,
            completed_step_ids=[execution_steps[0]["id"]],
            failed_step_id=execution_steps[1]["id"],
            unattempted_step_ids=[plan["phases"][-1]["activities"][0]["id"]],
        )
        self.assertEqual(result["state"], "partial_failure")
        self.assertFalse(result["retry_allowed"])
        self.assertFalse(result["continue_allowed"])
        self.assertTrue(result["stop_and_report_required"])
        self.assertFalse(result["rollback_inferred"])
        self.assertFalse(result["idempotency_inferred"])
        with self.assertRaisesRegex(PlannerValidationError, "does not permit retry"):
            validate_state_transition(
                "partial_failure", "executing", plan=plan
            )

    def test_explain_output_contains_reconciliation_fields(self) -> None:
        explanation = explain_plan(self.build_plan("Create a DataFlow request"))
        required = {
            "selected_workflow",
            "why_it_matched",
            "discovered_or_known_context",
            "discovery_first_context",
            "required_business_inputs",
            "approval_scope",
            "ordered_capabilities",
            "verification_criteria",
            "blockers",
            "maturity",
            "provenance",
        }
        self.assertTrue(required.issubset(explanation))

    def test_candidate_ranker_cannot_invent_a_workflow(self) -> None:
        class InvalidRanker:
            def rank(self, request: str, candidates: object) -> list[dict[str, object]]:
                return [{"workflow_id": "invented.workflow", "score": 999}]

        with self.assertRaisesRegex(PlannerValidationError, "added, removed, or duplicated"):
            select_workflow(
                "Run a report",
                self.planner,
                self.workflows,
                ranker=InvalidRanker(),
            )

    def test_watcher_workflow_impact_invalidates_planner_assets(self) -> None:
        impact = assess_planner_impact(
            {
                "impacted_workflows": [
                    {
                        "workflow_id": "dataflow.create_request.v1",
                        "reasons": ["specification changed"],
                    }
                ]
            },
            self.planner,
        )
        self.assertTrue(impact["review_required"])
        self.assertEqual(impact["impacted_workflow_count"], 1)
        self.assertEqual(impact["impacted_intent_profile_count"], 1)
        self.assertGreaterEqual(impact["impacted_evaluation_count"], 1)

    def test_generation_and_serialized_plans_are_byte_stable(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            outputs = []
            for name in ("first", "second"):
                json_path = root / f"{name}.json"
                report_path = root / f"{name}.md"
                generate_planner_registry(
                    workflow_registry_path=WORKFLOWS,
                    semantic_review_path=SEMANTIC_REVIEW,
                    output_json=json_path,
                    output_report=report_path,
                )
                outputs.append((json_path.read_bytes(), report_path.read_bytes()))
            self.assertEqual(outputs[0], outputs[1])

        first = json.dumps(
            self.build_plan("Create a DataFlow request"),
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        ).encode()
        second = json.dumps(
            self.build_plan("Create a DataFlow request"),
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        ).encode()
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
