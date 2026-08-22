from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs

from portal_watcher.highq_credentials import HighQCredentialStore
from portal_watcher.highq_live import HighQConfig


class FakeResponse:
    def __init__(self, payload: bytes, content_type: str = "application/json") -> None:
        self.payload = payload
        self.headers = {"Content-Type": content_type}

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self, _limit: int) -> bytes:
        return self.payload


class HighQCredentialStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = HighQConfig.from_env(
            {
                "HIGHQ_BASE_URL": "https://example.highq.test/example",
                "HIGHQ_SITE_ID": "248",
                "HIGHQ_APP_ID": "126",
                "HIGHQ_APP_SECRET": "synthetic-client-secret",
                "HIGHQ_REDIRECT_URI": "http://localhost:8000/auth/highq/callback",
            }
        )

    def test_store_round_trip_contains_no_plaintext_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "highq.dpapi.json"
            store = HighQCredentialStore(
                path,
                protect=lambda value: b"protected:" + value[::-1],
                unprotect=lambda value: value.removeprefix(b"protected:")[::-1],
                clock=lambda: 1_000.0,
            )
            store.save(
                self.config,
                {
                    "access_token": "synthetic-access-token",
                    "refresh_token": "synthetic-refresh-token",
                    "expires_in": "3600",
                },
            )
            rendered = path.read_text(encoding="utf-8")
            self.assertNotIn("synthetic-client-secret", rendered)
            self.assertNotIn("synthetic-access-token", rendered)
            self.assertNotIn("synthetic-refresh-token", rendered)
            loaded = store.load(self.config)
            self.assertEqual(loaded.app_secret, "synthetic-client-secret")
            self.assertEqual(loaded.access_token, "synthetic-access-token")
            self.assertEqual(loaded.refresh_token, "synthetic-refresh-token")
            self.assertEqual(loaded.expires_at, 4_600.0)

    def test_expiring_access_token_is_refreshed_and_rotated(self) -> None:
        captured: dict[str, str] = {}

        def opener(request, *, timeout):
            captured["url"] = request.full_url
            captured["timeout"] = str(timeout)
            captured["body"] = request.data.decode("utf-8")
            return FakeResponse(
                json.dumps(
                    {
                        "access_token": "new-access-token",
                        "refresh_token": "new-refresh-token",
                        "expires_in": "7200",
                    }
                ).encode("utf-8")
            )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "highq.dpapi.json"
            store = HighQCredentialStore(
                path,
                protect=lambda value: value[::-1],
                unprotect=lambda value: value[::-1],
                clock=lambda: 1_000.0,
            )
            store.save(
                self.config,
                {
                    "access_token": "old-access-token",
                    "refresh_token": "old-refresh-token",
                    "expires_in": "60",
                },
            )
            resolved = store.resolve_config(self.config, opener=opener)
            refreshed = store.load(self.config)
            form = parse_qs(captured["body"])
            self.assertEqual(resolved.bearer_token, "new-access-token")
            self.assertEqual(refreshed.refresh_token, "new-refresh-token")
            self.assertEqual(form["grant_type"], ["refresh_token"])
            self.assertEqual(form["client_id"], ["126"])
            self.assertEqual(form["client_secret"], ["synthetic-client-secret"])
            self.assertEqual(form["refresh_token"], ["old-refresh-token"])

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI test")
    def test_windows_dpapi_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "highq.dpapi.json"
            store = HighQCredentialStore(path, clock=lambda: 1_000.0)
            store.save(
                self.config,
                {
                    "access_token": "synthetic-access-token",
                    "refresh_token": "synthetic-refresh-token",
                    "expires_in": "3600",
                },
            )
            loaded = store.load(self.config)
            self.assertEqual(loaded.access_token, "synthetic-access-token")
            self.assertEqual(loaded.app_secret, "synthetic-client-secret")


if __name__ == "__main__":
    unittest.main()
