"""
DataFlow data collection connector.
App API:            {base}/dataflow/app/v1
DataCollection API: {base}/dataflow/datacollection/v1
Auth: nextgendataflow scope token (NOT the OCT corporatetax scope)
"""

import time
import httpx
import tenant_config as _tc

_df_token_cache: dict = {}

async def _get_df_token() -> str:
    """Get DataFlow bearer token using the nextgendataflow scope."""
    now = time.time()
    cfg = _tc.get_product_tenant("dataflow")
    # (fixed 2026-08-11) resolver instead of a direct oct_client_id read; cache key includes host.
    # See datahub._get_dh_token for the full explanation -- identical defect, identical fix.
    client_id, client_secret = _tc.resolve_product_credentials(cfg, "dataflow")
    scope = cfg.get("dataflow_scope", "urn:tr:onesource:auth:api:nextgendataflow")
    base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
    cache_key = f"{client_id}:{base}"
    if (
        _df_token_cache.get("value")
        and _df_token_cache.get("expires_at", 0) > now + 60
        and _df_token_cache.get("key") == cache_key
    ):
        return _df_token_cache["value"]
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"{base}/oauth2/v1/token",
            data={"grant_type": "client_credentials", "client_id": client_id,
                  "client_secret": client_secret, "scope": scope},
        )
        resp.raise_for_status()
        result = resp.json()
    token = result.get("access_token", "")
    _df_token_cache.update({"value": token, "expires_at": now + 1799, "key": cache_key})
    return token


def _df_base() -> str:
    return _tc.get_product_tenant("dataflow").get("base_url", "https://api-emea.onesourcetax.com")


# ── Internal HTTP helpers ─────────────────────────────────────────────────────

async def _df_get(path: str, params: dict = None) -> dict:
    token = await _get_df_token()
    base = _df_base()
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{base}/{path.lstrip('/')}",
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


async def _df_post(path: str, body: dict) -> dict:
    token = await _get_df_token()
    base = _df_base()
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{base}/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
            json=body,
            timeout=30,
        )
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _df_patch(path: str, body: dict, params: dict = None) -> dict:
    """PATCH helper.

    (fixed 2026-08-06: added `params` so callers can send query-string
    arguments. Several DataFlow PATCH endpoints — notably
    PATCH /requests/{id}/checkout — take their arguments as QUERY parameters,
    not body fields, and previously there was no way to express that.)
    """
    token = await _get_df_token()
    base = _df_base()
    async with httpx.AsyncClient() as client:
        resp = await client.patch(
            f"{base}/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"},
            json=body,
            params=params or {},
            timeout=30,
        )
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


# ── REFERENCE DATA ────────────────────────────────────────────────────────────

async def df_get_clients() -> dict:
    try:
        return await _df_get("dataflow/app/v1/clients")
    except Exception as e:
        return {"error": str(e)}


async def df_get_codes() -> dict:
    try:
        return await _df_get("dataflow/app/v1/codes")
    except Exception as e:
        return {"error": str(e)}


async def df_get_data_providers() -> dict:
    try:
        return await _df_get("dataflow/app/v1/dataproviders")
    except Exception as e:
        return {"error": str(e)}


async def df_get_provider_groups() -> dict:
    try:
        return await _df_get("dataflow/app/v1/dataproviders/groups")
    except Exception as e:
        return {"error": str(e)}


async def df_get_entities() -> dict:
    try:
        return await _df_get("dataflow/app/v1/entities")
    except Exception as e:
        return {"error": str(e)}


async def df_get_jurisdictions() -> dict:
    try:
        return await _df_get("dataflow/app/v1/jurisdictions")
    except Exception as e:
        return {"error": str(e)}


async def df_get_periods() -> dict:
    try:
        return await _df_get("dataflow/app/v1/periods")
    except Exception as e:
        return {"error": str(e)}


async def df_get_years() -> dict:
    try:
        return await _df_get("dataflow/app/v1/years")
    except Exception as e:
        return {"error": str(e)}


# ── TEMPLATES ─────────────────────────────────────────────────────────────────

async def df_get_templates() -> dict:
    try:
        return await _df_get("dataflow/app/v1/templates")
    except Exception as e:
        return {"error": str(e)}


async def df_get_template(template_id: str) -> dict:
    try:
        return await _df_get(f"dataflow/app/v1/templates/{template_id}")
    except Exception as e:
        return {"error": str(e)}


