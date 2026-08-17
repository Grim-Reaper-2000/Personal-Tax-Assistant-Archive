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
_DEFAULT_CHARTS_BASE = "https://api.onesourcetax.com/income-tax/charts"
_DEFAULT_TAX_RETURN_BASE = "https://api.onesourcetax.com/income-tax/tax-return"
_FIRM_CLIENT_NUMBER = "SYS_FIRM"


def _cfg() -> dict:
    import tenant_config as tc
    tenant = tc.get_product_tenant("oit")
    client_id, client_secret = tc.resolve_product_credentials(tenant, "oit")
    api_base = (tenant.get("oit_base_url") or _DEFAULT_API_BASE).rstrip("/")
    charts_base = (tenant.get("oit_charts_base_url") or _DEFAULT_CHARTS_BASE).rstrip("/")
    tax_return_base = (tenant.get("oit_tax_return_base_url") or _DEFAULT_TAX_RETURN_BASE).rstrip("/")
    auth_base = (tenant.get("oit_auth_base_url") or tenant.get("base_url") or "https://api.onesourcetax.com").rstrip("/")
    return {
        "api_base": api_base,
        "charts_base": charts_base,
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


async def _oit_request(
    method: str,
    path: str,
    *,
    params: dict | None = None,
    body: Any = None,
    service: str = "binders",
) -> Any:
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
            f'{cfg["charts_base" if service == "charts" else "api_base"]}/{path.lstrip("/")}',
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


async def _oit_get(path: str, params: dict | None = None, *, service: str = "binders") -> Any:
    return await _oit_request("GET", path, params=params, service=service)


async def _oit_post(path: str, body: Any = None) -> Any:
    return await _oit_request("POST", path, body=body)


async def _oit_tax_return_get(path: str, params: dict | None = None) -> Any:
    return await _oit_tax_return_request("GET", path, params=params)


async def oit_get_binder(binder_id: str) -> dict:
    return await _oit_get(f"v1/binders/{binder_id}")


async def oit_list_workareas() -> dict:
    """List every OIT Work Area so users can select one by recognizable name."""
    return await _oit_get("v1/workareas")


async def oit_get_workarea(workarea_id: str) -> dict:
    """Read one Work Area after its two-character ID has been discovered internally."""
    return await _oit_get(f"v1/workareas/{workarea_id}")


async def oit_get_binder_summaries(
    workarea_id: str = "",
    entity_id: str = "",
    years: list[int] | None = None,
    entity_type_ids: list[str] | None = None,
    binder_type: str = "",
    binder_tax_return_type_ids: str = "",
    include_tags: bool | None = None,
    international_filing_type_ids: list[str] | None = None,
) -> dict:
    """Call the canonical Binder Summary query with source-exact filters."""
    params: dict[str, Any] = {}
    if workarea_id:
        params["workareaId"] = workarea_id
    if entity_id:
        params["entityId"] = entity_id
    if years:
        params["years"] = [int(year) for year in years]
    if entity_type_ids:
        params["entityTypeIds"] = entity_type_ids
    if binder_type:
        params["binderType"] = binder_type
    if binder_tax_return_type_ids:
        params["binderTaxReturnTypeIds"] = binder_tax_return_type_ids
    if include_tags is not None:
        params["includeTags"] = bool(include_tags)
    if international_filing_type_ids:
        params["internationalFilingTypeIds"] = international_filing_type_ids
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


async def oit_list_federal_charts(tcc_chart_id: str = "", year: int | None = None) -> dict:
    """List canonical Federal Charts of Accounts with the documented optional filters."""
    params: dict[str, Any] = {}
    if tcc_chart_id:
        params["tccChartId"] = tcc_chart_id
    if year is not None:
        params["year"] = int(year)
    return await _oit_get("v1/fcoa", params, service="charts")


async def oit_get_federal_chart(chart_id: str) -> dict:
    """Read one Federal Chart of Accounts after chart discovery/assignment."""
    return await _oit_get(f"v1/fcoa/{chart_id}", service="charts")


async def oit_get_federal_chart_accounts(chart_id: str) -> dict:
    """Read the accounts and TRC/TCC mapping state for one discovered Federal Chart."""
    return await _oit_get(f"v1/fcoa/{chart_id}/accounts", service="charts")


async def oit_get_applicable_members(binder_id: str, workarea_id: str = "") -> dict:
    """List recognizable binders eligible to join a selected consolidation binder."""
    params = {"workareaId": workarea_id} if workarea_id else {}
    return await _oit_get(f"v1/binders/{binder_id}/applicable-members", params)


async def oit_get_member_assignments(
    binder_id: str, international_transfer: bool | None = None
) -> dict:
    """List the assigned member binders for a selected consolidation binder."""
    params = {}
    if international_transfer is not None:
        params["internationalTransfer"] = bool(international_transfer)
    return await _oit_get(f"v1/binders/{binder_id}/member-assignments", params)


async def oit_get_consolidation_settings(binder_id: str) -> dict:
    return await _oit_get(f"v1/binders/{binder_id}/consolidation-settings")


async def oit_get_consolidation_statuses(binder_id: str) -> dict:
    return await _oit_get(f"v1/binders/{binder_id}/consolidation-statuses")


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


async def oit_get_tax_return_fields(
    tax_year: str,
    return_type: str,
    form_name: str = "",
    field_type: str = "",
    screen_long_name: str = "",
    include_string_values: bool = False,
) -> dict:
    """List organizer field metadata for a tax year and 1120/1065 return type.

    This is the canonical metadata-only field catalogue and does not require an open
    tax-return session. It should be used to discover field IDs before live reads or writes.
    """
    return_type = str(return_type).strip()
    if return_type not in {"1120", "1065"}:
        return {"error": "return_type must be '1120' or '1065'"}
    params: dict[str, Any] = {
        "taxYear": str(tax_year),
        "returnType": return_type,
        "includeStringValues": bool(include_string_values),
    }
    if form_name:
        params["formName"] = form_name
    if field_type:
        params["fieldType"] = field_type
    if screen_long_name:
        params["screenLongName"] = screen_long_name
    return await _oit_tax_return_get("v1/fields", params)


def _resource_list(value: Any) -> list[dict]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if not isinstance(value, dict):
        return []
    for key in ("resourceList", "items", "results", "value"):
        items = value.get(key)
        if isinstance(items, list):
            return [item for item in items if isinstance(item, dict)]
    return []


def _contains(value: Any, wanted: str) -> bool:
    return not wanted or wanted.casefold() in str(value or "").casefold()


def _return_candidate(item: dict) -> dict:
    entity_name = str(item.get("entityName") or item.get("entityDisplayDescription") or "Unnamed entity")
    company_number = str(item.get("companyNumber") or "")
    year = item.get("year")
    return_type = str(item.get("binderTaxReturnType") or item.get("binderTaxReturnTypeId") or item.get("binderType") or "Return")
    binder_name = str(item.get("binderName") or "Unnamed binder")
    workarea_name = str(item.get("workAreaName") or "Unnamed Work Area")
    company_label = f"{company_number} - " if company_number else ""
    return {
        "label": f"{company_label}{entity_name} | {year} {return_type} | {binder_name} | {workarea_name}",
        "entity_name": entity_name,
        "company_number": company_number,
        "year": year,
        "return_type": return_type,
        "binder_name": binder_name,
        "workarea_name": workarea_name,
        "internal_ids": {
            "workarea_id": item.get("workAreaId") or item.get("workareaId"),
            "entity_id": item.get("entityId"),
            "binder_id": item.get("binderId"),
            "tax_return_id": item.get("taxReturnId"),
        },
    }


async def oit_search_returns(
    entity_name: str = "",
    year: int | None = None,
    return_type: str = "",
    workarea_name: str = "",
    company_number: str = "",
) -> dict:
    """Resolve human OIT return intent without asking for Work Area or binder IDs."""
    workareas = await oit_list_workareas()
    if not _read_ok(workareas):
        return {
            "error": "workarea_discovery_failed",
            "message": "Agent Josh could not read the OIT Work Area catalogue. Check the active OIT tenant and firm permission before selecting a return.",
            "detail": workareas,
        }
    summaries = await oit_get_binder_summaries(years=[int(year)] if year is not None else None)
    if not _read_ok(summaries):
        return {
            "error": "return_discovery_failed",
            "message": "Work Areas are visible, but OIT binder summaries could not be read. Resolve binder-summary permission or product configuration before continuing.",
            "detail": summaries,
        }

    candidates = []
    for item in _resource_list(summaries):
        if entity_name and not any(
            _contains(item.get(key), entity_name)
            for key in ("entityName", "entityDisplayDescription", "binderName")
        ):
            continue
        if company_number and not _contains(item.get("companyNumber"), company_number):
            continue
        if year is not None and int(item.get("year") or -1) != int(year):
            continue
        if return_type and not any(
            _contains(item.get(key), return_type)
            for key in ("binderTaxReturnType", "binderTaxReturnTypeId", "binderType")
        ):
            continue
        if workarea_name and not any(
            _contains(item.get(key), workarea_name)
            for key in ("workAreaName", "workAreaId", "workareaId")
        ):
            continue
        candidate = _return_candidate(item)
        if candidate["internal_ids"]["binder_id"]:
            candidates.append(candidate)

    context = {
        "entity_name": entity_name or None,
        "company_number": company_number or None,
        "year": year,
        "return_type": return_type or None,
        "workarea_name": workarea_name or None,
    }
    if len(candidates) == 1:
        return {
            "status": "resolved",
            "requested_context": context,
            "selected_return": candidates[0],
            "message": "One recognizable OIT return matched. Retain its IDs internally for subsequent binder, chart, form, M-3, balance, and compute calls.",
        }
    if candidates:
        return {
            "status": "selection_required",
            "action_required": "select_oit_return",
            "requested_context": context,
            "message": "More than one recognizable OIT return matches. Ask the user to choose by entity, company number, year, return type, binder name, and Work Area; do not show or request the internal IDs.",
            "candidates": candidates,
        }

    available_workareas = [
        {
            "name": item.get("workareaName") or "Unnamed Work Area",
            "internal_id": item.get("workareaId"),
        }
        for item in _resource_list(workareas)
    ]
    return {
        "status": "not_found",
        "action_required": "confirm_oit_return_prerequisite",
        "requested_context": context,
        "message": (
            "No visible OIT binder matches the requested business context. Confirm that the entity has a binder for the requested tax year/return type in one of the visible Work Areas and that the active machine application can read binder summaries."
        ),
        "available_workareas": available_workareas,
    }


async def oit_check_return_readiness(
    entity_name: str = "",
    year: int | None = None,
    return_type: str = "",
    workarea_name: str = "",
    company_number: str = "",
) -> dict:
    """Resolve a recognizable return and collect its safe readiness snapshot."""
    resolution = await oit_search_returns(
        entity_name=entity_name,
        year=year,
        return_type=return_type,
        workarea_name=workarea_name,
        company_number=company_number,
    )
    selected = resolution.get("selected_return")
    if not selected:
        return resolution
    binder_id = selected["internal_ids"]["binder_id"]
    readiness = await oit_binder_readiness(binder_id)
    return {
        "status": "readiness_checked",
        "selected_return": selected,
        "readiness": readiness,
        "message": "This is a read-only readiness snapshot. It does not authorize a balance load or compute and does not prove the return is complete.",
    }


async def oit_check_consolidation(
    entity_name: str = "",
    year: int | None = None,
    return_type: str = "",
    workarea_name: str = "",
    company_number: str = "",
) -> dict:
    """Resolve a consolidated return and aggregate its canonical read-only state."""
    resolution = await oit_search_returns(
        entity_name=entity_name,
        year=year,
        return_type=return_type,
        workarea_name=workarea_name,
        company_number=company_number,
    )
    selected = resolution.get("selected_return")
    if not selected:
        return resolution
    binder_id = selected["internal_ids"]["binder_id"]
    workarea_id = selected["internal_ids"].get("workarea_id") or ""
    members, applicable, settings, statuses, balances = await asyncio.gather(
        oit_get_member_assignments(binder_id),
        oit_get_applicable_members(binder_id, workarea_id),
        oit_get_consolidation_settings(binder_id),
        oit_get_consolidation_statuses(binder_id),
        oit_get_preliminary_balances(binder_id),
    )
    snapshot = {
        "assigned_members": members,
        "applicable_members": applicable,
        "settings": settings,
        "compute_statuses": statuses,
        "parent_binder_preliminary_balances": balances,
    }
    checks = {name: _read_ok(value) for name, value in snapshot.items()}
    return {
        "status": "consolidation_checked" if all(checks.values()) else "consolidation_read_incomplete",
        "selected_return": selected,
        "checks": checks,
        "snapshot": snapshot,
        "message": (
            "Review member names, consolidation settings, compute statuses, and the selected parent binder's returned balance state together. HTTP success or a parent-binder balance read alone does not prove that member balances were consolidated successfully."
        ),
        "write_executed": False,
    }


async def oit_search_schedule_m3_lines(
    line_search: str,
    entity_name: str = "",
    year: int | None = None,
    return_type: str = "",
    workarea_name: str = "",
    company_number: str = "",
) -> dict:
    """Resolve a return, then find binder-specific M-3 lines by human description/number."""
    resolution = await oit_search_returns(
        entity_name=entity_name,
        year=year,
        return_type=return_type,
        workarea_name=workarea_name,
        company_number=company_number,
    )
    selected = resolution.get("selected_return")
    if not selected:
        return resolution
    binder_id = selected["internal_ids"]["binder_id"]
    result = await oit_get_schedule_m3_lines(binder_id)
    if not _read_ok(result):
        return {"error": "schedule_m3_discovery_failed", "selected_return": selected, "detail": result}
    matches = []
    for item in _resource_list(result):
        label = f"Part {item.get('partId')} line {item.get('lineNumber')}: {item.get('lineDescription') or 'No description'}"
        if line_search and not _contains(label, line_search):
            continue
        matches.append({
            "label": label,
            "part": item.get("partId"),
            "line_number": item.get("lineNumber"),
            "description": item.get("lineDescription"),
            "internal_line_id": item.get("lineId"),
        })
    if len(matches) == 1:
        return {"status": "resolved", "selected_return": selected, "selected_line": matches[0]}
    return {
        "status": "selection_required" if matches else "not_found",
        "action_required": "select_schedule_m3_line" if matches else "refine_schedule_m3_description",
        "selected_return": selected,
        "message": "Choose by Schedule M-3 part, line number, and description. Retain the binder-specific runtime line ID internally.",
        "candidates": matches,
    }


def _balance_row_errors(balances: Any) -> tuple[list[int], list[int]]:
    if not isinstance(balances, list):
        return [0], []
    missing = []
    invalid_values = []
    for index, row in enumerate(balances):
        if not isinstance(row, dict) or "accountNumber" not in row or "balance" not in row:
            missing.append(index)
            continue
        try:
            float(str(row["balance"]).replace(",", ""))
        except (TypeError, ValueError):
            invalid_values.append(index)
    return missing, invalid_values


async def oit_check_trial_balance_load(
    balances: list[dict],
    entity_name: str = "",
    year: int | None = None,
    return_type: str = "",
    workarea_name: str = "",
    company_number: str = "",
) -> dict:
    """Build a deterministic, read-only balance-load preview from business context."""
    missing, invalid_values = _balance_row_errors(balances)
    if not balances or missing or invalid_values:
        return {
            "error": "invalid_balance_preview",
            "message": "Every preview row needs accountNumber and a numeric balance before any approval can be requested.",
            "missing_field_row_indexes": missing,
            "invalid_balance_row_indexes": invalid_values,
        }
    resolution = await oit_search_returns(
        entity_name=entity_name,
        year=year,
        return_type=return_type,
        workarea_name=workarea_name,
        company_number=company_number,
    )
    selected = resolution.get("selected_return")
    if not selected:
        return resolution
    binder_id = selected["internal_ids"]["binder_id"]
    readiness = await oit_binder_readiness(binder_id)
    if not readiness.get("read_checks_passed"):
        return {
            "status": "blocked",
            "selected_return": selected,
            "readiness": readiness,
            "message": "The baseline binder reads did not all succeed. Resolve the reported read/permission prerequisite before proposing a balance write.",
        }

    assignment = readiness["snapshot"].get("chart_assignments")
    federal_chart = (
        assignment.get("federalChartAssignment", {}).get("federalChart", {})
        if isinstance(assignment, dict)
        else {}
    )
    chart_id = federal_chart.get("chartId") if isinstance(federal_chart, dict) else None
    if not chart_id:
        return {
            "status": "blocked",
            "selected_return": selected,
            "readiness": readiness,
            "message": "The selected binder has no discoverable Federal Chart assignment. Assign the correct year/return chart in OIT before loading balances.",
        }

    chart, account_result = await asyncio.gather(
        oit_get_federal_chart(chart_id),
        oit_get_federal_chart_accounts(chart_id),
    )
    if not _read_ok(chart) or not _read_ok(account_result):
        return {
            "status": "blocked",
            "selected_return": selected,
            "readiness": readiness,
            "message": "The assigned Federal Chart or its account catalogue could not be read. Resolve Charts API access before loading balances.",
            "chart": chart,
            "accounts": account_result,
        }
    accounts = {
        str(item.get("accountCode")): item
        for item in _resource_list(account_result)
        if item.get("accountCode") is not None
    }
    requested_codes = [str(row["accountNumber"]) for row in balances]
    missing_accounts = sorted({code for code in requested_codes if code not in accounts})
    unmapped_accounts = sorted({
        code
        for code in requested_codes
        if code in accounts
        and (
            accounts[code].get("trcCategoryId") in (None, "")
            or accounts[code].get("tccId") in (None, "")
        )
    })
    ready = not missing_accounts and not unmapped_accounts
    result = {
        "status": "ready_for_exact_approval" if ready else "blocked",
        "selected_return": selected,
        "readiness": readiness,
        "assigned_federal_chart": {
            "name": federal_chart.get("chartName") or chart.get("chartName"),
            "year": chart.get("year"),
            "internal_chart_id": chart_id,
        },
        "preview": {
            "row_count": len(balances),
            "account_numbers": requested_codes,
            "missing_accounts": missing_accounts,
            "accounts_missing_trc_or_tcc": unmapped_accounts,
        },
        "write_executed": False,
    }
    if ready:
        result["exact_write_proposal"] = {
            "tool": "oit_post_preliminary_balances",
            "arguments": {"binder_id": binder_id, "balances": balances, "dry_run": False},
            "display_rule": "Show the user the return label, chart name, row count, and accounts; retain binder/chart IDs internally.",
        }
        result["next_steps"] = [
            "Obtain exact approval for this balance payload only.",
            "Call oit_post_preliminary_balances with the retained binder ID.",
            "Read back oit_get_preliminary_balances and validate the requested accounts/balances.",
            "Request a separate exact approval before oit_run_compute.",
            "Poll oit_get_compute_status and validate the resulting return state; request acceptance is not business completion.",
        ]
    else:
        result["message"] = "Create/map the missing Federal Chart accounts with valid TRC and TCC assignments before requesting a balance-load approval."
    return result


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
    invalid, invalid_values = _balance_row_errors(balances)
    if invalid or invalid_values:
        return {
            "error": "Every balance row requires accountNumber and a numeric balance",
            "missing_field_row_indexes": invalid,
            "invalid_balance_row_indexes": invalid_values,
        }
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


_INTERNAL_BINDER_ID = {
    "type": "string",
    "description": "Opaque 16-character binder ID retained internally after oit_search_returns; never request it from a normal user.",
}
_INTERNAL_WORKAREA_ID = {
    "type": "string",
    "description": "Opaque two-character Work Area ID retained internally after oit_list_workareas.",
}
_INTERNAL_CHART_ID = {
    "type": "string",
    "description": "Opaque 16-character chart ID retained internally after chart catalogue/assignment discovery.",
}
_RETURN_CONTEXT = {
    "entity_name": {"type": "string", "description": "Recognizable OIT entity/client name."},
    "year": {"type": "integer", "description": "Four-digit tax year."},
    "return_type": {"type": "string", "description": "Recognizable return type such as 1120 or 1065."},
    "workarea_name": {"type": "string", "description": "Optional recognizable Work Area name."},
    "company_number": {"type": "string", "description": "Optional recognizable OIT company number."},
}
_BALANCES_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "accountNumber": {"type": "string"},
            "balance": {"type": "string", "description": "Canonical OIT numeric balance string."},
        },
        "required": ["accountNumber", "balance"],
    },
}


