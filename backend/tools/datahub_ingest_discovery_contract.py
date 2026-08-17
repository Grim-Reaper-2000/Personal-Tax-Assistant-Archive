"""Source-backed DataHub Ingest Service discovery contracts.

Canonical source:
- tr-knowledge/api-specs/datahub/ingest-service-10 (1).json

The Ingest Service list endpoints for ingestions, integrations and extractions all
support the same canonical query controls: filter, sort, offset and limit.
"""

from __future__ import annotations

from typing import Any


def install_datahub_ingest_discovery_contract(module: Any) -> None:
    """Expose exact list controls for DataHub ingest discovery endpoints."""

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

    async def dh_list_ingestions(filter: str = "", sort: str = "", offset: int = 0, limit: int = 100) -> dict:
        return await _list("data-hub/v1/ingest/ingestions", filter, sort, offset, limit)

    async def dh_list_integrations(filter: str = "", sort: str = "", offset: int = 0, limit: int = 100) -> dict:
        return await _list("data-hub/v1/ingest/integrations", filter, sort, offset, limit)

    async def dh_list_extractions(filter: str = "", sort: str = "", offset: int = 0, limit: int = 100) -> dict:
        return await _list("data-hub/v1/ingest/extractions", filter, sort, offset, limit)

    module.dh_list_ingestions = dh_list_ingestions
    module.dh_list_integrations = dh_list_integrations
    module.dh_list_extractions = dh_list_extractions

    by_name = {tool.get("name"): tool for tool in module.TOOLS}
    descriptions = {
        "dh_list_ingestions": "List DataHub ingestions using canonical filter, sort, offset and limit query controls.",
        "dh_list_integrations": "List available DataHub integrations using canonical filter, sort, offset and limit query controls.",
        "dh_list_extractions": "List DataHub extractions using canonical filter, sort, offset and limit query controls.",
    }
    for name, description in descriptions.items():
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
                "limit": {"type": "integer", "minimum": 1, "default": 100},
            },
            "required": [],
        }

    module.HANDLERS["dh_list_ingestions"] = lambda args: dh_list_ingestions(**args)
    module.HANDLERS["dh_list_integrations"] = lambda args: dh_list_integrations(**args)
    module.HANDLERS["dh_list_extractions"] = lambda args: dh_list_extractions(**args)
