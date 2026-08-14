"""
General Ledger Manager (GLM) connector.
Base URL: https://api.onesourcetax.com/general-ledger-manager/v1
Auth: OCT bearer token — requires GLM API product subscription on the credentials.

NOTE: GLM uses the GLOBAL endpoint (api.onesourcetax.com), not EMEA/APAC regional.
If the tenant does not have GLM subscribed, the API returns 401 and tools return
{"error": "glm_not_subscribed", ...}.
"""

import httpx
import tenant_config as _tc
from tools.onesource import _get_oct_token

def _glm_base() -> str:
    return _tc.get_product_tenant("glm").get("base_url", "https://api.onesourcetax.com")


# ── Internal HTTP helpers ─────────────────────────────────────────────────────

def _glm_headers_extra() -> dict:
    """Optional GLM client ID / number headers from tenant config if present.

    (fixed 2026-08-11 -- NAME COLLISION introduced the same day. This read `cfg["client_id"]`
    and sent it as the `X-ONESOURCE-Client-Id` header. That was fine when `client_id` didn't
    exist as a tenant field, but the tenant-credential redesign earlier today made `client_id`
    the tenant's OAuth CLIENT ID -- so this would have started sending an OAuth credential as a
    GLM business header on every GLM call: wrong value, and a credential in a header it has no
    business being in. The GLM business identifiers are now read from unambiguous
    `glm_client_id`/`glm_client_number` keys, with the legacy `client_number` still honoured
    since it never collided.)
    """
    cfg = _tc.get_product_tenant("glm")
    extra = {}
    if cfg.get("glm_client_id"):
        extra["X-ONESOURCE-Client-Id"] = cfg["glm_client_id"]
    if cfg.get("glm_client_number") or cfg.get("client_number"):
        extra["X-ONESOURCE-Client-Number"] = cfg.get("glm_client_number") or cfg["client_number"]
    return extra


def _glm_not_subscribed_error(resp: httpx.Response) -> dict | None:
    """Return GLM subscription error dict on 401, else None."""
    if resp.status_code == 401:
        return {
            "error": "glm_not_subscribed",
            "message": (
                "GLM is not enabled for this tenant. "
                "Contact your TR account team to enable the General Ledger Manager API subscription."
            ),
        }
    return None


async def _glm_get(path: str, params: dict = None) -> dict:
    token = await _get_oct_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        **_glm_headers_extra(),
    }
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{_glm_base()}/general-ledger-manager/v1/{path.lstrip('/')}",
            headers=headers,
            params=params or {},
            timeout=30,
        )
        sub_err = _glm_not_subscribed_error(resp)
        if sub_err:
            return sub_err
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _glm_post(path: str, body: dict) -> dict:
    token = await _get_oct_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        **_glm_headers_extra(),
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{_glm_base()}/general-ledger-manager/v1/{path.lstrip('/')}",
            headers=headers,
            json=body,
            timeout=30,
        )
        sub_err = _glm_not_subscribed_error(resp)
        if sub_err:
            return sub_err
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _glm_put(path: str, body: dict) -> dict:
    token = await _get_oct_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        **_glm_headers_extra(),
    }
    async with httpx.AsyncClient() as client:
        resp = await client.put(
            f"{_glm_base()}/general-ledger-manager/v1/{path.lstrip('/')}",
            headers=headers,
            json=body,
            timeout=30,
        )
        sub_err = _glm_not_subscribed_error(resp)
        if sub_err:
            return sub_err
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _glm_patch(path: str, body: dict) -> dict:
    token = await _get_oct_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        **_glm_headers_extra(),
    }
    async with httpx.AsyncClient() as client:
        resp = await client.patch(
            f"{_glm_base()}/general-ledger-manager/v1/{path.lstrip('/')}",
            headers=headers,
            json=body,
            timeout=30,
        )
        sub_err = _glm_not_subscribed_error(resp)
        if sub_err:
            return sub_err
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _glm_delete(path: str) -> dict:
    token = await _get_oct_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        **_glm_headers_extra(),
    }
    async with httpx.AsyncClient() as client:
        resp = await client.delete(
            f"{_glm_base()}/general-ledger-manager/v1/{path.lstrip('/')}",
            headers=headers,
            timeout=30,
        )
        sub_err = _glm_not_subscribed_error(resp)
        if sub_err:
            return sub_err
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


# ── DATA FIELDS (Blueprints) ──────────────────────────────────────────────────

async def glm_list_blueprints(filter: str = "", sort: str = "", offset: int = 0, limit: int = 20) -> dict:
    """List GLM data field blueprints."""
    try:
        params = {"offset": offset, "limit": limit}
        if filter:
            params["filter"] = filter
        if sort:
            params["sort"] = sort
        return await _glm_get("blueprints", params)
    except Exception as e:
        return {"error": str(e)}


_BLUEPRINTS_READ_ONLY = (
    "The GLM API exposes blueprints as read-only reference data — /blueprints and "
    "/blueprints/{id} define GET only, and there is no columns sub-resource. "
    "Blueprints must be created and edited in the ONESOURCE UI. Use "
    "glm_list_blueprints / glm_get_blueprint to read them."
)


async def glm_create_blueprint(name: str, blueprint_type_id: str, columns: list = None) -> dict:
    """NOT SUPPORTED — GLM blueprints are read-only reference data.

    (fixed 2026-08-06: previously POSTed to /blueprints, which defines GET only.
    The request could never succeed. Returns a structured error instead of firing
    a doomed call. Note the sibling DataHub service DOES accept POST /blueprints —
    that is a different service and is not reachable through this module.)
    """
    return {"error": "unsupported_operation", "message": _BLUEPRINTS_READ_ONLY,
            "attempted": {"name": name, "blueprint_type_id": blueprint_type_id}}


