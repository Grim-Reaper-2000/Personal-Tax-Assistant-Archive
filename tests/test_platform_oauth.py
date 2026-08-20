from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json

from portal_watcher.configuration import (
    EnvironmentSecretStore,
    OneSourceTenant,
    Region,
    SecretReference,
    sanitized_config_summary,
    AppConfig,
)
from portal_watcher.platform_oauth import (
    CLIENT_ASSERTION_TYPE,
    CLIENT_CREDENTIALS_GRANT,
    MAX_TOKEN_RESPONSE_BYTES,
    OAUTH_TOKEN_PATH,
    TOKEN_TIMEOUT_SECONDS,
    OneSourceClientAssertionTokenProvider,
    PlatformOAuthError,
    PlatformTokenHttpResponse,
    SecretReferenceClientAssertionSource,
    UrllibPlatformTokenHttpTransport,
)


ASSERTION = "signed.jwt.assertion"
TOKEN = "server-access-token"


def _tenant() -> OneSourceTenant:
    return OneSourceTenant(
        id="tenant-emea",
        label="Tenant EMEA",
        code="GXJ",
        region=Region.EMEA,
        client_id="consumer-key",
        client_assertion_ref=SecretReference("env", "PTA_PLATFORM_CLIENT_ASSERTION"),
    )


class AssertionSource:
    def __init__(self) -> None:
        self.calls = 0

    def configured(self, *, tenant) -> bool:
        return True

    def client_assertion(self, *, tenant) -> str:
        self.calls += 1
        return ASSERTION


class TokenTransport:
    def __init__(self, response=None) -> None:
        self.calls = []
        self.response = response or PlatformTokenHttpResponse(
            200,
            "application/json; charset=utf-8",
            {"access_token": TOKEN, "token_type": "Bearer", "expires_in": "1800"},
        )

    def request_token(self, **request):
        self.calls.append(dict(request))
        return self.response


def test_client_assertion_provider_posts_only_documented_fields_and_reuses_bounded_cache():
    now = [datetime(2026, 8, 20, 12, 0, tzinfo=UTC)]
    source = AssertionSource()
    transport = TokenTransport()
    provider = OneSourceClientAssertionTokenProvider(
        source,
        transport=transport,
        clock=lambda: now[0],
    )
    scopes = (
        "urn:tr:onesource:auth:api:administration.entities",
        "urn:tr:onesource:auth:account:GXJ",
        "urn:tr:onesource:auth:client:42",
    )

    assert provider.configured(tenant=_tenant()) is True
    assert provider.access_token(tenant=_tenant(), scopes=scopes) == TOKEN
    assert provider.access_token(tenant=_tenant(), scopes=scopes) == TOKEN
    assert source.calls == 1
    assert len(transport.calls) == 1
    request = transport.calls[0]
    assert request == {
        "url": "https://api-emea.onesourcetax.com" + OAUTH_TOKEN_PATH,
        "body": {
            "grant_type": CLIENT_CREDENTIALS_GRANT,
            "client_id": "consumer-key",
            "client_assertion_type": CLIENT_ASSERTION_TYPE,
            "client_assertion": ASSERTION,
            "scopes": ",".join(scopes),
        },
        "timeout_seconds": TOKEN_TIMEOUT_SECONDS,
        "max_response_bytes": MAX_TOKEN_RESPONSE_BYTES,
    }

    now[0] += timedelta(seconds=1740)
    assert provider.access_token(tenant=_tenant(), scopes=scopes) == TOKEN
    assert source.calls == 2
    assert len(transport.calls) == 2


def test_cache_is_scope_bound_and_can_be_cleared():
    source = AssertionSource()
    transport = TokenTransport()
    provider = OneSourceClientAssertionTokenProvider(source, transport=transport)
    provider.access_token(tenant=_tenant(), scopes=("scope-a",))
    provider.access_token(tenant=_tenant(), scopes=("scope-b",))
    provider.clear_cache()
    provider.access_token(tenant=_tenant(), scopes=("scope-a",))
    assert len(transport.calls) == 3


def test_http_failures_map_to_safe_codes_without_remote_body():
    cases = [(400, "oauth_request_rejected"), (401, "oauth_not_authorized"),
             (403, "oauth_not_authorized"), (429, "oauth_rate_limited"),
             (503, "oauth_service_unavailable"), (418, "oauth_request_failed")]
    for status, code in cases:
        provider = OneSourceClientAssertionTokenProvider(
            AssertionSource(),
            transport=TokenTransport(
                PlatformTokenHttpResponse(status, "application/json", {"detail": ASSERTION})
            ),
        )
        try:
            provider.access_token(tenant=_tenant(), scopes=("scope-a",))
        except PlatformOAuthError as error:
            assert str(error) == code
            assert ASSERTION not in str(error)
        else:
            raise AssertionError("OAuth HTTP failure must fail closed")


def test_token_contract_rejects_non_bearer_and_duplicate_scopes():
    provider = OneSourceClientAssertionTokenProvider(
        AssertionSource(),
        transport=TokenTransport(
            PlatformTokenHttpResponse(200, "application/json", {"access_token": TOKEN, "token_type": "MAC"})
        ),
    )
    try:
        provider.access_token(tenant=_tenant(), scopes=("scope-a",))
    except PlatformOAuthError as error:
        assert str(error) == "oauth_token_unavailable"
    else:
        raise AssertionError("non-bearer token must fail closed")
    try:
        provider.access_token(tenant=_tenant(), scopes=("scope-a", "scope-a"))
    except PlatformOAuthError as error:
        assert str(error) == "oauth_scopes_invalid"
    else:
        raise AssertionError("duplicate scopes must fail closed")


def test_secret_reference_source_and_sanitized_configuration_are_write_only():
    tenant = _tenant()
    source = SecretReferenceClientAssertionSource(
        EnvironmentSecretStore({"PTA_PLATFORM_CLIENT_ASSERTION": ASSERTION})
    )
    assert source.configured(tenant=tenant) is True
    assert source.client_assertion(tenant=tenant) == ASSERTION

    persisted = tenant.to_dict()
    assert persisted["client_assertion_ref"] == {
        "kind": "env",
        "name": "PTA_PLATFORM_CLIENT_ASSERTION",
    }
    encoded = json.dumps(persisted)
    assert ASSERTION not in encoded
    summary = sanitized_config_summary(
        AppConfig(tenants={tenant.id: tenant}),
        EnvironmentSecretStore({"PTA_PLATFORM_CLIENT_ASSERTION": ASSERTION}),
    )
    assert summary["tenants"][0]["client_assertion_ref"] is None
    assert summary["tenants"][0]["client_assertion_reference_configured"] is True
    assert summary["tenants"][0]["client_assertion_configured"] is True
    assert ASSERTION not in json.dumps(summary)


def test_token_transport_rejects_any_noncanonical_url_before_network():
    transport = UrllibPlatformTokenHttpTransport()
    try:
        transport.request_token(
            url="https://api-emea.onesourcetax.com/arbitrary",
            body={},
            timeout_seconds=1,
            max_response_bytes=100,
        )
    except PlatformOAuthError as error:
        assert str(error) == "oauth_token_url_invalid"
    else:
        raise AssertionError("arbitrary token URL must fail closed")