async def df_get_status_templates() -> dict:
    try:
        return await _df_get("dataflow/app/v1/statustemplates")
    except Exception as e:
        return {"error": str(e)}


async def df_get_status_template(template_id: str) -> dict:
    try:
        return await _df_get(f"dataflow/app/v1/statustemplates/{template_id}")
    except Exception as e:
        return {"error": str(e)}


# ── REQUESTS (App) ────────────────────────────────────────────────────────────

def _odata_str(value: str) -> str:
    """Quote a value for an OData string comparison (single quotes are doubled)."""
    return "'" + str(value).replace("'", "''") + "'"


async def df_list_requests(entity_id: str = "", period: str = "", year: str = "",
                           status: str = "", top: int = 0) -> dict:
    """List DataFlow data collection requests, optionally filtered.

    (fixed 2026-08-06: GET /requests only honours OData `$filter`/`$orderby`/
    `$skip`/`$top`. The previous bare `entityId`/`period`/`year`/`status` query
    params were silently ignored by the server, so every filtered call returned
    the complete unfiltered list. Verified live: bare params returned byte-identical
    results to no params at all; `$filter` correctly narrows the result set.

    Two type traps handled here:
      * `year` is Edm.Int32 — it must be unquoted. `year eq '1999'` returns
        HTTP 500 "incompatible types ... Edm.Int32 and Edm.String".
      * the status field is named `statusName`, not `status`. `status eq '...'`
        returns HTTP 500 "Could not find a property named 'status'".)
    """
    try:
        clauses: list[str] = []
        if entity_id:
            clauses.append(f"entityId eq {_odata_str(entity_id)}")
        if period:
            clauses.append(f"period eq {_odata_str(period)}")
        if year:
            year_s = str(year).strip()
            # year is numeric in the OData model — send it unquoted when it is a number
            clauses.append(f"year eq {year_s}" if year_s.isdigit()
                           else f"year eq {_odata_str(year_s)}")
        if status:
            clauses.append(f"statusName eq {_odata_str(status)}")

        params: dict = {}
        if clauses:
            params["$filter"] = " and ".join(clauses)
        if top:
            params["$top"] = top
        return await _df_get("dataflow/app/v1/requests", params=params)
    except Exception as e:
        return {"error": str(e)}


async def df_create_request(template_id: str, entity_id: str, period: str, year: str,
                            entity_name: str = "", tax_type: str = "",
                            template_name: str = "", entity_short_name: str = "",
                            template_version: str = "", name: str = "") -> dict:
    """Create a DataFlow data collection request.

    (fixed 2026-08-06: POST /requests 400'd on every call. The old body sent only
    templateId/entityId/period/year plus a `name` field that is not in the schema
    at all. Live probe of the OLD body returned:
        400 "The TaxType field is required., The EntityName field is required.,
             The TemplateName field is required., The EntityShortName field is
             required., The TemplateVersion field is required."
    Note the deployed API demands FIVE more fields than the published spec's
    `required` list (which names only entityId/entityName/period/taxType/
    templateId/year) — templateName, entityShortName and templateVersion are
    enforced by the server but absent from the spec. Adding entityName+taxType
    alone still 400s; verified.

    templateName / templateVersion / entityShortName are auto-resolved from
    df_get_templates() / df_get_entities() when not supplied, so callers do not
    have to guess them.)
    """
    try:
        body: dict = {
            "templateId": template_id,
            "entityId":   entity_id,
            "period":     period,
            "year":       year,
        }

        # Resolve template metadata (name + version) if the caller did not supply it.
        if not template_name or not template_version:
            tmpls = await df_get_templates()
            items = tmpls if isinstance(tmpls, list) else (tmpls or {}).get("items", [])
            match = next((t for t in items
                          if str(t.get("templateId", t.get("id", ""))) == str(template_id)), None)
            if match:
                template_name    = template_name    or match.get("templateName", match.get("name", ""))
                template_version = template_version or str(match.get("templateVersion",
                                                                     match.get("version", "")))

        # Resolve entity metadata (name + short name) if not supplied.
        if not entity_name or not entity_short_name:
            ents = await df_get_entities()
            items = ents if isinstance(ents, list) else (ents or {}).get("items", [])
            match = next((e for e in items
                          if str(e.get("entityId", e.get("id", ""))) == str(entity_id)), None)
            if match:
                entity_name       = entity_name       or match.get("entityName", match.get("name", ""))
                entity_short_name = entity_short_name or match.get("entityShortName",
                                                                   match.get("shortName", ""))

        # entityShortName is server-required; fall back to the full name.
        body["entityName"]      = entity_name
        body["entityShortName"] = entity_short_name or entity_name
        body["taxType"]         = tax_type
        body["templateName"]    = template_name
        body["templateVersion"] = template_version

        missing = [k for k in ("entityName", "taxType", "templateName",
                               "entityShortName", "templateVersion") if not body.get(k)]
        if missing:
            return {"error": "Missing required DataFlow request fields that could not be "
                             f"auto-resolved: {missing}. Supply them explicitly, or check "
                             "df_get_templates() / df_get_entities() for the correct values.",
                    "needs_info": missing}

        return await _df_post("dataflow/app/v1/requests", body)
    except Exception as e:
        return {"error": str(e)}