async def glm_get_blueprint(blueprint_id: str) -> dict:
    """Get a specific GLM blueprint by ID."""
    try:
        return await _glm_get(f"blueprints/{blueprint_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_update_blueprint_name(blueprint_id: str, name: str) -> dict:
    """NOT SUPPORTED — GLM blueprints are read-only reference data.

    (fixed 2026-08-06: previously PATCHed /blueprints/{id}, which defines GET only.)
    """
    return {"error": "unsupported_operation", "message": _BLUEPRINTS_READ_ONLY,
            "attempted": {"blueprint_id": blueprint_id, "name": name}}


async def glm_update_blueprint_column(blueprint_id: str, column_name: str, new_name: str) -> dict:
    """NOT SUPPORTED — GLM blueprints are read-only reference data.

    (fixed 2026-08-06: previously PATCHed /blueprints/{id}/columns/{column},
    a path that does not exist in the API at all.)
    """
    return {"error": "unsupported_operation", "message": _BLUEPRINTS_READ_ONLY,
            "attempted": {"blueprint_id": blueprint_id, "column": column_name, "new_name": new_name}}


async def glm_list_blueprint_custom_views(blueprint_id: str) -> dict:
    """List custom views for a GLM blueprint."""
    try:
        return await _glm_get(f"blueprints/{blueprint_id}/custom-views")
    except Exception as e:
        return {"error": str(e)}


async def glm_create_blueprint_custom_view(blueprint_id: str, name: str,
                                           group_by: list = None,
                                           aggregation: list = None,
                                           columns: list = None) -> dict:
    """Create a custom view (grouped/aggregated projection) for a GLM blueprint. REQUIRES confirmation.

    group_by:    [{"source_column": "onesource_account_code"}, ...]  (required)
    aggregation: [{"source_column": "149114", "name": "Total", "operator": "MAX"}, ...] (required)
                 operator is one of the GLM aggregation operators, e.g. SUM/MAX/MIN/AVG.

    (fixed 2026-08-06: sent {"name", "columns"}. CustomViewDTO requires
    name + group_by + aggregation and defines no `columns` field, so every call
    400'd on two missing required fields. A bare `columns` list is now interpreted
    as the group_by columns for backwards compatibility. UNVERIFIED — GLM 401.)
    """
    try:
        gb: list = []
        for c in (group_by or columns or []):
            gb.append(c if isinstance(c, dict) else {"source_column": str(c)})

        missing = []
        if not gb:
            missing.append("group_by")
        if not aggregation:
            missing.append("aggregation")
        if missing:
            return {
                "error": "needs_info",
                "message": (f"GLM custom views require {' and '.join(missing)}. "
                            "group_by: [{'source_column': 'onesource_account_code'}]; "
                            "aggregation: [{'source_column': '<col>', 'name': '<output name>', "
                            "'operator': 'SUM'}]."),
                "missing": missing,
            }

        body = {"name": name, "group_by": gb, "aggregation": aggregation}
        return await _glm_post(f"blueprints/{blueprint_id}/custom-views", body)
    except Exception as e:
        return {"error": str(e)}


async def glm_get_blueprint_custom_view(blueprint_id: str, custom_view_id: str) -> dict:
    """Get a specific custom view for a GLM blueprint."""
    try:
        return await _glm_get(f"blueprints/{blueprint_id}/custom-views/{custom_view_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_list_blueprint_types() -> dict:
    """List all available GLM blueprint types."""
    try:
        return await _glm_get("blueprint-types")
    except Exception as e:
        return {"error": str(e)}


async def glm_get_blueprint_type_columns(type_id: str) -> dict:
    """Get column definitions for a GLM blueprint type."""
    try:
        return await _glm_get(f"blueprint-types/{type_id}/columns")
    except Exception as e:
        return {"error": str(e)}


# ── PROCESSING INSTRUCTIONS (Templates) ──────────────────────────────────────

async def glm_list_templates(offset: int = 0, limit: int = 20) -> dict:
    """List all GLM processing instruction templates."""
    try:
        return await _glm_get("templates", {"offset": offset, "limit": limit})
    except Exception as e:
        return {"error": str(e)}


async def glm_create_template(name: str, blueprint_id: str, column_mappings: list) -> dict:
    """Create a new GLM processing instruction template. REQUIRES confirmation."""
    try:
        return await _glm_post("templates", {"name": name, "blueprintId": blueprint_id, "columnMappings": column_mappings})
    except Exception as e:
        return {"error": str(e)}


async def glm_get_template(template_id: str) -> dict:
    """Get a specific GLM template by ID."""
    try:
        return await _glm_get(f"templates/{template_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_update_template(template_id: str, updates: dict) -> dict:
    """Update a GLM processing-instruction template. REQUIRES confirmation.

    updates accepts PatchTemplateRequest fields: name, is_hidden, pipeline, source.

    (fixed 2026-08-06: used PUT. /templates/{id} defines only GET and PATCH, so
    PUT would 405. UNVERIFIED — GLM returns 401 on this tenant.)
    """
    try:
        return await _glm_patch(f"templates/{template_id}", updates)
    except Exception as e:
        return {"error": str(e)}


# ── DATA QUEUE (Ingestions / Files) ──────────────────────────────────────────

async def glm_list_ingestions(offset: int = 0, limit: int = 20) -> dict:
    """List all GLM data queue ingestions."""
    try:
        return await _glm_get("ingest/ingestions", {"offset": offset, "limit": limit})
    except Exception as e:
        return {"error": str(e)}


async def glm_get_ingestion(ingestion_id: str) -> dict:
    """Get details of a specific GLM ingestion."""
    try:
        return await _glm_get(f"ingest/ingestions/{ingestion_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_delete_ingestion(ingestion_id: str) -> dict:
    """Delete a GLM ingestion. REQUIRES confirmation."""
    try:
        return await _glm_delete(f"ingest/ingestions/{ingestion_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_update_ingestion(ingestion_id: str, year: str = "", period: str = "", name: str = "") -> dict:
    """Update a GLM ingestion. REQUIRES confirmation."""
    try:
        body: dict = {}
        if year:
            body["year"] = year
        if period:
            body["period"] = period
        if name:
            body["name"] = name
        return await _glm_patch(f"ingest/ingestions/{ingestion_id}", body)
    except Exception as e:
        return {"error": str(e)}


async def glm_get_ingestion_records(ingestion_id: str, offset: int = 0, limit: int = 50) -> dict:
    """Get records from a GLM ingestion."""
    try:
        return await _glm_get(f"ingest/ingestions/{ingestion_id}/records", {"offset": offset, "limit": limit})
    except Exception as e:
        return {"error": str(e)}


async def glm_list_files(offset: int = 0, limit: int = 20) -> dict:
    """List all files across GLM ingestions."""
    try:
        return await _glm_get("ingest/files", {"offset": offset, "limit": limit})
    except Exception as e:
        return {"error": str(e)}


async def glm_add_file(file_name: str, delimiter: str = ",", year: int = 0,
                       period: int = 0, ingestion_id: str = "", description: str = "") -> dict:
    """Create a GLM ingest file slot, then upload bytes with glm_upload_file.

    (fixed 2026-08-06: sent {"fileName","ingestionId","description"}. FileRequest
    is {"name" (required), "delimiter", "year", "period"} — there is no
    fileName/ingestionId/description field, and the ingestion id is an OUTPUT of
    this call. Same bug as dh_add_file, where the identical fix was verified live
    against the DataHub ingest service: OLD body -> 400 "Name should be provided
    and not empty."; NEW body accepted. UNVERIFIED on GLM itself — 401.)
    """
    try:
        body: dict = {"name": file_name, "delimiter": delimiter}
        if year:
            body["year"] = int(year)
        if period:
            body["period"] = int(period)
        return await _glm_post("ingest/files", body)
    except Exception as e:
        return {"error": str(e)}


async def glm_get_file(file_id: str) -> dict:
    """Get details of a specific GLM ingest file."""
    try:
        return await _glm_get(f"ingest/files/{file_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_update_file(file_id: str, updates: dict) -> dict:
    """Update a GLM ingest file. REQUIRES confirmation."""
    try:
        return await _glm_patch(f"ingest/files/{file_id}", updates)
    except Exception as e:
        return {"error": str(e)}


async def glm_upload_file(file_id: str, file_path: str) -> dict:
    """Upload a local file to a GLM ingest file slot (multipart). REQUIRES confirmation."""
    try:
        token = await _get_oct_token()
        headers = {
            "Authorization": f"Bearer {token}",
            **_glm_headers_extra(),
        }
        async with httpx.AsyncClient() as client:
            with open(file_path, "rb") as f:
                resp = await client.post(
                    f"{_glm_base()}/general-ledger-manager/v1/ingest/files/{file_id}/upload",
                    headers=headers,
                    files={"file": f},
                    timeout=120,
                )
            sub_err = _glm_not_subscribed_error(resp)
            if sub_err:
                return sub_err
            resp.raise_for_status()
            try:
                return resp.json()
            except Exception:
                return {"success": True, "status": resp.status_code}
    except Exception as e:
        return {"error": str(e)}


async def glm_create_xlsx_preview(ingestion_id: str, file_id: str = "",
                                  worksheet_name: str = "", worksheet_index: int = -1,
                                  named_range: str = "", cell_range: str = "") -> dict:
    """Create a preview of an XLSX ingestion, scoped to a worksheet/range.

    Identify the sheet with worksheet_name OR worksheet_index (see
    glm_get_xlsx_worksheets), and optionally narrow to named_range or cell_range
    (e.g. "A10:C100").

    (fixed 2026-08-06: sent {"fileId": ...}, which PreviewRequest does not define
    at all — the ingestion is already identified by the path. The real fields are
    worksheet_index / worksheet_name / named_range / cell_range. `file_id` is kept
    only for signature compatibility and is ignored. UNVERIFIED — GLM 401.)
    """
    try:
        body: dict = {}
        if worksheet_name:
            body["worksheet_name"] = worksheet_name
        if worksheet_index >= 0:
            body["worksheet_index"] = int(worksheet_index)
        if named_range:
            body["named_range"] = named_range
        if cell_range:
            body["cell_range"] = cell_range
        return await _glm_post(
            f"ingest/extensions/readers/xlsx-ingestions/{ingestion_id}/previews",
            body,
        )
    except Exception as e:
        return {"error": str(e)}


async def glm_get_xlsx_preview(preview_id: str) -> dict:
    """Get the status and details of a GLM XLSX preview."""
    try:
        return await _glm_get(f"ingest/extensions/readers/xlsx-ingestions/previews/{preview_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_get_xlsx_preview_records(preview_id: str, offset: int = 0, limit: int = 50) -> dict:
    """Get records from a GLM XLSX preview."""
    try:
        return await _glm_get(
            f"ingest/extensions/readers/xlsx-ingestions/previews/{preview_id}/records",
            {"offset": offset, "limit": limit},
        )
    except Exception as e:
        return {"error": str(e)}


async def glm_get_delimited_records(ingestion_id: str, offset: int = 0) -> dict:
    """Get records from a delimited (CSV/TSV) GLM ingestion."""
    try:
        return await _glm_get(
            f"ingest/extensions/readers/delimited-ingestions/{ingestion_id}/records",
            {"offset": offset},
        )
    except Exception as e:
        return {"error": str(e)}


async def glm_get_xlsx_named_ranges(ingestion_id: str) -> dict:
    """Get named ranges from an XLSX file in a GLM ingestion."""
    try:
        return await _glm_get(f"ingest/extensions/readers/xlsx-ingestions/{ingestion_id}/named-ranges")
    except Exception as e:
        return {"error": str(e)}


async def glm_get_xlsx_worksheets(ingestion_id: str) -> dict:
    """Get worksheet tabs from an XLSX file in a GLM ingestion."""
    try:
        return await _glm_get(f"ingest/extensions/readers/xlsx-ingestions/{ingestion_id}/worksheets")
    except Exception as e:
        return {"error": str(e)}


# ── TRIAL BALANCE (Topics) ────────────────────────────────────────────────────

async def glm_list_trial_balances(offset: int = 0, limit: int = 20) -> dict:
    """List all processed Trial Balances in GLM."""
    try:
        return await _glm_get("topics", {"offset": offset, "limit": limit})
    except Exception as e:
        return {"error": str(e)}


async def glm_get_trial_balance(topic_id: str) -> dict:
    """Get details of a specific GLM Trial Balance."""
    try:
        return await _glm_get(f"topics/{topic_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_update_trial_balance(topic_id: str, updates: dict) -> dict:
    """Update a GLM Trial Balance (topic). REQUIRES confirmation.

    TopicPatchRequestDTO defines exactly one field: is_hidden (boolean).

    (fixed 2026-08-06: used PUT. /topics/{id} defines only GET and PATCH, so PUT
    would 405. UNVERIFIED — GLM 401.)
    """
    try:
        return await _glm_patch(f"topics/{topic_id}", updates)
    except Exception as e:
        return {"error": str(e)}


async def glm_get_trial_balance_columns(topic_id: str) -> dict:
    """Get column definitions for a GLM Trial Balance."""
    try:
        return await _glm_get(f"topics/{topic_id}/columns")
    except Exception as e:
        return {"error": str(e)}


async def glm_get_trial_balance_records(topic_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get records from a GLM Trial Balance."""
    try:
        return await _glm_get(f"topics/{topic_id}/records", {"offset": offset, "limit": limit})
    except Exception as e:
        return {"error": str(e)}


async def glm_get_unavailable_values(topic_id: str) -> dict:
    """Get unmapped/unavailable values in a GLM Trial Balance."""
    try:
        return await _glm_get(f"topics/{topic_id}/records/unavailable-values")
    except Exception as e:
        return {"error": str(e)}


async def glm_reprocess_trial_balance(topic_id: str, record_ids: list = None) -> dict:
    """Reprocess records in a GLM Trial Balance. REQUIRES confirmation.

    record_ids: list of record numbers; collapsed into the comma/range string the
    API expects (e.g. [4, 6, 24, 25, 26, 27] -> "4,6,24-27"). Omit to reprocess all.

    (fixed 2026-08-06: sent {"recordIds": [4, 6, 24]}. ReprocessRequestDTO defines
    a single field `records` holding a comma-separated range STRING, e.g.
    "4,6,24,25-30". The old key was ignored, so a targeted reprocess silently
    became a full reprocess. UNVERIFIED — GLM 401.)
    """
    try:
        body: dict = {}
        if record_ids:
            # Collapse consecutive runs into "start-end" as the API's example shows.
            try:
                nums = sorted({int(r) for r in record_ids})
            except (TypeError, ValueError):
                # Non-numeric ids — pass through verbatim.
                body["records"] = ",".join(str(r) for r in record_ids)
                return await _glm_post(f"topics/{topic_id}/reprocess", body)

            parts: list[str] = []
            start = prev = nums[0]
            for n in nums[1:] + [None]:
                if n is not None and n == prev + 1:
                    prev = n
                    continue
                if start == prev:
                    parts.append(str(start))
                elif prev == start + 1:
                    parts.extend([str(start), str(prev)])
                else:
                    parts.append(f"{start}-{prev}")
                if n is not None:
                    start = prev = n
            body["records"] = ",".join(parts)
        return await _glm_post(f"topics/{topic_id}/reprocess", body)
    except Exception as e:
        return {"error": str(e)}


async def glm_list_download_tasks(topic_id: str) -> dict:
    """List download tasks for a GLM Trial Balance."""
    try:
        return await _glm_get(f"topics/{topic_id}/tasks/download")
    except Exception as e:
        return {"error": str(e)}


VALID_RECORD_STATUSES = ["READY", "UNAVAILABLE", "INVALID", "IGNORED"]


async def glm_create_download_task(topic_id: str, statuses: list = None,
                                   format: str = "") -> dict:
    """Create a download task for a GLM Trial Balance. REQUIRES confirmation.

    statuses: which record statuses to include; defaults to all of
    READY / UNAVAILABLE / INVALID / IGNORED.

    (fixed 2026-08-06: sent {"format": "csv"}. DownloadRequestDTO has no `format`
    field — it takes {"query": {"in": ["status", [...]]}}, a status filter. The
    old body was ignored. `format` is retained as an accepted-but-ignored arg for
    signature compatibility. UNVERIFIED — GLM 401.)
    """
    try:
        wanted = [s for s in (statuses or VALID_RECORD_STATUSES)
                  if s in VALID_RECORD_STATUSES] or VALID_RECORD_STATUSES
        body = {"query": {"in": ["status", wanted]}}
        return await _glm_post(f"topics/{topic_id}/tasks/download", body)
    except Exception as e:
        return {"error": str(e)}


async def glm_get_download_task(topic_id: str, task_id: str) -> dict:
    """Get the status of a GLM Trial Balance download task."""
    try:
        return await _glm_get(f"topics/{topic_id}/tasks/download/{task_id}")
    except Exception as e:
        return {"error": str(e)}


# ── MASTER TRIAL BALANCE (Collections) ───────────────────────────────────────

async def glm_list_master_tbs(offset: int = 0, limit: int = 20) -> dict:
    """List all GLM Master Trial Balances."""
    try:
        return await _glm_get("collections", {"offset": offset, "limit": limit})
    except Exception as e:
        return {"error": str(e)}


async def glm_create_master_tb(name: str, blueprint_id: str, description: str = "",
                               year: int = 0, period: int = 0,
                               blueprint_version: int = 1,
                               blueprint_type_id: int = 0) -> dict:
    """Create a new GLM Master Trial Balance (collection). REQUIRES confirmation.

    (fixed 2026-08-06: sent a flat {"name","blueprintId","description"}.
    CreateCollectionRequest is {"name", "year", "period", "blueprint": {...}} —
    the blueprint reference is nested and there is no flat blueprintId. The
    identical fix on the sibling DataHub collections endpoint was verified live:
    OLD body -> 400 "Invalid field in the request payload ... blueprintId";
    NEW nested body passed validation. UNVERIFIED on GLM itself — 401.)
    """
    try:
        blueprint: dict = {"id": blueprint_id, "version": blueprint_version}
        if blueprint_type_id:
            blueprint["type_id"] = blueprint_type_id
        body: dict = {"name": name, "blueprint": blueprint}
        if year:
            body["year"] = int(year)
        if period:
            body["period"] = int(period)
        if description:
            body["description"] = description
        return await _glm_post("collections", body)
    except Exception as e:
        return {"error": str(e)}


async def glm_get_master_tb(collection_id: str) -> dict:
    """Get details of a specific GLM Master Trial Balance."""
    try:
        return await _glm_get(f"collections/{collection_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_update_master_tb(collection_id: str, updates: dict) -> dict:
    """Update a GLM Master Trial Balance. REQUIRES confirmation."""
    try:
        return await _glm_patch(f"collections/{collection_id}", updates)
    except Exception as e:
        return {"error": str(e)}


async def glm_get_master_tb_columns(collection_id: str) -> dict:
    """Get column definitions for a GLM Master Trial Balance."""
    try:
        return await _glm_get(f"collections/{collection_id}/columns")
    except Exception as e:
        return {"error": str(e)}


async def glm_get_master_tb_records(collection_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get records from a GLM Master Trial Balance."""
    try:
        return await _glm_get(f"collections/{collection_id}/records", {"offset": offset, "limit": limit})
    except Exception as e:
        return {"error": str(e)}


async def glm_publish_master_tb(collection_id: str) -> dict:
    """Publish a GLM Master Trial Balance. REQUIRES confirmation."""
    try:
        return await _glm_post(f"collections/{collection_id}/publish", {})
    except Exception as e:
        return {"error": str(e)}


async def glm_unpublish_master_tb(collection_id: str) -> dict:
    """Unpublish a GLM Master Trial Balance. REQUIRES confirmation."""
    try:
        return await _glm_post(f"collections/{collection_id}/unpublish", {})
    except Exception as e:
        return {"error": str(e)}


async def glm_list_master_tb_versions(collection_id: str) -> dict:
    """List all versions of a GLM Master Trial Balance."""
    try:
        return await _glm_get(f"collections/{collection_id}/versions")
    except Exception as e:
        return {"error": str(e)}


async def glm_delete_latest_version(collection_id: str) -> dict:
    """Delete the latest version of a GLM Master Trial Balance. REQUIRES confirmation."""
    try:
        return await _glm_delete(f"collections/{collection_id}/versions/latest")
    except Exception as e:
        return {"error": str(e)}


async def glm_get_version(collection_id: str, version_number: str) -> dict:
    """Get a specific version of a GLM Master Trial Balance.

    (fixed 2026-08-06: GET /collections/{id}/versions/{versionNumber} is not a
    defined route — that path supports only PATCH and DELETE. Rather than issue a
    request that can only 404/405, this now filters the documented
    GET /collections/{id}/versions list, which is the supported way to read a
    single version's metadata. UNVERIFIED — GLM 401.)
    """
    try:
        listing = await _glm_get(f"collections/{collection_id}/versions")
        if not isinstance(listing, dict) or "error" in listing:
            return listing
        items = listing.get("items") or listing.get("versions") or listing.get("data") or []
        if not isinstance(items, list):
            return listing
        want = str(version_number)
        for v in items:
            if not isinstance(v, dict):
                continue
            for key in ("version", "version_number", "versionNumber", "number", "id"):
                if str(v.get(key, "")) == want:
                    return v
        return {
            "error": "version_not_found",
            "message": f"Version {version_number} not found on collection {collection_id}.",
            "available_versions": [
                v.get("version", v.get("version_number", v.get("id")))
                for v in items if isinstance(v, dict)
            ],
        }
    except Exception as e:
        return {"error": str(e)}


async def glm_update_version_description(collection_id: str, version_number: str, description: str) -> dict:
    """Update the description of a GLM Master TB version. REQUIRES confirmation.

    (fixed 2026-08-06: sent {"description": ...}.
    CollectionVersionDescriptionPatchRequestDTO names the field
    `version_description`, so the old key was ignored and the description never
    changed. UNVERIFIED — GLM 401.)
    """
    try:
        return await _glm_patch(
            f"collections/{collection_id}/versions/{version_number}",
            {"version_description": description},
        )
    except Exception as e:
        return {"error": str(e)}


async def glm_get_version_records(collection_id: str, version_number: str, offset: int = 0) -> dict:
    """Get records from a specific version of a GLM Master Trial Balance."""
    try:
        return await _glm_get(
            f"collections/{collection_id}/versions/{version_number}/records",
            {"offset": offset},
        )
    except Exception as e:
        return {"error": str(e)}


async def glm_get_version_recordsets(collection_id: str, version_number: str) -> dict:
    """Get recordsets (linked trial balances) for a specific version of a Master TB."""
    try:
        return await _glm_get(f"collections/{collection_id}/versions/{version_number}/recordsets")
    except Exception as e:
        return {"error": str(e)}


async def glm_get_version_columns(collection_id: str, version_number: str) -> dict:
    """Get column definitions for a specific version of a GLM Master Trial Balance."""
    try:
        return await _glm_get(f"collections/{collection_id}/versions/{version_number}/columns")
    except Exception as e:
        return {"error": str(e)}


async def glm_update_version_columns(collection_id: str, version_number: str, column_order: list) -> dict:
    """Update column order for a specific version of a GLM Master TB. REQUIRES confirmation.

    column_order: either an ordered list of column names
    (["account_code", "amount"]) or ready-made [{"name":..., "sort_order":...}] items.

    (fixed 2026-08-06: sent {"columnOrder": [...]}. UpdateCollectionColumnRequest
    wants {"items": [{"name": ..., "sort_order": ...}]} — both the wrapper key and
    the element shape were wrong, so the request changed nothing. Bare name lists
    are converted to 1-based sort_order entries here. UNVERIFIED — GLM 401.)
    """
    try:
        items: list = []
        for i, col in enumerate(column_order or [], start=1):
            if isinstance(col, dict):
                name = col.get("name")
                if not name:
                    continue
                items.append({"name": name, "sort_order": int(col.get("sort_order", i))})
            else:
                items.append({"name": str(col), "sort_order": i})
        return await _glm_patch(
            f"collections/{collection_id}/versions/{version_number}/columns",
            {"items": items},
        )
    except Exception as e:
        return {"error": str(e)}


async def glm_get_version_associations(collection_id: str, version_number: str) -> dict:
    """Get product associations for a GLM Master TB version (OCT/OSR links)."""
    try:
        return await _glm_get(f"collections/{collection_id}/versions/{version_number}/associations")
    except Exception as e:
        return {"error": str(e)}


async def glm_create_version_association(collection_id: str, version_number: str, product: str, external_id: str) -> dict:
    """
    Create a product association for a GLM Master TB version.
    Links the GLM Master Trial Balance to an OCT dataset or OSR entity.
    product e.g. 'OCT', 'OSR'; external_id is the dataset/entity ID in that product.
    REQUIRES confirmation.
    """
    try:
        return await _glm_post(
            f"collections/{collection_id}/versions/{version_number}/associations",
            {"product": product, "externalId": external_id},
        )
    except Exception as e:
        return {"error": str(e)}


async def glm_delete_version_association(collection_id: str, version_number: str, external_id: str) -> dict:
    """Remove a product association from a GLM Master TB version. REQUIRES confirmation."""
    try:
        return await _glm_delete(
            f"collections/{collection_id}/versions/{version_number}/associations/{external_id}"
        )
    except Exception as e:
        return {"error": str(e)}


async def glm_download_version(collection_id: str, version_number: str) -> dict:
    """Get a download link for a specific GLM Master TB version."""
    try:
        return await _glm_get(f"collections/{collection_id}/versions/{version_number}/download")
    except Exception as e:
        return {"error": str(e)}


async def glm_download_version_filtered(collection_id: str, version_number: str, columns: list = None) -> dict:
    """Download a GLM Master TB version with optional column filter. REQUIRES confirmation."""
    try:
        body: dict = {}
        if columns:
            body["columns"] = columns
        return await _glm_post(f"collections/{collection_id}/versions/{version_number}/download", body)
    except Exception as e:
        return {"error": str(e)}


async def glm_get_recordsets(collection_id: str) -> dict:
    """List recordsets (Trial Balance links) for a GLM Master Trial Balance."""
    try:
        return await _glm_get(f"collections/{collection_id}/recordsets")
    except Exception as e:
        return {"error": str(e)}


async def glm_add_recordset(collection_id: str, topic_id: str, name: str = "") -> dict:
    """Add a processed Trial Balance as a recordset to a Master TB. REQUIRES confirmation.

    (fixed 2026-08-06: sent {"topicId": ...}. RecordsetRequest requires BOTH
    `topic_id` (snake_case) and `name`, so the old call would 400 on two counts.
    The proven-working sibling call in hartwell_dh_v3.py uses exactly
    {"topic_id": str(topic_id), "name": "..."}. UNVERIFIED on GLM itself — 401.)
    """
    try:
        body = {"topic_id": str(topic_id), "name": name or f"Recordset {topic_id}"}
        return await _glm_post(f"collections/{collection_id}/recordsets", body)
    except Exception as e:
        return {"error": str(e)}


async def glm_update_recordset(collection_id: str, recordset_id: str, name: str) -> dict:
    """Update a recordset name within a GLM Master TB. REQUIRES confirmation."""
    try:
        return await _glm_patch(f"collections/{collection_id}/recordsets/{recordset_id}", {"name": name})
    except Exception as e:
        return {"error": str(e)}


async def glm_remove_recordset(collection_id: str, recordset_id: str) -> dict:
    """Remove a recordset from a GLM Master Trial Balance. REQUIRES confirmation."""
    try:
        return await _glm_delete(f"collections/{collection_id}/recordsets/{recordset_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_list_all_versions() -> dict:
    """List all Master TB versions across all GLM collections."""
    try:
        return await _glm_get("collections/collection-versions")
    except Exception as e:
        return {"error": str(e)}


# ── JOB SERVICE ───────────────────────────────────────────────────────────────

async def glm_list_jobs(offset: int = 0, limit: int = 20) -> dict:
    """List all GLM processing jobs."""
    try:
        return await _glm_get("jobs", {"offset": offset, "limit": limit})
    except Exception as e:
        return {"error": str(e)}


async def glm_create_job(template_id: str, ingestion_id: str, name: str = "",
                         year: int = 0, period: int = 0, status: str = "STARTED",
                         params: dict = None) -> dict:
    """Create a new GLM processing job (stages and processes a trial balance). REQUIRES confirmation.

    (fixed 2026-08-06: sent camelCase {"templateId","ingestionId","params"}.
    CreateOrUpdateJobRequest uses snake_case and also takes name/status/year/period.
    The identical fix on the sibling DataHub jobs endpoint was verified live:
    OLD body -> 400 "Name can't be empty."; NEW body passed validation.
    UNVERIFIED on GLM itself — 401.)
    """
    try:
        body: dict = {
            "name":        name or f"Job {template_id}",
            "status":      status,
            "template_id": str(template_id),
            "ingest_id":   str(ingestion_id),
        }
        if year:
            body["year"] = int(year)
        if period:
            body["period"] = int(period)
        if params:
            body.update(params)
        return await _glm_post("jobs", body)
    except Exception as e:
        return {"error": str(e)}


async def glm_get_job(job_id: str) -> dict:
    """Get the status and details of a GLM processing job."""
    try:
        return await _glm_get(f"jobs/{job_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_update_job(job_id: str, updates: dict) -> dict:
    """NOT SUPPORTED — the GLM API provides no way to update a job.

    (fixed 2026-08-06: previously issued PATCH /jobs/{id}. /jobs/{id} defines only
    GET — there is no PATCH or PUT route — so this could only ever 404/405. Jobs
    are immutable once created: create a new one with glm_create_job instead.
    Returns a structured error rather than firing a request that cannot succeed.)
    """
    return {
        "error": "unsupported_operation",
        "message": ("The GLM API does not support updating a job. GET /jobs/{id} is the "
                    "only operation on an existing job. Create a new job with "
                    "glm_create_job instead."),
        "job_id": job_id,
    }


# ── QUERY SERVICE ─────────────────────────────────────────────────────────────

async def glm_query_list_collections(offset: int = 0, limit: int = 20) -> dict:
    """List all published GLM Master Trial Balances available for querying."""
    try:
        return await _glm_get("query/collections", {"offset": offset, "limit": limit})
    except Exception as e:
        return {"error": str(e)}


async def glm_query_filter_collections(filters: dict) -> dict:
    """Search published GLM collections using filters."""
    try:
        return await _glm_post("query/collections", filters)
    except Exception as e:
        return {"error": str(e)}


async def glm_query_get_collection(collection_id: str) -> dict:
    """Get a published GLM Master TB collection via the query service."""
    try:
        return await _glm_get(f"query/collections/{collection_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_query_get_results(collection_id: str, version: str = "latest") -> dict:
    """Get aggregated results from a published GLM Master TB."""
    try:
        if version == "latest":
            path = f"query/collections/{collection_id}/results"
        else:
            path = f"query/collections/{collection_id}/versions/{version}/results"
        return await _glm_get(path)
    except Exception as e:
        return {"error": str(e)}


async def glm_query_get_records(collection_id: str, version: str = "latest",
                                offset: int = 0, limit: int = 0,
                                fetch_all: bool = True, max_records: int = 20000,
                                filter: str = "") -> dict:
    """Get records from a published GLM Master TB.

    By default pages through the whole result set (fetch_all=True). Set
    fetch_all=False for a single page, or pass an explicit `limit`.

    (fixed 2026-08-06: sent only {"offset": ...} and never a limit, so the server
    applied its documented default of limit=200 and silently returned just the
    first 200 rows with no indication of truncation. A trial balance is routinely
    larger than that, so glm_push_tb_to_oct / glm_push_tb_to_osr would have
    imported a silently truncated TB — numerically wrong, not obviously broken.
    Now pages until exhausted and reports truncation explicitly.)
    """
    try:
        if version == "latest":
            path = f"query/collections/{collection_id}/records"
        else:
            path = f"query/collections/{collection_id}/versions/{version}/records"

        page_size = limit or 200          # 200 is the server-side default/behaviour
        params: dict = {"offset": offset, "limit": page_size}
        if filter:
            params["filter"] = filter

        first = await _glm_get(path, params)
        if not isinstance(first, dict) or "error" in first:
            return first
        if not fetch_all or limit:
            return first

        items = first.get("items") or first.get("records") or first.get("data") or []
        if not isinstance(items, list):
            return first

        all_items = list(items)
        cur = offset + len(items)
        truncated = False
        while len(items) == page_size:
            if len(all_items) >= max_records:
                truncated = True
                break
            nxt = await _glm_get(path, {**params, "offset": cur})
            if not isinstance(nxt, dict) or "error" in nxt:
                break
            items = nxt.get("items") or nxt.get("records") or nxt.get("data") or []
            if not isinstance(items, list) or not items:
                break
            all_items.extend(items)
            cur += len(items)

        result = dict(first)
        result["items"] = all_items
        result["record_count"] = len(all_items)
        result["pages_fetched"] = (len(all_items) + page_size - 1) // page_size
        if truncated:
            result["truncated"] = True
            result["truncated_at"] = max_records
        return result
    except Exception as e:
        return {"error": str(e)}


async def glm_query_download_results(collection_id: str, version: str) -> dict:
    """Get a download URL for GLM query results."""
    try:
        return await _glm_get(f"query/collections/{collection_id}/versions/{version}/results/download")
    except Exception as e:
        return {"error": str(e)}


async def glm_query_get_custom_view_results(collection_id: str, version: str, custom_view_id: str) -> dict:
    """Get results for a custom view on a published GLM Master TB."""
    try:
        return await _glm_get(
            f"query/collections/{collection_id}/versions/{version}/custom-views/{custom_view_id}/results"
        )
    except Exception as e:
        return {"error": str(e)}


async def glm_query_download_custom_view(collection_id: str, version: str, custom_view_id: str) -> dict:
    """Get a download URL for a GLM custom view result set."""
    try:
        return await _glm_get(
            f"query/collections/{collection_id}/versions/{version}/custom-views/{custom_view_id}/results/download"
        )
    except Exception as e:
        return {"error": str(e)}


async def glm_query_odata_collections() -> dict:
    """Get GLM OData service document for Power BI integration."""
    try:
        return await _glm_get("query/odata/collectionservice")
    except Exception as e:
        return {"error": str(e)}


async def glm_query_odata_collection(collection_name: str) -> dict:
    """Get OData for a specific GLM collection (Power BI integration)."""
    try:
        return await _glm_get(f"query/odata/collectionservice/{collection_name}")
    except Exception as e:
        return {"error": str(e)}


# ── QUERY COMPARISONS ─────────────────────────────────────────────────────────

async def glm_list_comparisons() -> dict:
    """List all GLM Trial Balance comparisons."""
    try:
        return await _glm_get("query/v2/comparisons")
    except Exception as e:
        return {"error": str(e)}


def _glm_dataset_dto(collection_id: str, version: str, name: str,
                     source: str = "collection",
                     index_columns: list = None, compare_columns: list = None,
                     context_columns: list = None) -> dict:
    """Build a DatasetDTO for a comparison. `key` is "<collectionId>/<version>"."""
    dto: dict = {
        "key":    f"{collection_id}/{version}" if version else str(collection_id),
        "name":   name,
        "source": source,
    }
    if index_columns is not None:
        dto["index_columns"] = index_columns
    if compare_columns is not None:
        dto["compare_columns"] = compare_columns
    if context_columns is not None:
        dto["context_columns"] = context_columns
    return dto


async def glm_create_comparison(
    name: str,
    collection_id_1: str,
    collection_id_2: str,
    version_1: str = "",
    version_2: str = "",
    index_columns: list = None,
    compare_columns: list = None,
    context_columns: list = None,
    status: str = "PENDING",
) -> dict:
    """Create a comparison between two GLM Master Trial Balances. REQUIRES confirmation.

    index_columns / compare_columns / context_columns are column-position lists
    (e.g. [0, 1]) applied to both sides: index = the join key, compare = the
    figures to diff, context = extra columns carried through.

    (fixed 2026-08-06: sent a flat {"name","collectionId1","collectionId2",
    "version1","version2"}. CreateComparisonsRequest requires `selected`,
    `compared` and `status`, where selected/compared are DatasetDTOs requiring
    key/name/source — the key being "<collectionId>/<version>". None of the old
    field names exist in the schema, so every call 400'd on three missing required
    fields. UNVERIFIED — GLM 401.)
    """
    try:
        selected = _glm_dataset_dto(collection_id_1, version_1, f"{name} (selected)",
                                    index_columns=index_columns,
                                    compare_columns=compare_columns,
                                    context_columns=context_columns)
        compared = _glm_dataset_dto(collection_id_2, version_2, f"{name} (compared)",
                                    index_columns=index_columns,
                                    compare_columns=compare_columns,
                                    context_columns=context_columns)
        body = {"status": status, "selected": selected, "compared": compared}
        return await _glm_post("query/v2/comparisons", body)
    except Exception as e:
        return {"error": str(e)}


async def glm_get_comparison(comparison_id: str) -> dict:
    """Get details of a GLM comparison."""
    try:
        return await _glm_get(f"query/v2/comparisons/{comparison_id}")
    except Exception as e:
        return {"error": str(e)}


async def glm_get_comparison_results(comparison_id: str) -> dict:
    """Get results of a GLM comparison."""
    try:
        return await _glm_get(f"query/v2/comparisons/{comparison_id}/results")
    except Exception as e:
        return {"error": str(e)}


async def glm_download_comparison(comparison_id: str) -> dict:
    """Get a download URL for a GLM comparison result set."""
    try:
        return await _glm_get(f"query/v2/comparisons/{comparison_id}/download")
    except Exception as e:
        return {"error": str(e)}


# ── INTEGRATION: GLM → OCT / OSR ─────────────────────────────────────────────

def _flatten_glm_record(rec: dict) -> dict:
    """
    Normalise one Query Service record to a flat {column_name: value} dict.

    The GLM OpenAPI spec models query records as QueryServiceRecordDTO /
    CollectionRecordDTO:
        {"entries": [{"key": "account_code", "value": "100800"}, ...]}
    but the equivalent deployed DataHub query service
    (GET /data-hub/v1/query/collections/{id}/records) returns FLAT records on
    this tenant, e.g.
        {"onesource_entity_code": "UK002", "onesource_account_code": "751001", ...}

    (fixed 2026-08-06: the callers below did flat lookups only — rec.get("accountCode")
    etc. — which return None for every field if the nested form is what comes back,
    making glm_push_tb_to_oct/_osr always return "transform_failed" and
    glm_compare_two_periods silently collapse every row onto a single ""-keyed
    entry and emit one fabricated comparison row. This normaliser accepts BOTH
    shapes so the callers are correct either way.

    UNVERIFIED against GLM itself: GLM returns 401 on this tenant (no API
    subscription), so which shape the deployed GLM emits could not be confirmed.
    Handling both is deliberate — the spec says nested, the sibling deployed
    service says flat, and this codebase has already been bitten once by trusting
    a published ONESOURCE spec over deployed behaviour.)
    """
    if not isinstance(rec, dict):
        return {}
    entries = rec.get("entries")
    if isinstance(entries, list):
        flat: dict = {}
        for e in entries:
            if isinstance(e, dict) and e.get("key") is not None:
                flat[str(e["key"])] = e.get("value")
        # Keep any sibling top-level scalars too (id, row number, ...).
        for k, v in rec.items():
            if k != "entries" and k not in flat:
                flat[k] = v
        return flat
    return rec


def _glm_records_from(resp: dict) -> list[dict]:
    """Pull the record list out of a Query Service response and flatten each row."""
    raw = resp.get("items") or resp.get("records") or resp.get("data") or []
    if not isinstance(raw, list):
        return []
    return [_flatten_glm_record(r) for r in raw]


def _glm_field(rec: dict, *names: str) -> str:
    """
    Case/format-tolerant field lookup across a flattened GLM record.
    Matches exact key first, then a normalised (lowercase, no _ or -) comparison,
    so 'accountCode', 'account_code' and 'onesource_account_code' all resolve.
    """
    for n in names:
        if rec.get(n) not in (None, ""):
            return str(rec[n])
    norm = {str(k).lower().replace("_", "").replace("-", ""): v for k, v in rec.items()}
    for n in names:
        key = n.lower().replace("_", "").replace("-", "")
        if norm.get(key) not in (None, ""):
            return str(norm[key])
        # Allow a suffix match, e.g. onesource_account_code for account_code.
        for k, v in norm.items():
            if k.endswith(key) and v not in (None, ""):
                return str(v)
    return ""


def _glm_amount(rec: dict, *names: str) -> float:
    """Tolerant numeric lookup — strips thousands separators and currency symbols."""
    raw = _glm_field(rec, *names)
    if not raw:
        return 0.0
    cleaned = raw.replace(",", "").replace("£", "").replace("$", "").replace("€", "").strip()
    if cleaned.startswith("(") and cleaned.endswith(")"):   # (123) = negative
        cleaned = "-" + cleaned[1:-1]
    try:
        return float(cleaned)
    except ValueError:
        return 0.0

async def glm_push_tb_to_oct(
    collection_id: str,
    version: str,
    dataset_id: str,
    import_name: str = "",
) -> dict:
    """
    KEY INTEGRATION: Extract TB data from a published GLM Master Trial Balance
    and import it directly into an OCT dataset as a Trial Balance journal.
    Josh bridges GLM and OCT without any platform-level integration needed.
    REQUIRES confirmation.
    """
    try:
        from tools.onesource import oct_post_import

        # Step 1: pull records from GLM
        records_resp = await glm_query_get_records(collection_id, version)
        if "error" in records_resp:
            return records_resp

        records = _glm_records_from(records_resp)
        if not records:
            return {
                "error": "no_records",
                "message": "No records found in the GLM Master Trial Balance for the specified version.",
            }

        # Step 2: transform GLM records to OCT trial balance import format.
        # (fixed 2026-08-06: records are now flattened via _glm_records_from so
        # the nested {"entries":[{"key","value"}]} form the spec documents is
        # handled, and field lookup is format-tolerant.)
        line_items = []
        for rec in records:
            description = _glm_field(
                rec, "description", "accountName", "account_description",
                "onesource_description", "name",
            ) or _glm_field(rec, "accountCode", "account_code", "onesource_account_code")
            amount = _glm_amount(
                rec, "amount", "balance", "ending_balance", "endingBalance", "value",
            )
            if description:
                line_items.append({"Description": str(description), "Amount": amount})

        if not line_items:
            return {
                "error": "transform_failed",
                "message": "Could not extract line items from GLM records. Check the GLM collection has data.",
                "raw_sample": records[:3] if records else [],
            }

        name = import_name or f"GLM TB — collection {collection_id} v{version}"

        # Step 3: post to OCT
        result = await oct_post_import(
            dataset_id=dataset_id,
            import_type="252e880b-cef4-57af-8a96-34788f2881f0",  # Trial Balance UUID
            import_name=name,
            line_items=line_items,
        )
        return {
            "glm_source": {"collection_id": collection_id, "version": version, "record_count": len(line_items)},
            "oct_import": result,
        }
    except Exception as e:
        return {"error": str(e)}


async def glm_push_tb_to_osr(
    collection_id: str,
    version: str,
    entity_id: str,
    period_id: str,
    classification: str = "Original Trial Balance",
) -> dict:
    """
    KEY INTEGRATION: Extract TB data from a published GLM Master Trial Balance
    and create a journal in OSR Statutory Reporting.
    Josh acts as the integration layer between GLM and OSR.
    REQUIRES confirmation.
    """
    try:
        from tools.onesource import sr_create_journal

        # Step 1: pull records from GLM
        records_resp = await glm_query_get_records(collection_id, version)
        if "error" in records_resp:
            return records_resp

        records = _glm_records_from(records_resp)
        if not records:
            return {
                "error": "no_records",
                "message": "No records found in the GLM Master Trial Balance for the specified version.",
            }

        # Step 2: transform to OSR journal entry format: [{code, amount}]
        # (fixed 2026-08-06: see _flatten_glm_record — flat-only lookups returned
        # None for every field if the API emits the spec's nested entries[] form,
        # which made this function always return "transform_failed".)
        entries = []
        for rec in records:
            code = _glm_field(
                rec, "accountCode", "account_code", "onesource_account_code",
                "account_number", "code",
            )
            amount = _glm_amount(
                rec, "amount", "balance", "ending_balance", "endingBalance", "value",
            )
            if code:
                entries.append({"code": code, "amount": amount})

        if not entries:
            return {
                "error": "transform_failed",
                "message": "Could not extract account codes from GLM records. OSR journals require account codes.",
                "raw_sample": records[:3] if records else [],
            }

        # Step 3: create OSR journal
        result = await sr_create_journal(
            entity_id=entity_id,
            period_id=period_id,
            classification=classification,
            entries=entries,
        )
        return {
            "glm_source": {"collection_id": collection_id, "version": version, "entry_count": len(entries)},
            "osr_journal": result,
        }
    except Exception as e:
        return {"error": str(e)}


async def glm_compare_two_periods(
    collection_id: str,
    version_1: str,
    version_2: str,
) -> dict:
    """
    Compare two versions of a GLM Master Trial Balance to identify movements between periods.
    Useful for period-end variance analysis before pushing to OCT/OSR.
    """
    try:
        r1 = await glm_query_get_records(collection_id, version_1)
        r2 = await glm_query_get_records(collection_id, version_2)

        if "error" in r1:
            return {"error": f"Could not retrieve version {version_1}: {r1['error']}"}
        if "error" in r2:
            return {"error": f"Could not retrieve version {version_2}: {r2['error']}"}

        # (fixed 2026-08-06: keys/amounts are now read via the tolerant helpers on
        # flattened records. Previously every flat lookup missed, so _key returned
        # "" for every row; the dict comprehensions below then collapsed the whole
        # trial balance onto a single ""-keyed entry and the function emitted one
        # fabricated comparison row with plausible-looking but meaningless numbers.
        # Rows that still yield no key are now dropped rather than merged.)
        def _key(rec: dict) -> str:
            return _glm_field(
                rec, "accountCode", "account_code", "onesource_account_code",
                "account_number", "code", "description", "name",
            )

        def _amt(rec: dict) -> float:
            return _glm_amount(
                rec, "amount", "balance", "ending_balance", "endingBalance", "value",
            )

        records_1 = _glm_records_from(r1)
        records_2 = _glm_records_from(r2)

        map_1 = {k: _amt(r) for r in records_1 if (k := _key(r))}
        map_2 = {k: _amt(r) for r in records_2 if (k := _key(r))}

        if not map_1 and not map_2:
            return {
                "error": "transform_failed",
                "message": ("Could not extract account keys from either GLM version. "
                            "Check the collection has published records."),
                "raw_sample": (records_1 or records_2)[:3],
            }

        all_keys = sorted(set(list(map_1.keys()) + list(map_2.keys())))

        comparison = []
        for k in all_keys:
            v1_amt = map_1.get(k, 0.0)
            v2_amt = map_2.get(k, 0.0)
            movement = v2_amt - v1_amt
            pct = round((movement / v1_amt * 100), 1) if v1_amt != 0 else None
            comparison.append({
                "account": k,
                f"version_{version_1}": v1_amt,
                f"version_{version_2}": v2_amt,
                "movement": movement,
                "movement_pct": pct,
            })

        return {
            "collection_id": collection_id,
            "version_1": version_1,
            "version_2": version_2,
            "record_count": len(comparison),
            "comparison": comparison,
        }
    except Exception as e:
        return {"error": str(e)}


# ── Tool definitions ──────────────────────────────────────────────────────────

TOOLS = [
    # ── Blueprints (Data Fields) ──────────────────────────────────────────────
    {
        "name": "glm_list_blueprints",
        "description": "List GLM data field blueprints.",
        "input_schema": {
            "type": "object",
            "properties": {
                "filter": {"type": "string"},
                "sort": {"type": "string"},
                "offset": {"type": "integer"},
                "limit": {"type": "integer"},
            },
            "required": [],
        },
    },
    {
        "name": "glm_create_blueprint",
        "description": "NOT SUPPORTED by the GLM API — blueprints are read-only reference data created in the ONESOURCE UI. Returns an explanatory error. Use glm_list_blueprints to read them.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "blueprint_type_id": {"type": "string"},
                "columns": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["name", "blueprint_type_id"],
        },
    },
    {
        "name": "glm_get_blueprint",
        "description": "Get a specific GLM blueprint by ID.",
        "input_schema": {"type": "object", "properties": {"blueprint_id": {"type": "string"}}, "required": ["blueprint_id"]},
    },
    {
        "name": "glm_update_blueprint_name",
        "description": "NOT SUPPORTED by the GLM API — blueprints are read-only reference data. Returns an explanatory error.",
        "input_schema": {
            "type": "object",
            "properties": {"blueprint_id": {"type": "string"}, "name": {"type": "string"}},
            "required": ["blueprint_id", "name"],
        },
    },
    {
        "name": "glm_update_blueprint_column",
        "description": "NOT SUPPORTED by the GLM API — no such endpoint exists. Returns an explanatory error.",
        "input_schema": {
            "type": "object",
            "properties": {
                "blueprint_id": {"type": "string"},
                "column_name": {"type": "string"},
                "new_name": {"type": "string"},
            },
            "required": ["blueprint_id", "column_name", "new_name"],
        },
    },
    {
        "name": "glm_list_blueprint_custom_views",
        "description": "List custom views for a GLM blueprint.",
        "input_schema": {"type": "object", "properties": {"blueprint_id": {"type": "string"}}, "required": ["blueprint_id"]},
    },
    {
        "name": "glm_create_blueprint_custom_view",
        "description": "Create a grouped/aggregated custom view on a GLM blueprint. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "blueprint_id": {"type": "string"},
                "name": {"type": "string"},
                "group_by": {
                    "type": "array",
                    "description": "[{\"source_column\": \"onesource_account_code\"}, ...]",
                    "items": {"type": "object"},
                },
                "aggregation": {
                    "type": "array",
                    "description": "[{\"source_column\": \"<col>\", \"name\": \"<output>\", \"operator\": \"SUM\"}, ...]",
                    "items": {"type": "object"},
                },
            },
            "required": ["blueprint_id", "name", "group_by", "aggregation"],
        },
    },
    {
        "name": "glm_get_blueprint_custom_view",
        "description": "Get a specific custom view for a GLM blueprint.",
        "input_schema": {
            "type": "object",
            "properties": {"blueprint_id": {"type": "string"}, "custom_view_id": {"type": "string"}},
            "required": ["blueprint_id", "custom_view_id"],
        },
    },
    {
        "name": "glm_list_blueprint_types",
        "description": "List all available GLM blueprint types.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "glm_get_blueprint_type_columns",
        "description": "Get column definitions for a GLM blueprint type.",
        "input_schema": {"type": "object", "properties": {"type_id": {"type": "string"}}, "required": ["type_id"]},
    },
    # ── Templates (Processing Instructions) ──────────────────────────────────
    {
        "name": "glm_list_templates",
        "description": "List all GLM processing instruction templates.",
        "input_schema": {
            "type": "object",
            "properties": {"offset": {"type": "integer"}, "limit": {"type": "integer"}},
            "required": [],
        },
    },
    {
        "name": "glm_create_template",
        "description": "Create a new GLM processing instruction template. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "blueprint_id": {"type": "string"},
                "column_mappings": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["name", "blueprint_id", "column_mappings"],
        },
    },
    {
        "name": "glm_get_template",
        "description": "Get a specific GLM processing instruction template by ID.",
        "input_schema": {"type": "object", "properties": {"template_id": {"type": "string"}}, "required": ["template_id"]},
    },
    {
        "name": "glm_update_template",
        "description": "Update a GLM processing instruction template. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"template_id": {"type": "string"}, "updates": {"type": "object"}},
            "required": ["template_id", "updates"],
        },
    },
    # ── Ingestions ────────────────────────────────────────────────────────────
    {
        "name": "glm_list_ingestions",
        "description": "List all GLM data queue ingestions.",
        "input_schema": {
            "type": "object",
            "properties": {"offset": {"type": "integer"}, "limit": {"type": "integer"}},
            "required": [],
        },
    },
    {
        "name": "glm_get_ingestion",
        "description": "Get details of a specific GLM ingestion.",
        "input_schema": {"type": "object", "properties": {"ingestion_id": {"type": "string"}}, "required": ["ingestion_id"]},
    },
    {
        "name": "glm_delete_ingestion",
        "description": "Delete a GLM ingestion. REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"ingestion_id": {"type": "string"}}, "required": ["ingestion_id"]},
    },
    {
        "name": "glm_update_ingestion",
        "description": "Update a GLM ingestion (year, period, name). REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ingestion_id": {"type": "string"},
                "year": {"type": "string"},
                "period": {"type": "string"},
                "name": {"type": "string"},
            },
            "required": ["ingestion_id"],
        },
    },
    {
        "name": "glm_get_ingestion_records",
        "description": "Get records from a GLM ingestion.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ingestion_id": {"type": "string"},
                "offset": {"type": "integer"},
                "limit": {"type": "integer"},
            },
            "required": ["ingestion_id"],
        },
    },
    {
        "name": "glm_list_files",
        "description": "List all files across GLM ingestions.",
        "input_schema": {
            "type": "object",
            "properties": {"offset": {"type": "integer"}, "limit": {"type": "integer"}},
            "required": [],
        },
    },
    {
        "name": "glm_add_file",
        "description": "Create a GLM ingest file slot (step 1; follow with glm_upload_file). Returns the file id and, after upload, the ingest_id needed by glm_create_job. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "file_name": {"type": "string", "description": "e.g. 'trial-balance.csv'"},
                "delimiter": {"type": "string", "description": "Default ','."},
                "year": {"type": "integer"},
                "period": {"type": "integer"},
            },
            "required": ["file_name"],
        },
    },
    {
        "name": "glm_get_file",
        "description": "Get details of a specific GLM ingest file.",
        "input_schema": {"type": "object", "properties": {"file_id": {"type": "string"}}, "required": ["file_id"]},
    },
    {
        "name": "glm_update_file",
        "description": "Update a GLM ingest file. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"file_id": {"type": "string"}, "updates": {"type": "object"}},
            "required": ["file_id", "updates"],
        },
    },
    {
        "name": "glm_upload_file",
        "description": "Upload a local file to a GLM ingest file slot (multipart upload). REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"file_id": {"type": "string"}, "file_path": {"type": "string"}},
            "required": ["file_id", "file_path"],
        },
    },
    {
        "name": "glm_create_xlsx_preview",
        "description": "Create a preview of an XLSX ingestion, scoped to a worksheet and optional range. Use glm_get_xlsx_worksheets to list worksheets first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ingestion_id": {"type": "string"},
                "worksheet_name": {"type": "string"},
                "worksheet_index": {"type": "integer"},
                "named_range": {"type": "string"},
                "cell_range": {"type": "string", "description": "e.g. 'A10:C100'"},
            },
            "required": ["ingestion_id"],
        },
    },
    {
        "name": "glm_get_xlsx_preview",
        "description": "Get the status/details of a GLM XLSX preview.",
        "input_schema": {"type": "object", "properties": {"preview_id": {"type": "string"}}, "required": ["preview_id"]},
    },
    {
        "name": "glm_get_xlsx_preview_records",
        "description": "Get records from a GLM XLSX ingestion preview.",
        "input_schema": {
            "type": "object",
            "properties": {
                "preview_id": {"type": "string"},
                "offset": {"type": "integer"},
                "limit": {"type": "integer"},
            },
            "required": ["preview_id"],
        },
    },
    {
        "name": "glm_get_delimited_records",
        "description": "Get records from a delimited (CSV/TSV) GLM ingestion.",
        "input_schema": {
            "type": "object",
            "properties": {"ingestion_id": {"type": "string"}, "offset": {"type": "integer"}},
            "required": ["ingestion_id"],
        },
    },
    {
        "name": "glm_get_xlsx_named_ranges",
        "description": "Get named ranges from an XLSX file in a GLM ingestion.",
        "input_schema": {"type": "object", "properties": {"ingestion_id": {"type": "string"}}, "required": ["ingestion_id"]},
    },
    {
        "name": "glm_get_xlsx_worksheets",
        "description": "Get worksheet tabs from an XLSX file in a GLM ingestion.",
        "input_schema": {"type": "object", "properties": {"ingestion_id": {"type": "string"}}, "required": ["ingestion_id"]},
    },
    # ── Trial Balance (Topics) ────────────────────────────────────────────────
    {
        "name": "glm_list_trial_balances",
        "description": "List all processed Trial Balances in GLM.",
        "input_schema": {
            "type": "object",
            "properties": {"offset": {"type": "integer"}, "limit": {"type": "integer"}},
            "required": [],
        },
    },
    {
        "name": "glm_get_trial_balance",
        "description": "Get details of a specific GLM Trial Balance.",
        "input_schema": {"type": "object", "properties": {"topic_id": {"type": "string"}}, "required": ["topic_id"]},
    },
    {
        "name": "glm_update_trial_balance",
        "description": "Update a GLM Trial Balance. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"topic_id": {"type": "string"}, "updates": {"type": "object"}},
            "required": ["topic_id", "updates"],
        },
    },
    {
        "name": "glm_get_trial_balance_columns",
        "description": "Get column definitions for a GLM Trial Balance.",
        "input_schema": {"type": "object", "properties": {"topic_id": {"type": "string"}}, "required": ["topic_id"]},
    },
    {
        "name": "glm_get_trial_balance_records",
        "description": "Get records from a GLM Trial Balance.",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic_id": {"type": "string"},
                "offset": {"type": "integer"},
                "limit": {"type": "integer"},
            },
            "required": ["topic_id"],
        },
    },
    {
        "name": "glm_get_unavailable_values",
        "description": "Get unmapped/unavailable values in a GLM Trial Balance.",
        "input_schema": {"type": "object", "properties": {"topic_id": {"type": "string"}}, "required": ["topic_id"]},
    },
    {
        "name": "glm_reprocess_trial_balance",
        "description": "Reprocess records in a GLM Trial Balance. Omit record_ids to reprocess everything. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic_id": {"type": "string"},
                "record_ids": {
                    "type": "array",
                    "description": "Record numbers to reprocess; consecutive runs are collapsed into ranges automatically.",
                    "items": {"type": "integer"},
                },
            },
            "required": ["topic_id"],
        },
    },
    {
        "name": "glm_list_download_tasks",
        "description": "List download tasks for a GLM Trial Balance.",
        "input_schema": {"type": "object", "properties": {"topic_id": {"type": "string"}}, "required": ["topic_id"]},
    },
    {
        "name": "glm_create_download_task",
        "description": "Create a download task for a GLM Trial Balance, optionally filtered by record status. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic_id": {"type": "string"},
                "statuses": {
                    "type": "array",
                    "description": "Record statuses to include. Defaults to all.",
                    "items": {"type": "string", "enum": ["READY", "UNAVAILABLE", "INVALID", "IGNORED"]},
                },
            },
            "required": ["topic_id"],
        },
    },
    {
        "name": "glm_get_download_task",
        "description": "Get the status of a GLM Trial Balance download task.",
        "input_schema": {
            "type": "object",
            "properties": {"topic_id": {"type": "string"}, "task_id": {"type": "string"}},
            "required": ["topic_id", "task_id"],
        },
    },
    # ── Master Trial Balance (Collections) ────────────────────────────────────
    {
        "name": "glm_list_master_tbs",
        "description": "List all GLM Master Trial Balances.",
        "input_schema": {
            "type": "object",
            "properties": {"offset": {"type": "integer"}, "limit": {"type": "integer"}},
            "required": [],
        },
    },
    {
        "name": "glm_create_master_tb",
        "description": "Create a new GLM Master Trial Balance (collection). REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "blueprint_id": {"type": "string"},
                "blueprint_version": {"type": "integer", "description": "Default 1."},
                "year": {"type": "integer"},
                "period": {"type": "integer"},
                "description": {"type": "string"},
            },
            "required": ["name", "blueprint_id", "year", "period"],
        },
    },
    {
        "name": "glm_get_master_tb",
        "description": "Get details of a specific GLM Master Trial Balance.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]},
    },
    {
        "name": "glm_update_master_tb",
        "description": "Update a GLM Master Trial Balance. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "updates": {"type": "object"}},
            "required": ["collection_id", "updates"],
        },
    },
    {
        "name": "glm_get_master_tb_columns",
        "description": "Get column definitions for a GLM Master Trial Balance.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]},
    },
    {
        "name": "glm_get_master_tb_records",
        "description": "Get records from a GLM Master Trial Balance.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "offset": {"type": "integer"},
                "limit": {"type": "integer"},
            },
            "required": ["collection_id"],
        },
    },
    {
        "name": "glm_publish_master_tb",
        "description": "Publish a GLM Master Trial Balance to make it queryable. REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]},
    },
    {
        "name": "glm_unpublish_master_tb",
        "description": "Unpublish a GLM Master Trial Balance. REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]},
    },
    {
        "name": "glm_list_master_tb_versions",
        "description": "List all versions of a GLM Master Trial Balance.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]},
    },
    {
        "name": "glm_delete_latest_version",
        "description": "Delete the latest version of a GLM Master Trial Balance. REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]},
    },
    {
        "name": "glm_get_version",
        "description": "Get a specific version of a GLM Master Trial Balance.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "version_number": {"type": "string"}},
            "required": ["collection_id", "version_number"],
        },
    },
    {
        "name": "glm_update_version_description",
        "description": "Update the description of a GLM Master TB version. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version_number": {"type": "string"},
                "description": {"type": "string"},
            },
            "required": ["collection_id", "version_number", "description"],
        },
    },
    {
        "name": "glm_get_version_records",
        "description": "Get records from a specific version of a GLM Master Trial Balance.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version_number": {"type": "string"},
                "offset": {"type": "integer"},
            },
            "required": ["collection_id", "version_number"],
        },
    },
    {
        "name": "glm_get_version_recordsets",
        "description": "Get recordsets (linked trial balances) for a specific version of a GLM Master TB.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "version_number": {"type": "string"}},
            "required": ["collection_id", "version_number"],
        },
    },
    {
        "name": "glm_get_version_columns",
        "description": "Get column definitions for a specific version of a GLM Master Trial Balance.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "version_number": {"type": "string"}},
            "required": ["collection_id", "version_number"],
        },
    },
    {
        "name": "glm_update_version_columns",
        "description": "Update column order for a specific GLM Master TB version. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version_number": {"type": "string"},
                "column_order": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["collection_id", "version_number", "column_order"],
        },
    },
    {
        "name": "glm_get_version_associations",
        "description": "Get product associations (OCT/OSR links) for a GLM Master TB version.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "version_number": {"type": "string"}},
            "required": ["collection_id", "version_number"],
        },
    },
    {
        "name": "glm_create_version_association",
        "description": "Link a GLM Master TB version to an OCT dataset or OSR entity. product e.g. 'OCT' or 'OSR'. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version_number": {"type": "string"},
                "product": {"type": "string"},
                "external_id": {"type": "string"},
            },
            "required": ["collection_id", "version_number", "product", "external_id"],
        },
    },
    {
        "name": "glm_delete_version_association",
        "description": "Remove a product association from a GLM Master TB version. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version_number": {"type": "string"},
                "external_id": {"type": "string"},
            },
            "required": ["collection_id", "version_number", "external_id"],
        },
    },
    {
        "name": "glm_download_version",
        "description": "Get a download link for a specific GLM Master TB version.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "version_number": {"type": "string"}},
            "required": ["collection_id", "version_number"],
        },
    },
    {
        "name": "glm_download_version_filtered",
        "description": "Download a GLM Master TB version with optional column filtering. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version_number": {"type": "string"},
                "columns": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["collection_id", "version_number"],
        },
    },
    {
        "name": "glm_get_recordsets",
        "description": "List recordsets (Trial Balance links) for a GLM Master Trial Balance.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]},
    },
    {
        "name": "glm_add_recordset",
        "description": "Add a processed Trial Balance as a recordset to a GLM Master TB. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "topic_id": {"type": "string"},
                "name": {"type": "string", "description": "Recordset display name (required by the API)."},
            },
            "required": ["collection_id", "topic_id", "name"],
        },
    },
    {
        "name": "glm_update_recordset",
        "description": "Rename a recordset within a GLM Master TB. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "recordset_id": {"type": "string"},
                "name": {"type": "string"},
            },
            "required": ["collection_id", "recordset_id", "name"],
        },
    },
    {
        "name": "glm_remove_recordset",
        "description": "Remove a recordset from a GLM Master Trial Balance. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "recordset_id": {"type": "string"}},
            "required": ["collection_id", "recordset_id"],
        },
    },
    {
        "name": "glm_list_all_versions",
        "description": "List all Master TB versions across all GLM collections.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    # ── Jobs ─────────────────────────────────────────────────────────────────
    {
        "name": "glm_list_jobs",
        "description": "List all GLM processing jobs.",
        "input_schema": {
            "type": "object",
            "properties": {"offset": {"type": "integer"}, "limit": {"type": "integer"}},
            "required": [],
        },
    },
    {
        "name": "glm_create_job",
        "description": "Create a new GLM processing job to stage and process a trial balance. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "template_id": {"type": "string"},
                "ingestion_id": {"type": "string", "description": "The ingest_id from the uploaded file's metadata."},
                "name": {"type": "string"},
                "year": {"type": "integer"},
                "period": {"type": "integer"},
                "status": {"type": "string", "description": "Default 'STARTED'."},
                "params": {"type": "object", "description": "Extra top-level body fields."},
            },
            "required": ["template_id", "ingestion_id", "name"],
        },
    },
    {
        "name": "glm_get_job",
        "description": "Get the status and details of a GLM processing job.",
        "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]},
    },
    {
        "name": "glm_update_job",
        "description": "NOT SUPPORTED by the GLM API — jobs are immutable; /jobs/{id} is GET-only. Returns an explanatory error. Create a new job with glm_create_job instead.",
        "input_schema": {
            "type": "object",
            "properties": {"job_id": {"type": "string"}, "updates": {"type": "object"}},
            "required": ["job_id", "updates"],
        },
    },
    # ── Query Service ─────────────────────────────────────────────────────────
    {
        "name": "glm_query_list_collections",
        "description": "List all published GLM Master Trial Balances available for querying.",
        "input_schema": {
            "type": "object",
            "properties": {"offset": {"type": "integer"}, "limit": {"type": "integer"}},
            "required": [],
        },
    },
    {
        "name": "glm_query_filter_collections",
        "description": "Search published GLM collections using filters.",
        "input_schema": {"type": "object", "properties": {"filters": {"type": "object"}}, "required": ["filters"]},
    },
    {
        "name": "glm_query_get_collection",
        "description": "Get a published GLM Master TB collection via the query service.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]},
    },
    {
        "name": "glm_query_get_results",
        "description": "Get aggregated results from a published GLM Master TB. version defaults to 'latest'.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "version": {"type": "string"}},
            "required": ["collection_id"],
        },
    },
    {
        "name": "glm_query_get_records",
        "description": "Get records from a published GLM Master TB. version defaults to 'latest'. Pages through the full result set by default (the server returns only 200 rows per page).",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version": {"type": "string"},
                "offset": {"type": "integer"},
                "limit": {"type": "integer", "description": "Page size; setting it returns a single page."},
                "fetch_all": {"type": "boolean", "description": "Default true — page until exhausted."},
                "max_records": {"type": "integer", "description": "Safety cap, default 20000."},
                "filter": {"type": "string"},
            },
            "required": ["collection_id"],
        },
    },
    {
        "name": "glm_query_download_results",
        "description": "Get a download URL for GLM query results.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "version": {"type": "string"}},
            "required": ["collection_id", "version"],
        },
    },
    {
        "name": "glm_query_get_custom_view_results",
        "description": "Get results for a custom view on a published GLM Master TB.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version": {"type": "string"},
                "custom_view_id": {"type": "string"},
            },
            "required": ["collection_id", "version", "custom_view_id"],
        },
    },
    {
        "name": "glm_query_download_custom_view",
        "description": "Get a download URL for a GLM custom view result set.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version": {"type": "string"},
                "custom_view_id": {"type": "string"},
            },
            "required": ["collection_id", "version", "custom_view_id"],
        },
    },
    {
        "name": "glm_query_odata_collections",
        "description": "Get GLM OData service document for Power BI integration.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "glm_query_odata_collection",
        "description": "Get OData for a specific GLM collection (Power BI integration).",
        "input_schema": {"type": "object", "properties": {"collection_name": {"type": "string"}}, "required": ["collection_name"]},
    },
    # ── Comparisons ───────────────────────────────────────────────────────────
    {
        "name": "glm_list_comparisons",
        "description": "List all GLM Trial Balance comparisons.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "glm_create_comparison",
        "description": "Create a comparison between two GLM Master Trial Balance versions. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "collection_id_1": {"type": "string", "description": "The 'selected' (baseline) collection."},
                "collection_id_2": {"type": "string", "description": "The 'compared' collection."},
                "version_1": {"type": "string"},
                "version_2": {"type": "string"},
                "index_columns": {"type": "array", "description": "Join-key column positions, e.g. [0,1].", "items": {"type": "integer"}},
                "compare_columns": {"type": "array", "description": "Column positions to diff, e.g. [2,3].", "items": {"type": "integer"}},
                "context_columns": {"type": "array", "description": "Extra columns to carry through.", "items": {"type": "integer"}},
                "status": {"type": "string", "description": "Default 'PENDING'."},
            },
            "required": ["name", "collection_id_1", "collection_id_2", "version_1", "version_2"],
        },
    },
    {
        "name": "glm_get_comparison",
        "description": "Get details of a GLM comparison.",
        "input_schema": {"type": "object", "properties": {"comparison_id": {"type": "string"}}, "required": ["comparison_id"]},
    },
    {
        "name": "glm_get_comparison_results",
        "description": "Get results of a GLM comparison.",
        "input_schema": {"type": "object", "properties": {"comparison_id": {"type": "string"}}, "required": ["comparison_id"]},
    },
    {
        "name": "glm_download_comparison",
        "description": "Get a download URL for a GLM comparison result set.",
        "input_schema": {"type": "object", "properties": {"comparison_id": {"type": "string"}}, "required": ["comparison_id"]},
    },
    # ── Integration (GLM → OCT / OSR) ────────────────────────────────────────
    {
        "name": "glm_push_tb_to_oct",
        "description": (
            "CORE INTEGRATION: Pull Trial Balance data from a published GLM Master TB and import it directly "
            "into an OCT dataset as a Trial Balance journal. Josh bridges GLM and OCT — no platform integration needed. "
            "REQUIRES user confirmation before calling."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version": {"type": "string"},
                "dataset_id": {"type": "string"},
                "import_name": {"type": "string"},
            },
            "required": ["collection_id", "version", "dataset_id"],
        },
    },
    {
        "name": "glm_push_tb_to_osr",
        "description": (
            "CORE INTEGRATION: Pull Trial Balance data from a published GLM Master TB and create an OSR journal. "
            "Josh bridges GLM and OSR — no platform integration needed. "
            "REQUIRES user confirmation before calling."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version": {"type": "string"},
                "entity_id": {"type": "string"},
                "period_id": {"type": "string"},
                "classification": {"type": "string"},
            },
            "required": ["collection_id", "version", "entity_id", "period_id"],
        },
    },
    {
        "name": "glm_compare_two_periods",
        "description": (
            "Compare two versions of a GLM Master Trial Balance to identify movements between periods. "
            "Useful for period-end variance analysis before pushing to OCT or OSR."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version_1": {"type": "string"},
                "version_2": {"type": "string"},
            },
            "required": ["collection_id", "version_1", "version_2"],
        },
    },
]

