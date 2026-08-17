"""Source-backed DataFlow contract corrections.

Canonical source:
- tr-knowledge/api-specs/dataflow/dataflow-apis-10 (1).json

For Client Manager-enabled DataFlow instances, GET /entities requires a separate
`cmId` query parameter in addition to the product/client OAuth scopes. Resolve
that parameter from DataFlow's product context rather than exposing it as a free
model argument.

The App Requests API also exposes GET /requests/{id}/snapshot/{fileId} so a
specific historical snapshot can be inspected rather than only the latest one.
"""

from __future__ import annotations

from typing import Any

from tools.onesource_oauth_contract import resolved_client_manager_id


def install_dataflow_contract(module: Any) -> None:
    """Install exact DataFlow context and read-capability behaviour."""

    async def df_get_entities(
        filter: str = "",
        orderby: str = "",
        skip: int = 0,
        top: int = 0,
    ) -> dict:
        """List DataFlow entities using documented OData controls and resolved cmId."""
        try:
            params: dict = {}
            if filter:
                params["$filter"] = filter
            if orderby:
                params["$orderby"] = orderby
            if skip:
                params["$skip"] = max(0, int(skip))
            if top:
                params["$top"] = max(1, int(top))

            cm_id = resolved_client_manager_id("dataflow")
            if cm_id:
                params["cmId"] = cm_id

            return await module._df_get("dataflow/app/v1/entities", params=params)
        except RuntimeError as exc:
            return {
                "error": "missing_product_context",
                "product": "dataflow",
                "field": "client_manager.client_id",
                "message": str(exc),
                "action_required": "Resolve or select the DataFlow Client Manager client before listing entities.",
            }
        except Exception as exc:
            return {"error": str(exc)}

    async def df_get_request_snapshot_by_id(request_id: str, file_id: str) -> dict:
        """Retrieve one specific historical DataFlow App request snapshot by file ID."""
        try:
            return await module._df_get(
                f"dataflow/app/v1/requests/{request_id}/snapshot/{file_id}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    module.df_get_entities = df_get_entities
    module.df_get_request_snapshot_by_id = df_get_request_snapshot_by_id

    entity_tool = next((t for t in module.TOOLS if t.get("name") == "df_get_entities"), None)
    if entity_tool is not None:
        entity_tool["description"] = (
            "List DataFlow entities. Supports the documented OData filter/order/paging controls. "
            "For Client Manager-enabled DataFlow, Agent Josh resolves and sends the required cmId "
            "from DataFlow product context; do not supply another product's client/entity ID."
        )
        entity_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "filter": {
                    "type": "string",
                    "description": (
                        "Optional DataFlow OData $filter expression using documented entity fields, "
                        "for example entityName eq 'ACME Ltd'"
                    ),
                },
                "orderby": {
                    "type": "string",
                    "description": "Optional DataFlow OData $orderby expression, e.g. entityName asc",
                },
                "skip": {"type": "integer", "minimum": 0, "default": 0},
                "top": {"type": "integer", "minimum": 0, "default": 0},
            },
            "required": [],
        }

    snapshot_tool = {
        "name": "df_get_request_snapshot_by_id",
        "description": (
            "Retrieve a specific historical DataFlow App request snapshot by its file ID. "
            "Use df_get_request_snapshot for the latest snapshot; use this action when auditing "
            "or comparing a known earlier snapshot."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "request_id": {"type": "string", "description": "DataFlow request ID"},
                "file_id": {"type": "string", "description": "Snapshot file ID returned by DataFlow"},
            },
            "required": ["request_id", "file_id"],
        },
    }
    existing_snapshot = next(
        (t for t in module.TOOLS if t.get("name") == snapshot_tool["name"]),
        None,
    )
    if existing_snapshot is None:
        module.TOOLS.append(snapshot_tool)
    else:
        existing_snapshot.clear()
        existing_snapshot.update(snapshot_tool)

    module.HANDLERS["df_get_entities"] = lambda args: df_get_entities(**args)
    module.HANDLERS["df_get_request_snapshot_by_id"] = (
        lambda args: df_get_request_snapshot_by_id(**args)
    )
