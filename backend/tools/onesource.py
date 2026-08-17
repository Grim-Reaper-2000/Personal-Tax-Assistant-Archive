"""
OneSource Corporate Tax (OCT) + Statutory Reporting connector.
"""

import time
import httpx
from typing import Any


class _PermDenied(Exception):
    """Raised by _oct_get/_oct_post/_sr_get when a 401/403 is received."""
    def __init__(self, tool_hint: str, status_code: int, body: str = ""):
        import tenant_config as _tc
        self.payload = _tc.permission_error_message(tool_hint, status_code, body)
        super().__init__(str(self.payload))


class _ContextRequired(Exception):
    """Raised before a Firm/client-scoped OCT call when client context is unresolved."""

    def __init__(self, message: str):
        self.payload = {
            "error": "missing_product_context",
            "product": "oct",
            "field": "client_manager.client_id",
            "message": message,
            "action_required": "Resolve or select the Client Manager client before calling OCT.",
        }
        super().__init__(message)


def _check_perm(resp: httpx.Response, tool_hint: str) -> None:
    """Call after a raw response to raise _PermDenied on 401/403."""
    if resp.status_code in (401, 403):
        raise _PermDenied(tool_hint, resp.status_code, resp.text[:200])


def _raise_with_detail(resp: httpx.Response) -> None:
    """Raise on error status, keeping the API's own error body in the message.

    (added 2026-08-06: the OCT helpers used bare resp.raise_for_status(), which
    throws away the response body. OneSource returns genuinely useful structured
    errors there - e.g. {"ErrorCode":"OCT-API-1008","MessageDetail":"Incorrect
    value for field JurisdictionId"} or [{"id":126,"description":"Please provide
    a valid ID for datasetId"}] - and callers were only ever shown
    "Client error '400 Bad Request'". The OSR helpers already did this; the OCT
    ones now match.)
    """
    if resp.is_success:
        return
    try:
        detail = resp.json()
    except Exception:
        detail = resp.text or "(empty body)"
    raise httpx.HTTPStatusError(
        f"HTTP {resp.status_code}: {detail}", request=resp.request, response=resp
    )


# Token caches
_oct_token: dict = {}
_sr_token: dict = {}


def _cfg(product: str = "oct") -> dict:
    import tenant_config as _tc
    t = _tc.get_product_tenant(product)
    # (fixed 2026-08-11) resolve via the shared generic-client_id/secret fallback
    # chain -- previously read t["osr_client_id"]/["osr_client_secret"] directly
    # with NO fallback at all, despite the tenant-form hint text promising
    # "blank = same as OCT". An OSR-only tenant with just the generic/OCT fields
    # filled in silently authenticated with empty credentials on every OSR call.
    oct_id, oct_secret = _tc.resolve_product_credentials(t, "oct")
    sr_id, sr_secret = _tc.resolve_product_credentials(t, "osr")
    return {
        "base":       t.get("base_url", "https://api-emea.onesourcetax.com"),
        "oct_id":     oct_id,
        "oct_secret": oct_secret,
        "oct_scope":  t.get("oct_scope", "urn:tr:onesource:auth:api:corporatetax"),
        "sr_id":      sr_id,
        "sr_secret":  sr_secret,
        "sr_scope":   t.get("osr_scope", "urn:tr:onesource:auth:api:statutory-reporting"),
    }


def _oct_datasets_path() -> str:
    """Return the documented OCT datasets resource path.

    Client Manager context belongs in the OAuth client scope, not in an invented
    ``clients/{id}`` OCT path segment. Every authoritative OCT datasets server is rooted at
    ``/corporate-tax/v1/datasets``.
    """
    return "datasets"


def _oct_client_scope_id(explicit_client_id: str | None = None) -> str:
    """Resolve the selected Client Manager client for OCT without guessing.

    The shared resolver stores its complete result in request-local state. Direct diagnostic
    callers may provide an explicit already-resolved Client Manager client ID. A legacy tenant
    marked Client-Manager-enabled must not silently fall back to a corporate OCT token when the
    resolver has not established a client.
    """
    if explicit_client_id:
        return str(explicit_client_id).strip()

    import request_context as _request_context
    import tenant_config as _tc

    resolved = _request_context.get_resolved_product_context("oct")
    if resolved:
        cm = resolved.get("client_manager") or {}
        mode = cm.get("mode", "unknown")
        client = cm.get("client") or {}
        client_id = client.get("id")
        if client_id:
            return str(client_id)
        if mode == "required":
            raise _ContextRequired(
                "OCT uses Client Manager in this resolved context, but no client is selected."
            )
        if mode in {"not_used", "supported"}:
            return ""

    surface = _request_context.get_structured_context()
    surface_cm = surface.get("client_manager") if isinstance(surface.get("client_manager"), dict) else {}
    surface_client = surface.get("client") if isinstance(surface.get("client"), dict) else {}
    client_id = surface_cm.get("client_id") or surface_client.get("client_manager_id")
    if client_id:
        return str(client_id)

    tenant = _tc.get_product_tenant("oct")
    profile = (tenant.get("product_capabilities") or {}).get("oct") or {}
    cm_profile = profile.get("client_manager") if isinstance(profile, dict) else {}
    cm_mode = cm_profile.get("mode") if isinstance(cm_profile, dict) else None
    legacy_cm_uncertain = (
        cm_mode in {None, "unknown"} and tenant.get("client_manager_enabled", False)
    )
    if cm_mode == "required" or legacy_cm_uncertain:
        raise _ContextRequired(
            "The OCT tenant may use Client Manager, but the request did not resolve its product capability and client context."
        )
    return ""


def _oct_effective_scope(explicit_client_id: str | None = None) -> tuple[str, str]:
    """Return ``(scope, client_id)`` for the current OCT operation."""
    product_scope = _cfg()["oct_scope"]
    client_id = _oct_client_scope_id(explicit_client_id)
    if not client_id:
        return product_scope, ""
    client_scope = f"urn:tr:onesourcetax:auth:client:{client_id}"
    # The token service accepts multiple scopes as a space-separated string.
    # A comma produces its RFC 7807 ``invalid-scope`` response before OCT is reached.
    return f"{product_scope} {client_scope}", client_id


def _oct_report_params(
    dataset_id: str = "",
    entity_id: str = "",
    purpose: str = "",
    from_date: str = "",
    to_date: str = "",
) -> list[dict]:
    """Build the `parameters` array for POST corporate-tax/v1/reports.

    (fixed 2026-08-06: the reports endpoint ONLY reads the `parameters` array
    described by ReportInput. Flat top-level keys such as `datasetId`, `dataset`,
    `entity`, `purpose`, `from date` are silently discarded - the server echoes
    back `"parameters": []` and runs the report completely unfiltered. Verified
    live against report 366: the flat body returned 1000 rows truncated from a
    total of 2468 spanning 14 unrelated datasets, and the requested dataset was
    NOT among them, so callers were getting zero or wrong rows. The parameters
    array returned exactly 64 rows for the one requested dataset.

    Values must be the dataset/entity UUIDs - passing a dataset *name* makes the
    run finish with status "Error".)
    """
    params: list[dict] = []
    if dataset_id:
        params.append({"name": "dataset", "value": str(dataset_id)})
    if entity_id:
        params.append({"name": "entity", "value": str(entity_id)})
    if purpose:
        params.append({"name": "purpose", "value": str(purpose)})
    if from_date:
        params.append({"name": "from date", "value": str(from_date)})
    if to_date:
        params.append({"name": "to date", "value": str(to_date)})
    return params


def _is_uuid(value: str) -> bool:
    import uuid as _uuid
    try:
        _uuid.UUID(str(value))
        return True
    except (ValueError, AttributeError, TypeError):
        return False


async def _oct_export_filter(dataset_id: str = "", entity_id: str = "") -> dict:
    """Translate dataset/entity UUIDs into the NAME filters exports/* actually honours.

    (fixed 2026-08-06: corporate-tax/v1/exports/notes and /exports/queries accept
    only the ExportNotesRequest schema, which has no id fields at all. Verified
    live: posting {"datasetid": <uuid>} returned byte-identical results to posting
    {} - 11 notes and 48 queries spanning every dataset in the tenant - so the
    "filter" was doing nothing and callers were shown other datasets' review
    notes. Posting {"dataSetName": "ACME Imports 2025"} correctly narrowed the
    queries result to 1 row for that dataset, and a bogus name returned 0.)

    Accepts either a UUID (looked up via the datasets endpoint) or a literal name.
    """
    flt: dict = {}
    if not dataset_id and not entity_id:
        return flt

    dataset = None
    if dataset_id and _is_uuid(dataset_id):
        try:
            dataset = await _oct_get(f"{_oct_datasets_path()}/{dataset_id}")
        except Exception:
            dataset = None
        if dataset and dataset.get("name"):
            flt["dataSetName"] = dataset["name"]
    elif dataset_id:
        flt["dataSetName"] = dataset_id

    if entity_id and _is_uuid(entity_id):
        name = ""
        if dataset:
            for ret in dataset.get("returns", []):
                ent = ret.get("entity", {}) or {}
                if str(ent.get("id", "")).lower() == str(entity_id).lower():
                    name = ent.get("name", "")
                    break
        if not name:
            try:
                ent = await _oct_get(f"entities/{entity_id}")
                name = (ent or {}).get("name", "")
            except Exception:
                name = ""
        if name:
            flt["entityName"] = name
    elif entity_id:
        flt["entityName"] = entity_id

    return flt


async def _fetch_token(client_id: str, client_secret: str, scope: str, base: str = "") -> str:
    """Fetch an OAuth token. `base` MUST be the base_url of the tenant the token is FOR.

    (fixed 2026-08-11 -- this used to do `cfg = _cfg()` internally, i.e. it ALWAYS built the
    token URL from the OCT tenant's base_url regardless of which product's token was being
    requested. Harmless while every product pointed at one EMEA tenant, but silently wrong the
    moment products are split across regions: with OCT on EMEA and OSR on AMER, the OSR token
    request went to api-emea.onesourcetax.com using AMER credentials -- wrong host, and the
    resulting failure would look like bad credentials rather than a routing bug. Callers now
    pass their own resolved base explicitly.)
    """
    token_url = f"{base or _cfg()['base']}/oauth2/v1/token"
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            token_url,
            data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret, "scopes": scope},
            timeout=15,
        )
        _raise_with_detail(resp)
        result = resp.json()
    return result.get("token") or result.get("access_token")


async def _get_oct_token(client_manager_client_id: str | None = None) -> str:
    now = time.time()
    cfg = _cfg()
    effective_scope, resolved_client_id = _oct_effective_scope(client_manager_client_id)
    # Cache key includes the BASE as well as the client_id (2026-08-11): the same credentials
    # could legitimately be pointed at a different region after a tenant switch, and a cache
    # keyed on client_id alone would keep serving a token minted against the old host.
    cache_key = (cfg["oct_id"], cfg["base"], effective_scope)
    if (
        _oct_token.get("value")
        and _oct_token.get("expires_at", 0) > now + 60
        and _oct_token.get("key") == cache_key
    ):
        return _oct_token["value"]
    token = await _fetch_token(cfg["oct_id"], cfg["oct_secret"], effective_scope, base=cfg["base"])
    _oct_token.update({
        "value": token,
        "expires_at": now + 1799,
        "key": cache_key,
        "client_manager_client_id": resolved_client_id or None,
    })
    return token


async def _get_sr_token() -> str:
    now = time.time()
    cfg = _cfg("osr")
    cache_key = (cfg["sr_id"], cfg["base"])
    if (
        _sr_token.get("value")
        and _sr_token.get("expires_at", 0) > now + 60
        and _sr_token.get("key") == cache_key
    ):
        return _sr_token["value"]
    token = await _fetch_token(cfg["sr_id"], cfg["sr_secret"], cfg["sr_scope"], base=cfg["base"])
    _sr_token.update({"value": token, "expires_at": now + 1799, "key": cache_key})
    return token


async def _oct_get(
    path: str,
    params: dict | None = None,
    client_manager_client_id: str | None = None,
) -> Any:
    token = await _get_oct_token(client_manager_client_id)
    base = _cfg()["base"]
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{base}/corporate-tax/v1/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params=params or {},
            timeout=20,
        )
        _check_perm(resp, path)
        _raise_with_detail(resp)
        return resp.json()


async def _oct_post(path: str, body: dict) -> Any:
    token = await _get_oct_token()
    base = _cfg()["base"]
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{base}/corporate-tax/v1/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
            json=body,
            timeout=30,
        )
        _check_perm(resp, path)
        _raise_with_detail(resp)
        return resp.json()


async def _oct_post_with_params(path: str, body: dict, params: dict) -> Any:
    """POST to OCT with a JSON body AND query-string parameters.

    (added 2026-08-06: several OCT endpoints - notably datasets/sheet-exists and
    datasets/queue-a-package - take their workbookId from the query string even
    though the published spec describes it as a body or path parameter.)
    """
    token = await _get_oct_token()
    base = _cfg()["base"]
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{base}/corporate-tax/v1/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
            params=params or {},
            json=body,
            timeout=30,
        )
        _check_perm(resp, path)
        _raise_with_detail(resp)
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _oct_put(path: str, body: dict) -> Any:
    """PUT to OCT with a JSON body."""
    token = await _get_oct_token()
    base = _cfg()["base"]
    async with httpx.AsyncClient() as client:
        resp = await client.put(
            f"{base}/corporate-tax/v1/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
            json=body,
            timeout=30,
        )
        _check_perm(resp, path)
        _raise_with_detail(resp)
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _oct_delete(path: str, params: dict | None = None) -> Any:
    """DELETE to OCT (no body)."""
    token = await _get_oct_token()
    base = _cfg()["base"]
    async with httpx.AsyncClient() as client:
        resp = await client.delete(
            f"{base}/corporate-tax/v1/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params=params or {},
            timeout=20,
        )
        _check_perm(resp, path)
        _raise_with_detail(resp)
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _sr_get(path: str, params: dict | None = None) -> Any:
    token = await _get_sr_token()
    base = _cfg("osr")["base"]
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{base}/statutory-reporting/v1/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params=params or {},
            timeout=20,
        )
        _check_perm(resp, path)
        if not resp.is_success:
            try:
                detail = resp.json()
            except Exception:
                detail = resp.text or "(empty body)"
            raise httpx.HTTPStatusError(
                f"HTTP {resp.status_code}: {detail}",
                request=resp.request,
                response=resp,
            )
        return resp.json()


async def _sr_post(path: str, body: Any) -> Any:
    token = await _get_sr_token()
    base = _cfg("osr")["base"]
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{base}/statutory-reporting/v1/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
            json=body,
            timeout=30,
        )
        _check_perm(resp, path)
        if not resp.is_success:
            try:
                detail = resp.json()
            except Exception:
                detail = resp.text or "(empty body)"
            raise httpx.HTTPStatusError(
                f"HTTP {resp.status_code}: {detail}",
                request=resp.request,
                response=resp,
            )
        try:
            payload = resp.json()
            # Canonical OSR bulk endpoints use 207 Multi-Status for mixed
            # per-item outcomes. Preserve that transport fact without changing
            # ordinary 2xx response shapes so capability wrappers can surface it.
            if resp.status_code == 207:
                if isinstance(payload, dict):
                    payload = dict(payload)
                    payload["_http_status"] = 207
                    return payload
                return {"_http_status": 207, "items": payload}
            return payload
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _sr_post_with_accept(path: str, body: dict, accept: str) -> Any:
    """POST to OSR with a custom Accept header (used for report generation)."""
    token = await _get_sr_token()
    base = _cfg("osr")["base"]
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{base}/statutory-reporting/v1/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": accept, "Content-Type": "application/json"},
            json=body,
            timeout=60,
        )
        _check_perm(resp, path)
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"status": resp.status_code, "content_type": resp.headers.get("Content-Type", ""), "body_length": len(resp.content)}


async def _sr_delete(path: str) -> Any:
    token = await _get_sr_token()
    base = _cfg("osr")["base"]
    async with httpx.AsyncClient() as client:
        resp = await client.delete(
            f"{base}/statutory-reporting/v1/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            timeout=20,
        )
        _check_perm(resp, path)
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _sr_delete_with_body(path: str, body: Any) -> Any:
    """DELETE to OSR with a JSON request body (e.g. bulk account deletion)."""
    token = await _get_sr_token()
    base = _cfg("osr")["base"]
    async with httpx.AsyncClient() as client:
        resp = await client.request(
            "DELETE",
            f"{base}/statutory-reporting/v1/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
            json=body,
            timeout=20,
        )
        _check_perm(resp, path)
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _sr_put(path: str, body: Any) -> Any:
    """PUT to OSR with a JSON body."""
    token = await _get_sr_token()
    base = _cfg("osr")["base"]
    async with httpx.AsyncClient() as client:
        resp = await client.put(
            f"{base}/statutory-reporting/v1/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
            json=body,
            timeout=30,
        )
        _check_perm(resp, path)
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _sr_get_with_accept(path: str, accept: str) -> Any:
    """GET from OSR with a custom Accept header (used for report downloads)."""
    token = await _get_sr_token()
    base = _cfg("osr")["base"]
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{base}/statutory-reporting/v1/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": accept},
            timeout=30,
        )
        _check_perm(resp, path)
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"status": resp.status_code, "content_type": resp.headers.get("Content-Type", ""), "body_length": len(resp.content)}


# -- Public functions ----------------------------------------------------------

