"""Exact ONESOURCE client-assertion token provider for Platform reads.

The canonical OAuth contract documents ``client_credentials`` with a signed client
assertion.  Assertion construction is deliberately deployment-owned: this module
accepts a fresh signed assertion from a server-side source and never guesses JWT
claims, signing algorithms, or private-key handling.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import json
from threading import Lock
from typing import Any, Callable, Mapping, Protocol, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .configuration import OneSourceTenant, SecretReference, SecretStore


OAUTH_TOKEN_PATH = "/oauth2/v1/token"
CLIENT_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
CLIENT_CREDENTIALS_GRANT = "client_credentials"
TOKEN_TIMEOUT_SECONDS = 15.0
MAX_TOKEN_RESPONSE_BYTES = 65_536
MAX_ACCESS_TOKEN_BYTES = 16_384
MAX_ASSERTION_BYTES = 32_768
DOCUMENTED_TOKEN_LIFETIME_SECONDS = 1_800
CACHE_EXPIRY_SKEW_SECONDS = 60


class PlatformOAuthError(RuntimeError):
    """Safe OAuth failure code that never includes remote or credential content."""


class PlatformClientAssertionSource(Protocol):
    """Return a fresh deployment-signed assertion without exposing its private key."""

    def client_assertion(self, *, tenant: OneSourceTenant) -> str: ...


class SecretReferenceClientAssertionSource:
    """Resolve a complete signed assertion from a server-side secret reference.

    This is the smallest deployable source for one scoped live-validation call. A
    durable service should inject an HSM/KMS-backed implementation that generates a
    fresh assertion on demand from its registered X.509 key.
    """

    def __init__(self, secrets: SecretStore) -> None:
        self._secrets = secrets

    def configured(self, *, tenant: OneSourceTenant) -> bool:
        reference = tenant.client_assertion_ref
        return bool(reference and self._secrets.resolve(reference))

    def client_assertion(self, *, tenant: OneSourceTenant) -> str:
        reference = tenant.client_assertion_ref
        assertion = self._secrets.resolve(reference) if reference else None
        value = str(assertion or "").strip()
        if not value:
            raise PlatformOAuthError("client_assertion_required")
        if len(value.encode("utf-8")) > MAX_ASSERTION_BYTES:
            raise PlatformOAuthError("client_assertion_invalid")
        return value


@dataclass(frozen=True)
class PlatformTokenHttpResponse:
    status: int
    content_type: str
    body: Any


class PlatformTokenHttpTransport(Protocol):
    """Narrow token transport for the documented JSON token endpoint only."""

    def request_token(
        self,
        *,
        url: str,
        body: Mapping[str, str],
        timeout_seconds: float,
        max_response_bytes: int,
    ) -> PlatformTokenHttpResponse: ...


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


class UrllibPlatformTokenHttpTransport:
    """Production transport restricted to ``POST /oauth2/v1/token``."""

    def __init__(self) -> None:
        self._opener = build_opener(_RejectRedirects())

    def request_token(
        self,
        *,
        url: str,
        body: Mapping[str, str],
        timeout_seconds: float,
        max_response_bytes: int,
    ) -> PlatformTokenHttpResponse:
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path != OAUTH_TOKEN_PATH
        ):
            raise PlatformOAuthError("oauth_token_url_invalid")
        payload = json.dumps(dict(body), separators=(",", ":")).encode("utf-8")
        request = Request(
            url,
            data=payload,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "Agent-Josh platform-client-assertion/1",
            },
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=timeout_seconds) as response:
                raw = response.read(max_response_bytes + 1)
                if len(raw) > max_response_bytes:
                    raise PlatformOAuthError("oauth_response_too_large")
                content_type = str(response.headers.get("Content-Type") or "")
                try:
                    decoded = json.loads(raw.decode("utf-8")) if raw else {}
                except (UnicodeError, json.JSONDecodeError) as error:
                    raise PlatformOAuthError("oauth_non_json_response") from error
                return PlatformTokenHttpResponse(int(response.status), content_type, decoded)
        except HTTPError as error:
            return PlatformTokenHttpResponse(
                int(error.code),
                str((error.headers or {}).get("Content-Type") or ""),
                None,
            )
        except PlatformOAuthError:
            raise
        except (URLError, TimeoutError, OSError) as error:
            raise PlatformOAuthError("oauth_transport_failed") from error


@dataclass(frozen=True)
class _CachedAccessToken:
    value: str
    usable_until: datetime


class OneSourceClientAssertionTokenProvider:
    """Acquire and briefly cache ONESOURCE bearer tokens by exact routed scope."""

    def __init__(
        self,
        assertion_source: PlatformClientAssertionSource,
        *,
        transport: PlatformTokenHttpTransport | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._assertion_source = assertion_source
        self._transport = transport or UrllibPlatformTokenHttpTransport()
        self._clock = clock or (lambda: datetime.now(UTC))
        self._cache: dict[tuple[str, str, tuple[str, ...]], _CachedAccessToken] = {}
        self._lock = Lock()

    def configured(self, *, tenant: OneSourceTenant) -> bool:
        if not tenant.client_id or tenant.client_assertion_ref is None:
            return False
        configured = getattr(self._assertion_source, "configured", None)
        if configured is None:
            return True
        try:
            return configured(tenant=tenant) is True
        except Exception:
            return False

    def access_token(self, *, tenant: OneSourceTenant, scopes: Sequence[str]) -> str:
        client_id = str(tenant.client_id or "").strip()
        normalized_scopes = self._scopes(scopes)
        if not client_id:
            raise PlatformOAuthError("oauth_client_id_required")
        cache_key = (tenant.id, client_id, normalized_scopes)
        now = self._aware_now()
        with self._lock:
            cached = self._cache.get(cache_key)
            if cached is not None and now < cached.usable_until:
                return cached.value

        assertion = str(self._assertion_source.client_assertion(tenant=tenant)).strip()
        if not assertion or len(assertion.encode("utf-8")) > MAX_ASSERTION_BYTES:
            raise PlatformOAuthError("client_assertion_invalid")
        response = self._transport.request_token(
            url=tenant.api_base_url.rstrip("/") + OAUTH_TOKEN_PATH,
            body={
                "grant_type": CLIENT_CREDENTIALS_GRANT,
                "client_id": client_id,
                "client_assertion_type": CLIENT_ASSERTION_TYPE,
                "client_assertion": assertion,
                "scopes": ",".join(normalized_scopes),
            },
            timeout_seconds=TOKEN_TIMEOUT_SECONDS,
            max_response_bytes=MAX_TOKEN_RESPONSE_BYTES,
        )
        if response.status != 200:
            raise PlatformOAuthError(self._http_error(response.status))
        if "json" not in response.content_type.lower() or not isinstance(response.body, Mapping):
            raise PlatformOAuthError("oauth_contract_mismatch")
        token_type = str(response.body.get("token_type") or "Bearer").strip()
        token = str(response.body.get("access_token") or response.body.get("token") or "").strip()
        if token_type.lower() != "bearer" or not token or len(token.encode("utf-8")) > MAX_ACCESS_TOKEN_BYTES:
            raise PlatformOAuthError("oauth_token_unavailable")
        lifetime = self._lifetime(response.body.get("expires_in"))
        usable_seconds = max(0, lifetime - CACHE_EXPIRY_SKEW_SECONDS)
        if usable_seconds:
            cached = _CachedAccessToken(token, now + timedelta(seconds=usable_seconds))
            with self._lock:
                self._cache[cache_key] = cached
        return token

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def _aware_now(self) -> datetime:
        value = self._clock()
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)

    @staticmethod
    def _scopes(scopes: Sequence[str]) -> tuple[str, ...]:
        values = tuple(str(scope).strip() for scope in scopes)
        if not values or any(not value or len(value) > 512 for value in values):
            raise PlatformOAuthError("oauth_scopes_invalid")
        if len(set(values)) != len(values):
            raise PlatformOAuthError("oauth_scopes_invalid")
        return values

    @staticmethod
    def _lifetime(value: Any) -> int:
        try:
            seconds = int(value)
        except (TypeError, ValueError):
            seconds = DOCUMENTED_TOKEN_LIFETIME_SECONDS
        if seconds < 1:
            raise PlatformOAuthError("oauth_expiry_invalid")
        return min(seconds, DOCUMENTED_TOKEN_LIFETIME_SECONDS)

    @staticmethod
    def _http_error(status: int) -> str:
        if status == 400:
            return "oauth_request_rejected"
        if status in {401, 403}:
            return "oauth_not_authorized"
        if status == 429:
            return "oauth_rate_limited"
        if status >= 500:
            return "oauth_service_unavailable"
        return "oauth_request_failed"
