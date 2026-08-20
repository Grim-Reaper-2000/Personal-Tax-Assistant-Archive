"""Host-owned identity, authorization, CSRF, and secret-store seams.

Prompt 2 deliberately defines concrete contracts without inventing a production IdP,
session database, or secret manager. Production hosts must inject those providers.
"""
from __future__ import annotations

from dataclasses import dataclass
import hmac
from typing import Any, Mapping, Protocol

from .configuration import SecretReference

SESSION_COOKIE_NAME = "agent_josh_session"
CSRF_HEADER = "HTTP_X_CSRF_TOKEN"


@dataclass(frozen=True)
class HostPrincipal:
    """Authenticated website principal supplied by the host identity boundary."""

    subject: str
    session_id: str
    permissions: frozenset[str] = frozenset()


@dataclass(frozen=True)
class SessionRecord:
    """Minimal server-side session material required by the web host."""

    session_id: str
    subject: str
    csrf_token: str
    permissions: frozenset[str] = frozenset()
    active: bool = True


class SessionStore(Protocol):
    def get(self, session_id: str) -> SessionRecord | None: ...


class SecretStore(Protocol):
    """Write-only secret manager contract. Values are never readable through this API."""

    def put(self, *, namespace: str, name: str, secret: str) -> str: ...


class SessionAuthenticator:
    """Resolve an opaque cookie to a server-side session record and fail closed."""

    def __init__(self, store: SessionStore, *, cookie_name: str = SESSION_COOKIE_NAME) -> None:
        self.store = store
        self.cookie_name = cookie_name

    def authenticate(self, environ: Mapping[str, Any]) -> HostPrincipal | None:
        session_id = self._cookie(environ, self.cookie_name)
        if not session_id:
            return None
        record = self.store.get(session_id)
        if record is None or not record.active or not record.subject:
            return None
        if not hmac.compare_digest(record.session_id, session_id):
            return None
        return HostPrincipal(record.subject, record.session_id, frozenset(record.permissions))

    @staticmethod
    def _cookie(environ: Mapping[str, Any], name: str) -> str | None:
        raw = str(environ.get("HTTP_COOKIE") or "")
        for item in raw.split(";"):
            key, separator, value = item.strip().partition("=")
            if separator and key == name and value:
                return value
        return None


class CsrfProtector:
    """Validate state-changing browser requests against server-side session state."""

    def __init__(self, store: SessionStore) -> None:
        self.store = store

    def bootstrap_token(self, principal: HostPrincipal) -> str | None:
        """Return the token only for the already-authenticated active session."""
        record = self.store.get(principal.session_id)
        if record is None or not record.active or not record.csrf_token:
            return None
        if record.subject != principal.subject:
            return None
        return record.csrf_token

    def validate(self, environ: Mapping[str, Any], principal: HostPrincipal) -> bool:
        expected = self.bootstrap_token(principal)
        supplied = str(environ.get(CSRF_HEADER) or "")
        if not expected or not supplied:
            return False
        return hmac.compare_digest(expected, supplied)


class PermissionSettingsAuthorizer:
    """Permission-based SettingsTransport authorizer; persona/profile grants nothing."""

    READ_PERMISSION = "settings:read"
    WRITE_PERMISSION = "settings:write"
    SECRET_PERMISSION = "settings:secrets"

    def authorize(
        self,
        principal: Any,
        operation: str,
        *,
        mutation: bool,
        handles_secret: bool,
    ) -> bool:
        if not isinstance(principal, HostPrincipal):
            return False
        required = self.WRITE_PERMISSION if mutation else self.READ_PERMISSION
        if required not in principal.permissions:
            return False
        if handles_secret and self.SECRET_PERMISSION not in principal.permissions:
            return False
        return True


class SecretStoreSink:
    """Bind SettingsTransport's write-only secret input to an injected secret manager."""

    def __init__(self, store: SecretStore, *, namespace: str = "agent-josh") -> None:
        self._secret_store = store
        self.namespace = namespace

    def store(self, *, target_type: str, target_id: str, secret: str) -> SecretReference:
        if not target_type or not target_id or not secret:
            raise ValueError("target type, target id, and secret are required")
        reference_name = self._secret_store.put(
            namespace=self.namespace,
            name=f"{target_type}/{target_id}",
            secret=secret,
        )
        if not isinstance(reference_name, str) or not reference_name:
            raise ValueError("secret store returned an invalid reference")
        return SecretReference(kind="credential_store", name=reference_name)
