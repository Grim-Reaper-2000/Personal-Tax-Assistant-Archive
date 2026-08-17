"""Source-backed DataHub Query/catalog contract corrections.

Canonical sources:
- tr-knowledge/api-specs/datahub/datahub-query-service-10 (1).json
- tr-knowledge/api-specs/datahub/collection-service-10.json
- tr-knowledge/api-specs/datahub/api-1 (32).json (Blueprint Service)
- tr-knowledge/api-specs/datahub/template-service-10.json

Trial Balance collections require a financial-hierarchy `filter` when querying
records/results. Query collection IDs and explicit versions are integers; the
only string version accepted by Agent Josh is the source-backed `latest`
convenience, which routes to the dedicated latest-version endpoints.
"""

from __future__ import annotations

from typing import Any


_LATEST_OR_VERSION_SCHEMA = {
    "oneOf": [
        {"type": "string", "enum": ["latest"]},
        {"type": "integer"},
    ],
    "default": "latest",
    "description": "Use 'latest' or an explicit integer collection version number",
}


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

    def _version_path(collection_id: int, version: int | str, suffix: str) -> tuple[str | None, dict | None]:
        if isinstance(version, str):
            if version.lower() == "latest":
                return f"data-hub/v1/query/collections/{int(collection_id)}/{suffix}", None
            return None, {
                "error": "invalid_collection_version",
                "message": "Use 'latest' or an integer DataHub collection version.",
            }
        try:
            version_number = int(version)
        except (TypeError, ValueError):
            return None, {
                "error": "invalid_collection_version",
                "message": "Use 'latest' or an integer DataHub collection version.",
            }
        return (
            f"data-hub/v1/query/collections/{int(collection_id)}/versions/{version_number}/{suffix}",
            None,
        )

    async def dh_get_collection(collection_id: int) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/query/collections/{int(collection_id)}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_collection_results(
        collection_id: int,
        version: int | str = "latest",
        filter: str = "",
        offset: int = 0,
        limit: int = 200,
    ) -> dict:
        try:
            path, error = _version_path(collection_id, version, "results")
            if error:
                return error
            return await module._dh_get(path, params=_query_params(filter, offset, limit))
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_collection_records(
        collection_id: int,
        version: int | str = "latest",
        filter: str = "",
        offset: int = 0,
        limit: int = 200,
    ) -> dict:
        try:
            path, error = _version_path(collection_id, version, "records")
            if error:
                return error
            return await module._dh_get(path, params=_query_params(filter, offset, limit))
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_results_download_url(
        collection_id: int,
        version: int,
        filter: str = "",
    ) -> dict:
        try:
            params = {"filter": filter} if filter else None
            return await module._dh_get(
                f"data-hub/v1/query/collections/{int(collection_id)}/versions/{int(version)}/results/download",
                params=params,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_custom_view_results(
        collection_id: int,
        version: int,
        custom_view_id: int,
        offset: int = 0,
        limit: int = 200,
        all_columns: bool = False,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/query/collections/{int(collection_id)}/versions/{int(version)}/custom-views/{int(custom_view_id)}/results",
                params={
                    "offset": max(0, int(offset)),
                    "limit": max(1, int(limit)),
                    "all_columns": bool(all_columns),
                },
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_custom_view_results_download_url(
        collection_id: int,
        version: int,
        custom_view_id: int,
        all_columns: bool = False,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/query/collections/{int(collection_id)}/versions/{int(version)}/custom-views/{int(custom_view_id)}/results/download",
                params={"all_columns": bool(all_columns)},
            )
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

    module.dh_get_collection = dh_get_collection
    module.dh_get_collection_results = dh_get_collection_results
    module.dh_get_collection_records = dh_get_collection_records
    module.dh_get_results_download_url = dh_get_results_download_url
    module.dh_get_custom_view_results = dh_get_custom_view_results
    module.dh_get_custom_view_results_download_url = dh_get_custom_view_results_download_url
    module.dh_list_collections = dh_list_collections
    module.dh_list_collections_all = dh_list_collections_all
    module.dh_list_blueprints = dh_list_blueprints
    module.dh_list_templates = dh_list_templates

    by_name = {tool.get("name"): tool for tool in module.TOOLS}

    tool = by_name.get("dh_get_collection")
    if tool is not None:
        tool["description"] = "Get a published DataHub Query collection by canonical integer collection ID."
        tool["input_schema"] = {
            "type": "object",
            "properties": {"collection_id": {"type": "integer"}},
            "required": ["collection_id"],
        }

    for name, noun in (
        ("dh_get_collection_results", "aggregated results"),
        ("dh_get_collection_records", "records"),
    ):
        tool = by_name.get(name)
        if tool is None:
            continue
        tool["description"] = (
            f"Get DataHub collection {noun} from the latest or a specific integer version. "
            "Supports canonical filter/offset/limit query controls. For Trial Balance collections, "
            "pass the required financial-hierarchy filter rather than guessing or omitting it."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": {"type": "integer"},
                "version": dict(_LATEST_OR_VERSION_SCHEMA),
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

    tool = by_name.get("dh_get_results_download_url")
    if tool is not None:
        tool["description"] = (
            "Get the presigned download URL for aggregated Query Service results from a specific "
            "integer collection version. Supports the canonical optional financial-hierarchy filter."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": {"type": "integer"},
                "version": {"type": "integer"},
                "filter": {
                    "type": "string",
                    "description": "Optional financial-hierarchy filter for Trial Balance results.",
                },
            },
            "required": ["collection_id", "version"],
        }

    if "dh_get_custom_view_results" not in by_name:
        module.TOOLS.append({
            "name": "dh_get_custom_view_results",
            "description": (
                "Get aggregated DataHub Query results for a specific collection version through a "
                "Blueprint Custom View. Supports canonical offset, limit and all_columns controls."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "collection_id": {"type": "integer"},
                    "version": {"type": "integer"},
                    "custom_view_id": {"type": "integer"},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "limit": {"type": "integer", "minimum": 1, "default": 200},
                    "all_columns": {"type": "boolean", "default": False},
                },
                "required": ["collection_id", "version", "custom_view_id"],
            },
            "authorization": {
                "risk": "read_only",
                "classification_source": "canonical_datahub_query_custom_view_results_get",
            },
        })

    if "dh_get_custom_view_results_download_url" not in by_name:
        module.TOOLS.append({
            "name": "dh_get_custom_view_results_download_url",
            "description": (
                "Get the presigned download URL for DataHub Query results produced by a specific "
                "Blueprint Custom View. Supports the canonical all_columns control."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "collection_id": {"type": "integer"},
                    "version": {"type": "integer"},
                    "custom_view_id": {"type": "integer"},
                    "all_columns": {"type": "boolean", "default": False},
                },
                "required": ["collection_id", "version", "custom_view_id"],
            },
            "authorization": {
                "risk": "read_only",
                "classification_source": "canonical_datahub_query_custom_view_results_download_get",
            },
        })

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

    module.HANDLERS["dh_get_collection"] = lambda args: dh_get_collection(**args)
    module.HANDLERS["dh_get_collection_results"] = lambda args: dh_get_collection_results(**args)
    module.HANDLERS["dh_get_collection_records"] = lambda args: dh_get_collection_records(**args)
    module.HANDLERS["dh_get_results_download_url"] = lambda args: dh_get_results_download_url(**args)
    module.HANDLERS["dh_get_custom_view_results"] = lambda args: dh_get_custom_view_results(**args)
    module.HANDLERS["dh_get_custom_view_results_download_url"] = (
        lambda args: dh_get_custom_view_results_download_url(**args)
    )
    module.HANDLERS["dh_list_collections"] = lambda args: dh_list_collections(**args)
    module.HANDLERS["dh_list_collections_all"] = lambda args: dh_list_collections_all(**args)
    module.HANDLERS["dh_list_blueprints"] = lambda args: dh_list_blueprints(**args)
    module.HANDLERS["dh_list_templates"] = lambda args: dh_list_templates(**args)
