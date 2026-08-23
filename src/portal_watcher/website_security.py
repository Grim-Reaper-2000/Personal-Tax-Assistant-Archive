"""Host-owned identity, authorisation, session, CSRF, and secret-store seams.

The repository has no production identity provider or deployment topology. This
module binds the website to opaque server-side sessions and injected permission
and credential providers without pretending to implement login or SSO.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
import hmac
import re
from types import MappingProxyType
from typing import Any, Callable, Mapping, Protocol
from urllib.parse import urlparse

from .configuration import SecretReference

WEBSITE_API_CONTRACT = "agent_josh_website_api"
WEBSITE_API_CONTRACT_VERSION = 1
SESSION_COOKIE_NAME = "__Host-agent-josh-session"
CSRF_HEADER_ENVIRON_KEY = "HTTP_X_CSRF_TOKEN"
CONTRACT_VERSION_ENVIRON_KEY = "HTTP_X_AGENT_JOSH_CONTRACT_VERSION"

SETTINGS_READ_PERMISSION = "settings:read"
SETTINGS_WRITE_PERMISSION = "settings:write"
SETTINGS_SECRET_PERMISSION = "settings:secrets"
SETTINGS_TEST_PERMISSION = "settings:connections:test"
ADMINISTRATION_PERMISSION = "administration:access"
CLIENT_ONBOARDING_PLAN_PERMISSION = "client.onboarding.plan"
HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION = "highq:client_acceptance:write"
HIGHQ_CLIENT_ACCEPTANCE_MACHINE_PERMISSIONS = frozenset(
    {"highq:isheet:item:read", "highq:isheet:item:write"}
)

_OPAQUE_TOKEN = re.compile(r"[A-Za-z0-9_-]{32,128}")
_SUBJECT = re.compile(r"[^\x00-\x1f\x7f]{1,128}")
_TARGET_TYPES = {"onesource_tenant", "ai_provider", "highq"}


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Minimal verified identity; profile/persona data is deliberately absent."""

    subject: str
    principal_type: str = "human"

    def __post_init__(self) -> None:
        if not _SUBJECT.fullmatch(self.subject) or not self.subject.strip():
            raise ValueError("authenticated subject is invalid")
        if self.principal_type not in {"human", "service"}:
            raise ValueError("principal type must be human or service")


@dataclass(frozen=True)
class SessionRecord:
    """Opaque, expiring, server-side session returned by an injected store."""

    session_id: str = field(repr=False)
    principal: AuthenticatedPrincipal
    csrf_token: str = field(repr=False)
    expires_at: datetime
    active: bool = True

    def __post_init__(self) -> None:
        if not _OPAQUE_TOKEN.fullmatch(self.session_id):
            raise ValueError("session id must be an opaque token")
        if not _OPAQUE_TOKEN.fullmatch(self.csrf_token):
            raise ValueError("CSRF token must be an opaque token")
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("session expiry must be timezone-aware")


class SessionStore(Protocol):
    """Resolve sessions created only after a real host identity flow succeeds."""

    def resolve(self, session_id: str) -> SessionRecord | None: ...


class SessionAuthenticator:
    """Authenticate one exact opaque cookie and enforce origin-bound CSRF."""

    def __init__(
        self,
        sessions: SessionStore,
        *,
        allowed_origins: tuple[str, ...],
        clock: Callable[[], datetime] | None = None,
        cookie_name: str = SESSION_COOKIE_NAME,
    ) -> None:
        normalized = tuple(origin.rstrip("/") for origin in allowed_origins)
        if not normalized or any(not self._is_https_origin(origin) for origin in normalized):
            raise ValueError("at least one exact HTTPS website origin is required")
        if len(set(normalized)) != len(normalized):
            raise ValueError("website origins must be unique")
        self.sessions = sessions
        self.allowed_origins = frozenset(normalized)
        self.clock = clock or (lambda: datetime.now(UTC))
        self.cookie_name = cookie_name

    def authenticate(self, environ: Mapping[str, Any]) -> SessionRecord | None:
        session_id = self._session_cookie(str(environ.get("HTTP_COOKIE") or ""))
        if session_id is None:
            return None
        try:
            session = self.sessions.resolve(session_id)
        except Exception:
            return None
        if not isinstance(session, SessionRecord) or not session.active:
            return None
        if not hmac.compare_digest(session.session_id, session_id):
            return None
        if session.expires_at <= self.clock():
            return None
        return session

    def csrf_valid(self, session: SessionRecord, environ: Mapping[str, Any]) -> bool:
        origin = str(environ.get("HTTP_ORIGIN") or "").rstrip("/")
        supplied = str(environ.get(CSRF_HEADER_ENVIRON_KEY) or "")
        return (
            origin in self.allowed_origins
            and bool(supplied)
            and hmac.compare_digest(session.csrf_token, supplied)
        )

    def _session_cookie(self, header: str) -> str | None:
        matches: list[str] = []
        for part in header.split(";"):
            name, separator, value = part.strip().partition("=")
            if separator and name == self.cookie_name:
                matches.append(value)
        if len(matches) != 1 or not _OPAQUE_TOKEN.fullmatch(matches[0]):
            return None
        return matches[0]

    @staticmethod
    def _is_https_origin(value: str) -> bool:
        parsed = urlparse(value)
        return bool(
            parsed.scheme == "https"
            and parsed.netloc
            and not parsed.username
            and not parsed.password
            and parsed.path in {"", "/"}
            and not parsed.params
            and not parsed.query
            and not parsed.fragment
        )


