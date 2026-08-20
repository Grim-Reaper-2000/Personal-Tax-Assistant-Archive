"""Scoped ONESOURCE token providers for Platform reads.

The canonical OAuth contract proves the regional token endpoint, JSON transport,
``client_credentials`` grant, assertion fields, and comma-separated ``scopes``.
Agent Josh also preserves the repository's existing Client ID + Client Secret
client-credentials compatibility path. Both modes use this single scope-bound,
secret-safe provider; no credential value enters configuration, cache keys, errors,
or logs.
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

from .configuration import OneSourceTenant, PlatformOAuthMode, SecretStore


# Proven by api-specs/platform/ONESOURCE-OAuth2-Authentication.json (SHA-256
# D8A38187CE30EE0582B43D48AE4A268881456734813E091A8EAB24CC61AE669B).
OAUTH_TOKEN_PATH = "/oauth2/v1/token"
CLIENT_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
CLIENT_CREDENTIALS_GRANT = "client_credentials"
TOKEN_TIMEOUT_SECONDS = 15.0
MAX_TOKEN_RESPONSE_BYTES = 65_536
MAX_ACCESS_TOKEN_BYTES = 16_384
MAX_ASSERTION_BYTES = 32_768
MAX_CLIENT_SECRET_BYTES = 8_192
DOCUMENTED_TOKEN_LIFETIME_SECONDS = 1_800
CACHE_EXPIRY_SKEW_SECONDS = 60


class PlatformOAuthError(RuntimeError):
    """Safe OAuth failure that never includes remote or credential content."""

    _SAFE_DETAILS = {
        "invalid_scope": "One or more scopes provided in the request is invalid.",
    }

    def __init__(
        self,
        code: str,
        *,
        http_status: int | None = None,
        classification: str | None = None,
    ) -> None:
        super().__init__(code)
        self.http_status = (
            http_status if isinstance(http_status, int) and 400 <= http_status <= 599 else None
        )
        self.classification = classification if classification in self._SAFE_DETAILS else None
        self.detail = self._SAFE_DETAILS.get(self.classification)

    def evidence(self) -> dict[str, Any]:
        """Return only bounded, allow-listed failure metadata."""

        result: dict[str, Any] = {}
        if self.http_status is not None:
            result["httpStatus"] = self.http_status
        if self.classification is not None:
            result["classification"] = self.classification
            result["detail"] = self.detail
        return result


class PlatformClientAssertionSource(Protocol):
    """Return a fresh deployment-signed assertion without exposing its private key."""

    def client_assertion(self, *, tenant: OneSourceTenant) -> str: ...


class PlatformClientSecretSource(Protocol):
    """Return a deployment-held consumer secret without serializing it."""

    def client_secret(self, *, tenant: OneSourceTenant) -> str: ...


class SecretReferenceClientAssertionSource:
    """Resolve a complete signed assertion from a server-side secret reference."""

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


class SecretReferenceClientSecretSource:
    """Resolve a consumer secret only when making the server-side token request."""

    def __init__(self, secrets: SecretStore) -> None:
        self._secrets = secrets

    def configured(self, *, tenant: OneSourceTenant) -> bool:
        reference = tenant.client_secret_ref
        return bool(reference and self._secrets.resolve(reference))

    def client_secret(self, *, tenant: OneSourceTenant) -> str:
        reference = tenant.client_secret_ref
        secret = self._secrets.resolve(reference) if reference else None
        value = str(secret or "").strip()
        if not value:
            raise PlatformOAuthError("client_secret_required")
        if len(value.encode("utf-8")) > MAX_CLIENT_SECRET_BYTES:
            raise PlatformOAuthError("client_secret_invalid")
        return value


@dataclass(frozen=True)
class PlatformTokenHttpResponse:
    status: int
    content_type: str
    body: Any


class PlatformTokenHttpTransport(Protocol):
    """Narrow token transport for one deployment-selected HTTPS token path."""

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
    """Production JSON transport restricted to the configured token path."""

    def __init__(self, *, token_path: str = OAUTH_TOKEN_PATH) -> None:
        self._token_path = _validated_token_path(token_path)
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
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path != self._token_path
        ):
            raise PlatformOAuthError("oauth_token_url_invalid")
        payload = json.dumps(dict(body), separators=(",", ":")).encode("utf-8")
        request = Request(
            url,
            data=payload,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "Agent-Josh platform-oauth/1",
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
            try:
                raw = error.read(max_response_bytes + 1)
            except (AttributeError, OSError, ValueError):
                raw = b""
            content_type = str((error.headers or {}).get("Content-Type") or "")
            safe_body = None
            if len(raw) <= max_response_bytes and "json" in content_type.lower():
                try:
                    decoded = json.loads(raw.decode("utf-8")) if raw else {}
                except (UnicodeError, json.JSONDecodeError):
                    decoded = None
                classification = _oauth_problem_classification(decoded)
                if classification is not None:
                    safe_body = {"classification": classification}
            return PlatformTokenHttpResponse(
                int(error.code),
                content_type,
                safe_body,
            )
        except PlatformOAuthError:
            raise
        except (URLError, TimeoutError, OSError) as error:
            raise PlatformOAuthError("oauth_transport_failed") from error


@dataclass(frozen=True)
class _CachedAccessToken:
    value: str
    usable_until: datetime


class OneSourceScopedTokenProvider:
    """Acquire and briefly cache ONESOURCE bearer tokens by auth mode and scope."""

    _SAFE_TRANSPORT_ERRORS = frozenset(
        {
            "oauth_token_url_invalid",
            "oauth_response_too_large",
            "oauth_non_json_response",
            "oauth_transport_failed",
        }
    )

    def __init__(
        self,
        *,
        client_secret_source: PlatformClientSecretSource | None = None,
        assertion_source: PlatformClientAssertionSource | None = None,
        transport: PlatformTokenHttpTransport | None = None,
        clock: Callable[[], datetime] | None = None,
        token_path: str = OAUTH_TOKEN_PATH,
        forced_mode: PlatformOAuthMode | None = None,
    ) -> None:
        self._client_secret_source = client_secret_source
        self._assertion_source = assertion_source
        self._token_path = _validated_token_path(token_path)
        self._transport = transport or UrllibPlatformTokenHttpTransport(token_path=self._token_path)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._forced_mode = forced_mode
        self._cache: dict[tuple[Any, ...], _CachedAccessToken] = {}
        self._lock = Lock()

    def auth_mode(self, *, tenant: OneSourceTenant) -> str:
        return self._selected_mode(tenant).value

    def configuration_blocker(self, *, tenant: OneSourceTenant) -> str | None:
        if not str(tenant.client_id or "").strip():
            return "oauth_client_id_required"
        try:
            mode = self._selected_mode(tenant)
        except PlatformOAuthError as error:
            return str(error)
        if mode is PlatformOAuthMode.CLIENT_SECRET:
            if tenant.client_secret_ref is None:
                return "client_secret_reference_required"
            source = self._client_secret_source
            required = "client_secret_required"
        else:
            if tenant.client_assertion_ref is None:
                return "client_assertion_reference_required"
            source = self._assertion_source
            required = "client_assertion_required"
        if source is None:
            return required
        configured = getattr(source, "configured", None)
        if configured is None:
            return None
        try:
            return None if configured(tenant=tenant) is True else required
        except Exception:
            return required

    def configured(self, *, tenant: OneSourceTenant) -> bool:
        return self.configuration_blocker(tenant=tenant) is None

    def access_token(self, *, tenant: OneSourceTenant, scopes: Sequence[str]) -> str:
        blocker = self.configuration_blocker(tenant=tenant)
        if blocker:
            raise PlatformOAuthError(blocker)
        mode = self._selected_mode(tenant)
        client_id = str(tenant.client_id or "").strip()
        normalized_scopes = self._scopes(scopes)
        cache_key = (
            tenant.id,
            tenant.api_base_url,
            self._token_path,
            client_id,
            mode.value,
            self._credential_reference(tenant, mode),
            normalized_scopes,
        )
        now = self._aware_now()
        with self._lock:
            cached = self._cache.get(cache_key)
            if cached is not None and now < cached.usable_until:
                return cached.value

        body = {
            "grant_type": CLIENT_CREDENTIALS_GRANT,
            "client_id": client_id,
            "scopes": ",".join(normalized_scopes),
        }
        body.update(self._credential_fields(tenant, mode))
        try:
            response = self._transport.request_token(
                url=tenant.api_base_url.rstrip("/") + self._token_path,
                body=body,
                timeout_seconds=TOKEN_TIMEOUT_SECONDS,
                max_response_bytes=MAX_TOKEN_RESPONSE_BYTES,
            )
        except PlatformOAuthError as error:
            code = str(error)
            if code not in self._SAFE_TRANSPORT_ERRORS:
                code = "oauth_transport_failed"
            raise PlatformOAuthError(code) from None
        except Exception:
            raise PlatformOAuthError("oauth_transport_failed") from None
        if response.status != 200:
            raise PlatformOAuthError(
                self._http_error(response.status),
                http_status=response.status,
                classification=_oauth_problem_classification(response.body),
            )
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

    def _selected_mode(self, tenant: OneSourceTenant) -> PlatformOAuthMode:
        if self._forced_mode is not None:
            return self._forced_mode
        if tenant.platform_oauth_mode is not None:
            return PlatformOAuthMode(tenant.platform_oauth_mode)
        available = []
        if tenant.client_secret_ref is not None:
            available.append(PlatformOAuthMode.CLIENT_SECRET)
        if tenant.client_assertion_ref is not None:
            available.append(PlatformOAuthMode.CLIENT_ASSERTION)
        if len(available) == 1:
            return available[0]
        if not available:
            raise PlatformOAuthError("oauth_credential_reference_required")
        raise PlatformOAuthError("oauth_auth_mode_required")

    def _credential_fields(
        self,
        tenant: OneSourceTenant,
        mode: PlatformOAuthMode,
    ) -> dict[str, str]:
        try:
            if mode is PlatformOAuthMode.CLIENT_SECRET:
                assert self._client_secret_source is not None
                value = str(self._client_secret_source.client_secret(tenant=tenant)).strip()
                if not value or len(value.encode("utf-8")) > MAX_CLIENT_SECRET_BYTES:
                    raise PlatformOAuthError("client_secret_invalid")
                return {"client_secret": value}
            assert self._assertion_source is not None
            value = str(self._assertion_source.client_assertion(tenant=tenant)).strip()
            if not value or len(value.encode("utf-8")) > MAX_ASSERTION_BYTES:
                raise PlatformOAuthError("client_assertion_invalid")
            return {
                "client_assertion_type": CLIENT_ASSERTION_TYPE,
                "client_assertion": value,
            }
        except PlatformOAuthError as error:
            code = str(error)
            allowed = {
                PlatformOAuthMode.CLIENT_SECRET: {"client_secret_required", "client_secret_invalid"},
                PlatformOAuthMode.CLIENT_ASSERTION: {
                    "client_assertion_required",
                    "client_assertion_invalid",
                },
            }[mode]
            if code not in allowed:
                code = f"{mode.value}_unavailable"
            raise PlatformOAuthError(code) from None
        except Exception:
            raise PlatformOAuthError(f"{mode.value}_unavailable") from None

    @staticmethod
    def _credential_reference(tenant: OneSourceTenant, mode: PlatformOAuthMode) -> tuple[str, str]:
        reference = tenant.client_secret_ref if mode is PlatformOAuthMode.CLIENT_SECRET else tenant.client_assertion_ref
        assert reference is not None
        return reference.kind, reference.name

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


class OneSourceClientAssertionTokenProvider(OneSourceScopedTokenProvider):
    """Backward-compatible assertion-only view of the shared provider."""

    def __init__(
        self,
        assertion_source: PlatformClientAssertionSource,
        *,
        transport: PlatformTokenHttpTransport | None = None,
        clock: Callable[[], datetime] | None = None,
        token_path: str = OAUTH_TOKEN_PATH,
    ) -> None:
        super().__init__(
            assertion_source=assertion_source,
            transport=transport,
            clock=clock,
            token_path=token_path,
            forced_mode=PlatformOAuthMode.CLIENT_ASSERTION,
        )


class OneSourceClientSecretTokenProvider(OneSourceScopedTokenProvider):
    """Client ID + Client Secret view of the same shared scoped provider."""

    def __init__(
        self,
        client_secret_source: PlatformClientSecretSource,
        *,
        transport: PlatformTokenHttpTransport | None = None,
        clock: Callable[[], datetime] | None = None,
        token_path: str = OAUTH_TOKEN_PATH,
    ) -> None:
        super().__init__(
            client_secret_source=client_secret_source,
            transport=transport,
            clock=clock,
            token_path=token_path,
            forced_mode=PlatformOAuthMode.CLIENT_SECRET,
        )


def _validated_token_path(value: str) -> str:
    path = str(value or "").strip()
    parsed = urlsplit(path)
    if (
        not path.startswith("/")
        or path.startswith("//")
        or parsed.scheme
        or parsed.netloc
        or parsed.query
        or parsed.fragment
        or parsed.path != path
        or any(part in {".", ".."} for part in path.split("/"))
    ):
        raise PlatformOAuthError("oauth_token_path_invalid")
    return path


def _oauth_problem_classification(body: Any) -> str | None:
    """Recognize only vendor error identifiers that are safe to persist."""

    if not isinstance(body, Mapping):
        return None
    if body.get("classification") == "invalid_scope":
        return "invalid_scope"
    error_code = str(body.get("error") or body.get("error_code") or "").strip().lower()
    if error_code.replace("-", "_") == "invalid_scope":
        return "invalid_scope"
    problem_type = str(body.get("type") or "").strip().lower()
    if problem_type.endswith("#invalid-scope") or problem_type.endswith("/invalid-scope"):
        return "invalid_scope"
    return None
