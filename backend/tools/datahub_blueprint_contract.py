"""Source-backed DataHub Blueprint Service contract corrections.

Canonical source:
- tr-knowledge/api-specs/datahub/api-1 (32).json

Corrections installed here:
- Blueprint creation requires `name` + `columns`; `type_id` is optional.
- Custom View creation requires `name` + `aggregation` + `group_by`.
- Custom View parent/view IDs are integers and list discovery supports
  filter/sort/offset/limit.
"""

from __future__ import annotations

from typing import Any


def install_datahub_blueprint_contract(module: Any) -> None:
    """Install canonical Blueprint and Custom View contracts."""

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
            "Blueprint ID is the canonical integer ID. REQUIRES user confirmation before calling."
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
    module.HANDLERS["dh_get_blueprint_custom_views"] = lambda args: dh_get_blueprint_custom_views(**args)
    module.HANDLERS["dh_create_blueprint_custom_view"] = lambda args: dh_create_blueprint_custom_view(**args)
    module.HANDLERS["dh_get_blueprint_custom_view"] = lambda args: dh_get_blueprint_custom_view(**args)
