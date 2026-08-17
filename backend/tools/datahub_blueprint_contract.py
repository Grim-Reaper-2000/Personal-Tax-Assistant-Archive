"""Source-backed DataHub Blueprint Service contract corrections.

Canonical source:
- tr-knowledge/api-specs/datahub/api-1 (32).json

Corrections installed here:
- Blueprint creation requires `name` + `columns`; `type_id` is optional.
- Blueprint GET keeps the source-declared string path ID; PATCH uses integer ID.
- Blueprint column display-name PATCH uses integer Blueprint ID and exact
  `{display_name: string}` body.
- Blueprint type-column lookup uses integer type ID plus offset/limit pagination.
- Custom View creation requires `name` + `aggregation` + `group_by`.
- Custom View parent/view IDs are integers and list discovery supports
  filter/sort/offset/limit.
"""

from __future__ import annotations

from typing import Any


def install_datahub_blueprint_contract(module: Any) -> None:
    """Install canonical Blueprint and Custom View contracts."""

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

    async def dh_create_blueprint(
        name: str,
        columns: list,
        blueprint_type_id: int = 0,
    ) -> dict:
        try:
            body: dict = {"name": name, "columns": columns}
            if blueprint_type_id:
                body["type_id"] = int(blueprint_type_id)
            return await module._dh_post("data-hub/v1/blueprints", body)
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_update_blueprint(blueprint_id: int, name: str) -> dict:
        try:
            return await _patch(
                f"data-hub/v1/blueprints/{int(blueprint_id)}",
                {"name": name},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_update_blueprint_column_display_name(
        blueprint_id: int,
        column_name: str,
        display_name: str,
    ) -> dict:
        try:
            if not column_name or not display_name:
                return {
                    "error": "missing_blueprint_column_name",
                    "message": "Provide both the existing column_name and new display_name.",
                }
            return await _patch(
                f"data-hub/v1/blueprints/{int(blueprint_id)}/columns/{column_name}",
                {"display_name": display_name},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_blueprint_type_columns(
        type_id: int,
        offset: int = 0,
        limit: int = 200,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/blueprint-types/{int(type_id)}/columns",
                params={"offset": max(0, int(offset)), "limit": max(1, int(limit))},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_blueprint_custom_views(
        blueprint_id: int,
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
            return await module._dh_get(
                f"data-hub/v1/blueprints/{int(blueprint_id)}/custom-views",
                params=params,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_create_blueprint_custom_view(
        blueprint_id: int,
        name: str,
        aggregation: list,
        group_by: list,
    ) -> dict:
        try:
            body = {"name": name, "aggregation": aggregation, "group_by": group_by}
            return await module._dh_post(
                f"data-hub/v1/blueprints/{int(blueprint_id)}/custom-views",
                body,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_blueprint_custom_view(
        blueprint_id: int,
        custom_view_id: int,
    ) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/blueprints/{int(blueprint_id)}/custom-views/{int(custom_view_id)}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    module.dh_create_blueprint = dh_create_blueprint
    module.dh_update_blueprint = dh_update_blueprint
    module.dh_update_blueprint_column_display_name = dh_update_blueprint_column_display_name
    module.dh_get_blueprint_type_columns = dh_get_blueprint_type_columns
    module.dh_get_blueprint_custom_views = dh_get_blueprint_custom_views
    module.dh_create_blueprint_custom_view = dh_create_blueprint_custom_view
    module.dh_get_blueprint_custom_view = dh_get_blueprint_custom_view

    by_name = {tool.get("name"): tool for tool in module.TOOLS}

    create_tool = by_name.get("dh_create_blueprint")
    if create_tool is not None:
        create_tool["description"] = (
            "Create a DataHub blueprint. Canonical Blueprint Service requires name and columns; "
            "blueprint_type_id/type_id is optional. Use dh_list_blueprint_types and "
            "dh_get_blueprint_type_columns when starting from a standard blueprint type. "
            "REQUIRES user confirmation before calling."
        )
        create_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "columns": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "type": {"type": "string", "enum": ["currency", "date", "number", "string"]},
                            "required": {"type": "boolean"},
                            "index": {"type": "boolean"},
                            "ontology_id": {"type": "integer"},
                        },
                    },
                    "description": "Required blueprint column definitions using canonical ColumnDTO fields: name, type, required, index, ontology_id.",
                },
                "blueprint_type_id": {"type": "integer", "description": "Optional DataHub blueprint type ID"},
            },
            "required": ["name", "columns"],
        }

    update_tool = by_name.get("dh_update_blueprint")
    if update_tool is not None:
        update_tool["description"] = (
            "Rename a DataHub Blueprint using the PATCH operation's canonical integer Blueprint ID. "
            "Note: the separate Blueprint GET operation declares a string path ID and is intentionally "
            "not normalized to this PATCH type. REQUIRES user confirmation before calling."
        )
        update_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "blueprint_id": {"type": "integer"},
                "name": {"type": "string"},
            },
            "required": ["blueprint_id", "name"],
        }

    if "dh_update_blueprint_column_display_name" not in by_name:
        module.TOOLS.append({
            "name": "dh_update_blueprint_column_display_name",
            "description": (
                "Update only the display_name of one existing DataHub Blueprint column. The path uses "
                "the canonical integer Blueprint ID and existing column name; the request body contains "
                "only display_name. REQUIRES user confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "blueprint_id": {"type": "integer"},
                    "column_name": {"type": "string", "minLength": 1},
                    "display_name": {"type": "string", "minLength": 1},
                },
                "required": ["blueprint_id", "column_name", "display_name"],
            },
            "authorization": {
                "risk": "externally_consequential",
                "classification_source": "canonical_datahub_blueprint_column_display_name_patch",
            },
        })

    type_columns_tool = by_name.get("dh_get_blueprint_type_columns")
    if type_columns_tool is not None:
        type_columns_tool["description"] = (
            "List column definitions for a DataHub Blueprint type using canonical integer type ID and "
            "offset/limit pagination."
        )
        type_columns_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "type_id": {"type": "integer"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "default": 200},
            },
            "required": ["type_id"],
        }

    list_tool = by_name.get("dh_get_blueprint_custom_views")
    if list_tool is not None:
        list_tool["description"] = "List DataHub Blueprint Custom Views using canonical integer blueprint ID and filter/sort/offset/limit controls."
        list_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "blueprint_id": {"type": "integer"},
                "filter": {"type": "string"},
                "sort": {"type": "string"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "default": 100},
            },
            "required": ["blueprint_id"],
        }

    view_tool = by_name.get("dh_create_blueprint_custom_view")
    if view_tool is not None:
        view_tool["description"] = (
            "Create a DataHub blueprint Custom View using canonical aggregation and group_by definitions. "
            "Blueprint ID is the canonical integer ID for this operation. REQUIRES user confirmation before calling."
        )
        view_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "blueprint_id": {"type": "integer"},
                "name": {"type": "string"},
                "aggregation": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "source_column": {"type": "string"},
                            "name": {"type": "string"},
                            "operator": {"type": "string"},
                            "config": {"type": "object"},
                        },
                        "required": ["source_column", "name", "operator"],
                    },
                },
                "group_by": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "source_column": {"type": "string"},
                            "type": {"type": "string"},
                            "config": {"type": "object"},
                        },
                        "required": ["source_column"],
                    },
                },
            },
            "required": ["blueprint_id", "name", "aggregation", "group_by"],
        }

    get_tool = by_name.get("dh_get_blueprint_custom_view")
    if get_tool is not None:
        get_tool["description"] = "Get one DataHub Blueprint Custom View by canonical integer Blueprint and Custom View IDs."
        get_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "blueprint_id": {"type": "integer"},
                "custom_view_id": {"type": "integer"},
            },
            "required": ["blueprint_id", "custom_view_id"],
        }

    module.HANDLERS["dh_create_blueprint"] = lambda args: dh_create_blueprint(**args)
    module.HANDLERS["dh_update_blueprint"] = lambda args: dh_update_blueprint(**args)
    module.HANDLERS["dh_update_blueprint_column_display_name"] = (
        lambda args: dh_update_blueprint_column_display_name(**args)
    )
    module.HANDLERS["dh_get_blueprint_type_columns"] = lambda args: dh_get_blueprint_type_columns(**args)
    module.HANDLERS["dh_get_blueprint_custom_views"] = lambda args: dh_get_blueprint_custom_views(**args)
    module.HANDLERS["dh_create_blueprint_custom_view"] = lambda args: dh_create_blueprint_custom_view(**args)
    module.HANDLERS["dh_get_blueprint_custom_view"] = lambda args: dh_get_blueprint_custom_view(**args)
