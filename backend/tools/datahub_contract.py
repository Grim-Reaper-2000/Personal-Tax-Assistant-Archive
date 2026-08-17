"""Source-backed DataHub Query/catalog contract corrections.

Canonical sources:
- tr-knowledge/api-specs/datahub/datahub-query-service-10 (1).json
- tr-knowledge/api-specs/datahub/collection-service-10.json
- tr-knowledge/api-specs/datahub/api-1 (32).json (Blueprint Service)
- tr-knowledge/api-specs/datahub/template-service-10.json

Trial Balance collections require a financial-hierarchy `filter` when querying
records/results. Core DataHub catalogue list endpoints also expose canonical
filter/sort/offset/limit controls.
"""

from __future__ import annotations

from typing import Any


def install_datahub_contract(module: Any) -> None:
    """Install exact DataHub query and catalogue discovery controls."""

    def _query_params(filter: str, offset: int, limit: int, sort: str = "") -> dict:
        params: dict = {
            "offset": max(0, int(offset)),
            "limit": max(1, int(limit)),
        }
        if filter:
            params["filter"] = filter
        if sort:
            params["sort"] = sort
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

    async def dh_list_collections(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 200
    ) -> dict:
        try:
            return await module._dh_get(
                "data-hub/v1/query/collections",
                params=_query_params(filter, offset, limit, sort),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_list_collections_all(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 100
    ) -> dict:
        try:
            return await module._dh_get(
                "data-hub/v1/collections",
                params=_query_params(filter, offset, limit, sort),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_list_blueprints(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 100
    ) -> dict:
        try:
            return await module._dh_get(
                "data-hub/v1/blueprints",
                params=_query_params(filter, offset, limit, sort),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_list_templates(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 100
    ) -> dict:
        try:
            return await module._dh_get(
                "data-hub/v1/templates",
                params=_query_params(filter, offset, limit, sort),
            )
        except Exception as exc:
            return {"error": str(exc)}

    module.dh_get_collection_results = dh_get_collection_results
    module.dh_get_collection_records = dh_get_collection_records
    module.dh_list_collections = dh_list_collections
    module.dh_list_collections_all = dh_list_collections_all
    module.dh_list_blueprints = dh_list_blueprints
    module.dh_list_templates = dh_list_templates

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

    list_specs = {
        "dh_list_collections": (
            "List published DataHub collections using canonical filter, sort, offset and limit controls.",
            200,
        ),
        "dh_list_collections_all": (
            "List DataHub admin collections using canonical filter, sort, offset and limit controls.",
            100,
        ),
        "dh_list_blueprints": (
            "List DataHub blueprints using canonical filter, sort, offset and limit controls.",
            100,
        ),
        "dh_list_templates": (
            "List DataHub templates using canonical filter, sort, offset and limit controls.",
            100,
        ),
    }
    for name, (description, default_limit) in list_specs.items():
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

    module.HANDLERS["dh_get_collection_results"] = lambda args: dh_get_collection_results(**args)
    module.HANDLERS["dh_get_collection_records"] = lambda args: dh_get_collection_records(**args)
    module.HANDLERS["dh_list_collections"] = lambda args: dh_list_collections(**args)
    module.HANDLERS["dh_list_collections_all"] = lambda args: dh_list_collections_all(**args)
    module.HANDLERS["dh_list_blueprints"] = lambda args: dh_list_blueprints(**args)
    module.HANDLERS["dh_list_templates"] = lambda args: dh_list_templates(**args)
