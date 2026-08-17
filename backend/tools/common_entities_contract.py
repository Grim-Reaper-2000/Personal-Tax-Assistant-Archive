"""Source-backed Common Entities discovery contract.

Canonical source:
- tr-knowledge/api-specs/platform/ONESOURCE-Common-Entities-Service-API.json

GET /administration/v1/entities accepts only offset, limit, sort, Fields, and
include_disabled as query parameters. Human-readable search and status matching
therefore happen locally after canonical pagination, so callers can find an
entity by recognizable business information without knowing its API ID.
"""

from __future__ import annotations

from typing import Any


_SEARCH_FIELDS = (
    "name",
    "short_name",
    "name1",
    "name2",
    "code",
    "entity_number",
    "description",
    "client_name",
    "client_number",
    "country",
    "country_label",
    "entity_type",
    "entity_type_label",
)


def _matches_search(entity: dict, search: str) -> bool:
    needle = search.strip().casefold()
    if not needle:
        return True
    return any(needle in str(entity.get(field, "")).casefold() for field in _SEARCH_FIELDS)


def _matches_status(entity: dict, status: str) -> bool:
    expected = status.strip().casefold()
    if not expected:
        return True
    return str(entity.get("status", "")).strip().casefold() == expected


def _non_negative_int(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def install_common_entities_contract(module: Any) -> None:
    """Install canonical paginated entity discovery and model-visible guidance."""

    async def ce_list_entities(
        search: str = "",
        status: str = "",
        offset: int = 0,
        limit: int = 100,
        sort: str = "id",
        fields: str = "",
        include_disabled: bool = False,
    ) -> dict:
        """List and locally filter entities using only canonical GET parameters."""
        try:
            page_offset = max(0, int(offset))
            page_limit = max(1, int(limit))
            current_offset = page_offset
            all_items: list[dict] = []
            first_meta: dict = {}
            source_total: int | None = None
            pages_fetched = 0

            while True:
                params: dict = {
                    "offset": current_offset,
                    "limit": page_limit,
                }
                if sort:
                    params["sort"] = sort
                if fields:
                    params["Fields"] = fields
                # A local status filter must inspect disabled records too; otherwise a
                # request for DISABLED entities could never match the canonical result.
                if include_disabled or status:
                    params["include_disabled"] = True

                page = await module._ce_get("administration/v1/entities", params=params)
                if isinstance(page, dict):
                    page_items = page.get("items", [])
                    if page.get("error") and not page_items:
                        return page
                    meta = page.get("_meta", {})
                    if isinstance(meta, dict):
                        if not first_meta:
                            first_meta = dict(meta)
                        total_hint = _non_negative_int(meta.get("total_results"))
                        if total_hint is not None:
                            source_total = total_hint
                elif isinstance(page, list):
                    page_items = page
                else:
                    page_items = []

                if not isinstance(page_items, list):
                    return {"error": "Common Entities returned a non-list items payload."}

                entity_items = [item for item in page_items if isinstance(item, dict)]
                all_items.extend(entity_items)
                pages_fetched += 1

                if not page_items or len(page_items) < page_limit:
                    break
                next_offset = current_offset + len(page_items)
                if source_total is not None and next_offset >= source_total:
                    break
                if next_offset <= current_offset:
                    return {"error": "Common Entities pagination did not advance."}
                current_offset = next_offset

            filtered = [
                entity
                for entity in all_items
                if _matches_search(entity, search) and _matches_status(entity, status)
            ]
            result_meta = dict(first_meta)
            result_meta.update(
                {
                    "total_results": len(filtered),
                    "items_count": len(filtered),
                    "source_total_results": source_total if source_total is not None else len(all_items),
                    "pages_fetched": pages_fetched,
                }
            )
            return {"_meta": result_meta, "items": filtered}
        except Exception as exc:
            return {"error": str(exc)}

    async def ce_create_entity(
        name: str,
        code: str,
        country: str = "",
        short_name: str = "",
        entity_type: str = "",
        effective_date: str = "",
    ) -> dict:
        """Create one entity without inventing an undocumented country default."""
        try:
            item: dict = {"name": name, "code": code}
            if country:
                item["country"] = country
            if short_name:
                item["short_name"] = short_name
            if entity_type:
                item["entity_type"] = entity_type
            if effective_date:
                item["effective_date"] = effective_date
            return await module._ce_post("administration/v1/entities", [item])
        except Exception as exc:
            return {"error": str(exc)}

    module.ce_list_entities = ce_list_entities
    module.ce_create_entity = ce_create_entity

    entity_tool = next(
        (tool for tool in module.TOOLS if tool.get("name") == "ce_list_entities"),
        None,
    )
    if entity_tool is not None:
        entity_tool["description"] = (
            "Discover ONESOURCE Common Entities by recognizable business information. "
            "Agent Josh retrieves every canonical page using only offset, limit, sort, Fields, "
            "and include_disabled, then applies optional search and status matching locally. "
            "Use returned names/codes for user selection and retain entity IDs internally."
        )
        entity_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "search": {
                    "type": "string",
                    "description": (
                        "Optional case-insensitive local match across entity names, codes, "
                        "business identifiers, client labels, country labels, and entity type."
                    ),
                },
                "status": {
                    "type": "string",
                    "description": (
                        "Optional case-insensitive exact status match applied locally. "
                        "Disabled records are included automatically when this is supplied."
                    ),
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "default": 0,
                    "description": "Canonical starting offset; all following pages are retrieved.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "default": 100,
                    "description": "Canonical number of entities requested per page.",
                },
                "sort": {
                    "type": "string",
                    "default": "id",
                    "description": "Canonical sort expression, for example name or -name.",
                },
                "fields": {
                    "type": "string",
                    "description": "Optional canonical Fields value sent with exact API casing.",
                },
                "include_disabled": {
                    "type": "boolean",
                    "default": False,
                    "description": "Include disabled entities in the canonical result set.",
                },
            },
            "required": [],
        }

    create_tool = next(
        (tool for tool in module.TOOLS if tool.get("name") == "ce_create_entity"),
        None,
    )
    if create_tool is not None:
        create_tool["description"] = (
            "Create a new ONESOURCE Common Entity using the canonical EntityBaseDTO array body. "
            "Agent Josh resolves Client Manager context into request headers; do not ask the user "
            "for a client ID. Country has no documented ISO semantics or default in this API, so "
            "send it only when supported product evidence or the user's business context supplies it. "
            "REQUIRES user confirmation before calling."
        )
        create_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Full legal entity name"},
                "code": {
                    "type": "string",
                    "description": "Unique business-recognizable entity code",
                },
                "country": {
                    "type": "string",
                    "description": (
                        "Optional Common Entities country value. The API does not publish an ISO "
                        "format, enum, or default; do not manufacture or translate this value."
                    ),
                },
                "short_name": {"type": "string", "description": "Optional short name"},
                "entity_type": {
                    "type": "string",
                    "description": "Optional canonical EntityBaseDTO entity type",
                },
                "effective_date": {
                    "type": "string",
                    "description": "Optional canonical entity effective date",
                },
            },
            "required": ["name", "code"],
        }

    module.HANDLERS["ce_list_entities"] = lambda args: ce_list_entities(**args)
    module.HANDLERS["ce_create_entity"] = lambda args: ce_create_entity(**args)
