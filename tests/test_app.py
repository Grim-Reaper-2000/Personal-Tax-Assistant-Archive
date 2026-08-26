from fastapi.testclient import TestClient

import inference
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
    monkeypatch.setattr(main, "configured_provider", lambda: "open_arena")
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


def test_inference_settings_response_is_redacted(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(main, "configured_provider", lambda: "openai")
    monkeypatch.setattr(
        main.tenant_config,
        "get_inference_settings",
        lambda: {
            "active_provider": "openai",
            "profiles": {
                "openai": {"model": "gpt-test", "api_key": "secret-openai-key"},
            },
        },
    )
    monkeypatch.setattr(
        main.tenant_config,
        "get_inference_profile",
        lambda provider: {"model": "gpt-test", "api_key": "secret-openai-key"} if provider == "openai" else {},
    )
    monkeypatch.setattr(main.tenant_config, "get_open_arena", lambda: {})

    response = CLIENT.get("/inference/settings")

    assert response.status_code == 200
    payload = response.json()
    assert payload["active_provider"] == "openai"
    openai = next(item for item in payload["providers"] if item["id"] == "openai")
    assert openai["configured"] is True
    assert openai["credential_source"] == "saved"
    assert "secret-openai-key" not in response.text


def test_inference_settings_save_keeps_secret_out_of_response(monkeypatch):
    saved = {}
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(main, "configured_provider", lambda: "openai")
    monkeypatch.setattr(main, "_inference_credential_status", lambda provider: (provider == "openai", "saved" if provider == "openai" else "missing"))
    monkeypatch.setattr(main.tenant_config, "get_inference_settings", lambda: {"profiles": {}})
    monkeypatch.setattr(main.tenant_config, "get_inference_profile", lambda provider: {})
    monkeypatch.setattr(main.tenant_config, "get_open_arena", lambda: {})
    monkeypatch.setattr(
        main.tenant_config,
        "update_inference_profile",
        lambda provider, **kwargs: saved.update({"provider": provider, **kwargs}),
    )

    response = CLIENT.post(
        "/inference/settings",
        json={"provider": "openai", "model": "gpt-test", "api_key": "secret-save-key"},
    )

    assert response.status_code == 200
    assert saved["provider"] == "openai"
    assert saved["api_key"] == "secret-save-key"
    assert "secret-save-key" not in response.text


def test_inference_connection_test_returns_only_safe_metadata(monkeypatch):
    monkeypatch.setattr(
        main,
        "resolve_inference_config",
        lambda **kwargs: inference.InferenceConfig(
            provider="openai",
            model="gpt-test",
            credential_env="OPENAI_API_KEY",
        ),
    )
    monkeypatch.setattr(main.tenant_config, "get_inference_settings", lambda: {})
    monkeypatch.setattr(main.tenant_config, "get_open_arena", lambda: {})

    async def fake_complete(request, *, config):
        return inference.InferenceResult(
            text="READY",
            metadata=inference.InferenceMetadata(
                provider="openai",
                model="gpt-test",
                request_id="request-test",
                prompt_tokens=4,
                completion_tokens=1,
                total_tokens=5,
                latency_ms=42,
            ),
        )

    monkeypatch.setattr(main, "complete", fake_complete)

    response = CLIENT.post(
        "/inference/test",
        json={"provider": "openai", "model": "gpt-test", "api_key": "secret-test-key"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "provider": "openai",
        "model": "gpt-test",
        "latency_ms": 42,
    }
    assert "secret-test-key" not in response.text


def test_product_routing_routes_update_shared_configuration(monkeypatch):
    calls = []
    monkeypatch.setattr(
        main.tenant_config,
        "set_region_active_tenant",
        lambda region, tenant_id: calls.append(("regional", region, tenant_id)) or True,
    )
    monkeypatch.setattr(
        main.tenant_config,
        "set_product_region_override",
        lambda product, region: calls.append(("product_region", product, region)) or True,
    )
    monkeypatch.setattr(
        main.tenant_config,
        "add_product_additional_instance",
        lambda product, tenant_id: calls.append(("add", product, tenant_id)) or True,
    )
    monkeypatch.setattr(
        main.tenant_config,
        "remove_product_additional_instance",
        lambda product, tenant_id: calls.append(("remove", product, tenant_id)) or True,
    )

    assert CLIENT.post("/tenants/region/emea/active", json={"tenant_id": None}).json() == {"success": True}
    assert CLIENT.post("/tenants/products/oct/region", json={"region": "emea"}).json() == {"success": True}
    assert CLIENT.post("/tenants/products/oct/additional", json={"tenant_id": "gxj"}).json() == {"success": True}
    assert CLIENT.delete("/tenants/products/oct/additional/gxj").json() == {"success": True}
    assert calls == [
        ("regional", "emea", None),
        ("product_region", "oct", "emea"),
        ("add", "oct", "gxj"),
        ("remove", "oct", "gxj"),
    ]


def test_openai_compatible_settings_require_and_save_provider_endpoint(monkeypatch):
    saved = {}
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(main, "configured_provider", lambda: "openai_compatible")
    monkeypatch.setattr(main.tenant_config, "get_inference_settings", lambda: {"profiles": {}})
    monkeypatch.setattr(main.tenant_config, "get_inference_profile", lambda provider: {})
    monkeypatch.setattr(main.tenant_config, "get_open_arena", lambda: {})
    monkeypatch.setattr(
        main.tenant_config,
        "update_inference_profile",
        lambda provider, **kwargs: saved.update({"provider": provider, **kwargs}),
    )

    missing_endpoint = CLIENT.post(
        "/inference/settings",
        json={"provider": "openai_compatible", "model": "custom-model", "api_key": "secret-custom-key"},
    )
    assert missing_endpoint.status_code == 400

    response = CLIENT.post(
        "/inference/settings",
        json={
            "provider": "openai_compatible",
            "display_name": "Private model gateway",
            "model": "custom-model",
            "api_base": "https://llm.example/v1",
            "api_key": "secret-custom-key",
        },
    )

    assert response.status_code == 200
    assert saved["provider"] == "openai_compatible"
    assert saved["display_name"] == "Private model gateway"
    assert saved["api_base"] == "https://llm.example/v1"
    assert saved["api_key"] == "secret-custom-key"
    assert "secret-custom-key" not in response.text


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
