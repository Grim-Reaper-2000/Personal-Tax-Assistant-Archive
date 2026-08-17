"""Source-backed DataHub Job Service contract corrections.

Canonical source:
- tr-knowledge/api-specs/datahub/api-1 (33).json

Corrections installed here:
- list jobs with canonical filter/sort/offset/limit controls;
- create/update expose only canonical CreateOrUpdateJobRequest fields.
"""

from __future__ import annotations

from typing import Any


_JOB_STATUSES = ["STAGED", "STARTED", "PROCESSING", "COMPLETED", "FAILED"]
_JOB_OBJECT_ID_SCHEMA = {"type": "string", "minLength": 24, "maxLength": 24}


def install_datahub_job_contract(module: Any) -> None:
    """Install exact model-facing DataHub Job discovery/create/update contracts."""

    async def dh_list_jobs(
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
            return await module._dh_get("data-hub/v1/jobs", params=params)
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_create_job(
        template_id: str,
        ingestion_id: str,
        name: str,
        year: int = 0,
        period: int = 0,
        status: str = "STARTED",
    ) -> dict:
        try:
            body: dict = {
                "name": name,
                "status": status,
                "template_id": str(template_id),
                "ingest_id": str(ingestion_id),
            }
            if year:
                body["year"] = int(year)
            if period:
                body["period"] = int(period)
            return await module._dh_post("data-hub/v1/jobs", body)
        except Exception as exc:
            return {"error": str(exc)}

    async def dh_update_job(
        job_id: str,
        name: str = "",
        status: str = "",
        year: int = 0,
        period: int = 0,
        template_id: str = "",
        ingestion_id: str = "",
    ) -> dict:
        try:
            body: dict = {}
            if name:
                body["name"] = name
            if status:
                body["status"] = status
            if year:
                body["year"] = int(year)
            if period:
                body["period"] = int(period)
            if template_id:
                body["template_id"] = str(template_id)
            if ingestion_id:
                body["ingest_id"] = str(ingestion_id)
            if not body:
                return {
                    "error": "no_job_fields",
                    "message": "Provide at least one canonical Job field to update.",
                }

            token = await module._get_dh_token()
            async with module.httpx.AsyncClient() as client:
                resp = await client.patch(
                    f"{module._dh_base()}/data-hub/v1/jobs/{job_id}",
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

    module.dh_list_jobs = dh_list_jobs
    module.dh_create_job = dh_create_job
    module.dh_update_job = dh_update_job

    by_name = {tool.get("name"): tool for tool in module.TOOLS}

    list_tool = by_name.get("dh_list_jobs")
    if list_tool is not None:
        list_tool["description"] = (
            "List DataHub jobs using canonical filter, sort, offset and limit query controls."
        )
        list_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "filter": {"type": "string"},
                "sort": {"type": "string"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "default": 100},
            },
            "required": [],
        }

    create_tool = by_name.get("dh_create_job")
    if create_tool is not None:
        create_tool["description"] = (
            "Create a DataHub ingestion job using canonical Job Service fields. The live-proven "
            "Agent Josh workflow defaults status to STARTED so a fully specified job begins immediately; "
            "use STAGED when you intend to edit it before starting. REQUIRES user confirmation before calling."
        )
        create_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "template_id": dict(_JOB_OBJECT_ID_SCHEMA),
                "ingestion_id": {
                    **_JOB_OBJECT_ID_SCHEMA,
                    "description": "The ingest_id returned by the uploaded DataHub file/ingestion",
                },
                "name": {"type": "string"},
                "year": {"type": "integer"},
                "period": {"type": "integer"},
                "status": {"type": "string", "enum": _JOB_STATUSES, "default": "STARTED"},
            },
            "required": ["template_id", "ingestion_id", "name"],
        }

    update_tool = by_name.get("dh_update_job")
    if update_tool is not None:
        update_tool["description"] = (
            "Update canonical DataHub Job fields. The API permits updates only while the job is STAGED; "
            "retrieve the job first and do not attempt to mutate PROCESSING/COMPLETED/FAILED jobs. "
            "REQUIRES user confirmation before calling."
        )
        update_tool["input_schema"] = {
            "type": "object",
            "properties": {
                "job_id": {"type": "string"},
                "name": {"type": "string"},
                "status": {"type": "string", "enum": _JOB_STATUSES},
                "year": {"type": "integer"},
                "period": {"type": "integer"},
                "template_id": dict(_JOB_OBJECT_ID_SCHEMA),
                "ingestion_id": {
                    **_JOB_OBJECT_ID_SCHEMA,
                    "description": "Canonical ingest_id, exposed as ingestion_id for model consistency",
                },
            },
            "required": ["job_id"],
        }

    module.HANDLERS["dh_list_jobs"] = lambda args: dh_list_jobs(**args)
    module.HANDLERS["dh_create_job"] = lambda args: dh_create_job(**args)
    module.HANDLERS["dh_update_job"] = lambda args: dh_update_job(**args)
