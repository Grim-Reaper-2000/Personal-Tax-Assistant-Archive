"""ONESOURCE Income Tax (OIT) connector.

Canonical API source: tr-knowledge/api-specs/oit and knowledge/oit-knowledge.md.
Read operations execute directly. Initial write/compute operations are deliberately
small and expose ``dry_run`` so callers can preview a change before any API write.
"""

import asyncio
import time
from typing import Any

import httpx

_TOKEN: dict = {}
_DEFAULT_API_BASE = "https://api.onesourcetax.com/income-tax/binders"
_DEFAULT_TAX_RETURN_BASE = "https://api.onesourcetax.com/income-tax/tax-return"
_FIRM_CLIENT_NUMBER = "SYS_FIRM"


def _cfg() -> dict:
    import tenant_config as tc
    tenant = tc.get_product_tenant("oit")
    client_id, client_secret = tc.resolve_product_credentials(tenant, "oit")
    api_base = (tenant.get("oit_base_url") or _DEFAULT_API_BASE).rstrip("/")
    tax_return_base = (tenant.get("oit_tax_return_base_url") or _DEFAULT_TAX_RETURN_BASE).rstrip("/")
    auth_base = (tenant.get("oit_auth_base_url") or tenant.get("base_url") or "https://api.onesourcetax.com").rstrip("/")
    return {
        "api_base": api_base,
        "tax_return_base": tax_return_base,
        "auth_base": auth_base,
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": tenant.get("oit_scope", ""),
    }


async def _token() -> str:
    now = time.time()
    cfg = _cfg()
    key = (cfg["client_id"], cfg["auth_base"], cfg["scope"])
    if _TOKEN.get("value") and _TOKEN.get("expires_at", 0) > now + 60 and _TOKEN.get("key") == key:
        return _TOKEN["value"]
    if not cfg["client_id"] or not cfg["client_secret"]:
        raise ValueError("OIT credentials are not configured for the active ONESOURCE tenant.")
    form = {"grant_type": "client_credentials", "client_id": cfg["client_id"], "client_secret": cfg["client_secret"]}
    if cfg["scope"]:
        form["scopes"] = cfg["scope"]
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(f'{cfg["auth_base"]}/oauth2/v1/token', data=form)
        resp.raise_for_status()
        payload = resp.json()
    value = payload.get("token") or payload.get("access_token")
    if not value:
        raise ValueError("OIT authorization response did not contain a token.")
    _TOKEN.update({"value": value, "expires_at": now + 1799, "key": key})
    return value


async def _oit_request(method: str, path: str, *, params: dict | None = None, body: Any = None) -> Any:
    token = await _token()
    cfg = _cfg()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "X-OneSource-Client-Number": _FIRM_CLIENT_NUMBER,
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.request(
            method,
            f'{cfg["api_base"]}/{path.lstrip("/")}',
            headers=headers,
            params=params or {},
            json=body if body is not None else None,
        )
        if resp.status_code in (401, 403):
            return {
                "error": "OIT permission denied",
                "status_code": resp.status_code,
                "action_required": "Check Machine Application OIT access, credentials and firm permissions.",
            }
        if not resp.is_success:
            try:
                detail = resp.json()
            except Exception:
                detail = resp.text
            return {"error": f"HTTP {resp.status_code}", "detail": detail}
        if resp.status_code == 204 or not resp.content:
            return {"success": True, "status": resp.status_code}
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code, "text": resp.text}


async def _oit_tax_return_request(method: str, path: str, *, params: dict | None = None) -> Any:
    """Call the OIT Tax Return Live API using the configured OIT machine token."""
    token = await _token()
    cfg = _cfg()
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.request(
            method,
            f'{cfg["tax_return_base"]}/{path.lstrip("/")}',
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params=params or {},
        )
    if resp.status_code in (401, 403):
        return {
            "error": "OIT tax-return permission denied",
            "status_code": resp.status_code,
            "action_required": "Check Machine Application OIT access, credentials and tax-return permissions.",
        }
    if not resp.is_success:
        try:
            detail = resp.json()
        except Exception:
            detail = resp.text
        return {"error": f"HTTP {resp.status_code}", "detail": detail}
    if resp.status_code == 204 or not resp.content:
        return {"success": True, "status": resp.status_code}
    try:
        return resp.json()
    except Exception:
        return {"success": True, "status": resp.status_code, "text": resp.text}


