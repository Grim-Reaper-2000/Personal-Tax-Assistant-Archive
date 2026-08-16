"""Per-request context shared by surface-independent backend tools."""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any, Mapping


# Kept for the existing browser-session consumers. New shared-core code should use
# the ContextVar accessors below so concurrent web/API/evaluation requests do not
# leak product or client context into one another.
browser_session_cookie: str | None = None

_structured_context: ContextVar[dict[str, Any]] = ContextVar(
    "agent_josh_structured_request_context", default={}
)
_resolved_product_tenants: ContextVar[dict[str, str]] = ContextVar(
    "agent_josh_resolved_product_tenants", default={}
)
_resolved_product_contexts: ContextVar[dict[str, dict[str, Any]]] = ContextVar(
    "agent_josh_resolved_product_contexts", default={}
)


def set_structured_context(value: Mapping[str, Any] | None) -> None:
    _structured_context.set(dict(value or {}))
    _resolved_product_tenants.set({})
    _resolved_product_contexts.set({})


def get_structured_context() -> dict[str, Any]:
    return dict(_structured_context.get())


def set_resolved_product_tenant(product: str, tenant_id: str) -> None:
    current = dict(_resolved_product_tenants.get())
    current[str(product).strip().lower()] = str(tenant_id)
    _resolved_product_tenants.set(current)


def get_resolved_product_tenant(product: str) -> str | None:
    return _resolved_product_tenants.get().get(str(product).strip().lower())


def set_resolved_product_context(product: str, result: Mapping[str, Any]) -> None:
    key = str(product).strip().lower()
    current = dict(_resolved_product_contexts.get())
    current[key] = dict(result)
    _resolved_product_contexts.set(current)
    tenant = result.get("tenant") if isinstance(result, Mapping) else None
    if isinstance(tenant, Mapping) and tenant.get("id"):
        set_resolved_product_tenant(key, str(tenant["id"]))


def get_resolved_product_context(product: str) -> dict[str, Any] | None:
    result = _resolved_product_contexts.get().get(str(product).strip().lower())
    return dict(result) if result is not None else None
