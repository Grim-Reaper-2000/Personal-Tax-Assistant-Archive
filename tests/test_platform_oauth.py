from __future__ import annotations

from io import BytesIO
from datetime import UTC, datetime, timedelta
import json
from urllib.error import HTTPError
from urllib.request import Request

from portal_watcher.configuration import (
    AppConfig,
    EnvironmentSecretStore,
    OneSourceTenant,
    PlatformOAuthMode,
    Region,
    SecretReference,
    sanitized_config_summary,
)
from portal_watcher.platform_oauth import (
    CLIENT_ASSERTION_TYPE,
    CLIENT_CREDENTIALS_GRANT,
    MAX_TOKEN_RESPONSE_BYTES,
    OAUTH_TOKEN_PATH,
    TOKEN_TIMEOUT_SECONDS,
    OneSourceClientAssertionTokenProvider,
    OneSourceScopedTokenProvider,
    PlatformOAuthError,
    PlatformTokenHttpResponse,
    SecretReferenceClientAssertionSource,
    SecretReferenceClientSecretSource,
    UrllibPlatformTokenHttpTransport,
)
from portal_watcher.settings_service import SettingsService


ASSERTION = "synthetic.signed.jwt"
CLIENT_SECRET = "synthetic-client-secret"
TOKEN = "synthetic-server-access-token"
SCOPES = (
    "urn:tr:onesource:auth:api:administration.entities",
    "urn:tr:onesourcetax:auth:client:NORTHSTAR",
)
GXJ_CLIENT_ID = "d2aGd8P7T0ZzD4puC9nHrlz4lZZF0rAE"


def _tenant(
    *,
    region: Region = Region.EMEA,
    mode: PlatformOAuthMode | None = PlatformOAuthMode.CLIENT_SECRET,
    tenant_id: str = "tenant-platform",
    client_id: str = "  consumer-key  ",
    secret_reference: str = "PTA_PLATFORM_CLIENT_SECRET",
) -> OneSourceTenant:
    return OneSourceTenant(
        id=tenant_id,
        label="Platform tenant",
        code="GXJ",
        region=region,
        client_id=client_id,
        client_secret_ref=SecretReference("env", secret_reference),
        client_assertion_ref=SecretReference("env", "PTA_PLATFORM_CLIENT_ASSERTION"),
        platform_oauth_mode=mode,
    )


class SecretSource:
    def __init__(self) -> None:
        self.calls = 0

    def configured(self, *, tenant) -> bool:
        return True

    def client_secret(self, *, tenant) -> str:
        self.calls += 1
        return CLIENT_SECRET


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


def _provider(*, transport=None, clock=None):
    secret_source = SecretSource()
    assertion_source = AssertionSource()
    return (
        OneSourceScopedTokenProvider(
            client_secret_source=secret_source,
            assertion_source=assertion_source,
            transport=transport,
            clock=clock,
        ),
        secret_source,
        assertion_source,
    )


def test_secret_and_assertion_are_first_class_modes_on_one_scoped_provider():
    transport = TokenTransport()
    provider, secret_source, assertion_source = _provider(transport=transport)
    secret_tenant = _tenant(mode=PlatformOAuthMode.CLIENT_SECRET)
    assertion_tenant = _tenant(mode=PlatformOAuthMode.CLIENT_ASSERTION)

    assert provider.access_token(tenant=secret_tenant, scopes=SCOPES) == TOKEN
    assert provider.access_token(tenant=assertion_tenant, scopes=SCOPES) == TOKEN
    assert len(transport.calls) == 2  # auth mode is part of the cache key
    secret_request, assertion_request = transport.calls
    common = {
        "grant_type": CLIENT_CREDENTIALS_GRANT,
        "client_id": "consumer-key",
        "scopes": ",".join(SCOPES),
    }
    assert secret_request == {
        "url": "https://api-emea.onesourcetax.com" + OAUTH_TOKEN_PATH,
        "body": {**common, "client_secret": CLIENT_SECRET},
        "timeout_seconds": TOKEN_TIMEOUT_SECONDS,
        "max_response_bytes": MAX_TOKEN_RESPONSE_BYTES,
    }
    assert assertion_request == {
        "url": "https://api-emea.onesourcetax.com" + OAUTH_TOKEN_PATH,
        "body": {
            **common,
            "client_assertion_type": CLIENT_ASSERTION_TYPE,
            "client_assertion": ASSERTION,
        },
        "timeout_seconds": TOKEN_TIMEOUT_SECONDS,
        "max_response_bytes": MAX_TOKEN_RESPONSE_BYTES,
    }
    assert secret_source.calls == 1
    assert assertion_source.calls == 1