async def _oit_get(path: str, params: dict | None = None) -> Any:
    return await _oit_request("GET", path, params=params)


async def _oit_post(path: str, body: Any = None) -> Any:
    return await _oit_request("POST", path, body=body)


async def _oit_tax_return_get(path: str, params: dict | None = None) -> Any:
    return await _oit_tax_return_request("GET", path, params=params)


async def oit_get_binder(binder_id: str) -> dict:
    return await _oit_get(f"v1/binders/{binder_id}")


async def oit_get_binder_summaries(workarea_id: str = "") -> dict:
    params = {"workareaId": workarea_id} if workarea_id else {}
    return await _oit_get("v1/summaries", params)


async def oit_list_workarea_entities(workarea_id: str) -> dict:
    return await _oit_get(f"v1/workareas/{workarea_id}/entities")


async def oit_get_entity(entity_id: str) -> dict:
    return await _oit_get(f"v1/entities/{entity_id}")


async def oit_get_preliminary_balances(binder_id: str) -> dict:
    return await _oit_get(f"v1/binders/{binder_id}/preliminary-balances")


async def oit_get_adjustments(binder_id: str) -> dict:
    return await _oit_get(f"v1/binders/{binder_id}/adjustments")


async def oit_get_compute_status(binder_id: str) -> dict:
    return await _oit_get(f"v1/binders/{binder_id}/compute-statuses")


async def oit_get_chart_assignments(binder_id: str) -> dict:
    return await _oit_get(f"v1/binders/{binder_id}/chart-assignments")


async def oit_get_schedule_m3_lines(binder_id: str) -> dict:
    """List the binder-specific Schedule M-3 line codes.

    Line IDs are runtime values for the binder and must be discovered before
    requesting line balances rather than hardcoded across binders.
    """
    return await _oit_get(f"v1/binders/{binder_id}/schedule-m3-lines")


async def oit_get_schedule_m3_line_balances(binder_id: str, line_id: int) -> dict:
    """Read balances for one binder-specific Schedule M-3 line ID."""
    return await _oit_get(f"v1/binders/{binder_id}/schedule-m3-lines/{line_id}/balances")


async def oit_get_tax_return_forms(tax_year: str, return_type: str) -> dict:
    """List organizer form names available for a tax year and 1120/1065 return type.

    The canonical Tax Return Live API describes this as a metadata-only lookup that
    does not require an open tax-return session.
    """
    return_type = str(return_type).strip()
    if return_type not in {"1120", "1065"}:
        return {"error": "return_type must be '1120' or '1065'"}
    return await _oit_tax_return_get(
        "v1/forms",
        {"taxYear": str(tax_year), "returnType": return_type},
    )


async def oit_get_tax_return_fields(tax_year: str, return_type: str) -> dict:
    """List organizer field metadata for a tax year and 1120/1065 return type.

    This is the canonical metadata-only field catalogue and does not require an open
    tax-return session. It should be used to discover field IDs before live reads or writes.
    """
    return_type = str(return_type).strip()
    if return_type not in {"1120", "1065"}:
        return {"error": "return_type must be '1120' or '1065'"}
    return await _oit_tax_return_get(
        "v1/fields",
        {"taxYear": str(tax_year), "returnType": return_type},
    )


def _read_ok(value: Any) -> bool:
    return not (isinstance(value, dict) and value.get("error"))


async def oit_binder_readiness(binder_id: str) -> dict:
    """Collect the safe read checks needed before considering an OIT data load.

    This is deliberately a readiness *snapshot*, not a claim that a binder is ready
    to write. Runtime chart/account mapping requirements still require human review.
    """
    binder, charts, balances, compute = await asyncio.gather(
        oit_get_binder(binder_id),
        oit_get_chart_assignments(binder_id),
        oit_get_preliminary_balances(binder_id),
        oit_get_compute_status(binder_id),
    )
    checks = {
        "binder_readable": _read_ok(binder),
        "chart_assignments_readable": _read_ok(charts),
        "preliminary_balances_readable": _read_ok(balances),
        "compute_status_readable": _read_ok(compute),
    }
    failed = [name for name, ok in checks.items() if not ok]
    return {
        "binder_id": binder_id,
        "checks": checks,
        "read_checks_passed": not failed,
        "failed_checks": failed,
        "ready_for_write": None,
        "readiness_note": (
            "All baseline reads succeeded. Review chart/account mapping prerequisites and the proposed payload before any write."
            if not failed else
            "One or more baseline reads failed. Resolve these before attempting any write or compute action."
        ),
        "snapshot": {
            "binder": binder,
            "chart_assignments": charts,
            "preliminary_balances": balances,
            "compute_status": compute,
        },
    }