async def df_get_request(request_id: str) -> dict:
    try:
        return await _df_get(f"dataflow/app/v1/requests/{request_id}")
    except Exception as e:
        return {"error": str(e)}


async def df_get_request_history(request_id: str) -> dict:
    try:
        return await _df_get(f"dataflow/app/v1/requests/{request_id}/history")
    except Exception as e:
        return {"error": str(e)}


async def df_checkout_request(request_id: str, login: str = "") -> dict:
    """Check out a DataFlow request for editing.

    (fixed 2026-08-06: `login` was sent as a JSON body field, but
    PATCH /requests/{id}/checkout declares it as a QUERY parameter. A body-only
    `login` is discarded by the server, which made checkout behave like a plain
    check-in. `_df_patch` had no way to send query params at all; it now does.)
    """
    try:
        params: dict = {}
        if login:
            params["login"] = login
        return await _df_patch(f"dataflow/app/v1/requests/{request_id}/checkout", {}, params=params)
    except Exception as e:
        return {"error": str(e)}


async def df_recalculate_request(request_id: str) -> dict:
    try:
        return await _df_post(f"dataflow/app/v1/requests/{request_id}/recalculate", {})
    except Exception as e:
        return {"error": str(e)}


async def df_snapshot_request(request_id: str) -> dict:
    try:
        return await _df_post(f"dataflow/app/v1/requests/{request_id}/snapshot", {})
    except Exception as e:
        return {"error": str(e)}


async def df_get_request_snapshot(request_id: str) -> dict:
    try:
        return await _df_get(f"dataflow/app/v1/requests/{request_id}/snapshot")
    except Exception as e:
        return {"error": str(e)}


# ── PLATFORM DATA COLLECTION — Query ──────────────────────────────────────────

async def df_query_requests(filters: dict) -> dict:
    try:
        return await _df_post("dataflow/datacollection/v1/platform/requests/query", filters)
    except Exception as e:
        return {"error": str(e)}


async def df_get_request_values(request_id: str, names: list = None) -> dict:
    """Get named cell values from a DataFlow request.
    names: list of cell names e.g. ['I_0001', 'I_0002'] — required by the API.
    Body format: {"requestId": ["id"], "names": [["I_0001", "I_0002"]]}"""
    try:
        cell_names = names or []
        body = {"requestId": [request_id], "names": [cell_names]}
        return await _df_post("dataflow/datacollection/v1/platform/requests/query/values", body)
    except Exception as e:
        return {"error": str(e)}


async def df_get_request_ranges(request_id: str, range_name: str = "") -> dict:
    """Get DCRange values from a DataFlow request.
    range_name: the exact DCRange name defined in the DataFlow template e.g. 'Test_DCRange'.
    Body format: {"requestId": ["id"], "rangeName": "rangeName"}"""
    try:
        body = {"requestId": [request_id], "rangeName": range_name}
        return await _df_post("dataflow/datacollection/v1/platform/requests/query/dcrange", body)
    except Exception as e:
        return {"error": str(e)}


async def df_get_request_table(request_id: str, table_name: str, include_headers: bool = True) -> dict:
    """Get table data from a DataFlow request.
    Body format: {"requestIds": ["id"], "tableName": "...", "includeHeaders": true}

    (fixed 2026-08-06: sent `requestId` as a bare string. The GetTableModel
    schema calls this field `requestIds` — plural AND an array. Live probe:
    OLD body -> 400 'Error converting value "..." to type List`1[System.String]
    Path requestId ... The getTableModel field is required.';
    NEW body -> 200. Note this differs from the sibling query endpoints
    query/values and query/dcrange, which use singular `requestId` as an array.)
    """
    try:
        body: dict = {
            "requestIds":     [request_id],
            "tableName":      table_name,
            "includeHeaders": include_headers,
        }
        return await _df_post("dataflow/datacollection/v1/platform/requests/query/table", body)
    except Exception as e:
        return {"error": str(e)}


