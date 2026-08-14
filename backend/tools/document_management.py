"""
ONESOURCE Document Management Service (ODMS) tools.
Base URL: derived from tenant_config OCT base_url + /odms
Auth: uses OCT token (same credentials as OCT).
"""

import httpx
from typing import Any


# Import token helper from onesource module
from tools.onesource import _get_oct_token, _cfg, _PermDenied


def _odms_base() -> str:
    import tenant_config as _tc
    return _tc.get_product_tenant("oct").get("base_url", "https://api.onesourcetax.com") + "/odms"


async def _odms_get(path: str, params: dict | None = None) -> Any:
    token = await _get_oct_token()
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{_odms_base()}/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params=params or {},
            timeout=20,
        )
        if resp.status_code in (401, 403):
            raise _PermDenied(path, resp.status_code, resp.text[:200])
        resp.raise_for_status()
        return resp.json()


async def _odms_post_json(path: str, body: dict) -> Any:
    token = await _get_oct_token()
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{_odms_base()}/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
            json=body,
            timeout=30,
        )
        if resp.status_code in (401, 403):
            raise _PermDenied(path, resp.status_code, resp.text[:200])
        resp.raise_for_status()
        return resp.json()


async def _odms_post_multipart(path: str, fields: dict, file_path: str) -> Any:
    token = await _get_oct_token()
    with open(file_path, "rb") as fh:
        import os
        filename = os.path.basename(file_path)
        files = {"file": (filename, fh, "application/octet-stream")}
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{_odms_base()}/{path.lstrip('/')}",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                data=fields,
                files=files,
                timeout=60,
            )
    if resp.status_code in (401, 403):
        raise _PermDenied(path, resp.status_code, resp.text[:200])
    resp.raise_for_status()
    try:
        return resp.json()
    except Exception:
        return {"success": True, "status": resp.status_code}


# ── Public functions ──────────────────────────────────────────────────────────

async def odms_upload_to_calendar(file_path: str, due_date_id: str, description: str = "") -> dict:
    """Upload a document linked to a Calendar DueDate. REQUIRES confirmation."""
    try:
        fields: dict = {"dueDateId": due_date_id}
        if description:
            fields["description"] = description
        return await _odms_post_multipart("calendar", fields, file_path)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def odms_upload_to_workflow(file_path: str, workflow_id: str, description: str = "") -> dict:
    """Upload a document linked to a Workflow. REQUIRES confirmation."""
    try:
        fields: dict = {"workflowId": workflow_id}
        if description:
            fields["description"] = description
        return await _odms_post_multipart("workflow", fields, file_path)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def odms_upload_to_dataflow(file_path: str, dataflow_request_id: str, description: str = "") -> dict:
    """Upload a document linked to a DataFlow request. REQUIRES confirmation."""
    try:
        fields: dict = {"dataflowRequestId": dataflow_request_id}
        if description:
            fields["description"] = description
        return await _odms_post_multipart("dataflow", fields, file_path)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def odms_get_document(document_id: str) -> dict:
    """Get document metadata (file type, size, created date, virus scan status)."""
    try:
        return await _odms_get(f"document/{document_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def odms_search_documents(filters: dict, page: int = 1, page_size: int = 20) -> dict:
    """Search documents with filters. filters can include customFields and systemFields."""
    try:
        body = {"filters": filters, "page": page, "pageSize": page_size}
        return await _odms_post_json("document/search", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def odms_download_document(document_id: str) -> dict:
    """Get download URL/info for a document file. Returns metadata and content reference, not binary."""
    try:
        result = await _odms_get(f"document/{document_id}/file")
        return result
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def odms_get_search_filters() -> dict:
    """Get available filter fields for document search."""
    try:
        return await _odms_get("document/search/filters")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Tool definitions ──────────────────────────────────────────────────────────

TOOLS = [
    {
        "name": "odms_upload_to_calendar",
        "description": "Upload a document file and link it to a Calendar DueDate in ONESOURCE Document Management. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "file_path":   {"type": "string", "description": "Absolute path to the file to upload"},
                "due_date_id": {"type": "string", "description": "Calendar DueDate ID to link the document to"},
                "description": {"type": "string", "description": "Optional document description"},
            },
            "required": ["file_path", "due_date_id"],
        },
    },
    {
        "name": "odms_upload_to_workflow",
        "description": "Upload a document file and link it to a Workflow in ONESOURCE Document Management. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "file_path":   {"type": "string", "description": "Absolute path to the file to upload"},
                "workflow_id": {"type": "string", "description": "Workflow ID to link the document to"},
                "description": {"type": "string", "description": "Optional document description"},
            },
            "required": ["file_path", "workflow_id"],
        },
    },
    {
        "name": "odms_upload_to_dataflow",
        "description": "Upload a document file and link it to a DataFlow request in ONESOURCE Document Management. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "file_path":            {"type": "string", "description": "Absolute path to the file to upload"},
                "dataflow_request_id":  {"type": "string", "description": "DataFlow request ID to link the document to"},
                "description":          {"type": "string", "description": "Optional document description"},
            },
            "required": ["file_path", "dataflow_request_id"],
        },
    },
    {
        "name": "odms_get_document",
        "description": "Get document metadata from ONESOURCE Document Management — file type, size, created date, virus scan status.",
        "input_schema": {"type": "object", "properties": {"document_id": {"type": "string"}}, "required": ["document_id"]},
    },
    {
        "name": "odms_search_documents",
        "description": "Search ONESOURCE Document Management with filters. filters object can include systemFields (e.g. documentType, status) and customFields.",
        "input_schema": {
            "type": "object",
            "properties": {
                "filters":   {"type": "object", "description": "Search filters e.g. {\"systemFields\": {\"status\": \"active\"}}"},
                "page":      {"type": "integer", "default": 1},
                "page_size": {"type": "integer", "default": 20},
            },
            "required": ["filters"],
        },
    },
    {
        "name": "odms_download_document",
        "description": "Get the download URL/info for a document stored in ONESOURCE Document Management. Returns content reference, not the binary file.",
        "input_schema": {"type": "object", "properties": {"document_id": {"type": "string"}}, "required": ["document_id"]},
    },
    {
        "name": "odms_get_search_filters",
        "description": "Get the available filter fields for document search in ONESOURCE Document Management.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
]

HANDLERS = {
    "odms_upload_to_calendar":  lambda args: odms_upload_to_calendar(**args),
    "odms_upload_to_workflow":  lambda args: odms_upload_to_workflow(**args),
    "odms_upload_to_dataflow":  lambda args: odms_upload_to_dataflow(**args),
    "odms_get_document":        lambda args: odms_get_document(**args),
    "odms_search_documents":    lambda args: odms_search_documents(**args),
    "odms_download_document":   lambda args: odms_download_document(**args),
    "odms_get_search_filters":  lambda args: odms_get_search_filters(**args),
}
