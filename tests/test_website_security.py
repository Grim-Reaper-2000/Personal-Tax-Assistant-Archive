from __future__ import annotations

from portal_watcher.website_security import (
    CsrfProtector,
    HostPrincipal,
    PermissionSettingsAuthorizer,
    SecretStoreSink,
    SessionAuthenticator,
    SessionRecord,
)


class Sessions:
    def __init__(self, *records):
        self.records = {record.session_id: record for record in records}

    def get(self, session_id):
        return self.records.get(session_id)


class Secrets:
    def __init__(self):
        self.writes = []

    def put(self, *, namespace, name, secret):
        self.writes.append((namespace, name, secret))
        return f"{namespace}/{name}"


def test_session_authenticator_uses_opaque_cookie_and_server_side_state():
    store = Sessions(SessionRecord("session-1", "user-1", "csrf-1", frozenset({"settings:read"})))
    authenticator = SessionAuthenticator(store)
    principal = authenticator.authenticate({"HTTP_COOKIE": "other=x; agent_josh_session=session-1"})
    assert principal == HostPrincipal("user-1", "session-1", frozenset({"settings:read"}))
    assert authenticator.authenticate({"HTTP_COOKIE": "agent_josh_session=missing"}) is None


def test_inactive_session_fails_closed():
    store = Sessions(SessionRecord("session-1", "user-1", "csrf-1", active=False))
    assert SessionAuthenticator(store).authenticate({"HTTP_COOKIE": "agent_josh_session=session-1"}) is None


def test_csrf_is_bound_to_the_authenticated_server_side_session():
    record = SessionRecord("session-1", "user-1", "csrf-1")
    store = Sessions(record)
    principal = HostPrincipal("user-1", "session-1")
    protector = CsrfProtector(store)
    assert protector.validate({"HTTP_X_CSRF_TOKEN": "csrf-1"}, principal) is True
    assert protector.validate({"HTTP_X_CSRF_TOKEN": "wrong"}, principal) is False
    assert protector.validate({}, principal) is False
    assert protector.validate({"HTTP_X_CSRF_TOKEN": "csrf-1"}, HostPrincipal("other", "session-1")) is False


def test_settings_authorizer_separates_read_write_and_secret_permissions():
    authorizer = PermissionSettingsAuthorizer()
    reader = HostPrincipal("u", "s", frozenset({"settings:read"}))
    writer = HostPrincipal("u", "s", frozenset({"settings:read", "settings:write"}))
    secret_writer = HostPrincipal(
        "u", "s", frozenset({"settings:read", "settings:write", "settings:secrets"})
    )
    assert authorizer.authorize(reader, "summary", mutation=False, handles_secret=False)
    assert not authorizer.authorize(reader, "profile.update", mutation=True, handles_secret=False)
    assert authorizer.authorize(writer, "profile.update", mutation=True, handles_secret=False)
    assert not authorizer.authorize(writer, "providers.upsert", mutation=True, handles_secret=True)
    assert authorizer.authorize(secret_writer, "providers.upsert", mutation=True, handles_secret=True)
    assert not authorizer.authorize({"persona": "administrator"}, "summary", mutation=False, handles_secret=False)


def test_secret_store_sink_is_write_only_and_returns_only_a_reference():
    secrets = Secrets()
    sink = SecretStoreSink(secrets)
    reference = sink.store(target_type="ai_provider", target_id="provider-1", secret="synthetic-secret")
    assert reference.kind == "credential_store"
    assert reference.name == "agent-josh/ai_provider/provider-1"
    assert secrets.writes == [("agent-josh", "ai_provider/provider-1", "synthetic-secret")]
    assert not hasattr(sink, "resolve")