TOOLS = [
    {
        "name": "oit_list_workareas",
        "description": "List all OIT Work Areas from canonical GET /v1/workareas. Present recognizable Work Area names and retain two-character IDs internally.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "oit_get_workarea",
        "description": "Read one selected OIT Work Area from canonical GET /v1/workareas/{workareaId}; get the internal ID from oit_list_workareas first.",
        "input_schema": {"type": "object", "properties": {"workarea_id": _INTERNAL_WORKAREA_ID}, "required": ["workarea_id"]},
    },
    {
        "name": "oit_get_binder",
        "description": "Read a selected OIT binder including year/return configuration. Resolve the binder by recognizable business context with oit_search_returns first.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID}, "required": ["binder_id"]},
    },
    {
        "name": "oit_get_binder_summaries",
        "description": "List OIT binder summaries with the canonical Work Area/entity/year/type/tag filters. Use oit_search_returns for the normal human picker journey.",
        "input_schema": {
            "type": "object",
            "properties": {
                "workarea_id": _INTERNAL_WORKAREA_ID,
                "entity_id": {"type": "string", "description": "Internal OIT entity ID discovered from Work Area/entity resources."},
                "years": {"type": "array", "items": {"type": "integer"}},
                "entity_type_ids": {"type": "array", "items": {"type": "string", "enum": ["None", "Subsidiary", "Division", "Parent", "CorporateSingleEntity", "TopConsolidation", "SubConsolidation", "DivisionalConsolidation", "Eliminations", "Partnership"]}},
                "binder_type": {"type": "string"},
                "binder_tax_return_type_ids": {"type": "string"},
                "include_tags": {"type": "boolean"},
                "international_filing_type_ids": {"type": "array", "items": {"type": "string", "enum": ["None", "ForeignTaxCredit", "ForeignEntity"]}},
            },
            "required": [],
        },
    },
    {
        "name": "oit_search_returns",
        "description": "Discover OIT Work Areas and binder summaries from entity/company/year/return business intent. Return a human-readable picker when ambiguous and retain Work Area, entity, binder, and tax-return IDs internally.",
        "input_schema": {"type": "object", "properties": _RETURN_CONTEXT, "required": []},
    },
    {
        "name": "oit_list_workarea_entities",
        "description": "List OIT entities in a selected Work Area. Discover the Work Area by name first and retain its ID internally.",
        "input_schema": {"type": "object", "properties": {"workarea_id": _INTERNAL_WORKAREA_ID}, "required": ["workarea_id"]},
    },
    {
        "name": "oit_get_entity",
        "description": "Read one OIT-native entity after Work Area/entity discovery; do not substitute OCT, OTP, or Common Entity identifiers.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string", "description": "Internal OIT entity ID."}}, "required": ["entity_id"]},
    },
    {
        "name": "oit_list_federal_charts",
        "description": "List Federal Charts of Accounts from canonical GET /v1/fcoa, optionally filtered by the exact tccChartId and integer year. Present chart name/year/return type; retain chart IDs internally.",
        "input_schema": {"type": "object", "properties": {"tcc_chart_id": {"type": "string", "description": "Internal 16-character TCC chart ID."}, "year": {"type": "integer"}}, "required": []},
    },
    {
        "name": "oit_get_federal_chart",
        "description": "Read one discovered Federal Chart of Accounts from canonical GET /v1/fcoa/{chartId}.",
        "input_schema": {"type": "object", "properties": {"chart_id": _INTERNAL_CHART_ID}, "required": ["chart_id"]},
    },
    {
        "name": "oit_get_federal_chart_accounts",
        "description": "Read accounts plus TRC/TCC mapping state from canonical GET /v1/fcoa/{chartId}/accounts. Discover the chart by binder assignment/catalogue; do not ask users for chart/account IDs.",
        "input_schema": {"type": "object", "properties": {"chart_id": _INTERNAL_CHART_ID}, "required": ["chart_id"]},
    },
    {
        "name": "oit_get_preliminary_balances",
        "description": "Read OIT TAS preliminary balances for a return selected with oit_search_returns. This is the raw GL state, not proof of a completed return.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID}, "required": ["binder_id"]},
    },
    {
        "name": "oit_get_adjustments",
        "description": "Read OIT Book/Reclass/Tax adjustments for a return selected by entity/year/return context; retain the binder ID internally.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID}, "required": ["binder_id"]},
    },
    {
        "name": "oit_get_compute_status",
        "description": "Read OIT binder compute status after return discovery. Poll after a separately approved compute and validate the resulting state; request acceptance is not completion.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID}, "required": ["binder_id"]},
    },
    {
        "name": "oit_get_chart_assignments",
        "description": "Read chart assignments for a selected OIT return so Federal/TCC/adjustment chart IDs are discovered internally before chart/account work.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID}, "required": ["binder_id"]},
    },
    {
        "name": "oit_get_schedule_m3_lines",
        "description": "List binder-specific Schedule M-3 part/line descriptions and runtime line IDs. Resolve the return first and present descriptions, never ID homework.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID}, "required": ["binder_id"]},
    },
    {
        "name": "oit_search_schedule_m3_lines",
        "description": "Find a Schedule M-3 line by human description/number after resolving entity/year/return. Return a picker if ambiguous and retain the binder-specific line ID internally.",
        "input_schema": {"type": "object", "properties": {"line_search": {"type": "string"}, **_RETURN_CONTEXT}, "required": ["line_search"]},
    },
    {
        "name": "oit_get_schedule_m3_line_balances",
        "description": "Read balances for one selected Schedule M-3 line. Get binder and runtime line IDs through oit_search_schedule_m3_lines; present line descriptions/business balances.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID, "line_id": {"type": "integer", "description": "Binder-specific runtime line ID retained internally."}}, "required": ["binder_id", "line_id"]},
    },
    {
        "name": "oit_get_applicable_members",
        "description": "List recognizable binders eligible for membership in a selected OIT consolidation binder. Resolve both the parent and candidates by business labels; keep IDs internal.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID, "workarea_id": _INTERNAL_WORKAREA_ID}, "required": ["binder_id"]},
    },
    {
        "name": "oit_get_member_assignments",
        "description": "Read assigned member binders for a selected OIT consolidation return before reviewing consolidated balances/status or proposing membership changes.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID, "international_transfer": {"type": "boolean"}}, "required": ["binder_id"]},
    },
    {
        "name": "oit_get_consolidation_settings",
        "description": "Read consolidation settings for a selected OIT consolidated return; resolve the parent by entity/year/return first.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID}, "required": ["binder_id"]},
    },
    {
        "name": "oit_get_consolidation_statuses",
        "description": "Read consolidated-return compute statuses after resolving the parent return and assigned members. Do not infer consolidated completion from HTTP success.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID}, "required": ["binder_id"]},
    },
    {
        "name": "oit_check_consolidation",
        "description": "Resolve a consolidated OIT return by recognizable parent entity/year/type and aggregate assigned/applicable members, settings, statuses, and parent-binder balance state. Return a picker when ambiguous; never claim consolidation from HTTP success.",
        "input_schema": {"type": "object", "properties": _RETURN_CONTEXT, "required": []},
    },
    {
        "name": "oit_get_tax_return_forms",
        "description": "List organizer form names for a tax year and 1120/1065 return type. Metadata-only; let the user choose a form by name and retain technical context internally.",
        "input_schema": {"type": "object", "properties": {"tax_year": {"type": "string"}, "return_type": {"type": "string", "enum": ["1120", "1065"]}}, "required": ["tax_year", "return_type"]},
    },
    {
        "name": "oit_get_tax_return_fields",
        "description": "Discover organizer fields by tax year, return type, form name, field type, or user-facing screen name. Use labels for selection and retain exact field IDs internally; no open session is required.",
        "input_schema": {
            "type": "object",
            "properties": {
                "tax_year": {"type": "string"},
                "return_type": {"type": "string", "enum": ["1120", "1065"]},
                "form_name": {"type": "string", "description": "Canonical case-insensitive partial formName filter."},
                "field_type": {"type": "string", "description": "Canonical case-insensitive partial fieldType filter."},
                "screen_long_name": {"type": "string", "description": "Canonical case-insensitive partial user-facing screenLongName filter."},
                "include_string_values": {"type": "boolean", "default": False},
            },
            "required": ["tax_year", "return_type"],
        },
    },
    {
        "name": "oit_binder_readiness",
        "description": "Run safe baseline reads for an internally selected binder. Prefer oit_check_return_readiness for normal users; this snapshot never claims write readiness.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID}, "required": ["binder_id"]},
    },
    {
        "name": "oit_check_return_readiness",
        "description": "Resolve a return from recognizable entity/company/year/type context, then collect binder, chart-assignment, preliminary-balance, and compute reads. Return a picker when ambiguous; never request binder IDs.",
        "input_schema": {"type": "object", "properties": _RETURN_CONTEXT, "required": []},
    },
    {
        "name": "oit_check_trial_balance_load",
        "description": "Read-only trial-balance preflight: resolve the return, check readiness, discover its Federal Chart/accounts, validate account/TRC/TCC prerequisites, and produce an exact approval proposal. This tool never writes or computes.",
        "input_schema": {"type": "object", "properties": {"balances": _BALANCES_SCHEMA, **_RETURN_CONTEXT}, "required": ["balances"]},
    },
    {
        "name": "oit_post_preliminary_balances",
        "description": "Post one approved native list of preliminary balances to the internally selected OIT binder. WRITE ACTION: requires exact user confirmation after oit_check_trial_balance_load; read balances back afterward. HTTP success is not return completion.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID, "balances": _BALANCES_SCHEMA, "dry_run": {"type": "boolean", "default": False}}, "required": ["binder_id", "balances"]},
    },
    {
        "name": "oit_initialize_binder",
        "description": "Initialize/compute a selected OIT binder where the canonical prior-year import/export prerequisite applies. WRITE ACTION: requires exact user confirmation; use dry_run=true to preview and validate status afterward.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID, "dry_run": {"type": "boolean", "default": False}}, "required": ["binder_id"]},
    },
    {
        "name": "oit_run_compute",
        "description": "Submit OIT TAS compute only after balance readback. WRITE ACTION: requires user confirmation that is exact and separate from balance approval; use dry_run=true to preview, then poll oit_get_compute_status and validate the return state.",
        "input_schema": {"type": "object", "properties": {"binder_id": _INTERNAL_BINDER_ID, "refresh_entity_info": {"type": "boolean", "default": True}, "refresh_history": {"type": "boolean", "default": True}, "dry_run": {"type": "boolean", "default": False}}, "required": ["binder_id"]},
    },
]

