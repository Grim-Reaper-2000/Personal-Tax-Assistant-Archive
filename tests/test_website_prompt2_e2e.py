from __future__ import annotations

from datetime import UTC, datetime
import io
import json

from portal_watcher.configuration import AppConfig
from portal_watcher.settings_service import SettingsService
from portal_watcher.settings_transport import SettingsTransport
from portal_watcher.website_host import WEBSITE_HOST_CONTRACT, WebsiteHost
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

ORIGIN = "https://agent-josh.example.test"
SESSION_ID = "s" * 32
CSRF_TOKEN = "c" * 32
ALL_PERMISSIONS = frozenset(
    {
        SETTINGS_READ_PERMISSION,
        SETTINGS_WRITE_PERMISSION,
        SETTINGS_SECRET_PERMISSION,
        SETTINGS_TEST_PERMISSION,
        ADMINISTRATION_PERMISSION,
    }
)


class ConfigStore:
    def __init__(self):
        self.config = AppConfig()

    def load(self):
        return self.config

    def save(self, config):
        self.config = config


class CredentialBackend:
    def __init__(self, *, raises=False):
        self.values = {}
        self.writes = []
        self.raises = raises

    def available(self):
        return not self.raises

    def put(self, name, secret):
        if self.raises:
            raise RuntimeError(f"failed to store {name}: {secret}")
        self.values[name] = secret
        self.writes.append((name, secret))

    def resolve(self, name):
        return self.values.get(name)


class Sessions:
    def __init__(self, record):
        self.record = record

    def resolve(self, session_id):
        return self.record if session_id == self.record.session_id else None


class Permissions:
    def __init__(self, values):
        self.values = frozenset(values)

    def permissions_for(self, principal):
        return PermissionSnapshot(self.values)


def _app(*, permissions=ALL_PERMISSIONS, backend=None):
    config_store = ConfigStore()
    credential_backend = backend or CredentialBackend()
    credentials = CredentialStoreAdapter(credential_backend)
    authorizer = HostAuthorizer(Permissions(permissions))
    service = SettingsService(config_store, credentials)
    transport = SettingsTransport(service, authorizer, secret_sink=credentials)
    session = SessionRecord(
        SESSION_ID,
        AuthenticatedPrincipal("user-1"),
        CSRF_TOKEN,
        datetime(2027, 1, 1, tzinfo=UTC),
    )
    authenticator = SessionAuthenticator(
        Sessions(session),
        allowed_origins=(ORIGIN,),
        clock=lambda: datetime(2026, 8, 20, tzinfo=UTC),
    )
    return WebsiteHost(transport, authenticator, authorizer), config_store, credential_backend


def _request(app, operation, payload=None, *, origin=ORIGIN):
    body = json.dumps(payload or {}).encode("utf-8")
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": f"/api/settings/{operation}",
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/json",
        "HTTP_COOKIE": f"__Host-agent-josh-session={SESSION_ID}",
        "HTTP_X_CSRF_TOKEN": CSRF_TOKEN,
        "HTTP_ORIGIN": origin,
        "HTTP_X_AGENT_JOSH_CONTRACT": WEBSITE_HOST_CONTRACT,
        "wsgi.input": io.BytesIO(body),
    }
    response = {}

    def start_response(status, headers):
        response["status"] = status
        response["headers"] = dict(headers)

    response["body"] = b"".join(app(environ, start_response))
    response["json"] = json.loads(response["body"])
    return response