# ── PLATFORM DATA COLLECTION — Write ─────────────────────────────────────────

async def df_set_values_bulk(request_ids: list, values: dict) -> dict:
    """Set named cell values across one or more DataFlow requests.
    values: a FLAT map of {cellName: value} e.g. {"I_0001": "123", "I_0002": "abc"}

    (fixed 2026-08-06: sent {"requestIds": [...], "values": [...]}. SetValuesDto
    wants {"requestId": [...], "data": {...}} — the id field is singular-named but
    still an array, and the payload is a flat object, not a list. Live probe:
    OLD body -> 400 "The Data field is required."; NEW body -> 200
    "Request(s) patched successfully".)
    """
    try:
        # Tolerate a list-of-dicts from older callers by merging it into one map.
        data = values
        if isinstance(values, list):
            merged: dict = {}
            for entry in values:
                if isinstance(entry, dict):
                    merged.update(entry)
            data = merged
        body: dict = {"requestId": request_ids, "data": data}
        return await _df_patch("dataflow/datacollection/v1/platform/requests/values/bulk", body)
    except Exception as e:
        return {"error": str(e)}


async def df_set_range_bulk(request_ids: list, range_name: str, values: list) -> dict:
    """Set DCRange values across one or more DataFlow requests.
    values: a list of rows, each row a list of {"value": <v>} objects.

    (fixed 2026-08-06: sent {"requestIds": [...], "values": [...]}. SetRangeDto
    wants {"requestId": [...], "rangeName": ..., "rangeValues": [...]}.
    Live probe: OLD body -> 400 "The RangeValues field is required."; NEW body
    gets past field validation and the server then documents the element shape:
    {"requestId": ["list_of_guids"], "rangeName": "range_name",
     "rangeValues": [[{"value": some_value}, ...], [...]]} )
    """
    try:
        body: dict = {"requestId": request_ids, "rangeName": range_name, "rangeValues": values}
        return await _df_patch("dataflow/datacollection/v1/platform/requests/dcrange/bulk", body)
    except Exception as e:
        return {"error": str(e)}


async def df_set_table_bulk(request_ids: list, table_name: str, rows: list) -> dict:
    """Set table data across one or more DataFlow requests.
    rows: a list of rows, each row a list of {"value": <v>} objects.

    (fixed 2026-08-06: sent {"requestIds": [...], "rows": [...]}. SetTableDto
    wants {"requestId": [...], "tableName": ..., "rangeValues": [...]}.
    Live probe: OLD body -> 400 "The RangeValues field is required."; NEW body
    gets past field validation to the same element-shape message as dcrange.)
    """
    try:
        body: dict = {"requestId": request_ids, "tableName": table_name, "rangeValues": rows}
        return await _df_patch("dataflow/datacollection/v1/platform/requests/table/bulk", body)
    except Exception as e:
        return {"error": str(e)}


# ── PLATFORM TEMPLATES ────────────────────────────────────────────────────────

async def df_get_platform_templates() -> dict:
    try:
        return await _df_get("dataflow/datacollection/v1/platform/templates")
    except Exception as e:
        return {"error": str(e)}


async def df_get_platform_template(template_id: str) -> dict:
    try:
        return await _df_get(f"dataflow/datacollection/v1/platform/templates/{template_id}")
    except Exception as e:
        return {"error": str(e)}


# ── Tool definitions ──────────────────────────────────────────────────────────