HANDLERS = {
    "oit_list_workareas": lambda args: oit_list_workareas(**args),
    "oit_get_workarea": lambda args: oit_get_workarea(**args),
    "oit_get_binder": lambda args: oit_get_binder(**args),
    "oit_get_binder_summaries": lambda args: oit_get_binder_summaries(**args),
    "oit_search_returns": lambda args: oit_search_returns(**args),
    "oit_list_workarea_entities": lambda args: oit_list_workarea_entities(**args),
    "oit_get_entity": lambda args: oit_get_entity(**args),
    "oit_list_federal_charts": lambda args: oit_list_federal_charts(**args),
    "oit_get_federal_chart": lambda args: oit_get_federal_chart(**args),
    "oit_get_federal_chart_accounts": lambda args: oit_get_federal_chart_accounts(**args),
    "oit_get_preliminary_balances": lambda args: oit_get_preliminary_balances(**args),
    "oit_get_adjustments": lambda args: oit_get_adjustments(**args),
    "oit_get_compute_status": lambda args: oit_get_compute_status(**args),
    "oit_get_chart_assignments": lambda args: oit_get_chart_assignments(**args),
    "oit_get_schedule_m3_lines": lambda args: oit_get_schedule_m3_lines(**args),
    "oit_search_schedule_m3_lines": lambda args: oit_search_schedule_m3_lines(**args),
    "oit_get_schedule_m3_line_balances": lambda args: oit_get_schedule_m3_line_balances(**args),
    "oit_get_applicable_members": lambda args: oit_get_applicable_members(**args),
    "oit_get_member_assignments": lambda args: oit_get_member_assignments(**args),
    "oit_get_consolidation_settings": lambda args: oit_get_consolidation_settings(**args),
    "oit_get_consolidation_statuses": lambda args: oit_get_consolidation_statuses(**args),
    "oit_check_consolidation": lambda args: oit_check_consolidation(**args),
    "oit_get_tax_return_forms": lambda args: oit_get_tax_return_forms(**args),
    "oit_get_tax_return_fields": lambda args: oit_get_tax_return_fields(**args),
    "oit_binder_readiness": lambda args: oit_binder_readiness(**args),
    "oit_check_return_readiness": lambda args: oit_check_return_readiness(**args),
    "oit_check_trial_balance_load": lambda args: oit_check_trial_balance_load(**args),
    "oit_post_preliminary_balances": lambda args: oit_post_preliminary_balances(**args),
    "oit_initialize_binder": lambda args: oit_initialize_binder(**args),
    "oit_run_compute": lambda args: oit_run_compute(**args),
}
