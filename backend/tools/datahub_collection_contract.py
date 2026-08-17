"""Source-backed DataHub Collection Service contract corrections.

Canonical source:
- tr-knowledge/api-specs/datahub/collection-service-10.json

This installer corrects model-facing Collection writes without changing their
canonical routes and exposes canonical Collection history/discovery reads.
"""

from __future__ import annotations

from typing import Any


_COLLECTION_ID_SCHEMA = {"type": "integer"}
_VERSION_SCHEMA = {"type": "integer"}
_TOPIC_ID_SCHEMA = {
    "type": "string",
    "minLength": 24,
    "maxLength": 24,
    "pattern": "^[0-9a-fA-F]+$",
}


def install_datahub_collection_contract(module: Any) -> None:
    """Install canonical Collection Service writes, schemas and history/discovery reads."""

    async def _patch_json(path: str, body: dict) -> dict:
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

    async def dh_create_collection(
        name: str,
        blueprint_id: int,
        description: str = "",
        year: int = 0,
        period: int = 0,
        blueprint_version: int = 1,
    ) -> dict:
        try:
            body: dict = {
                "name": name,
                "blueprint": {
                    "id": int(blueprint_id),
                    "version": int(blueprint_version),
                },
            }
            if year:
                body["year"] = int(year)
            if period:
                body["period"] = int(period)
            if description:
                body["description"] = description
            return await module._dh_post("data-hub/v1/collections", body)
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_collection_by_id(collection_id: int) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/collections/{int(collection_id)}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_update_collection(
        collection_id: int,
        name: str = "",
        year: int = 0,
        period: int = 0,
        is_hidden: bool | None = None,
        description: str = "",
    ) -> dict:
        try:
            body: dict = {}
            if name:
                body["name"] = name
            if year:
                body["year"] = int(year)
            if period:
                body["period"] = int(period)
            if is_hidden is not None:
                body["is_hidden"] = bool(is_hidden)
            if description:
                body["description"] = description
            if not body:
                return {
                    "error": "no_collection_fields",
                    "message": "Provide at least one canonical Collection field to update.",
                }
            return await _patch_json(f"data-hub/v1/collections/{collection_id}", body)
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_publish_collection(
        collection_id: int,
        email_recipients: list[str] | None = None,
    ) -> dict:
        try:
            body: dict = {}
            if email_recipients:
                body["email_recipients"] = list(dict.fromkeys(str(x) for x in email_recipients))
            return await module._dh_post(
                f"data-hub/v1/collections/{collection_id}/publish",
                body,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_unpublish_collection(collection_id: int) -> dict:
        try:
            return await module._dh_post(
                f"data-hub/v1/collections/{int(collection_id)}/unpublish",
                {},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_delete_collection_latest_version(collection_id: int) -> dict:
        try:
            return await module._dh_delete(
                f"data-hub/v1/collections/{int(collection_id)}/versions/latest"
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_add_recordset_to_collection(
        collection_id: int,
        topic_id: str,
        name: str,
    ) -> dict:
        try:
            return await module._dh_post(
                f"data-hub/v1/collections/{collection_id}/recordsets",
                {"topic_id": topic_id, "name": name},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_remove_recordset_from_collection(
        collection_id: int,
        recordset_id: int,
    ) -> dict:
        try:
            return await module._dh_delete(
                f"data-hub/v1/collections/{int(collection_id)}/recordsets/{int(recordset_id)}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_collection_associations(collection_id: int, version: int) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/collections/{int(collection_id)}/versions/{int(version)}/associations"
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_create_collection_association(
        collection_id: int,
        version: int,
        association: str,
    ) -> dict:
        try:
            return await module._dh_post(
                f"data-hub/v1/collections/{collection_id}/versions/{version}/associations",
                {"association": association},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_remove_collection_association(
        collection_id: int,
        version: int,
        association: str = "",
        external_id: str = "",
    ) -> dict:
        """Remove by association value; external_id remains a direct-caller compatibility alias."""
        try:
            target = association or external_id
            if not target:
                return {
                    "error": "missing_association",
                    "message": "Provide the association value to remove.",
                }
            return await module._dh_delete(
                f"data-hub/v1/collections/{collection_id}/versions/{version}/associations/{target}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_list_collection_versions(
        collection_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/collections/{int(collection_id)}/versions",
                params={"offset": max(0, int(offset)), "limit": max(1, int(limit))},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_list_collection_versions_all(
        filter: str = "",
        sort: str = "",
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        try:
            params: dict = {
                "offset": max(0, int(offset)),
                "limit": max(1, int(limit)),
            }
            if filter:
                params["filter"] = filter
            if sort:
                params["sort"] = sort
            return await module._dh_get(
                "data-hub/v1/collections/collection-versions",
                params=params,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_collection_version(collection_id: int, version: int) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/collections/{int(collection_id)}/versions/{int(version)}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    module.dh_create_collection = dh_create_collection
    module.dh_get_collection_by_id = dh_get_collection_by_id
    module.dh_update_collection = dh_update_collection
    module.dh_publish_collection = dh_publish_collection
    module.dh_unpublish_collection = dh_unpublish_collection
    module.dh_delete_collection_latest_version = dh_delete_collection_latest_version
    module.dh_add_recordset_to_collection = dh_add_recordset_to_collection
    module.dh_remove_recordset_from_collection = dh_remove_recordset_from_collection
    module.dh_get_collection_associations = dh_get_collection_associations
    module.dh_create_collection_association = dh_create_collection_association
    module.dh_remove_collection_association = dh_remove_collection_association
    module.dh_list_collection_versions = dh_list_collection_versions
    module.dh_list_collection_versions_all = dh_list_collection_versions_all
    module.dh_get_collection_version = dh_get_collection_version

    by_name = {tool.get("name"): tool for tool in module.TOOLS}

    tool = by_name.get("dh_create_collection")
    if tool is not None:
        tool["description"] = (
            "Create a DataHub Collection with canonical nested Blueprint reference. Blueprint ID and "
            "version are integers. REQUIRES user confirmation before calling."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "blueprint_id": {"type": "integer"},
                "blueprint_version": {"type": "integer", "default": 1},
                "year": {"type": "integer"},
                "period": {"type": "integer"},
                "description": {"type": "string"},
            },
            "required": ["name", "blueprint_id"],
        }

    tool = by_name.get("dh_get_collection_by_id")
    if tool is not None:
        tool["description"] = "Get DataHub admin Collection metadata by canonical integer collection ID."
        tool["input_schema"] = {
            "type": "object",
            "properties": {"collection_id": dict(_COLLECTION_ID_SCHEMA)},
            "required": ["collection_id"],
        }

    tool = by_name.get("dh_update_collection")
    if tool is not None:
        tool["description"] = (
            "Update canonical DataHub Collection metadata: name, year, period, is_hidden, and description. "
            "REQUIRES user confirmation before calling."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": dict(_COLLECTION_ID_SCHEMA),
                "name": {"type": "string"},
                "year": {"type": "integer"},
                "period": {"type": "integer"},
                "is_hidden": {"type": "boolean"},
                "description": {"type": "string"},
            },
            "required": ["collection_id"],
        }

    tool = by_name.get("dh_publish_collection")
    if tool is not None:
        tool["description"] = (
            "Publish a DataHub collection, making it visible to Query consumers and executing blueprint "
            "aggregations. Optional email_recipients receive a post-publish notification. "
            "REQUIRES user confirmation before calling."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": dict(_COLLECTION_ID_SCHEMA),
                "email_recipients": {
                    "type": "array",
                    "items": {"type": "string"},
                    "uniqueItems": True,
                },
            },
            "required": ["collection_id"],
        }

    for name, description in (
        ("dh_unpublish_collection", "Unpublish a DataHub Collection by canonical integer collection ID."),
        (
            "dh_delete_collection_latest_version",
            "Delete the unpublished latest version of a DataHub Collection by canonical integer collection ID.",
        ),
    ):
        tool = by_name.get(name)
        if tool is not None:
            tool["description"] = description + " REQUIRES user confirmation before calling."
            tool["input_schema"] = {
                "type": "object",
                "properties": {"collection_id": dict(_COLLECTION_ID_SCHEMA)},
                "required": ["collection_id"],
            }

    tool = by_name.get("dh_add_recordset_to_collection")
    if tool is not None:
        tool["description"] = (
            "Add a DataHub topic as a named recordset to a collection. Canonical RecordsetRequest "
            "requires both topic_id and name. REQUIRES user confirmation before calling."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": dict(_COLLECTION_ID_SCHEMA),
                "topic_id": dict(_TOPIC_ID_SCHEMA),
                "name": {"type": "string"},
            },
            "required": ["collection_id", "topic_id", "name"],
        }

    tool = by_name.get("dh_remove_recordset_from_collection")
    if tool is not None:
        tool["description"] = (
            "Remove a DataHub Recordset using canonical integer Collection and Recordset IDs. "
            "REQUIRES user confirmation before calling."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": dict(_COLLECTION_ID_SCHEMA),
                "recordset_id": {"type": "integer"},
            },
            "required": ["collection_id", "recordset_id"],
        }

    tool = by_name.get("dh_get_collection_associations")
    if tool is not None:
        tool["description"] = (
            "Get string associations for a specific DataHub Collection version using canonical integer IDs."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": dict(_COLLECTION_ID_SCHEMA),
                "version": dict(_VERSION_SCHEMA),
            },
            "required": ["collection_id", "version"],
        }

    tool = by_name.get("dh_create_collection_association")
    if tool is not None:
        tool["description"] = (
            "Create a string association on a specific DataHub collection version. The canonical body "
            "is {association: <value>}; there is no product/externalId pair. REQUIRES user confirmation."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": dict(_COLLECTION_ID_SCHEMA),
                "version": dict(_VERSION_SCHEMA),
                "association": {"type": "string"},
            },
            "required": ["collection_id", "version", "association"],
        }

    tool = by_name.get("dh_remove_collection_association")
    if tool is not None:
        tool["description"] = (
            "Remove a string association from a specific DataHub collection version. The path parameter "
            "called externalId by the API is the association value itself. REQUIRES user confirmation."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": dict(_COLLECTION_ID_SCHEMA),
                "version": dict(_VERSION_SCHEMA),
                "association": {"type": "string"},
            },
            "required": ["collection_id", "version", "association"],
        }

    tool = by_name.get("dh_list_collection_versions")
    if tool is not None:
        tool["description"] = (
            "List DataHub collection version metadata using canonical offset/limit pagination."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": dict(_COLLECTION_ID_SCHEMA),
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "default": 100},
            },
            "required": ["collection_id"],
        }

    if "dh_list_collection_versions_all" not in by_name:
        module.TOOLS.append({
            "name": "dh_list_collection_versions_all",
            "description": (
                "List DataHub Collection versions across all collections using canonical filter, sort, "
                "offset and limit controls. Useful when the parent collection ID is not yet known."
            ),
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
            "authorization": {
                "risk": "read_only",
                "classification_source": "canonical_datahub_collection_versions_catalog_get",
            },
        })

    tool = by_name.get("dh_get_collection_version")
    if tool is not None:
        tool["description"] = (
            "Get a specific DataHub collection version using canonical integer collection and version IDs."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "collection_id": dict(_COLLECTION_ID_SCHEMA),
                "version": dict(_VERSION_SCHEMA),
            },
            "required": ["collection_id", "version"],
        }

    module.HANDLERS["dh_create_collection"] = lambda args: dh_create_collection(**args)
    module.HANDLERS["dh_get_collection_by_id"] = lambda args: dh_get_collection_by_id(**args)
    module.HANDLERS["dh_update_collection"] = lambda args: dh_update_collection(**args)
    module.HANDLERS["dh_publish_collection"] = lambda args: dh_publish_collection(**args)
    module.HANDLERS["dh_unpublish_collection"] = lambda args: dh_unpublish_collection(**args)
    module.HANDLERS["dh_delete_collection_latest_version"] = (
        lambda args: dh_delete_collection_latest_version(**args)
    )
    module.HANDLERS["dh_add_recordset_to_collection"] = lambda args: dh_add_recordset_to_collection(**args)
    module.HANDLERS["dh_remove_recordset_from_collection"] = (
        lambda args: dh_remove_recordset_from_collection(**args)
    )
    module.HANDLERS["dh_get_collection_associations"] = lambda args: dh_get_collection_associations(**args)
    module.HANDLERS["dh_create_collection_association"] = lambda args: dh_create_collection_association(**args)
    module.HANDLERS["dh_remove_collection_association"] = lambda args: dh_remove_collection_association(**args)
    module.HANDLERS["dh_list_collection_versions"] = lambda args: dh_list_collection_versions(**args)
    module.HANDLERS["dh_list_collection_versions_all"] = lambda args: dh_list_collection_versions_all(**args)
    module.HANDLERS["dh_get_collection_version"] = lambda args: dh_get_collection_version(**args)
