from __future__ import annotations

import unittest
from urllib.parse import parse_qs, urlparse

from portal_watcher.highq_live import HighQConfig
from portal_watcher.highq_oauth import (
    HighQOAuthError,
    build_authorization_url,
    parse_token_response,
    receive_authorization_code,
)


class HighQOAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = HighQConfig.from_env(
            {
                "HIGHQ_BASE_URL": "https://example.highq.test/example",
                "HIGHQ_SITE_ID": "248",
                "HIGHQ_APP_ID": "126",
                "HIGHQ_REDIRECT_URI": "http://localhost:8000/auth/highq/callback",
            }
        )

    def test_authorization_url_contains_encoded_non_secret_registration(self) -> None:
        url = build_authorization_url(self.config)
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        self.assertEqual(parsed.path, "/example/authorize.action")
        self.assertEqual(query["response_type"], ["code"])
        self.assertEqual(query["client_id"], ["126"])
        self.assertEqual(query["redirect_uri"], [self.config.redirect_uri])
        self.assertNotIn("secret", url.lower())

    def test_json_and_xml_token_responses_are_supported(self) -> None:
        json_result = parse_token_response(
            b'{"access_token":"synthetic-access","refresh_token":"synthetic-refresh"}',
            "application/json",
        )
        xml_result = parse_token_response(
            b"<TokenResponse><access_token>synthetic-access</access_token>"
            b"<refresh_token>synthetic-refresh</refresh_token></TokenResponse>",
            "application/xml",
        )
        self.assertEqual(json_result["access_token"], "synthetic-access")
        self.assertEqual(xml_result["refresh_token"], "synthetic-refresh")

    def test_local_callback_rejects_non_loopback_redirect(self) -> None:
        with self.assertRaisesRegex(HighQOAuthError, "localhost"):
            receive_authorization_code(
                "https://example.highq.test/callback",
                "https://example.highq.test/authorize",
                browser_opener=lambda _url: None,
            )


if __name__ == "__main__":
    unittest.main()
