from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from portal_watcher.mcp import (
    McpRegistryValidationError,
    build_mcp_registry,
    extract_mcp_document_facts,
    generate_mcp_registry,
    render_mcp_report,
    validate_mcp_registry,
)


ROOT = Path(__file__).resolve().parents[1]
SOURCE_FACTS = ROOT / "specs/tr-public-portal/highq-mcp/source-facts.json"
REST_REGISTRY = ROOT / "specs/tr-public-portal/capability-registry/registry.json"
MCP_REGISTRY = ROOT / "specs/tr-public-portal/highq-mcp/registry.json"
MCP_REPORT = ROOT / "specs/tr-public-portal/highq-mcp/report.md"


class HighQMcpRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source_facts = json.loads(SOURCE_FACTS.read_text(encoding="utf-8"))
        cls.rest_registry = json.loads(REST_REGISTRY.read_text(encoding="utf-8"))
        cls.registry = json.loads(MCP_REGISTRY.read_text(encoding="utf-8"))

    def test_committed_registry_rebuilds_with_explicit_no_double_counting(self) -> None:
        rebuilt = build_mcp_registry(self.source_facts, self.rest_registry)
        self.assertEqual(self.registry, rebuilt)
        self.assertEqual(MCP_REPORT.read_text(encoding="utf-8"), render_mcp_report(rebuilt))
        self.assertTrue(validate_mcp_registry(rebuilt, self.rest_registry)["valid"])
        summary = rebuilt["summary"]
        self.assertEqual(summary["documentedToolCount"], 30)
        self.assertEqual(summary["normalizedCapabilityGroupCount"], 12)
        self.assertEqual(summary["overlapGroupCount"], 9)
        self.assertEqual(summary["mcpOnlyGroupCount"], 3)
        self.assertEqual(summary["overlappedRestCapabilityCount"], 39)
        self.assertEqual(summary["restOnlyCapabilityCount"], 261)
        self.assertEqual(summary["doubleCountedCapabilityCount"], 0)

    def test_every_group_has_mcp_provenance_and_unpublished_schema_markers(self) -> None:
        for capability in self.registry["capabilities"]:
            self.assertEqual(capability["sourceType"], "MCP")
            self.assertEqual(capability["classification"]["readWrite"], "read")
            self.assertFalse(capability["inputs"]["schemaPublished"])
            self.assertFalse(capability["outputs"]["schemaPublished"])
            self.assertEqual(capability["provenance"]["accessLevel"], "SIGNED_IN_USERS")
            self.assertIsNone(capability["provenance"]["rawContentSha256"])

    def test_unknown_rest_overlap_is_rejected(self) -> None:
        invalid = copy.deepcopy(self.source_facts)
        invalid["capabilityGroups"][0]["restOperationIds"].append("inventedOperation")
        with self.assertRaisesRegex(McpRegistryValidationError, "unknown HighQ REST"):
            build_mcp_registry(invalid, self.rest_registry)

    def test_synthetic_document_extraction_hashes_without_retaining_raw_content(self) -> None:
        facts = extract_mcp_document_facts(
            {
                "overview": "Synthetic MCP has 26 read-only tools and four audit tools.",
                "authentication": "OAuth 2.0",
            }
        )
        self.assertTrue(facts["mentionsReadOnly"])
        self.assertTrue(facts["mentionsOAuth2"])
        self.assertEqual(facts["documentedCoreToolCount"], 26)
        self.assertEqual(facts["documentedAdministratorAuditToolCount"], 4)
        self.assertEqual(len(facts["normalizedTextSha256"]), 64)
        self.assertNotIn("overview", facts)

    def test_generation_is_byte_stable(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            outputs = []
            for name in ("first", "second"):
                json_path = root / f"{name}.json"
                report_path = root / f"{name}.md"
                generate_mcp_registry(
                    source_facts_path=SOURCE_FACTS,
                    rest_registry_path=REST_REGISTRY,
                    output_json=json_path,
                    output_report=report_path,
                )
                outputs.append((json_path.read_bytes(), report_path.read_bytes()))
            self.assertEqual(outputs[0], outputs[1])


if __name__ == "__main__":
    unittest.main()
