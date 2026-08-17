"""Source-backed DataHub Ingest Service discovery/read contracts.

Canonical source:
- tr-knowledge/api-specs/datahub/ingest-service-10 (1).json

The Ingest Service list endpoints for ingestions, integrations and extractions all
support filter/sort/offset/limit. Reader extensions also expose read-only workbook
structure and delimited-data preview endpoints.
"""

from __future__ import annotations

from typing import Any


def install_datahub_ingest_discovery_contract(module: Any) -> None:
    """Expose exact DataHub ingest discovery and reader actions."""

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

    async def dh_get_xlsx_named_ranges(ingestion_id: str) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/ingest/extensions/readers/xlsx-ingestions/{ingestion_id}/named-ranges"
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_xlsx_worksheets(ingestion_id: str) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/ingest/extensions/readers/xlsx-ingestions/{ingestion_id}/worksheets"
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_delimited_ingestion_records(
        ingestion_id: str,
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/ingest/extensions/readers/delimited-ingestions/{ingestion_id}/records",
                params={"offset": max(0, int(offset)), "limit": max(1, int(limit))},
            )
        except Exception as exc:
            return {"error": str(exc)}

    module.dh_list_ingestions = dh_list_ingestions
    module.dh_list_integrations = dh_list_integrations
    module.dh_list_extractions = dh_list_extractions
    module.dh_get_xlsx_named_ranges = dh_get_xlsx_named_ranges
    module.dh_get_xlsx_worksheets = dh_get_xlsx_worksheets
    module.dh_get_delimited_ingestion_records = dh_get_delimited_ingestion_records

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

    existing = {tool.get("name") for tool in module.TOOLS}
    reader_tools = [
        {
            "name": "dh_get_xlsx_named_ranges",
            "description": (
                "Get named ranges from an uploaded XLSX DataHub ingestion. Use this before building a "
                "template when named-range targeting may be available."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"ingestion_id": {"type": "string", "minLength": 1}},
                "required": ["ingestion_id"],
            },
        },
        {
            "name": "dh_get_xlsx_worksheets",
            "description": (
                "Get worksheet/tab details from an uploaded XLSX DataHub ingestion so template source "
                "configuration can use the actual workbook structure rather than guessed worksheet names."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"ingestion_id": {"type": "string", "minLength": 1}},
                "required": ["ingestion_id"],
            },
        },
        {
            "name": "dh_get_delimited_ingestion_records",
            "description": (
                "Preview parsed records from a delimited DataHub ingestion using canonical offset/limit controls."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "ingestion_id": {"type": "string", "minLength": 1},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "limit": {"type": "integer", "minimum": 1, "default": 100},
                },
                "required": ["ingestion_id"],
            },
        },
    ]
    for tool in reader_tools:
        if tool["name"] not in existing:
            module.TOOLS.append(tool)

    module.HANDLERS["dh_list_ingestions"] = lambda args: dh_list_ingestions(**args)
    module.HANDLERS["dh_list_integrations"] = lambda args: dh_list_integrations(**args)
    module.HANDLERS["dh_list_extractions"] = lambda args: dh_list_extractions(**args)
    module.HANDLERS["dh_get_xlsx_named_ranges"] = lambda args: dh_get_xlsx_named_ranges(**args)
    module.HANDLERS["dh_get_xlsx_worksheets"] = lambda args: dh_get_xlsx_worksheets(**args)
    module.HANDLERS["dh_get_delimited_ingestion_records"] = lambda args: dh_get_delimited_ingestion_records(**args)