async def oct_get_datasets(
    search: str | None = None,
    client_manager_client_id: str | None = None,
    tax_purpose: str | None = None,
    year: int | str | None = None,
) -> dict:
    try:
        # Use the datasets endpoint which returns real entity/return data
        result = await _oct_get(
            _oct_datasets_path(), client_manager_client_id=client_manager_client_id
        )
        items = result if isinstance(result, list) else result.get("items", [])
        if search:
            s = search.lower()
            items = [d for d in items if s in d.get("name", "").lower()]
        if tax_purpose and str(tax_purpose).strip().lower() != "all":
            wanted_purpose = str(tax_purpose).strip().casefold()
            def _purpose(item: dict) -> str:
                value = item.get("purpose", "")
                if isinstance(value, dict):
                    value = value.get("name") or value.get("label") or value.get("value") or ""
                return str(value).strip().casefold()
            items = [item for item in items if _purpose(item) == wanted_purpose]
        if year not in (None, "", 0, "all", "All"):
            items = [item for item in items if str(item.get("year", "")) == str(year)]
        return items
    except _PermDenied as e:
        return e.payload
    except _ContextRequired as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_dataset(dataset_id: str) -> dict:
    """Get full details for one dataset including all return information."""
    try:
        return await _oct_get(f"{_oct_datasets_path()}/{dataset_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_sheet_data(dataset_id: str, entity_id: str, sheet_names: list[str] | None = None) -> dict:
    """
    Read computed values directly from OneSource calculation sheets.
    Endpoint: POST /corporate-tax/v1/datasets/{dataset_id}/entities/{entity_id}/sheet-data
    sheet_names: sheet code/name filters e.g. ["D4", "Income statement"]. Omit for all sheets.

    entity_id MUST be the ENTITY id (returns[].entity.id), NOT the return id (returns[].id).

    (fixed 2026-08-10, live-verified) This function previously called
    `GET /corporate-tax/v2/{datasets}/{dataset_id}/returns/{entity_id}/sheet-data`, which was
    wrong in four ways at once and 404'd on every single call since it was written:
      - GET, where the endpoint is a POST (spec: DataSets_GetCalculationSheetData)
      - v2, where the resource is under v1
      - /returns/, where the path segment is /entities/
      - and it was being passed a RETURN id by callers
    Proved live against ACME Imports 2025 (dataset d677ad3b-..., return 6c756cfc-...,
    entity 06e29b84-...): the v2/returns GET 404s for BOTH ids, while the v1/entities POST
    returns 133 real sheets -- but ONLY when given the entity id; the return id 404s. The
    entity-vs-return id distinction is the part that hid this for so long, because a 404 read
    like "endpoint gone" rather than "wrong identifier".

    Because this always failed, anything that relied on it has never had OCT sheet data:
    notably osr_oct_line_reconciliation and osr_oct_otp_line_reconciliation, which reported the
    OCT side as a data gap rather than a wrong figure (correct by design, but not delivering).
    """
    try:
        base = _cfg()["base"]
        token = await _get_oct_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        # Sheet filtering is applied client-side below. (RE-CONFIRMED 2026-08-10 by direct
        # measurement -- do not "optimise" this by passing sheetNames server-side: sending
        # {"sheetNames": ["D10"]} for a sheet that definitely exists returns ZERO sheets, so the
        # server-side filter does not work with the names this API itself reports. An attempt to
        # pass names through was tried and reverted the same day; it broke every lookup with
        # "No sheet matched". Timing is also NOT a reason to try: unfiltered is ~6s on a real
        # 129-sheet calculation when OCT is healthy. A one-off 91s measurement that motivated the
        # original change turned out to be OCT itself degraded -- the same window in which every
        # sheet-data call was returning HTTP 500 with an empty body -- not the request shape.)
        body = {"sheetNames": []}
        # Generous ceiling: ~6s healthy, but OCT can degrade badly under load (91s+ observed).
        _timeout = 150

        async with httpx.AsyncClient() as client:
            url = f"{base}/corporate-tax/v1/{_oct_datasets_path()}/{dataset_id}/entities/{entity_id}/sheet-data"
            resp = await client.post(url, json=body, headers=headers, timeout=_timeout)
            # Spec-literal fallback without the /datasets/ prefix - same pattern as
            # oct_get_sheets, which is the sibling call this was reconciled against.
            if resp.status_code == 404:
                url2 = f"{base}/corporate-tax/v1/{dataset_id}/entities/{entity_id}/sheet-data"
                resp = await client.post(url2, json=body, headers=headers, timeout=_timeout)
            resp.raise_for_status()
            data = resp.json()

        # v2 response: may be a list directly, or wrapped in sheetData / sheets key
        if isinstance(data, list):
            all_sheets = data
        elif isinstance(data, dict):
            all_sheets = (
                data.get("sheetData")
                or data.get("sheets")
                or data.get("items")
                or []
            )
        else:
            all_sheets = []

        # If no specific sheets requested, return summary of available sheets
        if not sheet_names:
            return {
                "dataset_id": dataset_id,
                "entity_id": entity_id,
                "available_sheets": [
                    {
                        "name": s.get("name") or s.get("sheetName", ""),
                        "description": s.get("description") or s.get("sheetTitle", ""),
                    }
                    for s in all_sheets
                ],
                "total": len(all_sheets),
            }

        # Filter to requested sheets - match by name or description substring
        requested_lower = [n.lower() for n in sheet_names]
        matched = []
        for sheet in all_sheets:
            sname = (sheet.get("name") or sheet.get("sheetName", "")).lower()
            sdesc = (sheet.get("description") or sheet.get("sheetTitle", "")).lower()
            if any(r == sname or r in sname or r in sdesc for r in requested_lower):
                # Extract rows with at least one non-empty cell
                rows = []
                for row in sheet.get("rowData") or sheet.get("rows") or []:
                    cells = row.get("columnData") or row.get("cells") or []
                    vals = [
                        c.get("value") or c.get("displayValue", "")
                        for c in cells
                        if (c.get("value") or c.get("displayValue", "")) not in [None, "", "N/A"]
                    ]
                    if vals:
                        rows.append(vals)
                matched.append({
                    "sheet": sheet.get("name") or sheet.get("sheetName", ""),
                    "description": sheet.get("description") or sheet.get("sheetTitle", ""),
                    "rows": rows[:50],
                })

        return {
            "dataset_id": dataset_id,
            "entity_id": entity_id,
            "sheets": matched,
            "not_found": [
                n for n in sheet_names
                if not any(
                    n.lower() in (s.get("name") or s.get("sheetName", "")).lower()
                    or n.lower() in (s.get("description") or s.get("sheetTitle", "")).lower()
                    for s in all_sheets
                )
            ],
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_computation_data(dataset_id: str, description_filter: str | None = None, prior_year_dataset_id: str | None = None) -> dict:
    """
    Run the Computation Reconciliation report (366) for a UK Corporate Tax dataset.
    Returns all line items with description, current amount, and difference.
    Optionally filter by description keyword (e.g. 'legal', 'depreciation', 'entertaining').
    Optionally provide a prior year dataset ID for year-on-year comparison.
    This is the correct report for UK tax computation analysis questions.

    (fixed 2026-08-06: was POSTing a flat {"id":366,"datasetId":...} body. The
    reports endpoint ignores flat keys entirely, so the report ran unfiltered and
    its 1000-row truncated response frequently did not contain the requested
    dataset at all - this tool returned an empty item list for real datasets. Now
    sends the ReportInput `parameters` array via _oct_report_params.)
    """
    import asyncio

    async def run_366(ds_id: str, ds_meta: dict) -> list:
        base = _cfg()["base"]
        token = await _get_oct_token()
        h_json = {"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}
        h = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

        body = {"id": 366, "parameters": _oct_report_params(
            dataset_id=ds_id,
            purpose=ds_meta.get("purpose", "") or "",
            from_date=ds_meta.get("startDate", "") or "",
            to_date=ds_meta.get("endDate", "") or "",
        )}
        async with httpx.AsyncClient() as client:
            r = await client.post(f"{base}/corporate-tax/v1/reports",
                headers=h_json, json=body, timeout=20)
            r.raise_for_status()
            run_id = r.json().get("runId")

        for _ in range(15):
            await asyncio.sleep(3)
            async with httpx.AsyncClient() as client:
                r2 = await client.get(f"{base}/corporate-tax/v1/reports/{run_id}", headers=h, timeout=15)
                r2.raise_for_status()
                data = r2.json()
            if data.get("status") == "Ready":
                items = data.get("items", [])
                # Filter to this specific dataset by name (most reliable)
                ds_name = ds_meta.get("name", "")
                entity_name = ""
                year = ds_meta.get("year")
                for ret in ds_meta.get("returns", []):
                    entity_name = ret.get("entity", {}).get("name", "") or entity_name

                filtered = []
                for item in items:
                    item_ds = item.get("datasetname", "")
                    item_entity = item.get("entityname", "")
                    item_year = str(item.get("datasetyear", ""))
                    # Primary: match by dataset name
                    if ds_name and ds_name.lower() in item_ds.lower():
                        filtered.append(item)
                        continue
                    # Fallback: match by entity + year
                    if (entity_name and entity_name.lower() in item_entity.lower() and
                            year and str(year) == item_year):
                        filtered.append(item)
                # The server now filters by dataset id, so the name-based pass above
                # is only a safety net - never let it swallow a correct result set.
                return filtered or items
            elif data.get("status") not in ["InProgress", "Queued", None]:
                return []
        return []

    try:
        # Fetch metadata for current dataset
        dataset = await _oct_get(f"{_oct_datasets_path()}/{dataset_id}")

        # Run report 366 for current year
        items = await run_366(dataset_id, dataset)

        # Apply description filter
        if description_filter:
            df = description_filter.lower()
            # Split into individual words for flexible matching
            df_words = [w for w in df.split() if len(w) > 2]
            def matches_filter(item):
                searchable = " ".join([
                    str(item.get("description") or ""),
                    str(item.get("subcategory") or ""),
                    str(item.get("category") or ""),
                    str(item.get("tag") or ""),
                    str(item.get("sheettitle") or ""),
                ]).lower()
                # Match if any word from the filter appears in any field
                return any(w in searchable for w in df_words)
            items = [i for i in items if matches_filter(i)]

        def clean(item):
            return {
                "description": item.get("description", ""),
                "category": item.get("category", ""),
                "subcategory": item.get("subcategory", ""),
                "current": item.get("current") or item.get("amount"),
                "difference": item.get("difference") or item.get("adjustments"),
                "year": item.get("datasetyear"),
                "entity": item.get("entityname", ""),
            }

        cleaned = [clean(i) for i in items if (i.get("current") or i.get("amount") or i.get("difference") or i.get("adjustments"))]

        result = {
            "report": "Computation Reconciliation (366)",
            "entity": dataset.get("returns", [{}])[0].get("entity", {}).get("name", "") if dataset.get("returns") else "",
            "dataset": dataset.get("name"),
            "year": dataset.get("year"),
            "total_items": len(cleaned),
            "items": cleaned,
        }

        # Prior year comparison
        if prior_year_dataset_id:
            prior_ds = await _oct_get(f"{_oct_datasets_path()}/{prior_year_dataset_id}")
            prior_items = await run_366(prior_year_dataset_id, prior_ds)

            if description_filter:
                df = description_filter.lower()
                df_words = [w for w in df.split() if len(w) > 2]
                prior_items = [i for i in prior_items if any(
                    w in " ".join([str(i.get("description") or ""), str(i.get("subcategory") or ""), str(i.get("category") or ""), str(i.get("tag") or "")]).lower()
                    for w in df_words
                )]

            prior_cleaned = [clean(i) for i in prior_items if (i.get("current") or i.get("amount") or i.get("difference") or i.get("adjustments"))]

            result["prior_year"] = {
                "dataset": prior_ds.get("name"),
                "year": prior_ds.get("year"),
                "items": prior_cleaned,
            }

            # YoY comparison by description
            curr_by_desc = {i["description"]: i["current"] for i in cleaned if i.get("description") and i.get("current")}
            prior_by_desc = {i["description"]: i["current"] for i in prior_cleaned if i.get("description") and i.get("current")}
            all_descs = sorted(set(list(curr_by_desc.keys()) + list(prior_by_desc.keys())))

            yoy = []
            for desc in all_descs:
                try:
                    curr = float(curr_by_desc.get(desc) or 0)
                    prior = float(prior_by_desc.get(desc) or 0)
                    change = curr - prior
                    pct = round(change / prior * 100, 1) if prior else None
                    yoy.append({"description": desc, "current": curr, "prior": prior, "change": change, "change_pct": pct})
                except (TypeError, ValueError):
                    pass

            result["year_on_year"] = yoy

        return result

    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_accounts_analysis(dataset_id: str, category_filter: str | None = None, prior_year_dataset_id: str | None = None) -> dict:
    """
    Run the Adjustment of Profit report (353) against a dataset and return
    line items grouped by sheet/category with current and prior year amounts.
    Optionally filter to a specific category (e.g. 'legal', 'admin', 'depreciation').
    If prior_year_dataset_id is provided, also runs against that dataset for YoY comparison.
    Returns items with description, tag, sheettitle, amount, adjustments and flags anything notable.

    (fixed 2026-08-06: was POSTing a flat {"id":353,"datasetId":...} body, which the
    reports endpoint silently ignores - the report ran unfiltered across every
    dataset and was truncated at 1000 rows. Now sends the ReportInput `parameters`
    array via _oct_report_params.)
    """
    import asyncio

    async def run_report_353(ds_id: str, ds_meta: dict | None = None) -> list:
        base = _cfg()["base"]
        token = await _get_oct_token()
        h = {"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}
        meta = ds_meta or {}
        body = {"id": 353, "parameters": _oct_report_params(
            dataset_id=ds_id,
            purpose=meta.get("purpose", "") or "",
            from_date=meta.get("startDate", "") or "",
            to_date=meta.get("endDate", "") or "",
        )}
        async with httpx.AsyncClient() as client:
            r = await client.post(f"{base}/corporate-tax/v1/reports",
                headers=h, json=body, timeout=20)
            r.raise_for_status()
            run_id = r.json().get("runId")

        for _ in range(15):
            await asyncio.sleep(3)
            async with httpx.AsyncClient() as client:
                r2 = await client.get(f"{base}/corporate-tax/v1/reports/{run_id}",
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}, timeout=15)
                r2.raise_for_status()
                data = r2.json()
            if data.get("status") == "Ready":
                return data.get("items", [])
            elif data.get("status") not in ["InProgress", "Queued", None]:
                return []
        return []

    try:
        # Get dataset metadata for entity name and year
        dataset = await _oct_get(f"{_oct_datasets_path()}/{dataset_id}")
        entity_name = ""
        for ret in dataset.get("returns", []):
            entity_name = ret.get("entity", {}).get("name", "") or entity_name

        # Run current year
        items = await run_report_353(dataset_id, dataset)

        # Filter to this dataset's entity (safety net only - the server already
        # filters by dataset id, so never let this drop a correct result set)
        if entity_name:
            en = entity_name.lower()
            narrowed = [i for i in items if en in i.get("entityname", "").lower() or
                        dataset.get("year") == i.get("datasetyear")]
            items = narrowed or items

        # Filter by category if specified
        if category_filter:
            cf = category_filter.lower()
            items = [i for i in items if
                     cf in i.get("sheettitle", "").lower() or
                     cf in i.get("tag", "").lower() or
                     cf in i.get("category", "").lower() or
                     cf in i.get("subcategory", "").lower()]

        # Clean and summarise
        def clean(item):
            return {
                "sheet": item.get("sheettitle") or item.get("sheetname", ""),
                "category": item.get("category", ""),
                "tag": item.get("tag", ""),
                "amount": item.get("amount"),
                "adjustments": item.get("adjustments"),
                "business": item.get("business", ""),
                "year": item.get("datasetyear"),
            }

        cleaned = [clean(i) for i in items if i.get("amount") or i.get("adjustments")]

        result = {
            "entity": entity_name,
            "dataset": dataset.get("name"),
            "year": dataset.get("year"),
            "item_count": len(cleaned),
            "items": cleaned,
        }

        # Prior year comparison
        if prior_year_dataset_id:
            prior_ds = await _oct_get(f"{_oct_datasets_path()}/{prior_year_dataset_id}")
            prior_items = await run_report_353(prior_year_dataset_id, prior_ds)
            if entity_name:
                narrowed = [i for i in prior_items if entity_name.lower() in i.get("entityname", "").lower()]
                prior_items = narrowed or prior_items
            if category_filter:
                cf = category_filter.lower()
                prior_items = [i for i in prior_items if
                               cf in i.get("sheettitle", "").lower() or
                               cf in i.get("tag", "").lower() or
                               cf in i.get("category", "").lower()]

            result["prior_year"] = {
                "dataset": prior_ds.get("name"),
                "year": prior_ds.get("year"),
                "item_count": len(prior_items),
                "items": [clean(i) for i in prior_items if i.get("amount") or i.get("adjustments")],
            }

            # Compute YoY totals by sheet/tag
            def total_by_tag(item_list):
                totals = {}
                for i in item_list:
                    key = i.get("tag") or i.get("sheet") or "Other"
                    amt = float(i.get("amount") or 0)
                    totals[key] = totals.get(key, 0) + amt
                return totals

            curr_totals = total_by_tag(cleaned)
            prior_totals = total_by_tag(result["prior_year"]["items"])
            all_tags = set(list(curr_totals.keys()) + list(prior_totals.keys()))

            yoy = []
            for tag in sorted(all_tags):
                curr = curr_totals.get(tag, 0)
                prior = prior_totals.get(tag, 0)
                change = curr - prior
                pct = round((change / prior * 100), 1) if prior else None
                yoy.append({"tag": tag, "current": curr, "prior": prior, "change": change, "change_pct": pct})

            result["year_on_year"] = yoy

        return result

    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_list_journals(dataset_id: str) -> dict:
    """List all journals (imports) for a dataset with full detail for display as cards."""
    try:
        result = await _oct_get(f"imports/datasets/{dataset_id}/journals")
        items = result.get("items", []) if isinstance(result, dict) else result
        return {
            "dataset_id": dataset_id,
            "journal_count": len(items),
            "journals": [
                {
                    "id": j.get("id"),
                    "reference": j.get("referenceNumber"),
                    "description": j.get("description"),
                    "import_type": j.get("importType"),
                    "line_count": j.get("lineItemsCount", j.get("lineCount")),
                    "is_appended": j.get("isAppended", False),
                    "entity_name": j.get("entityName"),
                    "entity_short_name": j.get("entityShortName"),
                    "entity_identifier": j.get("entityIdentifier"),
                    "entity_id": j.get("entityId"),
                    "return_id": j.get("returnId"),
                    "dataset_name": j.get("datasetName"),
                    "year": j.get("year"),
                    "period": j.get("period"),
                    "start_date": j.get("startDate"),
                    "end_date": j.get("endDate"),
                    "created_by": j.get("createdBy"),
                    "created_date": j.get("createdDate"),
                    "last_updated_by": j.get("lastUpdatedBy"),
                    "last_update_date": j.get("lastUpdateDate"),
                }
                for j in items
            ]
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_delete_all_journals(dataset_id: str) -> dict:
    """Delete ALL journals for a dataset in one call - use for demo reset to clear all imported data."""
    try:
        base = _cfg()["base"]
        token = await _get_oct_token()
        async with httpx.AsyncClient() as client:
            resp = await client.delete(
                f"{base}/corporate-tax/v1/imports/datasets/{dataset_id}/journals",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                timeout=20,
            )
            if resp.status_code in [200, 204]:
                return {"success": True, "message": "All journals deleted successfully. All imported data has been cleared."}
            data = resp.json() if resp.text else {}
            return {"success": False, "error": data.get("Message", f"HTTP {resp.status_code}"), "detail": data.get("MessageDetail", "")}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"success": False, "error": str(e)}


async def oct_delete_journal(dataset_id: str, journal_id: str) -> dict:
    """
    Attempt to delete a journal. May fail if the associated calculation is locked
    or if the API credentials have read-only access to the calculation.
    Returns success or the specific error message from OneSource.

    (checked 2026-08-06, NOT a bug: the audit claimed the OCT-API-5017 check
    should read a lower-case `errorCode`. The DEPLOYED API returns capitalised
    `ErrorCode`, exactly as checked here - confirmed by a live delete of a
    non-existent journal, which returned
    {"Message":"Journal cannot be deleted.","ErrorCode":"OCT-API-5017",
    "MessageDetail":"Error occurred."}. Every other OCT error body observed today
    uses the same capitalised form. Only the comment below was wrong: the blocked
    response arrives as HTTP 500, not 200.)
    """
    try:
        base = _cfg()["base"]
        token = await _get_oct_token()
        async with httpx.AsyncClient() as client:
            resp = await client.delete(
                f"{base}/corporate-tax/v1/imports/datasets/{dataset_id}/journals/{journal_id}",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                timeout=15,
            )
            if resp.status_code == 204 or (resp.status_code == 200 and not resp.text):
                return {"success": True, "journal_id": journal_id, "message": "Journal deleted successfully."}
            data = resp.json()
            # OCT returns HTTP 500 with a structured error body when deletion is blocked
            if data.get("ErrorCode") == "OCT-API-5017":
                return {
                    "success": False,
                    "journal_id": journal_id,
                    "error": "Cannot delete - the calculation linked to this journal is locked or you have read-only access.",
                    "detail": data.get("MessageDetail", ""),
                    "suggestion": "In the OneSource UI, open the calculation, ensure it is checked out to you (Exclusively Editing), then retry deletion.",
                }
            return {"success": False, "journal_id": journal_id, "error": data.get("Message", str(data))}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"success": False, "error": str(e)}


async def oct_add_sheet_note(dataset_id: str, entity_id: str, sheet_id: str, text: str, roll_forward: bool = True) -> dict:
    """Add a note to an OCT sheet. Attach to the whole sheet (no rowId/columnId needed).
    sheet_id: UUID of the sheet from oct_get_sheets().
    text: The note content.
    roll_forward: whether to carry the note forward to next year (default True).
    Endpoint: POST /corporate-tax/v1/datasets/{datasetid}/entities/{entityid}/sheets/{sheetid}/notes
    """
    try:
        base = _cfg()["base"]
        token = await _get_oct_token()
        body = {"text": text, "location": "sheet", "shouldRollForward": roll_forward}
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{base}/corporate-tax/v1/datasets/{dataset_id}/entities/{entity_id}/sheets/{sheet_id}/notes",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=body,
            )
            if not resp.is_success:
                return {"success": False, "status": resp.status_code, "error": resp.text[:300]}
            try:
                return {"success": True, "result": resp.json()}
            except Exception:
                return {"success": True, "status": resp.status_code}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"success": False, "error": str(e)}


async def oct_add_sheet_query(dataset_id: str, entity_id: str, sheet_id: str, text: str) -> dict:
    """Add a review query to an OCT sheet.
    sheet_id: UUID of the sheet from oct_get_sheets().
    text: The query text â€” appears as an open query for the reviewer to resolve.
    Endpoint: POST /corporate-tax/v1/datasets/{datasetid}/entities/{entityid}/sheets/{sheetid}/query
    """
    try:
        base = _cfg()["base"]
        token = await _get_oct_token()
        body = {"text": text, "location": "sheet", "shouldRollForward": False}
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{base}/corporate-tax/v1/datasets/{dataset_id}/entities/{entity_id}/sheets/{sheet_id}/query",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=body,
            )
            if not resp.is_success:
                return {"success": False, "status": resp.status_code, "error": resp.text[:300]}
            try:
                return {"success": True, "result": resp.json()}
            except Exception:
                return {"success": True, "status": resp.status_code}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"success": False, "error": str(e)}


async def oct_get_sheets(dataset_id: str, entity_id: str) -> dict:
    """List all sheets in an OCT calculation with their UUIDs.
    Required for oct_add_sheet_note and oct_add_sheet_query.
    Uses Datasets API: POST /corporate-tax/v1/{datasetid}/entities/{entityid}/sheet-data
    Returns sheet names and IDs so callers can find the C1 Additions Analysis sheet ID.
    """
    import logging
    try:
        base = _cfg()["base"]
        token = await _get_oct_token()
        # Try two URL patterns â€” the spec is inconsistent about /datasets/ prefix
        # Primary: matches the notes/query endpoint pattern (confirmed working)
        url = f"{base}/corporate-tax/v1/datasets/{dataset_id}/entities/{entity_id}/sheet-data"
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                url,
                json={"sheetNames": []},
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
            )
            # Fallback: spec-literal path without /datasets/ prefix
            if resp.status_code == 404:
                url2 = f"{base}/corporate-tax/v1/{dataset_id}/entities/{entity_id}/sheet-data"
                resp = await client.post(
                    url2, json={"sheetNames": []},
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
                )
                logging.warning(f"[oct_get_sheets] fallback url {url2} â†’ {resp.status_code}")
            logging.warning(f"[oct_get_sheets] {resp.status_code} from {url} â€” body[:300]: {resp.text[:300]}")
            if not resp.is_success:
                return {"error": f"{resp.status_code}: {resp.text[:300]}"}
            data = resp.json()
        # Response schema: CalculationSheetdataResponse â†’ .sheetData[] â†’ SheetData {id, name, rowData[]}
        sheets_raw = data.get("sheetData") or data.get("sheets") or (data if isinstance(data, list) else [])
        sheets = [
            {"id": s.get("id") or s.get("sheetId", ""), "name": s.get("name") or s.get("sheetName", "")}
            for s in sheets_raw if s.get("id") or s.get("sheetId")
        ]
        logging.warning(f"[oct_get_sheets] found {len(sheets)} sheets: {[s['name'] for s in sheets[:10]]}")
        return {"sheets": sheets, "_raw_keys": list(data.keys()) if isinstance(data, dict) else []}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        import traceback
        logging.warning(f"[oct_get_sheets] exception: {traceback.format_exc()}")
        return {"error": str(e)}


async def oct_get_return_status(dataset_id: str) -> dict:
    """
    Get the workflow/filing status of all returns within a dataset.
    Returns status (Draft, Reviewed, Approved, Filed etc.) and efiling status for each return.
    This is the correct way to check computation/return status - not a report.
    """
    try:
        dataset = await _oct_get(f"{_oct_datasets_path()}/{dataset_id}")
        if "error" in dataset:
            return dataset

        returns = dataset.get("returns", [])
        if not returns:
            return {"dataset_id": dataset_id, "dataset_name": dataset.get("name"), "returns": [], "message": "No returns found in this dataset"}

        result = {
            "dataset_name": dataset.get("name"),
            "year": dataset.get("year"),
            "purpose": dataset.get("purpose"),
            "returns": []
        }

        for ret in returns:
            result["returns"].append({
                "return_name": ret.get("name"),
                "status": ret.get("status"),
                "efiling_status": ret.get("efilingStatus"),
                "jurisdiction": ret.get("jurisdiction", {}).get("name"),
                "entity": ret.get("entity", {}).get("name"),
                "period_start": ret.get("startDate"),
                "period_end": ret.get("endDate"),
                "last_updated": ret.get("lastUpdateDate"),
                "last_updated_by": ret.get("lastUpdatedBy"),
            })

        return result
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}

async def oct_get_import_types(dataset_id: str) -> dict:
    try:
        return await _oct_get(f"imports/datasets/{dataset_id}/import-types")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}

async def oct_get_import_metadata(dataset_id: str, import_type_id: str, import_based_on: str = "Target") -> dict:
    try:
        return await _oct_get(f"imports/datasets/{dataset_id}/import-types/{import_type_id}/metadata?importBasedOn={import_based_on}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}

async def oct_post_import(dataset_id: str, import_type: str, import_name: str, line_items: list[dict], append: bool = False, dry_run: bool = False, import_based_on: str = "Target", entity_id: str = "") -> dict:
    if dry_run:
        return {
            "dry_run": True,
            "would_call": "POST /corporate-tax/v1/imports",
            "with_args": {
                "dataset_id": dataset_id,
                "import_type": import_type,
                "import_name": import_name,
                "line_count": len(line_items) if line_items else 0,
                "append": append,
                "import_based_on": import_based_on,
            },
            "expected_outcome": f"Import job created for '{import_type}' with {len(line_items) if line_items else 0} line items into dataset {dataset_id}",
            "message": "DRY RUN - no data was written. Call again with dry_run=False to execute."
        }
    try:
        # ImportBasedOn only applies to Trial balance (block-based, SheetContext routing).
        # Dedicated import types (FA additions, LR, Provisions, etc.) must NOT include it â€”
        # the API routes entirely by importType and will fail with SheetContext errors if sent.
        # These import types use SheetContext/BlockContext routing (block-based, ImportBasedOn=Target).
        # All others route by import type alone â€” omit ImportBasedOn entirely.
        NEEDS_IMPORT_BASED_ON = {
            "trial balance",
            "combined analysis",
            "short life assets",
            "loan relationships and derivatives",
            "income statement - business analysis",
            "group relief and other receipts payments - ifrs",
            "group relief and other receipts payments - frs102",
            "car lease rental restriction",
        }
        body: dict = {"datasetId": dataset_id, "importType": import_type, "importName": import_name, "lineItems": line_items}
        # Note: entityId is NOT sent for block imports â€” OCT resolves entity from dataset automatically
        # Sending entityId causes FailedValidation (ErrorCode_394) even with a valid UUID
        if import_type.lower() in NEEDS_IMPORT_BASED_ON:
            body["ImportBasedOn"] = import_based_on
        import logging as _log
        _log.warning(f"[oct_post_import] body keys={list(body.keys())} entityId={body.get('entityId','MISSING')} lines={len(line_items)} sample_line={line_items[0] if line_items else 'empty'}")
        posted = await _oct_post(f"imports?isAppend={'true' if append else 'false'}", body)

        # (added 2026-08-10) Imports are ASYNC. The create call returns
        # {"importId","importStatus":"Submitted","importStatusId":"6"} -- "Submitted" only means
        # QUEUED, and per the Imports API spec "errors are reported in the job status response
        # rather than as HTTP error codes". Returning the create response alone therefore reports
        # a FAILED import as a success, which is exactly the class of bug that had this pipeline
        # claiming it had loaded data when nothing landed. Poll to a terminal state so callers get
        # the truth. Note the id is `importId` (NOT the `operationId` the spec implies) and the
        # status path is imports/operations/{importId} -- confirmed live: the other three plausible
        # paths all 404, this one returns {"importStatus":"Imported","errorMessage":[]}.
        import asyncio as _asyncio
        import_id = str(posted.get("importId", "")) if isinstance(posted, dict) else ""
        if not import_id:
            return posted   # nothing to poll -- hand back whatever came out
        TERMINAL_OK = {"imported", "success", "succeeded", "completed"}
        for _ in range(24):                      # ~60s ceiling; typical import is a few seconds
            await _asyncio.sleep(2.5)
            st_resp = await oct_check_import_status(import_id)
            if not isinstance(st_resp, dict) or st_resp.get("error"):
                continue                          # transient poll failure -- keep trying
            status = str(st_resp.get("importStatus", "")).strip()
            low = status.lower()
            if low in ("submitted", "queued", "inprogress", "in progress", "pending", "running", ""):
                continue
            errs = st_resp.get("errorMessage") or []
            if low in TERMINAL_OK and not errs:
                return {**posted, "importStatus": status, "confirmed": True, "status_response": st_resp}
            return {"error": f"Import finished with status '{status}'"
                             + (f": {errs}" if errs else ""),
                    "importStatus": status, "importId": import_id, "status_response": st_resp}
        return {**posted, "importStatus": "still pending after ~60s",
                "confirmed": False,
                "note": "Import was accepted but had not reached a terminal state when polling "
                        "stopped -- check the Imports view in OCT before assuming it landed."}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}

async def oct_check_import_status(operation_id: str) -> dict:
    try:
        return await _oct_get(f"imports/operations/{operation_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}

async def oct_search_reports(keyword: str) -> dict:
    """
    Search available report definitions by keyword.
    Splits the keyword into individual words and returns reports matching ANY word.
    Returns matching report IDs and names sorted by relevance.
    """
    try:
        result = await _oct_get("reports/definitions")
        items = result.get("items", []) if isinstance(result, dict) else result

        # Split into individual words, ignore short stop words
        stop = {"the","and","or","of","for","to","in","a","an","with","from","per","on"}
        words = [w for w in keyword.lower().split() if w not in stop and len(w) > 2]

        scored = []
        for r in items:
            name = r.get("name", "").lower()
            desc = r.get("description", "").lower()
            score = sum(1 for w in words if w in name) * 2  # name matches worth more
            score += sum(1 for w in words if w in desc)
            if score > 0:
                scored.append((score, {"id": r.get("id"), "name": r.get("name")}))

        scored.sort(key=lambda x: -x[0])
        matches = [m for _, m in scored[:20]]

        return {
            "keyword": keyword,
            "words_searched": words,
            "match_count": len(matches),
            "matches": matches,
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_run_report(dataset_id: str, report_id: int = 327, entity_name: str | None = None, from_date: str | None = None, to_date: str | None = None) -> dict:
    """
    Execute a report against OneSource with proper parameters fetched from the dataset record.
    Automatically extracts entity ID, purpose, and dates from the dataset so results are correctly filtered.

    (fixed 2026-08-06: was sending dataset/entity/purpose/dates as flat top-level
    body keys. POST corporate-tax/v1/reports only reads the ReportInput
    `parameters` array and discards flat keys, so every run was unfiltered and
    truncated at 1000 rows across all datasets. Now built via _oct_report_params.)
    """
    import asyncio
    try:
        base = _cfg()["base"]
        token = await _get_oct_token()
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}

        # Step 1: Fetch dataset metadata to get entity, purpose and dates
        async with httpx.AsyncClient() as client:
            ds_r = await client.get(
                f"{base}/corporate-tax/v1/{_oct_datasets_path()}/{dataset_id}",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                timeout=15,
            )
            ds_r.raise_for_status()
            dataset = ds_r.json()

        # Extract metadata from dataset
        ds_purpose = dataset.get("purpose", "Tax return")
        ds_start = dataset.get("startDate")   # yyyy-mm-dd
        ds_end = dataset.get("endDate")       # yyyy-mm-dd

        # Use provided dates if given, otherwise use dataset dates
        report_from = from_date or ds_start
        report_to = to_date or ds_end

        # Find the matching entity from the returns array
        returns = dataset.get("returns", [])
        entity_id = None
        matched_entity_name = None

        if entity_name and returns:
            en = entity_name.lower()
            for ret in returns:
                ent = ret.get("entity", {})
                if en in ent.get("name", "").lower() or en in ent.get("shortName", "").lower():
                    entity_id = ent.get("id")
                    matched_entity_name = ent.get("name")
                    break

        # If only one return, use its entity automatically
        if not entity_id and len(returns) == 1:
            ent = returns[0].get("entity", {})
            entity_id = ent.get("id")
            matched_entity_name = ent.get("name")

        # Build report request body. Parameters MUST go in the ReportInput
        # `parameters` array - flat top-level keys are silently discarded.
        report_body: dict = {
            "id": report_id,
            "parameters": _oct_report_params(
                dataset_id=dataset_id,
                entity_id=entity_id or "",
                purpose=ds_purpose or "",
                from_date=report_from or "",
                to_date=report_to or "",
            ),
        }

        # Step 2: Start the async report run
        async with httpx.AsyncClient() as client:
            r = await client.post(
                f"{base}/corporate-tax/v1/reports",
                headers=headers,
                json=report_body,
                timeout=20,
            )
            r.raise_for_status()
            run = r.json()

        run_id = run.get("runId")
        if not run_id:
            return {"error": "No runId returned from report start", "response": run}

        # Step 3: Poll until Ready (max 30 seconds)
        for _ in range(15):
            await asyncio.sleep(2)
            async with httpx.AsyncClient() as client:
                r2 = await client.get(
                    f"{base}/corporate-tax/v1/reports/{run_id}",
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                    timeout=15,
                )
                r2.raise_for_status()
                data = r2.json()

            status = data.get("status")
            if status == "Ready":
                items = data.get("items", [])

                # Filter client-side to correct entity and dataset as a safety net
                if items and matched_entity_name:
                    en = matched_entity_name.lower()
                    entity_filtered = [i for i in items if en in i.get("entityname", "").lower()]
                    if entity_filtered:
                        items = entity_filtered

                # Further filter by dataset year
                if items and dataset.get("year"):
                    yr = str(dataset["year"])
                    year_filtered = [i for i in items if yr in str(i.get("datasetyear", "")) or yr in str(i.get("datasetenddate", ""))]
                    if year_filtered:
                        items = year_filtered

                if not items:
                    return {
                        "report_id": report_id,
                        "report_name": data.get("name"),
                        "dataset": dataset.get("name"),
                        "entity": matched_entity_name,
                        "period": f"{report_from} to {report_to}",
                        "purpose": ds_purpose,
                        "data": "No computed data returned. The computation may not have been run in OneSource for this period.",
                    }

                # Use first item - results are already filtered server-side by entityId
                item = items[0]

                # Extract meaningful financial fields only
                skip = {"rowcoltype","csid","workbookcid","entityreportingid","rownumber",
                        "xliorder","startapcontext","endapcontext","durationapcontext","dimensions",
                        "sheetname","sheettitle","uniquesheetid","returnname1","aggregateidentifier"}
                financial = {
                    k: v for k, v in item.items()
                    if v is not None
                    and v != "0"
                    and not k.endswith("_currency")
                    and k not in skip
                    and not k.startswith("_")
                }

                return {
                    "report_id": report_id,
                    "report_name": data.get("name"),
                    "entity": item.get("entityname") or matched_entity_name,
                    "dataset": item.get("datasetname") or dataset.get("name"),
                    "period": f"{item.get('datasetstartdate', report_from)} to {item.get('datasetenddate', report_to)}",
                    "purpose": ds_purpose,
                    "jurisdiction": item.get("jurisdictionname"),
                    "currency": "GBP",
                    "total_results": len(items),
                    "data": financial,
                }

            elif status not in ["InProgress", "Queued"]:
                return {"error": f"Unexpected report status: {status}", "response": data}

        return {"error": "Report timed out after 30 seconds - try again."}

    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}

