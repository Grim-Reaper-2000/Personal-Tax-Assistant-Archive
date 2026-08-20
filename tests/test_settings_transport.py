from __future__ import annotations

from dataclasses import replace

from portal_watcher.configuration import (
    AIProviderConfig,
    AppConfig,
    OneSourceTenant,
    ProviderType,
    Region,
    SecretReference,
)
from portal_watcher.settings_service import SettingsService
from portal_watcher.settings_transport import (
    SettingsAuthorizationError,
    SettingsTransport,
    SettingsTransportError,
)


class MemoryStore:
    def __init__(self, config: AppConfig | None = None):
        self.config = config or AppConfig()

    def load(self):
        return self.config

    def save(self, config):
        self.config = config


class MemorySecrets:
    def __init__(self):
        self.values = {}

    def resolve(self, reference):
        return self.values.get((reference.kind, reference.name))


class RecordingSecretSink:
    def __init__(self, secrets: MemorySecrets):
        self.secrets = secrets
        self.calls = []

    def store(self, *, target_type, target_id, secret):
        self.calls.append((target_type, target_id, secret))
        reference = SecretReference("credential_store", f"agent-josh/{target_type}/{target_id}")
        self.secrets.values[(reference.kind, reference.name)] = secret
        return reference


class Authorizer:
    def __init__(self, allowed=True):
        self.allowed = allowed
        self.calls = []

    def authorize(self, principal, operation, *, mutation, handles_secret):
        self.calls.append((principal, operation, mutation, handles_secret))
        return self.allowed


def _transport(*, allowed=True):
    store = MemoryStore()
    secrets = MemorySecrets()
    authorizer = Authorizer(allowed)
    sink = RecordingSecretSink(secrets)
    service = SettingsService(store, secrets)
    return SettingsTransport(service, authorizer, secret_sink=sink), store, secrets, authorizer, sink


def test_every_dispatch_crosses_host_authorizer():
    transport, _, _, authorizer, _ = _transport()
    transport.dispatch("onboarding.readiness", principal="user-1")
    assert authorizer.calls == [("user-1", "onboarding.readiness", False, False)]


def test_denied_operation_never_reaches_service():
    transport, store, _, _, _ = _transport(allowed=False)
    try:
        transport.dispatch("profile.update", principal="user-1", payload={"commander_name": "Josh"})
    except SettingsAuthorizationError as exc:
        assert "not authorized" in str(exc)
    else:
        raise AssertionError("authorization denial must fail closed")
    assert store.load().profile.commander_name is None


def test_provider_secret_is_written_out_of_band_and_not_returned():
    transport, store, _, _, sink = _transport()
    result = transport.dispatch(
        "providers.upsert",
        principal="user-1",
        payload={
            "id": "primary-openai",
            "label": "Primary OpenAI",
            "provider_type": "openai",
            "model": "configured-at-deployment",
            "enabled": True,
            "is_default": True,
            "secret": "super-secret-provider-value",
        },
    )
    assert sink.calls == [("ai_provider", "primary-openai", "super-secret-provider-value")]
    persisted = store.load().ai_providers["primary-openai"]
    assert persisted.secret_ref == SecretReference("credential_store", "agent-josh/ai_provider/primary-openai")
    assert "super-secret-provider-value" not in repr(result)
    assert result["secret_ref"] is None
    assert result["secret_reference_configured"] is True
    assert result["secret_configured"] is True


def test_tenant_secret_is_not_serialized_into_app_config():
    transport, store, _, _, _ = _transport()
    result = transport.dispatch(
        "tenants.upsert",
        principal="admin",
        payload={
            "id": "emea-primary",
            "label": "EMEA primary",
            "code": "EMEA",
            "region": "EMEA",
            "client_id": "public-client-id",
            "is_default": True,
            "secret": "tenant-secret-value",
        },
    )
    tenant = store.load().tenants["emea-primary"]
    assert tenant.api_base_url == "https://api-emea.onesourcetax.com"
    assert "tenant-secret-value" not in repr(store.load().to_dict())
    assert result["client_secret_ref"] is None
    assert result["client_secret_configured"] is True


def test_secret_submission_fails_closed_without_secret_sink():
    store = MemoryStore()
    secrets = MemorySecrets()
    transport = SettingsTransport(SettingsService(store, secrets), Authorizer(), secret_sink=None)
    try:
        transport.dispatch(
            "providers.upsert",
            principal="user-1",
            payload={
                "id": "provider-one",
                "label": "Provider one",
                "provider_type": "openai",
                "model": "model",
                "secret": "value",
            },
        )
    except SettingsTransportError as exc:
        assert "secret storage is not configured" in str(exc)
    else:
        raise AssertionError("raw secrets must not fall through to configuration")
    assert not store.load().ai_providers


def test_route_resolution_uses_existing_backend_semantics():
    store = MemoryStore(
        AppConfig(
            tenants={
                "emea-primary": OneSourceTenant(
                    id="emea-primary",
                    label="EMEA primary",
                    code="EMEA",
                    region=Region.EMEA,
                    is_default=True,
                    client_manager_enabled=True,
                )
            }
        )
    )
    secrets = MemorySecrets()
    transport = SettingsTransport(SettingsService(store, secrets), Authorizer())
    result = transport.dispatch(
        "product_routes.resolve",
        principal="user-1",
        payload={"product": "corporate_tax"},
    )
    assert result["source"] == "global_default"
    assert result["tenant"]["api_base_url"] == "https://api-emea.onesourcetax.com"
    assert result["client_manager"]["effective_discovery_mode"] == "native"


def test_contract_exposes_secret_and_authorization_boundaries():
    contract = SettingsTransport.contract()
    assert contract["contract_name"] == "agent_josh_settings_transport"
    assert contract["contract_version"] == 1
    assert contract["secret_is_write_only"] is True
    assert contract["authorization_is_host_owned"] is True
    provider = next(item for item in contract["operations"] if item["name"] == "providers.upsert")
    assert provider == {"name": "providers.upsert", "mutation": True, "handles_secret": True}
