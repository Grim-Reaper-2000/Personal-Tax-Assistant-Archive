"""Canonical OCT reports/exports contract corrections.

Sources:
- tr-knowledge/api-specs/oct/OCT-Reports-API.json
- tr-knowledge/api-specs/oct/OCT-Exports-API.json
"""

from __future__ import annotations

from typing import Any


def install_oct_reports_exports_contract(module: Any) -> None:
    """Install exact model-visible Reports/Exports behaviour."""

    async def _export_paged(path: str, body: dict, page: int, page_size: int) -> dict:
        size = max(1, int(page_size))
        page_num = max(1, int(page))
        offset = (page_num - 1) * size
        data = await module._oct_post_with_params(
            path,
            body,
            {"offset": offset, "take": size},
        )
        items = data if isinstance(data, list) else data.get("items", [])
        return {
            "page": page_num,
            "page_size": size,
            "offset": offset,
            "returned_count": len(items),
            "filter_applied": body or "none (all datasets)",
            "items": items,
        }

    async def oct_export_notes(
        dataset_id: str,
        entity_id: str = "",
        sheet_name: str = "",
        status: str = "",
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        try:
            body = await module._oct_export_filter(dataset_id, entity_id)
            if sheet_name:
                body["sheetName"] = sheet_name
            if status:
                body["status"] = status
            return await _export_paged("exports/notes", body, page, page_size)
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    async def oct_export_queries(
        dataset_id: str,
        entity_id: str = "",
        status: str = "",
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        try:
            body = await module._oct_export_filter(dataset_id, entity_id)
            if status:
                body["status"] = status
            return await _export_paged("exports/queries", body, page, page_size)
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    module.oct_export_notes = oct_export_notes
    module.oct_export_queries = oct_export_queries

    by_name = {tool.get("name"): tool for tool in module.TOOLS}

    report_status = by_name.get("oct_get_report_operation_status")
    if report_status is not None:
        report_status["description"] = (
            "Check the processing status of a queued OCT report. Canonical status values "
            "are In-Progress, Ready, or Invalid."
        )

    report_definition = by_name.get("oct_get_report_definition")
    if report_definition is not None:
        report_definition["input_schema"]["properties"]["report_id"]["type"] = "integer"

    execute_report = by_name.get("oct_execute_report")
    if execute_report is not None:
        execute_report["input_schema"]["properties"]["report_id"]["type"] = "integer"

    notes_tool = by_name.get("oct_export_notes")
    if notes_tool is not None:
        notes_tool["description"] = (
            "Fetch OCT review notes using the canonical export filters and server-side "
            "offset/take pagination. sheet_name is the calculation sheet name, not a UUID."
        )
        notes_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string"},
                "entity_id": {"type": "string"},
                "sheet_name": {"type": "string", "description": "OCT sheet name, not sheet UUID"},
                "status": {"type": "string"},
                "page": {"type": "integer", "default": 1},
                "page_size": {"type": "integer", "default": 50},
            },
            "required": ["dataset_id"],
        }

    queries_tool = by_name.get("oct_export_queries")
    if queries_tool is not None:
        queries_tool["description"] = (
            "Fetch OCT review queries using canonical filters and server-side offset/take pagination."
        )

    module.HANDLERS["oct_export_notes"] = lambda args: oct_export_notes(**args)
    module.HANDLERS["oct_export_queries"] = lambda args: oct_export_queries(**args)
