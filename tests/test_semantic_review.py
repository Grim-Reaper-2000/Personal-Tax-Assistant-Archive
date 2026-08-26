from __future__ import annotations

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from portal_watcher.registry import build_registry
from portal_watcher.semantic_review import (
    SEMANTIC_CLASSES,
    SemanticReviewValidationError,
    build_reconciliation_template,
    build_semantic_review,
    generate_semantic_review,
    render_semantic_review_report,
    validate_semantic_review,
)
from scripts.migrate_current_dataflow_registry import build_migrated_registry


REPOSITORY = Path(__file__).parents[1]
LOCAL_STATE = REPOSITORY / ".portal-watcher" / "state"
COMMITTED_REGISTRY = REPOSITORY / "specs" / "tr-public-portal" / "capability-registry" / "registry.json"
REVIEW_DIRECTORY = REPOSITORY / "specs" / "tr-public-portal" / "semantic-review"
COMMITTED_REVIEW = REVIEW_DIRECTORY / "review.json"
COMMITTED_REPORT = REVIEW_DIRECTORY / "report.md"
COMMITTED_RECONCILIATION = (
    REPOSITORY / "handover" / "templates" / "AGENT-JOSH-SEMANTIC-RECONCILIATION.template.json"
)


def _provenance(index: int) -> dict:
    return {
        "specKey": "synthetic-spec",
        "specFamilyKey": "synthetic-family",
        "referenceId": "public-reference",
        "sourceRecordId": "public-record",
        "recordOrdinal": 1,
        "specificationSourceUrl": "https://api.example.test/public/reference",
        "referencePageUrl": "https://developers.example.test/reference",
        "sha256": hashlib.sha256(f"source-{index}".encode()).hexdigest(),
    }


def _operation(
    index: int,
    method: str,
    path: str,
    reasons: list[str],
    *,
    operation_id: str | None = None,
    summary: str | None = None,
    description: str | None = None,
    indicators: dict | None = None,
) -> dict:
    return {
        "capabilityId": f"synthetic:{index}",
        "products": ["Synthetic Product"],
        "productFamilies": ["Synthetic"],
        "api": {
            "title": "Synthetic API",
            "version": "1.0",
            "specificationFormat": "3.0.1",
            "specificationType": "OpenAPI",
        },
        "provenance": _provenance(index),
        "operationId": operation_id,
        "method": method,
        "path": path,
        "summary": summary,
        "description": description,
        "requestBody": {
            "present": method in {"POST", "PUT", "PATCH"},
            "required": False,
            "contentTypes": [],
            "schemaReferences": [],
            "schemaTypes": [],
        },
        "responses": [
            {
                "statusCode": "200",
                "description": "OK",
                "contentTypes": [],
                "schemaReferences": [],
                "schemaTypes": [],
                "schemaFormats": [],
            }
        ],
        "indicators": indicators
        or {
            "pagination": {"inferred": False, "evidence": []},
            "asyncOrJob": {"inferred": False, "evidence": []},
            "progressiveKey": {"inferred": False, "evidence": []},
            "binaryOrFileResponse": {"inferred": False, "evidence": []},
            "bulkOrBatch": {"inferred": False, "evidence": []},
        },
        "classification": {
            "readWrite": "read" if method == "GET" else "write",
            "readWriteEvidence": [f"http-method:{method}"],
            "destructive": method == "DELETE" or "delete" in path,
            "destructiveEvidence": [],
            "heuristic": True,
        },
        "review": {"needed": True, "reasons": reasons},
    }


def _synthetic_registry() -> dict:
    operations = [
        _operation(
            1,
            "POST",
            "/things/search",
            ["write HTTP method has read-like contract wording"],
            operation_id="searchThings",
            summary="Search things",
        ),
        _operation(
            2,
            "GET",
            "/admin/impersonate",
            ["read HTTP method has write-like contract wording"],
            operation_id="generateAccessToken",
        ),
        _operation(
            3,
            "POST",
            "/things/delete",
            ["non-DELETE operation has destructive contract wording"],
            operation_id="deleteThings",
            summary="Delete things",
        ),
        _operation(4, "POST", "/things", ["missing operationId"]),
        _operation(5, "GET", "/things", ["missing operationId"]),
        _operation(
            6,
            "POST",
            "/jobs/batch",
            ["missing operationId"],
            summary="Start asynchronous batch job",
            indicators={
                "pagination": {"inferred": True, "evidence": ["page-size"]},
                "asyncOrJob": {"inferred": True, "evidence": ["job"]},
                "progressiveKey": {"inferred": False, "evidence": []},
                "binaryOrFileResponse": {"inferred": False, "evidence": []},
                "bulkOrBatch": {"inferred": True, "evidence": ["batch"]},
            },
        ),
    ]
    return {
        "schemaVersion": 1,
        "derivation": {
            "manifestCanonicalSha256": "a" * 64,
            "manifestGeneratedAt": "2026-08-18T00:00:00Z",
        },
        "operations": operations,
    }