def test_client_secret_transport_is_json_body_only_and_never_basic_auth():
    class Response:
        status = 200
        headers = {"Content-Type": "application/json"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _limit):
            return json.dumps({"access_token": TOKEN, "token_type": "Bearer"}).encode("utf-8")

    class Opener:
        def __init__(self):
            self.request: Request | None = None

        def open(self, request, timeout):
            self.request = request
            assert timeout == TOKEN_TIMEOUT_SECONDS
            return Response()

    opener = Opener()
    transport = UrllibPlatformTokenHttpTransport()
    transport._opener = opener
    body = {
        "grant_type": "client_credentials",
        "client_id": GXJ_CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "scopes": SCOPES[0],
    }
    response = transport.request_token(
        url="https://api-emea.onesourcetax.com/oauth2/v1/token",
        body=body,
        timeout_seconds=TOKEN_TIMEOUT_SECONDS,
        max_response_bytes=MAX_TOKEN_RESPONSE_BYTES,
    )
    assert response.status == 200
    assert opener.request is not None
    headers = {name.lower(): value for name, value in opener.request.header_items()}
    assert headers["content-type"] == "application/json"
    assert "authorization" not in headers
    assert json.loads(opener.request.data.decode("utf-8")) == body


def test_gxj_consumer_key_is_trimmed_before_the_emea_token_request():
    transport = TokenTransport()
    provider, _, _ = _provider(transport=transport)
    provider.access_token(
        tenant=_tenant(client_id=f"  {GXJ_CLIENT_ID}\t"),
        scopes=(SCOPES[0],),
    )
    assert transport.calls == [{
        "url": "https://api-emea.onesourcetax.com/oauth2/v1/token",
        "body": {
            "grant_type": "client_credentials",
            "client_id": GXJ_CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "scopes": "urn:tr:onesource:auth:api:administration.entities",
        },
        "timeout_seconds": TOKEN_TIMEOUT_SECONDS,
        "max_response_bytes": MAX_TOKEN_RESPONSE_BYTES,
    }]


def test_canonical_regional_origins_route_to_the_proven_token_path():
    expected = {
        Region.EMEA: "https://api-emea.onesourcetax.com",
        Region.AMER: "https://api.onesourcetax.com",
        Region.APAC: "https://api-apac.onesourcetax.com",
    }
    transport = TokenTransport()
    provider, _, _ = _provider(transport=transport)
    for index, (region, origin) in enumerate(expected.items()):
        tenant = _tenant(region=region, tenant_id=f"tenant-{index}")
        provider.access_token(tenant=tenant, scopes=(SCOPES[0],))
        assert transport.calls[-1]["url"] == origin + OAUTH_TOKEN_PATH


def test_cache_is_separated_by_scope_region_reference_and_expires_early():
    now = [datetime(2026, 8, 20, 12, 0, tzinfo=UTC)]
    transport = TokenTransport()
    provider, source, _ = _provider(transport=transport, clock=lambda: now[0])
    tenant = _tenant()
    provider.access_token(tenant=tenant, scopes=("scope-a",))
    provider.access_token(tenant=tenant, scopes=("scope-a",))
    provider.access_token(tenant=tenant, scopes=("scope-b",))
    provider.access_token(
        tenant=_tenant(secret_reference="PTA_ROTATED_PLATFORM_CLIENT_SECRET"),
        scopes=("scope-a",),
    )
    provider.access_token(
        tenant=_tenant(region=Region.APAC),
        scopes=("scope-a",),
    )
    provider.access_token(
        tenant=_tenant(tenant_id="tenant-other"),
        scopes=("scope-a",),
    )
    assert len(transport.calls) == 5
    assert source.calls == 5

    now[0] += timedelta(seconds=1740)
    provider.access_token(tenant=tenant, scopes=("scope-a",))
    assert len(transport.calls) == 6

    provider.clear_cache()
    provider.access_token(tenant=tenant, scopes=("scope-a",))
    assert len(transport.calls) == 7


