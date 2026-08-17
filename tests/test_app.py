from fastapi.testclient import TestClient

import main


VALID_EXTENSION_ORIGIN = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
CLIENT = TestClient(main.app)


def _preflight(client: TestClient, origin: str):
    return client.options(
        "/health",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        },
    )


def test_fastapi_application_imports():
    assert main.app.title == "Tax Research Assistant"


def test_health_does_not_require_credentials(monkeypatch):
    monkeypatch.setattr(main.tenant_config, "get_open_arena", lambda: {"token": ""})
    monkeypatch.delenv("OPEN_ARENA_TOKEN", raising=False)

    response = CLIENT.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "backend": "open-arena",
        "token_status": "not set",
        "token_expires_in": None,
    }


def test_cors_accepts_chrome_extension_origin():
    response = _preflight(CLIENT, VALID_EXTENSION_ORIGIN)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == VALID_EXTENSION_ORIGIN


def test_cors_accepts_local_development_origins():
    for origin in ("http://localhost:5173", "http://127.0.0.1:8000"):
        response = _preflight(CLIENT, origin)
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin


def test_cors_rejects_external_web_origin():
    response = _preflight(CLIENT, "https://example.com")

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_tenant_endpoint_redacts_secrets(monkeypatch):
    onesource = {
        "id": "os-test",
        "label": "Offline ONESOURCE",
        "client_secret": "generic-secret",
        "oct_client_secret": "oct-secret",
        "osr_client_secret": "osr-secret",
        "otp_client_secret": "otp-secret",
        "product_credentials": {"osr": {"client_secret": "nested-secret"}},
    }
    highq = {
        "id": "hq-test",
        "label": "Offline HighQ",
        "api_key": "highq-secret",
    }
    monkeypatch.setattr(main.tenant_config, "list_onesource_tenants", lambda: [onesource])
    monkeypatch.setattr(main.tenant_config, "list_highq_tenants", lambda: [highq])
    monkeypatch.setattr(main.tenant_config, "get_onesource", lambda: onesource)
    monkeypatch.setattr(main.tenant_config, "get_highq", lambda: highq)
    monkeypatch.setattr(main.tenant_config, "get_raw", lambda: {})

    response = CLIENT.get("/tenants")

    assert response.status_code == 200
    payload = response.json()
    assert payload["active_onesource"] == "os-test"
    assert payload["active_highq"] == "hq-test"
    assert payload["onesource"] == [
        {
            "id": "os-test",
            "label": "Offline ONESOURCE",
            "product_credentials": {"osr": {}},
            "has_secret": True,
        }
    ]
    assert payload["highq"] == [
        {"id": "hq-test", "label": "Offline HighQ", "has_secret": True}
    ]
    serialized = response.text
    for secret in (
        "generic-secret",
        "oct-secret",
        "osr-secret",
        "otp-secret",
        "highq-secret",
        "nested-secret",
    ):
        assert secret not in serialized


def test_legacy_new_client_route_cannot_bypass_readiness_and_approval_gates():
    response = CLIENT.post(
        "/new-client",
        json={
            "client_name": "Example Group",
            "company_legal_name": "Example Limited",
            "ch_number": "01234567",
        },
    )

    assert response.status_code == 410
    assert "highq_plan_opportunity_enrichment" in response.json()["detail"]
    assert "authorization boundary" in response.json()["detail"]
