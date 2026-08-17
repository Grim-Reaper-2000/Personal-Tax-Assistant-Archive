"""Source-backed DataHub Query Comparisons read capabilities.

Canonical source:
- tr-knowledge/api-specs/datahub/Datahub Query Comparisons Service.json

Adds the read-only comparison workflow:
- list comparison definitions with filter/sort/pagination
- get one comparison by ID
- get filtered/paginated comparison results
- get the comparison download URL
"""

from __future__ import annotations

from typing import Any


def install_datahub_query_comparisons_contract(module: Any) -> None:
    """Expose canonical DataHub Query Comparisons read actions."""

    async def dh_list_query_comparisons(
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            params: dict = {"offset": max(0, int(offset)), "limit": max(1, int(limit))}
            if filter:
                params["filter"] = filter
            if sort:
                params["sort"] = sort
            return await module._dh_get("data-hub/v1/query/v2/comparisons", params=params)
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_query_comparison(comparison_id: str) -> dict:
        try:
            return await module._dh_get(f"data-hub/v1/query/v2/comparisons/{comparison_id}")
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_query_comparison_results(
        comparison_id: str,
        filter: str = "",
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            params: dict = {"offset": max(0, int(offset)), "limit": max(1, int(limit))}
            if filter:
                params["filter"] = filter
            return await module._dh_get(
                f"data-hub/v1/query/v2/comparisons/{comparison_id}/results",
                params=params,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_query_comparison_download(comparison_id: str) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/query/v2/comparisons/{comparison_id}/download"
            )
        except Exception as exc:
            return {"error": str(exc)}

    module.dh_list_query_comparisons = dh_list_query_comparisons
    module.dh_get_query_comparison = dh_get_query_comparison
    module.dh_get_query_comparison_results = dh_get_query_comparison_results
    module.dh_get_query_comparison_download = dh_get_query_comparison_download

    existing = {tool.get("name") for tool in module.TOOLS}
    if "dh_list_query_comparisons" not in existing:
        module.TOOLS.append({
            "name": "dh_list_query_comparisons",
            "description": "List DataHub Query Comparisons metadata using canonical filter, sort, offset and limit query controls.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "filter": {"type": "string"},
                    "sort": {"type": "string"},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "limit": {"type": "integer", "minimum": 1, "default": 100},
                },
                "required": [],
            },
        })

    if "dh_get_query_comparison" not in existing:
        module.TOOLS.append({
            "name": "dh_get_query_comparison",
            "description": "Retrieve one DataHub Query Comparison definition/metadata record by comparison ID.",
            "input_schema": {
                "type": "object",
                "properties": {"comparison_id": {"type": "string", "minLength": 1}},
                "required": ["comparison_id"],
            },
        })

    if "dh_get_query_comparison_results" not in existing:
        module.TOOLS.append({
            "name": "dh_get_query_comparison_results",
            "description": "Retrieve DataHub Query Comparison results by comparison ID with canonical status filter and pagination controls.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "comparison_id": {"type": "string", "minLength": 1},
                    "filter": {"type": "string", "description": "Canonical comparison-result status filter"},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "limit": {"type": "integer", "minimum": 1, "default": 100},
                },
                "required": ["comparison_id"],
            },
        })

    if "dh_get_query_comparison_download" not in existing:
        module.TOOLS.append({
            "name": "dh_get_query_comparison_download",
            "description": "Retrieve the canonical download URL for a DataHub Query Comparison by ID.",
            "input_schema": {
                "type": "object",
                "properties": {"comparison_id": {"type": "string", "minLength": 1}},
                "required": ["comparison_id"],
            },
        })

    module.HANDLERS["dh_list_query_comparisons"] = lambda args: dh_list_query_comparisons(**args)
    module.HANDLERS["dh_get_query_comparison"] = lambda args: dh_get_query_comparison(**args)
    module.HANDLERS["dh_get_query_comparison_results"] = lambda args: dh_get_query_comparison_results(**args)
    module.HANDLERS["dh_get_query_comparison_download"] = lambda args: dh_get_query_comparison_download(**args)
