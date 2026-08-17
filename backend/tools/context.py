"""Read-only tool adapter for the shared product-context resolver."""

from __future__ import annotations

from context_resolution import resolve_product_context
import request_context
import tenant_config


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
            "action": {
                "type": "string",
                "description": (
                    "Intended product action, for example list_datasets or create_period. "
                    "This lets the resolver return action-specific structured selections."
                ),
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
    product = str(args.get("product", "")).strip().lower()
    per_product = surface_context.get("product_contexts", {})
    per_product = per_product.get(product, {}) if isinstance(per_product, dict) else {}
    explicit_context = args.get("context") or {}
    merged = _deep_merge(_deep_merge(surface_context, per_product), explicit_context)
    result = resolve_product_context(
        product,
        action=args.get("action"),
        tenant_id=args.get("tenant_id"),
        requested_context=merged,
    )
    selected_tenant = result.get("tenant") or {}
    if selected_tenant.get("id"):
        request_context.set_resolved_product_tenant(product, selected_tenant["id"])

    # Action preflight resolves a Client Manager choice structurally. Fetch from the
    # already-selected product tenant, not from a separate/global Platform route.
    client_question = next(
        (item for item in result.get("questions", [])
         if item.get("field") == "client_manager.client_id" and not item.get("candidates")),
        None,
    )
    if selected_tenant.get("id") and args.get("action") and client_question:
        selected_config = next(
            (
                item for item in tenant_config.get_raw().get("onesource_tenants", [])
                if str(item.get("id")) == str(selected_tenant["id"])
            ),
            None,
        )
        if selected_config:
            from tools.onesource_platform import _list_clients_for_tenant

            discovery = await _list_clients_for_tenant(
                selected_config, status=1, sort_by="name asc", limit=1000
            )
            if not discovery.get("error"):
                candidates = []
                for item in discovery.get("clients", []):
                    client_id = item.get("id", item.get("clientId"))
                    if client_id in (None, ""):
                        continue
                    name = item.get("name") or item.get("clientName") or str(client_id)
                    number = item.get("number") or item.get("clientNumber")
                    candidates.append({
                        "id": str(client_id),
                        "label": f"{name} ({number})" if number else str(name),
                        "name": name,
                        "number": number,
                    })
                merged = _deep_merge(merged, {"client_candidates": candidates})
                result = resolve_product_context(
                    product,
                    action=args.get("action"),
                    tenant_id=args.get("tenant_id"),
                    requested_context=merged,
                )
            else:
                result["readiness"] = {
                    "status": "blocked",
                    "blockers": [
                        *result.get("readiness", {}).get("blockers", []),
                        {
                            "code": "client_discovery_failed",
                            "field": "client_manager.client_id",
                            "message": discovery.get("message") or str(discovery.get("error")),
                        },
                    ],
                }

    if selected_tenant.get("id"):
        request_context.set_resolved_product_context(product, result)
    return result


def _deep_merge(base: dict, overlay: dict) -> dict:
    result = dict(base or {})
    for key, value in (overlay or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


HANDLERS = {"resolve_product_context": _resolve_product_context}
