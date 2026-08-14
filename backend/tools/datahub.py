"""
DataHub connector.
Base URL: {tenant_base_url}/data-hub/v1  (regional — EMEA/APAC/AMER)
Auth: datahub scope token (NOT the OCT corporatetax scope)
"""

import time
import httpx
import tenant_config as _tc

# Separate token cache for datahub scope
_dh_token_cache: dict = {}

async def _get_dh_token() -> str:
    """Get DataHub bearer token using the datahub scope."""
    now = time.time()
    cfg = _tc.get_product_tenant("datahub")
    # (fixed 2026-08-11) resolver instead of a direct oct_client_id read -- a tenant using only
    # the generic client_id/client_secret authenticated with EMPTY credentials here. Cache key
    # now includes the host so a region switch can't reuse a token minted against the old one.
    client_id, client_secret = _tc.resolve_product_credentials(cfg, "datahub")
    scope = cfg.get("datahub_scope", "urn:tr:onesource:auth:api:datahub")
    base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
    cache_key = f"{client_id}:{base}"
    if (
        _dh_token_cache.get("value")
        and _dh_token_cache.get("expires_at", 0) > now + 60
        and _dh_token_cache.get("key") == cache_key
    ):
        return _dh_token_cache["value"]
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"{base}/oauth2/v1/token",
            data={"grant_type": "client_credentials", "client_id": client_id,
                  "client_secret": client_secret, "scope": scope},
        )
        resp.raise_for_status()
        result = resp.json()
    token = result.get("access_token", "")
    _dh_token_cache.update({"value": token, "expires_at": now + 1799, "key": cache_key})
    return token

def _dh_base() -> str:
    """Use tenant base_url so EMEA/APAC routing works correctly."""
    return _tc.get_product_tenant("datahub").get("base_url", "https://api-emea.onesourcetax.com")


# ── Internal HTTP helpers ─────────────────────────────────────────────────────

async def _dh_get(path: str, params: dict = None) -> dict:
    token = await _get_dh_token()
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{_dh_base()}/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params=params or {},
            timeout=20,
        )
        if not resp.is_success:
            try: detail = resp.json()
            except Exception: detail = resp.text[:200]
            return {"error": f"HTTP {resp.status_code}: {detail}"}
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _dh_post(path: str, body: dict) -> dict:
    token = await _get_dh_token()
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{_dh_base()}/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
            json=body,
            timeout=30,
        )
        if not resp.is_success:
            try: detail = resp.json()
            except Exception: detail = resp.text[:200]
            return {"error": f"HTTP {resp.status_code}: {detail}"}
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _dh_delete(path: str) -> dict:
    token = await _get_dh_token()
    async with httpx.AsyncClient() as client:
        resp = await client.delete(
            f"{_dh_base()}/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            timeout=20,
        )
        if not resp.is_success:
            try: detail = resp.json()
            except Exception: detail = resp.text[:200]
            return {"error": f"HTTP {resp.status_code}: {detail}"}
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


# ── QUERY SERVICE ─────────────────────────────────────────────────────────────

async def dh_list_collections(page: int = 1, page_size: int = 20) -> dict:
    try:
        return await _dh_get("data-hub/v1/query/collections", params={"offset": (page - 1) * page_size, "limit": page_size})
    except Exception as e:
        return {"error": str(e)}


async def dh_query_collections(filters: dict) -> dict:
    try:
        return await _dh_post("data-hub/v1/query/collections", filters)
    except Exception as e:
        return {"error": str(e)}


