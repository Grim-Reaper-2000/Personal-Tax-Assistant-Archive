"""Source-backed DataHub Ingest Service discovery/reader contracts.

Canonical source:
- tr-knowledge/api-specs/datahub/ingest-service-10 (1).json

The Ingest Service exposes catalogue discovery, workbook structure reads,
delimited record previews, and an XLSX preview workflow with a documented
PreviewRequest DTO.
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

    async def dh_create_xlsx_preview(
        ingestion_id: str,
        worksheet_index: int | None = None,
        worksheet_name: str = "",
        named_range: str = "",
        cell_range: str = "",
    ) -> dict:
        try:
            body: dict = {}
            if worksheet_index is not None:
                body["worksheet_index"] = int(worksheet_index)
            if worksheet_name:
                body["worksheet_name"] = worksheet_name
            if named_range:
                body["named_range"] = named_range
            if cell_range:
                body["cell_range"] = cell_range
            return await module._dh_post(
                f"data-hub/v1/ingest/extensions/readers/xlsx-ingestions/{ingestion_id}/previews",
                body,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_xlsx_preview(preview_id: int) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/ingest/extensions/readers/xlsx-ingestions/previews/{int(preview_id)}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_xlsx_preview_records(
        preview_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/ingest/extensions/readers/xlsx-ingestions/previews/{int(preview_id)}/records",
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
    module.dh_create_xlsx_preview = dh_create_xlsx_preview
    module.dh_get_xlsx_preview = dh_get_xlsx_preview
    module.dh_get_xlsx_preview_records = dh_get_xlsx_preview_records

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
            "description": "Get named ranges from an uploaded XLSX DataHub ingestion before building a template.",
            "input_schema": {
                "type": "object",
                "properties": {"ingestion_id": {"type": "string", "minLength": 1}},
                "required": ["ingestion_id"],
            },
        },
        {
            "name": "dh_get_xlsx_worksheets",
            "description": "Get worksheet/tab details from an uploaded XLSX DataHub ingestion so template source configuration can use real workbook structure.",
            "input_schema": {
                "type": "object",
                "properties": {"ingestion_id": {"type": "string", "minLength": 1}},
                "required": ["ingestion_id"],
            },
        },
        {
            "name": "dh_get_delimited_ingestion_records",
            "description": "Preview parsed records from a delimited DataHub ingestion using canonical offset/limit controls.",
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
        {
            "name": "dh_create_xlsx_preview",
            "description": (
                "Create a DataHub XLSX preview using the canonical PreviewRequest fields. Any of worksheet_index, "
                "worksheet_name, named_range and cell_range may be supplied; omitted fields are not invented. "
                "REQUIRES user confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "ingestion_id": {"type": "string", "minLength": 1},
                    "worksheet_index": {"type": "integer"},
                    "worksheet_name": {"type": "string"},
                    "named_range": {"type": "string"},
                    "cell_range": {"type": "string"},
                },
                "required": ["ingestion_id"],
            },
            "authorization": {
                "risk": "externally_consequential",
                "classification_source": "explicit_datahub_xlsx_preview_create",
            },
        },
        {
            "name": "dh_get_xlsx_preview",
            "description": "Get DataHub XLSX preview metadata/status by preview ID.",
            "input_schema": {
                "type": "object",
                "properties": {"preview_id": {"type": "integer"}},
                "required": ["preview_id"],
            },
        },
        {
            "name": "dh_get_xlsx_preview_records",
            "description": "Get parsed XLSX preview records by preview ID using canonical offset/limit pagination.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "preview_id": {"type": "integer"},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "limit": {"type": "integer", "minimum": 1, "default": 100},
                },
                "required": ["preview_id"],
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
    module.HANDLERS["dh_create_xlsx_preview"] = lambda args: dh_create_xlsx_preview(**args)
    module.HANDLERS["dh_get_xlsx_preview"] = lambda args: dh_get_xlsx_preview(**args)
    module.HANDLERS["dh_get_xlsx_preview_records"] = lambda args: dh_get_xlsx_preview_records(**args)
