"""Shared backend loading for Platform entity action pickers."""

from __future__ import annotations

from typing import Awaitable, Callable


Resolver = Callable[[dict], Awaitable[dict]]
EntityLister = Callable[..., Awaitable[dict]]


def _blocker_message(result: dict) -> str:
    blockers = (result.get("readiness") or {}).get("blockers") or []
    messages = [str(item.get("message")) for item in blockers if item.get("message")]
    return "; ".join(messages) or "Platform entity context could not be resolved."


async def load_platform_entity_picker(
    *,
    resolve_context: Resolver | None = None,
    list_entities: EntityLister | None = None,
) -> dict:
    """Resolve Platform routing, then return a validated picker envelope.

    Direct action-button requests do not run through the chat loop first. This adapter
    therefore invokes the same product resolver explicitly so Common Entities uses the
    configured Platform tenant rather than falling back to an unrelated OCT route.
    """
    import request_context

    if resolve_context is None:
        from tools.context import HANDLERS

        resolve_context = HANDLERS["resolve_product_context"]
    if list_entities is None:
        from tools.common_entities import ce_list_entities

        list_entities = ce_list_entities

    request_context.set_structured_context({})
    resolved = await resolve_context(
        {
            "product": "platform",
            "action": "list_entities",
            "context": {},
        }
    )
    if (resolved.get("readiness") or {}).get("status") == "blocked":
        return {"error": _blocker_message(resolved), "items": []}

    payload = await list_entities(limit=200, sort="name")
    if not isinstance(payload, dict):
        return {"error": "Common Entities returned a non-object payload.", "items": []}
    if payload.get("error"):
        return {"error": str(payload["error"]), "items": []}
    if not isinstance(payload.get("items", []), list):
        return {"error": "Common Entities returned a non-list items payload.", "items": []}
    return payload