async def dh_get_collection(collection_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/query/collections/{collection_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_get_collection_results(collection_id: str, version: str = "latest") -> dict:
    try:
        if version == "latest":
            path = f"data-hub/v1/query/collections/{collection_id}/results"
        else:
            path = f"data-hub/v1/query/collections/{collection_id}/versions/{version}/results"
        return await _dh_get(path)
    except Exception as e:
        return {"error": str(e)}


async def dh_get_collection_records(collection_id: str, version: str = "latest", page: int = 1) -> dict:
    try:
        if version == "latest":
            path = f"data-hub/v1/query/collections/{collection_id}/records"
        else:
            path = f"data-hub/v1/query/collections/{collection_id}/versions/{version}/records"
        return await _dh_get(path, params={"offset": (page - 1) * 50, "limit": 50})
    except Exception as e:
        return {"error": str(e)}


async def dh_get_results_download_url(collection_id: str, version: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/query/collections/{collection_id}/versions/{version}/results/download")
    except Exception as e:
        return {"error": str(e)}


# ── INGEST SERVICE ────────────────────────────────────────────────────────────

async def dh_list_ingestions(page: int = 1) -> dict:
    try:
        return await _dh_get("data-hub/v1/ingest/ingestions", params={"offset": (page - 1) * 50, "limit": 50})
    except Exception as e:
        return {"error": str(e)}


async def dh_get_ingestion(ingestion_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/ingest/ingestions/{ingestion_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_delete_ingestion(ingestion_id: str) -> dict:
    try:
        return await _dh_delete(f"data-hub/v1/ingest/ingestions/{ingestion_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_list_files() -> dict:
    try:
        return await _dh_get("data-hub/v1/ingest/files")
    except Exception as e:
        return {"error": str(e)}


async def dh_add_file(file_name: str, delimiter: str = ",", year: int = 0, period: int = 0,
                      ingestion_id: str = "", description: str = "") -> dict:
    """Create a DataHub ingest file slot, then upload bytes with dh_upload_file.

    Returns the file metadata including `id` and, once uploaded, `ingest_id`
    (which dh_create_job needs).

    (fixed 2026-08-06: sent {"fileName", "ingestionId", "description"}. The
    FileRequest schema is {"name", "delimiter", "year", "period"} — there is no
    fileName/ingestionId/description field, and the ingest id is an OUTPUT of
    this call, not an input. Live probe: OLD body -> 400 "Name should be provided
    and not empty."; NEW body reaches type validation on year, proving name and
    delimiter are accepted. Matches the proven-working call in hartwell_dh_v3.py:
    POST /data-hub/v1/ingest/files {"name":"...csv","delimiter":",","year":2024,"period":12})
    """
    try:
        body: dict = {"name": file_name, "delimiter": delimiter}
        if year:
            body["year"] = int(year)
        if period:
            body["period"] = int(period)
        return await _dh_post("data-hub/v1/ingest/files", body)
    except Exception as e:
        return {"error": str(e)}


async def dh_get_file(file_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/ingest/files/{file_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_upload_file(file_id: str, file_path: str) -> dict:
    """Upload a local file to a DataHub ingest file slot. REQUIRES user confirmation."""
    try:
        token = await _get_dh_token()
        async with httpx.AsyncClient() as client:
            with open(file_path, "rb") as f:
                resp = await client.post(
                    f"{_dh_base()}/data-hub/v1/ingest/files/{file_id}/upload",
                    headers={"Authorization": f"Bearer {token}"},
                    files={"file": f},
                    timeout=60,
                )
            resp.raise_for_status()
            try:
                return resp.json()
            except Exception:
                return {"success": True, "status": resp.status_code}
    except Exception as e:
        return {"error": str(e)}


async def dh_list_integrations() -> dict:
    try:
        return await _dh_get("data-hub/v1/ingest/integrations")
    except Exception as e:
        return {"error": str(e)}


async def dh_get_integration(integration_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/ingest/integrations/{integration_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_list_extractions() -> dict:
    try:
        return await _dh_get("data-hub/v1/ingest/extractions")
    except Exception as e:
        return {"error": str(e)}


async def dh_create_extraction(collection_id: str, filters: dict = None) -> dict:
    try:
        body: dict = {"collectionId": collection_id}
        if filters:
            body["filters"] = filters
        return await _dh_post("data-hub/v1/ingest/extractions", body)
    except Exception as e:
        return {"error": str(e)}


async def dh_get_extraction_status(extraction_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/ingest/extractions/{extraction_id}")
    except Exception as e:
        return {"error": str(e)}


# ── TOPIC SERVICE ─────────────────────────────────────────────────────────────

async def dh_list_topics(page: int = 1) -> dict:
    try:
        return await _dh_get("data-hub/v1/topics", params={"offset": (page - 1) * 50, "limit": 50})
    except Exception as e:
        return {"error": str(e)}


async def dh_get_topic(topic_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/topics/{topic_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_get_topic_columns(topic_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/topics/{topic_id}/columns")
    except Exception as e:
        return {"error": str(e)}


async def dh_get_topic_records(topic_id: str, page: int = 1) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/topics/{topic_id}/records", params={"offset": (page - 1) * 50, "limit": 50})
    except Exception as e:
        return {"error": str(e)}


async def dh_download_topic(topic_id: str) -> dict:
    try:
        return await _dh_post(f"data-hub/v1/topics/{topic_id}/tasks/download", {})
    except Exception as e:
        return {"error": str(e)}


async def dh_get_topic_download_status(topic_id: str, task_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/topics/{topic_id}/tasks/download/{task_id}")
    except Exception as e:
        return {"error": str(e)}


# ── BLUEPRINT SERVICE ─────────────────────────────────────────────────────────

async def dh_list_blueprints(page: int = 1) -> dict:
    try:
        return await _dh_get("data-hub/v1/blueprints", params={"offset": (page - 1) * 50, "limit": 50})
    except Exception as e:
        return {"error": str(e)}


async def dh_create_blueprint(name: str, blueprint_type_id: int = 1, columns: list | None = None) -> dict:
    """Create a DataHub blueprint. type_id: 1=Generic, 2=Trial Balance, 3=Apportionment.
    columns: list of {name, type, required, ontology_id} — required for the API."""
    try:
        body: dict = {"name": name, "type_id": blueprint_type_id}
        if columns:
            body["columns"] = columns
        return await _dh_post("data-hub/v1/blueprints", body)
    except Exception as e:
        return {"error": str(e)}


async def dh_get_blueprint(blueprint_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/blueprints/{blueprint_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_update_blueprint(blueprint_id: str, name: str) -> dict:
    try:
        token = await _get_dh_token()
        async with httpx.AsyncClient() as client:
            resp = await client.patch(
                f"{_dh_base()}/data-hub/v1/blueprints/{blueprint_id}",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
                json={"name": name},
                timeout=20,
            )
            resp.raise_for_status()
            try:
                return resp.json()
            except Exception:
                return {"success": True, "status": resp.status_code}
    except Exception as e:
        return {"error": str(e)}


async def dh_get_blueprint_custom_views(blueprint_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/blueprints/{blueprint_id}/custom-views")
    except Exception as e:
        return {"error": str(e)}


async def dh_create_blueprint_custom_view(blueprint_id: str, name: str, columns: list) -> dict:
    try:
        return await _dh_post(f"data-hub/v1/blueprints/{blueprint_id}/custom-views", {"name": name, "columns": columns})
    except Exception as e:
        return {"error": str(e)}


async def dh_get_blueprint_custom_view(blueprint_id: str, custom_view_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/blueprints/{blueprint_id}/custom-views/{custom_view_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_list_blueprint_types() -> dict:
    try:
        return await _dh_get("data-hub/v1/blueprint-types")
    except Exception as e:
        return {"error": str(e)}


async def dh_get_blueprint_type_columns(type_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/blueprint-types/{type_id}/columns")
    except Exception as e:
        return {"error": str(e)}


# ── JOB SERVICE ───────────────────────────────────────────────────────────────

async def dh_list_jobs(page: int = 1) -> dict:
    try:
        return await _dh_get("data-hub/v1/jobs", params={"offset": (page - 1) * 50, "limit": 50})
    except Exception as e:
        return {"error": str(e)}


async def dh_create_job(template_id: str, ingestion_id: str, name: str = "",
                        year: int = 0, period: int = 0, status: str = "STARTED",
                        params: dict = None) -> dict:
    """Create a DataHub ingestion job that runs `template_id` over `ingestion_id`.

    ingestion_id is the `ingest_id` returned by GET /ingest/files/{id} after upload.

    (fixed 2026-08-06: sent camelCase {"templateId","ingestionId","params"}. The
    API uses snake_case and additionally requires name/status/year/period.
    Live probe: OLD body -> 400 "Name can't be empty."; NEW body -> 404
    "Ingestion not found with id ..." i.e. it passed validation and reached
    resolution of the (deliberately invalid) id. Matches the proven-working call
    in hartwell_dh_v3.py.)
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
        return await _dh_post("data-hub/v1/jobs", body)
    except Exception as e:
        return {"error": str(e)}


async def dh_get_job(job_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/jobs/{job_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_update_job(job_id: str, params: dict) -> dict:
    try:
        token = await _get_dh_token()
        async with httpx.AsyncClient() as client:
            resp = await client.patch(
                f"{_dh_base()}/data-hub/v1/jobs/{job_id}",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
                json=params,
                timeout=20,
            )
            resp.raise_for_status()
            try:
                return resp.json()
            except Exception:
                return {"success": True, "status": resp.status_code}
    except Exception as e:
        return {"error": str(e)}


# ── TEMPLATE SERVICE ──────────────────────────────────────────────────────────

async def dh_list_templates(page: int = 1) -> dict:
    try:
        return await _dh_get("data-hub/v1/templates", params={"offset": (page - 1) * 50, "limit": 50})
    except Exception as e:
        return {"error": str(e)}


async def dh_create_template(name: str, blueprint_id: str, column_mappings: list,
                             blueprint_version: int = 1, delimiter: str = ",",
                             source_type: str = "DELIMITED", offset: int = 1,
                             ignore_blank: bool = False) -> dict:
    """Create a DataHub ingestion template.

    column_mappings: list of {"name", "type", "blueprint_pos"} entries, e.g.
      [{"name": "account_code", "type": "string", "blueprint_pos": 0},
       {"name": "ending_balance", "type": "currency", "blueprint_pos": 1}]
    Note: use "currency" for monetary columns — "number" is rejected.

    (fixed 2026-08-06: sent {"name","blueprintId","columnMappings"}, none of which
    the API accepts. The real shape nests the blueprint reference and expresses the
    mapping as a `pipeline`. Live probe: OLD body -> 400 "Failed to validate input
    against Schema. [#: required key [pipeline] not found]"; NEW body -> 201 Created.
    Matches the proven-working call in hartwell_dh_v3.py.)
    """
    try:
        body: dict = {
            "name":      name,
            "blueprint": {"id": blueprint_id, "version": blueprint_version},
            "source":    {"type": source_type, "delimiter": delimiter},
            "pipeline": [
                {"offset": offset},
                {"ignore_blank": ignore_blank},
                {"identify": column_mappings},
            ],
        }
        return await _dh_post("data-hub/v1/templates", body)
    except Exception as e:
        return {"error": str(e)}


async def dh_get_template(template_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/templates/{template_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_update_template(template_id: str, name: str = "", column_mappings: list = None) -> dict:
    try:
        body: dict = {}
        if name:
            body["name"] = name
        if column_mappings is not None:
            body["columnMappings"] = column_mappings
        token = await _get_dh_token()
        async with httpx.AsyncClient() as client:
            resp = await client.patch(
                f"{_dh_base()}/data-hub/v1/templates/{template_id}",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
                json=body,
                timeout=20,
            )
            resp.raise_for_status()
            try:
                return resp.json()
            except Exception:
                return {"success": True, "status": resp.status_code}
    except Exception as e:
        return {"error": str(e)}


async def dh_get_template_revisions(template_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/templates/{template_id}/revisions")
    except Exception as e:
        return {"error": str(e)}


async def dh_get_template_revision(template_id: str, revision_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/templates/{template_id}/revisions/{revision_id}")
    except Exception as e:
        return {"error": str(e)}


# ── COLLECTION SERVICE (admin-level, not query) ───────────────────────────────

async def dh_list_collections_all(page: int = 1) -> dict:
    try:
        return await _dh_get("data-hub/v1/collections", params={"offset": (page - 1) * 50, "limit": 50})
    except Exception as e:
        return {"error": str(e)}


async def dh_create_collection(name: str, blueprint_id: str, description: str = "",
                               year: int = 0, period: int = 0,
                               blueprint_version: int = 1) -> dict:
    """Create a DataHub collection bound to a blueprint.

    (fixed 2026-08-06: sent {"name","blueprintId","description"}. The API rejects
    the flat `blueprintId` outright and wants a nested blueprint reference plus
    year/period. Live probe: OLD body -> 400 "Invalid field in the request payload.
    Please check the input field: blueprintId"; NEW body -> 404 "Blueprint Id
    999999999 does not exist", i.e. it passed payload validation and went on to
    resolve the (deliberately invalid) blueprint. Matches the proven-working call
    in hartwell_dh_v3.py.)
    """
    try:
        body: dict = {
            "name":      name,
            "blueprint": {"id": blueprint_id, "version": blueprint_version},
        }
        if year:
            body["year"] = int(year)
        if period:
            body["period"] = int(period)
        if description:
            body["description"] = description
        return await _dh_post("data-hub/v1/collections", body)
    except Exception as e:
        return {"error": str(e)}


async def dh_get_collection_by_id(collection_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/collections/{collection_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_update_collection(collection_id: str, name: str = "", description: str = "") -> dict:
    try:
        body: dict = {}
        if name:
            body["name"] = name
        if description:
            body["description"] = description
        token = await _get_dh_token()
        async with httpx.AsyncClient() as client:
            resp = await client.patch(
                f"{_dh_base()}/data-hub/v1/collections/{collection_id}",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
                json=body,
                timeout=20,
            )
            resp.raise_for_status()
            try:
                return resp.json()
            except Exception:
                return {"success": True, "status": resp.status_code}
    except Exception as e:
        return {"error": str(e)}


async def dh_publish_collection(collection_id: str) -> dict:
    try:
        return await _dh_post(f"data-hub/v1/collections/{collection_id}/publish", {})
    except Exception as e:
        return {"error": str(e)}


async def dh_unpublish_collection(collection_id: str) -> dict:
    try:
        return await _dh_post(f"data-hub/v1/collections/{collection_id}/unpublish", {})
    except Exception as e:
        return {"error": str(e)}


async def dh_list_collection_versions(collection_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/collections/{collection_id}/versions")
    except Exception as e:
        return {"error": str(e)}


async def dh_delete_collection_latest_version(collection_id: str) -> dict:
    try:
        return await _dh_delete(f"data-hub/v1/collections/{collection_id}/versions/latest")
    except Exception as e:
        return {"error": str(e)}


async def dh_get_collection_version(collection_id: str, version: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/collections/{collection_id}/versions/{version}")
    except Exception as e:
        return {"error": str(e)}


async def dh_get_collection_version_records(collection_id: str, version: str, page: int = 1) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/collections/{collection_id}/versions/{version}/records", params={"offset": (page - 1) * 50, "limit": 50})
    except Exception as e:
        return {"error": str(e)}


async def dh_get_collection_recordsets(collection_id: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/collections/{collection_id}/recordsets")
    except Exception as e:
        return {"error": str(e)}


async def dh_add_recordset_to_collection(collection_id: str, topic_id: str) -> dict:
    try:
        return await _dh_post(f"data-hub/v1/collections/{collection_id}/recordsets", {"topic_id": topic_id, "name": "Recordset"})
    except Exception as e:
        return {"error": str(e)}


async def dh_remove_recordset_from_collection(collection_id: str, recordset_id: str) -> dict:
    try:
        return await _dh_delete(f"data-hub/v1/collections/{collection_id}/recordsets/{recordset_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_get_collection_associations(collection_id: str, version: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/collections/{collection_id}/versions/{version}/associations")
    except Exception as e:
        return {"error": str(e)}


async def dh_create_collection_association(collection_id: str, version: str, product: str, external_id: str) -> dict:
    try:
        return await _dh_post(
            f"data-hub/v1/collections/{collection_id}/versions/{version}/associations",
            {"product": product, "externalId": external_id},
        )
    except Exception as e:
        return {"error": str(e)}


async def dh_remove_collection_association(collection_id: str, version: str, external_id: str) -> dict:
    try:
        return await _dh_delete(f"data-hub/v1/collections/{collection_id}/versions/{version}/associations/{external_id}")
    except Exception as e:
        return {"error": str(e)}


async def dh_download_collection_version(collection_id: str, version: str) -> dict:
    try:
        return await _dh_get(f"data-hub/v1/collections/{collection_id}/versions/{version}/download")
    except Exception as e:
        return {"error": str(e)}


# ── Tool definitions ──────────────────────────────────────────────────────────

TOOLS = [
    # Query service
    {
        "name": "dh_list_collections",
        "description": "List published DataHub collections.",
        "input_schema": {
            "type": "object",
            "properties": {"page": {"type": "integer"}, "page_size": {"type": "integer"}},
            "required": [],
        },
    },
    {
        "name": "dh_query_collections",
        "description": "Search DataHub collections using filters.",
        "input_schema": {"type": "object", "properties": {"filters": {"type": "object"}}, "required": ["filters"]},
    },
    {
        "name": "dh_get_collection",
        "description": "Get a DataHub collection by ID.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]},
    },
    {
        "name": "dh_get_collection_results",
        "description": "Get aggregated results from a DataHub collection. version defaults to 'latest'.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "version": {"type": "string"}},
            "required": ["collection_id"],
        },
    },
    {
        "name": "dh_get_collection_records",
        "description": "Get paginated records from a DataHub collection. version defaults to 'latest'.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version": {"type": "string"},
                "page": {"type": "integer"},
            },
            "required": ["collection_id"],
        },
    },
    {
        "name": "dh_get_results_download_url",
        "description": "Get a download URL for DataHub collection results.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "version": {"type": "string"}},
            "required": ["collection_id", "version"],
        },
    },
    # Ingest service
    {
        "name": "dh_list_ingestions",
        "description": "List all DataHub ingestion records.",
        "input_schema": {"type": "object", "properties": {"page": {"type": "integer"}}, "required": []},
    },
    {
        "name": "dh_get_ingestion",
        "description": "Get details of a specific DataHub ingestion.",
        "input_schema": {"type": "object", "properties": {"ingestion_id": {"type": "string"}}, "required": ["ingestion_id"]},
    },
    {
        "name": "dh_delete_ingestion",
        "description": "Delete a DataHub ingestion. REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"ingestion_id": {"type": "string"}}, "required": ["ingestion_id"]},
    },
    {
        "name": "dh_list_files",
        "description": "List all files across DataHub ingestions.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "dh_add_file",
        "description": (
            "Create a DataHub ingest file slot (step 1 of loading data; follow with dh_upload_file). "
            "Returns the file id, and after upload the ingest_id needed by dh_create_job. "
            "REQUIRES user confirmation before calling."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "file_name": {"type": "string", "description": "e.g. 'trial-balance.csv'"},
                "delimiter": {"type": "string", "description": "Field delimiter, default ','."},
                "year": {"type": "integer"},
                "period": {"type": "integer"},
            },
            "required": ["file_name"],
        },
    },
    {
        "name": "dh_get_file",
        "description": "Get details of a specific DataHub ingest file.",
        "input_schema": {"type": "object", "properties": {"file_id": {"type": "string"}}, "required": ["file_id"]},
    },
    {
        "name": "dh_upload_file",
        "description": "Upload a local file to a DataHub ingest file slot. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"file_id": {"type": "string"}, "file_path": {"type": "string"}},
            "required": ["file_id", "file_path"],
        },
    },
    {
        "name": "dh_list_integrations",
        "description": "List available DataHub ingest integrations.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "dh_get_integration",
        "description": "Get details of a specific DataHub ingest integration.",
        "input_schema": {"type": "object", "properties": {"integration_id": {"type": "string"}}, "required": ["integration_id"]},
    },
    {
        "name": "dh_list_extractions",
        "description": "List all DataHub extractions.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "dh_create_extraction",
        "description": "Create a new DataHub extraction from a collection. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "filters": {"type": "object"},
            },
            "required": ["collection_id"],
        },
    },
    {
        "name": "dh_get_extraction_status",
        "description": "Check the status of a DataHub extraction.",
        "input_schema": {"type": "object", "properties": {"extraction_id": {"type": "string"}}, "required": ["extraction_id"]},
    },
    # Topic service
    {
        "name": "dh_list_topics",
        "description": "List all DataHub topics (processed trial balances).",
        "input_schema": {"type": "object", "properties": {"page": {"type": "integer"}}, "required": []},
    },
    {
        "name": "dh_get_topic",
        "description": "Get details of a specific DataHub topic.",
        "input_schema": {"type": "object", "properties": {"topic_id": {"type": "string"}}, "required": ["topic_id"]},
    },
    {
        "name": "dh_get_topic_columns",
        "description": "Get column definitions for a DataHub topic.",
        "input_schema": {"type": "object", "properties": {"topic_id": {"type": "string"}}, "required": ["topic_id"]},
    },
    {
        "name": "dh_get_topic_records",
        "description": "Get paginated records from a DataHub topic.",
        "input_schema": {
            "type": "object",
            "properties": {"topic_id": {"type": "string"}, "page": {"type": "integer"}},
            "required": ["topic_id"],
        },
    },
    {
        "name": "dh_download_topic",
        "description": "Initiate a download of a DataHub topic. Returns a task ID. REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"topic_id": {"type": "string"}}, "required": ["topic_id"]},
    },
    {
        "name": "dh_get_topic_download_status",
        "description": "Check the status of a DataHub topic download task.",
        "input_schema": {
            "type": "object",
            "properties": {"topic_id": {"type": "string"}, "task_id": {"type": "string"}},
            "required": ["topic_id", "task_id"],
        },
    },
    # Blueprint service
    {"name": "dh_list_blueprints", "description": "List all DataHub blueprints.", "input_schema": {"type": "object", "properties": {"page": {"type": "integer"}}, "required": []}},
    {
        "name": "dh_create_blueprint",
        "description": "Create a new DataHub blueprint. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "blueprint_type_id": {"type": "string"}},
            "required": ["name", "blueprint_type_id"],
        },
    },
    {"name": "dh_get_blueprint", "description": "Get a DataHub blueprint by ID.", "input_schema": {"type": "object", "properties": {"blueprint_id": {"type": "string"}}, "required": ["blueprint_id"]}},
    {
        "name": "dh_update_blueprint",
        "description": "Update a DataHub blueprint name. REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"blueprint_id": {"type": "string"}, "name": {"type": "string"}}, "required": ["blueprint_id", "name"]},
    },
    {"name": "dh_get_blueprint_custom_views", "description": "List custom views for a DataHub blueprint.", "input_schema": {"type": "object", "properties": {"blueprint_id": {"type": "string"}}, "required": ["blueprint_id"]}},
    {
        "name": "dh_create_blueprint_custom_view",
        "description": "Create a custom view for a DataHub blueprint. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"blueprint_id": {"type": "string"}, "name": {"type": "string"}, "columns": {"type": "array", "items": {"type": "object"}}},
            "required": ["blueprint_id", "name", "columns"],
        },
    },
    {
        "name": "dh_get_blueprint_custom_view",
        "description": "Get a specific custom view for a DataHub blueprint.",
        "input_schema": {"type": "object", "properties": {"blueprint_id": {"type": "string"}, "custom_view_id": {"type": "string"}}, "required": ["blueprint_id", "custom_view_id"]},
    },
    {"name": "dh_list_blueprint_types", "description": "List all available DataHub blueprint types.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "dh_get_blueprint_type_columns", "description": "Get column definitions for a DataHub blueprint type.", "input_schema": {"type": "object", "properties": {"type_id": {"type": "string"}}, "required": ["type_id"]}},
    # Job service
    {"name": "dh_list_jobs", "description": "List all DataHub jobs.", "input_schema": {"type": "object", "properties": {"page": {"type": "integer"}}, "required": []}},
    {
        "name": "dh_create_job",
        "description": "Create a new DataHub ingestion job. REQUIRES user confirmation before calling.",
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
    {"name": "dh_get_job", "description": "Get a DataHub job by ID.", "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]}},
    {
        "name": "dh_update_job",
        "description": "Update a DataHub job. REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}, "params": {"type": "object"}}, "required": ["job_id", "params"]},
    },
    # Template service
    {"name": "dh_list_templates", "description": "List all DataHub templates.", "input_schema": {"type": "object", "properties": {"page": {"type": "integer"}}, "required": []}},
    {
        "name": "dh_create_template",
        "description": "Create a new DataHub ingestion template. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "blueprint_id": {"type": "string"},
                "blueprint_version": {"type": "integer", "description": "Default 1."},
                "column_mappings": {
                    "type": "array",
                    "description": (
                        "Ordered column map: [{\"name\": \"account_code\", \"type\": \"string\", "
                        "\"blueprint_pos\": 0}, ...]. Use type 'currency' for money columns "
                        "('number' is rejected)."
                    ),
                    "items": {"type": "object"},
                },
                "delimiter": {"type": "string", "description": "Default ','."},
                "source_type": {"type": "string", "description": "Default 'DELIMITED'."},
                "offset": {"type": "integer", "description": "Header rows to skip. Default 1."},
                "ignore_blank": {"type": "boolean"},
            },
            "required": ["name", "blueprint_id", "column_mappings"],
        },
    },
    {"name": "dh_get_template", "description": "Get a DataHub template by ID.", "input_schema": {"type": "object", "properties": {"template_id": {"type": "string"}}, "required": ["template_id"]}},
    {
        "name": "dh_update_template",
        "description": "Update a DataHub template. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "template_id": {"type": "string"},
                "name": {"type": "string"},
                "column_mappings": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["template_id"],
        },
    },
    {"name": "dh_get_template_revisions", "description": "List all revisions of a DataHub template.", "input_schema": {"type": "object", "properties": {"template_id": {"type": "string"}}, "required": ["template_id"]}},
    {
        "name": "dh_get_template_revision",
        "description": "Get a specific revision of a DataHub template.",
        "input_schema": {"type": "object", "properties": {"template_id": {"type": "string"}, "revision_id": {"type": "string"}}, "required": ["template_id", "revision_id"]},
    },
    # Collection service (admin-level)
    {"name": "dh_list_collections_all", "description": "List all DataHub collections (admin view, not just published).", "input_schema": {"type": "object", "properties": {"page": {"type": "integer"}}, "required": []}},
    {
        "name": "dh_create_collection",
        "description": "Create a new DataHub collection. REQUIRES user confirmation before calling.",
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
            "required": ["name", "blueprint_id"],
        },
    },
    {"name": "dh_get_collection_by_id", "description": "Get a DataHub collection by ID (admin view).", "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]}},
    {
        "name": "dh_update_collection",
        "description": "Update a DataHub collection name or description. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "name": {"type": "string"}, "description": {"type": "string"}},
            "required": ["collection_id"],
        },
    },
    {"name": "dh_publish_collection", "description": "Publish a DataHub collection. REQUIRES user confirmation before calling.", "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]}},
    {"name": "dh_unpublish_collection", "description": "Unpublish a DataHub collection. REQUIRES user confirmation before calling.", "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]}},
    {"name": "dh_list_collection_versions", "description": "List all versions of a DataHub collection.", "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]}},
    {"name": "dh_delete_collection_latest_version", "description": "Delete the latest version of a DataHub collection. REQUIRES user confirmation before calling.", "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]}},
    {
        "name": "dh_get_collection_version",
        "description": "Get a specific version of a DataHub collection.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}, "version": {"type": "string"}}, "required": ["collection_id", "version"]},
    },
    {
        "name": "dh_get_collection_version_records",
        "description": "Get paginated records from a specific DataHub collection version.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "version": {"type": "string"}, "page": {"type": "integer"}},
            "required": ["collection_id", "version"],
        },
    },
    {"name": "dh_get_collection_recordsets", "description": "List recordsets (topic links) for a DataHub collection.", "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}}, "required": ["collection_id"]}},
    {
        "name": "dh_add_recordset_to_collection",
        "description": "Add a topic as a recordset to a DataHub collection. REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}, "topic_id": {"type": "string"}}, "required": ["collection_id", "topic_id"]},
    },
    {
        "name": "dh_remove_recordset_from_collection",
        "description": "Remove a recordset from a DataHub collection. REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}, "recordset_id": {"type": "string"}}, "required": ["collection_id", "recordset_id"]},
    },
    {
        "name": "dh_get_collection_associations",
        "description": "Get product associations for a DataHub collection version.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}, "version": {"type": "string"}}, "required": ["collection_id", "version"]},
    },
    {
        "name": "dh_create_collection_association",
        "description": "Create a product association for a DataHub collection version. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {"type": "string"},
                "version": {"type": "string"},
                "product": {"type": "string"},
                "external_id": {"type": "string"},
            },
            "required": ["collection_id", "version", "product", "external_id"],
        },
    },
    {
        "name": "dh_remove_collection_association",
        "description": "Remove a product association from a DataHub collection version. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"collection_id": {"type": "string"}, "version": {"type": "string"}, "external_id": {"type": "string"}},
            "required": ["collection_id", "version", "external_id"],
        },
    },
    {
        "name": "dh_download_collection_version",
        "description": "Download a specific version of a DataHub collection.",
        "input_schema": {"type": "object", "properties": {"collection_id": {"type": "string"}, "version": {"type": "string"}}, "required": ["collection_id", "version"]},
    },
]

HANDLERS: dict = {
    "dh_list_collections":        lambda args: dh_list_collections(**args),
    "dh_query_collections":       lambda args: dh_query_collections(**args),
    "dh_get_collection":          lambda args: dh_get_collection(**args),
    "dh_get_collection_results":  lambda args: dh_get_collection_results(**args),
    "dh_get_collection_records":  lambda args: dh_get_collection_records(**args),
    "dh_get_results_download_url": lambda args: dh_get_results_download_url(**args),
    "dh_list_ingestions":         lambda args: dh_list_ingestions(**args),
    "dh_get_ingestion":           lambda args: dh_get_ingestion(**args),
    "dh_delete_ingestion":        lambda args: dh_delete_ingestion(**args),
    "dh_list_files":              lambda args: dh_list_files(**args),
    "dh_add_file":                lambda args: dh_add_file(**args),
    "dh_get_file":                lambda args: dh_get_file(**args),
    "dh_upload_file":             lambda args: dh_upload_file(**args),
    "dh_list_integrations":       lambda args: dh_list_integrations(**args),
    "dh_get_integration":         lambda args: dh_get_integration(**args),
    "dh_list_extractions":        lambda args: dh_list_extractions(**args),
    "dh_create_extraction":       lambda args: dh_create_extraction(**args),
    "dh_get_extraction_status":   lambda args: dh_get_extraction_status(**args),
    "dh_list_topics":             lambda args: dh_list_topics(**args),
    "dh_get_topic":               lambda args: dh_get_topic(**args),
    "dh_get_topic_columns":       lambda args: dh_get_topic_columns(**args),
    "dh_get_topic_records":       lambda args: dh_get_topic_records(**args),
    "dh_download_topic":          lambda args: dh_download_topic(**args),
    "dh_get_topic_download_status": lambda args: dh_get_topic_download_status(**args),
    # Blueprint service
    "dh_list_blueprints":                 lambda args: dh_list_blueprints(**args),
    "dh_create_blueprint":                lambda args: dh_create_blueprint(**args),
    "dh_get_blueprint":                   lambda args: dh_get_blueprint(**args),
    "dh_update_blueprint":                lambda args: dh_update_blueprint(**args),
    "dh_get_blueprint_custom_views":      lambda args: dh_get_blueprint_custom_views(**args),
    "dh_create_blueprint_custom_view":    lambda args: dh_create_blueprint_custom_view(**args),
    "dh_get_blueprint_custom_view":       lambda args: dh_get_blueprint_custom_view(**args),
    "dh_list_blueprint_types":            lambda args: dh_list_blueprint_types(**args),
    "dh_get_blueprint_type_columns":      lambda args: dh_get_blueprint_type_columns(**args),
    # Job service
    "dh_list_jobs":                       lambda args: dh_list_jobs(**args),
    "dh_create_job":                      lambda args: dh_create_job(**args),
    "dh_get_job":                         lambda args: dh_get_job(**args),
    "dh_update_job":                      lambda args: dh_update_job(**args),
    # Template service
    "dh_list_templates":                  lambda args: dh_list_templates(**args),
    "dh_create_template":                 lambda args: dh_create_template(**args),
    "dh_get_template":                    lambda args: dh_get_template(**args),
    "dh_update_template":                 lambda args: dh_update_template(**args),
    "dh_get_template_revisions":          lambda args: dh_get_template_revisions(**args),
    "dh_get_template_revision":           lambda args: dh_get_template_revision(**args),
    # Collection service (admin-level)
    "dh_list_collections_all":            lambda args: dh_list_collections_all(**args),
    "dh_create_collection":               lambda args: dh_create_collection(**args),
    "dh_get_collection_by_id":            lambda args: dh_get_collection_by_id(**args),
    "dh_update_collection":               lambda args: dh_update_collection(**args),
    "dh_publish_collection":              lambda args: dh_publish_collection(**args),
    "dh_unpublish_collection":            lambda args: dh_unpublish_collection(**args),
    "dh_list_collection_versions":        lambda args: dh_list_collection_versions(**args),
    "dh_delete_collection_latest_version": lambda args: dh_delete_collection_latest_version(**args),
    "dh_get_collection_version":          lambda args: dh_get_collection_version(**args),
    "dh_get_collection_version_records":  lambda args: dh_get_collection_version_records(**args),
    "dh_get_collection_recordsets":       lambda args: dh_get_collection_recordsets(**args),
    "dh_add_recordset_to_collection":     lambda args: dh_add_recordset_to_collection(**args),
    "dh_remove_recordset_from_collection": lambda args: dh_remove_recordset_from_collection(**args),
    "dh_get_collection_associations":     lambda args: dh_get_collection_associations(**args),
    "dh_create_collection_association":   lambda args: dh_create_collection_association(**args),
    "dh_remove_collection_association":   lambda args: dh_remove_collection_association(**args),
    "dh_download_collection_version":     lambda args: dh_download_collection_version(**args),
}