def test_provider_secret_crosses_host_transport_service_boundary_without_echo():
    app, config_store, backend = _app()
    raw_secret = "synthetic-provider-secret"
    response = _request(
        app,
        "providers.upsert",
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
    assert response["status"] == "200 OK"
    assert raw_secret not in rendered
    assert response["json"]["secret_ref"] is None
    assert response["json"]["secret_configured"] is True
    persisted = config_store.load().ai_providers["primary-openai"]
    assert persisted.secret_ref.name == "agent-josh/ai_provider/primary-openai"
    assert backend.writes == [
        ("agent-josh/ai_provider/primary-openai", raw_secret)
    ]


def test_backend_derives_onesource_origin_and_rejects_conflicting_origin():
    app, config_store, _ = _app()
    valid = _request(
        app,
        "tenants.upsert",
        {
            "id": "emea-primary",
            "label": "EMEA primary",
            "code": "EMEA",
            "region": "EMEA",
            "is_default": True,
            "secret": "synthetic-tenant-secret",
        },
    )
    assert valid["status"] == "200 OK"
    assert valid["json"]["api_base_url"] == "https://api-emea.onesourcetax.com"
    assert valid["json"]["api_base_url_editable"] is False
    conflict = _request(
        app,
        "tenants.upsert",
        {
            "id": "amer-conflict",
            "label": "AMER conflict",
            "code": "AMER",
            "region": "AMER",
            "api_base_url": "https://api-emea.onesourcetax.com",
        },
    )
    assert conflict["status"] == "400 Bad Request"
    assert conflict["json"]["error"]["code"] == "invalid_request"
    assert "amer-conflict" not in config_store.load().tenants


def test_client_manager_resolution_remains_product_specific():
    app, _, _ = _app()
    tenant = _request(
        app,
        "tenants.upsert",
        {
            "id": "emea-primary",
            "label": "EMEA primary",
            "code": "EMEA",
            "region": "EMEA",
            "is_default": True,
            "client_manager_enabled": True,
        },
    )
    assert tenant["status"] == "200 OK"
    corporate = _request(
        app,
        "product_routes.set",
        {
            "product": "corporate_tax",
            "tenant_id": "emea-primary",
            "client_manager_support": "supported",
            "discovery_mode": "client_manager",
        },
    )
    assert corporate["json"]["client_manager"]["effective_discovery_mode"] == "client_manager"
    osr = _request(
        app,
        "product_routes.set",
        {
            "product": "statutory_reporting",
            "tenant_id": "emea-primary",
            "client_manager_support": "unsupported",
            "discovery_mode": "native",
        },
    )
    assert osr["json"]["client_manager"]["tenant_enabled"] is True
    assert osr["json"]["client_manager"]["product_support"] == "unsupported"
    assert osr["json"]["client_manager"]["effective_discovery_mode"] == "native"


def test_optional_highq_secret_remains_write_only_and_non_blocking():
    app, _, backend = _app()
    secret = "synthetic-highq-secret"
    response = _request(
        app,
        "highq.upsert",
        {
            "id": "highq-primary",
            "label": "HighQ primary",
            "base_url": "https://highq.example.test",
            "site_id": "site-one",
            "is_default": True,
            "secret": secret,
        },
    )
    assert response["status"] == "200 OK"
    assert backend.values["agent-josh/highq/highq-primary"] == secret
    assert secret not in response["body"].decode("utf-8")
    readiness = _request(app, "onboarding.readiness")
    assert readiness["json"]["highq"]["optional"] is True
    assert readiness["json"]["setup_complete"] is False


def test_persona_cannot_elevate_permissions_and_internal_errors_are_safe():
    denied, config_store, _ = _app(permissions={SETTINGS_READ_PERMISSION})
    response = _request(
        denied,
        "profile.update",
        {"commander_name": "Josh", "persona": "administrator"},
    )
    assert response["status"] == "403 Forbidden"
    assert response["json"]["error"]["code"] == "authorization_required"
    assert config_store.load().profile.commander_name is None

    secret = "synthetic-super-secret-value"
    failing, _, _ = _app(backend=CredentialBackend(raises=True))
    response = _request(
        failing,
        "providers.upsert",
        {
            "id": "provider-one",
            "label": "Provider one",
            "provider_type": "openai",
            "model": "model",
            "secret": secret,
        },
    )
    assert response["status"] == "500 Internal Server Error"
    assert response["json"]["error"]["code"] == "internal_error"
    assert secret not in response["body"].decode("utf-8")
