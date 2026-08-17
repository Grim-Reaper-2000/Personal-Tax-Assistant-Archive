"""Source-backed GLM discovery, ID, and business-intent corrections.

Canonical source:
- tr-knowledge/api-specs/oct/OCT-General-Ledger-Manager-API.json

The legacy GLM module remains the transport implementation. This focused
installer corrects the model-visible/runtime contract without re-exposing
unsupported Blueprint or Job mutations.
"""

from __future__ import annotations

from typing import Any


UNSUPPORTED_GLM_TOOL_NAMES = {
    "glm_create_blueprint",
    "glm_update_blueprint_name",
    "glm_update_blueprint_column",
    "glm_update_job",
}

_INTEGER_ID = {"type": "integer"}
_TOPIC_ID = {
    "type": "string",
    "minLength": 24,
    "maxLength": 24,
    "pattern": "^[0-9a-fA-F]+$",
    "description": "Internal Trial Balance topic ID retained from discovery; never ask the user.",
}
_PAGE = {
    "offset": {"type": "integer", "minimum": 0, "default": 0},
    "limit": {"type": "integer", "minimum": 1, "default": 20},
}
_DETAIL_PAGE = {
    "offset": {"type": "integer", "minimum": 0, "default": 0},
    "limit": {"type": "integer", "minimum": 1, "default": 100},
}
_FILTER_SORT_PAGE = {
    "filter": {
        "type": "string",
        "description": "Source-backed GLM filter constructed internally from the user's business criteria.",
    },
    "sort": {
        "type": "string",
        "description": "Source-backed GLM sort expression constructed internally.",
    },
    **_PAGE,
}


def _params(filter: str, sort: str, offset: int, limit: int) -> dict:
    params: dict = {"offset": max(0, int(offset)), "limit": max(1, int(limit))}
    if filter:
        params["filter"] = filter
    if sort:
        params["sort"] = sort
    return params


def _items(value: Any, *keys: str) -> list[dict]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if not isinstance(value, dict):
        return []
    for key in keys + ("items", "data", "results"):
        candidate = value.get(key)
        if isinstance(candidate, list):
            return [item for item in candidate if isinstance(item, dict)]
    return []


def _tool(module: Any, name: str) -> dict | None:
    return next((tool for tool in module.TOOLS if tool.get("name") == name), None)


def _set_tool(
    module: Any,
    name: str,
    description: str,
    properties: dict,
    required: list[str] | None = None,
    *,
    authorization: dict | None = None,
) -> None:
    tool = _tool(module, name)
    if tool is None:
        tool = {"name": name}
        module.TOOLS.append(tool)
    tool["description"] = description
    tool["input_schema"] = {
        "type": "object",
        "properties": properties,
        "required": required or [],
    }
    if authorization is not None:
        tool["authorization"] = authorization