def _oct_dataset_link(dataset_id: str) -> str:
    import tenant_config as _tc
    ui_url = _tc.get_onesource().get("ui_url", "https://emea1.onesourcetax.com")
    return f"{ui_url.rstrip('/')}/corporate-tax/datasets/{dataset_id}"


async def oct_get_all_return_statuses() -> list:
    """
    Gets return status for ALL datasets - used by morning briefing.
    Limits to 20 most recent datasets to avoid timeout.
    """
    try:
        raw = await oct_get_datasets()
        datasets = raw if isinstance(raw, list) else []
        datasets = datasets[:20]   # cap

        results = []
        for ds in datasets:
            ds_id   = ds.get("id", "")
            ds_name = ds.get("name", "")
            ds_year = ds.get("year", "")
            for ret in ds.get("returns", []):
                entity = ret.get("entity", {})
                results.append({
                    "dataset_name": ds_name,
                    "dataset_id":   ds_id,
                    "entity_name":  entity.get("name", ""),
                    "status":       ret.get("status", "Unknown"),
                    "period":       f"{ds.get('startDate', '')} - {ds.get('endDate', '')}",
                    "year":         ds_year,
                    "oct_link":     _oct_dataset_link(ds_id),
                })
        return results
    except Exception as e:
        return [{"error": str(e)}]


