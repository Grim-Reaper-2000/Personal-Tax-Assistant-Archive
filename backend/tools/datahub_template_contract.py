"""Source-backed DataHub Template Service contract corrections.

Canonical source:
- tr-knowledge/api-specs/datahub/template-service-10.json

Corrections/capabilities installed here:
- PATCH /templates/{id} accepts only pipeline, source, is_hidden, and name.
- GET /templates/{templateId}/revisions exposes canonical filter/sort/offset/limit.
- Template revision IDs are integers in the canonical contract.
"""

from __future__ import annotations

from typing import Any


def install_datahub_template_contract(module: Any) -> None:
    """Install canonical DataHub Template write and revision-history contracts."""

    async def dh_update_template(
        template_id: str,
        name: str = "",
        pipeline: list | None = None,
        source: dict | None = None,
        is_hidden: bool | None = None,
    ) -> dict:
        try:
            body: dict = {}
            if name:
                body["name"] = name
            if pipeline is not None:
                body["pipeline"] = pipeline
            if source is not None:
                body["source"] = source
            if is_hidden is not None:
                body["is_hidden"] = bool(is_hidden)
            if not body:
                return {
                    "error": "no_template_fields",
                    "message": "Provide at least one canonical Template field to update.",
                }

            token = await module._get_dh_token()
            async with module.httpx.AsyncClient() as client:
                resp = await client.patch(
                    f"{module._dh_base()}/data-hub/v1/templates/{template_id}",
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
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_template_revisions(
        template_id: str,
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
                f"data-hub/v1/templates/{template_id}/revisions",
                params=params,
            )
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_get_template_revision(template_id: str, revision_id: int) -> dict:
        try:
            return await module._dh_get(
                f"data-hub/v1/templates/{template_id}/revisions/{int(revision_id)}"
            )
        except Exception as exc:
            return {"error": str(exc)}

    module.dh_update_template = dh_update_template
    module.dh_get_template_revisions = dh_get_template_revisions
    module.dh_get_template_revision = dh_get_template_revision

    by_name = {tool.get("name"): tool for tool in module.TOOLS}

    tool = by_name.get("dh_update_template")
    if tool is not None:
        tool["description"] = (
            "Update a DataHub ingestion template using the canonical Template Service PATCH fields: "
            "name, pipeline, source, and is_hidden. To change column identification/mapping, provide "
            "the complete revised pipeline rather than a non-canonical columnMappings shortcut. "
            "REQUIRES user confirmation before calling."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "template_id": {"type": "string"},
                "name": {"type": "string"},
                "pipeline": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Canonical ordered Template pipeline operators",
                },
                "source": {
                    "type": "object",
                    "properties": {
                        "type": {"type": "string", "description": "Source file type, e.g. XLSX or DELIMITED"},
                        "delimiter": {"type": "string"},
                        "named_range": {"type": "string"},
                        "worksheet_name": {"type": "string"},
                        "worksheet_index": {"type": "integer"},
                        "cell_range": {"type": "string"},
                    },
                    "description": "Canonical Template Source fields",
                },
                "is_hidden": {"type": "boolean"},
            },
            "required": ["template_id"],
        }

    tool = by_name.get("dh_get_template_revisions")
    if tool is not None:
        tool["description"] = (
            "List DataHub template revisions using canonical filter, sort, offset and limit controls."
        )
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "template_id": {"type": "string"},
                "filter": {"type": "string"},
                "sort": {"type": "string"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "default": 100},
            },
            "required": ["template_id"],
        }

    tool = by_name.get("dh_get_template_revision")
    if tool is not None:
        tool["description"] = "Get a specific DataHub template revision by canonical integer revision ID."
        tool["input_schema"] = {
            "type": "object",
            "properties": {
                "template_id": {"type": "string"},
                "revision_id": {"type": "integer"},
            },
            "required": ["template_id", "revision_id"],
        }

    module.HANDLERS["dh_update_template"] = lambda args: dh_update_template(**args)
    module.HANDLERS["dh_get_template_revisions"] = lambda args: dh_get_template_revisions(**args)
    module.HANDLERS["dh_get_template_revision"] = lambda args: dh_get_template_revision(**args)
