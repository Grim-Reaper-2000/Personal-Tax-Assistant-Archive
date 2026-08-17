import httpx
import pytest

import request_context
from tools import onesource
from tools.onesource_oauth_contract import compose_scopes


def _resolved_oct_context(client_id: str | None, *, mode: str = "required") -> dict:
    return {
        "product": "oct",
        "tenant": {"id": "firm-emea"},
        "client_manager": {
            "mode": mode,
            "configured": True,
            "client": {"id": client_id, "number": "NORTHSTAR"} if client_id else None,
            "source": "configured",
        },
        "readiness": {"status": "ready" if client_id or mode == "not_used" else "missing_information"},
    }


def test_firm_oct_uses_documented_dataset_path_and_client_oauth_scope(monkeypatch):
    request_context.set_structured_context({})
    request_context.set_resolved_product_context("oct", _resolved_oct_context("cm-client-17"))
    monkeypatch.setattr(
        onesource,
        "_cfg",
        lambda product="oct": {
            "base": "https://api-emea.onesourcetax.com",
            "oct_id": "machine-app",
            "oct_secret": "secret",
            "oct_scope": "urn:tr:onesource:auth:api:corporatetax",
            "sr_id": "",
            "sr_secret": "",
            "sr_scope": "",
        },
    )

    scope, client_id = onesource._oct_effective_scope()

    assert onesource._oct_datasets_path() == "datasets"
    assert client_id == "cm-client-17"
    assert scope == (
        "urn:tr:onesource:auth:api:corporatetax,"
        "urn:tr:onesourcetax:auth:client:cm-client-17"
    )


def test_scope_composer_matches_onesource_oauth_openapi_contract():
    assert compose_scopes("product-scope", "1234") == (
        "product-scope,urn:tr:onesourcetax:auth:client:1234"
    )
    assert compose_scopes("product-scope") == "product-scope"


def test_oct_scope_does_not_substitute_product_mapping_identifier(monkeypatch):
    request_context.set_structured_context({})
    resolved = _resolved_oct_context("cm-client-17")
    resolved["client_manager"]["product_mapping"] = {
        "ssoAppId": "oct-product-app",
        "accountNumber": "oct-account-41",
        "subClientId": "oct-native-92",
    }
    request_context.set_resolved_product_context("oct", resolved)
    monkeypatch.setattr(
        onesource,
        "_cfg",
        lambda product="oct": {
            "oct_scope": "urn:tr:onesource:auth:api:corporatetax",
        },
    )

    scope, client_id = onesource._oct_effective_scope()

    assert client_id == "cm-client-17"
    assert scope.endswith(":cm-client-17")
    assert "oct-native-92" not in scope
    assert "oct-account-41" not in scope


def test_supported_client_manager_capability_does_not_make_client_mandatory(monkeypatch):
    request_context.set_structured_context({})
    request_context.set_resolved_product_context(
        "oct", _resolved_oct_context(None, mode="supported")
    )
    monkeypatch.setattr(
        onesource,
        "_cfg",
        lambda product="oct": {
            "oct_scope": "urn:tr:onesource:auth:api:corporatetax",
        },
    )

    scope, client_id = onesource._oct_effective_scope()

    assert client_id == ""
    assert scope == "urn:tr:onesource:auth:api:corporatetax"


@pytest.mark.anyio
async def test_oct_token_cache_is_separated_by_client_context(monkeypatch):
    request_context.set_structured_context({})
    monkeypatch.setattr(
        onesource,
        "_cfg",
        lambda product="oct": {
            "base": "https://api-emea.onesourcetax.com",
            "oct_id": "machine-app",
            "oct_secret": "secret",
            "oct_scope": "urn:tr:onesource:auth:api:corporatetax",
            "sr_id": "",
            "sr_secret": "",
            "sr_scope": "",
        },
    )
    calls = []

    async def fake_fetch(client_id, client_secret, scope, base=""):
        calls.append((client_id, scope, base))
        return f"token-{len(calls)}"

    monkeypatch.setattr(onesource, "_fetch_token", fake_fetch)
    onesource._oct_token.clear()

    request_context.set_resolved_product_context("oct", _resolved_oct_context("cm-a"))
    first = await onesource._get_oct_token()
    repeated = await onesource._get_oct_token()
    request_context.set_resolved_product_context("oct", _resolved_oct_context("cm-b"))
    second_client = await onesource._get_oct_token()

    assert first == repeated == "token-1"
    assert second_client == "token-2"
    assert [call[1].rsplit(":", 1)[-1] for call in calls] == ["cm-a", "cm-b"]