def test_gxj_client_context_and_gfn_tenant_scope_have_separate_cache_entries():
    transport = TokenTransport()
    provider, source, _ = _provider(transport=transport)
    gfn = _tenant(tenant_id="gfn")
    gxj = _tenant(tenant_id="gxj")

    assert provider.access_token(tenant=gfn, scopes=(SCOPES[0],)) == TOKEN
    assert provider.access_token(tenant=gfn, scopes=(SCOPES[0],)) == TOKEN
    assert provider.access_token(tenant=gxj, scopes=SCOPES) == TOKEN

    assert source.calls == 2
    assert [call["body"]["scopes"] for call in transport.calls] == [
        "urn:tr:onesource:auth:api:administration.entities",
        "urn:tr:onesource:auth:api:administration.entities,urn:tr:onesourcetax:auth:client:NORTHSTAR",
    ]


def test_http_failures_map_to_safe_codes_without_remote_body_or_secret():
    cases = [
        (400, "oauth_request_rejected"),
        (401, "oauth_not_authorized"),
        (403, "oauth_not_authorized"),
        (429, "oauth_rate_limited"),
        (503, "oauth_service_unavailable"),
        (418, "oauth_request_failed"),
    ]
    for status, code in cases:
        transport = TokenTransport(
            PlatformTokenHttpResponse(status, "application/json", {"detail": CLIENT_SECRET})
        )
        provider, _, _ = _provider(transport=transport)
        try:
            provider.access_token(tenant=_tenant(), scopes=(SCOPES[0],))
        except PlatformOAuthError as error:
            assert str(error) == code
            assert CLIENT_SECRET not in str(error)
        else:
            raise AssertionError("OAuth HTTP failure must fail closed")


def test_invalid_scope_problem_retains_only_allow_listed_diagnostic():
    response = PlatformTokenHttpResponse(
        400,
        "application/problem+json",
        {
            "type": "https://developers.onesourcetax.com/errors/#invalid-scope",
            "detail": CLIENT_SECRET,
            "access_token": TOKEN,
        },
    )
    provider, _, _ = _provider(transport=TokenTransport(response))

    try:
        provider.access_token(tenant=_tenant(), scopes=(SCOPES[0],))
    except PlatformOAuthError as error:
        assert str(error) == "oauth_request_rejected"
        assert error.evidence() == {
            "httpStatus": 400,
            "classification": "invalid_scope",
            "detail": "One or more scopes provided in the request is invalid.",
        }
        encoded = json.dumps(error.evidence())
        assert CLIENT_SECRET not in encoded
        assert TOKEN not in encoded
    else:
        raise AssertionError("invalid-scope response must fail closed")


def test_http_transport_discards_remote_invalid_scope_body_values():
    remote = json.dumps(
        {
            "type": "https://developers.onesourcetax.com/errors/#invalid-scope",
            "detail": CLIENT_SECRET,
            "access_token": TOKEN,
        }
    ).encode("utf-8")

    class Opener:
        def open(self, request, timeout):
            raise HTTPError(
                request.full_url,
                400,
                "Bad Request",
                {"Content-Type": "application/problem+json"},
                BytesIO(remote),
            )

    transport = UrllibPlatformTokenHttpTransport()
    transport._opener = Opener()
    response = transport.request_token(
        url="https://api-emea.onesourcetax.com/oauth2/v1/token",
        body={
            "grant_type": "client_credentials",
            "client_id": GXJ_CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "scopes": SCOPES[0],
        },
        timeout_seconds=TOKEN_TIMEOUT_SECONDS,
        max_response_bytes=MAX_TOKEN_RESPONSE_BYTES,
    )

    assert response.status == 400
    assert response.body == {"classification": "invalid_scope"}
    assert CLIENT_SECRET not in json.dumps(response.body)
    assert TOKEN not in json.dumps(response.body)


def test_credential_and_transport_exceptions_cannot_echo_secret_material():
    class LeakySecretSource:
        def configured(self, *, tenant):
            return True

        def client_secret(self, *, tenant):
            raise RuntimeError(CLIENT_SECRET)

    provider = OneSourceScopedTokenProvider(
        client_secret_source=LeakySecretSource(),
        transport=TokenTransport(),
    )
    try:
        provider.access_token(tenant=_tenant(), scopes=(SCOPES[0],))
    except PlatformOAuthError as error:
        assert str(error) == "client_secret_unavailable"
        assert CLIENT_SECRET not in str(error)
    else:
        raise AssertionError("credential source errors must be bounded")

    class LeakyTransport:
        def request_token(self, **request):
            raise PlatformOAuthError(CLIENT_SECRET)

    provider, _, _ = _provider(transport=LeakyTransport())
    try:
        provider.access_token(tenant=_tenant(), scopes=(SCOPES[0],))
    except PlatformOAuthError as error:
        assert str(error) == "oauth_transport_failed"
        assert CLIENT_SECRET not in str(error)
    else:
        raise AssertionError("transport errors must be bounded")


