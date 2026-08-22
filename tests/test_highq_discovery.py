from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from portal_watcher.highq_discovery import (
    HighQDiscoveryClient,
    _parse_payload,
    render_markdown,
    run_discovery,
    write_audit,
)
from portal_watcher.highq_live import HighQConfig


class FakeResponse:
    def __init__(
        self,
        body: bytes,
        *,
        status: int = 200,
        content_type: str = "application/json",
    ) -> None:
        self.body = body
        self.status = status
        self.headers = {"Content-Type": content_type}

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self, _limit: int) -> bytes:
        return self.body

    def getcode(self) -> int:
        return self.status


class HighQDiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = HighQConfig.from_env(
            {
                "HIGHQ_BASE_URL": "https://example.highq.test/example",
                "HIGHQ_SITE_ID": "248",
                "HIGHQ_APP_ID": "126",
                "HIGHQ_BEARER_TOKEN": "synthetic-bearer-token",
            },
            require_bearer_token=True,
        )

    def test_client_can_only_issue_gets_and_keeps_token_out_of_result(self) -> None:
        captured: dict[str, str] = {}

        def opener(request, *, timeout):
            captured["method"] = request.method
            captured["authorization"] = request.get_header("Authorization")
            captured["timeout"] = str(timeout)
            return FakeResponse(b'{"site":{"id":248}}')

        response = HighQDiscoveryClient(self.config, opener=opener).get(
            "api/14/sites/248"
        )
        self.assertEqual(captured["method"], "GET")
        self.assertEqual(captured["authorization"], "Bearer synthetic-bearer-token")
        self.assertTrue(response.succeeded)
        self.assertNotIn("synthetic-bearer-token", repr(response))

    def test_discovery_normalises_definitions_columns_and_relationships(self) -> None:
        requested: list[str] = []

        def opener(request, *, timeout):
            self.assertEqual(request.method, "GET")
            self.assertEqual(timeout, 20.0)
            requested.append(request.full_url)
            url = request.full_url
            if "/sites/248" in url:
                return FakeResponse(b'{"site":{"id":248,"name":"Private Site"}}')
            if "/isheets/admin/321/columns" in url:
                return FakeResponse(
                    json.dumps(
                        {
                            "columns": {
                                "column": [
                                    {
                                        "columnid": 5703,
                                        "name": "Client name",
                                        "columntype": "SINGLE_LINE_TEXT",
                                        "sequence": "1",
                                    },
                                    {
                                        "columnid": 5732,
                                        "name": "KYC link",
                                        "columntype": "ISHEET_LOOKUP",
                                        "sequence": "2",
                                        "sourceSheetID": 322,
                                        "reusecolumnidfromisheet": 5745,
                                        "columnspecificdetail": {
                                            "sheetid": 322,
                                            "columnids": "5745,5746",
                                            "defaultvalue": "private row-like value",
                                        },
                                    },
                                ]
                            }
                        }
                    ).encode()
                )
            if "/isheets/admin/322/columns" in url:
                return FakeResponse(
                    b'{"columns":{"column":[{"columnid":5745,"name":"Entity",'
                    b'"columntype":"SINGLE_LINE_TEXT"}]}}'
                )
            if "/isheets/admin" in url:
                return FakeResponse(
                    b'{"isheets":{"isheet":[{"id":321,"title":"CAR",'
                    b'"type":"normal","allowlookup":"true"},{"id":322,'
                    b'"title":"KYC","type":"normal"}]}}'
                )
            if "/isheets?" in url:
                return FakeResponse(
                    b'{"isheets":{"isheet":[{"id":321,"name":"CAR",'
                    b'"type":"normal"},{"id":322,"name":"KYC","type":"normal"}]}}'
                )
            self.fail(f"unexpected URL: {url}")

        audit = run_discovery(
            self.config,
            opener=opener,
            generated_at=datetime(2026, 8, 22, 10, 30, tzinfo=timezone.utc),
        )
        self.assertEqual(audit["generated_at"], "2026-08-22T10:30:00Z")
        self.assertEqual(audit["summary"], {
            "isheet_count": 2,
            "column_count": 3,
            "relationship_count": 2,
        })
        self.assertEqual(audit["isheets"][0]["name"], "CAR")
        self.assertTrue(audit["isheets"][0]["settings"]["allow_lookup"])
        relationship = audit["relationships"][0]
        self.assertEqual(relationship["source_isheet_id"], 321)
        self.assertEqual(relationship["target_isheet_id"], 322)
        self.assertEqual(relationship["target_isheet_name"], "KYC")
        self.assertEqual(relationship["target_column_ids"], [5745, 5746])
        rendered = json.dumps(audit)
        self.assertNotIn("synthetic-bearer-token", rendered)
        self.assertNotIn("example.highq.test", rendered)
        self.assertNotIn("Private Site", rendered)
        self.assertNotIn("private row-like value", rendered)
        self.assertTrue(all("/api/14/" in url for url in requested))

    def test_standard_column_endpoint_is_used_when_admin_columns_are_empty(self) -> None:
        requested: list[str] = []

        def opener(request, *, timeout):
            requested.append(request.full_url)
            if "/sites/248" in request.full_url:
                return FakeResponse(b'{"site":{"id":248}}')
            if "/isheets/admin/321/columns" in request.full_url:
                return FakeResponse(b'{"columns":{"column":[]}}')
            if "/isheets/321/columns" in request.full_url:
                return FakeResponse(
                    b'{"columns":[{"columnID":5703,"title":"Client",'
                    b'"type":"SINGLE_LINE_TEXT"}]}'
                )
            if "/isheets/admin" in request.full_url:
                return FakeResponse(b'{"isheets":{"isheet":[]}}')
            if "/isheets?" in request.full_url:
                return FakeResponse(b'{"isheets":{"isheet":{"id":321,"name":"CAR"}}}')
            self.fail(f"unexpected URL: {request.full_url}")

        audit = run_discovery(self.config, opener=opener)
        self.assertEqual(audit["isheets"][0]["column_source"], "standard")
        self.assertEqual(audit["summary"]["column_count"], 1)
        self.assertTrue(any("/isheets/321/columns" in url for url in requested))

    def test_xml_payload_supports_repeated_records(self) -> None:
        parsed = _parse_payload(
            b"<isheets><isheet><id>321</id><name>CAR</name></isheet>"
            b"<isheet><id>322</id><name>KYC</name></isheet></isheets>",
            "application/xml",
        )
        self.assertEqual(len(parsed["isheets"]["isheet"]), 2)

    def test_payload_sniffing_handles_mislabeled_xml(self) -> None:
        parsed = _parse_payload(
            b"<columns><column><columnID>5703</columnID></column></columns>",
            "application/json",
        )
        self.assertEqual(parsed["columns"]["column"]["columnID"], "5703")

    def test_json_and_markdown_outputs_are_written(self) -> None:
        audit = {
            "generated_at": "2026-08-22T10:30:00Z",
            "source": {"site_id": 248, "api_version": "14", "admin_metadata_available": False},
            "summary": {"isheet_count": 1, "column_count": 0, "relationship_count": 0},
            "isheets": [{"id": 321, "name": "CAR", "type": "normal", "columns": [], "column_source": "standard"}],
            "relationships": [],
            "diagnostics": [{"endpoint_class": "site_definition", "http_method": "GET", "http_status": 200, "payload_status": "parsed", "item_count": 1}],
        }
        with tempfile.TemporaryDirectory() as directory:
            json_path = Path(directory) / "nested" / "audit.json"
            report_path = Path(directory) / "nested" / "audit.md"
            write_audit(audit, json_path, report_path)
            self.assertEqual(json.loads(json_path.read_text())["summary"]["isheet_count"], 1)
            report = report_path.read_text(encoding="utf-8")
            self.assertEqual(report, render_markdown(audit))
            self.assertIn("# HighQ iSheet schema audit", report)
            self.assertIn("No cross-column relationships observed", report)


if __name__ == "__main__":
    unittest.main()