async def oit_post_preliminary_balances(binder_id: str, balances: list[dict], dry_run: bool = False) -> dict:
    if not isinstance(balances, list) or not balances:
        return {"error": "balances must be a non-empty list"}
    invalid = [i for i, row in enumerate(balances) if not isinstance(row, dict) or "accountNumber" not in row or "balance" not in row]
    if invalid:
        return {"error": "Every balance row requires accountNumber and balance", "invalid_row_indexes": invalid}
    path = f"v1/binders/{binder_id}/preliminary-balances"
    if dry_run:
        return {
            "dry_run": True,
            "would_execute": {"method": "POST", "path": path, "row_count": len(balances)},
            "balances": balances,
        }
    return await _oit_post(path, balances)


async def oit_initialize_binder(binder_id: str, dry_run: bool = False) -> dict:
    path = f"v1/binder-initializations/{binder_id}"
    if dry_run:
        return {"dry_run": True, "would_execute": {"method": "POST", "path": path, "body": {}}}
    return await _oit_post(path, {})


async def oit_run_compute(
    binder_id: str,
    refresh_entity_info: bool = True,
    refresh_history: bool = True,
    dry_run: bool = False,
) -> dict:
    rei = str(bool(refresh_entity_info)).lower()
    rh = str(bool(refresh_history)).lower()
    path = f"v1/binders/{binder_id}/tax-compute/{rei}/{rh}"
    if dry_run:
        return {"dry_run": True, "would_execute": {"method": "POST", "path": path}}
    return await _oit_post(path)


