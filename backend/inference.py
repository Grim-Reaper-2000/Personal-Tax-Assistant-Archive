"""Provider-neutral inference boundary for the shared Agent Josh core.

Open Arena has a proprietary request contract, so it remains a small adapter here.
OpenAI and Anthropic use LiteLLM's normalized chat-completion contract. Business
workflows must call :func:`complete` (or :func:`complete_text`) rather than a
provider SDK or endpoint directly.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Mapping, Protocol, Sequence

import httpx
from pydantic import SecretStr

import tenant_config


OPEN_ARENA_PROVIDER = "open_arena"
OPENAI_COMPATIBLE_PROVIDER = "openai_compatible"
LITELLM_PROVIDERS = {"openai", "anthropic", OPENAI_COMPATIBLE_PROVIDER}
SUPPORTED_PROVIDERS = {OPEN_ARENA_PROVIDER, *LITELLM_PROVIDERS}

DEFAULT_OPEN_ARENA_URL = "https://aiopenarena.thomsonreuters.com/v3/inference"
DEFAULT_OPEN_ARENA_MODEL = "anthropic_direct.claude-v5-sonnet"
DEFAULT_CREDENTIAL_ENVS = {
    OPEN_ARENA_PROVIDER: "OPEN_ARENA_TOKEN",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    OPENAI_COMPATIBLE_PROVIDER: "LLM_API_KEY",
}
DEFAULT_MODELS = {
    "openai": "gpt-5-mini",
    "anthropic": "claude-sonnet-4-5-20250929",
    OPENAI_COMPATIBLE_PROVIDER: "openai/your-model",
}


class InferenceConfigurationError(RuntimeError):
    """The selected provider cannot be used with the current safe configuration."""


class InferenceProviderError(RuntimeError):
    """A normalized provider failure that does not include prompts or response bodies."""

    def __init__(
        self,
        provider: str,
        category: str,
        *,
        status_code: int | None = None,
    ) -> None:
        self.provider = provider
        self.category = category
        self.status_code = status_code
        status = f" (HTTP {status_code})" if status_code is not None else ""
        super().__init__(f"Inference provider '{provider}' failed: {category}{status}")


@dataclass(frozen=True)
class InferenceConfig:
    """Resolved runtime configuration with the credential excluded from repr/debug output."""

    provider: str
    model: str
    credential_env: str
    api_base: str | None = None
    timeout_seconds: float = 300.0
    workflow_id: str | None = None
    _credential: SecretStr = field(default_factory=lambda: SecretStr(""), repr=False)

    def credential_value(self) -> str:
        """Return the credential only at the outbound authentication boundary."""
        return self._credential.get_secret_value()

    @property
    def litellm_model(self) -> str:
        """Return the explicit provider/model name expected by LiteLLM."""
        if self.provider == OPENAI_COMPATIBLE_PROVIDER:
            return self.model if "/" in self.model else f"openai/{self.model}"
        prefix = f"{self.provider}/"
        return self.model if self.model.startswith(prefix) else f"{prefix}{self.model}"


@dataclass(frozen=True)
class InferenceRequest:
    prompt: str
    system_prompt: str = ""
    effort: str = "low"
    extra_content: Sequence[Mapping[str, Any]] = ()
    max_tokens: int = 8192


@dataclass(frozen=True)
class InferenceMetadata:
    provider: str
    model: str
    request_id: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    latency_ms: int
    error_category: str | None = None


@dataclass(frozen=True)
class InferenceResult:
    text: str
    metadata: InferenceMetadata


class InferenceClient(Protocol):
    """Injectable client contract at the provider-neutral inference boundary.

    Production callers normally use :func:`complete` directly. Evaluation and
    other controlled runtimes can implement this contract to supply deterministic
    responses without bypassing the request/result shapes owned by this module.
    """

    config: InferenceConfig

    async def complete(self, request: InferenceRequest) -> InferenceResult:
        """Return one normalized inference result for ``request``."""


LiteLLMCompletion = Callable[..., Awaitable[Any]]


def _clean_env_name(value: str) -> str:
    name = value.strip()
    if not name or not name.replace("_", "").isalnum() or not name.upper() == name:
        raise InferenceConfigurationError(
            "LLM_CREDENTIAL_ENV must name an uppercase environment variable."
        )
    return name


def resolve_inference_config(
    env: Mapping[str, str] | None = None,
    open_arena: Mapping[str, Any] | None = None,
    runtime_settings: Mapping[str, Any] | None = None,
) -> InferenceConfig:
    """Resolve one provider/model with no implicit cross-provider fallback.

    ``open_arena`` is injectable for deterministic tests. In normal runtime the
    legacy Open Arena settings object is used so the extension's token-refresh UI
    remains compatible.
    """
    use_runtime_store = env is None
    values = os.environ if env is None else env
    if runtime_settings is None:
        runtime_settings = tenant_config.get_inference_settings() if use_runtime_store else {}
    profiles = runtime_settings.get("profiles", {}) if isinstance(runtime_settings, Mapping) else {}
    if not isinstance(profiles, Mapping):
        profiles = {}
    stored_provider = runtime_settings.get("active_provider", "") if isinstance(runtime_settings, Mapping) else ""
    provider = (values.get("LLM_PROVIDER", "").strip() or str(stored_provider).strip() or OPEN_ARENA_PROVIDER)
    provider = provider.lower().replace("-", "_")
    if provider not in SUPPORTED_PROVIDERS:
        supported = ", ".join(sorted(SUPPORTED_PROVIDERS))
        raise InferenceConfigurationError(
            f"Unsupported LLM_PROVIDER '{provider}'. Supported providers: {supported}."
        )

    oa = tenant_config.get_open_arena() if open_arena is None else dict(open_arena)
    profile = profiles.get(provider, {})
    if not isinstance(profile, Mapping):
        profile = {}
    credential_env = _clean_env_name(
        values.get("LLM_CREDENTIAL_ENV", DEFAULT_CREDENTIAL_ENVS[provider])
    )
    timeout_raw = values.get("LLM_TIMEOUT_SECONDS", "300").strip()
    try:
        timeout_seconds = float(timeout_raw)
        if timeout_seconds <= 0:
            raise ValueError
    except ValueError as exc:
        raise InferenceConfigurationError(
            "LLM_TIMEOUT_SECONDS must be a positive number."
        ) from exc

    if provider == OPEN_ARENA_PROVIDER:
        model = values.get("LLM_MODEL", "").strip() or str(profile.get("model", "")).strip() or str(
            oa.get("model_key", DEFAULT_OPEN_ARENA_MODEL)
        ).strip()
        api_base = values.get("LLM_API_BASE", "").strip() or str(profile.get("api_base", "")).strip() or str(
            oa.get("url", DEFAULT_OPEN_ARENA_URL)
        ).strip()
        workflow_id = (
            values.get("OPEN_ARENA_WORKFLOW_ID", "").strip()
            or str(profile.get("workflow_id", "")).strip()
            or str(oa.get("workflow_id") or "").strip()
        )
        credential = values.get(credential_env, "")
        if credential_env == "OPEN_ARENA_TOKEN":
            credential = str(oa.get("token", "")) or credential
        if not workflow_id:
            raise InferenceConfigurationError(
                "Open Arena requires OPEN_ARENA_WORKFLOW_ID or open_arena.workflow_id."
            )
    else:
        model = values.get("LLM_MODEL", "").strip() or str(profile.get("model", "")).strip()
        api_base = values.get("LLM_API_BASE", "").strip() or str(profile.get("api_base", "")).strip() or None
        workflow_id = None
        credential = values.get(credential_env, "") or str(profile.get("api_key", ""))

    if not model:
        raise InferenceConfigurationError(
            f"LLM_MODEL is required when LLM_PROVIDER={provider}."
        )
    if not credential.strip():
        raise InferenceConfigurationError(
            f"LLM provider '{provider}' requires a credential in {credential_env}."
        )

    return InferenceConfig(
        provider=provider,
        model=model,
        credential_env=credential_env,
        api_base=api_base,
        timeout_seconds=timeout_seconds,
        workflow_id=workflow_id,
        _credential=SecretStr(credential),
    )


def configured_provider(env: Mapping[str, str] | None = None) -> str:
    """Return the selected provider name without resolving or exposing credentials."""
    values = os.environ if env is None else env
    stored = tenant_config.get_inference_settings().get("active_provider", "") if env is None else ""
    return (values.get("LLM_PROVIDER", "").strip() or str(stored).strip() or OPEN_ARENA_PROVIDER).lower().replace("-", "_")


async def _default_litellm_completion(**kwargs: Any) -> Any:
    try:
        from litellm import acompletion
    except ImportError as exc:
        raise InferenceConfigurationError(
            "LiteLLM is required for this provider. Install backend/requirements.txt."
        ) from exc
    return await acompletion(**kwargs)


def _field(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def _integer_field(value: Any, name: str) -> int | None:
    raw = _field(value, name)
    return raw if isinstance(raw, int) else None


def _category_from_status(status_code: int | None) -> str:
    if status_code in (401, 403):
        return "authentication"
    if status_code == 429:
        return "rate_limit"
    if status_code is not None and status_code >= 500:
        return "unavailable"
    return "provider_error"


def _category_from_exception(exc: Exception) -> tuple[str, int | None]:
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return "timeout", None
    if isinstance(exc, httpx.HTTPStatusError):
        status_code = exc.response.status_code
        return _category_from_status(status_code), status_code
    status_code = getattr(exc, "status_code", None)
    if not isinstance(status_code, int):
        status_code = None
    name = type(exc).__name__.lower()
    if "authentication" in name or "permission" in name:
        return "authentication", status_code
    if "ratelimit" in name or "rate_limit" in name:
        return "rate_limit", status_code
    if "timeout" in name:
        return "timeout", status_code
    return _category_from_status(status_code), status_code


def _open_arena_metadata(data: Mapping[str, Any]) -> tuple[str | None, Any]:
    result = data.get("result", {})
    request_id = data.get("request_id") or data.get("id")
    if isinstance(result, Mapping):
        request_id = request_id or result.get("request_id") or result.get("run_id")
        usage = result.get("usage", data.get("usage", {}))
    else:
        usage = data.get("usage", {})
    return str(request_id) if request_id else None, usage


async def _complete_open_arena(
    config: InferenceConfig,
    request: InferenceRequest,
    http_client: httpx.AsyncClient | None,
) -> tuple[str, str | None, Any]:
    if request.extra_content:
        raise InferenceProviderError(config.provider, "unsupported_content")
    payload = {
        "query": request.prompt,
        "workflow_id": config.workflow_id,
        "is_persistence_allowed": False,
        "modelparams": {
            config.model: {
                "max_tokens": str(request.max_tokens),
                "effort": request.effort,
                "system_prompt": request.system_prompt,
                "output_schema": {},
                "enable_reasoning": "False",
                "enable_websearch": "False",
            }
        },
        "input_variables": {},
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"bearer {config.credential_value()}",
    }
    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=config.timeout_seconds)
    try:
        response = await client.post(config.api_base or DEFAULT_OPEN_ARENA_URL, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()
    finally:
        if owns_client:
            await client.aclose()

    try:
        answer = data["result"]["answer"]
        text = next(iter(answer.values())) if isinstance(answer, Mapping) else answer
        if not isinstance(text, str):
            raise TypeError
    except (KeyError, TypeError, StopIteration) as exc:
        raise InferenceProviderError(config.provider, "invalid_response") from exc

    request_id, usage = _open_arena_metadata(data)
    return text, request_id, usage


async def _complete_litellm(
    config: InferenceConfig,
    request: InferenceRequest,
    completion: LiteLLMCompletion,
) -> tuple[str, str | None, Any]:
    user_content: Any = request.prompt
    if request.extra_content:
        normalized_content = []
        for block in request.extra_content:
            if block.get("type") == "image" and isinstance(block.get("source"), Mapping):
                source = block["source"]
                if source.get("type") == "base64":
                    media_type = source.get("media_type", "image/png")
                    normalized_content.append(
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{media_type};base64,{source.get('data', '')}"
                            },
                        }
                    )
                    continue
            normalized_content.append(dict(block))
        user_content = [*normalized_content, {"type": "text", "text": request.prompt}]
    messages: list[dict[str, Any]] = []
    if request.system_prompt:
        messages.append({"role": "system", "content": request.system_prompt})
    messages.append({"role": "user", "content": user_content})

    kwargs: dict[str, Any] = {
        "model": config.litellm_model,
        "messages": messages,
        "api_key": config.credential_value(),
        "max_tokens": request.max_tokens,
        "timeout": config.timeout_seconds,
    }
    if config.api_base:
        kwargs["api_base"] = config.api_base
    if config.provider == "openai" and request.effort:
        kwargs["reasoning_effort"] = request.effort

    response = await completion(**kwargs)
    choices = _field(response, "choices", [])
    try:
        message = _field(choices[0], "message")
        text = _field(message, "content")
        if not isinstance(text, str):
            raise TypeError
    except (IndexError, TypeError) as exc:
        raise InferenceProviderError(config.provider, "invalid_response") from exc
    request_id = _field(response, "id")
    usage = _field(response, "usage", {})
    return text, str(request_id) if request_id else None, usage


async def complete(
    request: InferenceRequest,
    *,
    config: InferenceConfig | None = None,
    litellm_completion: LiteLLMCompletion | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> InferenceResult:
    """Perform exactly one inference request against the configured provider.

    There is deliberately no implicit fallback. A provider failure is returned as
    a normalized error so an organisation-approved provider cannot silently switch
    to a different external service.
    """
    resolved = config or resolve_inference_config()
    started = time.perf_counter()
    try:
        if resolved.provider == OPEN_ARENA_PROVIDER:
            text, request_id, usage = await _complete_open_arena(resolved, request, http_client)
        else:
            completion = litellm_completion or _default_litellm_completion
            text, request_id, usage = await _complete_litellm(resolved, request, completion)
    except (InferenceConfigurationError, InferenceProviderError):
        raise
    except Exception as exc:
        category, status_code = _category_from_exception(exc)
        logging.warning(
            "Inference failed provider=%s model=%s category=%s status=%s",
            resolved.provider,
            resolved.model,
            category,
            status_code,
        )
        raise InferenceProviderError(
            resolved.provider,
            category,
            status_code=status_code,
        ) from exc

    latency_ms = round((time.perf_counter() - started) * 1000)
    metadata = InferenceMetadata(
        provider=resolved.provider,
        model=resolved.model,
        request_id=request_id,
        prompt_tokens=_integer_field(usage, "prompt_tokens"),
        completion_tokens=_integer_field(usage, "completion_tokens"),
        total_tokens=_integer_field(usage, "total_tokens"),
        latency_ms=latency_ms,
    )
    logging.info(
        "Inference completed provider=%s model=%s request_id=%s latency_ms=%s total_tokens=%s",
        metadata.provider,
        metadata.model,
        metadata.request_id,
        metadata.latency_ms,
        metadata.total_tokens,
    )
    return InferenceResult(text=text, metadata=metadata)


async def complete_text(
    prompt: str,
    *,
    system_prompt: str = "",
    effort: str = "low",
    extra_content: Sequence[Mapping[str, Any]] = (),
    max_tokens: int = 8192,
) -> str:
    """Compatibility-friendly text helper over the normalized result contract."""
    result = await complete(
        InferenceRequest(
            prompt=prompt,
            system_prompt=system_prompt,
            effort=effort,
            extra_content=extra_content,
            max_tokens=max_tokens,
        )
    )
    return result.text
