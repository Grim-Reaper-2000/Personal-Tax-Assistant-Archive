"""Read-only tool adapter for the shared product-context resolver."""

from __future__ import annotations

from context_resolution import resolve_product_context
import request_context


TOOLS = [{
    "name": "resolve_product_context",
    "description": (
        "Resolve the configured tenant, region, corporate/Firm operating model, Client Manager "
        "participation, client/product identifiers, prerequisites and readiness for one product. "
        "Call this before a significant ONESOURCE business action. It is read-only and returns "
        "specific questions instead of guessing missing context."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "product": {
                "type": "string",
                "description": "Requested product key, for example oct, osr, calendar, workflow, dataflow, datahub or otp.",
            },
            "tenant_id": {
                "type": "string",
                "description": "Explicit choice when the configured product route has multiple tenant candidates.",
            },
            "context": {
                "type": "object",
                "description": (
                    "Confirmed context facts to merge with the current surface context, such as "
                    "client_manager, client, product_context, entity_id, group_id, period_id or year."
                ),
            },
        },
        "required": ["product"],
    },
    "authorization": {
        "risk": "read_only",
        "classification_source": "shared_core_read_only_context_resolution",
    },
}]


async def _resolve_product_context(args: dict) -> dict:
    surface_context = request_context.get_structured_context()
    explicit_context = args.get("context") or {}
    merged = {**surface_context, **explicit_context}
    result = resolve_product_context(
        args.get("product", ""),
        tenant_id=args.get("tenant_id"),
        requested_context=merged,
    )
    selected_tenant = result.get("tenant") or {}
    if selected_tenant.get("id"):
        request_context.set_resolved_product_tenant(args.get("product", ""), selected_tenant["id"])
        request_context.set_resolved_product_context(args.get("product", ""), result)
    return result


HANDLERS = {"resolve_product_context": _resolve_product_context}
