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


class StubMcpSearchClient(PublicPortalClient):
    def __init__(self) -> None:
        super().__init__(retries=1, delay=0)
        self.calls = 0

    def request_json(self, url, *, method="GET", body=None, headers=None):
        self.calls += 1
        if self.calls == 1:
            return {"token": "synthetic-ephemeral-token"}
        return {
            "results": [
                {
                    "title": "HighQ MCP",
                    "clickUri": "https://developers-dev.thomsonreuters.com/pages/mcps/mcp-highq-highq-mcp",
                    "excerpt": "Synthetic description",
                    "raw": {
                        "tr_devx_type": "mcp",
                        "tr_devx_products": ["HighQ"],
                        "tr_devx_capabilities": ["Data access"],
                        "tr_devx_acc_level": "SIGNED_IN_USERS",
                        "permanentid": "synthetic-id",
                        "transactionid": 42,
                        "sysindexeddate": 1000,
                        "rsspublishdate": 900,
                    },
                }
            ]
        }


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

    def test_mcp_discovery_preserves_public_index_provenance_without_token(self) -> None:
        entries = StubMcpSearchClient().discover_mcp_catalog(["HighQ"])
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual(entry["sourceId"], "mcp-highq-highq-mcp")
        self.assertEqual(entry["sourceType"], "MCP")
        self.assertEqual(entry["accessLevel"], "SIGNED_IN_USERS")
        self.assertEqual(entry["searchPermanentId"], "synthetic-id")
        self.assertNotIn("token", json.dumps(entry).lower())

    def test_reference_records_preserve_multiple_versions(self) -> None:
        document = json.loads((FIXTURES / "reference_records.json").read_text(encoding="utf-8"))
        records = expand_reference_records(document)
        self.assertEqual(len(records), 2)
        self.assertEqual([parse_openapi(record["payload"])["info"]["version"] for record in records], ["1.0", "2.0"])

    def test_current_catalog_reference_uses_slug_transport(self) -> None:
        class RecordingClient(PublicPortalClient):
            def __init__(self) -> None:
                super().__init__(retries=1, delay=0)
                self.url = None

            def request_json(self, url, **kwargs):
                self.url = url
                return []

        client = RecordingClient()
        client.get_catalog_reference("synthetic-api-slug")
        self.assertEqual(
            client.url,
            "https://api.thomsonreuters.com/developer-experience/content/v1/strapi/"
            "synthetic-api-slug/api-reference",
        )


if __name__ == "__main__":
    unittest.main()
