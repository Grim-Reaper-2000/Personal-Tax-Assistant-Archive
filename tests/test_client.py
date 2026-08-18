from __future__ import annotations

import json
import unittest
from pathlib import Path

from portal_watcher.client import (
    DEFAULT_PRODUCTS,
    PublicPortalClient,
    collect_reference_ids,
    expand_reference_records,
    parse_openapi,
)


FIXTURES = Path(__file__).parent / "fixtures"


class StubSearchClient(PublicPortalClient):
    def __init__(self) -> None:
        super().__init__(retries=1, delay=0)
        self.calls = 0

    def request_json(self, url, *, method="GET", body=None, headers=None):
        self.calls += 1
        if self.calls == 1:
            return {"token": "synthetic-ephemeral-token"}
        return json.loads((FIXTURES / "catalog_search.json").read_text(encoding="utf-8"))


class ClientParsingTests(unittest.TestCase):
    def test_catalog_discovery_filters_products_and_does_not_persist_token(self) -> None:
        entries = StubSearchClient().discover_catalog(DEFAULT_PRODUCTS)
        self.assertEqual([entry["apiPageId"] for entry in entries], ["synthetic-highq", "synthetic-onesource"])
        self.assertNotIn("token", json.dumps(entries).lower())

    def test_reference_ids_are_collected_from_nested_metadata(self) -> None:
        metadata = json.loads((FIXTURES / "metadata_with_reference.json").read_text(encoding="utf-8"))
        self.assertEqual(
            collect_reference_ids(metadata["Documents"]["API Reference"]),
            ["synthetic-reference", "synthetic-reference-v2"],
        )

    def test_reference_records_preserve_multiple_versions(self) -> None:
        document = json.loads((FIXTURES / "reference_records.json").read_text(encoding="utf-8"))
        records = expand_reference_records(document)
        self.assertEqual(len(records), 2)
        self.assertEqual([parse_openapi(record["payload"])["info"]["version"] for record in records], ["1.0", "2.0"])


if __name__ == "__main__":
    unittest.main()