TOOLS = [
    # Reference data
    {"name": "df_get_clients", "description": "List all DataFlow clients.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "df_get_codes", "description": "List all DataFlow codes.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "df_get_data_providers", "description": "List all DataFlow data providers.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "df_get_provider_groups", "description": "List all DataFlow data provider groups.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "df_get_entities", "description": "List all entities available in DataFlow.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "df_get_jurisdictions", "description": "List all jurisdictions available in DataFlow.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "df_get_periods", "description": "List all available DataFlow collection periods.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "df_get_years", "description": "List all available years for DataFlow request creation.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    # Templates
    {"name": "df_get_templates", "description": "List all DataFlow templates.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {
        "name": "df_get_template",
        "description": "Get details and structure of a specific DataFlow template.",
        "input_schema": {"type": "object", "properties": {"template_id": {"type": "string"}}, "required": ["template_id"]},
    },
    {"name": "df_get_status_templates", "description": "List all DataFlow status templates.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {
        "name": "df_get_status_template",
        "description": "Get a specific DataFlow status template by ID.",
        "input_schema": {"type": "object", "properties": {"template_id": {"type": "string"}}, "required": ["template_id"]},
    },
    # Requests (App)
    {
        "name": "df_list_requests",
        "description": "List DataFlow data collection requests. Optionally filter by entity, period, year or status (status matches the request's status name, e.g. 'In Progress').",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id": {"type": "string"},
                "period": {"type": "string"},
                "year": {"type": "string"},
                "status": {"type": "string", "description": "Status NAME, e.g. 'In Progress', 'Complete'."},
                "top": {"type": "integer", "description": "Max rows to return."},
            },
            "required": [],
        },
    },
    {
        "name": "df_create_request",
        "description": (
            "Create a new DataFlow data collection request. REQUIRES user confirmation before calling. "
            "tax_type is mandatory (e.g. 'Annual Report'). entity_name, entity_short_name, template_name "
            "and template_version are auto-resolved from df_get_entities/df_get_templates if omitted."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "template_id": {"type": "string"},
                "entity_id": {"type": "string"},
                "period": {"type": "string"},
                "year": {"type": "string"},
                "tax_type": {"type": "string", "description": "e.g. 'Annual Report'. Required by the API."},
                "entity_name": {"type": "string"},
                "entity_short_name": {"type": "string"},
                "template_name": {"type": "string"},
                "template_version": {"type": "string"},
                "name": {"type": "string"},
            },
            "required": ["template_id", "entity_id", "period", "year", "tax_type"],
        },
    },
    {
        "name": "df_get_request",
        "description": "Get full details of a specific DataFlow request.",
        "input_schema": {"type": "object", "properties": {"request_id": {"type": "string"}}, "required": ["request_id"]},
    },
    {
        "name": "df_get_request_history",
        "description": "Get the full audit history of changes to a DataFlow request.",
        "input_schema": {"type": "object", "properties": {"request_id": {"type": "string"}}, "required": ["request_id"]},
    },
    {
        "name": "df_checkout_request",
        "description": "Check out a DataFlow request for editing. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"request_id": {"type": "string"}, "login": {"type": "string"}},
            "required": ["request_id"],
        },
    },
    {
        "name": "df_recalculate_request",
        "description": "Recalculate all formulas in a DataFlow request. REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"request_id": {"type": "string"}}, "required": ["request_id"]},
    },
    {
        "name": "df_snapshot_request",
        "description": "Take a snapshot of a DataFlow request.",
        "input_schema": {"type": "object", "properties": {"request_id": {"type": "string"}}, "required": ["request_id"]},
        "authorization": {
            "risk": "write",
            "classification_source": "explicit_post_snapshot_operation",
        },
    },
    {
        "name": "df_get_request_snapshot",
        "description": "Get the current snapshot of a DataFlow request.",
        "input_schema": {"type": "object", "properties": {"request_id": {"type": "string"}}, "required": ["request_id"]},
    },
    # Platform Data Collection — Query
    {
        "name": "df_query_requests",
        "description": "Search DataFlow requests using filters via the Platform DataCollection query API.",
        "input_schema": {"type": "object", "properties": {"filters": {"type": "object"}}, "required": ["filters"]},
    },
    {
        # (fixed 2026-08-06: both schemas below advertised a `range_names` property
        # that neither function accepts — df_get_request_values takes `names` and
        # df_get_request_ranges takes `range_name`. HANDLERS dispatch via **args, so
        # any call the model made using the advertised name raised
        # TypeError: unexpected keyword argument 'range_names'.)
        "name": "df_get_request_values",
        "description": "Get named cell values from a DataFlow request.",
        "input_schema": {
            "type": "object",
            "properties": {
                "request_id": {"type": "string"},
                "names": {
                    "type": "array",
                    "description": "Cell names to read, e.g. [\"I_0001\", \"I_0002\"].",
                    "items": {"type": "string"},
                },
            },
            "required": ["request_id"],
        },
    },
    {
        "name": "df_get_request_ranges",
        "description": "Get DCRange (range) values from a DataFlow request.",
        "input_schema": {
            "type": "object",
            "properties": {
                "request_id": {"type": "string"},
                "range_name": {
                    "type": "string",
                    "description": "The exact DCRange name defined in the DataFlow template, e.g. 'Test_DCRange'.",
                },
            },
            "required": ["request_id"],
        },
    },
    {
        "name": "df_get_request_table",
        "description": "Get table data from a DataFlow request by table name.",
        "input_schema": {
            "type": "object",
            "properties": {
                "request_id": {"type": "string"},
                "table_name": {"type": "string"},
                "include_headers": {"type": "boolean"},
            },
            "required": ["request_id", "table_name"],
        },
    },
    # Platform Data Collection — Write
    {
        "name": "df_set_values_bulk",
        "description": "Set named cell values across one or more DataFlow requests in bulk. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "request_ids": {"type": "array", "items": {"type": "string"}},
                "values": {
                    "type": "object",
                    "description": "Flat map of {cellName: value}, e.g. {\"I_0001\": \"123\"}.",
                },
            },
            "required": ["request_ids", "values"],
        },
    },
    {
        "name": "df_set_range_bulk",
        "description": "Set DCRange values across DataFlow requests in bulk. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "request_ids": {"type": "array", "items": {"type": "string"}},
                "range_name": {"type": "string"},
                "values": {
                    "type": "array",
                    "description": "List of rows; each row is a list of {\"value\": <v>} objects.",
                    "items": {"type": "array", "items": {"type": "object"}},
                },
            },
            "required": ["request_ids", "range_name", "values"],
        },
    },
    {
        "name": "df_set_table_bulk",
        "description": "Set table data in DataFlow requests in bulk. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "request_ids": {"type": "array", "items": {"type": "string"}},
                "table_name": {"type": "string"},
                "rows": {
                    "type": "array",
                    "description": "List of rows; each row is a list of {\"value\": <v>} objects.",
                    "items": {"type": "array", "items": {"type": "object"}},
                },
            },
            "required": ["request_ids", "table_name", "rows"],
        },
    },
    # Platform Templates
    {"name": "df_get_platform_templates", "description": "List all Platform DataCollection templates.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {
        "name": "df_get_platform_template",
        "description": "Get a specific Platform DataCollection template by ID.",
        "input_schema": {"type": "object", "properties": {"template_id": {"type": "string"}}, "required": ["template_id"]},
    },
]

