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

    def get_mcp_metadata(self, source_id):
        return {
            "overview": "Synthetic MCP has 26 read-only core tools and four audit tools.",
            "authentication": "OAuth 2.0",
        }


class FakeCurrentPortalClient(FakePortalClient):
    def get_metadata(self, api_page_id):
        return {
            "pages": {
                "Resources": {
                    "API Reference": [
                        {"Type": "link", "Content": "synthetic-api-slug"}
                    ]
                }
            }
        }

    def get_catalog_reference(self, api_slug):
        assert api_slug == "synthetic-api-slug"
        return json.loads(
            (FIXTURES / "reference_records.json").read_text(encoding="utf-8")
        )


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

    def test_live_run_retrieves_current_catalog_embedded_reference(self) -> None:
        baseline = {"schemaVersion": 1, "entries": []}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            baseline_dir = root / "baseline"
            baseline_dir.mkdir()
            (baseline_dir / "manifest.json").write_text(
                json.dumps(baseline), encoding="utf-8"
            )
            (baseline_dir / "semantic-signatures.json").write_text(
                "{}", encoding="utf-8"
            )
            discovered = [
                {
                    "apiPageId": "synthetic-api",
                    "catalogTitle": "Synthetic current API",
                    "products": ["ONESOURCE Administration"],
                    "apiPageUrl": "https://example.test/catalog",
                    "metadataUrl": "https://example.test/metadata",
                }
            ]
            run_watch(
                baseline_dir=baseline_dir,
                state_dir=root / "state",
                report_dir=root / "report",
                client=FakeCurrentPortalClient(),
                discovered_catalog=discovered,
            )
            manifest = json.loads(
                (root / "state" / "manifest.json").read_text(encoding="utf-8")
            )
            entry = manifest["entries"][0]
            self.assertEqual(entry["referenceIds"], ["synthetic-api-slug"])
            self.assertEqual(entry["retrievalStatus"], "retrieved")
            self.assertEqual(len(entry["specifications"]), 2)
            self.assertTrue(
                all(
                    spec["referenceTransport"] == "catalog_embedded"
                    for spec in entry["specifications"]
                )
            )
            self.assertTrue(
                all(
                    spec["specificationSourceUrl"].endswith(
                        "/strapi/synthetic-api-slug/api-reference"
                    )
                    for spec in entry["specifications"]
                )
            )

    def test_mcp_source_is_hashed_extracted_and_archived_only_in_ignored_state(self) -> None:
        baseline = {"schemaVersion": 1, "entries": [], "mcpSources": []}
        discovered_mcp = [
            {
                "sourceId": "synthetic-highq-mcp",
                "sourceType": "MCP",
                "title": "Synthetic HighQ MCP",
                "products": ["HighQ"],
                "description": "Synthetic public description",
                "capabilities": ["Data access"],
                "pageUrl": "https://developers.example.test/pages/mcps/synthetic-highq-mcp",
                "contentUrl": "https://api.example.test/public/mcp/synthetic-highq-mcp",
                "accessLevel": "PUBLIC",
                "searchPermanentId": "synthetic-permanent-id",
                "searchTransactionId": "1",
                "searchIndexedAtEpochMs": 1,
                "searchPublishedAtEpochMs": 1,
            }
        ]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            baseline_dir = root / "baseline"
            baseline_dir.mkdir()
            (baseline_dir / "manifest.json").write_text(json.dumps(baseline), encoding="utf-8")
            (baseline_dir / "semantic-signatures.json").write_text("{}", encoding="utf-8")
            report = run_watch(
                baseline_dir=baseline_dir,
                state_dir=root / "state",
                report_dir=root / "report",
                client=FakePortalClient(),
                discovered_catalog=[],
                discovered_mcp_catalog=discovered_mcp,
            )
            manifest = json.loads((root / "state" / "manifest.json").read_text(encoding="utf-8"))
            source = manifest["mcpSources"][0]
            self.assertEqual(source["retrievalStatus"], "retrieved")
            self.assertEqual(len(source["contentSha256"]), 64)
            self.assertTrue(source["extractedFacts"]["mentionsReadOnly"])
            self.assertEqual(len(list((root / "state" / "mcp").rglob("*.json"))), 1)
            self.assertEqual(report["summary"]["mcpChangeCount"], 1)

    def test_mcp_catalog_metadata_change_is_meaningful_when_content_is_access_restricted(self) -> None:
        old_source = {
            "sourceId": "highq-mcp",
            "retrievalStatus": "catalog-metadata-only",
            "catalogFingerprint": "old",
            "contentSha256": None,
        }
        new_source = {**old_source, "catalogFingerprint": "new"}
        report = compare_snapshots(
            {"entries": [], "mcpSources": [old_source]},
            {"entries": [], "mcpSources": [new_source]},
            {},
            {},
        )
        self.assertTrue(report["meaningfulChanges"])
        self.assertEqual(report["mcpChanges"][0]["category"], "mcp_catalog_metadata_changed")

    def test_mcp_http_status_transition_is_meaningful(self) -> None:
        old_source = {
            "sourceId": "highq-mcp",
            "retrievalStatus": "catalog-metadata-only",
            "httpStatus": 401,
            "catalogFingerprint": "same",
            "contentSha256": None,
        }
        new_source = {**old_source, "httpStatus": 404}
        report = compare_snapshots(
            {"entries": [], "mcpSources": [old_source]},
            {"entries": [], "mcpSources": [new_source]},
            {},
            {},
        )
        self.assertTrue(report["meaningfulChanges"])
        self.assertEqual(report["mcpChanges"][0]["category"], "mcp_http_status_changed")

    def test_mcp_search_reindex_metadata_is_provenance_not_a_meaningful_change(self) -> None:
        discovered_mcp = [
            {
                "sourceId": "synthetic-highq-mcp",
                "sourceType": "MCP",
                "title": "Synthetic HighQ MCP",
                "products": ["HighQ"],
                "description": "Synthetic public description",
                "capabilities": ["Data access"],
                "pageUrl": "https://developers.example.test/pages/mcps/synthetic-highq-mcp",
                "contentUrl": "https://api.example.test/public/mcp/synthetic-highq-mcp",
                "accessLevel": "PUBLIC",
                "searchPermanentId": "synthetic-permanent-id",
                "searchTransactionId": "1",
                "searchIndexedAtEpochMs": 1,
                "searchPublishedAtEpochMs": 1,
            }
        ]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            baseline_dir = root / "baseline"
            baseline_dir.mkdir()
            (baseline_dir / "manifest.json").write_text(
                json.dumps({"schemaVersion": 1, "entries": [], "mcpSources": []}),
                encoding="utf-8",
            )
            (baseline_dir / "semantic-signatures.json").write_text("{}", encoding="utf-8")
            run_watch(
                baseline_dir=baseline_dir,
                state_dir=root / "state",
                report_dir=root / "first-report",
                client=FakePortalClient(),
                discovered_catalog=[],
                discovered_mcp_catalog=discovered_mcp,
            )
            reindexed = [
                {
                    **discovered_mcp[0],
                    "searchTransactionId": "2",
                    "searchIndexedAtEpochMs": 2,
                    "searchPublishedAtEpochMs": 2,
                }
            ]
            report = run_watch(
                baseline_dir=baseline_dir,
                state_dir=root / "state",
                report_dir=root / "second-report",
                client=FakePortalClient(),
                discovered_catalog=[],
                discovered_mcp_catalog=reindexed,
            )
            self.assertFalse(report["meaningfulChanges"])
            manifest = json.loads(
                (root / "state" / "manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                manifest["mcpSources"][0]["searchIndexedAtEpochMs"], 2
            )


if __name__ == "__main__":
    unittest.main()
