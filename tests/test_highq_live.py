from __future__ import annotations

import json
import os
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from portal_watcher.highq_live import (
    HighQConfig,
    HighQConfigError,
    HighQReadClient,
    _redirect_verification,
    _summarize_payload,
    main,
    redact_secrets,
)


class FakeResponse:
    def __init__(self, body: bytes, *, content_type: str = "application/json") -> None:
        self.body = body
        self.status = 200
        self.headers = {"Content-Type": content_type}

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self, _limit: int) -> bytes:
        return self.body

    def getcode(self) -> int:
        return self.status

    def geturl(self) -> str:
        return "https://example.highq.test/example/api/14/sites/248"


class HighQLiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.environment = {
            "HIGHQ_BASE_URL": "https://example.highq.test/example",
            "HIGHQ_SITE_ID": "248",
            "HIGHQ_APP_ID": "125",
            "HIGHQ_APP_SECRET": "synthetic-app-secret-value",
            "HIGHQ_BEARER_TOKEN": "synthetic-bearer-token-value",
            "HIGHQ_REDIRECT_URI": "https://example.highq.test/example/dashboard.action",
        }

    def test_environment_config_is_complete_and_repr_is_secret_safe(self) -> None:
        config = HighQConfig.from_env(self.environment, require_bearer_token=True)
        self.assertEqual(config.site_id, "248")
        self.assertEqual(config.app_id, "125")
        self.assertTrue(config.safe_summary()["app_secret_configured"])
        rendered = repr(config)
        self.assertNotIn(self.environment["HIGHQ_APP_SECRET"], rendered)
        self.assertNotIn(self.environment["HIGHQ_BEARER_TOKEN"], rendered)
        self.assertNotIn("example.highq.test", rendered)

    def test_missing_environment_config_names_the_gap_without_values(self) -> None:
        with self.assertRaisesRegex(HighQConfigError, "HIGHQ_APP_ID"):
            HighQConfig.from_env(
                {"HIGHQ_BASE_URL": self.environment["HIGHQ_BASE_URL"], "HIGHQ_SITE_ID": "248"}
            )

    def test_config_rejects_non_https_base_url(self) -> None:
        environment = dict(self.environment)
        environment["HIGHQ_BASE_URL"] = "http://example.highq.test/example"
        with self.assertRaisesRegex(HighQConfigError, "HTTPS"):
            HighQConfig.from_env(environment)

    def test_check_config_cli_needs_no_credential_and_makes_no_request(self) -> None:
        environment = {
            "HIGHQ_BASE_URL": self.environment["HIGHQ_BASE_URL"],
            "HIGHQ_SITE_ID": self.environment["HIGHQ_SITE_ID"],
            "HIGHQ_APP_ID": self.environment["HIGHQ_APP_ID"],
            "HIGHQ_REDIRECT_URI": self.environment["HIGHQ_REDIRECT_URI"],
        }
        output = StringIO()
        with patch.dict(os.environ, environment, clear=True), redirect_stdout(output):
            self.assertEqual(main(["--check-config"]), 0)
        report = json.loads(output.getvalue())
        self.assertFalse(report["configuration"]["app_secret_configured"])
        self.assertFalse(report["configuration"]["bearer_token_configured"])

    def test_redaction_covers_explicit_and_named_credential_forms(self) -> None:
        secret = self.environment["HIGHQ_BEARER_TOKEN"]
        value = {
            "direct": secret,
            "header": f"Authorization: Bearer {secret}",
            "query": f"access_token={secret}&safe=yes",
            "nested": [f"app_secret={self.environment['HIGHQ_APP_SECRET']}"]
        }
        rendered = json.dumps(
            redact_secrets(value, (secret, self.environment["HIGHQ_APP_SECRET"]))
        )
        self.assertNotIn(secret, rendered)
        self.assertNotIn(self.environment["HIGHQ_APP_SECRET"], rendered)
        self.assertIn("[REDACTED]", rendered)

    def test_response_summary_keeps_schema_not_values(self) -> None:
        payload = b'{"siteid":248,"name":"private tenant value","owner":"person@example.test"}'
        summary = _summarize_payload(payload, "application/json")
        rendered = json.dumps(summary)
        self.assertEqual(summary["root_type"], "object")
        self.assertEqual(summary["fields"], ["name", "owner", "siteid"])
        self.assertNotIn("private tenant value", rendered)
        self.assertNotIn("person@example.test", rendered)

    def test_redirect_verification_compares_without_returning_registered_uri(self) -> None:
        registered = "https://example.highq.test/example/callback"
        result = _redirect_verification(
            json.dumps({"application": {"redirectUri": registered}}).encode(),
            "application/json",
            registered,
        )
        self.assertTrue(result["registered_redirect_observed"])
        self.assertTrue(result["provided_redirect_exact_match"])
        self.assertNotIn(registered, json.dumps(result))

    def test_read_client_sends_bearer_but_does_not_return_it(self) -> None:
        captured = {}

        def opener(request, *, timeout):
            captured["authorization"] = request.get_header("Authorization")
            captured["method"] = request.method
            captured["timeout"] = timeout
            return FakeResponse(b'{"id":248,"name":"private site"}')

        config = HighQConfig.from_env(self.environment, require_bearer_token=True)
        result = HighQReadClient(config, opener=opener).run_rest_reads("14")[0]
        self.assertEqual(captured["authorization"], "Bearer synthetic-bearer-token-value")
        self.assertEqual(captured["method"], "GET")
        self.assertTrue(result["live_smoke_tested"])
        rendered = json.dumps(result)
        self.assertNotIn(self.environment["HIGHQ_BEARER_TOKEN"], rendered)
        self.assertNotIn("private site", rendered)

    def test_committed_evidence_separates_contract_and_live_maturity(self) -> None:
        root = Path(__file__).resolve().parents[1]
        path = root / "specs/tr-public-portal/live-validation/highq-read-smoke.json"
        evidence = json.loads(path.read_text(encoding="utf-8"))
        successful = {
            item["operationId"]
            for item in evidence["capabilities"]
            if item["liveSmokeTested"]
        }
        self.assertEqual(
            successful,
            {"getSite", "getISheets_1", "getFolders", "getAllSiteUsers"},
        )
        for item in evidence["capabilities"]:
            self.assertTrue(item["contractTested"])
            self.assertEqual(item["classification"], "read")
            self.assertEqual(item["method"], "GET")
        self.assertFalse(evidence["maturityModel"]["writeCapabilityMaturityUpdated"])
        self.assertFalse(evidence["privacy"]["credentialsPersisted"])
        self.assertFalse(evidence["privacy"]["rawResponseBodiesPersisted"])
        rendered = path.read_text(encoding="utf-8").lower()
        self.assertNotIn("authorization:", rendered)
        self.assertNotIn("highq_base_url", rendered)
        self.assertNotIn("globalfirm.highq", rendered)


if __name__ == "__main__":
    unittest.main()
