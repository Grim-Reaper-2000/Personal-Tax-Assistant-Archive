"""Source-backed DataHub Query Comparisons write contracts.

Canonical source:
- tr-knowledge/api-specs/datahub/Datahub Query Comparisons Service.json

Adds canonical comparison creation and status update writes.
"""

from __future__ import annotations

from typing import Any


_COMPARISON_STATUSES = ["STAGED", "STARTED", "PROCESSING", "COMPLETE"]
_DATASET_SOURCES = ["DATAHUB_TOPIC", "DATAHUB_COLLECTION_VERSION"]


def install_datahub_query_comparison_writes_contract(module: Any) -> None:
    """Expose exact DataHub Query Comparison create/update actions."""

    async def dh_create_query_comparison(
        status: str,
        selected: dict,
        compared: dict,
    ) -> dict:
        try:
            if status not in _COMPARISON_STATUSES:
                return {"error": "invalid_status", "message": "Unsupported comparison status."}
            return await module._dh_post(
                "data-hub/v1/query/v2/comparisons",
                {"status": status, "selected": selected, "compared": compared},
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_update_query_comparison_status(
        comparison_id: str,
        status: str,
    ) -> dict:
        try:
            if status not in _COMPARISON_STATUSES:
                return {"error": "invalid_status", "message": "Unsupported comparison status."}
            token = await module._get_dh_token()
            async with module.httpx.AsyncClient() as client:
                resp = await client.patch(
                    f"{module._dh_base()}/data-hub/v1/query/v2/comparisons/{comparison_id}",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept": "application/json",
                        "Content-Type": "application/json",
                    },
                    json={"status": status},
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
        except Exception as exc:
            return {"error": str(exc)}

    module.dh_create_query_comparison = dh_create_query_comparison
    module.dh_update_query_comparison_status = dh_update_query_comparison_status

    dataset_schema = {
        "type": "object",
        "properties": {
            "source": {"type": "string", "enum": _DATASET_SOURCES},
            "name": {"type": "string", "minLength": 1},
            "key": {"type": "string", "minLength": 1},
            "index_columns": {"type": "array", "items": {"type": "integer"}},
            "compare_columns": {"type": "array", "items": {"type": "integer"}},
            "context_columns": {"type": "array", "items": {"type": "integer"}},
        },
        "required": ["source", "name", "key"],
        "additionalProperties": False,
    }

    existing = {tool.get("name") for tool in module.TOOLS}
    if "dh_create_query_comparison" not in existing:
        module.TOOLS.append({
            "name": "dh_create_query_comparison",
            "description": (
                "Create a DataHub Query Comparison between a selected and compared DataHub topic or collection version. "
                "Provide exact source keys/names and the matching/compare/context column indexes. "
                "REQUIRES user confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "enum": _COMPARISON_STATUSES},
                    "selected": dataset_schema,
                    "compared": dataset_schema,
                },
                "required": ["status", "selected", "compared"],
            },
            "authorization": {
                "risk": "externally_consequential",
                "classification_source": "explicit_datahub_query_comparison_create",
            },
        })

    if "dh_update_query_comparison_status" not in existing:
        module.TOOLS.append({
            "name": "dh_update_query_comparison_status",
            "description": (
                "Update only the canonical status of an existing DataHub Query Comparison. "
                "REQUIRES user confirmation before calling."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "comparison_id": {"type": "string", "minLength": 1},
                    "status": {"type": "string", "enum": _COMPARISON_STATUSES},
                },
                "required": ["comparison_id", "status"],
            },
            "authorization": {
                "risk": "externally_consequential",
                "classification_source": "explicit_datahub_query_comparison_status_write",
            },
        })

    module.HANDLERS["dh_create_query_comparison"] = lambda args: dh_create_query_comparison(**args)
    module.HANDLERS["dh_update_query_comparison_status"] = (
        lambda args: dh_update_query_comparison_status(**args)
    )