HANDLERS: dict = {
    # Blueprints
    "glm_list_blueprints":              lambda args: glm_list_blueprints(**args),
    "glm_create_blueprint":             lambda args: glm_create_blueprint(**args),
    "glm_get_blueprint":                lambda args: glm_get_blueprint(**args),
    "glm_update_blueprint_name":        lambda args: glm_update_blueprint_name(**args),
    "glm_update_blueprint_column":      lambda args: glm_update_blueprint_column(**args),
    "glm_list_blueprint_custom_views":  lambda args: glm_list_blueprint_custom_views(**args),
    "glm_create_blueprint_custom_view": lambda args: glm_create_blueprint_custom_view(**args),
    "glm_get_blueprint_custom_view":    lambda args: glm_get_blueprint_custom_view(**args),
    "glm_list_blueprint_types":         lambda args: glm_list_blueprint_types(**args),
    "glm_get_blueprint_type_columns":   lambda args: glm_get_blueprint_type_columns(**args),
    # Templates
    "glm_list_templates":               lambda args: glm_list_templates(**args),
    "glm_create_template":              lambda args: glm_create_template(**args),
    "glm_get_template":                 lambda args: glm_get_template(**args),
    "glm_update_template":              lambda args: glm_update_template(**args),
    # Ingestions
    "glm_list_ingestions":              lambda args: glm_list_ingestions(**args),
    "glm_get_ingestion":                lambda args: glm_get_ingestion(**args),
    "glm_delete_ingestion":             lambda args: glm_delete_ingestion(**args),
    "glm_update_ingestion":             lambda args: glm_update_ingestion(**args),
    "glm_get_ingestion_records":        lambda args: glm_get_ingestion_records(**args),
    # Files
    "glm_list_files":                   lambda args: glm_list_files(**args),
    "glm_add_file":                     lambda args: glm_add_file(**args),
    "glm_get_file":                     lambda args: glm_get_file(**args),
    "glm_update_file":                  lambda args: glm_update_file(**args),
    "glm_upload_file":                  lambda args: glm_upload_file(**args),
    # XLSX extensions
    "glm_create_xlsx_preview":          lambda args: glm_create_xlsx_preview(**args),
    "glm_get_xlsx_preview":             lambda args: glm_get_xlsx_preview(**args),
    "glm_get_xlsx_preview_records":     lambda args: glm_get_xlsx_preview_records(**args),
    "glm_get_delimited_records":        lambda args: glm_get_delimited_records(**args),
    "glm_get_xlsx_named_ranges":        lambda args: glm_get_xlsx_named_ranges(**args),
    "glm_get_xlsx_worksheets":          lambda args: glm_get_xlsx_worksheets(**args),
    # Trial Balance (Topics)
    "glm_list_trial_balances":          lambda args: glm_list_trial_balances(**args),
    "glm_get_trial_balance":            lambda args: glm_get_trial_balance(**args),
    "glm_update_trial_balance":         lambda args: glm_update_trial_balance(**args),
    "glm_get_trial_balance_columns":    lambda args: glm_get_trial_balance_columns(**args),
    "glm_get_trial_balance_records":    lambda args: glm_get_trial_balance_records(**args),
    "glm_get_unavailable_values":       lambda args: glm_get_unavailable_values(**args),
    "glm_reprocess_trial_balance":      lambda args: glm_reprocess_trial_balance(**args),
    "glm_list_download_tasks":          lambda args: glm_list_download_tasks(**args),
    "glm_create_download_task":         lambda args: glm_create_download_task(**args),
    "glm_get_download_task":            lambda args: glm_get_download_task(**args),
    # Master Trial Balance (Collections)
    "glm_list_master_tbs":              lambda args: glm_list_master_tbs(**args),
    "glm_create_master_tb":             lambda args: glm_create_master_tb(**args),
    "glm_get_master_tb":                lambda args: glm_get_master_tb(**args),
    "glm_update_master_tb":             lambda args: glm_update_master_tb(**args),
    "glm_get_master_tb_columns":        lambda args: glm_get_master_tb_columns(**args),
    "glm_get_master_tb_records":        lambda args: glm_get_master_tb_records(**args),
    "glm_publish_master_tb":            lambda args: glm_publish_master_tb(**args),
    "glm_unpublish_master_tb":          lambda args: glm_unpublish_master_tb(**args),
    "glm_list_master_tb_versions":      lambda args: glm_list_master_tb_versions(**args),
    "glm_delete_latest_version":        lambda args: glm_delete_latest_version(**args),
    "glm_get_version":                  lambda args: glm_get_version(**args),
    "glm_update_version_description":   lambda args: glm_update_version_description(**args),
    "glm_get_version_records":          lambda args: glm_get_version_records(**args),
    "glm_get_version_recordsets":       lambda args: glm_get_version_recordsets(**args),
    "glm_get_version_columns":          lambda args: glm_get_version_columns(**args),
    "glm_update_version_columns":       lambda args: glm_update_version_columns(**args),
    "glm_get_version_associations":     lambda args: glm_get_version_associations(**args),
    "glm_create_version_association":   lambda args: glm_create_version_association(**args),
    "glm_delete_version_association":   lambda args: glm_delete_version_association(**args),
    "glm_download_version":             lambda args: glm_download_version(**args),
    "glm_download_version_filtered":    lambda args: glm_download_version_filtered(**args),
    "glm_get_recordsets":               lambda args: glm_get_recordsets(**args),
    "glm_add_recordset":                lambda args: glm_add_recordset(**args),
    "glm_update_recordset":             lambda args: glm_update_recordset(**args),
    "glm_remove_recordset":             lambda args: glm_remove_recordset(**args),
    "glm_list_all_versions":            lambda args: glm_list_all_versions(**args),
    # Jobs
    "glm_list_jobs":                    lambda args: glm_list_jobs(**args),
    "glm_create_job":                   lambda args: glm_create_job(**args),
    "glm_get_job":                      lambda args: glm_get_job(**args),
    "glm_update_job":                   lambda args: glm_update_job(**args),
    # Query Service
    "glm_query_list_collections":       lambda args: glm_query_list_collections(**args),
    "glm_query_filter_collections":     lambda args: glm_query_filter_collections(**args),
    "glm_query_get_collection":         lambda args: glm_query_get_collection(**args),
    "glm_query_get_results":            lambda args: glm_query_get_results(**args),
    "glm_query_get_records":            lambda args: glm_query_get_records(**args),
    "glm_query_download_results":       lambda args: glm_query_download_results(**args),
    "glm_query_get_custom_view_results": lambda args: glm_query_get_custom_view_results(**args),
    "glm_query_download_custom_view":   lambda args: glm_query_download_custom_view(**args),
    "glm_query_odata_collections":      lambda args: glm_query_odata_collections(**args),
    "glm_query_odata_collection":       lambda args: glm_query_odata_collection(**args),
    # Comparisons
    "glm_list_comparisons":             lambda args: glm_list_comparisons(**args),
    "glm_create_comparison":            lambda args: glm_create_comparison(**args),
    "glm_get_comparison":               lambda args: glm_get_comparison(**args),
    "glm_get_comparison_results":       lambda args: glm_get_comparison_results(**args),
    "glm_download_comparison":          lambda args: glm_download_comparison(**args),
    # Integration
    "glm_push_tb_to_oct":              lambda args: glm_push_tb_to_oct(**args),
    "glm_push_tb_to_osr":              lambda args: glm_push_tb_to_osr(**args),
    "glm_compare_two_periods":         lambda args: glm_compare_two_periods(**args),
}