TOOLS = [
    {"name": "oit_get_binder", "description": "Get a specific ONESOURCE Income Tax binder including year/return configuration.", "input_schema": {"type": "object", "properties": {"binder_id": {"type": "string"}}, "required": ["binder_id"]}},
    {"name": "oit_get_binder_summaries", "description": "List ONESOURCE Income Tax binder summaries, optionally filtered by Work Area.", "input_schema": {"type": "object", "properties": {"workarea_id": {"type": "string"}}, "required": []}},
    {"name": "oit_list_workarea_entities", "description": "List ONESOURCE Income Tax entities in a Work Area.", "input_schema": {"type": "object", "properties": {"workarea_id": {"type": "string"}}, "required": ["workarea_id"]}},
    {"name": "oit_get_entity", "description": "Get a specific ONESOURCE Income Tax entity by ID.", "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}}, "required": ["entity_id"]}},
    {"name": "oit_get_preliminary_balances", "description": "Read the OIT TAS preliminary balances (raw GL book balances) for a binder.", "input_schema": {"type": "object", "properties": {"binder_id": {"type": "string"}}, "required": ["binder_id"]}},
    {"name": "oit_get_adjustments", "description": "Read OIT binder Book/Reclass/Tax adjustments.", "input_schema": {"type": "object", "properties": {"binder_id": {"type": "string"}}, "required": ["binder_id"]}},
    {"name": "oit_get_compute_status", "description": "Read OIT binder compute status. WTB/Organiser data requires compute to refresh.", "input_schema": {"type": "object", "properties": {"binder_id": {"type": "string"}}, "required": ["binder_id"]}},
    {"name": "oit_get_chart_assignments", "description": "Read chart assignments for an OIT binder.", "input_schema": {"type": "object", "properties": {"binder_id": {"type": "string"}}, "required": ["binder_id"]}},
    {"name": "oit_get_schedule_m3_lines", "description": "List binder-specific OIT Schedule M-3 lines and runtime line IDs. Always query these IDs rather than hardcoding them.", "input_schema": {"type": "object", "properties": {"binder_id": {"type": "string"}}, "required": ["binder_id"]}},
    {"name": "oit_get_schedule_m3_line_balances", "description": "Read balances for one binder-specific OIT Schedule M-3 line. Get line_id from oit_get_schedule_m3_lines first.", "input_schema": {"type": "object", "properties": {"binder_id": {"type": "string"}, "line_id": {"type": "integer"}}, "required": ["binder_id", "line_id"]}},
    {"name": "oit_get_tax_return_forms", "description": "List OIT Tax Return organizer form names for a tax year and return type. Metadata-only; no open tax-return session is required.", "input_schema": {"type": "object", "properties": {"tax_year": {"type": "string"}, "return_type": {"type": "string", "enum": ["1120", "1065"]}}, "required": ["tax_year", "return_type"]}},
    {"name": "oit_get_tax_return_fields", "description": "List OIT Tax Return organizer field metadata for a tax year and return type. Use this to discover canonical field IDs before live reads or writes; no open session is required.", "input_schema": {"type": "object", "properties": {"tax_year": {"type": "string"}, "return_type": {"type": "string", "enum": ["1120", "1065"]}}, "required": ["tax_year", "return_type"]}},
    {"name": "oit_binder_readiness", "description": "Run the safe OIT pre-load read checks for a binder in parallel and return a readiness snapshot without claiming the binder is write-ready.", "input_schema": {"type": "object", "properties": {"binder_id": {"type": "string"}}, "required": ["binder_id"]}},
    {"name": "oit_post_preliminary_balances", "description": "Post raw GL preliminary balances to an OIT binder. WRITE ACTION: requires confirmation; use dry_run=true to preview first.", "input_schema": {"type": "object", "properties": {"binder_id": {"type": "string"}, "balances": {"type": "array", "items": {"type": "object", "properties": {"accountNumber": {"type": "string"}, "balance": {"type": "string"}}, "required": ["accountNumber", "balance"]}}, "dry_run": {"type": "boolean", "default": False}}, "required": ["binder_id", "balances"]}},
    {"name": "oit_initialize_binder", "description": "Initialize/compute an OIT binder when required before import/export. WRITE ACTION: requires confirmation; use dry_run=true to preview first.", "input_schema": {"type": "object", "properties": {"binder_id": {"type": "string"}, "dry_run": {"type": "boolean", "default": False}}, "required": ["binder_id"]}},
    {"name": "oit_run_compute", "description": "Submit an OIT TAS compute job so WTB/Organiser data refreshes. WRITE ACTION: requires confirmation; use dry_run=true to preview first.", "input_schema": {"type": "object", "properties": {"binder_id": {"type": "string"}, "refresh_entity_info": {"type": "boolean", "default": True}, "refresh_history": {"type": "boolean", "default": True}, "dry_run": {"type": "boolean", "default": False}}, "required": ["binder_id"]}},
]

HANDLERS = {
    "oit_get_binder": lambda args: oit_get_binder(**args),
    "oit_get_binder_summaries": lambda args: oit_get_binder_summaries(**args),
    "oit_list_workarea_entities": lambda args: oit_list_workarea_entities(**args),
    "oit_get_entity": lambda args: oit_get_entity(**args),
    "oit_get_preliminary_balances": lambda args: oit_get_preliminary_balances(**args),
    "oit_get_adjustments": lambda args: oit_get_adjustments(**args),
    "oit_get_compute_status": lambda args: oit_get_compute_status(**args),
    "oit_get_chart_assignments": lambda args: oit_get_chart_assignments(**args),
    "oit_get_schedule_m3_lines": lambda args: oit_get_schedule_m3_lines(**args),
    "oit_get_schedule_m3_line_balances": lambda args: oit_get_schedule_m3_line_balances(**args),
    "oit_get_tax_return_forms": lambda args: oit_get_tax_return_forms(**args),
    "oit_get_tax_return_fields": lambda args: oit_get_tax_return_fields(**args),
    "oit_binder_readiness": lambda args: oit_binder_readiness(**args),
    "oit_post_preliminary_balances": lambda args: oit_post_preliminary_balances(**args),
    "oit_initialize_binder": lambda args: oit_initialize_binder(**args),
    "oit_run_compute": lambda args: oit_run_compute(**args),
}
