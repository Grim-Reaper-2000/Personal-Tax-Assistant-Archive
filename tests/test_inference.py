import httpx
import pytest

import inference
import main


OPEN_ARENA_CONFIG = {
    "token": "test-open-arena-token",
    "url": "https://open-arena.example/inference",
    "workflow_id": "workflow-test",
    "model_key": "anthropic_direct.claude-test",
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_open_arena_legacy_configuration_resolves_by_default():
    config = inference.resolve_inference_config(env={}, open_arena=OPEN_ARENA_CONFIG)

    assert config.provider == "open_arena"
    assert config.model == "anthropic_direct.claude-test"
    assert config.api_base == "https://open-arena.example/inference"
    assert config.credential_env == "OPEN_ARENA_TOKEN"
    assert config.workflow_id == "workflow-test"


@pytest.mark.parametrize(
    ("provider", "model", "credential_env"),
    [
        ("openai", "gpt-test", "OPENAI_API_KEY"),
        ("anthropic", "claude-test", "ANTHROPIC_API_KEY"),
    ],
)
def test_litellm_provider_configuration_resolves(provider, model, credential_env):
    config = inference.resolve_inference_config(
        env={
            "LLM_PROVIDER": provider,
            "LLM_MODEL": model,
            credential_env: "test-provider-key",
        },
        open_arena={},
    )

    assert config.provider == provider
    assert config.model == model
    assert config.litellm_model == f"{provider}/{model}"
    assert config.credential_env == credential_env
    assert config.api_base is None


def test_runtime_provider_profile_resolves_without_browser_or_environment_secret():
    config = inference.resolve_inference_config(
        env={},
        open_arena={},
        runtime_settings={
            "active_provider": "openai",
            "profiles": {
                "openai": {
                    "model": "gpt-runtime-test",
                    "api_key": "stored-runtime-key",
                }
            },
        },
    )

    assert config.provider == "openai"
    assert config.model == "gpt-runtime-test"
    assert config.credential_value() == "stored-runtime-key"
    assert "stored-runtime-key" not in repr(config)


def test_environment_provider_lock_overrides_runtime_selection():
    config = inference.resolve_inference_config(
        env={
            "LLM_PROVIDER": "anthropic",
            "LLM_MODEL": "claude-locked-test",
            "ANTHROPIC_API_KEY": "locked-key",
        },
        open_arena={},
        runtime_settings={
            "active_provider": "openai",
            "profiles": {
                "openai": {"model": "gpt-runtime-test", "api_key": "runtime-key"}
            },
        },
    )

    assert config.provider == "anthropic"
    assert config.model == "claude-locked-test"


def test_provider_specific_base_url_and_credential_name_are_configurable():
    config = inference.resolve_inference_config(
        env={
            "LLM_PROVIDER": "openai",
            "LLM_MODEL": "gpt-test",
            "LLM_API_BASE": "https://approved-gateway.example/v1",
            "LLM_CREDENTIAL_ENV": "APPROVED_LLM_TOKEN",
            "APPROVED_LLM_TOKEN": "test-gateway-key",
        },
        open_arena={},
    )

    assert config.api_base == "https://approved-gateway.example/v1"
    assert config.credential_env == "APPROVED_LLM_TOKEN"


def test_openai_compatible_profile_uses_supplied_endpoint_and_bearer_token():
    config = inference.resolve_inference_config(
        env={},
        open_arena={},
        runtime_settings={
            "active_provider": "openai_compatible",
            "profiles": {
                "openai_compatible": {
                    "model": "custom-chat-model",
                    "api_base": "https://llm.example/v1",
                    "api_key": "custom-bearer-token",
                }
            },
        },
    )

    assert config.provider == "openai_compatible"
    assert config.litellm_model == "openai/custom-chat-model"
    assert config.api_base == "https://llm.example/v1"
    assert config.credential_value() == "custom-bearer-token"


def test_open_arena_profile_can_supply_required_workflow_id():
    config = inference.resolve_inference_config(
        env={},
        open_arena={"token": "test-token", "model_key": "test-model"},
        runtime_settings={
            "active_provider": "open_arena",
            "profiles": {"open_arena": {"model": "test-model", "workflow_id": "workflow-from-profile"}},
        },
    )

    assert config.workflow_id == "workflow-from-profile"


@pytest.mark.parametrize("provider", ["openai", "anthropic"])
def test_missing_model_fails_clearly(provider):
    with pytest.raises(inference.InferenceConfigurationError, match="LLM_MODEL is required"):
        inference.resolve_inference_config(
            env={
                "LLM_PROVIDER": provider,
                inference.DEFAULT_CREDENTIAL_ENVS[provider]: "test-key",
            },
            open_arena={},
        )


def test_missing_credential_names_requirement_without_exposing_a_value():
    with pytest.raises(inference.InferenceConfigurationError) as captured:
        inference.resolve_inference_config(
            env={"LLM_PROVIDER": "openai", "LLM_MODEL": "gpt-test"},
            open_arena={},
        )

    assert "OPENAI_API_KEY" in str(captured.value)
    assert "test-provider-key" not in str(captured.value)


def test_open_arena_requires_configured_workflow_identifier():
    with pytest.raises(
        inference.InferenceConfigurationError,
        match="OPEN_ARENA_WORKFLOW_ID",
    ):
        inference.resolve_inference_config(
            env={"OPEN_ARENA_TOKEN": "fake-test-token"},
            open_arena={"token": "fake-test-token", "model_key": "fake-test-model"},
        )


def test_configuration_repr_redacts_credentials():
    secret = "credential-that-must-not-appear"
    config = inference.resolve_inference_config(
        env={
            "LLM_PROVIDER": "anthropic",
            "LLM_MODEL": "claude-test",
            "ANTHROPIC_API_KEY": secret,
        },
        open_arena={},
    )

    assert secret not in repr(config)
    assert secret not in str(config)
    assert config.credential_env == "ANTHROPIC_API_KEY"


@pytest.mark.anyio
async def test_litellm_response_is_normalized_with_safe_metadata():
    calls = []

    async def fake_completion(**kwargs):
        calls.append(kwargs)
        return {
            "id": "request-test",
            "choices": [{"message": {"content": "deterministic answer"}}],
            "usage": {
                "prompt_tokens": 11,
                "completion_tokens": 7,
                "total_tokens": 18,
            },
        }

    config = inference.resolve_inference_config(
        env={
            "LLM_PROVIDER": "openai",
            "LLM_MODEL": "gpt-test",
            "OPENAI_API_KEY": "test-key",
        },
        open_arena={},
    )
    result = await inference.complete(
        inference.InferenceRequest(
            prompt="test prompt",
            system_prompt="test system prompt",
        ),
        config=config,
        litellm_completion=fake_completion,
    )

    assert result.text == "deterministic answer"
    assert result.metadata.provider == "openai"
    assert result.metadata.model == "gpt-test"
    assert result.metadata.request_id == "request-test"
    assert result.metadata.total_tokens == 18
    assert result.metadata.latency_ms >= 0
    assert calls[0]["model"] == "openai/gpt-test"
    assert calls[0]["messages"][-1] == {"role": "user", "content": "test prompt"}


@pytest.mark.anyio
async def test_open_arena_response_is_normalized_behind_the_same_interface():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://open-arena.example/inference"
        return httpx.Response(
            200,
            json={
                "request_id": "oa-request-test",
                "result": {
                    "answer": {"anthropic_direct.claude-test": "open arena answer"},
                    "usage": {
                        "prompt_tokens": 5,
                        "completion_tokens": 3,
                        "total_tokens": 8,
                    },
                },
            },
        )

    config = inference.resolve_inference_config(env={}, open_arena=OPEN_ARENA_CONFIG)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await inference.complete(
            inference.InferenceRequest(prompt="test prompt"),
            config=config,
            http_client=client,
        )

    assert result.text == "open arena answer"
    assert result.metadata.provider == "open_arena"
    assert result.metadata.request_id == "oa-request-test"
    assert result.metadata.total_tokens == 8


@pytest.mark.anyio
@pytest.mark.parametrize("provider", ["openai", "anthropic"])
async def test_workflow_call_is_unchanged_when_provider_changes(provider):
    async def fake_completion(**kwargs):
        return {
            "id": f"{provider}-request",
            "choices": [{"message": {"content": "same workflow answer"}}],
            "usage": {},
        }

    credential_env = inference.DEFAULT_CREDENTIAL_ENVS[provider]
    config = inference.resolve_inference_config(
        env={
            "LLM_PROVIDER": provider,
            "LLM_MODEL": "model-test",
            credential_env: "test-key",
        },
        open_arena={},
    )

    result = await inference.complete(
        inference.InferenceRequest(prompt="unchanged workflow prompt"),
        config=config,
        litellm_completion=fake_completion,
    )

    assert result.text == "same workflow answer"
    assert result.metadata.provider == provider


@pytest.mark.anyio
async def test_provider_failure_does_not_silently_fall_back():
    attempts = []

    class AuthenticationError(Exception):
        status_code = 401

    async def failing_completion(**kwargs):
        attempts.append(kwargs["model"])
        raise AuthenticationError("response details must not escape")

    config = inference.resolve_inference_config(
        env={
            "LLM_PROVIDER": "openai",
            "LLM_MODEL": "gpt-test",
            "OPENAI_API_KEY": "test-openai-key",
            "ANTHROPIC_API_KEY": "test-anthropic-key",
        },
        open_arena={},
    )

    with pytest.raises(inference.InferenceProviderError) as captured:
        await inference.complete(
            inference.InferenceRequest(prompt="test prompt"),
            config=config,
            litellm_completion=failing_completion,
        )

    assert attempts == ["openai/gpt-test"]
    assert captured.value.provider == "openai"
    assert captured.value.category == "authentication"
    assert "response details must not escape" not in str(captured.value)


@pytest.mark.anyio
async def test_agent_core_entrypoint_invokes_provider_neutral_boundary(monkeypatch):
    calls = []

    async def fake_complete_text(prompt, **kwargs):
        calls.append((prompt, kwargs))
        return "core answer"

    monkeypatch.setattr(main, "complete_text", fake_complete_text)

    result = await main.call_inference("workflow prompt", system_prompt="workflow system")

    assert result == "core answer"
    assert calls == [
        (
            "workflow prompt",
            {
                "system_prompt": "workflow system",
                "effort": "low",
                "extra_content": (),
            },
        )
    ]
