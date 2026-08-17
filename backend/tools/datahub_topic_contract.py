"""Canonical DataHub Topic Service and adjacent Collection capabilities.

Sources:
- tr-knowledge/api-specs/platform/ONESOURCE-Topic-Service-API.json
- tr-knowledge/api-specs/datahub/collection-service-10.json
"""

from __future__ import annotations

import re
from typing import Any


TOPIC_DOWNLOAD_STATUSES = ["READY", "UNAVAILABLE", "INVALID", "IGNORED"]
COLLECTION_DOWNLOAD_TYPES = ["csv", "xlsx"]
REPROCESS_SELECTION = re.compile(r"^\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*$")


def install_datahub_topic_contract(module: Any) -> None:
    """Replace legacy Topic tools and install adjacent Collection operations."""

    def _page(offset: int, limit: int, filter: str = "", sort: str = "") -> dict:
        params: dict = {"offset": max(0, int(offset)), "limit": max(1, int(limit))}
        if filter:
            params["filter"] = filter
        if sort:
            params["sort"] = sort
        return params

    async def _patch_json(path: str, body: dict) -> dict:
        token = await module._get_dh_token()
        async with module.httpx.AsyncClient() as client:
            response = await client.patch(
                f"{module._dh_base()}/{path.lstrip('/')}",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
                json=body,
                timeout=20,
            )
            if not response.is_success:
                try:
                    detail = response.json()
                except Exception:
                    detail = response.text[:200]
                return {"error": f"HTTP {response.status_code}: {detail}"}
            try:
                return response.json()
            except Exception:
                return {"success": True, "status": response.status_code}

    async def _post_json(path: str, body: dict, params: dict) -> dict:
        token = await module._get_dh_token()
        async with module.httpx.AsyncClient() as client:
            response = await client.post(
                f"{module._dh_base()}/{path.lstrip('/')}",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
                params=params,
                json=body,
                timeout=30,
            )
            if not response.is_success:
                try:
                    detail = response.json()
                except Exception:
                    detail = response.text[:200]
                return {"error": f"HTTP {response.status_code}: {detail}"}
            try:
                return response.json()
            except Exception:
                return {"success": True, "status": response.status_code}

    async def dh_list_topics(
        filter: str = "", sort: str = "", offset: int = 0, limit: int = 100
    ) -> dict:
        try:
            return await module._dh_get(
                "data-hub/v1/topics",
                params=_page(offset, limit, filter=filter, sort=sort),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_topic(topic_id: str) -> dict:
        try:
            return await module._dh_get(f"data-hub/v1/topics/{topic_id}")
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_topic_columns(topic_id: str) -> dict:
        try:
            return await module._dh_get(f"data-hub/v1/topics/{topic_id}/columns")
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_topic_records(
        topic_id: str,
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/topics/{topic_id}/records",
                params=_page(offset, limit, filter=filter, sort=sort),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_topic_unavailable_values(
        topic_id: str, offset: int = 0, limit: int = 100
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/topics/{topic_id}/records/unavailable-values",
                params=_page(offset, limit),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_update_topic_visibility(topic_id: str, is_hidden: bool) -> dict:
        try:
            return await _patch_json(
                f"data-hub/v1/topics/{topic_id}", {"is_hidden": bool(is_hidden)}
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_reprocess_topic_records(topic_id: str, records: str) -> dict:
        try:
            normalized = re.sub(r"\s+", "", str(records))
            if not normalized or not REPROCESS_SELECTION.fullmatch(normalized):
                return {
                    "error": "invalid_record_selection",
                    "message": "Use record numbers and inclusive ranges, for example 4,6,25-30.",
                }
            return await module._dh_post(
                f"data-hub/v1/topics/{topic_id}/reprocess", {"records": normalized}
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_download_topic(topic_id: str, statuses: list[str]) -> dict:
        try:
            normalized = list(dict.fromkeys(str(value).upper() for value in statuses))
            invalid = [value for value in normalized if value not in TOPIC_DOWNLOAD_STATUSES]
            if not normalized or invalid:
                return {
                    "error": "invalid_topic_download_status",
                    "message": "Choose documented statuses: " + ", ".join(TOPIC_DOWNLOAD_STATUSES),
                }
            return await module._dh_post(
                f"data-hub/v1/topics/{topic_id}/tasks/download",
                {"query": {"in": ["status", normalized]}},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_list_topic_download_tasks(
        topic_id: str, offset: int = 0, limit: int = 200
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/topics/{topic_id}/tasks/download",
                params=_page(offset, limit),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_topic_download_status(topic_id: str, task_id: str) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/topics/{topic_id}/tasks/download/{task_id}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_rename_collection_recordset(
        collection_id: int, recordset_id: int, name: str
    ) -> dict:
        try:
            normalized = str(name).strip()
            if not normalized:
                return {"error": "missing_recordset_name", "message": "Provide a name."}
            return await _patch_json(
                f"data-hub/v1/collections/{int(collection_id)}/recordsets/{int(recordset_id)}",
                {"name": normalized},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_create_collection_version_column_download(
        collection_id: int,
        version: int,
        columns: list[str],
        content_type: str = "csv",
    ) -> dict:
        try:
            normalized_type = str(content_type).lower()
            if normalized_type not in COLLECTION_DOWNLOAD_TYPES:
                return {
                    "error": "invalid_content_type",
                    "message": "DataHub collection downloads support csv or xlsx.",
                }
            normalized_columns = list(
                dict.fromkeys(str(value).strip() for value in columns if str(value).strip())
            )
            if not normalized_columns:
                return {
                    "error": "missing_columns",
                    "message": "Select at least one discovered collection-version column.",
                }
            return await _post_json(
                f"data-hub/v1/{int(collection_id)}/versions/{int(version)}/download/task",
                {"columns": normalized_columns},
                {"content_type": normalized_type},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_collection_version_download_task(
        collection_id: int, version: int, task_id: str
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/{int(collection_id)}/versions/{int(version)}/download/task/{task_id}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    functions = {
        "dh_list_topics": dh_list_topics,
        "dh_get_topic": dh_get_topic,
        "dh_get_topic_columns": dh_get_topic_columns,
        "dh_get_topic_records": dh_get_topic_records,
        "dh_get_topic_unavailable_values": dh_get_topic_unavailable_values,
        "dh_update_topic_visibility": dh_update_topic_visibility,
        "dh_reprocess_topic_records": dh_reprocess_topic_records,
        "dh_download_topic": dh_download_topic,
        "dh_list_topic_download_tasks": dh_list_topic_download_tasks,
        "dh_get_topic_download_status": dh_get_topic_download_status,
        "dh_rename_collection_recordset": dh_rename_collection_recordset,
        "dh_create_collection_version_column_download": dh_create_collection_version_column_download,
        "dh_get_collection_version_download_task": dh_get_collection_version_download_task,
    }
    for name, function in functions.items():
        setattr(module, name, function)

    topic_id = {"type": "string", "minLength": 1}
    task_id = {"type": "string", "minLength": 1}
    offset = {"type": "integer", "minimum": 0, "default": 0}
    read_auth = lambda source: {"risk": "read_only", "classification_source": source}
    write_auth = lambda source: {
        "risk": "externally_consequential",
        "classification_source": source,
    }

    tools = [
        {
            "name": "dh_list_topics",
            "description": (
                "Discover DataHub topics with canonical filter, sort, offset and limit controls. Results "
                "include picker-friendly name, status, year, period, visibility, creator, created time and "
                "record counts while retaining Topic IDs internally. Construct filter/sort from business "
                "intent; never ask the user for filter syntax or a Topic ID."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "filter": {"type": "string", "description": "Server filter constructed internally."},
                    "sort": {"type": "string", "description": "Server sort constructed internally."},
                    "offset": dict(offset),
                    "limit": {"type": "integer", "minimum": 1, "default": 100},
                },
                "required": [],
            },
            "authorization": read_auth("canonical_datahub_topic_catalog_get"),
        },
        {
            "name": "dh_get_topic",
            "description": (
                "Get canonical Topic metadata after resolving it by recognizable name/status with "
                "dh_list_topics. Retain the returned Topic ID internally; never ask the user to enter it."
            ),
            "input_schema": {"type": "object", "properties": {"topic_id": dict(topic_id)}, "required": ["topic_id"]},
            "authorization": read_auth("canonical_datahub_topic_get"),
        },
        {
            "name": "dh_get_topic_columns",
            "description": (
                "Get canonical named columns for a topic selected through dh_list_topics. The canonical "
                "endpoint has no paging parameters; retain the Topic ID internally."
            ),
            "input_schema": {"type": "object", "properties": {"topic_id": dict(topic_id)}, "required": ["topic_id"]},
            "authorization": read_auth("canonical_datahub_topic_columns_get"),
        },
        {
            "name": "dh_get_topic_records",
            "description": (
                "Read topic records with canonical filter, sort, offset and limit controls. Use visible "
                "record number, status, fields and errors for selection; construct filters internally and "
                "do not invent free-text server search. Resolve the topic first."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "topic_id": dict(topic_id),
                    "filter": {"type": "string", "description": "Server filter constructed internally."},
                    "sort": {"type": "string", "description": "Server sort constructed internally."},
                    "offset": dict(offset),
                    "limit": {"type": "integer", "minimum": 1, "default": 100},
                },
                "required": ["topic_id"],
            },
            "authorization": read_auth("canonical_datahub_topic_records_get"),
        },
        {
            "name": "dh_get_topic_unavailable_values",
            "description": (
                "Diagnose unavailable data through the canonical unavailable-values summary. Resolve the "
                "topic first, then use topic records to show visible rows for reprocessing selection."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "topic_id": dict(topic_id),
                    "offset": dict(offset),
                    "limit": {"type": "integer", "minimum": 1, "default": 100},
                },
                "required": ["topic_id"],
            },
            "authorization": read_auth("canonical_datahub_topic_unavailable_values_get"),
        },
        {
            "name": "dh_update_topic_visibility",
            "description": (
                "Hide or unhide a selected topic. TopicPatchRequestDTO permits only is_hidden. Resolve by "
                "recognizable metadata and retain the ID internally. REQUIRES user confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"topic_id": dict(topic_id), "is_hidden": {"type": "boolean"}},
                "required": ["topic_id", "is_hidden"],
            },
            "authorization": write_auth("canonical_datahub_topic_visibility_patch"),
        },
        {
            "name": "dh_reprocess_topic_records",
            "description": (
                "Reprocess selected topic records using canonical comma-separated record numbers/ranges. "
                "Diagnose and show visible rows first; carry record numbers and Topic ID internally. Returns "
                "the task ID for internal follow-up. REQUIRES user confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "topic_id": dict(topic_id),
                    "records": {"type": "string", "pattern": "^\\d+(?:-\\d+)?(?:,\\d+(?:-\\d+)?)*$"},
                },
                "required": ["topic_id", "records"],
            },
            "authorization": write_auth("canonical_datahub_topic_reprocess_post"),
        },
        {
            "name": "dh_download_topic",
            "description": (
                "Create a topic download task for documented record statuses. Resolve the topic first; "
                "retain the returned task ID and poll it without asking the user for IDs. REQUIRES user "
                "confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "topic_id": dict(topic_id),
                    "statuses": {
                        "type": "array",
                        "minItems": 1,
                        "uniqueItems": True,
                        "items": {"type": "string", "enum": TOPIC_DOWNLOAD_STATUSES},
                    },
                },
                "required": ["topic_id", "statuses"],
            },
            "authorization": write_auth("canonical_datahub_topic_download_task_post"),
        },
        {
            "name": "dh_list_topic_download_tasks",
            "description": (
                "List canonical download tasks for a discovered topic, including status and creation time. "
                "Retain task IDs internally."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "topic_id": dict(topic_id),
                    "offset": dict(offset),
                    "limit": {"type": "integer", "minimum": 1, "default": 200},
                },
                "required": ["topic_id"],
            },
            "authorization": read_auth("canonical_datahub_topic_download_tasks_get"),
        },
        {
            "name": "dh_get_topic_download_status",
            "description": (
                "Poll a topic download task and return its status/download URL. Use IDs returned by the "
                "preceding discovery/create action; never ask the user for a download task ID."
            ),
            "input_schema": {
                "type": "object",
                "properties": {"topic_id": dict(topic_id), "task_id": dict(task_id)},
                "required": ["topic_id", "task_id"],
            },
            "authorization": read_auth("canonical_datahub_topic_download_task_get"),
        },
        {
            "name": "dh_rename_collection_recordset",
            "description": (
                "Rename a DataHub collection recordset with the canonical {name: ...} PATCH body. Discover "
                "collection and recordset by readable names and retain integer IDs internally. REQUIRES user "
                "confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "collection_id": {"type": "integer"},
                    "recordset_id": {"type": "integer"},
                    "name": {"type": "string", "minLength": 1},
                },
                "required": ["collection_id", "recordset_id", "name"],
            },
            "authorization": write_auth("canonical_datahub_collection_recordset_name_patch"),
        },
        {
            "name": "dh_create_collection_version_column_download",
            "description": (
                "Create a csv/xlsx task for selected named columns from a collection version. Discover "
                "columns first and let the user choose recognizable names; retain integer IDs and returned "
                "task ID internally. Distinct from the full-version GET download. REQUIRES user confirmation."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "collection_id": {"type": "integer"},
                    "version": {"type": "integer"},
                    "columns": {
                        "type": "array",
                        "minItems": 1,
                        "uniqueItems": True,
                        "items": {"type": "string", "minLength": 1},
                    },
                    "content_type": {"type": "string", "enum": COLLECTION_DOWNLOAD_TYPES, "default": "csv"},
                },
                "required": ["collection_id", "version", "columns"],
            },
            "authorization": write_auth("canonical_datahub_collection_column_download_task_post"),
        },
        {
            "name": "dh_get_collection_version_download_task",
            "description": (
                "Poll a selective-column collection-version download task and return its result URL. Use "
                "the task ID returned by creation; never ask the user to enter it."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "collection_id": {"type": "integer"},
                    "version": {"type": "integer"},
                    "task_id": dict(task_id),
                },
                "required": ["collection_id", "version", "task_id"],
            },
            "authorization": read_auth("canonical_datahub_collection_download_task_get"),
        },
    ]

    by_name = {tool.get("name"): tool for tool in module.TOOLS}
    for tool in tools:
        existing = by_name.get(tool["name"])
        if existing is None:
            module.TOOLS.append(tool)
        else:
            existing.clear()
            existing.update(tool)

    for name, function in functions.items():
        module.HANDLERS[name] = lambda args, function=function: function(**args)