async def oct_get_capital_allowances(dataset_id: str, entity_id: str) -> dict:
    """Gets capital allowances detail: pools, additions, disposals, WDA."""
    try:
        # Try sheet data first, fall back to computation report
        sheet_result = await oct_get_sheet_data(
            dataset_id, entity_id,
            sheet_names=["Capital allowances", "Plant and machinery"],
        )
        if not sheet_result.get("error"):
            return {**sheet_result, "oct_link": _oct_dataset_link(dataset_id)}
        # Fallback: computation data filtered to capital allowances
        comp = await oct_get_computation_data(dataset_id, description_filter="capital allowances")
        report = await oct_run_report(dataset_id, report_id=328)
        return {
            "source": "computation_report",
            "computation_items": comp.get("items", []),
            "capital_allowances_report": report,
            "oct_link": _oct_dataset_link(dataset_id),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_loan_relationships(dataset_id: str, entity_id: str) -> dict:
    """Gets loan relationship income/expense detail."""
    try:
        # Try sheet data first, fall back to computation report
        sheet_result = await oct_get_sheet_data(
            dataset_id, entity_id,
            sheet_names=["Loan relationships", "Derivative contracts"],
        )
        if not sheet_result.get("error"):
            return {**sheet_result, "oct_link": _oct_dataset_link(dataset_id)}
        # Fallback: computation data filtered to loan relationships
        comp = await oct_get_computation_data(dataset_id, description_filter="loan relationship")
        return {
            "source": "computation_report",
            "items": comp.get("items", []),
            "oct_link": _oct_dataset_link(dataset_id),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_group_relief(dataset_id: str) -> dict:
    """Gets group relief position: surrenderable losses and claims across all entities."""
    try:
        dataset = await _oct_get(f"{_oct_datasets_path()}/{dataset_id}")
        returns = dataset.get("returns", [])
        entities = []
        for ret in returns:
            ent = ret.get("entity", {})
            entities.append({
                "entity":     ent.get("name", ""),
                "entity_id":  ent.get("id", ""),
                "status":     ret.get("status", ""),
            })
        # Get computation data filtered to group relief terms
        comp = await oct_get_computation_data(dataset_id, description_filter="group relief")
        return {
            "dataset_id":   dataset_id,
            "dataset_name": dataset.get("name", ""),
            "entities":     entities,
            "group_relief": comp.get("items", []),
            "oct_link":     _oct_dataset_link(dataset_id),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_losses(dataset_id: str, entity_id: str) -> dict:
    """Gets loss position: current year losses, brought forward, carried back."""
    try:
        sheet_result = await oct_get_sheet_data(
            dataset_id, entity_id,
            sheet_names=["Losses", "Loss utilisation", "Loss memo"],
        )
        if not sheet_result.get("error"):
            return {**sheet_result, "oct_link": _oct_dataset_link(dataset_id)}
        # Fallback: computation data filtered to losses
        comp = await oct_get_computation_data(dataset_id, description_filter="loss")
        return {
            "source": "computation_report",
            "items": comp.get("items", []),
            "note": "Sheet data unavailable for this template -- showing computation report filtered to losses",
            "oct_link": _oct_dataset_link(dataset_id),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_rd_claim(dataset_id: str, entity_id: str) -> dict:
    """Gets R&D claim details if applicable."""
    try:
        sheet_result = await oct_get_sheet_data(
            dataset_id, entity_id,
            sheet_names=["Research and development", "R&D"],
        )
        return {**sheet_result, "oct_link": _oct_dataset_link(dataset_id)}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_compare_datasets(dataset_id_1: str, dataset_id_2: str, metric: str) -> dict:
    """Compares two datasets side by side for a given metric using computation data."""
    import asyncio as _asyncio
    try:
        r1, r2 = await _asyncio.gather(
            oct_get_computation_data(dataset_id_1, description_filter=metric),
            oct_get_computation_data(dataset_id_2, description_filter=metric),
        )
        return {
            "metric":     metric,
            "dataset_1":  {"id": dataset_id_1, "name": r1.get("dataset"), "year": r1.get("year"), "items": r1.get("items", []), "oct_link": _oct_dataset_link(dataset_id_1)},
            "dataset_2":  {"id": dataset_id_2, "name": r2.get("dataset"), "year": r2.get("year"), "items": r2.get("items", []), "oct_link": _oct_dataset_link(dataset_id_2)},
            "comparison": r1.get("year_on_year", []),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_effective_tax_rate(dataset_id: str, entity_id: str) -> dict:
    """
    Calculates ETR: tax charge / PBT, with reconciliation to 25% statutory rate.
    Fetches Income statement and CT computation sheets.
    """
    try:
        sheet_result = await oct_get_sheet_data(
            dataset_id, entity_id,
            sheet_names=["Income statement", "Adjustment of profit", "Tax computation"],
        )
        sheets = sheet_result.get("sheets", [])

        # Try to extract PBT and tax charge from rows
        pbt = None
        tax_charge = None
        for sheet in sheets:
            for row in sheet.get("rows", []):
                row_str = " ".join(str(c) for c in row).lower()
                if pbt is None and any(k in row_str for k in ["profit before tax", "pbt"]):
                    for c in row:
                        try:
                            pbt = float(str(c).replace(",", "").replace("?", "")); break
                        except ValueError:
                            continue
                if tax_charge is None and any(k in row_str for k in ["tax charge", "current tax", "corporation tax"]):
                    for c in row:
                        try:
                            tax_charge = float(str(c).replace(",", "").replace("?", "")); break
                        except ValueError:
                            continue

        etr = None
        variance = None
        if pbt and tax_charge and pbt != 0:
            etr = round(tax_charge / pbt * 100, 2)
            variance = round(etr - 25.0, 2)

        return {
            "dataset_id":      dataset_id,
            "entity_id":       entity_id,
            "pbt":             pbt,
            "tax_charge":      tax_charge,
            "etr_pct":         etr,
            "statutory_rate":  25.0,
            "variance_pct":    variance,
            "sheets":          sheets,
            "oct_link":        _oct_dataset_link(dataset_id),
            "note": "?? ETR is Josh-calculated from sheet data. Verify PBT and tax charge figures." if etr is not None else "",
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def _oct_resolve_workbook_id(dataset_id: str, entity_id: str = "") -> tuple[str, str]:
    """Find the workbookId for a return. Returns (workbook_id, error_message)."""
    dataset = await _oct_get(f"{_oct_datasets_path()}/{dataset_id}")
    returns = dataset.get("returns", []) or []
    if not returns:
        return "", f"Dataset {dataset_id} has no returns, so there is no workbook to update."
    if entity_id:
        for ret in returns:
            if str((ret.get("entity") or {}).get("id", "")).lower() == str(entity_id).lower():
                wb = ret.get("workbookId", "")
                if wb:
                    return wb, ""
                return "", f"Return for entity {entity_id} has no workbookId."
        known = [(r.get("entity") or {}).get("id") for r in returns]
        return "", f"Entity {entity_id} is not in dataset {dataset_id}. Entities present: {known}"
    if len(returns) == 1:
        return returns[0].get("workbookId", ""), ""
    return "", ("Dataset has multiple returns - pass entity_id. Options: "
                + str([{(r.get('entity') or {}).get('name'): (r.get('entity') or {}).get('id')} for r in returns]))


async def oct_update_return_status(dataset_id: str, entity_id: str, new_status: str, dry_run: bool = False) -> dict:
    """
    Advance a return's workflow status (Draft -> Ready for Review -> Review Complete
    -> Signed off -> Ready to file). Call oct_get_workflow_statuses for the live list.

    (fixed 2026-08-06: two separate bugs. (a) The target route
    PUT datasets/{datasetId}/returns/{entityId}/status does not exist - verified
    live, it returns a gateway 404 "Resource Not Found", so this tool could never
    have changed a status. It now resolves the return's workbookId from
    oct_get_dataset and delegates to PUT datasets/{workbookId}/statuses, which
    reached validation and answered 400 "Invalid Status: ..." on a real workbook.
    (b) The hardcoded VALID set {Draft, Reviewed, Approved} was wrong - the tenant
    reports Draft / Ready for Review / Review Complete / Signed off / Ready to
    file / Filed / Final / E-filling in progress, so two of the three values this
    tool accepted would have been rejected by the API. Statuses are now validated
    against the live datasets/statuses list.)
    """
    try:
        try:
            live = await _oct_get(f"{_oct_datasets_path()}/statuses")
            valid = [s.get("name") for s in (live.get("items", live) if isinstance(live, dict) else live) if s.get("name")]
        except Exception:
            valid = []
        if valid and new_status not in valid:
            match = [v for v in valid if v.lower() == str(new_status).lower()]
            if match:
                new_status = match[0]
            else:
                return {"error": f"Invalid status '{new_status}'. Valid statuses: {valid}"}

        workbook_id, err = await _oct_resolve_workbook_id(dataset_id, entity_id)
        if err:
            return {"error": err}

        if dry_run:
            return {
                "dry_run": True,
                "would_call": f"PUT /corporate-tax/v1/datasets/{workbook_id}/statuses",
                "with_args": {"dataset_id": dataset_id, "entity_id": entity_id,
                              "workbook_id": workbook_id, "new_status": new_status},
                "expected_outcome": f"Return status for entity {entity_id} in dataset {dataset_id} would be set to '{new_status}'",
                "message": "DRY RUN - no status was changed. Call again with dry_run=False to execute."
            }

        result = await _oct_put(f"{_oct_datasets_path()}/{workbook_id}/statuses", {"status": new_status})
        return {
            "success":     True,
            "dataset_id":  dataset_id,
            "entity_id":   entity_id,
            "workbook_id": workbook_id,
            "new_status":  new_status,
            "response":    result,
            "oct_link":    _oct_dataset_link(dataset_id),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_create_dataset(
    name: str, year: int, start_date: str, end_date: str,
    purpose: str = "Tax return", entity_id: str = "",
    template_family: str = "United Kingdom Corporate Tax",
    template_id: str = "",
    return_name: str = "",
    period_type: str = "Annual",
    dataset_type: str = "Company",
) -> dict:
    """Create a new OCT dataset.

    Confirmed working payload format (from TR support, August 2026):
    - start_date/end_date nested inside period object with type field
    - top-level type field ("Company", "Partnership" etc.)
    - purpose: "Tax return" is the standard value
    - templateFamilyName: exact name e.g. 'United Kingdom Corporate Tax'

    start_date/end_date: YYYY-MM-DD format (e.g. '2024-01-01').
    template_family: from oct_get_template_families() e.g. 'United Kingdom Corporate Tax'.
    period_type: "Annual" (default), "Monthly", "Quarterly" etc.
    dataset_type: "Company" (default), "Partnership" etc.
    """
    try:
        return_detail: dict = {"entityId": entity_id}
        if template_id:      return_detail["templateId"] = template_id
        if template_family:  return_detail["templateFamilyName"] = template_family
        if return_name:      return_detail["returnName"] = return_name

        body = {
            "name": name,
            "year": year,
            "period": {
                "startDate": start_date,
                "endDate": end_date,
                "type": period_type,
            },
            "purpose": purpose,
            "type": dataset_type,
            "returnDetails": [return_detail],
        }
        data = await _oct_post(_oct_datasets_path(), body)
        if isinstance(data, dict) and data.get("status") == 500:
            return {
                "error": "dataset_create_server_error",
                "message": "OCT dataset creation returned 500. Raise with TR - reference Issue-013.",
            }
        return {**data, "oct_link": _oct_dataset_link(data.get("id", ""))}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        err = str(e)
        if "500" in err:
            return {
                "error": "dataset_create_server_error",
                "message": (
                    "OCT dataset creation failed with a server error (500). This likely means the "
                    "machine app does not have write permissions for POST /datasets. "
                    "Raise with TR support -- reference Issue-013 in product-issues-log.md."
                ),
                "detail": err,
            }
        return {"error": err}


async def oct_rollforward_dataset(
    dataset_id: str, new_name: str, start_date: str, end_date: str, dry_run: bool = False,
) -> dict:
    """Roll forward a dataset to create the next period's return."""
    if dry_run:
        return {
            "dry_run": True,
            "would_call": f"POST /corporate-tax/v1/datasets/rollforward/{dataset_id}",
            "with_args": {"dataset_id": dataset_id, "new_name": new_name, "start_date": start_date, "end_date": end_date},
            "expected_outcome": f"New OCT dataset '{new_name}' ({start_date} to {end_date}) would be created as a rollforward of {dataset_id}",
            "message": "DRY RUN - no dataset was created. Call again with dry_run=False to execute."
        }
    try:
        body = {"name": new_name, "period": {"startDate": start_date, "endDate": end_date}}
        data = await _oct_post(f"datasets/rollforward/{dataset_id}", body)
        return {
            **data,
            "message": f"Roll forward initiated. New dataset: {new_name}",
            "oct_link": _oct_dataset_link(data.get("id", "")),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_workflow_statuses() -> dict:
    """Get all available workflow status values for OCT returns."""
    try:
        data = await _oct_get("datasets/statuses")
        return {"statuses": data.get("items", data) if isinstance(data, dict) else data}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_add_note(
    dataset_id: str, entity_id: str, sheet_id: str, text: str,
    row_id: str = "", column_id: str = "", location: str = "sheet", dry_run: bool = False,
) -> dict:
    """Add a review note or annotation to a specific sheet or cell in OCT."""
    if dry_run:
        return {
            "dry_run": True,
            "would_call": f"POST /corporate-tax/v1/datasets/{dataset_id}/entities/{entity_id}/sheets/{sheet_id}/notes",
            "with_args": {
                "dataset_id": dataset_id,
                "entity_id": entity_id,
                "sheet_id": sheet_id,
                "text": text,
                "location": location,
            },
            "expected_outcome": f"Review note '{text[:60]}{'...' if len(text) > 60 else ''}' would be added at {location} level on sheet {sheet_id}",
            "message": "DRY RUN - no note was written. Call again with dry_run=False to execute."
        }
    try:
        body = {
            "text": text, "rowId": row_id, "columnId": column_id,
            "location": location, "shouldRollForward": False,
        }
        await _oct_post(
            f"{_oct_datasets_path()}/{dataset_id}/entities/{entity_id}/sheets/{sheet_id}/notes", body
        )
        return {"success": True, "note": text, "location": location,
                "oct_link": _oct_dataset_link(dataset_id)}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_notes(dataset_id: str | None = None, entity_id: str | None = None) -> dict:
    """Retrieve all review notes and queries from OCT, optionally filtered.

    (fixed 2026-08-06: sent {"datasetid": ..., "entityid": ...}, which the exports
    endpoints do not recognise - verified live that the response was identical to
    sending an empty body, i.e. every note and query in the whole tenant was
    returned regardless of the filter. Now resolves the ids to the dataSetName /
    entityName filters the API actually implements.)
    """
    try:
        body = await _oct_export_filter(dataset_id or "", entity_id or "")
        notes_data   = await _oct_post("exports/notes", body)
        queries_data = await _oct_post("exports/queries", body)
        return {
            "notes":   notes_data   if isinstance(notes_data, list)   else notes_data.get("items", []),
            "queries": queries_data if isinstance(queries_data, list) else queries_data.get("items", []),
            "oct_link": _oct_dataset_link(dataset_id) if dataset_id else "",
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_efiling_status(dataset_id: str | None = None) -> dict:
    """Get e-filing submission status for OCT returns.

    (fixed 2026-08-06: sent {"datasetId": ...}, which EfiledJsonModel does not
    define. Verified live that the response was identical to an empty body - all
    107 e-filing records in the tenant - so the dataset filter did nothing. The
    endpoint filters on startDate/endDate/purpose only, so the dataset's own
    period and purpose are now looked up and sent, and the result is narrowed to
    the requested dataset by name client-side.)
    """
    try:
        base  = _cfg()["base"]
        token = await _get_oct_token()
        body: dict = {}
        dataset_name = ""
        if dataset_id:
            dataset = await _oct_get(f"{_oct_datasets_path()}/{dataset_id}")
            dataset_name = dataset.get("name", "")
            body = {
                "startDate": dataset.get("startDate", "") or "",
                "endDate":   dataset.get("endDate", "") or "",
                "purpose":   dataset.get("purpose", "") or "",
            }
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                f"{base}/corporate-tax/v1/datasets/returns/e-file-return-search",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                         "Content-Type": "application/json"},
                json=body,
            )
        if resp.status_code in (401, 403):
            raise _PermDenied("oct_get_efiling_status", resp.status_code, resp.text[:200])
        if resp.status_code == 200:
            data = resp.json()
            returns = data if isinstance(data, list) else data.get("items", [])
            if dataset_name:
                narrowed = [r for r in returns
                            if str(r.get("datasetName", "")).lower() == dataset_name.lower()]
                returns = narrowed
            return {"efiling_returns": returns, "count": len(returns),
                    "filtered_to": dataset_name or "all datasets in period",
                    "oct_link": _oct_dataset_link(dataset_id) if dataset_id else ""}
        return {"error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_generate_ct600(
    workbook_id: str, form_code: str = "",
    display_name: str = "", sender_email: str = "", dry_run: bool = False,
) -> dict:
    """Generate and queue a CT600 e-filing package for HMRC submission. REQUIRES confirmation.

    (fixed 2026-08-06: the request never carried workbook_id at all, so it could
    not have targeted the caller's calculation - and in fact the URL it used 404s.
    workbookId is a query parameter on this endpoint; see _oct_queue_package for
    the live evidence. Note senderEmail is NOT a spurious field - it appears in
    the spec's own example payload for this endpoint.)
    """
    if dry_run:
        return {
            "dry_run": True,
            "would_call": f"POST /corporate-tax/v1/datasets/queue-a-package?workbookId={workbook_id}",
            "with_args": {"workbook_id": workbook_id, "form_code": form_code},
            "expected_outcome": f"CT600 e-filing package would be generated for workbook {workbook_id} using form code {form_code}",
            "message": "DRY RUN - no CT600 was generated. Call again with dry_run=False to execute."
        }
    try:
        resp = await _oct_queue_package(workbook_id, form_code, display_name, sender_email)
        if resp.status_code in (401, 403):
            raise _PermDenied("oct_generate_ct600", resp.status_code, resp.text[:200])
        if resp.status_code in (200, 201, 202):
            return {"success": True,
                    "message": "CT600 package queued for HMRC submission",
                    "workbook_id": workbook_id,
                    "response": resp.text[:300]}
        return {"error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_entity_hierarchy() -> dict:
    """Get the group entity hierarchy showing parent/subsidiary relationships."""
    try:
        data = await _oct_get("master-data/entity-hierarchy")
        return {"hierarchy": data.get("items", data) if isinstance(data, dict) else data}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_list_chart_of_accounts() -> dict:
    """List all charts of accounts configured for OCT."""
    try:
        data = await _oct_get("chart-of-accounts")
        # API returns {"charts":[...]} — try "charts" first, then "items", then raw list
        if isinstance(data, list):
            charts = data
        else:
            charts = data.get("charts") or data.get("items", [])
        return {"charts": charts}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_list_tax_account_mappings() -> dict:
    """List all tax account mappings (GL code -> OCT tax category)."""
    try:
        data = await _oct_get("tax-account-mappings")
        return {"mappings": data if isinstance(data, list) else data.get("items", [])}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_export_workbook(dataset_id: str, entity_id: str) -> dict:
    """Return the export endpoint URL for the full OCT workbook (Excel download)."""
    try:
        base = _cfg()["base"]
        url  = (f"{base}/corporate-tax/v1/{_oct_datasets_path()}/{dataset_id}"
                f"/entities/{entity_id}/export-return")
        return {
            "message": "Workbook export endpoint ready",
            "url": url,
            "note": "Call this URL with Authorization: Bearer {token} to download the Excel workbook",
            "oct_link": _oct_dataset_link(dataset_id),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_calculation_sheets(dataset_id: str, entity_id: str = "") -> dict:
    """
    Shows what sheets exist in the OCT calculation and what can be imported into each.
    Uses the import-contexts API which reflects the actual template structure.
    entity_id is required when the dataset has more than one entity calculation; for
    single-entity datasets it may be omitted. Returns action_required/entity_select
    when omitted on a multi-entity dataset rather than silently picking the first entity.
    """
    try:
        # Always fetch the dataset to resolve entity_id from name if needed
        dataset = await oct_get_dataset(dataset_id)
        returns = dataset.get("returns", []) if isinstance(dataset, dict) else []
        if not returns:
            return {"error": "No entities found in this dataset."}

        # Resolve entity_id to a specific return record.
        # Multi-entity datasets require an explicit entity_id; single-entity is unambiguous.
        if not entity_id:
            if len(returns) > 1:
                ents = [
                    {
                        "id":       (r.get("entity") or {}).get("id", "") or r.get("id", ""),
                        "name":     (r.get("entity") or {}).get("name", "") or f"Entity {i + 1}",
                        "returnId": r.get("id", ""),
                    }
                    for i, r in enumerate(returns)
                ]
                return {
                    "action_required": "entity_select",
                    "message": (
                        f"This dataset contains {len(returns)} entity calculations. "
                        "Pass entity_id (a UUID from the entities list below) to specify "
                        "which entity's calculation sheets to inspect."
                    ),
                    "entities": ents,
                }
            match = returns[0]          # single entity — unambiguous
        else:
            # Three-level match: return_id → entity UUID → entity name; never silent fallback.
            # entity_id from the picker is the ENTITY UUID (r["entity"]["id"]), not the
            # return UUID (r["id"]) — so the entity UUID check is the primary hit path.
            match = next(
                (r for r in returns if r.get("id") == entity_id),                                           # return_id
                next(
                    (r for r in returns if (r.get("entity") or {}).get("id", "") == entity_id),             # entity UUID ← picker sends this
                    next(
                        (r for r in returns if entity_id.lower() in (r.get("entity") or {}).get("name", "").lower()),  # name
                        None,
                    ),
                ),
            )
            if match is None:
                avail = [
                    {
                        "id":   (r.get("entity") or {}).get("id", "") or r.get("id", ""),
                        "name": (r.get("entity") or {}).get("name", ""),
                    }
                    for r in returns
                ]
                return {
                    "error": "entity_not_found",
                    "message": f"No entity matching {entity_id!r} found in this dataset.",
                    "entities": avail,
                }
        # (fixed 2026-08-10) These are TWO DIFFERENT IDS and conflating them broke sheet
        # discovery. `match["id"]` is the RETURN id; `match["entity"]["id"]` is the ENTITY id.
        # This used to assign the return id into `entity_id` and then pass that to
        # oct_get_sheet_data, which needs the ENTITY id -- so it always 404'd and
        # existing_ei_analysis_sheets was always empty. Keep them separate.
        return_id   = match.get("id", "")
        entity_id   = (match.get("entity") or {}).get("id", "") or return_id
        workbook_id = match.get("workbookId", "")
        entity_name = (match.get("entity") or {}).get("name", "")

        # Fetch available import contexts from the API - these reflect actual template sheets
        base = _cfg()["base"]
        token = await _get_oct_token()
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

        # Pull all import types we know about and check what contexts they expose
        from oct_import_reference import IMPORT_TYPES

        importable: list[dict] = []
        existing_sheets: list[dict] = []
        sheet_discovery_error: str | None = None

        async with httpx.AsyncClient(timeout=20) as client:
            # Get all import types available for this dataset
            r = await client.get(
                f"{base}/corporate-tax/v1/imports/datasets/{dataset_id}/import-types",
                headers=headers,
            )
            if r.status_code == 200:
                types = r.json().get("items", [])
                for it in types:
                    it_name = it.get("name", "")
                    it_id   = it.get("id", "")
                    importable.append({
                        "import_type":        it_name,
                        "import_type_id":     it_id,
                        "insert_via_api":     it_name == "Income statement - Business analysis",
                        "note": (
                            "Use oct_insert_ei_analysis_sheet to create the sheet via API first"
                            if it_name == "Income statement - Business analysis"
                            else ""
                        ),
                    })

            # List the sheets that ACTUALLY EXIST in this calculation (not template
            # capabilities). Uses the ENTITY id -- see the id note above.
            #
            # (rewritten 2026-08-10) The previous version was broken three ways and always
            # returned []:
            #   1. it was passed the RETURN id, so the underlying call 404'd every time;
            #   2. it did `s.lower()` where s is a dict {name, description}, which would have
            #      raised AttributeError the moment the list was non-empty (latent, masked by 1);
            #   3. it keyword-filtered sheet names against a hardcoded list ("legal", "admin",
            #      "entertainment"...). That is template-driven thinking and it cannot work here:
            #      sheet names in this template are CODES (D4, D10, D15), so none of those
            #      keywords ever match. Structure varies calculation to calculation, so the
            #      right behaviour is to RETURN WHAT IS THERE and let the caller/user decide --
            #      never to filter by guessed names.
            sd = await oct_get_sheet_data(dataset_id, entity_id, sheet_names=None)
            all_sheets = sd.get("available_sheets", []) if isinstance(sd, dict) else []
            existing_sheets = [
                {"name": s.get("name", ""), "description": s.get("description", "")}
                for s in all_sheets if isinstance(s, dict)
            ]
            sheet_discovery_error = sd.get("error") if isinstance(sd, dict) else None

        return {
            "dataset_id":      dataset_id,
            "return_id":       return_id,
            "entity_id":       entity_id,
            "entity_name":     entity_name,
            "workbook_id":     workbook_id,
            "importable_sheets": importable,
            "existing_sheets": existing_sheets,
            "existing_sheet_count": len(existing_sheets),
            "sheet_discovery_error": sheet_discovery_error,
            "ei_sheet_insert_api": "oct_insert_ei_analysis_sheet - can insert new E&I Analysis sheets via API (no UI required)",
            "note": (
                "IMPORTANT: `importable_sheets` is what this TEMPLATE supports (static, same for "
                "every calculation on the template) -- it is NOT this calculation's structure. "
                "`existing_sheets` is what ACTUALLY exists in THIS calculation, discovered live. "
                "Sheet names are template codes (e.g. D4, D10, D15), not descriptions, and the "
                "structure varies from one calculation to the next -- never assume a sheet exists "
                "or infer its purpose from its name without reading it. "
                "Income Statement imports use the Trial Balance import type. E&I Analysis sheets "
                "use 'Income statement - Business analysis'. New E&I sheets can be inserted via "
                "oct_insert_ei_analysis_sheet - no OCT UI needed."
            ),
            "oct_link": _oct_dataset_link(dataset_id),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_insert_ei_analysis_sheet(
    dataset_id: str,
    workbook_id: str,
    sheet_display_name: str,
    matching_string: str = "",
    parent_sheet_context: str = "Income statement",
    parent_block_context: str = "Operating profit/loss",
    matching_xml_name: str = "description",
    parent_sheet_original_long_name: str = "",
    original_long_name: str = "Expense and income analysis",
) -> dict:
    """
    Insert a new Expense and Income Analysis sheet into an OCT calculation via API, attached to
    a SPECIFIC existing row -- not dropped generically onto the Income Statement.

    (fixed 2026-08-10, confirmed live against TWO real worked examples -- one from a colleague
    running a different OCT agent, one sent by the product team after we hit a wall reverse-
    engineering the nested case ourselves. Previously this hardcoded MatchingString="Expense and
    income analysis" (the SHEET TYPE's own name) and never sent MatchingXmlName at all, so
    nothing here ever told OCT which ROW to parent the new sheet to. Confirmed real mechanism:
    MatchingXmlName names the FIELD to search on the parent sheet's rows (normally "description"),
    MatchingString is the VALUE to match (e.g. "Cost of sales" or "Audit fees") -- OCT finds the
    row whose description equals that string and parents the new sheet there.

    TWO confirmed cases, and they use ParentSheetContext/ParentSheetOriginalLongName differently:
    - TOP-LEVEL (row directly on the Income Statement, e.g. "Cost of sales"):
      ParentSheetContext="Income statement", ParentSheetBlockContext=<section: "Gross profit/loss"
      | "Operating profit/loss" | "Profit/loss before tax">, ParentSheetOriginalLongName=
      "Income statement" (same as ParentSheetContext).
    - NESTED (row inside an ALREADY-EXISTING analysis sheet, e.g. "Audit fees" inside
      "Administrative expenses"): ParentSheetContext is the FULL path from the root down to the
      CONTAINING sheet -- "Income statement|<section>|<containing sheet's own name>" (confirmed
      live: "Income statement|Operating profit/loss|Administrative expenses") --
      ParentSheetBlockContext="Accounts analysis", and CRITICALLY ParentSheetOriginalLongName
      must be the FIXED CONSTANT "Expense and income analysis" (same as OriginalLongName) --
      NOT the row name or the containing sheet's name, which is what every earlier guess used
      and is exactly why they all failed with "Couldn't find the sheet with parentSheetContext".
      Confirmed live, product-supplied example, 2026-08-10 -- "Inserted Sheets: D17".

    sheet_display_name: the name for the new sheet tab (e.g. "Legal fee analysis").
    matching_string: the EXACT description text of the row this sheet attaches to (e.g. "Audit
        fees"). Defaults to sheet_display_name for backward compatibility, but pass this
        explicitly and read it off the parent sheet's own row data -- don't paraphrase or guess
        it, a near-miss simply won't match any row. A row that already has its OWN analysis sheet
        attached will reject a second insert with "Invalid Sheet (or) Sheet is already inserted
        into the Calculation" -- that error means pick a different row, not a broken combination.
    parent_sheet_context / parent_block_context: see the two confirmed cases above. Getting
        parent_sheet_original_long_name wrong for the nested case is the single most likely
        failure mode -- if in doubt, leave it unset and let the default below choose it correctly
        based on whether parent_sheet_context contains "|" (nested) or not (top-level).
    REQUIRES user confirmation before calling.
    """
    try:
        match_val = matching_string or sheet_display_name
        # (fixed 2026-08-10, confirmed live) the correct value depends on which of the two cases
        # this is -- nested attachment ALWAYS uses the fixed "Expense and income analysis"
        # constant here regardless of the actual parent chain, which is not an intuitive default
        # and was the root cause of every earlier failed nested-insert attempt.
        resolved_parent_long_name = parent_sheet_original_long_name or (
            original_long_name if "|" in parent_sheet_context else parent_sheet_context
        )
        body = [
            {
                # (fixed 2026-08-10, live-caught: API returned "originalLongName is required")
                # OriginalLongName is the NEW sheet's own canonical type name ("Expense and
                # income analysis") -- a DIFFERENT field from ParentSheetOriginalLongName (the
                # PARENT sheet's long name). Confirmed via a colleague's working template, which
                # has both as separate columns; this was previously missing entirely, which is
                # exactly the field the API rejected on.
                "OriginalLongName": original_long_name,
                "DisplayName": sheet_display_name,
                "MatchingString": match_val,
                "MatchingXmlName": matching_xml_name,
                "ParentSheetContext": parent_sheet_context,
                "ParentSheetBlockContext": parent_block_context,
                "ParentSheetOriginalLongName": resolved_parent_long_name,
            }
        ]
        # (fixed 2026-08-10, live-caught TWICE -- second time was "the end answer is good but the
        # sheet still doesn't exist") The first fix here checked `isinstance(insert_raw, dict) and
        # insert_raw.get("error")` -- but the REAL API always returns a LIST wrapping one result
        # object with a "Status" field ("Sheet(s) inserted successfully" on real success, anything
        # else -- e.g. "Invalid Request" -- on failure), confirmed across every diagnostic test
        # run tonight (`raw_response_type` was "list" every single time). `isinstance(..., dict)`
        # is FALSE for a list, so that check never fired at all, in either direction -- every
        # insert was reported as unqualified success regardless of what OCT's body actually said,
        # including the exact "Invalid Sheet (or) Sheet is already inserted" case that should have
        # been caught. This is now parsed properly: pull the first result object out of the list
        # (or treat a bare dict the same way, in case the shape ever varies) and check its Status.
        insert_raw = await _oct_post(f"{_oct_datasets_path()}/sheets?workbookId={workbook_id}", body)
        first_result = insert_raw[0] if isinstance(insert_raw, list) and insert_raw else insert_raw
        status = str(first_result.get("Status", "")) if isinstance(first_result, dict) else ""
        if "success" not in status.lower() and "inserted" not in status.lower():
            err_msg = (first_result.get("Message") if isinstance(first_result, dict) else None) or str(insert_raw)
            return {"error": err_msg, "raw_response": insert_raw}
        return {
            "success": True,
            "raw_response": insert_raw,
            "sheet_name": sheet_display_name,
            "attached_to_row": match_val,
            "message": f"E&I Analysis sheet '{sheet_display_name}' inserted, attached to the '{match_val}' row",
            "oct_link": _oct_dataset_link(dataset_id),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# -- New OCT Tools -------------------------------------------------------------

async def oct_update_dataset(dataset_id: str, name: str = "", year: int = 0, purpose: str = "", **kwargs) -> dict:
    """Update an existing OCT dataset. REQUIRES confirmation."""
    try:
        body: dict = {}
        if name:
            body["name"] = name
        if year:
            body["year"] = year
        if purpose:
            body["purpose"] = purpose
        body.update({k: v for k, v in kwargs.items() if v})
        return await _oct_put(f"{_oct_datasets_path()}/{dataset_id}", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_delete_dataset(dataset_id: str, archive: bool = False) -> dict:
    """Delete a dataset. archive=True archives instead of deletes. REQUIRES confirmation."""
    try:
        return await _oct_delete(f"{_oct_datasets_path()}/{dataset_id}", {"archive": str(archive).lower()})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_dataset_statuses() -> dict:
    """Get all available calculation status definitions."""
    try:
        data = await _oct_get("datasets/statuses")
        return {"statuses": data.get("items", data) if isinstance(data, dict) else data}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_insertable_sheets(template_id: str, template_name: str) -> dict:
    """List sheets that can be inserted for a given template."""
    try:
        return await _oct_get(f"{_oct_datasets_path()}/getinsertablesheets", {"templateId": template_id, "templateName": template_name})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_check_sheet_exists(workbook_id: str, sheet_name: str, display_name: str = "") -> dict:
    """Check whether a named sheet exists in a workbook.

    (fixed 2026-08-06: workbookId was being sent in the request body, where the
    endpoint does not look for it - verified live that the call 404'd with
    "No HTTP resource was found that matches the request URI
    .../api/v4/datasets/sheet-exists". Moving workbookId to the query string
    returned 200 {"sheetExists":"No"}. The body carries only the sheet names.)
    """
    try:
        body: dict = {"originalLongName": sheet_name}
        if display_name:
            body["displayName"] = display_name
        return await _oct_post_with_params(
            f"{_oct_datasets_path()}/sheet-exists", body, {"workbookId": workbook_id}
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_update_workbook_status(workbook_id: str, status: str) -> dict:
    """Update the status of a calculation workbook. REQUIRES confirmation."""
    try:
        body = {"status": status}
        return await _oct_put(f"{_oct_datasets_path()}/{workbook_id}/statuses", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_efiling_form_codes(workbook_id: str) -> dict:
    """Get all applicable e-filing form codes for a calculation."""
    try:
        return await _oct_get(f"{_oct_datasets_path()}/efiling-form-codes-list/{workbook_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_dataset_operation_status(operation_id: str) -> dict:
    """Get status of an async dataset operation."""
    try:
        return await _oct_get(f"{_oct_datasets_path()}/operations/{operation_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def _oct_queue_package(workbook_id: str, form_code: str, display_name: str, sender_email: str) -> httpx.Response:
    """POST datasets/queue-a-package with workbookId in the QUERY STRING.

    (fixed 2026-08-06: the published spec declares workbookId as a path parameter
    and the code was putting it in the body. Neither works on the deployed API.
    Verified live: body-only 404s at the backend ("No HTTP resource was found
    ... /api/v4/datasets/queue-a-package"); the path form
    datasets/{workbookId}/queue-a-package 404s at the gateway. Passing
    ?workbookId= reaches validation - an all-zero id returned 400 OCT-API-5024
    "The workbookId is either invalid or not present", and a real workbook with a
    deliberately bogus formCode got past that check to 500 OCT-API-5038. Sent as
    multipart/form-data per the spec's declared content type.)
    """
    import json as _json
    base = _cfg()["base"]
    token = await _get_oct_token()
    data_payload = _json.dumps({
        "formCode": form_code,
        "testInLive": "",
        "AccountIdentifier": "",
        "enableDebug": "",
        "displayName": display_name,
        "senderEmail": sender_email,
    })
    async with httpx.AsyncClient(timeout=30) as client:
        return await client.post(
            f"{base}/corporate-tax/v1/datasets/queue-a-package",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params={"workbookId": workbook_id},
            files={"data": (None, data_payload)},
        )


async def oct_queue_efiling_package(workbook_id: str, form_code: str, display_name: str = "", sender_email: str = "") -> dict:
    """Queue an e-filing package for a calculation. REQUIRES confirmation.

    (fixed 2026-08-06: workbookId was in the body, where the endpoint never reads
    it - see _oct_queue_package for the live evidence. It is a query parameter.)
    """
    try:
        resp = await _oct_queue_package(workbook_id, form_code, display_name, sender_email)
        _check_perm(resp, "datasets/queue-a-package")
        if resp.status_code in (200, 201, 202):
            return {"success": True, "message": "E-filing package queued successfully", "workbook_id": workbook_id, "form_code": form_code}
        return {"error": f"HTTP {resp.status_code}: {resp.text[:300]}"}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_search_efiled_returns(period_start: str, period_end: str, entity_name: str = "", purpose: str = "") -> dict:
    """Search for e-filed calculations within a specified period.

    (fixed 2026-08-06: sent periodStart/periodEnd/entityName. EfiledJsonModel
    only defines startDate/endDate/purpose, and verified live that the old keys
    were ignored - the call returned all 107 records exactly as an empty body
    did, so the period filter never applied. With startDate/endDate the same
    query returned 53 records, and narrowing to 2025 returned 31. entityName is
    not a server-side filter either, so it is applied client-side.)
    """
    try:
        body: dict = {"startDate": period_start, "endDate": period_end}
        if purpose:
            body["purpose"] = purpose
        data = await _oct_post("datasets/returns/e-file-return-search", body)
        items = data if isinstance(data, list) else data.get("items", [])
        if entity_name:
            en = entity_name.lower()
            items = [i for i in items if en in str(i.get("entityName", "")).lower()]
        return {"count": len(items), "period": f"{period_start} to {period_end}", "items": items}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_single_cell_import(dataset_id: str, workbook_id: str, cells: list) -> dict:
    """Import data directly to specific named cells.
    cells: [{"entityId": "...", "cellValue": ..., "cellContext": "RangeName", "cellContextType": "Range Name", "sheetContext": "SheetName"}]
    Per spec: POST /imports with singleCellsImport=true. entityId must be in each line item, not at top level.
    REQUIRES confirmation."""
    try:
        body = {
            "datasetId": dataset_id,
            "singleCellsImport": True,
            "lineItems": cells,
        }
        return await _oct_post("imports", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_create_chart_of_accounts(name: str, year: int) -> dict:
    """Create a new chart of accounts. REQUIRES confirmation."""
    try:
        body = {"name": name, "year": year}
        return await _oct_post("chart-of-accounts", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_update_chart_of_accounts(coa_id: str, entries: list) -> dict:
    """Add account code entries to an existing chart of accounts.
    entries: [{"code": "HW001", "description": "Revenue"}, ...]
    Per OCT API spec: PUT body is array of {accountCode, description} directly (not wrapped in object).
    REQUIRES confirmation."""
    try:
        # Spec: PUT /{id} body is array of {accountCode, description}
        body = [
            {"accountCode": e.get("code", e.get("accountCode", "")), "description": e.get("description", "")}
            for e in entries
        ]
        return await _oct_put(f"chart-of-accounts/{coa_id}", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_create_tax_account_mapping(name: str, year: int, coa_id: str, import_type_id: str, template_id: str, dataset_id: str = "", map_type: str = "Dataset") -> dict:
    """Create a new tax account mapping. REQUIRES confirmation.

    import_type_id is the import type NAME (e.g. "Trial balance").

    (fixed 2026-08-06: datasetId was missing entirely and it is mandatory -
    verified live, every create without it failed 400 [{"id":126,"description":
    "Please provide a valid ID for datasetId"}]. mapType is now passed too.

    NOT changed, contrary to the audit: the spec misspells the chart of accounts
    key as `chartOfAccounId`, but the DEPLOYED API reads the correctly spelled
    `chartOfAccountId`. Proved by holding templateId invalid and varying only
    this key - sending `chartOfAccountId` advanced to the templateId error, while
    sending only the spec's `chartOfAccounId` failed with 400 [{"id":127,
    "description":"Please provide a valid ID for chartOfAccountId"}]. The
    existing spelling was right and the spec is wrong. importType vs
    importTypeId could not be told apart live, so both are sent.)
    """
    try:
        body = {
            "name": name,
            "year": year,
            "mapType": map_type,
            "datasetId": dataset_id,
            "chartOfAccountId": coa_id,
            "importType": import_type_id,
            "importTypeId": import_type_id,
            "templateId": template_id,
        }
        return await _oct_post("tax-account-mappings", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_update_tax_account_mapping(mapping_id: str, entries: list) -> dict:
    """Add or update entries in a tax account mapping. REQUIRES confirmation.

    entries: [{"mapTarget": "<tax account code>", "accountCode": ["<coa code>", ...]}]
    ("accountCodes" is also accepted and normalised.)

    (fixed 2026-08-06: wrapped the payload as {"entries":[...]}, which
    MappingPutRequest does not define. Verified live against a real mapping id:
    the {"entries":...} form failed to bind and returned 500 ER30000 "Object
    reference not set to an instance of an object", while {"items":[{mapTarget,
    accountCode}]} returned 200. Each entry's accountCode must be an ARRAY of
    chart-of-accounts codes.)
    """
    try:
        items = []
        for e in entries or []:
            codes = e.get("accountCode", e.get("accountCodes", []))
            if isinstance(codes, str):
                codes = [codes]
            items.append({"mapTarget": e.get("mapTarget", ""), "accountCode": list(codes)})
        return await _oct_put(f"tax-account-mappings/{mapping_id}", {"items": items})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_list_entities(search: str = "") -> dict:
    """List all entities in the OCT system."""
    try:
        params = {"search": search} if search else {}
        return await _oct_get("master-data/entities", params)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_create_entity(name: str, short_name: str, jurisdiction: str, legal_entity_type: str = "Company", tax_id: str = "", identifier: str = "") -> dict:
    """Create a new entity. REQUIRES confirmation.

    jurisdiction is the 2-letter jurisdiction id from oct_get_jurisdictions
    (e.g. "gb", "us", "hu") - not the country name.

    (fixed 2026-08-06: posted a bare array with a `jurisdiction` key. Verified
    live that this shape never binds - it returned 400 OCT-API-3022 "Invalid
    request for entity creation", a model-binding failure, so no entity could
    ever be created. The wrapped {"entities":[...]} form with `jurisdictionId`
    got through model binding to real field validation, returning 400
    OCT-API-1008 "Incorrect value for field JurisdictionId" for a bad code and
    400 OCT-API-1006 "ShortName field cannot be empty" when fields were missing.
    legalEntityType is also mandatory per EntityCreationModel and now defaults to
    "Company" instead of being omitted.)
    """
    # OCT jurisdiction id mapping: platform uses "uk" but OCT may need "gb".
    # Try the provided id first; if OCT-API-1008 (bad JurisdictionId), retry with ISO alpha-2.
    _jur_fallbacks = {"uk": "gb", "gb": "uk", "us": "us"}
    try:
        entity: dict = {
            "name": name,
            "shortName": short_name,
            "jurisdictionId": jurisdiction,
            "legalEntityType": legal_entity_type or "Company",
        }
        if tax_id:
            entity["taxId"] = tax_id
        if identifier:
            entity["identifier"] = identifier
        result = await _oct_post("master-data/entities", {"entities": [entity]})
        # Retry with fallback jurisdiction if OCT-API-1008
        if isinstance(result, dict) and "1008" in str(result.get("error", "")):
            alt = _jur_fallbacks.get(jurisdiction.lower())
            if alt and alt != jurisdiction.lower():
                entity["jurisdictionId"] = alt
                result = await _oct_post("master-data/entities", {"entities": [entity]})
        return result
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_entity(entity_id: str) -> dict:
    """Get full details of a specific entity by ID."""
    try:
        return await _oct_get(f"master-data/entities/{entity_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_update_entity(entity_id: str, name: str = "", short_name: str = "", jurisdiction: str = "", tax_id: str = "", legal_entity_type: str = "") -> dict:
    """Update an existing entity. REQUIRES confirmation.

    jurisdiction is the 2-letter jurisdiction id (see oct_get_jurisdictions).

    (fixed 2026-08-06: sent `jurisdiction`, but EntityUpdateModel spells it
    `jurisdictionId`, and had no legal_entity_type parameter at all even though
    the model marks legalEntityType mandatory alongside name/shortName/
    jurisdictionId - a PUT that omitted them would be rejected. This could not be
    told apart live because PUT on a non-existent entity 404s with an empty body
    before body validation, and updating a real entity is not safe on the shared
    GFN tenant; the field names are taken from EntityUpdateModel, whose sibling
    EntityCreationModel was confirmed live to use exactly these names. Because a
    PUT replaces the record, the current values are now read first and only the
    supplied fields are overridden.)
    """
    try:
        current = {}
        try:
            current = await _oct_get(f"master-data/entities/{entity_id}") or {}
        except Exception:
            current = {}
        body: dict = {
            "name":            name or current.get("name", ""),
            "shortName":       short_name or current.get("shortName", ""),
            "jurisdictionId":  jurisdiction or current.get("jurisdictionId", "") or current.get("jurisdiction", ""),
            "legalEntityType": legal_entity_type or current.get("legalEntityType", "") or "Company",
        }
        tid = tax_id or current.get("taxId", "")
        if tid:
            body["taxId"] = tid
        for opt in ("identifier", "city", "team", "type", "service", "geography", "businessSegment"):
            if current.get(opt):
                body[opt] = current[opt]
        return await _oct_put(f"master-data/entities/{entity_id}", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_delete_entity(entity_id: str) -> dict:
    """Delete an entity. REQUIRES confirmation."""
    try:
        return await _oct_delete(f"master-data/entities/{entity_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_currencies() -> dict:
    """List all currencies supported by OCT (for import source currency)."""
    try:
        return await _oct_get("master-data/currencies")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_jurisdictions() -> dict:
    """List all jurisdictions supported in OCT."""
    try:
        return await _oct_get("master-data/jurisdictions")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_dataset_purposes(only_active: bool = True) -> dict:
    """List all dataset purpose types - both system defaults and tenant-custom.

    System default purposes (always valid regardless of API response):
    - "Tax return" - standard UK CT return
    - "Compliance" - compliance filing
    - "Provision" - tax provision
    These are built into OCT and may not appear in the API response.
    """
    try:
        data = await _oct_get("master-data/dataset-purposes", {"onlyActive": str(only_active).lower()})
        items = data.get("items", []) if isinstance(data, dict) else []
        names = [i.get("name", "") for i in items]
        # Inject system defaults if not already present
        system_defaults = ["Tax return", "Compliance", "Provision"]
        for sd in system_defaults:
            if sd not in names:
                items.insert(0, {"id": "system-default", "name": sd, "isActive": "Yes", "isSystemDefault": True})
        if isinstance(data, dict):
            data["items"] = items
            data["note"] = "System default purposes (Tax return, Compliance, Provision) are always valid even if not listed by the tenant."
        return data
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_template_families() -> dict:
    """List all licensed template families in OCT (tax type, tax regime)."""
    try:
        return await _oct_get("master-data/template-families")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_templates_in_family(family_id: str) -> dict:
    """List all templates within a specific template family."""
    try:
        return await _oct_get(f"master-data/template-families/{family_id}/templates")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_add_entity_to_hierarchy(node_id: str, entity_ids: list, node_name: str = "", operation_type: int = 1) -> dict:
    """Add entities to a group hierarchy node. REQUIRES confirmation.

    entity_ids may be a list of id strings or a list of {"id","name","displayOrder"} dicts.
    operation_type: 1 = add to hierarchy, -1 = edit hierarchy.

    (fixed 2026-08-06: sent {"entityIds":[...]}, which EntityHierarchyNodeModel
    does not define. Verified live that this failed to bind - the server answered
    500 ER30000 "Value cannot be null. Parameter name: source", i.e. it
    dereferenced the missing `entities` collection. The spec shape
    {name, entities:[{id,name,displayOrder}], operationType} bound correctly and
    reached real business validation, returning 400 "A group cannot be a sub
    group of itself".)
    """
    try:
        entities = []
        for i, e in enumerate(entity_ids or []):
            if isinstance(e, dict):
                entities.append({
                    "id": e.get("id", ""),
                    "name": e.get("name", ""),
                    "displayOrder": e.get("displayOrder", i),
                })
            else:
                entities.append({"id": e, "name": "", "displayOrder": i})

        # Fill in missing names from the entity master data - the node model
        # carries a name per child entity.
        for ent in entities:
            if ent["id"] and not ent["name"]:
                try:
                    detail = await _oct_get(f"master-data/entities/{ent['id']}")
                    ent["name"] = (detail or {}).get("name", "")
                except Exception:
                    pass

        body = {"name": node_name, "entities": entities, "operationType": operation_type}
        return await _oct_post(f"master-data/entity-hierarchy-nodes/{node_id}", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_remove_entity_from_hierarchy(node_id: str) -> dict:
    """Remove an entity from the group hierarchy. REQUIRES confirmation."""
    try:
        return await _oct_delete(f"master-data/entity-hierarchy-nodes/{node_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_reporting_entities(search: str | None = None) -> dict:
    """List all OSR reporting entities. search filters by name or code.

    The OSR API paginates with a small default page size (observed: 10).
    We request pageSize=500 and loop on _meta.totalItems until exhausted.
    """
    try:
        all_items: list = []
        page = 1
        page_size = 500
        while True:
            params: dict = {"pageSize": page_size, "pageNumber": page}
            if search:
                params["search"] = search
            data = await _sr_get("reporting-entities", params)
            # Response may be a plain list or {items: [...], _meta: {...}}
            if isinstance(data, list):
                all_items.extend(data)
                break  # plain array — no pagination envelope, take all
            items = data.get("items", []) if isinstance(data, dict) else []
            all_items.extend(items)
            total = (data.get("_meta") or {}).get("totalItems", len(all_items)) if isinstance(data, dict) else len(all_items)
            if len(all_items) >= total or len(items) < page_size:
                break
            page += 1
        return {"items": all_items, "total": len(all_items)}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_create_reporting_entity(code: str, name: str) -> dict:
    """Create a new OSR reporting entity.

    Spec: POST /statutory-reporting/v1/reporting-entities/
    Required: code (unique identifier), name (descriptive name).
    Returns 201 with {id, code, name, isTemplateEntity, lastModified, ...}
    """
    try:
        body = {"code": code, "name": name}
        return await _sr_post("reporting-entities", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_create_financial_period(
    entity_id: str,
    start_date: str,
    end_date: str,
    template_name: str = "",
    template_version: int | None = None,
) -> dict:
    """Create a new financial period for an OSR reporting entity.

    Spec: POST /statutory-reporting/v1/reporting-entities/{entity-id}/financial-periods
    Returns 202 Accepted (async) - response contains operationId to poll with sr_get_operation_status.
    start_date / end_date format: 'YYYY-MM-DD'
    """
    try:
        body: dict = {"startDate": start_date, "endDate": end_date}
        if template_name:    body["templateName"] = template_name
        if template_version is not None: body["templateVersion"] = template_version
        return await _sr_post(f"reporting-entities/{entity_id}/financial-periods", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_open_close_financial_period(entity_id: str, period_id: str, is_closed: bool) -> dict:
    """Open or close an OSR financial period.

    Spec: PUT /statutory-reporting/v1/reporting-entities/{entity-id}/financial-periods/{financial-period-id}
    is_closed=True closes the period; is_closed=False reopens it.
    Returns {financialPeriodId, isClosed}.
    """
    try:
        body = {"isClosed": is_closed}
        return await _sr_put(f"reporting-entities/{entity_id}/financial-periods/{period_id}", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_financial_periods(reporting_entity_id: str) -> dict:
    """List all financial periods for an OSR reporting entity.

    (fixed 2026-08-10) Was a single unpaginated call with no params -- the same silent-
    truncation bug family already found and fixed in sr_get_reporting_entities (which was
    returning 10 of 48 entities). Requests pageSize=500 and loops on _meta.totalItems, and
    returns an explicit `total` so "this entity really has one period" is distinguishable
    from "we only asked for the first page".
    """
    try:
        all_items: list = []
        page, page_size = 1, 500
        while True:
            data = await _sr_get(
                f"reporting-entities/{reporting_entity_id}/financial-periods",
                {"pageSize": page_size, "pageNumber": page},
            )
            if isinstance(data, list):
                all_items.extend(data)
                break                      # plain array -- no pagination envelope
            items = data.get("items", []) if isinstance(data, dict) else []
            all_items.extend(items)
            total = (data.get("_meta") or {}).get("totalItems", len(all_items)) if isinstance(data, dict) else len(all_items)
            if len(all_items) >= total or len(items) < page_size:
                break
            page += 1
        return {"items": all_items, "total": len(all_items)}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_journals(entity_id: str, period_id: str) -> dict:
    """List all journals for an OSR financial period."""
    try:
        return await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/journals")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_create_journal(
    entity_id: str, period_id: str, classification: str, entries: list,
    reference_id: str = "", description: str = "", ending_date: str = "",
    root_entity_code: str = "", root_entity_id: str = "",
    dry_run: bool = False,
) -> dict:
    """Create a journal in OSR.

    Required fields (per v1 spec): classification, entity {code, id}, entries, referenceId, shortDescription, endingDate.
    classification: exact string from sr_get_journal_classifications e.g. 'Original Trial Balance', 'Audit Adjustments', 'Taxation'
    entries: [{code, amount}] - account codes must exist in the period
    root_entity_code / root_entity_id: the entity field. If not supplied, the reporting
      entity's real code is resolved automatically from sr_get_reporting_entities.
      For group entities use the root/parent entity code (e.g. 'UK002').
    ending_date: ISO datetime e.g. '2024-12-31T00:00:00'

    (fixed 2026-08-06: when root_entity_code was omitted the code fell back to
    putting the entity UUID into entity.code. That field is the human entity code
    - live data shows values like "UK010" and "BE001" - so the journal was being
    posted against a code that cannot exist. The real code is now looked up from
    the reporting-entities list, and the call fails with a clear message rather
    than silently sending a UUID if it cannot be resolved.)
    """
    if dry_run:
        return {
            "dry_run": True,
            "would_call": f"POST reporting-entities/{entity_id}/financial-periods/{period_id}/journals",
            "with_args": {"entity_id": entity_id, "period_id": period_id, "classification": classification,
                          "entry_count": len(entries) if entries else 0, "reference_id": reference_id},
            "expected_outcome": f"Journal created with classification '{classification}', {len(entries) if entries else 0} entries",
            "message": "DRY RUN - no data was written. Call again with dry_run=False to execute."
        }
    try:
        import json as _json
        # Handle entries that may arrive as JSON string
        if isinstance(entries, str):
            entries = _json.loads(entries)

        # entity field is required. entity.code is the human code (e.g. "UK010"),
        # never the UUID - resolve it from the reporting entity record.
        entity_uuid = root_entity_id or entity_id
        entity_code = root_entity_code
        if not entity_code:
            try:
                ents = await _sr_get("reporting-entities")
                ents = ents if isinstance(ents, list) else ents.get("items", [])
                for e in ents:
                    if str(e.get("id", "")).lower() == str(entity_uuid).lower():
                        entity_code = e.get("code", "")
                        break
            except Exception:
                entity_code = ""
        if not entity_code:
            return {"error": f"Could not resolve the entity code for reporting entity {entity_uuid}. "
                             "Pass root_entity_code explicitly (e.g. 'UK010') - entity.code must be "
                             "the human entity code, not a UUID."}

        body: dict = {
            "classification": classification,
            "entries": entries,
            "referenceId": reference_id or f"JOSH-{classification[:3].upper()}-001",
            "shortDescription": description or f"{classification} journal",
            "endingDate": ending_date or "2024-12-31T00:00:00",
            "entity": {"code": entity_code, "id": entity_uuid},
        }
        return await _sr_post(f"reporting-entities/{entity_id}/financial-periods/{period_id}/journals", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_delete_journal(entity_id: str, period_id: str, journal_id: str) -> dict:
    """Delete a specific OSR journal. REQUIRES confirmation."""
    try:
        return await _sr_delete(f"reporting-entities/{entity_id}/financial-periods/{period_id}/journals/{journal_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_accounts(entity_id: str, period_id: str) -> dict:
    """Get the chart of accounts for an OSR financial period."""
    try:
        return await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/accounts")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_categories(entity_id: str, period_id: str, level: int = 1) -> dict:
    """Get the category structure for the period.

    level=1 (default): root categories (Balance, SOCIE, Function, Nature, Tax, iXBRL)
    The API requires level=1 to be passed - omitting it causes 400 'Level 1 category structure must be provided'.
    """
    try:
        return await _sr_get(
            f"reporting-entities/{entity_id}/financial-periods/{period_id}/categories",
            params={"level": level}
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_bulk_data(entity_id: str, period_id: str, filter_path: str = "", query_type: str = "", row_id: bool = False) -> dict:
    """Read control path values from the statutory accounts template.

    filter_path: optional path segment filter - must be an EXACT path segment name (e.g. 'Disclosure',
    'ClientSummaryTab'). 'Disclosure' returns all financial statement data (P&L, balance sheet, notes).
    'ClientSummaryTab' returns client metadata. This is NOT a keyword search - wrong values return 404.

    query_type: e.g. 'detailed', 'EmissionsDetailed'
    row_id: True = return UUID row identifiers; False = row numbers
    """
    try:
        params: dict = {}
        if filter_path:  params["filter"] = filter_path
        if query_type:   params["query-type"] = query_type
        if row_id:       params["rowId"] = "true"
        data = await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/data", params)
        # Return only currency-type rows for financial data requests, or all populated rows
        if isinstance(data, list):
            total = len(data)

            # ── Attach each figure's OWN row label before any filtering ─────────────────
            # (added 2026-08-10) OSR note tables label their rows in SIBLING Text cells at the
            # same row index -- dedicated "Description" and "Section" columns:
            #   [... "PropertyPlantEquipment", "Description", "9"] -> "Charge for the year"
            #   [... "PropertyPlantEquipment", "Section",     "9"] -> "B: Depreciation"
            # while the numeric cell's own path carries only the class/period and a bare row
            # index. Previously those Text cells were dropped by the Currency filter below, so
            # every consumer saw figures with no usable label -- which is why a keyword scan of
            # this data found nothing for turnover/PBT/NBV, and why sr_compare_periods produced
            # the SAME label for every row of a note. The labels were always there; we discarded
            # them. Build the index from the FULL raw set first, then enrich.
            _labels: dict = {}
            for r in data:
                if not isinstance(r, dict):
                    continue
                p = r.get("path")
                if not isinstance(p, list) or len(p) < 2:
                    continue
                row_seg = str(p[-1])
                if not row_seg.lstrip("-").isdigit():
                    continue
                col = str(p[-2]).lower()
                if col in ("description", "section"):
                    key = (tuple(str(s) for s in p[:-2]), row_seg)
                    _labels.setdefault(key, {})[col] = r.get("value")

            def _enrich(row: dict) -> dict:
                p = row.get("path")
                if not isinstance(p, list) or not p:
                    return row
                row_seg = str(p[-1])
                if not row_seg.lstrip("-").isdigit():
                    return row
                # Longest matching table prefix wins -- the number of column segments between
                # the table name and the row index varies by table, so probe rather than assume.
                for k in range(len(p) - 1, 0, -1):
                    found = _labels.get((tuple(str(s) for s in p[:k]), row_seg))
                    if found:
                        out = dict(row)
                        if found.get("description"):
                            out["row_label"] = found["description"]
                        if found.get("section"):
                            out["section"] = found["section"]
                        out["table"] = str(p[k - 1])
                        return out
                return row

            # For Disclosure filter: extract only Currency items (the actual financial figures)
            if filter_path == "Disclosure" or not filter_path:
                currency_items = [_enrich(r) for r in data
                                  if r.get("type") == "Currency" and r.get("value") not in (None, "0", "0.00", "")]
                text_items = [r for r in data if r.get("type") in ("Text", "ComboBox") and r.get("value")]
                # Return currency figures + key text fields
                combined = currency_items[:300] + text_items[:50]
                return {
                    "items": combined,
                    "total_rows": total,
                    "currency_figures": len(currency_items),
                    "filter_used": filter_path or "none",
                    "truncated": len(currency_items) > 300,
                    "labelled_figures": sum(1 for r in currency_items[:300] if r.get("row_label")),
                    "note": (f"{len(currency_items)} financial figures found across {total} total data points."
                             + (f" Showing first 300." if len(currency_items) > 300 else "")
                             + " Figures inside note tables carry `row_label` (e.g. 'Charge for the "
                               "year'), `section` (e.g. 'B: Depreciation') and `table` -- read those "
                               "rather than inferring meaning from `path`, whose last segment is only "
                               "a row index. A figure with no row_label sits outside a labelled table.")
                }
            populated = [r for r in data if r.get("value") is not None]
            if len(populated) > 200:
                return {
                    "items": populated[:200],
                    "total_rows": total,
                    "populated_rows": len(populated),
                    "truncated": True,
                    "note": f"Showing 200 of {len(populated)} populated rows."
                }
            return {"items": populated, "total_rows": total, "populated_rows": len(populated)}
        return data
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_update_bulk_data(entity_id: str, period_id: str, updates: list, dry_run: bool = False) -> dict:
    """Write values to control paths. updates: [{url, value}]. REQUIRES confirmation."""
    if dry_run:
        return {
            "dry_run": True,
            "would_call": f"PUT reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/data",
            "with_args": {
                "entity_id": entity_id,
                "period_id": period_id,
                "update_count": len(updates) if updates else 0,
            },
            "expected_outcome": f"{len(updates) if updates else 0} control path values would be updated in the OSR template",
            "message": "DRY RUN - no data was written. Call again with dry_run=False to execute."
        }
    try:
        # Spec: PUT bulk/data - array of ControlPathRequest objects {url, path, description, value}
        return await _sr_put(f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/data", updates)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_entity_structure(entity_id: str, period_id: str) -> dict:
    """Get the entity structure (entities/sub-entities) within an OSR financial period."""
    try:
        return await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/entities")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_report_types(entity_id: str, period_id: str) -> dict:
    """List available report definitions for the period.
    Spec: GET .../report-attributes (NOT report-types - that path does not exist).
    Returns list of {reportId, name} objects. Pass reportId to sr_generate_report().
    """
    try:
        data = await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/report-attributes")
        # Also document the available formats even if no report-attributes returned
        if isinstance(data, list) and not data:
            return {
                "report_attributes": [],
                "available_formats": ["pdf", "ixbrl", "xbrl", "xml"],
                "note": "No report attributes found for this period. The period may need a template assigned first."
            }
        return {"report_attributes": data if isinstance(data, list) else data.get("items", []),
                "available_formats": ["pdf", "ixbrl", "xbrl", "xml"]}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_generate_report(entity_id: str, period_id: str, report_id: str, format: str = "pdf", dry_run: bool = False) -> dict:
    """Request report generation. format: pdf|ixbrl|xbrl|xml. Returns reportRequestId for polling. REQUIRES confirmation."""
    if dry_run:
        return {
            "dry_run": True,
            "would_call": f"POST reporting-entities/{entity_id}/financial-periods/{period_id}/reports",
            "with_args": {"entity_id": entity_id, "period_id": period_id, "report_id": report_id, "format": format},
            "expected_outcome": f"Report generation would be triggered in {format} format, returning a reportRequestId to poll",
            "message": "DRY RUN - no report was generated. Call again with dry_run=False to execute."
        }
    try:
        format_map = {
            "pdf":   "application/pdf",
            "ixbrl": "application/ixbrl-instance+xml",
            "xbrl":  "application/xbrl-instance+xml",
            "xml":   "application/xml-instance+xml",
        }
        accept = format_map.get(format.lower(), "application/pdf")
        body = {"reportId": report_id, "isForReportComparision": False}
        return await _sr_post_with_accept(
            f"reporting-entities/{entity_id}/financial-periods/{period_id}/reports",
            body,
            accept,
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_check_report_status(entity_id: str, report_request_id: str) -> dict:
    """Poll report generation status: PENDING|IN_PROGRESS|SUCCESS|FAILED.
    API: GET reporting-entities/{entity-id}/reports/{id}/status
    (fixed 2026-08-06 â€” was calling a non-existent .../report-requests/{id} path, causing a 404
    on every call regardless of a valid reportRequestId; confirmed against the Statutory Reporting
    Reports API spec, operationId GetReportStatus)."""
    try:
        return await _sr_get(f"reporting-entities/{entity_id}/reports/{report_request_id}/status")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_comparative_periods(entity_id: str, period_id: str) -> dict:
    """List comparative periods (prior years) for an OSR financial period.

    (fixed 2026-08-06: there is no REST comparative-periods resource - verified
    live that GET .../financial-periods/{id}/comparative-periods returns a
    gateway 404 "Resource Not Found". Comparative periods are driven by command
    envelopes posted to reporting-entities/bulk/operations; the
    osr-get-comparative-periods command in the shape below returned 200 with a
    "status":"Success" command result for a real entity/period, and a clean
    "Failed - No Financial Period found" for zeroed ids.)
    """
    try:
        body = {
            "command": "osr-get-comparative-periods",
            "parameters": {"list": [{
                "reportingEntityId": entity_id,
                "financialPeriodId": period_id,
            }]},
        }
        return await _sr_post("reporting-entities/bulk/operations", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_create_comparative_period(entity_id: str, period_id: str, start_date: str, end_date: str = "") -> dict:
    """Create a comparative (prior year) period. start_date/end_date: ISO datetimes. REQUIRES confirmation.

    (fixed 2026-08-06: posted to a REST comparative-periods path that does not
    exist - see sr_get_comparative_periods for the live 404 evidence. Now uses
    the osr-create-comparative-periods command envelope on
    reporting-entities/bulk/operations, whose sibling read command was confirmed
    working live in exactly this shape.)
    """
    try:
        params: dict = {
            "reportingEntityId": entity_id,
            "financialPeriodId": period_id,
            "startDate": start_date,
        }
        if end_date:
            params["endDate"] = end_date
        body = {"command": "osr-create-comparative-periods", "parameters": {"list": [params]}}
        return await _sr_post("reporting-entities/bulk/operations", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_journal_classifications(entity_id: str, period_id: str) -> dict:
    """List available journal classifications e.g. Original Trial Balance, Audit Adjustments."""
    try:
        return await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/journal-classifications")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_regional_settings(entity_id: str, period_id: str) -> dict:
    """Get regional settings (currency format, date format, number format) for the period."""
    try:
        return await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/regional-settings")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# -- Journals (missing) --------------------------------------------------------

async def sr_update_journal(entity_id: str, period_id: str, journal_id: str, classification: str, entries: list, reference_id: str = "", description: str = "", ending_date: str = "") -> dict:
    """Update an existing OSR journal. REQUIRES confirmation.

    `description` sets the journal name (sent as shortDescription).

    (fixed 2026-08-06: sent the body key "description". BalanceSetUpdateRequest
    declares additionalProperties:false and has no such field - the journal name
    is shortDescription - so description edits were silently dropped while the
    rest of the update applied. Live probing could not separate the two shapes
    because this endpoint resolves the journal before validating the body: both
    spellings returned the identical 404 "No Journals found for ... Journal/
    BalanceSet Id : 00000000-...", and editing a real journal on the shared GFN
    tenant was not an acceptable test. The field name is taken from the schema,
    where shortDescription is the only description-like property that exists.)
    """
    try:
        body: dict = {"classification": classification, "entries": entries}
        if reference_id:
            body["referenceId"] = reference_id
        if description:
            body["shortDescription"] = description
        if ending_date:
            body["endingDate"] = ending_date
        return await _sr_put(f"reporting-entities/{entity_id}/financial-periods/{period_id}/journals/{journal_id}", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_tag_journal(entity_id: str, period_id: str, journal_id: str, tags: list) -> dict:
    """Tag a journal with key-value pairs. tags: [{"key": "source.system", "value": "SAP"}]"""
    try:
        body = {"tags": tags}
        return await _sr_put(f"reporting-entities/{entity_id}/financial-periods/{period_id}/journals/{journal_id}/tags", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# -- Period Setup (missing) ----------------------------------------------------

async def sr_create_accounts(entity_id: str, period_id: str, accounts: list) -> dict:
    """Create accounts in bulk. accounts: [{"code": "Revenue", "name": "Revenue", "roundIndependently": false}]. REQUIRES confirmation."""
    try:
        return await _sr_post(f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/accounts", accounts)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def _sr_account_objects(entity_id: str, period_id: str, accounts: list) -> list:
    """Normalise account references into the {id, code, name} objects the API needs.

    Accepts full dicts, or bare id/code strings which are resolved against the
    period's existing accounts.
    """
    existing = []
    need_lookup = any(not isinstance(a, dict) or not (a.get("code") and a.get("name")) for a in accounts or [])
    if need_lookup:
        try:
            data = await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/accounts")
            existing = data if isinstance(data, list) else data.get("items", [])
        except Exception:
            existing = []
    by_id = {str(a.get("id", "")).lower(): a for a in existing}
    by_code = {str(a.get("code", "")): a for a in existing}

    out = []
    for a in accounts or []:
        ref = a if isinstance(a, dict) else {}
        key = (ref.get("id") or ref.get("code") or a) if not isinstance(a, dict) else (ref.get("id") or ref.get("code"))
        match = by_id.get(str(key).lower()) or by_code.get(str(key)) or {}
        obj = {
            "code": ref.get("code") or match.get("code", ""),
            "name": ref.get("name") or match.get("name", ""),
        }
        ident = ref.get("id") or match.get("id")
        if ident:
            obj["id"] = ident
        if "roundIndependently" in ref:
            obj["roundIndependently"] = ref["roundIndependently"]
        elif "roundIndependently" in match:
            obj["roundIndependently"] = match["roundIndependently"]
        out.append(obj)
    return out


async def sr_update_accounts(entity_id: str, period_id: str, accounts: list) -> dict:
    """Update existing accounts in bulk. accounts: [{"id": "...", "code": "...", "name": "New Name"}]. REQUIRES confirmation.

    (fixed 2026-08-06: sent {id, name} only. AccountRequest marks BOTH code and
    name required, so the payload was invalid - verified live that the old shape
    returns 400. Accounts are now normalised to {id, code, name}, looking up the
    missing code/name from the period's account list when the caller supplies
    only an id. The 400 body the API returns here is empty, so the corrected
    shape could not be positively confirmed against a live account without
    modifying real data on the shared GFN tenant; the field requirements are
    taken from the AccountRequest schema.)
    """
    try:
        payload = await _sr_account_objects(entity_id, period_id, accounts)
        return await _sr_put(f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/accounts", payload)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_delete_accounts(entity_id: str, period_id: str, account_ids: list) -> dict:
    """Delete accounts. Accepts ids, codes, or full {code,name} objects. REQUIRES confirmation.

    (fixed 2026-08-06: sent a flat array of id strings. The DELETE body is an
    array of AccountDeleteRequest objects requiring code and name - verified live
    that the flat-string form returns 400. Ids/codes are now resolved to full
    objects from the period's account list. As with sr_update_accounts the 400
    body is empty, so the corrected shape is spec-derived rather than
    live-confirmed - proving it would have meant deleting a real account.)
    """
    try:
        payload = await _sr_account_objects(entity_id, period_id, account_ids)
        missing = [p for p in payload if not p.get("code")]
        if missing:
            return {"error": "Could not resolve these accounts to a code/name in this period; "
                             "pass full {code, name} objects.", "unresolved": missing}
        return await _sr_delete_with_body(f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/accounts", payload)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_currencies(entity_id: str, period_id: str) -> dict:
    """Get currencies and their dates for a financial period."""
    try:
        return await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/currencies")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_category_assignments(entity_id: str, period_id: str, category_id: str) -> dict:
    """Get account assignments for a specific category. Shows which accounts map to which template line."""
    try:
        return await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/categories/{category_id}/assignments")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_currency_links(entity_id: str, period_id: str) -> dict:
    """Get currency link associations (used for multi-currency consolidation)."""
    try:
        return await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/currency-links")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# -- Entity Structure (missing) ------------------------------------------------

async def sr_manage_entity_structure(entity_id: str, period_id: str, command: str, params: dict) -> dict:
    """Add, edit or delete entity structure. command: OSR-Add-Entity-Structure | OSR-Edit-Entity-Structure | OSR-Delete-Entity-Structure. REQUIRES confirmation for add/edit/delete.

    params for add: {code, entityGroup, parentEntityId, entityDefinitionId};
    for edit: {id, code, parentEntityId}; for delete: {id}.

    (fixed 2026-08-06: flattened params into the top level as
    {"command":..., **params}. All three request schemas wrap them as
    {"command":..., "parameters":{"list":[{...}]}} - the same envelope proven
    live on the sibling bulk/operations endpoint. This endpoint could not be used
    to discriminate the two shapes: on the GFN tenant every POST to bulk/entities
    - flat, parameters.list, and parameters-as-dict alike - came back with the
    same 400 "No requests found for the given entityId ... and
    FinancialPeriodId", so the fix follows the schema rather than a live signal.)
    """
    try:
        entries = params if isinstance(params, list) else [params or {}]
        body = {"command": command, "parameters": {"list": entries}}
        return await _sr_post(f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/entities", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_entity_definitions(entity_id: str, period_id: str) -> dict:
    """Get entity definition types for a financial period."""
    try:
        return await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/entity-definitions")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_manage_entity_definition(entity_id: str, period_id: str, command: str, name: str = "", definition_id: str = "") -> dict:
    """Add or delete an entity definition. command: OSR-Add-Entity-Definition | OSR-Delete-Entity-Definition. REQUIRES confirmation.

    (fixed 2026-08-06: the delete path sent "definitionId"; DeleteEntityDefinition
    names the field "id". Live probing could not separate them - deleting a
    non-existent definition returned the same 500 "Object reference not set to an
    instance of an object" for both spellings - so both keys are now sent. The
    endpoint ignores unrecognised keys, making the superset safe, and it
    guarantees the correct one is present.)
    """
    try:
        params: dict = {}
        if name:          params["name"] = name
        if definition_id:
            params["id"] = definition_id
            params["definitionId"] = definition_id
        # Spec requires parameters nested inside {"command": ..., "parameters": {"list": [{...}]}}
        body = {"command": command, "parameters": {"list": [params]}} if params else {"command": command}
        return await _sr_post(f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/entity-definitions", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_compare_periods(entity_id: str, period_ids: list, period_labels: list | None = None) -> dict:
    """Compare financial data across 2 or 3 OSR financial periods for the same entity.
    Fetches bulk/data (Disclosure filter) for each period, aligns Currency figures by path,
    computes movements, and flags material changes (>10% or >?100k).
    period_ids: list of 2 or 3 period_id strings, ordered oldest to newest.
    period_labels: optional list of year labels e.g. ['2022', '2023', '2024']."""
    try:
        if not 2 <= len(period_ids) <= 3:
            return {"error": "Provide 2 or 3 period_ids for comparison"}

        labels = period_labels or [f"Period {i+1}" for i in range(len(period_ids))]

        # Fetch data for all periods concurrently
        import asyncio as _asyncio
        tasks = [sr_get_bulk_data(entity_id, pid, filter_path="Disclosure") for pid in period_ids]
        results = await _asyncio.gather(*tasks)

        # Build path -> value maps for each period (currency figures only), and a
        # path -> human label map from the row labels sr_get_bulk_data now attaches.
        # (2026-08-10) Without this, labels were derived from path segments alone, which for a
        # note table yields the SAME label for every row (the row index is stripped as a digit
        # and everything above it is shared) -- making period comparison output unusable for
        # asset/provision notes. Prefer the row's real Section/Description labels.
        period_maps = []
        path_labels: dict = {}
        for r in results:
            items = r.get("items", []) if isinstance(r, dict) else (r if isinstance(r, list) else [])
            period_maps.append({
                tuple(i["path"]): float(i["value"].replace(",", "")) if i.get("value") and i.get("type") == "Currency" else None
                for i in items if i.get("type") == "Currency"
            })
            for i in items:
                if not isinstance(i, dict) or not i.get("row_label"):
                    continue
                key = tuple(i["path"]) if isinstance(i.get("path"), list) else None
                if key and key not in path_labels:
                    bits = [i.get("table"), i.get("section"), i.get("row_label")]
                    path_labels[key] = " > ".join(str(b) for b in bits if b)

        # Find paths with values in at least the most recent period
        latest_map = period_maps[-1]
        all_paths = set()
        for m in period_maps:
            all_paths |= {p for p, v in m.items() if v is not None and v != 0}

        # Build comparison rows â€” deduplicate by (values tuple) to avoid same figure appearing
        # in multiple disclosure paths (e.g. Revenue appears under "Continuing operations" and "Per Accounts")
        rows = []
        seen_value_signatures = set()
        for path in sorted(all_paths):
            values = [m.get(path) for m in period_maps]
            if all(v is None for v in values):
                continue
            latest = values[-1]
            prior = values[-2] if len(values) >= 2 else None
            if latest is None and prior is None:
                continue

            # Deduplicate: same values tuple already seen -> skip
            sig = tuple(round(v, 0) if v is not None else None for v in values)
            if sig in seen_value_signatures:
                continue
            seen_value_signatures.add(sig)

            # Movement vs prior year
            movement = None
            pct_change = None
            if latest is not None and prior is not None and prior != 0:
                movement = latest - prior
                pct_change = round((movement / abs(prior)) * 100, 1)

            # Flag as material: >100k absolute change OR >25% change
            is_material = False
            if movement is not None:
                is_material = abs(movement) >= 100000 or (pct_change is not None and abs(pct_change) >= 25)

            # Use description from the path â€” prefer elements that look like account names
            # Strip generic segments like 'Disclosure', 'FinancialStatements', numeric row IDs
            # Prefer the row's OWN label (table > section > description). Only fall back to
            # path-derived naming for figures that sit outside a labelled note table -- for
            # note rows that fallback is ambiguous (identical for every row in the table).
            label = path_labels.get(path)
            if not label:
                clean_path = [p for p in path if not p.isdigit() and p not in
                             ("Disclosure", "FinancialStatements", "Current Period", "Prior Period",
                              "Company", "Group", "Per Accounts", "Continuing operations")]
                label = (" > ".join(clean_path[-3:]) if clean_path else " > ".join(path[-3:])) + " [unlabelled row]"

            rows.append({
                "label": label,
                "full_path": " > ".join(path[-5:]),
                "values": values,
                "movement": round(movement, 0) if movement is not None else None,
                "pct_change": pct_change,
                "material": is_material,
            })

        # Sort: material changes first, then by absolute movement
        material = sorted([r for r in rows if r["material"]], key=lambda x: abs(x["movement"] or 0), reverse=True)
        non_material = [r for r in rows if not r["material"]]

        # Slim down each row to reduce response size â€” drop full_path, keep only label+values+movement
        def slim(r):
            return {
                "line": r["label"],
                "values": [round(v, 0) if v is not None else None for v in r["values"]],
                "movement": r["movement"],
                "pct": r["pct_change"],
            }

        return {
            "periods": labels,
            "total_items": len(rows),
            "material_count": len(material),
            "material": [slim(r) for r in material[:20]],  # Top 20 to keep response compact
            "note": f"{len(material)} material movements (>100k or >25%) across {len(rows)} deduplicated financial line items. Values in GBP.",
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_get_proxy_sources(entity_id: str, period_id: str) -> dict:
    """Get proxy element sources - available dropdown options for embedded list fields (e.g. Director, Company secretary)."""
    try:
        return await _sr_get(f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/sources")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# -- Data API (missing) --------------------------------------------------------

async def sr_manage_rows(entity_id: str, period_id: str, command: str, control_path_url: str, row_id: str = "", data: dict = None, dry_run: bool = False) -> dict:
    """Create, delete or edit dynamic rows in template (e.g. director names, subsidiaries). command: CreateRow | DeleteRow | ADD | EDIT | DELETE. REQUIRES confirmation.

    data carries the row locator, e.g.
    {"areaId":..., "headingId":..., "pagegroupId":..., "pageId":..., "tableId":..., "rowCount":1}.

    (checked 2026-08-06: the audit asked for the command casing to change to
    CREATEROW/DELETEROW because that is the enum on CreateControlPathRequest.
    That is WRONG for the deployed API and was NOT applied - verified live that
    "DeleteRow" returns 200 with a proper command result
    ({"command":"DeleteRow","result":[{"message":"Table does not exist.",
    "status":"Failed"...}]}) while "DELETEROW" returns 500 "Value cannot be null.
    (Parameter 'collection')". The spec's own request examples also use the
    PascalCase form, contradicting its enum. Genuinely fixed instead: `data` was
    being merged into the top level of the command object, where the row locator
    fields are not read - they belong inside the `parameters` array entry
    alongside rowId.)
    """
    if dry_run:
        return {
            "dry_run": True,
            "would_call": f"POST reporting-entities/{entity_id}/financial-periods/{period_id}/non-transactional-data",
            "with_args": {"entity_id": entity_id, "period_id": period_id, "command": command, "control_path_url": control_path_url},
            "expected_outcome": f"Row operation '{command}' would be applied at {control_path_url}",
            "message": "DRY RUN - no rows were modified. Call again with dry_run=False to execute."
        }
    try:
        # Spec: POST non-transactional-data - array of command objects, where the
        # row locator lives in the `parameters` array (NOT at the command level).
        cmd: dict = {"command": command}
        if control_path_url:
            cmd["url"] = control_path_url
        entry: dict = dict(data or {})
        if row_id:
            entry.setdefault("rowid", row_id)
            entry.setdefault("rowId", row_id)
        if entry:
            cmd["parameters"] = [entry]
        return await _sr_post(f"reporting-entities/{entity_id}/financial-periods/{period_id}/non-transactional-data", [cmd])
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# -- Operations (missing) ------------------------------------------------------

async def sr_get_operation_status(operation_id: str) -> dict:
    """Poll status of a long-running async OSR operation. Returns Pending|Running|Success|Fail.

    (fixed 2026-08-06: called a bare operations/{id}. Every server URL in the
    Operations spec bakes in a reporting-entities/ or template-entities/ prefix,
    so the real path is reporting-entities/operations/{id} - the same bug class
    as sr_check_report_status. Verified live: the old path returned a bare 404
    with an empty body (unrouted at the gateway), while the prefixed path
    returned 404 {"statusCode":404,"message":"No status found for OperationId :
    00000000-..."} - a real handler responding about a missing resource.)
    """
    try:
        return await _sr_get(f"reporting-entities/operations/{operation_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def sr_template_upgrade(entity_id: str, period_id: str = "", version_to_update: int = 0) -> dict:
    """Upgrade template version for a reporting entity. REQUIRES confirmation. Returns operation_id to poll.

    (fixed 2026-08-06: three faults. The path lacked the reporting-entities/
    prefix that every Operations server URL carries - verified live that bare
    bulk/operations returns an empty 404 while reporting-entities/bulk/operations
    returns 200. The payload also had no `parameters` wrapper and used
    entityId/periodId; the command envelope is
    {"command":..., "parameters":{"list":[{...}]}} with the field named
    reportingEntityId, confirmed live by running osr-get-comparative-periods in
    that exact shape and getting a 200 command result. Finally versionToUpdate is
    an integer, not a string, and osr-template-update takes no period.)
    """
    try:
        try:
            version = int(version_to_update)
        except (TypeError, ValueError):
            return {"error": f"version_to_update must be an integer, got {version_to_update!r}"}
        body = {
            "command": "osr-template-update",
            "parameters": {"list": [{
                "reportingEntityId": entity_id,
                "versionToUpdate": version,
            }]},
        }
        return await _sr_post("reporting-entities/bulk/operations", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# -- Administration (missing) --------------------------------------------------

async def sr_update_regional_settings(entity_id: str, period_id: str, settings_id: str = "", locale: str = "", decimal_separator: str = "", digit_grouping: str = "", currency_symbol: str = "", date_format: str = "") -> dict:
    """Update regional settings for a financial period. REQUIRES confirmation.

    locale is a culture code such as "en-GB" (see sr_get_regional_settings).
    settings_id is optional and is read from the current settings when omitted.

    (fixed 2026-08-06: three faults. The URL had a trailing /{settings_id}
    segment that does not exist - the resource is
    .../financial-periods/{id}/regional-settings, verified live by a successful
    GET on exactly that path. CultureSettings also names the fields
    "LanguageFormat" (capitalised) and "digitGroupingSymbol", not "locale" and
    "digitGrouping", so both of those edits were being dropped. Because PUT
    replaces the whole CultureSettings object, the current settings are now read
    first and only the supplied fields are overridden - otherwise every unset
    field would be blanked. The settings id is carried through as the schema's
    `id` property.)
    """
    try:
        path = f"reporting-entities/{entity_id}/financial-periods/{period_id}/regional-settings"
        current = {}
        try:
            current = await _sr_get(path) or {}
        except Exception:
            current = {}

        body: dict = {
            "LanguageFormat":        locale or current.get("languageFormat", "") or current.get("LanguageFormat", ""),
            "decimalSeparator":      decimal_separator or current.get("decimalSeparator", ""),
            "digitGroupingSymbol":   digit_grouping or current.get("digitGroupingSymbol", ""),
            "currencySymbol":        currency_symbol or current.get("currencySymbol", ""),
            "dateFormat":            date_format or current.get("dateFormat", ""),
        }
        for keep in ("negativeNumberFormat", "negativeCurrencyFormat",
                     "positiveCurrencyFormat", "useNativeDigitsOption"):
            if current.get(keep) is not None:
                body[keep] = current[keep]
        ident = settings_id or current.get("id", "")
        if ident:
            body["id"] = ident
        return await _sr_put(path, body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Template Entities ──────────────────────────────────────────────────────────

async def sr_list_available_templates() -> dict:
    """Discover base and organisational templates actually returned by this OSR tenant.

    Both live endpoints are queried because ``templates`` can return a non-empty base catalogue
    while ``template-entities`` independently contains tenant-provisioned organisational
    templates. Static examples are never returned as provisioning evidence.
    """

    def _first(item: dict, *keys: str) -> Any:
        for key in keys:
            value: Any = item
            for part in key.split("."):
                value = value.get(part) if isinstance(value, dict) else None
            if value not in (None, ""):
                return value
        return None

    def _normalise(item: dict, endpoint: str) -> dict:
        return {
            "name": _first(item, "name", "templateName") or "",
            "code": _first(item, "code", "templateCode") or "",
            "latestVersion": _first(
                item, "latestPublishedVersion", "publishedVersion", "version", "latestVersion", "templateVersion"
            ),
            "description": _first(item, "description") or "",
            "parentTemplate": _first(
                item, "parentTemplate.name", "parentTemplateName", "baseTemplate.name", "baseTemplateName",
                "latestTemplateName", "templateName"
            ) if endpoint == "template-entities" else None,
            "parentVersion": _first(
                item, "parentTemplate.version", "parentTemplateVersion", "baseTemplate.version", "baseTemplateVersion",
                "latestVersion", "templateVersion"
            ) if endpoint == "template-entities" else None,
            "catalogueKind": "organisational_template" if endpoint == "template-entities" else "base_template",
            "apiSource": endpoint,
        }

    discovered: list[dict] = []
    endpoint_results: dict[str, dict] = {}
    for endpoint in ("templates", "template-entities"):
        try:
            data = await _sr_get(endpoint)
            raw_items = data.get("items", data) if isinstance(data, dict) else data
            items = raw_items if isinstance(raw_items, list) else []
            normalised = [_normalise(item, endpoint) for item in items if isinstance(item, dict)]
            discovered.extend(normalised)
            endpoint_results[endpoint] = {"status": "returned", "count": len(normalised)}
        except _PermDenied as exc:
            endpoint_results[endpoint] = {
                "status": "permission_error",
                "http_status": exc.payload.get("status_code"),
                "error": exc.payload,
            }
        except Exception as exc:
            endpoint_results[endpoint] = {"status": "error", "error": str(exc)}

    unique: list[dict] = []
    seen: set[tuple] = set()
    for item in discovered:
        key = (
            item["catalogueKind"], str(item["code"]).casefold(),
            str(item["name"]).casefold(), str(item["latestVersion"]),
        )
        if key not in seen:
            unique.append(item)
            seen.add(key)

    return {
        "items": unique,
        "source": "live_osr_api",
        "provisioningEvidence": bool(unique),
        "apiEndpoints": endpoint_results,
        "fallbackUsed": False,
        "note": (
            "Only templates returned by the selected tenant's OSR APIs are listed."
            if unique else
            "The live OSR APIs returned no templates; no static catalogue was substituted."
        ),
    }


async def sr_create_template_entity(
    code: str,
    name: str,
    template_name: str,
    template_version: int,
    start_date: str,
    end_date: str,
) -> dict:
    """Create a new OSR template entity (the master template applied to reporting entities).

    Spec: POST /statutory-reporting/v1/template-entities/
    Required:
      code            — unique identifier for this template entity (e.g. "OSRTTIFRS01")
      name            — display name (e.g. "OSR Test Template IFRS 01")
      template_name   — TR base template name (e.g. "UK IFRS")
      template_version — TR base template version (e.g. 35)
      start_date      — financial period start (YYYY-MM-DD)
      end_date        — financial period end (YYYY-MM-DD)

    This creates the template entity that can then be applied across reporting entities.
    Returns the created template entity ID and details.
    REQUIRES confirmation before calling.
    """
    try:
        body: dict = {
            "code":            code,
            "name":            name,
            "templateName":    template_name,
            "templateVersion": template_version,
            "startDate":       start_date,
            "endDate":         end_date,
        }
        return await _sr_post("template-entities", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# -- Reports (missing) ---------------------------------------------------------

async def sr_download_report(entity_id: str, report_request_id: str, format: str = "pdf") -> dict:
    """Download a completed report document. format: pdf|ixbrl|xbrl|xml. Returns download URL or content info."""
    try:
        format_map = {
            "pdf":   "application/pdf",
            "ixbrl": "application/ixbrl-instance+xml",
            "xbrl":  "application/xbrl-instance+xml",
            "xml":   "application/xml-instance+xml",
        }
        accept = format_map.get(format.lower(), "application/pdf")
        return await _sr_get_with_accept(f"reporting-entities/{entity_id}/reports/{report_request_id}", accept)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# -- OCT Reports v2 (missing) --------------------------------------------------

async def oct_list_report_definitions() -> dict:
    """List all available OCT report definitions with ID, name and description."""
    try:
        result = await _oct_get("reports/definitions")
        items = result.get("items", []) if isinstance(result, dict) else result
        return {"total": len(items), "definitions": [{"id": r.get("id"), "name": r.get("name"), "description": r.get("description", "")} for r in items]}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_report_definition(report_id: str) -> dict:
    """Get input parameters and output fields for a specific OCT report definition."""
    try:
        return await _oct_get(f"reports/definitions/{report_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_execute_report(report_id: str, parameters: dict) -> dict:
    """Execute an OCT report with parameters. Returns data immediately or operation_id for async.

    Parameter names must match those returned by oct_get_report_definition
    (e.g. "dataset", "entity", "purpose", "from date", "to date") and values must
    be UUIDs, not names.

    (fixed 2026-08-06: was flattening the caller's dict into the top level of the
    body. POST corporate-tax/v1/reports only reads the ReportInput `parameters`
    array - flat keys are silently discarded and the report runs unfiltered
    across every dataset. Now maps the dict into name/value pairs.)
    """
    try:
        if isinstance(parameters, dict) and isinstance(parameters.get("parameters"), list):
            param_list = parameters["parameters"]
        elif isinstance(parameters, list):
            param_list = parameters
        else:
            param_list = [
                {"name": k, "value": str(v)}
                for k, v in (parameters or {}).items()
                if v is not None and v != ""
            ]
        try:
            rid: Any = int(report_id)
        except (TypeError, ValueError):
            rid = report_id
        return await _oct_post("reports/", {"id": rid, "parameters": param_list})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_get_report_operation_status(operation_id: str) -> dict:
    """Check processing status of a queued OCT report (Pending/Processing/Completed/Failed)."""
    try:
        return await _oct_get(f"reports/operations/{operation_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_retrieve_queued_report(report_id: str, page: int = 1, page_size: int = 1000) -> dict:
    """Retrieve paginated output from a completed queued OCT report.

    (fixed 2026-08-06: was sending a `page` query param, which GET
    corporate-tax/v1/reports/{id} does not recognise - verified live, `page=2`
    returned the full unpaged result set. The endpoint takes `offset` and
    `limit`; `page` is now translated into them.)
    """
    try:
        limit = max(1, int(page_size))
        offset = max(0, (max(1, int(page)) - 1) * limit)
        return await _oct_get(f"reports/{report_id}", {"offset": offset, "limit": limit})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# -- OCT Exports (missing) -----------------------------------------------------

async def _oct_export_paged(path: str, body: dict, page: int, page_size: int) -> dict:
    """POST an exports/* request and paginate the result client-side.

    (fixed 2026-08-06: the exports endpoints have no page/pageSize parameters -
    verified live that sending them changed nothing - so slicing is done here.)
    """
    data = await _oct_post(path, body)
    items = data if isinstance(data, list) else data.get("items", [])
    size = max(1, int(page_size))
    start = max(0, (max(1, int(page)) - 1) * size)
    return {
        "total": len(items),
        "page": page,
        "page_size": size,
        "filter_applied": body or "none (all datasets)",
        "items": items[start:start + size],
    }


async def oct_export_notes(dataset_id: str, entity_id: str = "", sheet_id: str = "", status: str = "", page: int = 1, page_size: int = 50) -> dict:
    """Fetch review notes for OCT calculations. Filter by entity, sheet, status.

    (fixed 2026-08-06: sent datasetId/entityId/sheetId, none of which exist on
    ExportNotesRequest - verified live that the response was identical to an
    empty body, so notes from every dataset in the tenant were returned as if
    they belonged to the requested one. Now uses the dataSetName / entityName /
    sheetName filters the API actually implements, and paginates client-side
    because page/pageSize are not honoured either.)
    """
    try:
        body = await _oct_export_filter(dataset_id, entity_id)
        if sheet_id:
            body["sheetName"] = sheet_id
        if status:
            body["status"] = status
        return await _oct_export_paged("exports/notes", body, page, page_size)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_export_queries(dataset_id: str, entity_id: str = "", status: str = "", page: int = 1, page_size: int = 50) -> dict:
    """Fetch queries/review points for OCT calculations.

    (fixed 2026-08-06: same bug as oct_export_notes - datasetId/entityId are not
    part of ExportNotesRequest and were silently ignored, returning all 48
    queries in the tenant for any dataset. Verified live that dataSetName
    correctly narrows the result to the one requested dataset.)
    """
    try:
        body = await _oct_export_filter(dataset_id, entity_id)
        if status:
            body["status"] = status
        return await _oct_export_paged("exports/queries", body, page, page_size)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def oct_export_cell_source(dataset_id: str, entity_id: str, sheet_name: str = "", cell_address: str = "") -> dict:
    """Get source data for calculation cells - shows what drives a specific number.

    (fixed 2026-08-06: CellSourceValueExportRequest spells the keys all-lowercase
    as datasetid/entityid, not datasetId/entityId. Both casings returned HTTP 200
    with an empty body on the GFN tenant so this could not be told apart live;
    both are now sent, which is safe because the exports endpoints ignore keys
    they do not recognise.)
    """
    try:
        body: dict = {
            "datasetid": dataset_id, "entityid": entity_id,
            "datasetId": dataset_id, "entityId": entity_id,
        }
        if sheet_name:
            body["sheetName"] = sheet_name
        if cell_address:
            body["cellAddress"] = cell_address
        return await _oct_post("exports/source", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# -- Tool definitions ----------------------------------------------------------

TOOLS = [
    {
        "name": "oct_get_datasets",
        "description": (
            "List datasets in OneSource Corporate Tax (OCT). The configured product route and "
            "resolved Client Manager client are applied automatically. Optionally filter by "
            "name, tax purpose or year; omit tax_purpose/year to include All."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "search": {"type": "string", "description": "Filter datasets by name"},
                "tax_purpose": {
                    "type": "string",
                    "description": "Exact tax purpose selected from available datasets; omit for All",
                },
                "year": {
                    "type": "integer",
                    "description": "Dataset year selected from available datasets; omit for All",
                },
            },
            "required": [],
        },
    },
    {
        "name": "oct_get_dataset",
        "description": "Get full details for a single OCT dataset including all return/entity information, workbookId, year, status, and entityId values. Use this when you need the entityId or returnId for a dataset.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}}, "required": ["dataset_id"]},
    },
    {
        "name": "oct_get_import_types",
        "description": "Get the types of data that can be imported into a specific OCT dataset.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}}, "required": ["dataset_id"]},
    },
    {
        "name": "oct_get_import_metadata",
        "description": "Get the field structure for a specific import type.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "import_type_id": {"type": "string"}}, "required": ["dataset_id", "import_type_id"]},
    },
    {
        "name": "oct_post_import",
        "description": "Post data into OneSource Corporate Tax (trial balance, legal fees, etc.).",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string"},
                "import_type": {"type": "string"},
                "import_name": {"type": "string"},
                "line_items": {"type": "array", "items": {"type": "object"}},
                "append": {"type": "boolean", "default": False},
                "dry_run": {"type": "boolean", "description": "If true, describe what would happen without executing any writes. Safe for use in shared demo environments.", "default": False},
            },
            "required": ["dataset_id", "import_type", "import_name", "line_items"],
        },
    },
    {
        "name": "oct_check_import_status",
        "description": "Check whether an import operation has completed.",
        "input_schema": {"type": "object", "properties": {"operation_id": {"type": "string"}}, "required": ["operation_id"]},
    },
    {
        "name": "oct_get_sheet_data",
        "description": (
            "Read actual computed values directly from OneSource calculation sheets. "
            "This is the most accurate way to get figures from a UK tax computation - "
            "reads what's in the workbook, not just reports. "
            "Use when you need specific sheet data like 'Income statement', 'Adjustment of profit', "
            "'Legal and professional fees', 'Capital allowances' etc."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "Dataset ID (UUID)"},
                "entity_id": {"type": "string", "description": "Entity ID (UUID) - from the dataset's returns array"},
                "sheet_names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Sheet names to retrieve e.g. ['Income statement', 'Adjustment of profit']",
                },
            },
            "required": ["dataset_id", "entity_id"],
        },
    },
    {
        "name": "oct_delete_all_journals",
        "description": "Delete ALL journals (imports) for a dataset in one operation. Use this for demo reset to clear all imported trial balance data. Much simpler than deleting one at a time.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "Dataset ID (UUID)"},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "oct_get_computation_data",
        "description": (
            "THE PRIMARY TOOL for analysing UK Corporate Tax computation data. "
            "Runs the Computation Reconciliation report (366) and returns line items with description, amount (current), and difference. "
            "Use this for ANY question about what's in a UK tax computation - legal fees, depreciation, entertaining, adjustments, disallowances, income etc. "
            "Use description_filter to narrow to a specific item. "
            "Use prior_year_dataset_id for year-on-year comparison."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "Current year dataset ID (UUID)"},
                "description_filter": {"type": "string", "description": "Optional keyword to filter by description e.g. 'legal', 'depreciation', 'entertaining', 'capital allowances'"},
                "prior_year_dataset_id": {"type": "string", "description": "Optional: prior year dataset ID for YoY comparison"},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "oct_get_accounts_analysis",
        "description": (
            "Run the Adjustment of Profit analysis report against a UK Corporate Tax dataset. "
            "Returns line items grouped by sheet/category/tag with amounts and adjustments. "
            "Use this to answer questions about specific expense categories (e.g. legal fees, depreciation, admin), "
            "YoY comparisons, or to identify tax-sensitive items. "
            "Optionally filter by category keyword and provide a prior year dataset ID for comparison."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "Current year dataset ID (UUID)"},
                "category_filter": {"type": "string", "description": "Optional keyword to filter results e.g. 'legal', 'depreciation', 'admin'"},
                "prior_year_dataset_id": {"type": "string", "description": "Optional: prior year dataset ID for YoY comparison"},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "oct_get_sheets",
        "description": "List all sheets in an OCT calculation with their UUIDs. Required before calling oct_add_sheet_note or oct_add_sheet_query â€” use this to find the sheet_id for the C1 Additions Analysis sheet or any other sheet.",
        "input_schema": {"type": "object", "properties": {
            "dataset_id": {"type": "string"},
            "entity_id":  {"type": "string"},
        }, "required": ["dataset_id", "entity_id"]},
    },
    {
        "name": "oct_add_sheet_note",
        "description": "Add a note to an OCT calculation sheet. Use after importing FA additions to attach CA classification reasoning as a working paper note on the C1 Additions Analysis sheet. Requires sheet_id from oct_get_sheets().",
        "input_schema": {"type": "object", "properties": {
            "dataset_id":    {"type": "string"},
            "entity_id":     {"type": "string"},
            "sheet_id":      {"type": "string", "description": "UUID of the sheet from oct_get_sheets()"},
            "text":          {"type": "string", "description": "Note text â€” include asset codes, pool classifications and HMRC references"},
            "roll_forward":  {"type": "boolean", "description": "Carry note to next year (default true)"},
        }, "required": ["dataset_id", "entity_id", "sheet_id", "text"]},
    },
    {
        "name": "oct_add_sheet_query",
        "description": "Add an open review query to an OCT calculation sheet. Use for assets where pool classification is uncertain â€” creates a query the reviewer sees in OCT and must resolve before sign-off. Requires sheet_id from oct_get_sheets().",
        "input_schema": {"type": "object", "properties": {
            "dataset_id": {"type": "string"},
            "entity_id":  {"type": "string"},
            "sheet_id":   {"type": "string", "description": "UUID of the sheet from oct_get_sheets()"},
            "text":       {"type": "string", "description": "Query text â€” describe what needs review and why"},
        }, "required": ["dataset_id", "entity_id", "sheet_id", "text"]},
    },
    {
        "name": "oct_list_journals",
        "description": "List all journals (imports) for a OneSource dataset. Shows each journal's reference number, description, import type, period and line count. Use this when a user wants to see what data has been imported or wants to identify a journal to delete.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "The OneSource dataset ID (UUID)"},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "oct_delete_journal",
        "description": "Delete a journal (import) from a OneSource dataset. Will fail with a clear message if the calculation is locked - in that case, the user must check out the calculation in the OCT UI first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "The OneSource dataset ID"},
                "journal_id": {"type": "string", "description": "The journal ID to delete (from oct_list_journals)"},
            },
            "required": ["dataset_id", "journal_id"],
        },
    },
    {
        "name": "oct_get_return_status",
        "description": "Get the workflow/filing status of a tax return in OneSource Corporate Tax. Returns status (e.g. Draft, Reviewed, Approved, Filed) and efiling status (e.g. Not Sent, Sent). Use this when asked about return status, workflow status, or whether a computation is draft/filed.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "The OneSource dataset ID (UUID)"},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "oct_search_reports",
        "description": "Search the available OneSource report definitions by keyword to find the right report ID to run. Use this when you need to find the correct report for a specific question (e.g. 'capital allowances', 'loan relationships', 'group relief').",
        "input_schema": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "Search term, e.g. 'capital allowances', 'profits', 'loan relationships'"},
            },
            "required": ["keyword"],
        },
    },
    {
        "name": "oct_run_report",
        "description": "Execute a financial report in OneSource and return the computed data. The report runs asynchronously and results are filtered to the relevant entity. Always provide entity_name so results are filtered correctly.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "The OneSource dataset ID"},
                "report_id": {"type": "integer", "description": "Report ID from oct_search_reports"},
                "entity_name": {"type": "string", "description": "Entity name to filter results, e.g. 'ACME Imports Limited'"},
                "from_date": {"type": "string", "description": "Period start date yyyy-mm-dd"},
                "to_date": {"type": "string", "description": "Period end date yyyy-mm-dd"},
            },
            "required": ["dataset_id", "report_id"],
        },
    },
    {
        "name": "sr_get_reporting_entities",
        "description": "Search for reporting entities in OneSource Statutory Reporting.",
        "input_schema": {"type": "object", "properties": {"search": {"type": "string"}}, "required": []},
    },
    {
        "name": "sr_get_financial_periods",
        "description": "Get financial periods for a statutory reporting entity.",
        "input_schema": {"type": "object", "properties": {"reporting_entity_id": {"type": "string"}}, "required": ["reporting_entity_id"]},
    },
    # -- OSR extended tools -----------------------------------------------------
    {
        "name": "sr_get_journals",
        "description": "List all journals for an OSR financial period - classification, description, reference ID, and entry count.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}}, "required": ["entity_id", "period_id"]},
    },
    {
        "name": "sr_create_journal",
        "description": "Create a journal in ONESOURCE Statutory Reporting. classification e.g. 'Original Trial Balance', 'Audit Adjustments'. entries: [{code, amount}]. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":       {"type": "string"},
                "period_id":       {"type": "string"},
                "classification":  {"type": "string", "description": "e.g. 'Original Trial Balance', 'Audit Adjustments', 'Tax Adjustments'"},
                "entries":         {"type": "array", "items": {"type": "object"}, "description": "List of {code, amount} objects"},
                "reference_id":    {"type": "string"},
                "description":     {"type": "string"},
                "ending_date":     {"type": "string", "description": "ISO date e.g. 2024-12-31"},
                "dry_run":         {"type": "boolean", "description": "If true, describe what would happen without executing any writes. Safe for use in shared demo environments.", "default": False},
            },
            "required": ["entity_id", "period_id", "classification", "entries"],
        },
    },
    {
        "name": "sr_delete_journal",
        "description": "Delete a specific journal from an OSR financial period. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}, "journal_id": {"type": "string"}}, "required": ["entity_id", "period_id", "journal_id"]},
    },
    {
        "name": "sr_get_accounts",
        "description": "Get the chart of accounts (all account codes) for an OSR financial period.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}}, "required": ["entity_id", "period_id"]},
    },
    {
        "name": "sr_get_categories",
        "description": "Get the category structure for an OSR period - Balance, P&L by Function, P&L by Nature, SOCIE, Tax, and iXBRL categories.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}}, "required": ["entity_id", "period_id"]},
    },
    {
        "name": "sr_get_bulk_data",
        "description": "Read control path values from the statutory accounts template. Use filter_path to narrow to a section e.g. 'Revenue', 'Profit'. Best for reading specific figures from the accounts.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}, "filter_path": {"type": "string", "description": "Optional path filter e.g. 'Revenue', 'Profit before tax'"}}, "required": ["entity_id", "period_id"]},
    },
    {
        "name": "sr_update_bulk_data",
        "description": "Write values to control paths in the statutory accounts template. updates: [{url, value}]. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":  {"type": "string"},
                "period_id":  {"type": "string"},
                "updates":    {"type": "array", "items": {"type": "object"}, "description": "List of {url, value} objects"},
                "dry_run":    {"type": "boolean", "description": "If true, describe what would happen without executing any writes. Safe for use in shared demo environments.", "default": False},
            },
            "required": ["entity_id", "period_id", "updates"],
        },
    },
    {
        "name": "sr_get_entity_structure",
        "description": "Get the entity structure (entities and sub-entities) within an OSR financial period.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}}, "required": ["entity_id", "period_id"]},
    },
    {
        "name": "sr_get_report_types",
        "description": "List available report types for an OSR period - PDF statutory accounts, iXBRL for Companies House, XBRL.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}}, "required": ["entity_id", "period_id"]},
    },
    {
        "name": "sr_generate_report",
        "description": "Request generation of a statutory report. format: pdf|ixbrl|xbrl|xml. Returns a reportRequestId - poll with sr_check_report_status. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":  {"type": "string"},
                "period_id":  {"type": "string"},
                "report_id":  {"type": "string", "description": "Report type ID from sr_get_report_types"},
                "format":     {"type": "string", "enum": ["pdf", "ixbrl", "xbrl", "xml"], "default": "pdf"},
                "dry_run":    {"type": "boolean", "description": "If true, describe what would happen without executing any writes. Safe for use in shared demo environments.", "default": False},
            },
            "required": ["entity_id", "period_id", "report_id"],
        },
    },
    {
        "name": "sr_check_report_status",
        "description": "Poll the status of an OSR report generation request: PENDING|IN_PROGRESS|SUCCESS|FAILED.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "report_request_id": {"type": "string"}}, "required": ["entity_id", "report_request_id"]},
    },
    {
        "name": "sr_get_comparative_periods",
        "description": "List comparative (prior year) periods configured for an OSR financial period.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}}, "required": ["entity_id", "period_id"]},
    },
    {
        "name": "sr_compare_periods",
        "description": "Compare financial figures across 2 or 3 OSR financial periods for the same entity. Returns material movements (>?100k or >25% change) with % change, ordered by size. Use for year-on-year accounts review, trend analysis, and identifying material movements across P&L, balance sheet, and disclosures.",
        "input_schema": {"type": "object", "properties": {
            "entity_id": {"type": "string", "description": "OSR reporting entity ID"},
            "period_ids": {"type": "array", "items": {"type": "string"}, "description": "List of 2 or 3 financial period IDs, ordered oldest to newest"},
            "period_labels": {"type": "array", "items": {"type": "string"}, "description": "Optional year labels e.g. ['2022', '2023', '2024']"}
        }, "required": ["entity_id", "period_ids"]},
    },
    {
        "name": "sr_create_comparative_period",
        "description": "Create a comparative (prior year) period in OSR. start_date/end_date: ISO datetimes e.g. 2023-01-01T00:00:00. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}, "start_date": {"type": "string", "description": "ISO datetime e.g. 2023-01-01T00:00:00"}, "end_date": {"type": "string", "description": "ISO datetime e.g. 2023-12-31T00:00:00"}}, "required": ["entity_id", "period_id", "start_date"]},
    },
    {
        "name": "sr_get_journal_classifications",
        "description": "List available journal classifications for an OSR period e.g. Original Trial Balance, Audit Adjustments, Tax Adjustments.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}}, "required": ["entity_id", "period_id"]},
    },
    {
        "name": "sr_get_regional_settings",
        "description": "Get regional settings (currency format, date format, number format) for an OSR financial period.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}}, "required": ["entity_id", "period_id"]},
    },
    {
        "name": "oct_get_all_return_statuses",
        "description": "Gets return status (Draft/Reviewed/Approved/Filed) for all OCT datasets. Used for morning briefing and portfolio-level views. Limited to 20 most recent datasets.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "oct_get_capital_allowances",
        "description": "Gets capital allowances detail (pools, additions, disposals, WDA) by reading the Capital Allowances sheet from OCT.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "entity_id": {"type": "string"}}, "required": ["dataset_id", "entity_id"]},
    },
    {
        "name": "oct_get_loan_relationships",
        "description": "Gets loan relationship income/expense detail from OCT sheet data.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "entity_id": {"type": "string"}}, "required": ["dataset_id", "entity_id"]},
    },
    {
        "name": "oct_get_group_relief",
        "description": "Gets group relief surrenderable losses and claims across all entities in a dataset.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}}, "required": ["dataset_id"]},
    },
    {
        "name": "oct_get_losses",
        "description": "Gets loss position: current year losses, brought forward, carried back from OCT sheet data.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "entity_id": {"type": "string"}}, "required": ["dataset_id", "entity_id"]},
    },
    {
        "name": "oct_get_rd_claim",
        "description": "Gets R&D claim details from OCT if applicable.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "entity_id": {"type": "string"}}, "required": ["dataset_id", "entity_id"]},
    },
    {
        "name": "oct_compare_datasets",
        "description": "Compares two OCT datasets side by side for a given metric. Useful for year-on-year or entity comparisons.",
        "input_schema": {"type": "object", "properties": {"dataset_id_1": {"type": "string"}, "dataset_id_2": {"type": "string"}, "metric": {"type": "string", "description": "e.g. 'legal fees', 'depreciation'"}}, "required": ["dataset_id_1", "dataset_id_2", "metric"]},
    },
    {
        "name": "oct_get_effective_tax_rate",
        "description": "Calculates ETR (tax charge / PBT) with reconciliation to 25% statutory rate. Note: ETR is Josh-calculated (??) from direct API reads (?).",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "entity_id": {"type": "string"}}, "required": ["dataset_id", "entity_id"]},
    },
    {
        "name": "oct_update_return_status",
        "description": "Advances an OCT return's workflow status. Valid values come from oct_get_workflow_statuses: Draft, Ready for Review, Review Complete, Signed off, Ready to file, Filed, Final, E-filling in progress. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "entity_id": {"type": "string"}, "new_status": {"type": "string", "description": "e.g. 'Draft', 'Ready for Review', 'Review Complete', 'Signed off', 'Ready to file'"}, "dry_run": {"type": "boolean", "description": "If true, describe what would happen without executing any writes. Safe for use in shared demo environments.", "default": False}}, "required": ["dataset_id", "entity_id", "new_status"]},
    },
    # -- New tools --------------------------------------------------------------
    {
        "name": "oct_create_dataset",
        "description": "Create a new OCT dataset for a given entity and period. start_date/end_date in YYYY-MM-DD format. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"name": {"type": "string"}, "year": {"type": "integer"}, "start_date": {"type": "string"}, "end_date": {"type": "string"}, "purpose": {"type": "string"}, "entity_id": {"type": "string"}, "template_family": {"type": "string", "default": "UK Standard"}}, "required": ["name", "year", "start_date", "end_date", "purpose", "entity_id"]},
    },
    {
        "name": "oct_rollforward_dataset",
        "description": "Roll forward an OCT dataset to create the next period's return. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "new_name": {"type": "string"}, "start_date": {"type": "string", "description": "YYYY-MM-DD"}, "end_date": {"type": "string", "description": "YYYY-MM-DD"}, "dry_run": {"type": "boolean", "description": "If true, describe what would happen without executing any writes. Safe for use in shared demo environments.", "default": False}}, "required": ["dataset_id", "new_name", "start_date", "end_date"]},
    },
    {
        "name": "oct_get_workflow_statuses",
        "description": "List all available workflow status values for OCT returns.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "oct_add_note",
        "description": "Add a review note or annotation to a specific sheet or cell in an OCT dataset.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "entity_id": {"type": "string"}, "sheet_id": {"type": "string"}, "text": {"type": "string"}, "row_id": {"type": "string"}, "column_id": {"type": "string"}, "location": {"type": "string", "default": "sheet"}, "dry_run": {"type": "boolean", "description": "If true, describe what would happen without executing any writes. Safe for use in shared demo environments.", "default": False}}, "required": ["dataset_id", "entity_id", "sheet_id", "text"]},
    },
    {
        "name": "oct_get_notes",
        "description": "Retrieve all review notes and queries from an OCT dataset.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "entity_id": {"type": "string"}}, "required": []},
    },
    {
        "name": "oct_get_efiling_status",
        "description": "Get the HMRC e-filing submission status for OCT returns. Optionally filter by dataset.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}}, "required": []},
    },
    {
        "name": "oct_generate_ct600",
        "description": "Generate and queue a CT600 e-filing package for HMRC submission. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"workbook_id": {"type": "string"}, "form_code": {"type": "string"}, "display_name": {"type": "string"}, "sender_email": {"type": "string"}, "dry_run": {"type": "boolean", "description": "If true, describe what would happen without executing any writes. Safe for use in shared demo environments.", "default": False}}, "required": ["workbook_id"]},
    },
    {
        "name": "oct_get_entity_hierarchy",
        "description": "Get the group entity hierarchy showing parent/subsidiary relationships in ONESOURCE.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "oct_list_chart_of_accounts",
        "description": "List all charts of accounts configured in ONESOURCE Corporate Tax.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "oct_list_tax_account_mappings",
        "description": "List all tax account mappings (GL code to OCT tax category mappings).",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "oct_export_workbook",
        "description": "Return the URL needed to export the full OCT workbook as Excel (includes all computation sheets and CT600 data).",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "entity_id": {"type": "string"}}, "required": ["dataset_id", "entity_id"]},
    },
    {
        "name": "oct_get_calculation_sheets",
        "description": (
            "Get all sheets present in an OCT calculation for a specific entity. "
            "Returns a categorised list: Income Statement sheets, E&I Analysis sheets, "
            "Capital Allowance sheets, and other sheets. "
            "Use this to understand what E&I Analysis sheets already exist before importing. "
            "entity_id is required for multi-entity datasets — if omitted on a dataset with "
            "more than one entity, the tool returns action_required/entity_select with the "
            "entity list so you can ask the user to pick one. Safe to omit only when "
            "oct_get_datasets shows the dataset has exactly one entity."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "Dataset UUID"},
                "entity_id":  {"type": "string", "description": "Entity UUID. Required for multi-entity datasets; safe to omit only for single-entity datasets."},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "oct_insert_ei_analysis_sheet",
        "description": (
            "Insert a new Expense and Income Analysis sheet into an OCT calculation via API, "
            "ATTACHED TO A SPECIFIC EXISTING ROW -- not dropped generically onto the Income "
            "Statement. sheet_display_name becomes the sheet tab name (e.g. 'Legal fee analysis'). "
            "matching_string MUST be the EXACT description text of the row this sheet analyses "
            "(e.g. 'Audit fees', 'Cost of sales') -- read it verbatim off oct_get_sheet_data, "
            "never paraphrase or guess it. If that row already has its own analysis sheet, the "
            "API returns 'Invalid Sheet (or) Sheet is already inserted' -- pick a different row. "
            "TWO CONFIRMED CASES for parent_sheet_context/parent_block_context/"
            "parent_sheet_original_long_name, live-tested 2026-08-10: "
            "(1) TOP-LEVEL -- row directly on the Income Statement (e.g. 'Cost of sales', "
            "'Turnover'): parent_sheet_context='Income statement', parent_block_context is "
            "'Gross profit/loss' / 'Operating profit/loss' (default) / 'Profit/loss before tax' "
            "depending which subtotal the row falls before, parent_sheet_original_long_name="
            "'Income statement' (same as parent_sheet_context -- this is the default if left "
            "unset). (2) NESTED -- row inside an ALREADY-EXISTING analysis sheet (e.g. 'Audit "
            "fees' inside 'Administrative expenses'): parent_sheet_context is the FULL path from "
            "root to the CONTAINING sheet, pipe-separated, e.g. 'Income statement|Operating "
            "profit/loss|Administrative expenses' (find the containing sheet's own section the "
            "same way as case 1, then append its name), parent_block_context='Accounts analysis', "
            "and CRITICALLY parent_sheet_original_long_name MUST be the fixed constant 'Expense "
            "and income analysis' -- NOT the row name or the containing sheet's name (this is the "
            "single most common mistake and is the default when parent_sheet_context contains "
            "'|', so usually just leave parent_sheet_original_long_name unset for nested inserts "
            "too). If unsure which section a row or containing sheet sits in, call "
            "oct_get_sheet_data on the Income Statement first and find which subtotal (Gross "
            "profit/Operating profit/Profit before tax) it falls before -- do not guess. "
            "REQUIRES user confirmation."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id":            {"type": "string"},
                "workbook_id":           {"type": "string", "description": "Workbook ID from the dataset"},
                "sheet_display_name":    {"type": "string", "description": "Name for the new sheet tab"},
                "matching_string":       {"type": "string", "description": "EXACT description text of the row this sheet attaches to -- required for the sheet to parent correctly, not optional in practice"},
                "parent_sheet_context":  {"type": "string", "default": "Income statement", "description": "'Income statement' for a top-level row, or the full pipe-separated path to the containing sheet for a nested row (see tool description)"},
                "parent_block_context":  {"type": "string", "default": "Operating profit/loss"},
                "parent_sheet_original_long_name": {"type": "string", "description": "Usually leave unset -- defaults correctly to 'Income statement' (top-level) or 'Expense and income analysis' (nested) based on parent_sheet_context. Only set explicitly if that default is wrong."},
            },
            "required": ["dataset_id", "workbook_id", "sheet_display_name", "matching_string"],
        },
    },
    # -- SR Journals (new) ------------------------------------------------------
    {
        "name": "sr_update_journal",
        "description": "Update an existing OSR journal (classification, entries, reference, description). REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":      {"type": "string"},
                "period_id":      {"type": "string"},
                "journal_id":     {"type": "string"},
                "classification": {"type": "string"},
                "entries":        {"type": "array", "items": {"type": "object"}, "description": "List of {code, amount} objects"},
                "reference_id":   {"type": "string"},
                "description":    {"type": "string"},
                "ending_date":    {"type": "string", "description": "ISO date e.g. 2024-12-31"},
            },
            "required": ["entity_id", "period_id", "journal_id", "classification", "entries"],
        },
    },
    {
        "name": "sr_tag_journal",
        "description": "Tag an OSR journal with key-value metadata pairs, e.g. source system. tags: [{\"key\": \"source.system\", \"value\": \"SAP\"}].",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":  {"type": "string"},
                "period_id":  {"type": "string"},
                "journal_id": {"type": "string"},
                "tags":       {"type": "array", "items": {"type": "object"}, "description": "List of {key, value} pairs"},
            },
            "required": ["entity_id", "period_id", "journal_id", "tags"],
        },
    },
    # -- SR Period Setup (new) -------------------------------------------------
    {
        "name": "sr_create_accounts",
        "description": "Create accounts in bulk for an OSR financial period. accounts: [{\"code\": \"Revenue\", \"name\": \"Revenue\", \"roundIndependently\": false}]. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":  {"type": "string"},
                "period_id":  {"type": "string"},
                "accounts":   {"type": "array", "items": {"type": "object"}, "description": "List of {code, name, roundIndependently} objects"},
            },
            "required": ["entity_id", "period_id", "accounts"],
        },
    },
    {
        "name": "sr_update_accounts",
        "description": "Update existing accounts in bulk for an OSR financial period. accounts: [{\"id\": \"...\", \"code\": \"...\", \"name\": \"New Name\"}] - code and name are both required by the API; if you pass only an id the code/name are looked up automatically. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":  {"type": "string"},
                "period_id":  {"type": "string"},
                "accounts":   {"type": "array", "items": {"type": "object"}, "description": "List of {id, ...fields} objects"},
            },
            "required": ["entity_id", "period_id", "accounts"],
        },
    },
    {
        "name": "sr_delete_accounts",
        "description": "Delete accounts from an OSR financial period. Accepts account ids, codes, or full {code, name} objects - ids/codes are resolved automatically. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":   {"type": "string"},
                "period_id":   {"type": "string"},
                "account_ids": {"type": "array", "items": {"type": "string"}, "description": "List of account IDs to delete"},
            },
            "required": ["entity_id", "period_id", "account_ids"],
        },
    },
    {
        "name": "sr_get_currencies",
        "description": "Get currencies and their exchange rate dates configured for an OSR financial period.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}}, "required": ["entity_id", "period_id"]},
    },
    {
        "name": "sr_get_category_assignments",
        "description": "Get account assignments for a specific OSR category - shows which accounts map to which statutory accounts template line.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":   {"type": "string"},
                "period_id":   {"type": "string"},
                "category_id": {"type": "string", "description": "Category ID from sr_get_categories"},
            },
            "required": ["entity_id", "period_id", "category_id"],
        },
    },
    {
        "name": "sr_get_currency_links",
        "description": "Get currency link associations for an OSR financial period - used for multi-currency consolidation.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}}, "required": ["entity_id", "period_id"]},
    },
    # -- SR Entity Structure (new) ---------------------------------------------
    {
        "name": "sr_manage_entity_structure",
        "description": "Add, edit or delete entity structure entries in an OSR period. command: OSR-Add-Entity-Structure | OSR-Edit-Entity-Structure | OSR-Delete-Entity-Structure. params varies by command. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":  {"type": "string"},
                "period_id":  {"type": "string"},
                "command":    {"type": "string", "enum": ["OSR-Add-Entity-Structure", "OSR-Edit-Entity-Structure", "OSR-Delete-Entity-Structure"]},
                "params":     {"type": "object", "description": "Command-specific parameters"},
            },
            "required": ["entity_id", "period_id", "command", "params"],
        },
    },
    {
        "name": "sr_get_entity_definitions",
        "description": "Get entity definition types available for an OSR financial period.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}}, "required": ["entity_id", "period_id"]},
    },
    {
        "name": "sr_manage_entity_definition",
        "description": "Add or delete an entity definition in an OSR period. command: OSR-Add-Entity-Definition | OSR-Delete-Entity-Definition. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":     {"type": "string"},
                "period_id":     {"type": "string"},
                "command":       {"type": "string", "enum": ["OSR-Add-Entity-Definition", "OSR-Delete-Entity-Definition"]},
                "name":          {"type": "string", "description": "Definition name (for add)"},
                "definition_id": {"type": "string", "description": "Definition ID (for delete)"},
            },
            "required": ["entity_id", "period_id", "command"],
        },
    },
    {
        "name": "sr_get_proxy_sources",
        "description": "Get proxy element sources for an OSR period - available dropdown options for embedded list fields such as Director or Company Secretary.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "period_id": {"type": "string"}}, "required": ["entity_id", "period_id"]},
    },
    # -- SR Data API (new) -----------------------------------------------------
    {
        "name": "sr_manage_rows",
        "description": "Create, delete or edit dynamic rows in the statutory accounts template (e.g. director names, subsidiary lists). command: CreateRow | DeleteRow | ADD | EDIT | DELETE. control_path_url identifies the repeating section. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":        {"type": "string"},
                "period_id":        {"type": "string"},
                "command":          {"type": "string", "description": "CreateRow | DeleteRow | ADD | EDIT | DELETE"},
                "control_path_url": {"type": "string", "description": "Control path URL identifying the repeating section"},
                "row_id":           {"type": "string", "description": "Row ID (required for DeleteRow/EDIT/DELETE)"},
                "data":             {"type": "object", "description": "Additional data fields for the row"},
                "dry_run":          {"type": "boolean", "description": "If true, describe what would happen without executing any writes. Safe for use in shared demo environments.", "default": False},
            },
            "required": ["entity_id", "period_id", "command", "control_path_url"],
        },
    },
    # -- SR Operations (new) ---------------------------------------------------
    {
        "name": "sr_get_operation_status",
        "description": "Poll the status of a long-running async OSR operation (e.g. template upgrade). Returns Pending|Running|Success|Fail.",
        "input_schema": {"type": "object", "properties": {"operation_id": {"type": "string"}}, "required": ["operation_id"]},
    },
    {
        "name": "sr_template_upgrade",
        "description": "Upgrade the template version for an OSR reporting entity. Returns an operationId inside commandResponse - poll it with sr_get_operation_status, because the command reports Success as soon as it is QUEUED and an invalid version only fails later. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":        {"type": "string"},
                "period_id":        {"type": "string", "description": "Unused by this command; safe to omit"},
                "version_to_update": {"type": "integer", "description": "Target template version as an INTEGER, e.g. 34"},
            },
            "required": ["entity_id", "version_to_update"],
        },
    },
    # -- SR Administration (new) -----------------------------------------------
    {
        "name": "sr_update_regional_settings",
        "description": "Update regional settings (locale, decimal separator, digit grouping, currency symbol, date format) for an OSR financial period. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":        {"type": "string"},
                "period_id":        {"type": "string"},
                "settings_id":      {"type": "string", "description": "Optional - read automatically from the current settings if omitted"},
                "locale":           {"type": "string", "description": "Culture code e.g. 'en-GB'"},
                "decimal_separator": {"type": "string"},
                "digit_grouping":   {"type": "string", "description": "Digit grouping symbol e.g. ','"},
                "currency_symbol":  {"type": "string"},
                "date_format":      {"type": "string", "description": "e.g. 'dd/MM/yyyy'"},
            },
            "required": ["entity_id", "period_id"],
        },
    },
    # -- SR Template Entities (new) -------------------------------------------
    {
        "name": "sr_list_available_templates",
        "description": "List OSR templates available on this tenant — both TR base templates (UK IFRS, UK FRS 102, US Corporate, etc.) and any published organisational templates. Returns name, version, and a label string ready for display. Use before sr_create_template_entity to let the user pick the base template.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "sr_create_template_entity",
        "description": "Create a new OSR organisational template entity by selecting a TR base template (e.g. UK IFRS v35) and setting the financial period dates. The org template can then be customised in the OSR UI, published, and applied to reporting entities. REQUIRES user confirmation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "code":             {"type": "string", "description": "Unique code for the template entity (e.g. OSRTTIFRS01)"},
                "name":             {"type": "string", "description": "Display name (e.g. OSR Test Template IFRS 01)"},
                "template_name":    {"type": "string", "description": "TR base template name (e.g. UK IFRS)"},
                "template_version": {"type": "integer", "description": "TR base template version (e.g. 35)"},
                "start_date":       {"type": "string", "description": "Financial period start date YYYY-MM-DD"},
                "end_date":         {"type": "string", "description": "Financial period end date YYYY-MM-DD"},
            },
            "required": ["code", "name", "template_name", "template_version", "start_date", "end_date"],
        },
    },
    # -- SR Reports download (new) ---------------------------------------------
    {
        "name": "sr_download_report",
        "description": "Download a completed OSR report document. format: pdf|ixbrl|xbrl|xml. Use sr_check_report_status first to confirm SUCCESS status.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":         {"type": "string"},
                "report_request_id": {"type": "string", "description": "Report request ID from sr_generate_report"},
                "format":            {"type": "string", "enum": ["pdf", "ixbrl", "xbrl", "xml"], "default": "pdf"},
            },
            "required": ["entity_id", "report_request_id"],
        },
    },
    # -- OCT Reports v2 (new) --------------------------------------------------
    {
        "name": "oct_list_report_definitions",
        "description": "List all available OCT report definitions with their ID, name and description. Use this to discover report IDs before calling oct_execute_report.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "oct_get_report_definition",
        "description": "Get the input parameters and output fields for a specific OCT report definition.",
        "input_schema": {"type": "object", "properties": {"report_id": {"type": "string", "description": "Report definition ID"}}, "required": ["report_id"]},
    },
    {
        "name": "oct_execute_report",
        "description": "Execute an OCT report with specified parameters. May return data immediately or an operation_id for async retrieval.",
        "input_schema": {
            "type": "object",
            "properties": {
                "report_id":  {"type": "string", "description": "Report definition ID"},
                "parameters": {"type": "object", "description": "Report parameters e.g. {\"datasetId\": \"...\", \"entityId\": \"...\"}"},
            },
            "required": ["report_id", "parameters"],
        },
    },
    {
        "name": "oct_get_report_operation_status",
        "description": "Check the processing status of a queued OCT report: Pending|Processing|Completed|Failed.",
        "input_schema": {"type": "object", "properties": {"operation_id": {"type": "string"}}, "required": ["operation_id"]},
    },
    {
        "name": "oct_retrieve_queued_report",
        "description": "Retrieve paginated output from a completed queued OCT report.",
        "input_schema": {"type": "object", "properties": {"report_id": {"type": "string", "description": "Run/report ID"}, "page": {"type": "integer", "default": 1}, "page_size": {"type": "integer", "description": "Rows per page (default 1000)", "default": 1000}}, "required": ["report_id"]},
    },
    # -- OCT Exports (new) -----------------------------------------------------
    {
        "name": "oct_export_notes",
        "description": "Fetch review notes for OCT calculations. Filter by entity, sheet, or status. Use oct_get_notes for a simpler combined notes+queries view.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string"},
                "entity_id":  {"type": "string"},
                "sheet_id":   {"type": "string"},
                "status":     {"type": "string"},
                "page":       {"type": "integer", "default": 1},
                "page_size":  {"type": "integer", "default": 50},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "oct_export_queries",
        "description": "Fetch queries/review points for OCT calculations. Filter by entity or status.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string"},
                "entity_id":  {"type": "string"},
                "status":     {"type": "string"},
                "page":       {"type": "integer", "default": 1},
                "page_size":  {"type": "integer", "default": 50},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "oct_export_cell_source",
        "description": "Get source data for a specific calculation cell - shows what drives a particular number in OCT.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id":   {"type": "string"},
                "entity_id":    {"type": "string"},
                "sheet_name":   {"type": "string"},
                "cell_address": {"type": "string", "description": "Cell address e.g. B5"},
            },
            "required": ["dataset_id", "entity_id"],
        },
    },
    # -- New Dataset Management tools ------------------------------------------
    {
        "name": "oct_update_dataset",
        "description": "Update an existing OCT dataset (name, year, purpose). REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "name": {"type": "string"}, "year": {"type": "integer"}, "purpose": {"type": "string"}}, "required": ["dataset_id"]},
    },
    {
        "name": "oct_delete_dataset",
        "description": "Delete an OCT dataset. archive=True archives instead of deletes. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "archive": {"type": "boolean", "default": False}}, "required": ["dataset_id"]},
    },
    {
        "name": "oct_get_dataset_statuses",
        "description": "Get all available calculation status definitions in OCT.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "oct_get_insertable_sheets",
        "description": "List sheets that can be inserted for a given OCT template.",
        "input_schema": {"type": "object", "properties": {"template_id": {"type": "string"}, "template_name": {"type": "string"}}, "required": ["template_id", "template_name"]},
    },
    {
        "name": "oct_check_sheet_exists",
        "description": "Check whether a named sheet exists in an OCT workbook.",
        "input_schema": {"type": "object", "properties": {"workbook_id": {"type": "string"}, "sheet_name": {"type": "string", "description": "The sheet's original long name (case insensitive)"}, "display_name": {"type": "string", "description": "Optional display name, for non-unique sheets"}}, "required": ["workbook_id", "sheet_name"]},
    },
    {
        "name": "oct_update_workbook_status",
        "description": "Update the status of an OCT calculation workbook. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"workbook_id": {"type": "string"}, "status": {"type": "string"}}, "required": ["workbook_id", "status"]},
    },
    {
        "name": "oct_get_efiling_form_codes",
        "description": "Get all applicable e-filing form codes (CT600, CIR etc.) for an OCT calculation workbook.",
        "input_schema": {"type": "object", "properties": {"workbook_id": {"type": "string"}}, "required": ["workbook_id"]},
    },
    {
        "name": "oct_get_dataset_operation_status",
        "description": "Get the status of an async OCT dataset operation by operation ID.",
        "input_schema": {"type": "object", "properties": {"operation_id": {"type": "string"}}, "required": ["operation_id"]},
    },
    {
        "name": "oct_queue_efiling_package",
        "description": "Queue an e-filing package for an OCT calculation workbook. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"workbook_id": {"type": "string"}, "form_code": {"type": "string"}, "display_name": {"type": "string"}, "sender_email": {"type": "string"}}, "required": ["workbook_id", "form_code"]},
    },
    {
        "name": "oct_search_efiled_returns",
        "description": "Search for e-filed CT returns within a date range. period_start and period_end in ISO format. Only the date range is filtered server-side; entity_name is matched client-side.",
        "input_schema": {"type": "object", "properties": {"period_start": {"type": "string", "description": "ISO date e.g. 2024-01-01"}, "period_end": {"type": "string", "description": "ISO date e.g. 2024-12-31"}, "entity_name": {"type": "string"}, "purpose": {"type": "string", "description": "Optional dataset purpose e.g. 'Tax return'"}}, "required": ["period_start", "period_end"]},
    },
    # -- New Imports tools -----------------------------------------------------
    {
        "name": "oct_single_cell_import",
        "description": "Import data directly to specific named cells in an OCT calculation. cells: [{\"rangeName\": \"CellName\", \"value\": \"...\"}]. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id":  {"type": "string"},
                "workbook_id": {"type": "string"},
                "cells":       {"type": "array", "items": {"type": "object"}, "description": "List of {rangeName, value} objects"},
            },
            "required": ["dataset_id", "workbook_id", "cells"],
        },
    },
    # -- New Chart of Accounts tools -------------------------------------------
    {
        "name": "oct_create_chart_of_accounts",
        "description": "Create a new chart of accounts in OCT. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"name": {"type": "string"}, "year": {"type": "integer"}}, "required": ["name", "year"]},
    },
    {
        "name": "oct_update_chart_of_accounts",
        "description": "Add account code entries to an existing OCT chart of accounts. entries: [{\"code\": \"...\", \"description\": \"...\"}]. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "coa_id":  {"type": "string"},
                "entries": {"type": "array", "items": {"type": "object"}, "description": "List of {code, description} objects"},
            },
            "required": ["coa_id", "entries"],
        },
    },
    # -- New Tax Account Mapping tools -----------------------------------------
    {
        "name": "oct_create_tax_account_mapping",
        "description": "Create a new tax account mapping in OCT. dataset_id is MANDATORY - the API rejects the request without it. import_type_id is the import type NAME e.g. 'Trial balance'. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"name": {"type": "string"}, "year": {"type": "integer"}, "coa_id": {"type": "string", "description": "Chart of accounts ID"}, "import_type_id": {"type": "string", "description": "Import type name e.g. 'Trial balance'"}, "template_id": {"type": "string"}, "dataset_id": {"type": "string", "description": "REQUIRED - the dataset this mapping belongs to"}, "map_type": {"type": "string", "description": "Mapping type e.g. 'Dataset'", "default": "Dataset"}}, "required": ["name", "year", "coa_id", "import_type_id", "template_id", "dataset_id"]},
    },
    {
        "name": "oct_update_tax_account_mapping",
        "description": "Add or update entries in an existing OCT tax account mapping. entries: [{\"mapTarget\": \"<tax account code>\", \"accountCode\": [\"<coa code>\", ...]}] - accountCode is a LIST. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "mapping_id": {"type": "string"},
                "entries":    {"type": "array", "items": {"type": "object"}, "description": "List of {mapTarget, accountCodes} objects"},
            },
            "required": ["mapping_id", "entries"],
        },
    },
    # -- New Master Data tools -------------------------------------------------
    {
        "name": "oct_list_entities",
        "description": "List all entities configured in the OCT system. Optionally filter by name.",
        "input_schema": {"type": "object", "properties": {"search": {"type": "string", "description": "Filter by entity name"}}, "required": []},
    },
    {
        "name": "oct_create_entity",
        "description": "Create a new entity in the OCT system. jurisdiction must be the 2-letter jurisdiction ID from oct_get_jurisdictions (e.g. 'gb'), NOT a country name. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"name": {"type": "string"}, "short_name": {"type": "string"}, "jurisdiction": {"type": "string", "description": "2-letter jurisdiction ID from oct_get_jurisdictions, e.g. 'gb'"}, "legal_entity_type": {"type": "string", "description": "e.g. 'Company'", "default": "Company"}, "tax_id": {"type": "string"}, "identifier": {"type": "string"}}, "required": ["name", "short_name", "jurisdiction"]},
    },
    {
        "name": "oct_get_entity",
        "description": "Get full details of a specific OCT entity by ID.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}}, "required": ["entity_id"]},
    },
    {
        "name": "oct_update_entity",
        "description": "Update an existing OCT entity. Unsupplied fields keep their current values. jurisdiction is the 2-letter jurisdiction ID (e.g. 'gb'). REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}, "name": {"type": "string"}, "short_name": {"type": "string"}, "jurisdiction": {"type": "string", "description": "2-letter jurisdiction ID, e.g. 'gb'"}, "tax_id": {"type": "string"}, "legal_entity_type": {"type": "string", "description": "e.g. 'Company'"}}, "required": ["entity_id"]},
    },
    {
        "name": "oct_delete_entity",
        "description": "Delete an OCT entity. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}}, "required": ["entity_id"]},
    },
    {
        "name": "oct_get_currencies",
        "description": "List all currencies supported by OCT (used for import source currency configuration).",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "oct_get_jurisdictions",
        "description": "List all jurisdictions supported in OCT.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "oct_get_dataset_purposes",
        "description": "List all dataset purpose types in OCT (e.g. Tax Return, Provision).",
        "input_schema": {"type": "object", "properties": {"only_active": {"type": "boolean", "default": True}}, "required": []},
    },
    {
        "name": "oct_get_template_families",
        "description": "List all licensed template families in OCT with their tax type and tax regime.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "oct_get_templates_in_family",
        "description": "List all templates within a specific OCT template family.",
        "input_schema": {"type": "object", "properties": {"family_id": {"type": "string"}}, "required": ["family_id"]},
    },
    {
        "name": "oct_add_entity_to_hierarchy",
        "description": "Add entities to a group hierarchy node in OCT. entity_ids: list of entity UUIDs to add. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "node_id":    {"type": "string", "description": "Hierarchy node ID"},
                "entity_ids": {"type": "array", "items": {"type": "string"}, "description": "List of entity IDs to add (names are resolved automatically)"},
                "node_name":  {"type": "string", "description": "Name of the parent hierarchy node"},
                "operation_type": {"type": "integer", "description": "1 = add to hierarchy, -1 = edit hierarchy", "default": 1},
            },
            "required": ["node_id", "entity_ids"],
        },
    },
    {
        "name": "oct_remove_entity_from_hierarchy",
        "description": "Remove an entity from the OCT group hierarchy by node ID. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"node_id": {"type": "string"}}, "required": ["node_id"]},
    },
    # -- Missing tools ---------------------------------------------------------
    {
        "name": "oct_list_datasets",
        "description": "List all datasets in OneSource Corporate Tax (OCT). Alias for oct_get_datasets. Optionally filter by name.",
        "input_schema": {"type": "object", "properties": {"search": {"type": "string", "description": "Filter datasets by name"}}, "required": []},
    },
    {
        "name": "sr_create_reporting_entity",
        "description": "Create a new reporting entity in OneSource Statutory Reporting. code must be unique. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Unique identifier code for the entity"},
                "name": {"type": "string", "description": "Descriptive name for the entity"},
            },
            "required": ["code", "name"],
        },
    },
    {
        "name": "sr_create_financial_period",
        "description": "Create a new financial period for an OSR reporting entity. Returns an operationId - poll with sr_get_operation_status. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":        {"type": "string", "description": "Reporting entity ID"},
                "start_date":       {"type": "string", "description": "Period start date YYYY-MM-DD"},
                "end_date":         {"type": "string", "description": "Period end date YYYY-MM-DD"},
                "template_name":    {"type": "string", "description": "Optional: template name to use"},
                "template_version": {"type": "integer", "description": "Optional: template version number"},
            },
            "required": ["entity_id", "start_date", "end_date"],
        },
    },
    {
        "name": "sr_open_close_financial_period",
        "description": "Open or close an OSR financial period. is_closed=true closes it; is_closed=false reopens it. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id": {"type": "string"},
                "period_id": {"type": "string"},
                "is_closed": {"type": "boolean", "description": "true to close the period, false to reopen it"},
            },
            "required": ["entity_id", "period_id", "is_closed"],
        },
    },
]