@pytest.mark.anyio
async def test_client_manager_oct_without_selected_client_stops_before_auth(monkeypatch):
    request_context.set_structured_context({})
    monkeypatch.setattr(
        onesource,
        "_cfg",
        lambda product="oct": {
            "base": "https://api-emea.onesourcetax.com",
            "oct_id": "machine-app",
            "oct_secret": "secret",
            "oct_scope": "urn:tr:onesource:auth:api:corporatetax",
            "sr_id": "",
            "sr_secret": "",
            "sr_scope": "",
        },
    )
    request_context.set_resolved_product_context("oct", _resolved_oct_context(None))

    async def should_not_fetch(*args, **kwargs):
        raise AssertionError("Authentication must not run without resolved Firm client context")

    monkeypatch.setattr(onesource, "_fetch_token", should_not_fetch)
    result = await onesource.oct_get_datasets()

    assert result["error"] == "missing_product_context"
    assert result["field"] == "client_manager.client_id"


@pytest.mark.anyio
async def test_supported_client_manager_context_preserves_product_only_oct_scope(monkeypatch):
    request_context.set_structured_context({})
    request_context.set_resolved_product_context("oct", {
        "client_manager": {"mode": "supported", "client": None},
    })
    monkeypatch.setattr(
        onesource,
        "_cfg",
        lambda product="oct": {
            "base": "https://api-emea.onesourcetax.com",
            "oct_id": "machine-app",
            "oct_secret": "secret",
            "oct_scope": "urn:tr:onesource:auth:api:corporatetax",
            "sr_id": "",
            "sr_secret": "",
            "sr_scope": "",
        },
    )
    seen = {}

    async def fake_fetch(client_id, client_secret, scope, base=""):
        seen.update(client_id=client_id, client_secret=client_secret, scope=scope, base=base)
        return "product-token"

    monkeypatch.setattr(onesource, "_fetch_token", fake_fetch)
    onesource._oct_token.clear()

    assert await onesource._get_oct_token() == "product-token"
    assert seen == {
        "client_id": "machine-app",
        "client_secret": "secret",
        "scope": "urn:tr:onesource:auth:api:corporatetax",
        "base": "https://api-emea.onesourcetax.com",
    }
    assert onesource._oct_token["key"] == (
        "machine-app",
        "https://api-emea.onesourcetax.com",
        "urn:tr:onesource:auth:api:corporatetax",
    )


@pytest.mark.anyio
async def test_explicit_read_only_diagnostic_client_context_reaches_normal_dataset_path(monkeypatch):
    request_context.set_structured_context({})
    seen = {}

    async def fake_get_token(client_manager_client_id=None):
        seen["client_id"] = client_manager_client_id
        return "token"

    class Response:
        status_code = 200
        is_success = True
        text = "[]"

        @staticmethod
        def json():
            return []

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, **kwargs):
            seen["url"] = url
            return Response()

    monkeypatch.setattr(onesource, "_get_oct_token", fake_get_token)
    monkeypatch.setattr(onesource, "_cfg", lambda product="oct": {"base": "https://api.example"})
    monkeypatch.setattr(onesource.httpx, "AsyncClient", Client)

    result = await onesource.oct_get_datasets(client_manager_client_id="cm-client-17")

    assert result == []
    assert seen == {
        "client_id": "cm-client-17",
        "url": "https://api.example/corporate-tax/v1/datasets",
    }


@pytest.mark.anyio
async def test_oct_dataset_filters_default_to_all_and_apply_when_selected(monkeypatch):
    datasets = [
        {"id": "a", "name": "Alpha", "purpose": "Tax return", "year": 2025},
        {"id": "b", "name": "Beta", "purpose": {"name": "Provision"}, "year": 2025},
        {"id": "c", "name": "Gamma", "purpose": "Tax return", "year": 2024},
    ]

    async def fake_get(*args, **kwargs):
        return datasets

    monkeypatch.setattr(onesource, "_oct_get", fake_get)

    assert await onesource.oct_get_datasets() == datasets
    assert await onesource.oct_get_datasets(tax_purpose="Tax return", year=2025) == [datasets[0]]
    assert await onesource.oct_get_datasets(tax_purpose="All", year="all") == datasets


@pytest.mark.anyio
async def test_token_failure_preserves_onesource_problem_detail(monkeypatch):
    class Response:
        status_code = 400
        is_success = False
        text = ""
        request = httpx.Request("POST", "https://api.example/oauth2/v1/token")

        @staticmethod
        def json():
            return {
                "type": "https://developers.onesourcetax.com/errors/#invalid-api-scope",
                "title": "One or more api scopes provided in the request is invalid.",
                "status": 400,
            }

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(onesource.httpx, "AsyncClient", Client)

    with pytest.raises(httpx.HTTPStatusError, match="invalid-api-scope"):
        await onesource._fetch_token("fake-id", "fake-secret", "fake-scope", base="https://api.example")
