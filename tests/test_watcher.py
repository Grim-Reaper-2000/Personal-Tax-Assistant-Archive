from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from portal_watcher.semantic import build_signature
from portal_watcher.watcher import compare_snapshots, ingest_extraction, render_markdown, run_watch


FIXTURES = Path(__file__).parent / "fixtures"


class FakePortalClient:
    delay = 0

    def get_metadata(self, api_page_id):
        if api_page_id == "income-tax-return-live":
            return json.loads((FIXTURES / "metadata_with_reference.json").read_text(encoding="utf-8"))
        return {"Documents": {"API Reference": []}}

    def get_reference(self, reference_id):
        return json.loads((FIXTURES / "reference_records.json").read_text(encoding="utf-8"))

    def pause(self):
        return None


class WatcherTests(unittest.TestCase):
    def test_ingestion_verifies_hash_and_emits_raw_free_baseline(self) -> None:
        spec = (FIXTURES / "openapi_before.json").read_bytes()
        digest = hashlib.sha256(spec).hexdigest()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            raw_file = source / "specs" / "synthetic.json"
            raw_file.parent.mkdir(parents=True)
            raw_file.write_bytes(spec)
            (source / "README.md").write_text("synthetic public extraction\n", encoding="utf-8")
            (source / "manifest.csv").write_text("apiPageId\nsynthetic\n", encoding="utf-8")
            (source / "manifest.json").write_text(
                json.dumps(
                    {
                        "summary": {"generatedAt": "2026-08-18T00:00:00Z"},
                        "entries": [
                            {
                                "apiPageId": "synthetic",
                                "product": "ONESOURCE Income Tax",
                                "catalogTitle": "Synthetic",
                                "referenceId": "reference",
                                "retrievalStatus": "retrieved",
                                "file": "specs/synthetic.json",
                                "sha256": digest,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            baseline = root / "baseline"
            provenance = ingest_extraction(source, baseline)
            self.assertEqual(provenance["verifiedSpecificationCount"], 1)
            self.assertFalse(provenance["rawSpecificationsCommitted"])
            self.assertEqual(
                {path.name for path in baseline.iterdir()},
                {"archive-provenance.json", "manifest.json", "semantic-signatures.json"},
            )

    def test_detects_catalog_reference_availability_and_semantic_changes(self) -> None:
        before_spec = json.loads((FIXTURES / "openapi_before.json").read_text(encoding="utf-8"))
        after_spec = json.loads((FIXTURES / "openapi_after.json").read_text(encoding="utf-8"))
        key = "a|r1|ordinal-1|1.0|Synthetic Returns API"
        family = "a|r1|ordinal-1"
        old = {
            "entries": [
                {
                    "apiPageId": "a",
                    "referenceIds": ["r1"],
                    "retrievalStatus": "retrieved",
                    "specifications": [
                        {"specKey": key, "specFamilyKey": family, "sha256": "old"}
                    ],
                },
                {
                    "apiPageId": "income-tax-return-live",
                    "referenceIds": ["r2"],
                    "retrievalStatus": "not-retrieved",
                    "reason": "HTTP 401",
                    "specifications": [],
                },
                {"apiPageId": "removed", "referenceIds": [], "retrievalStatus": "no-public-spec", "specifications": []},
            ]
        }
        current = {
            "generatedAt": "2026-08-18T12:00:00Z",
            "entries": [
                {
                    "apiPageId": "a",
                    "referenceIds": ["r1", "new-reference"],
                    "retrievalStatus": "retrieved",
                    "specifications": [
                        {"specKey": key, "specFamilyKey": family, "sha256": "new"}
                    ],
                },
                {
                    "apiPageId": "income-tax-return-live",
                    "referenceIds": ["r2"],
                    "retrievalStatus": "retrieved",
                    "specifications": [],
                },
                {"apiPageId": "added", "referenceIds": [], "retrievalStatus": "no-public-spec", "specifications": []},
            ],
        }
        report = compare_snapshots(
            old,
            current,
            {key: build_signature(before_spec)},
            {key: build_signature(after_spec)},
        )
        categories = {event["category"] for event in report["catalogChanges"]}
        self.assertTrue(
            {
                "catalog_entry_added",
                "catalog_entry_removed",
                "api_reference_exposed",
                "previously_unavailable_now_public",
            }.issubset(categories)
        )
        self.assertTrue(report["meaningfulChanges"])
        self.assertGreater(report["summary"]["likelyBreakingChangeCount"], 0)
        self.assertIn("likely breaking", render_markdown(report))

    def test_live_run_preserves_multiple_versions_under_ignored_state(self) -> None:
        baseline = {"schemaVersion": 1, "entries": []}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            baseline_dir = root / "baseline"
            baseline_dir.mkdir()
            (baseline_dir / "manifest.json").write_text(json.dumps(baseline), encoding="utf-8")
            (baseline_dir / "semantic-signatures.json").write_text("{}", encoding="utf-8")
            discovered = [{
                "apiPageId": "income-tax-return-live",
                "catalogTitle": "Income Tax Return Live",
                "products": ["ONESOURCE Income Tax"],
                "apiPageUrl": "https://example.test/catalog",
                "metadataUrl": "https://example.test/metadata",
            }]
            report = run_watch(
                baseline_dir=baseline_dir,
                state_dir=root / "state",
                report_dir=root / "report",
                client=FakePortalClient(),
                discovered_catalog=discovered,
            )
            archived = list((root / "state" / "specs").rglob("*.json"))
            self.assertEqual(len(archived), 4)
            self.assertTrue(report["meaningfulChanges"])
            manifest = json.loads((root / "state" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["entries"][0]["specifications"]), 4)


if __name__ == "__main__":
    unittest.main()