HANDLERS = {
    "oct_get_datasets":           lambda args: oct_get_datasets(**args),
    "oct_get_dataset":            lambda args: oct_get_dataset(**args),
    "oct_get_import_types":       lambda args: oct_get_import_types(**args),
    "oct_get_import_metadata":    lambda args: oct_get_import_metadata(**args),
    "oct_post_import":            lambda args: oct_post_import(**args),
    "oct_check_import_status":    lambda args: oct_check_import_status(**args),
    "oct_get_sheet_data":         lambda args: oct_get_sheet_data(**args),
    "oct_delete_all_journals":    lambda args: oct_delete_all_journals(**args),
    "oct_get_computation_data":   lambda args: oct_get_computation_data(**args),
    "oct_get_accounts_analysis":  lambda args: oct_get_accounts_analysis(**args),
    "oct_list_journals":          lambda args: oct_list_journals(**args),
    "oct_delete_journal":         lambda args: oct_delete_journal(**args),
    "oct_get_return_status":      lambda args: oct_get_return_status(**args),
    "oct_get_sheets":             lambda args: oct_get_sheets(**args),
    "oct_add_sheet_note":         lambda args: oct_add_sheet_note(**args),
    "oct_add_sheet_query":        lambda args: oct_add_sheet_query(**args),
    "oct_search_reports":         lambda args: oct_search_reports(**args),
    "oct_run_report":             lambda args: oct_run_report(**args),
    "sr_get_reporting_entities":   lambda args: sr_get_reporting_entities(**args),
    "sr_get_financial_periods":    lambda args: sr_get_financial_periods(**args),
    "sr_get_journals":             lambda args: sr_get_journals(**args),
    "sr_create_journal":           lambda args: sr_create_journal(**args),
    "sr_delete_journal":           lambda args: sr_delete_journal(**args),
    "sr_get_accounts":             lambda args: sr_get_accounts(**args),
    "sr_get_categories":           lambda args: sr_get_categories(**args),
    "sr_get_bulk_data":            lambda args: sr_get_bulk_data(**args),
    "sr_update_bulk_data":         lambda args: sr_update_bulk_data(**args),
    "sr_compare_periods":          lambda args: sr_compare_periods(**args),
    "sr_get_entity_structure":     lambda args: sr_get_entity_structure(**args),
    "sr_get_report_types":         lambda args: sr_get_report_types(**args),
    "sr_generate_report":          lambda args: sr_generate_report(**args),
    "sr_check_report_status":      lambda args: sr_check_report_status(**args),
    "sr_get_comparative_periods":  lambda args: sr_get_comparative_periods(**args),
    "sr_create_comparative_period": lambda args: sr_create_comparative_period(**args),
    "sr_get_journal_classifications": lambda args: sr_get_journal_classifications(**args),
    "sr_get_regional_settings":    lambda args: sr_get_regional_settings(**args),
    "oct_get_all_return_statuses": lambda args: oct_get_all_return_statuses(**args),
    "oct_get_capital_allowances": lambda args: oct_get_capital_allowances(**args),
    "oct_get_loan_relationships": lambda args: oct_get_loan_relationships(**args),
    "oct_get_group_relief":       lambda args: oct_get_group_relief(**args),
    "oct_get_losses":             lambda args: oct_get_losses(**args),
    "oct_get_rd_claim":           lambda args: oct_get_rd_claim(**args),
    "oct_compare_datasets":            lambda args: oct_compare_datasets(**args),
    "oct_get_effective_tax_rate":      lambda args: oct_get_effective_tax_rate(**args),
    "oct_update_return_status":        lambda args: oct_update_return_status(**args),
    "oct_create_dataset":              lambda args: oct_create_dataset(**args),
    "oct_rollforward_dataset":         lambda args: oct_rollforward_dataset(**args),
    "oct_get_workflow_statuses":       lambda args: oct_get_workflow_statuses(**args),
    "oct_add_note":                    lambda args: oct_add_note(**args),
    "oct_get_notes":                   lambda args: oct_get_notes(**args),
    "oct_get_efiling_status":          lambda args: oct_get_efiling_status(**args),
    "oct_generate_ct600":              lambda args: oct_generate_ct600(**args),
    "oct_get_entity_hierarchy":        lambda args: oct_get_entity_hierarchy(**args),
    "oct_list_chart_of_accounts":      lambda args: oct_list_chart_of_accounts(**args),
    "oct_list_tax_account_mappings":   lambda args: oct_list_tax_account_mappings(**args),
    "oct_export_workbook":             lambda args: oct_export_workbook(**args),
    "oct_get_calculation_sheets":      lambda args: oct_get_calculation_sheets(**args),
    "oct_insert_ei_analysis_sheet":    lambda args: oct_insert_ei_analysis_sheet(**args),
    # SR Journals (new)
    "sr_update_journal":               lambda args: sr_update_journal(**args),
    "sr_tag_journal":                  lambda args: sr_tag_journal(**args),
    # SR Period Setup (new)
    "sr_create_accounts":              lambda args: sr_create_accounts(**args),
    "sr_update_accounts":              lambda args: sr_update_accounts(**args),
    "sr_delete_accounts":              lambda args: sr_delete_accounts(**args),
    "sr_get_currencies":               lambda args: sr_get_currencies(**args),
    "sr_get_category_assignments":     lambda args: sr_get_category_assignments(**args),
    "sr_get_currency_links":           lambda args: sr_get_currency_links(**args),
    # SR Entity Structure (new)
    "sr_manage_entity_structure":      lambda args: sr_manage_entity_structure(**args),
    "sr_get_entity_definitions":       lambda args: sr_get_entity_definitions(**args),
    "sr_manage_entity_definition":     lambda args: sr_manage_entity_definition(**args),
    "sr_get_proxy_sources":            lambda args: sr_get_proxy_sources(**args),
    # SR Data API (new)
    "sr_manage_rows":                  lambda args: sr_manage_rows(**args),
    # SR Operations (new)
    "sr_get_operation_status":         lambda args: sr_get_operation_status(**args),
    "sr_template_upgrade":             lambda args: sr_template_upgrade(**args),
    # SR Administration (new)
    "sr_update_regional_settings":     lambda args: sr_update_regional_settings(**args),
    # SR Template Entities (new)
    "sr_list_available_templates":     lambda args: sr_list_available_templates(**args),
    "sr_create_template_entity":       lambda args: sr_create_template_entity(**args),
    # SR Reports download (new)
    "sr_download_report":              lambda args: sr_download_report(**args),
    # OCT Reports v2 (new)
    "oct_list_report_definitions":     lambda args: oct_list_report_definitions(**args),
    "oct_get_report_definition":       lambda args: oct_get_report_definition(**args),
    "oct_execute_report":              lambda args: oct_execute_report(**args),
    "oct_get_report_operation_status": lambda args: oct_get_report_operation_status(**args),
    "oct_retrieve_queued_report":      lambda args: oct_retrieve_queued_report(**args),
    # OCT Exports (new)
    "oct_export_notes":                lambda args: oct_export_notes(**args),
    "oct_export_queries":              lambda args: oct_export_queries(**args),
    "oct_export_cell_source":          lambda args: oct_export_cell_source(**args),
    # New Dataset Management tools
    "oct_update_dataset":              lambda args: oct_update_dataset(**args),
    "oct_delete_dataset":              lambda args: oct_delete_dataset(**args),
    "oct_get_dataset_statuses":        lambda args: oct_get_dataset_statuses(**args),
    "oct_get_insertable_sheets":       lambda args: oct_get_insertable_sheets(**args),
    "oct_check_sheet_exists":          lambda args: oct_check_sheet_exists(**args),
    "oct_update_workbook_status":      lambda args: oct_update_workbook_status(**args),
    "oct_get_efiling_form_codes":      lambda args: oct_get_efiling_form_codes(**args),
    "oct_get_dataset_operation_status": lambda args: oct_get_dataset_operation_status(**args),
    "oct_queue_efiling_package":       lambda args: oct_queue_efiling_package(**args),
    "oct_search_efiled_returns":       lambda args: oct_search_efiled_returns(**args),
    # New Imports tools
    "oct_single_cell_import":          lambda args: oct_single_cell_import(**args),
    # New Chart of Accounts tools
    "oct_create_chart_of_accounts":    lambda args: oct_create_chart_of_accounts(**args),
    "oct_update_chart_of_accounts":    lambda args: oct_update_chart_of_accounts(**args),
    # New Tax Account Mapping tools
    "oct_create_tax_account_mapping":  lambda args: oct_create_tax_account_mapping(**args),
    "oct_update_tax_account_mapping":  lambda args: oct_update_tax_account_mapping(**args),
    # New Master Data tools
    "oct_list_entities":               lambda args: oct_list_entities(**args),
    "oct_create_entity":               lambda args: oct_create_entity(**args),
    "oct_get_entity":                  lambda args: oct_get_entity(**args),
    "oct_update_entity":               lambda args: oct_update_entity(**args),
    "oct_delete_entity":               lambda args: oct_delete_entity(**args),
    "oct_get_currencies":              lambda args: oct_get_currencies(**args),
    "oct_get_jurisdictions":           lambda args: oct_get_jurisdictions(**args),
    "oct_get_dataset_purposes":        lambda args: oct_get_dataset_purposes(**args),
    "oct_get_template_families":       lambda args: oct_get_template_families(**args),
    "oct_get_templates_in_family":     lambda args: oct_get_templates_in_family(**args),
    "oct_add_entity_to_hierarchy":     lambda args: oct_add_entity_to_hierarchy(**args),
    "oct_remove_entity_from_hierarchy": lambda args: oct_remove_entity_from_hierarchy(**args),
    # Missing tool handlers
    "oct_list_datasets":               lambda args: oct_get_datasets(**args),
    "sr_create_reporting_entity":      lambda args: sr_create_reporting_entity(**args),
    "sr_create_financial_period":      lambda args: sr_create_financial_period(**args),
    "sr_open_close_financial_period":  lambda args: sr_open_close_financial_period(**args),
}
