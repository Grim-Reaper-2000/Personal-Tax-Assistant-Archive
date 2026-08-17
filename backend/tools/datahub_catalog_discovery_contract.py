"""Source-backed DataHub catalogue discovery contracts.

Canonical sources:
- datahub-query-service-10 (1).json: GET /query/collections
- collection-service-10.json: GET /collections
- api-1 (32).json: GET /blueprints
- template-service-10.json: GET /templates

All four endpoints support filter, sort, offset and limit.
"""

from __future__ import annotations

from typing import Any


def install_datahub_catalog_discovery_contract(module: Any) -> None:
    """Expose canonical list controls across core DataHub catalogue services."""

    async def _list(path: str, filter: str = "", sort: str = "", offset: int = 0, limit: int = 100) -> dict:
        try:
            params: dict = {"offset": max(0, int(offset)), "limit": max(1, int(limit))}
            if filter:
                params["filter"] = filter
            if sort:
                params["sort"] = sort
            return await module._dh_get(path, params=params)
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_list_collections(filter: str = "", sort: str = "", offset: int = 0, limit: int = 200) -> dict:
        return await _list("data-hub/v1/query/collections", filter, sort, offset, limit)

    async def dh_list_collections_all(filter: str = "", sort: str = "", offset: int = 0, limit: int = 100) -> dict:
        return await _list("data-hub/v1/collections", filter, sort, offset, limit)

    async def dh_list_blueprints(filter: str = "", sort: str = "", offset: int = 0, limit: int = 100) -> dict:
        return await _list("data-hub/v1/blueprints", filter, sort, offset, limit)

    async def dh_list_templates(filter: str = "", sort: str = "", offset: int = 0, limit: int = 100) -> dict:
        return await _list("data-hub/v1/templates", filter, sort, offset, limit)

    module.dh_list_collections = dh_list_collections
    module.dh_list_collections_all = dh_list_collections_all
    module.dh_list_blueprints = dh_list_blueprints
    module.dh_list_templates = dh_list_templates

    by_name = {tool.get("name"): tool for tool in module.TOOLS}
    specs = {
        "dh_list_collections": ("List published DataHub collections using canonical filter, sort, offset and limit controls.", 200),
        "dh_list_collections_all": ("List DataHub admin collections using canonical filter, sort, offset and limit controls.", 100),
        "dh_list_blueprints": ("List DataHub blueprints using canonical filter, sort, offset and limit controls.", 100),
        "dh_list_templates": ("List DataHub templates using canonical filter, sort, offset and limit controls.", 100),
    }
    for name, (description, default_limit) in specs.items():
        tool = by_name.get(name)
        if tool is None:
            continue
        tool["description"] = description
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "filter": {"type": "string"},
                "sort": {"type": "string"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "default": default_limit},
            },
            "required": [],
        }

    module.HANDLERS["dh_list_collections"] = lambda args: dh_list_collections(**args)
    module.HANDLERS["dh_list_collections_all"] = lambda args: dh_list_collections_all(**args)
    module.HANDLERS["dh_list_blueprints"] = lambda args: dh_list_blueprints(**args)
    module.HANDLERS["dh_list_templates"] = lambda args: dh_list_templates(**args)
