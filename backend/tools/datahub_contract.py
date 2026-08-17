"""Source-backed DataHub Query Service contract corrections.

Canonical source:
- tr-knowledge/api-specs/datahub/datahub-query-service-10 (1).json

Trial Balance collections require a financial-hierarchy `filter` when querying
records/results. Query endpoints also expose offset/limit pagination. Preserve
the connector's latest-vs-explicit-version path selection while exposing those
canonical controls to the model.
"""

from __future__ import annotations

from typing import Any


def install_datahub_contract(module: Any) -> None:
    """Install exact DataHub collection result/record query controls."""

    def _query_params(filter: str, offset: int, limit: int) -> dict:
        params: dict = {
            "offset": max(0, int(offset)),
            "limit": max(1, int(limit)),
        }
        if filter:
            params["filter"] = filter
        return params

    async def dh_get_collection_results(
        collection_id: str,
        version: str = "latest",
        filter: str = "",
        offset: int = 0,
        limit: int = 200,
    ) -> dict:
        try:
            if str(version).lower() == "latest":
                path = f"data-hub/v1/query/collections/{collection_id}/results"
            else:
                path = (
                    f"data-hub/v1/query/collections/{collection_id}/versions/{version}/results"
                )
            return await module._dh_get(path, params=_query_params(filter, offset, limit))
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_collection_records(
        collection_id: str,
        version: str = "latest",
        filter: str = "",
        offset: int = 0,
        limit: int = 200,
    ) -> dict:
        try:
            if str(version).lower() == "latest":
                path = f"data-hub/v1/query/collections/{collection_id}/records"
            else:
                path = (
                    f"data-hub/v1/query/collections/{collection_id}/versions/{version}/records"
                )
            return await module._dh_get(path, params=_query_params(filter, offset, limit))
        except Exception as exc:
            return {"error": str(exc)}

    module.dh_get_collection_results = dh_get_collection_results
    module.dh_get_collection_records = dh_get_collection_records

    by_name = {tool.get("name"): tool for tool in module.TOOLS}
    for name, noun in (
        ("dh_get_collection_results", "aggregated results"),
        ("dh_get_collection_records", "records"),
    ):
        tool = by_name.get(name)
        if tool is None:
            continue
        tool["description"] = (
            f"Get DataHub collection {noun} from the latest or a specific version. "
            "Supports canonical filter/offset/limit query controls. For Trial Balance collections, "
            "pass the required financial-hierarchy filter rather than guessing or omitting it."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version": {
                    "type": "string",
                    "default": "latest",
                    "description": "Use 'latest' or an explicit collection version number",
                },
                "filter": {
                    "type": "string",
                    "description": (
                        "Optional Query Service filter. Required by the API for Trial Balance collections "
                        "to select the financial hierarchy node."
                    ),
                },
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "default": 200},
            },
            "required": ["collection_id"],
        }

    module.HANDLERS["dh_get_collection_results"] = lambda args: dh_get_collection_results(**args)
    module.HANDLERS["dh_get_collection_records"] = lambda args: dh_get_collection_records(**args)
