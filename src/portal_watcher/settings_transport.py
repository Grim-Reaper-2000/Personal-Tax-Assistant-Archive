"""Framework-neutral authenticated transport boundary for website settings.

The transport deliberately does not implement HTTP, sessions, identity, or secret
storage. A web/native host injects those concerns and receives only sanitized
``SettingsService`` responses.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from .configuration import ProductFamily, SecretReference
from .settings_service import SettingsService


class SettingsTransportError(ValueError):
    """Raised for unknown, malformed, or unauthorized transport operations."""


class SettingsAuthorizationError(SettingsTransportError):
    """Raised when the host denies an otherwise valid settings operation."""


class SettingsAuthorizer(Protocol):
    """Host-owned authorization decision; profile/persona is never authority."""

    def authorize(
        self,
        principal: Any,
        operation: str,
        *,
        mutation: bool,
        handles_secret: bool,
    ) -> bool: ...


class SecretSink(Protocol):
    """Host-owned write-only credential storage boundary."""

    def store(self, *, target_type: str, target_id: str, secret: str) -> SecretReference: ...


@dataclass(frozen=True)
class TransportOperation:
    name: str
    mutation: bool = False
    handles_secret: bool = False


_OPERATIONS = {
    item.name: item
    for item in (
        TransportOperation("schema"),
        TransportOperation("summary"),
        TransportOperation("onboarding.readiness"),
        TransportOperation("onboarding.resume"),
        TransportOperation("profile.update", mutation=True),
        TransportOperation("tenants.list"),
        TransportOperation("tenants.upsert", mutation=True, handles_secret=True),
        TransportOperation("tenants.set_default", mutation=True),
        TransportOperation("tenants.test", mutation=True),
        TransportOperation("tenants.delete", mutation=True),
        TransportOperation("product_routes.list"),
        TransportOperation("product_routes.set", mutation=True),
        TransportOperation("product_routes.delete", mutation=True),
        TransportOperation("product_routes.resolve"),
        TransportOperation("providers.list"),
        TransportOperation("providers.upsert", mutation=True, handles_secret=True),
        TransportOperation("providers.set_default", mutation=True),
        TransportOperation("providers.test", mutation=True),
        TransportOperation("providers.delete", mutation=True),
        TransportOperation("highq.list"),
        TransportOperation("highq.upsert", mutation=True, handles_secret=True),
        TransportOperation("highq.set_default", mutation=True),
        TransportOperation("highq.test", mutation=True),
        TransportOperation("highq.delete", mutation=True),
        TransportOperation("dependency_impact"),
    )
}


class SettingsTransport:
    """Dispatch a small stable website contract onto ``SettingsService``.

    ``payload['secret']`` is a one-way transport field. It is removed before the
    payload reaches the durable configuration model, written through ``SecretSink``,
    and replaced with the appropriate ``SecretReference``.
    """

    def __init__(
        self,
        service: SettingsService,
        authorizer: SettingsAuthorizer,
        *,
        secret_sink: SecretSink | None = None,
    ) -> None:
        self.service = service
        self.authorizer = authorizer
        self.secret_sink = secret_sink

    @staticmethod
    def contract() -> dict[str, Any]:
        """Return framework-neutral operation metadata for a host/router."""

        return {
            "contract": "agent_josh_settings_transport_v1",
            "contract_name": "agent_josh_settings_transport",
            "contract_version": 1,
            "operations": [
                {
                    "name": item.name,
                    "mutation": item.mutation,
                    "handles_secret": item.handles_secret,
                }
                for item in sorted(_OPERATIONS.values(), key=lambda value: value.name)
            ],
            "secret_submission_field": "secret",
            "secret_is_write_only": True,
            "authorization_is_host_owned": True,
        }

    @staticmethod
    def operations() -> tuple[TransportOperation, ...]:
        """Return the declared operation definitions for a server-owned DTO."""

        return tuple(sorted(_OPERATIONS.values(), key=lambda value: value.name))

    @staticmethod
    def operation(name: str) -> TransportOperation | None:
        """Resolve one declared operation without exposing the service directly."""

        return _OPERATIONS.get(name)

    def dispatch(
        self,
        operation: str,
        *,
        principal: Any,
        payload: Mapping[str, Any] | None = None,
    ) -> Any:
        definition = _OPERATIONS.get(operation)
        if definition is None:
            raise SettingsTransportError(f"unknown settings transport operation: {operation}")
        if not self.authorizer.authorize(
            principal,
            operation,
            mutation=definition.mutation,
            handles_secret=definition.handles_secret,
        ):
            raise SettingsAuthorizationError("settings operation is not authorized")

        body = dict(payload or {})
        if operation == "schema":
            self._require_empty(body, operation)
            return self.service.schema()
        if operation == "summary":
            self._require_empty(body, operation)
            return self.service.summary()
        if operation == "onboarding.readiness":
            self._require_empty(body, operation)
            return self.service.onboarding_readiness()
        if operation == "onboarding.resume":
            self._require_empty(body, operation)
            return self.service.resume_onboarding()
        if operation == "profile.update":
            return self.service.update_profile(body)

        if operation == "tenants.list":
            self._require_empty(body, operation)
            return self.service.list_tenants()
        if operation == "tenants.upsert":
            body = self._with_secret_reference(body, target_type="onesource_tenant", reference_field="client_secret_ref")
            return self.service.upsert_tenant(body)
        if operation == "tenants.set_default":
            return self.service.set_default_tenant(self._required_id(body, "tenant_id"))
        if operation == "tenants.test":
            return self.service.test_tenant(self._required_id(body, "tenant_id"))
        if operation == "tenants.delete":
            tenant_id = self._required_id(body, "tenant_id")
            self.service.delete_tenant(tenant_id)
            return {"tenant_id": tenant_id, "deleted": True}

        if operation == "product_routes.list":
            self._require_empty(body, operation)
            return self.service.list_product_routes()
        if operation == "product_routes.set":
            return self.service.set_product_route(body)
        if operation == "product_routes.delete":
            product = self._required_id(body, "product")
            self.service.delete_product_route(product)
            return {"product": product, "deleted": True}
        if operation == "product_routes.resolve":
            product = self._required_id(body, "product")
            detected = body.get("runtime_client_manager_detected")
            if detected is not None and not isinstance(detected, bool):
                raise SettingsTransportError("runtime_client_manager_detected must be boolean or null")
            extra = set(body) - {"product", "runtime_client_manager_detected"}
            if extra:
                raise SettingsTransportError("unexpected product route resolve fields: " + ", ".join(sorted(extra)))
            return self.service.resolve_product(
                ProductFamily(product), runtime_client_manager_detected=detected
            )

        if operation == "providers.list":
            self._require_empty(body, operation)
            return self.service.list_providers()
        if operation == "providers.upsert":
            body = self._with_secret_reference(body, target_type="ai_provider", reference_field="secret_ref")
            return self.service.upsert_provider(body)
        if operation == "providers.set_default":
            return self.service.set_default_provider(self._required_id(body, "provider_id"))
        if operation == "providers.test":
            return self.service.test_provider(self._required_id(body, "provider_id"))
        if operation == "providers.delete":
            provider_id = self._required_id(body, "provider_id")
            self.service.delete_provider(provider_id)
            return {"provider_id": provider_id, "deleted": True}

        if operation == "highq.list":
            self._require_empty(body, operation)
            return self.service.list_highq()
        if operation == "highq.upsert":
            body = self._with_secret_reference(body, target_type="highq", reference_field="auth_ref")
            return self.service.upsert_highq(body)
        if operation == "highq.set_default":
            return self.service.set_default_highq(self._required_id(body, "connection_id"))
        if operation == "highq.test":
            return self.service.test_highq(self._required_id(body, "connection_id"))
        if operation == "highq.delete":
            connection_id = self._required_id(body, "connection_id")
            self.service.delete_highq(connection_id)
            return {"connection_id": connection_id, "deleted": True}

        if operation == "dependency_impact":
            resource_type, resource_id = self._required_pair(body, "resource_type", "resource_id")
            return self.service.dependency_impact(resource_type, resource_id)

        raise AssertionError(f"unhandled settings transport operation: {operation}")

    def _with_secret_reference(
        self,
        payload: dict[str, Any],
        *,
        target_type: str,
        reference_field: str,
    ) -> dict[str, Any]:
        secret = payload.pop("secret", None)
        if secret is None:
            return payload
        if not isinstance(secret, str) or not secret:
            raise SettingsTransportError("secret must be a non-empty string")
        target_id = str(payload.get("id") or "")
        if not target_id:
            raise SettingsTransportError("id is required before storing a secret")
        if self.secret_sink is None:
            raise SettingsTransportError("secret storage is not configured for this host")
        reference = self.secret_sink.store(
            target_type=target_type,
            target_id=target_id,
            secret=secret,
        )
        if not isinstance(reference, SecretReference):
            raise SettingsTransportError("secret sink returned an invalid reference")
        payload[reference_field] = reference.to_dict()
        return payload

    @staticmethod
    def _required_id(payload: Mapping[str, Any], field: str) -> str:
        value = str(payload.get(field) or "").strip()
        if not value:
            raise SettingsTransportError(f"{field} is required")
        extra = set(payload) - {field}
        if extra:
            raise SettingsTransportError(f"unexpected fields for {field} operation: " + ", ".join(sorted(extra)))
        return value

    @staticmethod
    def _require_empty(payload: Mapping[str, Any], operation: str) -> None:
        if payload:
            raise SettingsTransportError(f"{operation} does not accept a payload")

    @staticmethod
    def _required_pair(payload: Mapping[str, Any], first: str, second: str) -> tuple[str, str]:
        extra = set(payload) - {first, second}
        if extra:
            raise SettingsTransportError("unexpected dependency impact fields: " + ", ".join(sorted(extra)))
        values = tuple(str(payload.get(field) or "").strip() for field in (first, second))
        if not all(values):
            raise SettingsTransportError(f"{first} and {second} are required")
        return values