def install_glm_contract(module: Any) -> None:
    """Install canonical GLM picker, Master-TB, and journey contracts."""

    module.TOOLS[:] = [
        tool for tool in module.TOOLS
        if tool.get("name") not in UNSUPPORTED_GLM_TOOL_NAMES
    ]
    for name in UNSUPPORTED_GLM_TOOL_NAMES:
        module.HANDLERS.pop(name, None)

    async def glm_list_blueprint_custom_views(
        blueprint_id: int,
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = 20,
    ) -> dict:
        try:
            return await module._glm_get(
                f"blueprints/{int(blueprint_id)}/custom-views",
                _params(filter, sort, offset, limit),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_list_templates(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 20
    ) -> dict:
        try:
            return await module._glm_get("templates", _params(filter, sort, offset, limit))
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_list_ingestions(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 20
    ) -> dict:
        try:
            return await module._glm_get(
                "ingest/ingestions", _params(filter, sort, offset, limit)
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_list_files(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 20
    ) -> dict:
        try:
            return await module._glm_get(
                "ingest/files", _params(filter, sort, offset, limit)
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_list_trial_balances(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 20
    ) -> dict:
        try:
            return await module._glm_get("topics", _params(filter, sort, offset, limit))
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_list_master_tbs(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 20
    ) -> dict:
        try:
            return await module._glm_get("collections", _params(filter, sort, offset, limit))
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_list_jobs(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 20
    ) -> dict:
        try:
            return await module._glm_get("jobs", _params(filter, sort, offset, limit))
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_query_list_collections(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 20
    ) -> dict:
        try:
            return await module._glm_get(
                "query/collections", _params(filter, sort, offset, limit)
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_list_all_versions(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 20
    ) -> dict:
        try:
            return await module._glm_get(
                "collections/collection-versions",
                _params(filter, sort, offset, limit),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_get_trial_balance_records(
        topic_id: str,
        offset: int = 0,
        limit: int = 100,
        filter: str = "",
        sort: str = "",
    ) -> dict:
        try:
            return await module._glm_get(
                f"topics/{topic_id}/records",
                _params(filter, sort, offset, limit),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_get_unavailable_values(
        topic_id: str, offset: int = 0, limit: int = 100
    ) -> dict:
        try:
            return await module._glm_get(
                f"topics/{topic_id}/records/unavailable-values",
                {"offset": max(0, int(offset)), "limit": max(1, int(limit))},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_list_download_tasks(
        topic_id: str, offset: int = 0, limit: int = 100
    ) -> dict:
        try:
            return await module._glm_get(
                f"topics/{topic_id}/tasks/download",
                {"offset": max(0, int(offset)), "limit": max(1, int(limit))},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_get_master_tb_columns(
        collection_id: int, offset: int = 0, limit: int = 100
    ) -> dict:
        try:
            return await module._glm_get(
                f"collections/{int(collection_id)}/columns",
                {"offset": max(0, int(offset)), "limit": max(1, int(limit))},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_get_master_tb_records(
        collection_id: int,
        offset: int = 0,
        limit: int = 100,
        filter: str = "",
    ) -> dict:
        try:
            params = {"offset": max(0, int(offset)), "limit": max(1, int(limit))}
            if filter:
                params["filter"] = filter
            return await module._glm_get(
                f"collections/{int(collection_id)}/records", params
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_list_master_tb_versions(
        collection_id: int, offset: int = 0, limit: int = 100
    ) -> dict:
        try:
            return await module._glm_get(
                f"collections/{int(collection_id)}/versions",
                {"offset": max(0, int(offset)), "limit": max(1, int(limit))},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_get_version_records(
        collection_id: int,
        version_number: int,
        offset: int = 0,
        limit: int = 100,
        filter: str = "",
    ) -> dict:
        try:
            params = {"offset": max(0, int(offset)), "limit": max(1, int(limit))}
            if filter:
                params["filter"] = filter
            return await module._glm_get(
                f"collections/{int(collection_id)}/versions/{int(version_number)}/records",
                params,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_get_version_recordsets(
        collection_id: int,
        version_number: int,
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._glm_get(
                f"collections/{int(collection_id)}/versions/{int(version_number)}/recordsets",
                {"offset": max(0, int(offset)), "limit": max(1, int(limit))},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_get_version_columns(
        collection_id: int,
        version_number: int,
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._glm_get(
                f"collections/{int(collection_id)}/versions/{int(version_number)}/columns",
                {"offset": max(0, int(offset)), "limit": max(1, int(limit))},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_get_recordsets(
        collection_id: int, offset: int = 0, limit: int = 100
    ) -> dict:
        try:
            return await module._glm_get(
                f"collections/{int(collection_id)}/recordsets",
                {"offset": max(0, int(offset)), "limit": max(1, int(limit))},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_add_recordsets(collection_id: int, recordsets: list[dict]) -> dict:
        try:
            selected: list[dict] = []
            for item in recordsets or []:
                if not isinstance(item, dict) or not item.get("topic_id") or not item.get("name"):
                    return {
                        "error": "invalid_recordset_selection",
                        "message": (
                            "Every selected Trial Balance requires its internally retained topic_id "
                            "and a recognizable recordset name."
                        ),
                    }
                selected.append({"topic_id": str(item["topic_id"]), "name": str(item["name"])})
            if not selected:
                return {
                    "error": "needs_recordsets",
                    "message": "Select at least one Trial Balance through glm_list_trial_balances.",
                }
            result = await module._glm_patch(
                f"collections/{int(collection_id)}/recordsets",
                {"recordsets": selected},
            )
            if isinstance(result, dict):
                result.setdefault("selected_recordset_count", len(selected))
                result.setdefault("operation_shape", "native_list_request")
            return result
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_query_get_results(
        collection_id: int,
        version: int | str = "latest",
        filter: str = "",
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            if version == "latest":
                path = f"query/collections/{int(collection_id)}/results"
            else:
                path = f"query/collections/{int(collection_id)}/versions/{int(version)}/results"
            params = {"offset": max(0, int(offset)), "limit": max(1, int(limit))}
            if filter:
                params["filter"] = filter
            return await module._glm_get(path, params)
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_query_download_results(
        collection_id: int, version: int, filter: str = ""
    ) -> dict:
        try:
            params = {"filter": filter} if filter else None
            return await module._glm_get(
                f"query/collections/{int(collection_id)}/versions/{int(version)}/results/download",
                params,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_query_get_custom_view_columns(
        collection_id: int,
        version: int,
        custom_view_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._glm_get(
                f"query/collections/{int(collection_id)}/versions/{int(version)}/custom-views/"
                f"{int(custom_view_id)}/columns",
                {"offset": max(0, int(offset)), "limit": max(1, int(limit))},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_query_get_custom_view_records(
        collection_id: int,
        version: int,
        custom_view_id: int,
        filter: str = "",
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            params = {"offset": max(0, int(offset)), "limit": max(1, int(limit))}
            if filter:
                params["filter"] = filter
            return await module._glm_get(
                f"query/collections/{int(collection_id)}/versions/{int(version)}/custom-views/"
                f"{int(custom_view_id)}/records",
                params,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_query_get_custom_view_results(
        collection_id: int,
        version: int,
        custom_view_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._glm_get(
                f"query/collections/{int(collection_id)}/versions/{int(version)}/custom-views/"
                f"{int(custom_view_id)}/results",
                {"offset": max(0, int(offset)), "limit": max(1, int(limit))},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_query_download_custom_view(
        collection_id: int, version: int, custom_view_id: int
    ) -> dict:
        try:
            return await module._glm_get(
                f"query/collections/{int(collection_id)}/versions/{int(version)}/custom-views/"
                f"{int(custom_view_id)}/results/download"
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_create_version_association(
        collection_id: int,
        version_number: int,
        product: str,
        target_name: str = "",
        association: str = "",
        external_id: str = "",
    ) -> dict:
        try:
            normalized_product = product.upper().strip()
            if normalized_product not in {"OCT", "OSR"}:
                return {
                    "error": "unsupported_association_product",
                    "message": "Choose the canonical target product OCT or OSR.",
                }

            target = association or external_id
            candidates: list[dict] = []
            if not target:
                if not target_name:
                    return {
                        "error": "needs_target_selection",
                        "message": (
                            "Choose a recognizable OCT dataset or OSR reporting entity; "
                            "Agent Josh will resolve its ID internally."
                        ),
                    }
                from tools import onesource

                if normalized_product == "OCT":
                    response = await onesource.oct_get_datasets(search=target_name)
                    candidates = _items(response, "datasets")
                else:
                    response = await onesource.sr_get_reporting_entities(search=target_name)
                    candidates = _items(response, "entities", "reportingEntities")

                exact = [
                    item for item in candidates
                    if str(item.get("name", "")).casefold() == target_name.casefold()
                    or str(item.get("code", "")).casefold() == target_name.casefold()
                ]
                selected = exact if len(exact) == 1 else candidates
                if len(selected) != 1:
                    return {
                        "error": "needs_target_selection",
                        "message": f"Select one recognizable {normalized_product} target.",
                        "candidates": [
                            {
                                key: item.get(key)
                                for key in ("name", "code", "year", "period", "status")
                                if item.get(key) is not None
                            }
                            for item in selected[:20]
                        ],
                    }
                target = str(
                    selected[0].get("id")
                    or selected[0].get("datasetId")
                    or selected[0].get("entityId")
                    or ""
                )
                if not target:
                    return {
                        "error": "target_id_unavailable",
                        "message": "The selected discovery result did not expose an association ID.",
                    }

            return await module._glm_post(
                f"collections/{int(collection_id)}/versions/{int(version_number)}/associations",
                {"association": target},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def glm_delete_version_association(
        collection_id: int,
        version_number: int,
        association: str = "",
        external_id: str = "",
    ) -> dict:
        try:
            target = association or external_id
            if not target:
                return {
                    "error": "needs_association_selection",
                    "message": "Select an existing association from glm_get_version_associations.",
                }
            return await module._glm_delete(
                f"collections/{int(collection_id)}/versions/{int(version_number)}/associations/{target}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    functions = {
        "glm_list_blueprint_custom_views": glm_list_blueprint_custom_views,
        "glm_list_templates": glm_list_templates,
        "glm_list_ingestions": glm_list_ingestions,
        "glm_list_files": glm_list_files,
        "glm_list_trial_balances": glm_list_trial_balances,
        "glm_list_master_tbs": glm_list_master_tbs,
        "glm_list_jobs": glm_list_jobs,
        "glm_query_list_collections": glm_query_list_collections,
        "glm_list_all_versions": glm_list_all_versions,
        "glm_get_trial_balance_records": glm_get_trial_balance_records,
        "glm_get_unavailable_values": glm_get_unavailable_values,
        "glm_list_download_tasks": glm_list_download_tasks,
        "glm_get_master_tb_columns": glm_get_master_tb_columns,
        "glm_get_master_tb_records": glm_get_master_tb_records,
        "glm_list_master_tb_versions": glm_list_master_tb_versions,
        "glm_get_version_records": glm_get_version_records,
        "glm_get_version_recordsets": glm_get_version_recordsets,
        "glm_get_version_columns": glm_get_version_columns,
        "glm_get_recordsets": glm_get_recordsets,
        "glm_add_recordsets": glm_add_recordsets,
        "glm_query_get_results": glm_query_get_results,
        "glm_query_download_results": glm_query_download_results,
        "glm_query_get_custom_view_columns": glm_query_get_custom_view_columns,
        "glm_query_get_custom_view_records": glm_query_get_custom_view_records,
        "glm_query_get_custom_view_results": glm_query_get_custom_view_results,
        "glm_query_download_custom_view": glm_query_download_custom_view,
        "glm_create_version_association": glm_create_version_association,
        "glm_delete_version_association": glm_delete_version_association,
    }
    for name, function in functions.items():
        setattr(module, name, function)
        module.HANDLERS[name] = lambda args, fn=function: fn(**args)

    annotation_updates = {
        "glm_get_master_tb": {"collection_id": int},
        "glm_update_master_tb": {"collection_id": int},
        "glm_publish_master_tb": {"collection_id": int},
        "glm_unpublish_master_tb": {"collection_id": int},
        "glm_delete_latest_version": {"collection_id": int},
        "glm_get_version": {"collection_id": int, "version_number": int},
        "glm_update_version_description": {"collection_id": int, "version_number": int},
        "glm_update_version_columns": {"collection_id": int, "version_number": int},
        "glm_get_version_associations": {"collection_id": int, "version_number": int},
        "glm_download_version": {"collection_id": int, "version_number": int},
        "glm_download_version_filtered": {"collection_id": int, "version_number": int},
        "glm_add_recordset": {"collection_id": int},
        "glm_update_recordset": {"collection_id": int, "recordset_id": int},
        "glm_remove_recordset": {"collection_id": int, "recordset_id": int},
        "glm_query_get_collection": {"collection_id": int},
        "glm_query_get_records": {"collection_id": int, "version": int | str},
        "glm_create_blueprint_custom_view": {"blueprint_id": int},
        "glm_get_blueprint_custom_view": {"blueprint_id": int, "custom_view_id": int},
        "glm_push_tb_to_oct": {"collection_id": int, "version": int},
        "glm_push_tb_to_osr": {"collection_id": int, "version": int},
        "glm_compare_two_periods": {
            "collection_id": int,
            "version_1": int,
            "version_2": int,
        },
    }
    for name, annotations in annotation_updates.items():
        function = getattr(module, name, None)
        if function is not None:
            function.__annotations__.update(annotations)

    catalogue_guidance = {
        "glm_list_blueprints": (
            "Discover canonical read-only GLM Data Fields by recognizable name/type using source-backed "
            "filter, sort, offset and limit. Present human choices and retain the Blueprint ID/version "
            "internally for Processing Instructions, Master TBs and Consolidations."
        ),
        "glm_list_templates": (
            "Discover GLM Processing Instructions by recognizable name, Data Field and status using "
            "canonical filter, sort, offset and limit. Retain template IDs internally."
        ),
        "glm_list_ingestions": (
            "Discover GLM Data Queue ingestions by recognizable file/name, year, period and status using "
            "canonical filter, sort, offset and limit; retain ingestion IDs internally."
        ),
        "glm_list_files": (
            "Discover GLM Data Queue files by recognizable filename, year, period and status using "
            "canonical filter, sort, offset and limit; retain file and ingestion IDs internally."
        ),
        "glm_list_trial_balances": (
            "Discover processed GLM Trial Balances by recognizable name, year, period and status using "
            "canonical filter, sort, offset and limit. Present matches and retain topic IDs internally "
            "for records, diagnostics, reprocessing, download and Master-TB recordsets."
        ),
        "glm_list_master_tbs": (
            "Discover GLM Master Trial Balances by recognizable name, year, period and publish status "
            "using canonical filter, sort, offset and limit. Present matches and retain the canonical "
            "integer collection ID internally."
        ),
        "glm_list_jobs": (
            "Discover GLM processing jobs by recognizable name, year, period and status using canonical "
            "filter, sort, offset and limit. Retain job IDs internally for polling, then discover the "
            "resulting Trial Balance with glm_list_trial_balances."
        ),
        "glm_query_list_collections": (
            "Discover published GLM Master Trial Balances available to Query by recognizable name, year, "
            "period and status using canonical filter, sort, offset and limit. Retain integer collection "
            "and version IDs internally for results, records, Consolidations and downloads."
        ),
        "glm_list_all_versions": (
            "Discover Master-TB versions across collections using canonical filter, sort, offset and limit. "
            "Start from human Master-TB selection and present recognizable version/period metadata; retain "
            "integer collection and version identifiers internally."
        ),
    }
    for name, description in catalogue_guidance.items():
        tool = _tool(module, name)
        if tool is not None:
            tool["description"] = description
            tool["input_schema"] = {
                "type": "object",
                "properties": dict(_FILTER_SORT_PAGE),
                "required": [],
            }

    _set_tool(
        module,
        "glm_list_blueprint_custom_views",
        "Discover named GLM Consolidations for a selected read-only Data Field using canonical filter, "
        "sort, offset and limit. The integer Blueprint and Consolidation IDs are retained internally.",
        {"blueprint_id": dict(_INTEGER_ID), **_FILTER_SORT_PAGE},
        ["blueprint_id"],
    )

    collection_tools = {
        "glm_get_master_tb", "glm_update_master_tb", "glm_get_master_tb_columns",
        "glm_get_master_tb_records", "glm_publish_master_tb", "glm_unpublish_master_tb",
        "glm_list_master_tb_versions", "glm_delete_latest_version", "glm_get_version",
        "glm_update_version_description", "glm_get_version_records", "glm_get_version_recordsets",
        "glm_get_version_columns", "glm_update_version_columns", "glm_get_version_associations",
        "glm_create_version_association", "glm_delete_version_association", "glm_download_version",
        "glm_download_version_filtered", "glm_get_recordsets", "glm_add_recordset",
        "glm_update_recordset", "glm_remove_recordset", "glm_query_get_collection",
        "glm_query_get_results", "glm_query_get_records", "glm_query_download_results",
        "glm_query_get_custom_view_columns", "glm_query_get_custom_view_records",
        "glm_query_get_custom_view_results", "glm_query_download_custom_view",
        "glm_push_tb_to_oct", "glm_push_tb_to_osr", "glm_compare_two_periods",
    }
    version_number_tools = {
        "glm_get_version", "glm_update_version_description", "glm_get_version_records",
        "glm_get_version_recordsets", "glm_get_version_columns", "glm_update_version_columns",
        "glm_get_version_associations", "glm_create_version_association",
        "glm_delete_version_association", "glm_download_version", "glm_download_version_filtered",
    }
    query_version_tools = {
        "glm_query_download_results", "glm_query_get_custom_view_columns",
        "glm_query_get_custom_view_records", "glm_query_get_custom_view_results",
        "glm_query_download_custom_view", "glm_push_tb_to_oct", "glm_push_tb_to_osr",
    }
    for name in collection_tools:
        tool = _tool(module, name)
        properties = (tool or {}).get("input_schema", {}).get("properties", {})
        if "collection_id" in properties:
            properties["collection_id"] = {
                "type": "integer",
                "description": "Internal canonical Master-TB ID retained from human discovery.",
            }
        if name in version_number_tools and "version_number" in properties:
            properties["version_number"] = {
                "type": "integer",
                "description": "Internal canonical version number retained from version discovery.",
            }
        if name in query_version_tools and "version" in properties:
            properties["version"] = {
                "type": "integer",
                "description": "Internal canonical version number retained from version discovery.",
            }
    for name in ("glm_update_recordset", "glm_remove_recordset"):
        tool = _tool(module, name)
        properties = (tool or {}).get("input_schema", {}).get("properties", {})
        if "recordset_id" in properties:
            properties["recordset_id"] = {
                "type": "integer",
                "description": "Internal canonical recordset ID retained from recordset discovery.",
            }
    latest_or_version = {
        "oneOf": [
            {"type": "integer"},
            {"type": "string", "enum": ["latest"]},
        ],
        "description": "Internal integer version from discovery, or the canonical latest-version route.",
    }
    for name in ("glm_query_get_results", "glm_query_get_records"):
        _tool(module, name)["input_schema"]["properties"]["version"] = dict(latest_or_version)
    for name in (
        "glm_query_get_custom_view_results",
        "glm_query_download_custom_view",
    ):
        properties = _tool(module, name)["input_schema"]["properties"]
        properties["custom_view_id"] = {
            "type": "integer",
            "description": "Internal canonical Consolidation ID retained from discovery.",
        }

    paged_updates = {
        "glm_get_master_tb_columns": {**_DETAIL_PAGE},
        "glm_get_master_tb_records": {**_DETAIL_PAGE, "filter": _FILTER_SORT_PAGE["filter"]},
        "glm_list_master_tb_versions": {**_DETAIL_PAGE},
        "glm_get_version_records": {**_DETAIL_PAGE, "filter": _FILTER_SORT_PAGE["filter"]},
        "glm_get_version_recordsets": {**_DETAIL_PAGE},
        "glm_get_version_columns": {**_DETAIL_PAGE},
        "glm_get_recordsets": {**_DETAIL_PAGE},
        "glm_query_get_results": {**_DETAIL_PAGE, "filter": _FILTER_SORT_PAGE["filter"]},
        "glm_query_download_results": {"filter": _FILTER_SORT_PAGE["filter"]},
        "glm_query_get_custom_view_results": {**_DETAIL_PAGE},
    }
    for name, additions in paged_updates.items():
        tool = _tool(module, name)
        if tool is not None:
            tool["input_schema"]["properties"].update(additions)

    _set_tool(
        module,
        "glm_get_trial_balance_records",
        "Read records only after selecting a recognizable Trial Balance with glm_list_trial_balances. "
        "Retain topic ID internally and construct source-backed record filter/sort expressions from the "
        "user's criteria; do not ask for IDs or filter syntax.",
        {"topic_id": dict(_TOPIC_ID), **_FILTER_SORT_PAGE},
        ["topic_id"],
    )
    _set_tool(
        module,
        "glm_get_unavailable_values",
        "Inspect unavailable/error summaries for the Trial Balance selected through "
        "glm_list_trial_balances. Retain topic ID internally and present affected records/errors for "
        "human reprocess selection.",
        {"topic_id": dict(_TOPIC_ID), **_DETAIL_PAGE},
        ["topic_id"],
    )
    _set_tool(
        module,
        "glm_list_download_tasks",
        "List download tasks for the Trial Balance selected through glm_list_trial_balances. Retain topic "
        "and task IDs internally and use canonical paging.",
        {"topic_id": dict(_TOPIC_ID), **_DETAIL_PAGE},
        ["topic_id"],
    )

    trial_guidance = {
        "glm_get_trial_balance": "Get metadata for the Trial Balance selected by human name/year/period/status through glm_list_trial_balances; retain topic ID internally.",
        "glm_get_trial_balance_columns": "Get Data Field columns for the Trial Balance selected through glm_list_trial_balances; retain topic ID internally.",
        "glm_reprocess_trial_balance": "Reprocess selected records only after Trial Balance discovery and unavailable/error inspection. Present affected record/error information, convert the human selection to the canonical records range internally, and confirm the exact scope. REQUIRES user confirmation.",
        "glm_create_download_task": "Create a download task for the Trial Balance selected through glm_list_trial_balances; retain topic ID internally and confirm selected statuses/columns. REQUIRES user confirmation.",
        "glm_get_download_task": "Poll the download task created for the selected Trial Balance; retain topic/task IDs internally.",
    }
    for name, description in trial_guidance.items():
        tool = _tool(module, name)
        if tool is not None:
            tool["description"] = description
            topic = tool.get("input_schema", {}).get("properties", {}).get("topic_id")
            if isinstance(topic, dict):
                topic["description"] = _TOPIC_ID["description"]

    tool = _tool(module, "glm_get_recordsets")
    if tool:
        tool["description"] = (
            "After selecting a Master TB by recognizable name/year/period, list its recordsets with "
            "canonical paging. Present linked Trial Balance names and retain integer collection/recordset "
            "IDs internally."
        )
    tool = _tool(module, "glm_add_recordset")
    if tool:
        tool["description"] = (
            "Canonical single-item POST: add exactly one Trial Balance selected through "
            "glm_list_trial_balances to the selected Master TB. Retain collection/topic IDs internally; "
            "this tool does not claim or simulate multi-recordset behaviour. REQUIRES user confirmation."
        )
        props = tool["input_schema"]["properties"]
        props["topic_id"] = dict(_TOPIC_ID)
        props["name"]["description"] = "Recognizable recordset name based on the selected Trial Balance."
    _set_tool(
        module,
        "glm_add_recordsets",
        "Canonical native multi-recordset PATCH proven by AddRecordsetsRequest: add the complete "
        "human-selected Trial Balance population in one GLM call, never a silent loop. Resolve topics "
        "through glm_list_trial_balances, retain IDs internally, confirm the exact population, and "
        "surface the canonical response. REQUIRES user confirmation.",
        {
            "collection_id": {
                "type": "integer",
                "description": "Internal Master-TB ID retained from glm_list_master_tbs.",
            },
            "recordsets": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "properties": {
                        "topic_id": dict(_TOPIC_ID),
                        "name": {"type": "string"},
                    },
                    "required": ["topic_id", "name"],
                    "additionalProperties": False,
                },
            },
        },
        ["collection_id", "recordsets"],
        authorization={
            "risk": "externally_consequential",
            "classification_source": "canonical_glm_add_recordsets_patch",
        },
    )
    for name, verb in (("glm_update_recordset", "Rename"), ("glm_remove_recordset", "Remove")):
        tool = _tool(module, name)
        if tool:
            tool["description"] = (
                f"{verb} one recordset selected by recognizable Trial Balance/name after Master-TB "
                "recordset discovery. Retain canonical integer collection/recordset IDs internally. "
                "REQUIRES user confirmation."
            )

    pi_guidance = {
        "glm_create_template": (
            "Create a GLM Processing Instruction after selecting the read-only Data Field through "
            "glm_list_blueprints/glm_get_blueprint and discovering recognizable source columns through "
            "ingestion records or XLSX worksheet/range preview metadata. Blueprint IDs, versions and API "
            "column names are internally retained, not user homework. REQUIRES user confirmation."
        ),
        "glm_update_template": (
            "Update the selected GLM Processing Instruction using Data Field metadata and current "
            "ingestion/source metadata. Present recognizable source/Data Field columns and retain the "
            "template ID and API column names internally. REQUIRES user confirmation."
        ),
        "glm_create_job": (
            "Create a GLM processing job only after ingestion/file discovery or upload and Processing "
            "Instruction selection. Retain ingestion/template IDs internally, confirm name/year/period, "
            "carry the returned job ID to glm_get_job, then discover the resulting Trial Balance through "
            "glm_list_trial_balances. Job update is unsupported. REQUIRES user confirmation."
        ),
        "glm_get_job": (
            "Poll/get the job returned by glm_create_job using its internally retained ID. On completion, "
            "discover the resulting recognizable Trial Balance with glm_list_trial_balances."
        ),
    }
    for name, description in pi_guidance.items():
        tool = _tool(module, name)
        if tool:
            tool["description"] = description
    for name in ("glm_create_template", "glm_update_template", "glm_create_job", "glm_get_job"):
        tool = _tool(module, name)
        for field in ("blueprint_id", "template_id", "ingestion_id", "job_id"):
            prop = (tool or {}).get("input_schema", {}).get("properties", {}).get(field)
            if isinstance(prop, dict):
                prop["description"] = "Internal ID retained from the preceding GLM discovery step."

    master_create = _tool(module, "glm_create_master_tb")
    if master_create:
        master_create["description"] = (
            "Create a GLM Master Trial Balance after the user selects a recognizable read-only Data "
            "Field through glm_list_blueprints. Retain exact Blueprint metadata internally. The existing "
            "blueprint_version=1 compatibility default remains unresolved evidence, not a general rule; "
            "never infer or generalise it. REQUIRES user confirmation."
        )
        blueprint_version = master_create["input_schema"]["properties"].get("blueprint_version")
        if isinstance(blueprint_version, dict):
            blueprint_version["description"] = (
                "Internal version from selected Blueprint metadata; legacy default 1 is unresolved and must not be generalised."
            )

    custom_view = _tool(module, "glm_create_blueprint_custom_view")
    if custom_view:
        custom_view["description"] = (
            "Create the canonical GLM Consolidation/custom view for the selected read-only Data Field; "
            "this is distinct from forbidden Blueprint mutation. Select group_by and aggregation source "
            "columns from Data Field metadata returned by glm_get_blueprint and retain exact API column "
            "names internally. "
            "REQUIRES user confirmation."
        )
        props = custom_view["input_schema"]["properties"]
        props["blueprint_id"] = {
            "type": "integer",
            "description": "Internal canonical ID retained from selected Data Field metadata.",
        }
        for field in ("group_by", "aggregation", "columns"):
            if field in props:
                props[field]["description"] = (
                    "Internal source-column selection derived from Data Field metadata; never ask for API column names."
                )
    get_custom_view = _tool(module, "glm_get_blueprint_custom_view")
    if get_custom_view:
        props = get_custom_view["input_schema"]["properties"]
        props["blueprint_id"] = dict(_INTEGER_ID)
        props["custom_view_id"] = dict(_INTEGER_ID)
        get_custom_view["description"] = (
            "Get a named GLM Consolidation selected through glm_list_blueprint_custom_views; retain the "
            "operation-specific integer Data Field and Consolidation IDs internally."
        )

    custom_query_base = {
        "collection_id": {
            "type": "integer",
            "description": "Internal Master-TB ID retained from human discovery.",
        },
        "version": {
            "type": "integer",
            "description": "Internal version number retained from version discovery.",
        },
        "custom_view_id": {
            "type": "integer",
            "description": "Internal Consolidation ID retained from selected Data Field metadata.",
        },
    }
    _set_tool(
        module,
        "glm_query_get_custom_view_columns",
        "List columns for the chosen named Consolidation after Master-TB and integer version discovery. "
        "Retain all IDs internally and use canonical paging.",
        {**custom_query_base, **_DETAIL_PAGE},
        ["collection_id", "version", "custom_view_id"],
        authorization={
            "risk": "read_only",
            "classification_source": "canonical_glm_query_custom_view_columns_get",
        },
    )
    _set_tool(
        module,
        "glm_query_get_custom_view_records",
        "Read records for the chosen named Consolidation after Master-TB and integer version discovery. "
        "Construct source-backed filters internally; retain all IDs and filter syntax internally.",
        {**custom_query_base, **_DETAIL_PAGE, "filter": _FILTER_SORT_PAGE["filter"]},
        ["collection_id", "version", "custom_view_id"],
        authorization={
            "risk": "read_only",
            "classification_source": "canonical_glm_query_custom_view_records_get",
        },
    )
    for name, action in (
        ("glm_query_get_collection", "read published metadata"),
        ("glm_query_get_results", "read aggregated results"),
        ("glm_query_get_records", "read records"),
        ("glm_query_download_results", "download results"),
        ("glm_query_get_custom_view_results", "read Consolidation results"),
        ("glm_query_download_custom_view", "download Consolidation results"),
    ):
        tool = _tool(module, name)
        if tool:
            tool["description"] = (
                f"After recognizable Master-TB selection and version discovery, {action}. Optional "
                "Consolidation choices come from selected Data Field metadata. Retain integer IDs and "
                "source-backed filter syntax internally; the user chooses names, periods and version labels."
            )

    _set_tool(
        module,
        "glm_create_version_association",
        "Associate a selected GLM Master-TB version to another ONESOURCE product. The user chooses OCT "
        "or OSR and a recognizable target name; resolve the OCT dataset with oct_get_datasets or the OSR "
        "reporting entity with sr_get_reporting_entities, retain the external ID internally, then send "
        "the canonical {association: value} body. REQUIRES user confirmation.",
        {
            "collection_id": {
                "type": "integer",
                "description": "Internal ID retained from glm_list_master_tbs.",
            },
            "version_number": {
                "type": "integer",
                "description": "Internal version retained from version discovery.",
            },
            "product": {"type": "string", "enum": ["OCT", "OSR"]},
            "target_name": {
                "type": "string",
                "description": "Recognizable OCT dataset or OSR reporting-entity name/code.",
            },
        },
        ["collection_id", "version_number", "product", "target_name"],
    )
    _set_tool(
        module,
        "glm_delete_version_association",
        "Remove an association selected from glm_get_version_associations. Retain Master-TB, version "
        "and canonical association value internally. REQUIRES user confirmation.",
        {
            "collection_id": dict(_INTEGER_ID),
            "version_number": dict(_INTEGER_ID),
            "association": {
                "type": "string",
                "description": "Internal canonical association value retained from discovery.",
            },
        },
        ["collection_id", "version_number", "association"],
    )
    association_read = _tool(module, "glm_get_version_associations")
    if association_read:
        association_read["description"] = (
            "List canonical association strings for the selected Master-TB version. Resolve them to "
            "recognizable OCT datasets or OSR reporting entities through existing discovery tools; retain "
            "external IDs internally."
        )

    integration_guidance = {
        "glm_push_tb_to_oct": (
            "Select the GLM Master TB/version by recognizable name/period, then resolve the destination "
            "OCT dataset through oct_get_datasets. Retain integer GLM IDs and OCT dataset ID internally; "
            "confirm the exact import and validate the resulting OCT state. REQUIRES user confirmation."
        ),
        "glm_push_tb_to_osr": (
            "Select the GLM Master TB/version by recognizable name/period, then resolve the destination "
            "OSR reporting entity through sr_get_reporting_entities and its period discovery. Retain all "
            "IDs internally; confirm the exact journal and validate resulting OSR state. REQUIRES user confirmation."
        ),
    }
    for name, description in integration_guidance.items():
        tool = _tool(module, name)
        if tool:
            tool["description"] = description

    module.TOOLS[:] = [
        tool for tool in module.TOOLS
        if tool.get("name") not in UNSUPPORTED_GLM_TOOL_NAMES
    ]
    for name in UNSUPPORTED_GLM_TOOL_NAMES:
        module.HANDLERS.pop(name, None)