def test_token_contract_rejects_non_bearer_duplicate_scopes_and_ambiguous_mode():
    transport = TokenTransport(
        PlatformTokenHttpResponse(200, "application/json", {"access_token": TOKEN, "token_type": "MAC"})
    )
    provider, _, _ = _provider(transport=transport)
    try:
        provider.access_token(tenant=_tenant(), scopes=(SCOPES[0],))
    except PlatformOAuthError as error:
        assert str(error) == "oauth_token_unavailable"
    else:
        raise AssertionError("non-bearer token must fail closed")
    try:
        provider.access_token(tenant=_tenant(), scopes=(SCOPES[0], SCOPES[0]))
    except PlatformOAuthError as error:
        assert str(error) == "oauth_scopes_invalid"
    else:
        raise AssertionError("duplicate scopes must fail closed")

    ambiguous = _tenant(mode=None)
    assert provider.configuration_blocker(tenant=ambiguous) == "oauth_auth_mode_required"


def test_secret_references_and_sanitized_configuration_are_write_only():
    tenant = _tenant()
    secrets = EnvironmentSecretStore(
        {
            "PTA_PLATFORM_CLIENT_SECRET": CLIENT_SECRET,
            "PTA_PLATFORM_CLIENT_ASSERTION": ASSERTION,
        }
    )
    secret_source = SecretReferenceClientSecretSource(secrets)
    assertion_source = SecretReferenceClientAssertionSource(secrets)
    assert secret_source.configured(tenant=tenant) is True
    assert secret_source.client_secret(tenant=tenant) == CLIENT_SECRET
    assert assertion_source.configured(tenant=tenant) is True
    assert assertion_source.client_assertion(tenant=tenant) == ASSERTION

    persisted = tenant.to_dict()
    assert persisted["platform_oauth_mode"] == "client_secret"
    assert persisted["client_secret_ref"] == {
        "kind": "env",
        "name": "PTA_PLATFORM_CLIENT_SECRET",
    }
    encoded = json.dumps(persisted)
    assert CLIENT_SECRET not in encoded
    assert ASSERTION not in encoded
    summary = sanitized_config_summary(AppConfig(tenants={tenant.id: tenant}), secrets)
    assert summary["tenants"][0]["client_secret_ref"] is None
    assert summary["tenants"][0]["client_assertion_ref"] is None
    assert summary["tenants"][0]["client_secret_configured"] is True
    assert summary["tenants"][0]["client_assertion_configured"] is True
    assert CLIENT_SECRET not in json.dumps(summary)
    assert ASSERTION not in json.dumps(summary)


def test_shared_settings_schema_exposes_both_platform_oauth_modes():
    class Store:
        def load(self):
            return AppConfig()

        def save(self, config):
            raise AssertionError("schema read must not write configuration")

    schema = SettingsService(Store(), EnvironmentSecretStore({})).schema()
    assert set(schema["platform_oauth_modes"]) == {"client_secret", "client_assertion"}


def test_assertion_compatibility_wrapper_and_configurable_token_path_remain_supported():
    transport = TokenTransport()
    provider = OneSourceClientAssertionTokenProvider(AssertionSource(), transport=transport)
    assert provider.access_token(
        tenant=_tenant(mode=PlatformOAuthMode.CLIENT_ASSERTION),
        scopes=(SCOPES[0],),
    ) == TOKEN

    custom = UrllibPlatformTokenHttpTransport(token_path="/deployment/oauth/token")
    try:
        custom.request_token(
            url="https://api-emea.onesourcetax.com/arbitrary",
            body={},
            timeout_seconds=1,
            max_response_bytes=100,
        )
    except PlatformOAuthError as error:
        assert str(error) == "oauth_token_url_invalid"
    else:
        raise AssertionError("arbitrary token URL must fail closed")

    try:
        OneSourceScopedTokenProvider(
            client_secret_source=SecretSource(),
            token_path="https://untrusted.example/token",
        )
    except PlatformOAuthError as error:
        assert str(error) == "oauth_token_path_invalid"
    else:
        raise AssertionError("token path must be a deployment-owned relative path")
