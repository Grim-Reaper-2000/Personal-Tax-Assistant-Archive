from __future__ import annotations

import json
import unittest
from pathlib import Path

from portal_watcher.semantic import build_signature, semantic_diff


FIXTURES = Path(__file__).parent / "fixtures"


class SemanticDiffTests(unittest.TestCase):
    def test_reports_required_categories_and_breaking_changes(self) -> None:
        before = json.loads((FIXTURES / "openapi_before.json").read_text(encoding="utf-8"))
        after = json.loads((FIXTURES / "openapi_after.json").read_text(encoding="utf-8"))
        result = semantic_diff(build_signature(before), build_signature(after))
        categories = {change["category"] for change in result["changes"]}
        self.assertTrue(
            {
                "path_method_changed",
                "operation_added",
                "parameter_required_changed",
                "parameter_added",
                "schema_removed",
                "schema_added",
                "schema_property_removed",
                "required_schema_property_added",
                "schema_property_type_changed",
                "enum_values_removed",
                "enum_values_added",
            }.issubset(categories)
        )
        self.assertGreater(result["breakingChangeCount"], 0)

    def test_identical_signatures_have_no_changes(self) -> None:
        spec = json.loads((FIXTURES / "openapi_before.json").read_text(encoding="utf-8"))
        signature = build_signature(spec)
        self.assertEqual(semantic_diff(signature, signature)["changeCount"], 0)


if __name__ == "__main__":
    unittest.main()
