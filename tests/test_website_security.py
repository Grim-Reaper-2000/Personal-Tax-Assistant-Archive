from __future__ import annotations

from datetime import UTC, datetime

from portal_watcher.configuration import SecretReference
from portal_watcher.website_security import (
    ADMINISTRATION_PERMISSION,
    SETTINGS_READ_PERMISSION,
    SETTINGS_SECRET_PERMISSION,
    SETTINGS_TEST_PERMISSION,
    SETTINGS_WRITE_PERMISSION,
    AuthenticatedPrincipal,
    CredentialStoreAdapter,
    HostAuthorizer,
    PermissionSnapshot,
    SessionAuthenticator,
    SessionRecord,
)

SESSION_ID = "s" * 32
CSRF_TOKEN = "c" * 32
ORIGIN = "https://agent-josh.example.test"


class Sessions:
    def __init__(self, record=None, *, raises=False):
        self.record = record
        self.raises = raises

    def resolve(self, session_id):
        if self.raises:
            raise RuntimeError("session store unavailable")
        return self.record if self.record and self.record.session_id == session_id else None


class Permissions:
    def __init__(self, snapshot=None, *, raises=False):
        self.snapshot = snapshot or PermissionSnapshot()
        self.raises = raises

    def permissions_for(self, principal):
        if self.raises:
            raise RuntimeError("permission provider unavailable")
        return self.snapshot


class Credentials:
    def __init__(self, *, available=True):
        self.values = {}
        self.is_available = available

    def available(self):
        return self.is_available

    def put(self, name, secret):
        self.values[name] = secret

    def resolve(self, name):
        return self.values.get(name)


def _record(*, expiry, active=True):
    return SessionRecord(
        SESSION_ID,
        AuthenticatedPrincipal("verified-user"),
        CSRF_TOKEN,
        expiry,
        active,
    )


def test_session_authentication_rejects_expired_inactive_duplicate_and_unavailable_records():
    now = datetime(2026, 8, 20, 10, tzinfo=UTC)
    cookie = {"HTTP_COOKIE": f"__Host-agent-josh-session={SESSION_ID}"}
    for record in (
        _record(expiry=datetime(2026, 8, 20, 9, tzinfo=UTC)),
        _record(expiry=datetime(2026, 8, 20, 11, tzinfo=UTC), active=False),
    ):
        authenticator = SessionAuthenticator(
            Sessions(record), allowed_origins=(ORIGIN,), clock=lambda: now
        )
        assert authenticator.authenticate(cookie) is None

    live = _record(expiry=datetime(2026, 8, 20, 11, tzinfo=UTC))
    authenticator = SessionAuthenticator(
        Sessions(live), allowed_origins=(ORIGIN,), clock=lambda: now
    )
    duplicate = {
        "HTTP_COOKIE": (
            f"__Host-agent-josh-session={SESSION_ID}; "
            f"__Host-agent-josh-session={'x' * 32}"
        )
    }
    assert authenticator.authenticate(duplicate) is None
    unavailable = SessionAuthenticator(
        Sessions(raises=True), allowed_origins=(ORIGIN,), clock=lambda: now
    )
    assert unavailable.authenticate(cookie) is None


def test_csrf_validation_is_bound_to_session_token_and_exact_https_origin():
    now = datetime(2026, 8, 20, 10, tzinfo=UTC)
    record = _record(expiry=datetime(2026, 8, 20, 11, tzinfo=UTC))
    authenticator = SessionAuthenticator(
        Sessions(record), allowed_origins=(ORIGIN,), clock=lambda: now
    )
    assert authenticator.csrf_valid(
        record, {"HTTP_ORIGIN": ORIGIN, "HTTP_X_CSRF_TOKEN": CSRF_TOKEN}
    ) is True
    assert authenticator.csrf_valid(
        record, {"HTTP_ORIGIN": "https://evil.test", "HTTP_X_CSRF_TOKEN": CSRF_TOKEN}
    ) is False
    assert authenticator.csrf_valid(
        record, {"HTTP_ORIGIN": ORIGIN, "HTTP_X_CSRF_TOKEN": "x" * 32}
    ) is False
    for invalid in (
        "http://agent-josh.example.test",
        "https://agent-josh.example.test/path",
        "https://user@example.test",
    ):
        try:
            SessionAuthenticator(Sessions(record), allowed_origins=(invalid,))
        except ValueError:
            pass
        else:
            raise AssertionError("CSRF allowlist must contain exact HTTPS origins")


def test_host_policy_uses_provider_human_permissions_and_keeps_machine_grants_separate():
    principal = AuthenticatedPrincipal("verified-user")
    snapshot = PermissionSnapshot(
        frozenset({SETTINGS_READ_PERMISSION}),
        {"platform": frozenset({"platform.entities.read"})},
    )
    authorizer = HostAuthorizer(Permissions(snapshot))
    assert authorizer.authorize(principal, "summary", mutation=False, handles_secret=False)
    assert not authorizer.authorize(
        principal, "profile.update", mutation=True, handles_secret=False
    )
    assert not authorizer.authorize_surface(principal, "administration")
    assert ADMINISTRATION_PERMISSION not in snapshot.machine_permissions["platform"]
    assert not HostAuthorizer(Permissions(raises=True)).authorize(
        principal, "summary", mutation=False, handles_secret=False
    )
    service = AuthenticatedPrincipal("automation", principal_type="service")
    assert not authorizer.authorize(service, "summary", mutation=False, handles_secret=False)


def test_credential_adapter_is_namespaced_write_only_and_reports_backend_readiness():
    backend = Credentials()
    adapter = CredentialStoreAdapter(backend)
    reference = adapter.store(
        target_type="ai_provider",
        target_id="provider-one",
        secret="synthetic-secret-value",
    )
    assert reference == SecretReference(
        "credential_store", "agent-josh/ai_provider/provider-one"
    )
    assert adapter.resolve(reference) == "synthetic-secret-value"
    assert adapter.resolve(SecretReference("credential_store", "other/provider-one")) is None
    assert adapter.resolve(SecretReference("env", "OPENAI_API_KEY")) is None
    assert adapter.available() is True
    backend.is_available = False
    assert adapter.available() is False


def test_permission_requirements_distinguish_read_write_secret_and_test_operations():
    assert HostAuthorizer.required_human_permissions(
        "summary", mutation=False, handles_secret=False
    ) == frozenset({SETTINGS_READ_PERMISSION})
    assert HostAuthorizer.required_human_permissions(
        "profile.update", mutation=True, handles_secret=False
    ) == frozenset({SETTINGS_WRITE_PERMISSION})
    assert HostAuthorizer.required_human_permissions(
        "providers.upsert", mutation=True, handles_secret=True
    ) == frozenset({SETTINGS_WRITE_PERMISSION, SETTINGS_SECRET_PERMISSION})
    assert HostAuthorizer.required_human_permissions(
        "providers.test", mutation=True, handles_secret=False
    ) == frozenset({SETTINGS_WRITE_PERMISSION, SETTINGS_TEST_PERMISSION})
