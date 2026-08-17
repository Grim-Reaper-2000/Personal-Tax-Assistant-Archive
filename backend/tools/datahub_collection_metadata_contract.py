"""Source-backed DataHub Collection metadata and inspection capabilities.

Canonical source:
- tr-knowledge/api-specs/datahub/collection-service-10.json

Capabilities/corrections installed here:
- PATCH collection-version description.
- PATCH collection-version column sort order.
- Read latest/version columns with canonical pagination.
- Read latest/version recordsets with canonical filter/sort/pagination.
- Read latest/version records with canonical filter/pagination.
- Download a collection version as canonical csv/xlsx.
"""

from __future__ import annotations

from typing import Any


_CONTENT_TYPES = ["csv", "xlsx"]


def install_datahub_collection_metadata_contract(module: Any) -> None:
    """Expose canonical collection metadata writes and inspection reads."""

    async def _patch(path: str, body: dict) -> dict:
        token = await module._get_dh_token()
        async with module.httpx.AsyncClient() as client:
            resp = await client.patch(
                f"{module._dh_base()}/{path.lstrip('/')}",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
                json=body,
                timeout=20,
            )
            if not resp.is_success:
                try:
                    detail = resp.json()
                except Exception:
                    detail = resp.text[:200]
                return {"error": f"HTTP {resp.status_code}: {detail}"}
            try:
                return resp.json()
            except Exception:
                return {"success": True, "status": resp.status_code}

    def _page(offset: int, limit: int, filter: str = "", sort: str = "") -> dict:
        params: dict = {
            "offset": max(0, int(offset)),
            "limit": max(1, int(limit)),
        }
        if filter:
            params["filter"] = filter
        if sort:
            params["sort"] = sort
        return params

    async def dh_update_collection_version_description(
        collection_id: int,
        version: int,
        version_description: str,
    ) -> dict:
        try:
            if not version_description:
                return {
                    "error": "missing_version_description",
                    "message": "Provide a non-empty collection version description.",
                }
            return await _patch(
                f"data-hub/v1/collections/{int(collection_id)}/versions/{int(version)}",
                {"version_description": version_description},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_update_collection_column_sort_order(
        collection_id: int,
        version: int,
        items: list[dict],
    ) -> dict:
        try:
            if not items:
                return {
                    "error": "empty_sort_items",
                    "message": "Provide at least one collection column sort-order item.",
                }
            normalized: list[dict] = []
            seen_names: set[str] = set()
            seen_orders: set[int] = set()
            for item in items:
                if not isinstance(item, dict):
                    return {
                        "error": "invalid_sort_item",
                        "message": "Each sort-order item must be an object with name and sort_order.",
                    }
                name = str(item.get("name", "")).strip()
                if not name or "sort_order" not in item:
                    return {
                        "error": "invalid_sort_item",
                        "message": "Each sort-order item requires name and sort_order.",
                    }
                sort_order = int(item["sort_order"])
                if name in seen_names or sort_order in seen_orders:
                    return {
                        "error": "duplicate_sort_order",
                        "message": "Column names and sort_order values must be unique in one update.",
                    }
                seen_names.add(name)
                seen_orders.add(sort_order)
                normalized.append({"name": name, "sort_order": sort_order})
            return await _patch(
                f"data-hub/v1/collections/{int(collection_id)}/versions/{int(version)}/columns",
                {"items": normalized},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_collection_columns(
        collection_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/collections/{int(collection_id)}/columns",
                params=_page(offset, limit),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_collection_version_columns(
        collection_id: int,
        version: int,
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/collections/{int(collection_id)}/versions/{int(version)}/columns",
                params=_page(offset, limit),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_admin_collection_records(
        collection_id: int,
        filter: str = "",
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/collections/{int(collection_id)}/records",
                params=_page(offset, limit, filter=filter),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_collection_version_records(
        collection_id: int,
        version: int,
        filter: str = "",
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/collections/{int(collection_id)}/versions/{int(version)}/records",
                params=_page(offset, limit, filter=filter),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_collection_recordsets(
        collection_id: int,
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/collections/{int(collection_id)}/recordsets",
                params=_page(offset, limit, filter=filter, sort=sort),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_collection_version_recordsets(
        collection_id: int,
        version: int,
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/collections/{int(collection_id)}/versions/{int(version)}/recordsets",
                params=_page(offset, limit, filter=filter, sort=sort),
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_download_collection_version(
        collection_id: int,
        version: int,
        content_type: str = "csv",
    ) -> dict:
        try:
            normalized = str(content_type).lower()
            if normalized not in _CONTENT_TYPES:
                return {
                    "error": "invalid_content_type",
                    "message": "DataHub collection downloads support csv or xlsx.",
                }
            return await module._dh_get(
                f"data-hub/v1/collections/{int(collection_id)}/versions/{int(version)}/download",
                params={"content_type": normalized},
            )
        except Exception as exc:
            return {"error": str(exc)}

    module.dh_update_collection_version_description = dh_update_collection_version_description
    module.dh_update_collection_column_sort_order = dh_update_collection_column_sort_order
    module.dh_get_collection_columns = dh_get_collection_columns
    module.dh_get_collection_version_columns = dh_get_collection_version_columns
    module.dh_get_admin_collection_records = dh_get_admin_collection_records
    module.dh_get_collection_version_records = dh_get_collection_version_records
    module.dh_get_collection_recordsets = dh_get_collection_recordsets
    module.dh_get_collection_version_recordsets = dh_get_collection_version_recordsets
    module.dh_download_collection_version = dh_download_collection_version

    existing = {tool.get("name") for tool in module.TOOLS}
    if "dh_update_collection_version_description" not in existing:
        module.TOOLS.append({
            "name": "dh_update_collection_version_description",
            "description": (
                "Update the description attached to one specific DataHub collection version using the "
                "canonical version_description field. REQUIRES user confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "collection_id": {"type": "integer"},
                    "version": {"type": "integer"},
                    "version_description": {"type": "string", "minLength": 1},
                },
                "required": ["collection_id", "version", "version_description"],
            },
            "authorization": {
                "risk": "externally_consequential",
                "classification_source": "explicit_datahub_collection_version_metadata_write",
            },
        })

    if "dh_update_collection_column_sort_order" not in existing:
        module.TOOLS.append({
            "name": "dh_update_collection_column_sort_order",
            "description": (
                "Set canonical column sort order for a specific DataHub collection version. Each item "
                "requires a column name and integer sort_order. REQUIRES user confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "collection_id": {"type": "integer"},
                    "version": {"type": "integer"},
                    "items": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string", "minLength": 1},
                                "sort_order": {"type": "integer"},
                            },
                            "required": ["name", "sort_order"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["collection_id", "version", "items"],
            },
            "authorization": {
                "risk": "externally_consequential",
                "classification_source": "explicit_datahub_collection_column_order_write",
            },
        })

    read_tools = [
        {
            "name": "dh_get_collection_columns",
            "description": "Get canonical columns for the latest DataHub collection version with offset/limit pagination.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "collection_id": {"type": "integer"},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "limit": {"type": "integer", "minimum": 1, "default": 100},
                },
                "required": ["collection_id"],
            },
        },
        {
            "name": "dh_get_collection_version_columns",
            "description": "Get canonical columns for a specific DataHub collection version with offset/limit pagination.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "collection_id": {"type": "integer"},
                    "version": {"type": "integer"},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "limit": {"type": "integer", "minimum": 1, "default": 100},
                },
                "required": ["collection_id", "version"],
            },
        },
        {
            "name": "dh_get_admin_collection_records",
            "description": (
                "Get records from the latest version through the DataHub admin Collection Service. "
                "Supports canonical topic filter plus offset/limit. This is distinct from Query Service records."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "collection_id": {"type": "integer"},
                    "filter": {"type": "string"},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "limit": {"type": "integer", "minimum": 1, "default": 100},
                },
                "required": ["collection_id"],
            },
        },
        {
            "name": "dh_get_collection_version_recordsets",
            "description": "List recordsets for a specific DataHub collection version using canonical filter/sort/offset/limit controls.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "collection_id": {"type": "integer"},
                    "version": {"type": "integer"},
                    "filter": {"type": "string"},
                    "sort": {"type": "string"},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "limit": {"type": "integer", "minimum": 1, "default": 100},
                },
                "required": ["collection_id", "version"],
            },
        },
    ]
    for tool in read_tools:
        if tool["name"] not in existing:
            module.TOOLS.append(tool)

    by_name = {tool.get("name"): tool for tool in module.TOOLS}
    tool = by_name.get("dh_get_collection_version_records")
    if tool is not None:
        tool["description"] = "Get records for a specific DataHub collection version using canonical topic filter and offset/limit pagination."
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": {"type": "integer"},
                "version": {"type": "integer"},
                "filter": {"type": "string"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "default": 100},
            },
            "required": ["collection_id", "version"],
        }

    tool = by_name.get("dh_get_collection_recordsets")
    if tool is not None:
        tool["description"] = "List recordsets for the latest DataHub collection using canonical filter/sort/offset/limit controls."
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": {"type": "integer"},
                "filter": {"type": "string"},
                "sort": {"type": "string"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "default": 100},
            },
            "required": ["collection_id"],
        }

    tool = by_name.get("dh_download_collection_version")
    if tool is not None:
        tool["description"] = "Get a canonical DataHub collection-version download URL as csv or xlsx."
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": {"type": "integer"},
                "version": {"type": "integer"},
                "content_type": {"type": "string", "enum": _CONTENT_TYPES, "default": "csv"},
            },
            "required": ["collection_id", "version"],
        }

    module.HANDLERS["dh_update_collection_version_description"] = lambda args: dh_update_collection_version_description(**args)
    module.HANDLERS["dh_update_collection_column_sort_order"] = lambda args: dh_update_collection_column_sort_order(**args)
    module.HANDLERS["dh_get_collection_columns"] = lambda args: dh_get_collection_columns(**args)
    module.HANDLERS["dh_get_collection_version_columns"] = lambda args: dh_get_collection_version_columns(**args)
    module.HANDLERS["dh_get_admin_collection_records"] = lambda args: dh_get_admin_collection_records(**args)
    module.HANDLERS["dh_get_collection_version_records"] = lambda args: dh_get_collection_version_records(**args)
    module.HANDLERS["dh_get_collection_recordsets"] = lambda args: dh_get_collection_recordsets(**args)
    module.HANDLERS["dh_get_collection_version_recordsets"] = lambda args: dh_get_collection_version_recordsets(**args)
    module.HANDLERS["dh_download_collection_version"] = lambda args: dh_download_collection_version(**args)