class SemanticReviewSyntheticTests(unittest.TestCase):
    def test_resolves_corrections_ambiguity_manual_and_risk_priority(self) -> None:
        registry = _synthetic_registry()
        review = build_semantic_review(registry)
        by_capability = {item["capabilityId"]: item for item in review["items"]}

        self.assertEqual(by_capability["synthetic:1"]["status"], "corrected")
        self.assertEqual(
            by_capability["synthetic:1"]["classification"]["primaryClass"], "discovery/read"
        )
        self.assertTrue(by_capability["synthetic:1"]["corrections"][0]["evidenceIds"])
        self.assertEqual(by_capability["synthetic:2"]["status"], "ambiguous")
        self.assertTrue(by_capability["synthetic:2"]["classification"]["unresolvedQuestions"])
        self.assertEqual(by_capability["synthetic:3"]["risk"]["priority"], 1)
        self.assertEqual(
            by_capability["synthetic:3"]["classification"]["primaryClass"],
            "delete/destructive",
        )
        self.assertEqual(by_capability["synthetic:4"]["status"], "needs_manual_review")
        self.assertEqual(by_capability["synthetic:5"]["status"], "confirmed")
        self.assertEqual(
            by_capability["synthetic:5"]["identity"]["identifierKind"], "internal-canonical-id"
        )
        job_classes = by_capability["synthetic:6"]["classification"]["semanticClasses"]
        self.assertTrue(
            {
                "create",
                "approval-worthy write",
                "bulk/batch",
                "async/job/progressive-key",
                "pagination",
                "verification/readback candidate",
            }.issubset(job_classes)
        )
        self.assertEqual(set(review["summary"]["semanticClassCounts"]), set(SEMANTIC_CLASSES))

    def test_validation_rejects_unsupported_correction_and_implicit_resolution(self) -> None:
        registry = _synthetic_registry()
        review = build_semantic_review(registry)
        unsupported = copy.deepcopy(review)
        corrected = next(item for item in unsupported["items"] if item["status"] == "corrected")
        corrected["corrections"][0]["evidenceIds"] = []
        with self.assertRaisesRegex(SemanticReviewValidationError, "evidence-backed"):
            validate_semantic_review(unsupported, registry)

        implicit = copy.deepcopy(review)
        ambiguous = next(item for item in implicit["items"] if item["status"] == "ambiguous")
        ambiguous["classification"]["unresolvedQuestions"] = []
        with self.assertRaisesRegex(SemanticReviewValidationError, "implicitly resolved"):
            validate_semantic_review(implicit, registry)

    def test_reconciliation_prefills_only_public_fields(self) -> None:
        review = build_semantic_review(_synthetic_registry())
        template = build_reconciliation_template(review, "b" * 64)
        self.assertFalse(template["corporateFieldsPopulated"])
        self.assertEqual(len(template["items"]), len(review["items"]))
        for item in template["items"]:
            self.assertIsNone(item["CURRENT AGENT JOSH STATUS"])
            self.assertIsNone(item["MATCH/MISSING/CONFLICT/SUPERSEDED"])
            self.assertIsNone(item["RECOMMENDED ACTION"])
            self.assertIsNone(item["TEST REQUIREMENT"])
            self.assertTrue(item["PUBLIC SOURCE"]["sha256"])

    def test_generation_is_byte_stable(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            registry_path = root / "registry.json"
            registry_path.write_text(json.dumps(_synthetic_registry()), encoding="utf-8")
            outputs = []
            for name in ("first", "second"):
                json_path = root / f"{name}.json"
                report_path = root / f"{name}.md"
                reconciliation_path = root / f"{name}-reconciliation.json"
                generate_semantic_review(
                    registry_path=registry_path,
                    output_json=json_path,
                    output_report=report_path,
                    output_reconciliation=reconciliation_path,
                )
                outputs.append(
                    (json_path.read_bytes(), report_path.read_bytes(), reconciliation_path.read_bytes())
                )
            self.assertEqual(outputs[0], outputs[1])


class SemanticReviewCommittedArtifactTests(unittest.TestCase):
    def test_committed_review_is_complete_valid_and_regenerated(self) -> None:
        registry = json.loads(COMMITTED_REGISTRY.read_text(encoding="utf-8"))
        review = json.loads(COMMITTED_REVIEW.read_text(encoding="utf-8"))
        validation = validate_semantic_review(review, registry)
        self.assertEqual(validation["flaggedOperationsCovered"], 347)
        self.assertEqual(review["summary"]["reviewItemCount"], 347)
        self.assertEqual(review, build_semantic_review(registry))
        self.assertEqual(COMMITTED_REPORT.read_text(encoding="utf-8"), render_semantic_review_report(review))

        review_bytes = COMMITTED_REVIEW.read_bytes()
        reconciliation = build_reconciliation_template(
            review, hashlib.sha256(review_bytes).hexdigest()
        )
        self.assertEqual(
            json.loads(COMMITTED_RECONCILIATION.read_text(encoding="utf-8")), reconciliation
        )
        self.assertTrue(all(not item["CURRENT AGENT JOSH STATUS"] for item in reconciliation["items"]))


@unittest.skipUnless((LOCAL_STATE / "manifest.json").is_file(), "ignored public corpus is unavailable")
class SemanticReviewLocalCorpusTests(unittest.TestCase):
    def test_current_public_corpus_reproduces_committed_semantic_review(self) -> None:
        manifest = json.loads((LOCAL_STATE / "manifest.json").read_text(encoding="utf-8"))
        registry = build_migrated_registry(build_registry(manifest, LOCAL_STATE))
        review = build_semantic_review(registry)
        self.assertEqual(registry["summary"]["operationCount"], 1323)
        self.assertEqual(review["summary"]["reviewItemCount"], 347)
        self.assertEqual(review, json.loads(COMMITTED_REVIEW.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
