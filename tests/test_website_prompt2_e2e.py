from __future__ import annotations

import io
import json

from portal_watcher.configuration import AppConfig
from portal_watcher.settings_service import SettingsService
from portal_watcher.settings_transport import SettingsTransport
from portal_watcher.website_host import WEBSITE_HOST_CONTRACT, WebsiteHost
from portal_watcher.website_security import (
    CsrfProtector,
    PermissionSettingsAuthorizer,
    SecretStoreSink,
    SessionAuthenticator,
    SessionRecord,
)


class ConfigStore:
    def __init__(self):
        self.config = AppConfig()

    def load(self):
        return self.config

    def save(self, config):
        self.config = config


class SecretManager:
    def __init__(self):
        self.values = {}
        self.writes = []

    def put(self, *, namespace, name, secret):
        reference_name = f"{namespace}/{name}"
        self.writes.append((namespace, name, secret))
        self.values[("credential_store", reference_name)] = secret
        return reference_name

    def resolve(self, reference):
        return self.values.get((reference.kind, reference.name))


class Sessions:
    def __init__(self, record):
        self.record = record

    def get(self, session_id):
        return self.record if session_id == self.record.session_id else None


def _request(app, path, payload):
    body = json.dumps(payload).encode("utf-8")
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": path,
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/json",
        "HTTP_COOKIE": "agent_josh_session=session-1",
        "HTTP_X_CSRF_TOKEN": "csrf-1",
        "HTTP_X_AGENT_JOSH_CONTRACT": WEBSITE_HOST_CONTRACT,
        "wsgi.input": io.BytesIO(body),
    }
    response = {}

    def start_response(status, headers):
        response["status"] = status
        response["headers"] = dict(headers)

    response["body"] = b"".join(app(environ, start_response))
    return response


def _app(*, permissions=None):
    if permissions is None:
        permissions = frozenset({"settings:read", "settings:write", "settings:secrets"})
    config_store = ConfigStore()
    secrets = SecretManager()
    sessions = Sessions(
        SessionRecord(
            "session-1",
            "user-1",
            "csrf-1",
            frozenset(permissions),
        )
    )
    service = SettingsService(config_store, secrets)
    transport = SettingsTransport(
        service,
        PermissionSettingsAuthorizer(),
        secret_sink=SecretStoreSink(secrets),
    )
    host = WebsiteHost(
        transport,
        SessionAuthenticator(sessions),
        csrf_protector=CsrfProtector(sessions),
    )
    return host, config_store, secrets


def test_provider_secret_crosses_real_host_transport_service_boundary_without_echo():
    app, config_store, secrets = _app()
    raw_secret = "synthetic-provider-secret"
    response = _request(
        app,
        "/api/settings/providers.upsert",
        {
            "id": "primary-openai",
            "label": "Primary OpenAI",
            "provider_type": "openai",
            "model": "configured-at-deployment",
            "enabled": True,
            "is_default": True,
            "secret": raw_secret,
        },
    )

    rendered = response["body"].decode("utf-8")
    payload = json.loads(rendered)
    assert response["status"] == "200 OK"
    assert raw_secret not in rendered
    assert payload["secret_ref"] is None
    assert payload["secret_reference_configured"] is True
    assert payload["secret_configured"] is True

    persisted = config_store.load().ai_providers["primary-openai"]
    assert persisted.secret_ref.kind == "credential_store"
    assert persisted.secret_ref.name == "agent-josh/ai_provider/primary-openai"
    assert raw_secret not in repr(config_store.load().to_dict())
    assert secrets.writes == [
        ("agent-josh", "ai_provider/primary-openai", raw_secret)
    ]


def test_persona_payload_cannot_elevate_server_side_permissions():
    app, config_store, _ = _app(permissions=frozenset({"settings:read"}))
    response = _request(
        app,
        "/api/settings/profile.update",
        {
            "commander_name": "Josh",
            "persona": "administrator",
        },
    )
    assert response["status"] == "400 Bad Request"
    assert config_store.load().profile.commander_name is None