HANDLERS: dict = {
    "df_get_clients":            lambda args: df_get_clients(**args),
    "df_get_codes":              lambda args: df_get_codes(**args),
    "df_get_data_providers":     lambda args: df_get_data_providers(**args),
    "df_get_provider_groups":    lambda args: df_get_provider_groups(**args),
    "df_get_entities":           lambda args: df_get_entities(**args),
    "df_get_jurisdictions":      lambda args: df_get_jurisdictions(**args),
    "df_get_periods":            lambda args: df_get_periods(**args),
    "df_get_years":              lambda args: df_get_years(**args),
    "df_get_templates":          lambda args: df_get_templates(**args),
    "df_get_template":           lambda args: df_get_template(**args),
    "df_get_status_templates":   lambda args: df_get_status_templates(**args),
    "df_get_status_template":    lambda args: df_get_status_template(**args),
    "df_list_requests":          lambda args: df_list_requests(**args),
    "df_create_request":         lambda args: df_create_request(**args),
    "df_get_request":            lambda args: df_get_request(**args),
    "df_get_request_history":    lambda args: df_get_request_history(**args),
    "df_checkout_request":       lambda args: df_checkout_request(**args),
    "df_recalculate_request":    lambda args: df_recalculate_request(**args),
    "df_snapshot_request":       lambda args: df_snapshot_request(**args),
    "df_get_request_snapshot":   lambda args: df_get_request_snapshot(**args),
    "df_query_requests":         lambda args: df_query_requests(**args),
    "df_get_request_values":     lambda args: df_get_request_values(**args),
    "df_get_request_ranges":     lambda args: df_get_request_ranges(**args),
    "df_get_request_table":      lambda args: df_get_request_table(**args),
    "df_set_values_bulk":        lambda args: df_set_values_bulk(**args),
    "df_set_range_bulk":         lambda args: df_set_range_bulk(**args),
    "df_set_table_bulk":         lambda args: df_set_table_bulk(**args),
    "df_get_platform_templates": lambda args: df_get_platform_templates(**args),
    "df_get_platform_template":  lambda args: df_get_platform_template(**args),
}
