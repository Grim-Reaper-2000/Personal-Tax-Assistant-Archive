"""Windows-user-bound local credential storage for ONESOURCE machine apps."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from .configuration import SecretReference
from .windows_dpapi import WindowsDpapiError, protect as windows_protect, unprotect as windows_unprotect


STORE_SCHEMA_VERSION = 1
PROTECTION_KIND = "windows_dpapi_current_user"
DEFAULT_TENANT_ID = "gxj"
DEFAULT_TEST_SCOPE = "urn:tr:onesource:auth:api:administration.entities"


class OneSourceCredentialError(RuntimeError):
    """Raised without exposing ONESOURCE credential material."""


@dataclass(frozen=True, repr=False)
class StoredOneSourceCredentials:
    tenant_id: str
    client_id: str
    client_secret: str
    region: str
    tenant_code: str | None = None

    def __repr__(self) -> str:
        return (
            "StoredOneSourceCredentials(tenant_id=<configured>, client_id=<configured>, "
            "client_secret=<redacted>, region=<configured>, tenant_code=<configured>)"
        )

    def safe_summary(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "client_id_configured": bool(self.client_id),
            "client_secret_configured": bool(self.client_secret),
            "region": self.region,
            "tenant_code_configured": bool(self.tenant_code),
            "credential_protection": PROTECTION_KIND,
        }


class OneSourceCredentialStore:
    """Persist one ONESOURCE machine-app registration in a DPAPI envelope."""

    def __init__(
        self,
        tenant_id: str = DEFAULT_TENANT_ID,
        path: Path | None = None,
        *,
        protect: Callable[[bytes], bytes] | None = None,
        unprotect: Callable[[bytes], bytes] | None = None,
    ) -> None:
        self.tenant_id = _tenant_id(tenant_id)
        self.path = path or default_store_path(self.tenant_id)
        self._protect = protect or (
            lambda value: windows_protect(
                value,
                description=f"Agent Josh ONESOURCE {self.tenant_id.upper()}",
            )
        )
        self._unprotect = unprotect or windows_unprotect

    def save(self, credentials: StoredOneSourceCredentials) -> StoredOneSourceCredentials:
        normalized = _validate(credentials)
        if normalized.tenant_id != self.tenant_id:
            raise OneSourceCredentialError(
                "the ONESOURCE credential does not match this tenant store"
            )
        payload = {
            "schema_version": STORE_SCHEMA_VERSION,
            "tenant_id": normalized.tenant_id,
            "client_id": normalized.client_id,
            "client_secret": normalized.client_secret,
            "region": normalized.region,
            "tenant_code": normalized.tenant_code,
        }
        plaintext = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        protected = self._protect(plaintext)
        envelope = {
            "schema_version": STORE_SCHEMA_VERSION,
            "protection": PROTECTION_KIND,
            "ciphertext": base64.b64encode(protected).decode("ascii"),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=self.path.name + ".",
                suffix=".tmp",
                delete=False,
            ) as handle:
                json.dump(envelope, handle, separators=(",", ":"), sort_keys=True)
                handle.write("\n")
                temporary_path = Path(handle.name)
            os.replace(temporary_path, self.path)
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        finally:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink()
        return self.load()

    def load(self) -> StoredOneSourceCredentials:
        if not self.path.is_file():
            raise OneSourceCredentialError(
                "no encrypted ONESOURCE credential is stored; run the tenant setup command once"
            )
        try:
            envelope = json.loads(self.path.read_text(encoding="utf-8"))
            if envelope.get("schema_version") != STORE_SCHEMA_VERSION:
                raise OneSourceCredentialError("unsupported ONESOURCE credential-store version")
            if envelope.get("protection") != PROTECTION_KIND:
                raise OneSourceCredentialError("unsupported ONESOURCE credential protection")
            protected = base64.b64decode(envelope["ciphertext"], validate=True)
            payload = json.loads(self._unprotect(protected).decode("utf-8"))
        except OneSourceCredentialError:
            raise
        except (
            OSError,
            KeyError,
            ValueError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            WindowsDpapiError,
        ):
            raise OneSourceCredentialError(
                "the encrypted ONESOURCE credential store is unreadable"
            ) from None
        credentials = _validate(
            StoredOneSourceCredentials(
                tenant_id=str(payload.get("tenant_id", "")),
                client_id=str(payload.get("client_id", "")),
                client_secret=str(payload.get("client_secret", "")),
                region=str(payload.get("region", "")),
                tenant_code=str(payload.get("tenant_code", "")).strip() or None,
            )
        )
        if credentials.tenant_id != self.tenant_id:
            raise OneSourceCredentialError(
                "the encrypted ONESOURCE credential belongs to a different tenant"
            )
        return credentials


class OneSourceDpapiSecretStore:
    """Resolve ``credential_store`` references for the scoped OAuth provider."""

    def __init__(self, store: OneSourceCredentialStore | None = None) -> None:
        self.store = store

    def resolve(self, reference: SecretReference) -> str | None:
        if reference.kind != "credential_store":
            return None
        prefix = "agent-josh/onesource/"
        if not reference.name.startswith(prefix):
            return None
        tenant_id = reference.name[len(prefix) :].strip().lower()
        try:
            store = self.store or OneSourceCredentialStore(tenant_id)
            if store.tenant_id != tenant_id:
                return None
            return store.load().client_secret
        except OneSourceCredentialError:
            return None


def default_store_path(tenant_id: str = DEFAULT_TENANT_ID) -> Path:
    normalized = _tenant_id(tenant_id)
    variable = f"PTA_ONESOURCE_{normalized.upper()}_CREDENTIAL_STORE"
    configured = os.environ.get(variable, "").strip()
    if normalized == DEFAULT_TENANT_ID and not configured:
        configured = os.environ.get("PTA_GXJ_CREDENTIAL_STORE", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    return (
        Path(__file__).resolve().parents[2]
        / ".pta"
        / f"onesource-{normalized}.dpapi.json"
    )


def default_legacy_runtime_path() -> Path:
    configured = os.environ.get("AGENT_JOSH_CONFIG_DIR", "").strip()
    if configured:
        return Path(configured).expanduser().resolve() / "tenants.json"
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if not local_app_data:
        raise OneSourceCredentialError("LOCALAPPDATA is unavailable")
    return Path(local_app_data) / "AgentJosh" / "tenants.json"


def migrate_legacy_runtime_config(
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    source_path: Path | None = None,
    store: OneSourceCredentialStore | None = None,
    environ: Mapping[str, str] | None = None,
) -> StoredOneSourceCredentials:
    """Copy one registration into DPAPI without changing the legacy file."""

    normalized_tenant_id = _tenant_id(tenant_id)
    path = source_path or default_legacy_runtime_path()
    try:
        document = json.loads(path.read_text(encoding="utf-8-sig"))
        tenants = document.get("onesource_tenants") or []
        tenant = next(
            item
            for item in tenants
            if str(item.get("id", "")).lower() == normalized_tenant_id
        )
    except (OSError, ValueError, StopIteration, json.JSONDecodeError):
        raise OneSourceCredentialError(
            "the existing Agent Josh runtime configuration has no usable selected tenant"
        ) from None
    values = os.environ if environ is None else environ
    prefix = f"PTA_{normalized_tenant_id.upper()}"
    environment_client_id = str(values.get(prefix + "_CLIENT_ID") or "").strip()
    environment_client_secret = str(values.get(prefix + "_CLIENT_SECRET") or "").strip()
    if environment_client_id and environment_client_secret:
        client_id = environment_client_id
        client_secret = environment_client_secret
    else:
        client_id = str(tenant.get("client_id") or "")
        client_secret = str(tenant.get("client_secret") or "")
    credentials = StoredOneSourceCredentials(
        tenant_id=normalized_tenant_id,
        client_id=client_id,
        client_secret=client_secret,
        region=str(values.get(prefix + "_REGION") or tenant.get("region") or "EMEA"),
        tenant_code=str(values.get(prefix + "_TENANT_CODE") or tenant.get("tenant_code") or "").strip()
        or None,
    )
    return (store or OneSourceCredentialStore(normalized_tenant_id)).save(credentials)


def resolve_gxj_environment(
    environ: Mapping[str, str],
    *,
    store: OneSourceCredentialStore | None = None,
) -> dict[str, str]:
    """Fill missing GXJ runtime values from the encrypted local registration."""

    result = dict(environ)
    required = ("PTA_GXJ_CLIENT_ID", "PTA_GXJ_CLIENT_SECRET")
    if all(str(result.get(name, "")).strip() for name in required):
        return result
    stored = (store or OneSourceCredentialStore(DEFAULT_TENANT_ID)).load()
    # Client ID and secret are an indivisible registration pair. If either
    # environment value is absent, replace both from the same encrypted record.
    result["PTA_GXJ_CLIENT_ID"] = stored.client_id
    result["PTA_GXJ_CLIENT_SECRET"] = stored.client_secret
    if not str(result.get("PTA_GXJ_REGION", "")).strip():
        result["PTA_GXJ_REGION"] = stored.region
    if stored.tenant_code:
        result.setdefault("PTA_GXJ_TENANT_CODE", stored.tenant_code)
    return result


def _validate(credentials: StoredOneSourceCredentials) -> StoredOneSourceCredentials:
    tenant_id = _tenant_id(credentials.tenant_id)
    client_id = credentials.client_id.strip()
    client_secret = credentials.client_secret.strip()
    region = credentials.region.strip().upper()
    if not client_id or len(client_id.encode("utf-8")) > 8_192:
        raise OneSourceCredentialError("ONESOURCE client ID is missing or invalid")
    if not client_secret or len(client_secret.encode("utf-8")) > 8_192:
        raise OneSourceCredentialError("ONESOURCE client secret is missing or invalid")
    if region not in {"EMEA", "AMER", "APAC"}:
        raise OneSourceCredentialError("ONESOURCE region must be EMEA, AMER, or APAC")
    return StoredOneSourceCredentials(
        tenant_id=tenant_id,
        client_id=client_id,
        client_secret=client_secret,
        region=region,
        tenant_code=credentials.tenant_code.strip() if credentials.tenant_code else None,
    )


def _tenant_id(value: str) -> str:
    normalized = str(value).strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", normalized):
        raise OneSourceCredentialError("ONESOURCE tenant ID is invalid")
    return normalized


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage an encrypted local ONESOURCE registration")
    parser.add_argument("--tenant-id", default=DEFAULT_TENANT_ID)
    parser.add_argument("--migrate-runtime-config", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--test-token", action="store_true")
    parser.add_argument("--scope", action="append")
    parser.add_argument("--timeout", type=float, default=30.0)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    tenant_id = _tenant_id(args.tenant_id)
    store = OneSourceCredentialStore(tenant_id)
    if args.migrate_runtime_config:
        credentials = migrate_legacy_runtime_config(tenant_id=tenant_id, store=store)
    else:
        credentials = store.load()
    result: dict[str, Any] = {"credential": credentials.safe_summary()}
    if args.test_token:
        from .onesource_live import OneSourceClient

        scopes = args.scope or [DEFAULT_TEST_SCOPE]
        client = OneSourceClient(
            client_id=credentials.client_id,
            client_secret=credentials.client_secret,
            region=credentials.region,
            timeout=args.timeout,
        )
        response = client.authenticate(scopes)
        result["oauth"] = {
            "http_status": response.status,
            "token_acquired": bool(client.access_token),
            "result": response.result_status,
            "credentials_persisted": True,
            "credential_protection": PROTECTION_KIND,
        }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if not args.test_token or result["oauth"]["token_acquired"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
