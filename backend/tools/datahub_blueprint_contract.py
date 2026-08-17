"""Source-backed DataHub Blueprint Service contract corrections.

Canonical source:
- tr-knowledge/api-specs/datahub/api-1 (32).json

Corrections installed here:
- Blueprint creation requires `name` + `columns`; `type_id` is optional.
- Custom View creation requires `name` + `aggregation` + `group_by`.

The legacy model schemas hid required blueprint columns and exposed a non-canonical
`columns` field for Custom Views, making both write actions unreliable even though
the underlying routes are valid.
"""

from __future__ import annotations

from typing import Any


def install_datahub_blueprint_contract(module: Any) -> None:
    """Install canonical Blueprint and Custom View creation payloads."""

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

    async def dh_create_blueprint_custom_view(
        blueprint_id: str,
        name: str,
        aggregation: list,
        group_by: list,
    ) -> dict:
        try:
            body = {
                "name": name,
                "aggregation": aggregation,
                "group_by": group_by,
            }
            return await module._dh_post(
                f"data-hub/v1/blueprints/{blueprint_id}/custom-views",
                body,
            )
        except Exception as exc:
            return {"error": str(exc)}

    module.dh_create_blueprint = dh_create_blueprint
    module.dh_create_blueprint_custom_view = dh_create_blueprint_custom_view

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
                            "type": {
                                "type": "string",
                                "enum": ["currency", "date", "number", "string"],
                            },
                            "required": {"type": "boolean"},
                            "index": {"type": "boolean"},
                            "ontology_id": {"type": "integer"},
                        },
                    },
                    "description": (
                        "Required blueprint column definitions using canonical ColumnDTO fields: "
                        "name, type, required, index, ontology_id."
                    ),
                },
                "blueprint_type_id": {
                    "type": "integer",
                    "description": "Optional DataHub blueprint type ID",
                },
            },
            "required": ["name", "columns"],
        }

    view_tool = by_name.get("dh_create_blueprint_custom_view")
    if view_tool is not None:
        view_tool["description"] = (
            "Create a DataHub blueprint Custom View using canonical aggregation and group_by "
            "definitions. Each aggregation identifies source_column, output name and operator; "
            "each group_by identifies at least source_column. REQUIRES user confirmation before calling."
        )
        view_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "blueprint_id": {"type": "string"},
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
                    "description": "Canonical Custom View aggregation definitions",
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
                    "description": "Canonical Custom View group-by definitions",
                },
            },
            "required": ["blueprint_id", "name", "aggregation", "group_by"],
        }

    module.HANDLERS["dh_create_blueprint"] = lambda args: dh_create_blueprint(**args)
    module.HANDLERS["dh_create_blueprint_custom_view"] = (
        lambda args: dh_create_blueprint_custom_view(**args)
    )