@dataclass(frozen=True)
class PermissionSnapshot:
    """Host evidence with human and machine/API grants kept separate."""

    human_permissions: frozenset[str] = frozenset()
    machine_permissions: Mapping[str, frozenset[str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        human = frozenset(str(item) for item in self.human_permissions)
        machine = {
            str(product): frozenset(str(item) for item in permissions)
            for product, permissions in self.machine_permissions.items()
        }
        object.__setattr__(self, "human_permissions", human)
        object.__setattr__(self, "machine_permissions", MappingProxyType(machine))


class PermissionProvider(Protocol):
    """Return effective host permissions; sessions never self-assert grants."""

    def permissions_for(self, principal: AuthenticatedPrincipal) -> PermissionSnapshot: ...


class HostAuthorizer:
    """Server-side settings and surface policy over a permission provider."""

    def __init__(self, permissions: PermissionProvider) -> None:
        self.permissions = permissions

    @staticmethod
    def required_human_permissions(
        operation: str,
        *,
        mutation: bool,
        handles_secret: bool,
    ) -> frozenset[str]:
        required = {SETTINGS_WRITE_PERMISSION if mutation else SETTINGS_READ_PERMISSION}
        if handles_secret:
            required.add(SETTINGS_SECRET_PERMISSION)
        if operation in {"providers.test", "highq.test", "tenants.test"}:
            required.add(SETTINGS_TEST_PERMISSION)
        return frozenset(required)

    def permission_snapshot(self, principal: AuthenticatedPrincipal) -> PermissionSnapshot | None:
        if not isinstance(principal, AuthenticatedPrincipal) or principal.principal_type != "human":
            return None
        try:
            snapshot = self.permissions.permissions_for(principal)
        except Exception:
            return None
        return snapshot if isinstance(snapshot, PermissionSnapshot) else None

    def has_human_permission(self, principal: AuthenticatedPrincipal, permission: str) -> bool:
        snapshot = self.permission_snapshot(principal)
        return snapshot is not None and permission in snapshot.human_permissions

    def has_machine_permissions(
        self,
        principal: AuthenticatedPrincipal,
        product: str,
        required: frozenset[str],
    ) -> bool:
        snapshot = self.permission_snapshot(principal)
        if snapshot is None:
            return False
        return required.issubset(snapshot.machine_permissions.get(product, frozenset()))

    def authorize(
        self,
        principal: Any,
        operation: str,
        *,
        mutation: bool,
        handles_secret: bool,
    ) -> bool:
        snapshot = self.permission_snapshot(principal)
        if snapshot is None:
            return False
        required = self.required_human_permissions(
            operation,
            mutation=mutation,
            handles_secret=handles_secret,
        )
        return required.issubset(snapshot.human_permissions)

    def authorize_surface(self, principal: AuthenticatedPrincipal, surface: str) -> bool:
        if surface != "administration":
            return self.permission_snapshot(principal) is not None
        return self.has_human_permission(principal, ADMINISTRATION_PERMISSION)

    def operation_state(
        self,
        principal: AuthenticatedPrincipal,
        operation: str,
        *,
        mutation: bool,
        handles_secret: bool,
        secret_storage_available: bool,
    ) -> dict[str, Any]:
        required = self.required_human_permissions(
            operation,
            mutation=mutation,
            handles_secret=handles_secret,
        )
        snapshot = self.permission_snapshot(principal)
        missing = sorted(required - (snapshot.human_permissions if snapshot else frozenset()))
        blockers: list[dict[str, str]] = []
        if snapshot is None:
            blockers.append({"code": "permission_provider_unavailable"})
        elif missing:
            blockers.append({"code": "human_permission_missing"})
        if handles_secret and not secret_storage_available:
            blockers.append({"code": "secret_store_unavailable"})
        available = not blockers
        return {
            "declared": True,
            "implemented": True,
            "available": available,
            "blocked": not available,
            "blockers": blockers,
            "humanPermissions": {
                "required": sorted(required),
                "missing": missing,
                "complete": snapshot is not None and not missing,
            },
            "machinePermissions": {
                "required": [],
                "state": "separate_not_required_for_settings_dispatch",
            },
        }


class CredentialStoreBackend(Protocol):
    """Deployment-owned credential backend; values must never be enumerable."""

    def available(self) -> bool: ...

    def put(self, name: str, secret: str) -> None: ...

    def resolve(self, name: str) -> str | None: ...


class CredentialStoreAdapter:
    """Bind SettingsTransport writes and SettingsService reads to one store."""

    def __init__(self, backend: CredentialStoreBackend, *, namespace: str = "agent-josh") -> None:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{1,31}", namespace):
            raise ValueError("credential namespace is invalid")
        self.backend = backend
        self.namespace = namespace

    def available(self) -> bool:
        """Return bounded backend readiness without probing or listing secrets."""

        try:
            return self.backend.available() is True
        except Exception:
            return False

    def store(self, *, target_type: str, target_id: str, secret: str) -> SecretReference:
        if target_type not in _TARGET_TYPES:
            raise ValueError("credential target type is invalid")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{1,63}", target_id):
            raise ValueError("credential target id is invalid")
        if not isinstance(secret, str) or not secret:
            raise ValueError("credential value is required")
        name = f"{self.namespace}/{target_type}/{target_id}"
        self.backend.put(name, secret)
        return SecretReference("credential_store", name)

    def resolve(self, reference: SecretReference) -> str | None:
        prefix = f"{self.namespace}/"
        if reference.kind != "credential_store" or not reference.name.startswith(prefix):
            return None
        return self.backend.resolve(reference.name)
