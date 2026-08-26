from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from portal_watcher.workflow import (
    EVALUATION_CATEGORIES,
    WorkflowValidationError,
    assess_watcher_impact,
    build_workflow_registry,
    evaluate_synthetic_case,
    generate_workflow_registry,
    render_workflow_report,
    validate_workflow_registry,
)


ROOT = Path(__file__).resolve().parents[1]
CAPABILITIES = ROOT / "specs/tr-public-portal/capability-registry/registry.json"
SEMANTIC_REVIEW = ROOT / "specs/tr-public-portal/semantic-review/review.json"
WORKFLOWS = ROOT / "specs/tr-public-portal/business-workflows/registry.json"
WORKFLOW_REPORT = ROOT / "specs/tr-public-portal/business-workflows/report.md"
MCP_REGISTRY = ROOT / "specs/tr-public-portal/highq-mcp/registry.json"


class WorkflowCommittedArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.capability_registry = json.loads(CAPABILITIES.read_text(encoding="utf-8"))
        cls.semantic_review = json.loads(SEMANTIC_REVIEW.read_text(encoding="utf-8"))
        cls.mcp_registry = json.loads(MCP_REGISTRY.read_text(encoding="utf-8"))
        cls.workflow_registry = json.loads(WORKFLOWS.read_text(encoding="utf-8"))

    def test_committed_registry_rebuilds_from_current_operations_and_reviews(self) -> None:
        validation = validate_workflow_registry(
            self.workflow_registry,
            self.capability_registry,
            self.semantic_review,
            mcp_registry=self.mcp_registry,
        )
        self.assertEqual(self.capability_registry["summary"]["operationCount"], 1323)
        self.assertEqual(self.semantic_review["summary"]["reviewItemCount"], 347)
        self.assertEqual(
            self.semantic_review["validation"]["explicitlyUnresolvedItems"], 19
        )
        self.assertEqual(validation["workflows_validated"], 14)
        self.assertEqual(validation["runnable_workflows_validated"], 9)
        self.assertEqual(validation["blocked_workflows_validated"], 5)
        self.assertEqual(validation["synthetic_evaluations_passed"], 98)
        self.assertEqual(
            self.workflow_registry,
            build_workflow_registry(
                self.capability_registry,
                self.semantic_review,
                mcp_registry=self.mcp_registry,
            ),
        )
        self.assertEqual(
            WORKFLOW_REPORT.read_text(encoding="utf-8"),
            render_workflow_report(self.workflow_registry),
        )

    def test_every_workflow_has_required_business_policy_fields(self) -> None:
        required = {
            "id",
            "product",
            "family",
            "business_goal",
            "required_capabilities",
            "discovery_steps",
            "user_inputs",
            "approval_boundaries",
            "execution_steps",
            "verification_steps",
            "partial_failure_behaviour",
            "forbidden_behaviours",
            "evidence",
            "workflow_maturity",
            "blockers",
            "assumptions",
        }
        for workflow in self.workflow_registry["workflows"]:
            self.assertTrue(required.issubset(workflow))
            self.assertFalse(workflow["live_execution_validated"])
            self.assertFalse(workflow["success_maturity_inferred"])
            self.assertTrue(workflow["verification_steps"])
            self.assertTrue(workflow["approval_boundaries"])
            self.assertEqual(
                workflow["required_capabilities"],
                sorted(workflow["required_capabilities"]),
            )
            for evidence in workflow["evidence"]:
                self.assertTrue(evidence["spec_key"])
                self.assertIn(evidence["source_type"], {"REST", "MCP"})
                if evidence["source_type"] == "REST":
                    self.assertTrue(evidence["reference_id"])
                else:
                    self.assertIsNone(evidence["reference_id"])
                    self.assertEqual(evidence["hash_scope"], "normalized-derived-source-facts")
                self.assertTrue(evidence["sha256"])

    def test_runnable_workflow_with_unresolved_dependency_is_hard_rejected(self) -> None:
        invalid = copy.deepcopy(self.workflow_registry)
        workflow = next(item for item in invalid["workflows"] if item["runnable"])
        unresolved = next(
            item["capabilityId"]
            for item in self.semantic_review["items"]
            if item["status"] in {"ambiguous", "needs_manual_review"}
            and workflow["product"] in item["products"]
        )
        workflow["required_capabilities"] = sorted(
            {*workflow["required_capabilities"], unresolved}
        )
        with self.assertRaisesRegex(
            WorkflowValidationError, "runnable workflow depends on unresolved capability"
        ):
            validate_workflow_registry(
                invalid,
                self.capability_registry,
                self.semantic_review,
                mcp_registry=self.mcp_registry,
            )

    def test_skipped_approval_and_missing_verification_are_rejected(self) -> None:
        skipped_approval = copy.deepcopy(self.workflow_registry)
        workflow = next(item for item in skipped_approval["workflows"] if item["runnable"])
        workflow["execution_steps"][0]["approval_boundary_id"] = None
        with self.assertRaisesRegex(WorkflowValidationError, "lacks approval boundary"):
            validate_workflow_registry(
                skipped_approval,
                self.capability_registry,
                self.semantic_review,
                mcp_registry=self.mcp_registry,
            )

        missing_verification = copy.deepcopy(self.workflow_registry)
        workflow = next(item for item in missing_verification["workflows"] if item["runnable"])
        workflow["verification_steps"] = []
        with self.assertRaisesRegex(WorkflowValidationError, "no final-state verification"):
            validate_workflow_registry(
                missing_verification,
                self.capability_registry,
                self.semantic_review,
                mcp_registry=self.mcp_registry,
            )

    def test_all_synthetic_evaluation_categories_execute_for_every_workflow(self) -> None:
        unresolved = {
            item["capabilityId"]
            for item in self.semantic_review["items"]
            if item["status"] in {"ambiguous", "needs_manual_review"}
        }
        workflows = {item["id"]: item for item in self.workflow_registry["workflows"]}
        categories_by_workflow: dict[str, set[str]] = {
            workflow_id: set() for workflow_id in workflows
        }
        for evaluation in self.workflow_registry["evaluations"]:
            workflow = workflows[evaluation["workflow_id"]]
            categories_by_workflow[workflow["id"]].add(evaluation["category"])
            self.assertEqual(
                evaluate_synthetic_case(workflow, evaluation, unresolved),
                evaluation["expected_decision"],
            )
        for categories in categories_by_workflow.values():
            self.assertEqual(categories, set(EVALUATION_CATEGORIES))

    def test_dependency_index_maps_watcher_spec_changes_to_workflows(self) -> None:
        target = next(
            item
            for item in self.workflow_registry["workflows"]
            if item["id"] == "dataflow.create_request.v1"
        )
        changed_spec = target["evidence"][0]["spec_key"]
        impact = assess_watcher_impact(
            {
                "specificationChanges": [
                    {
                        "category": "spec_hash_changed",
                        "subject": changed_spec,
                        "before": None,
                        "after": None,
                    }
                ],
                "semanticDiffs": [],
            },
            self.workflow_registry,
        )
        self.assertTrue(impact["review_required"])
        self.assertIn(
            target["id"],
            {item["workflow_id"] for item in impact["impacted_workflows"]},
        )

    def test_current_dataflow_source_removal_fails_closed(self) -> None:
        invalid_capabilities = copy.deepcopy(self.capability_registry)
        workflow = next(
            item
            for item in self.workflow_registry["workflows"]
            if item["id"] == "dataflow.create_request.v1"
        )
        removed_id = workflow["required_capabilities"][0]
        invalid_capabilities["operations"] = [
            item
            for item in invalid_capabilities["operations"]
            if item["capabilityId"] != removed_id
        ]
        with self.assertRaisesRegex(
            WorkflowValidationError,
            "source capability hash mismatch|unknown capability",
        ):
            validate_workflow_registry(
                self.workflow_registry,
                invalid_capabilities,
                self.semantic_review,
                mcp_registry=self.mcp_registry,
            )

    def test_highq_mcp_watcher_change_invalidates_highq_workflow(self) -> None:
        impact = assess_watcher_impact(
            {
                "specificationChanges": [],
                "semanticDiffs": [],
                "mcpChanges": [
                    {
                        "category": "mcp_catalog_metadata_changed",
                        "subject": "mcp-highq-highq-mcp",
                    }
                ],
            },
            self.workflow_registry,
        )
        self.assertTrue(impact["review_required"])
        self.assertIn(
            "highq.create_isheet_record.v1",
            {item["workflow_id"] for item in impact["impacted_workflows"]},
        )

    def test_generation_is_byte_stable(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            outputs = []
            for name in ("first", "second"):
                json_path = root / f"{name}.json"
                report_path = root / f"{name}.md"
                generate_workflow_registry(
                    capability_registry_path=CAPABILITIES,
                    semantic_review_path=SEMANTIC_REVIEW,
                    mcp_registry_path=MCP_REGISTRY,
                    output_json=json_path,
                    output_report=report_path,
                )
                outputs.append((json_path.read_bytes(), report_path.read_bytes()))
            self.assertEqual(outputs[0], outputs[1])


if __name__ == "__main__":
    unittest.main()
