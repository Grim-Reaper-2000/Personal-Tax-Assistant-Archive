"""Windows-user-bound encrypted storage and refresh for HighQ OAuth tokens."""

from __future__ import annotations

import base64
import json
import os
import tempfile
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .highq_live import HighQConfig
from .windows_dpapi import WindowsDpapiError, protect as windows_protect, unprotect as windows_unprotect


STORE_SCHEMA_VERSION = 1
PROTECTION_KIND = "windows_dpapi_current_user"
DEFAULT_REFRESH_MARGIN_SECONDS = 300


class HighQCredentialError(RuntimeError):
    """Raised when encrypted HighQ credentials are unavailable or invalid."""


@dataclass(frozen=True, repr=False)
class StoredHighQCredentials:
    base_url: str
    site_id: str
    app_id: str
    app_secret: str
    access_token: str
    refresh_token: str | None
    expires_at: float | None

    def __repr__(self) -> str:
        return (
            "StoredHighQCredentials(base_url=<configured>, site_id=<configured>, "
            "app_id=<configured>, app_secret=<redacted>, access_token=<redacted>, "
            "refresh_token=<redacted>, expires_at=<configured>)"
        )


class HighQCredentialStore:
    """Persist HighQ credentials as a DPAPI-protected local envelope."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        protect: Callable[[bytes], bytes] | None = None,
        unprotect: Callable[[bytes], bytes] | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.path = path or default_store_path()
        self._protect = protect or (
            lambda value: windows_protect(value, description="Agent Josh HighQ OAuth")
        )
        self._unprotect = unprotect or windows_unprotect
        self._clock = clock

    def save(
        self,
        config: HighQConfig,
        tokens: Mapping[str, Any],
        *,
        fallback_refresh_token: str | None = None,
    ) -> StoredHighQCredentials:
        if not config.app_secret:
            raise HighQCredentialError("cannot persist HighQ OAuth state without an app secret")
        access_token = str(tokens.get("access_token", "")).strip()
        if not access_token:
            raise HighQCredentialError("cannot persist a HighQ token response without an access token")
        refresh_token = str(tokens.get("refresh_token", "")).strip() or fallback_refresh_token
        expires_at = _expires_at(tokens.get("expires_in"), self._clock())
        payload = {
            "schema_version": STORE_SCHEMA_VERSION,
            "base_url": config.base_url,
            "site_id": config.site_id,
            "app_id": config.app_id,
            "app_secret": config.app_secret,
            "access_token": access_token,
            "refresh_token": refresh_token,
            "expires_at": expires_at,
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
        return self.load(config)

    def load(self, config: HighQConfig) -> StoredHighQCredentials:
        if not self.path.is_file():
            raise HighQCredentialError(
                "no encrypted HighQ credential is stored; run the authorization command once"
            )
        try:
            envelope = json.loads(self.path.read_text(encoding="utf-8"))
            if envelope.get("schema_version") != STORE_SCHEMA_VERSION:
                raise HighQCredentialError("unsupported HighQ credential-store version")
            if envelope.get("protection") != PROTECTION_KIND:
                raise HighQCredentialError("unsupported HighQ credential protection")
            protected = base64.b64decode(envelope["ciphertext"], validate=True)
            payload = json.loads(self._unprotect(protected).decode("utf-8"))
        except HighQCredentialError:
            raise
        except (
            OSError,
            KeyError,
            ValueError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            WindowsDpapiError,
        ):
            raise HighQCredentialError("the encrypted HighQ credential store is unreadable") from None
        if (
            payload.get("base_url") != config.base_url
            or str(payload.get("site_id", "")) != config.site_id
            or str(payload.get("app_id", "")) != config.app_id
        ):
            raise HighQCredentialError(
                "the encrypted HighQ credential belongs to a different instance, site, or app"
            )
        required = ("app_secret", "access_token")
        if any(not str(payload.get(key, "")).strip() for key in required):
            raise HighQCredentialError("the encrypted HighQ credential store is incomplete")
        expires_at = payload.get("expires_at")
        return StoredHighQCredentials(
            base_url=config.base_url,
            site_id=config.site_id,
            app_id=config.app_id,
            app_secret=str(payload["app_secret"]),
            access_token=str(payload["access_token"]),
            refresh_token=str(payload.get("refresh_token", "")).strip() or None,
            expires_at=float(expires_at) if expires_at is not None else None,
        )

    def resolve_config(
        self,
        config: HighQConfig,
        *,
        refresh_margin_seconds: int = DEFAULT_REFRESH_MARGIN_SECONDS,
        timeout: float = 20.0,
        opener: Callable[..., Any] = urlopen,
    ) -> HighQConfig:
        stored = self.load(config)
        resolved = replace(
            config,
            app_secret=stored.app_secret,
            bearer_token=stored.access_token,
        )
        if stored.expires_at is None or stored.expires_at > self._clock() + refresh_margin_seconds:
            return resolved
        if not stored.refresh_token:
            raise HighQCredentialError(
                "the stored HighQ access token has expired and no refresh token is available"
            )
        refreshed = _refresh_tokens(
            resolved,
            stored.refresh_token,
            timeout=timeout,
            opener=opener,
        )
        updated = self.save(
            resolved,
            refreshed,
            fallback_refresh_token=stored.refresh_token,
        )
        return replace(
            resolved,
            app_secret=updated.app_secret,
            bearer_token=updated.access_token,
        )


def default_store_path() -> Path:
    configured = os.environ.get("PTA_HIGHQ_CREDENTIAL_STORE", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    return Path(__file__).resolve().parents[2] / ".pta" / "highq-oauth.dpapi.json"


def _expires_at(expires_in: Any, now: float) -> float | None:
    if expires_in is None or str(expires_in).strip() == "":
        return None
    try:
        seconds = float(expires_in)
    except (TypeError, ValueError):
        raise HighQCredentialError("HighQ returned an invalid token expiry") from None
    if seconds <= 0:
        raise HighQCredentialError("HighQ returned a non-positive token expiry")
    return now + seconds


def _refresh_tokens(
    config: HighQConfig,
    refresh_token: str,
    *,
    timeout: float,
    opener: Callable[..., Any],
) -> Mapping[str, str]:
    if not config.app_secret:
        raise HighQCredentialError("the stored HighQ app secret is unavailable for token refresh")
    form = urlencode(
        {
            "grant_type": "refresh_token",
            "client_id": config.app_id,
            "client_secret": config.app_secret,
            "refresh_token": refresh_token,
        }
    ).encode("utf-8")
    request = Request(
        f"{config.base_url}/api/oauth2/token",
        data=form,
        method="POST",
        headers={
            "Accept": "application/json, application/xml, text/xml",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    try:
        with opener(request, timeout=timeout) as response:
            payload = response.read(1_048_577)
            content_type = str(response.headers.get("Content-Type", "")).lower()
    except HTTPError as exc:
        raise HighQCredentialError(f"HighQ token refresh returned HTTP {exc.code}") from None
    except (URLError, TimeoutError, OSError) as exc:
        raise HighQCredentialError(f"HighQ token refresh failed: {type(exc).__name__}") from None
    if len(payload) > 1_048_576:
        raise HighQCredentialError("HighQ token refresh response exceeded the safe size limit")
    from .highq_oauth import HighQOAuthError, parse_token_response

    try:
        return parse_token_response(payload, content_type)
    except HighQOAuthError as exc:
        raise HighQCredentialError(str(exc)) from None

