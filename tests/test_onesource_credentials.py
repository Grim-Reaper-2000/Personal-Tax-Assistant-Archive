from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from portal_watcher.configuration import SecretReference
from portal_watcher.onesource_credentials import (
    OneSourceCredentialStore,
    OneSourceDpapiSecretStore,
    StoredOneSourceCredentials,
    migrate_legacy_runtime_config,
    resolve_gxj_environment,
)


class OneSourceCredentialStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.credentials = StoredOneSourceCredentials(
            tenant_id="gxj",
            client_id="synthetic-client-id",
            client_secret="synthetic-client-secret",
            region="EMEA",
            tenant_code="GXJ",
        )

    @staticmethod
    def _store(path: Path, tenant_id: str = "gxj") -> OneSourceCredentialStore:
        return OneSourceCredentialStore(
            tenant_id,
            path,
            protect=lambda value: b"protected:" + value[::-1],
            unprotect=lambda value: value.removeprefix(b"protected:")[::-1],
        )

    def test_store_round_trip_contains_no_plaintext_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gxj.dpapi.json"
            store = self._store(path)
            store.save(self.credentials)
            rendered = path.read_text(encoding="utf-8")
            self.assertNotIn(self.credentials.client_id, rendered)
            self.assertNotIn(self.credentials.client_secret, rendered)
            loaded = store.load()
            self.assertEqual(loaded.client_id, self.credentials.client_id)
            self.assertEqual(loaded.client_secret, self.credentials.client_secret)
            self.assertNotIn(self.credentials.client_secret, repr(loaded))

    def test_existing_runtime_registration_migrates_without_mutating_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "tenants.json"
            original = json.dumps(
                {
                    "onesource_tenants": [
                        {
                            "id": "gxj",
                            "client_id": "legacy-client-id",
                            "client_secret": "legacy-client-secret",
                            "region": "emea",
                        }
                    ]
                },
                indent=2,
            )
            source.write_text(original, encoding="utf-8")
            store = self._store(root / "gxj.dpapi.json")
            migrated = migrate_legacy_runtime_config(
                source_path=source,
                store=store,
                environ={},
            )
            self.assertEqual(migrated.client_id, "legacy-client-id")
            self.assertEqual(migrated.region, "EMEA")
            self.assertEqual(source.read_text(encoding="utf-8"), original)

    def test_migration_never_mixes_an_environment_secret_with_legacy_client_id(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "tenants.json"
            source.write_text(
                json.dumps(
                    {
                        "onesource_tenants": [
                            {
                                "id": "gxj",
                                "client_id": "paired-client-id",
                                "client_secret": "paired-client-secret",
                                "region": "emea",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            store = self._store(root / "gxj.dpapi.json")
            migrated = migrate_legacy_runtime_config(
                source_path=source,
                store=store,
                environ={"PTA_GXJ_CLIENT_SECRET": "unpaired-environment-secret"},
            )
            self.assertEqual(migrated.client_id, "paired-client-id")
            self.assertEqual(migrated.client_secret, "paired-client-secret")

    def test_environment_and_secret_reference_resolve_from_encrypted_store(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = self._store(Path(directory) / "gxj.dpapi.json")
            store.save(self.credentials)
            environment = resolve_gxj_environment({}, store=store)
            self.assertEqual(environment["PTA_GXJ_CLIENT_ID"], self.credentials.client_id)
            self.assertEqual(environment["PTA_GXJ_CLIENT_SECRET"], self.credentials.client_secret)
            secret_store = OneSourceDpapiSecretStore(store)
            reference = SecretReference("credential_store", "agent-josh/onesource/gxj")
            self.assertEqual(secret_store.resolve(reference), self.credentials.client_secret)
            self.assertIsNone(secret_store.resolve(SecretReference("env", "PTA_GXJ_CLIENT_SECRET")))

            partial_environment = resolve_gxj_environment(
                {"PTA_GXJ_CLIENT_SECRET": "unpaired-environment-secret"},
                store=store,
            )
            self.assertEqual(partial_environment["PTA_GXJ_CLIENT_ID"], self.credentials.client_id)
            self.assertEqual(
                partial_environment["PTA_GXJ_CLIENT_SECRET"],
                self.credentials.client_secret,
            )

    def test_tenant_stores_are_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            gxj_store = self._store(root / "gxj.dpapi.json", "gxj")
            gfn_store = self._store(root / "gfn.dpapi.json", "gfn")
            gxj_store.save(self.credentials)
            gfn_credentials = StoredOneSourceCredentials(
                tenant_id="gfn",
                client_id="gfn-client-id",
                client_secret="gfn-client-secret",
                region="EMEA",
            )
            gfn_store.save(gfn_credentials)

            self.assertEqual(gxj_store.load().tenant_id, "gxj")
            self.assertEqual(gfn_store.load().tenant_id, "gfn")
            self.assertEqual(
                OneSourceDpapiSecretStore(gfn_store).resolve(
                    SecretReference("credential_store", "agent-josh/onesource/gfn")
                ),
                gfn_credentials.client_secret,
            )
            self.assertIsNone(
                OneSourceDpapiSecretStore(gfn_store).resolve(
                    SecretReference("credential_store", "agent-josh/onesource/gxj")
                )
            )

    def test_selected_tenant_migrates_from_multi_tenant_runtime_config(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "tenants.json"
            original = json.dumps(
                {
                    "onesource_tenants": [
                        {
                            "id": "gxj",
                            "client_id": "gxj-client-id",
                            "client_secret": "gxj-client-secret",
                            "region": "emea",
                        },
                        {
                            "id": "6y9",
                            "client_id": "6y9-client-id",
                            "client_secret": "6y9-client-secret",
                            "region": "amer",
                        },
                    ]
                },
                indent=2,
            )
            source.write_text(original, encoding="utf-8")
            store = self._store(root / "6y9.dpapi.json", "6y9")

            migrated = migrate_legacy_runtime_config(
                tenant_id="6y9",
                source_path=source,
                store=store,
                environ={},
            )

            self.assertEqual(migrated.tenant_id, "6y9")
            self.assertEqual(migrated.client_id, "6y9-client-id")
            self.assertEqual(migrated.region, "AMER")
            self.assertEqual(source.read_text(encoding="utf-8"), original)

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI test")
    def test_windows_dpapi_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = OneSourceCredentialStore("gxj", Path(directory) / "gxj.dpapi.json")
            store.save(self.credentials)
            loaded = store.load()
            self.assertEqual(loaded.client_id, self.credentials.client_id)
            self.assertEqual(loaded.client_secret, self.credentials.client_secret)


if __name__ == "__main__":
    unittest.main()
