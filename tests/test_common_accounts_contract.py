import pytest

import request_context
import tools.onesource_platform as platform


@pytest.fixture(autouse=True)
def _reset_context():
    request_context.set_structured_context({})
    platform._accounts_token_cache.clear()
    yield
    request_context.set_structured_context({})
    platform._accounts_token_cache.clear()


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.text = "json"
        self.request = object()

    @property
    def is_success(self):
        return 200 <= self.status_code < 300

    def json(self):
        return self._payload

    def raise_for_status(self):
        if not self.is_success:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeAsyncClient:
    calls = []
    responses = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, **kwargs):
        type(self).calls.append((url, kwargs))
        return type(self).responses.pop(0)


def _install_http(monkeypatch, responses):
    FakeAsyncClient.calls = []
    FakeAsyncClient.responses = list(responses)
    monkeypatch.setattr("tools.common_accounts_contract.httpx.AsyncClient", FakeAsyncClient)


def _install_cfg(monkeypatch):
    cfg = {
        "base_url": "https://api-emea.onesourcetax.com",
        "admin_scope": "urn:tr:onesource:auth:api:administration.accounts",
    }
    monkeypatch.setattr(platform, "_cfg", lambda product="platform": cfg)
    monkeypatch.setattr(platform._tc, "resolve_product_credentials", lambda cfg, product: ("app-id", "secret"))
    monkeypatch.setattr(platform, "_coa_base", lambda: "https://api-emea.onesourcetax.com/administration/accounts/v1/charts-of-accounts")


@pytest.mark.anyio
async def test_sync_prediction_uses_public_api_exact_body_and_explicit_client_context(monkeypatch):
    _install_cfg(monkeypatch)
    request_context.set_structured_context({
        "client_manager": {"client_id": 321, "client_number": "MCG001"}
    })
    _install_http(monkeypatch, [
        FakeResponse({"access_token": "token"}),
        FakeResponse({"success_count": 2, "failure_count": 0, "skipped_count": 0}),
    ])

    result = await platform.onesource_predict_account_hierarchy("chart-1", ["1000", "2000"])

    token_url, token_kwargs = FakeAsyncClient.calls[0]
    assert token_url == "https://api-emea.onesourcetax.com/oauth2/v1/token"
    assert token_kwargs["data"]["scopes"] == (
        "urn:tr:onesource:auth:api:administration.accounts,"
        "urn:tr:onesourcetax:auth:client:321"
    )
    assert "scope" not in token_kwargs["data"]

    url, kwargs = FakeAsyncClient.calls[1]
    assert url == (
        "https://api-emea.onesourcetax.com/administration/accounts/v1/charts-of-accounts/"
        "chart-1/accounts/predictions"
    )
    assert kwargs["json"] == {"code": ["1000", "2000"]}
    assert kwargs["headers"]["X-ONESOURCE-Client-Id"] == "321"
    assert kwargs["headers"]["X-ONESOURCE-Client-Number"] == "MCG001"
    assert result["success_count"] == 2


@pytest.mark.anyio
async def test_sync_prediction_without_client_context_uses_product_scope_only(monkeypatch):
    _install_cfg(monkeypatch)
    _install_http(monkeypatch, [
        FakeResponse({"access_token": "token"}),
        FakeResponse({"success_count": 1}),
    ])

    await platform.onesource_predict_account_hierarchy("chart-1", ["1000"])

    assert FakeAsyncClient.calls[0][1]["data"]["scopes"] == "urn:tr:onesource:auth:api:administration.accounts"
    headers = FakeAsyncClient.calls[1][1]["headers"]
    assert "X-ONESOURCE-Client-Id" not in headers
    assert "X-ONESOURCE-Client-Number" not in headers


@pytest.mark.anyio
async def test_sync_prediction_enforces_documented_100_account_limit(monkeypatch):
    _install_cfg(monkeypatch)
    _install_http(monkeypatch, [])

    result = await platform.onesource_predict_account_hierarchy("chart-1", [str(i) for i in range(101)])

    assert "at most 100" in result["error"]
    assert FakeAsyncClient.calls == []


@pytest.mark.anyio
async def test_async_job_uses_public_endpoint_without_body_or_undocumented_client_headers(monkeypatch):
    _install_cfg(monkeypatch)
    request_context.set_structured_context({
        "client_manager": {"client_id": 321, "client_number": "MCG001"}
    })
    _install_http(monkeypatch, [
        FakeResponse({"access_token": "token"}),
        FakeResponse({"id": "job-7"}),
    ])

    result = await platform.onesource_predict_account_hierarchy_job("chart-1")

    url, kwargs = FakeAsyncClient.calls[1]
    assert url.endswith("/chart-1/accounts/predictions/job")
    assert "json" not in kwargs and "data" not in kwargs
    assert "X-ONESOURCE-Client-Id" not in kwargs["headers"]
    assert "X-ONESOURCE-Client-Number" not in kwargs["headers"]
    assert result == {"id": "job-7"}


@pytest.mark.anyio
async def test_approve_hierarchy_uses_documented_public_endpoint_and_client_headers(monkeypatch):
    _install_cfg(monkeypatch)
    request_context.set_structured_context({"client": {
        "client_manager_id": "44", "client_manager_number": "CLIENT44"
    }})
    _install_http(monkeypatch, [
        FakeResponse({"access_token": "token"}),
        FakeResponse({"code": "1000", "status": "approved"}),
    ])

    result = await platform.onesource_approve_account_hierarchy("chart-1", "1000")

    url, kwargs = FakeAsyncClient.calls[1]
    assert url.endswith("/chart-1/accounts/1000/approve-hierarchy")
    assert kwargs["headers"]["X-ONESOURCE-Client-Id"] == "44"
    assert kwargs["headers"]["X-ONESOURCE-Client-Number"] == "CLIENT44"
    assert result["status"] == "approved"


def test_runtime_descriptions_no_longer_advertise_private_browser_prediction_route():
    by_name = {tool["name"]: tool for tool in platform.TOOLS}
    assert "public ONESOURCE Common Accounts API" in by_name["onesource_predict_account_hierarchy"]["description"]
    assert "public Common Accounts" in by_name["onesource_predict_account_hierarchy_job"]["description"]
