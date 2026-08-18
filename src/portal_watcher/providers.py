"""Provider-neutral optional model boundary.

The deterministic planner does not import this module.  Client applications may
opt into it after configuration, validation, and safety policy have completed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, Sequence

from .configuration import (
    AIProviderConfig,
    AppConfig,
    ProviderType,
    SecretStore,
    ordered_providers,
)


class ProviderUnavailable(RuntimeError):
    """A configured provider cannot currently serve a request."""


@dataclass(frozen=True)
class ModelRequest:
    messages: Sequence[Mapping[str, str]]
    purpose: str
    metadata: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ModelResponse:
    text: str
    provider_id: str
    model: str
    metadata: Mapping[str, Any] = field(default_factory=dict)


class ModelProvider(Protocol):
    def complete(self, request: ModelRequest) -> ModelResponse:
        """Return one provider response without bypassing upstream policy."""

    def test_connection(self) -> Mapping[str, Any]:
        """Return non-secret connection facts."""


class ProviderFactory(Protocol):
    def build(self, config: AIProviderConfig, credential: str) -> ModelProvider:
        """Create an adapter from sanitized config plus an in-memory credential."""


class ProviderRuntime:
    """Resolve configured providers with deterministic default/fallback ordering."""

    def __init__(
        self,
        config: AppConfig,
        secrets: SecretStore,
        factories: Mapping[ProviderType, ProviderFactory],
    ) -> None:
        self.config = config
        self.secrets = secrets
        self.factories = dict(factories)

    def available_provider_ids(self) -> list[str]:
        return [
            item.id
            for item in ordered_providers(self.config)
            if item.provider_type in self.factories
            and item.secret_ref is not None
            and self.secrets.resolve(item.secret_ref)
        ]

    def complete(self, request: ModelRequest) -> ModelResponse:
        failures: list[str] = []
        for config in ordered_providers(self.config):
            factory = self.factories.get(config.provider_type)
            credential = self.secrets.resolve(config.secret_ref) if config.secret_ref else None
            if factory is None or not credential:
                failures.append(f"{config.id}:not_configured")
                continue
            try:
                return factory.build(config, credential).complete(request)
            except ProviderUnavailable:
                failures.append(f"{config.id}:unavailable")
        raise ProviderUnavailable("no configured provider completed the request (" + ", ".join(failures) + ")")
