"""
OTP OData Analytical API tools.
Base URL: https://api.onesourcetax.com/data-query-reporting/tax-provision
Also available at EMEA: https://api-emea.onesourcetax.com/data-query-reporting/tax-provision
Auth: OTP token + x-OneSourceInstanceId header
All GET endpoints support OData params: $top, $skip, $filter, $select, $orderby
"""

import httpx
import tenant_config as _tc
from tools.onesource_platform import _get_otp_token


def _otp_odata_base() -> str:
    """Resolve the OTP OData host for whichever tenant OTP currently routes to.

    OTP OData uses the UI server (e.g. emea1.onesourcetax.com), not the API gateway -- the
    gateway returns 403 because OData isn't subscribed there.

    (fixed 2026-08-11: this read `cfg.get("ui_url", "https://emea1...")`, but `.get()` with a
    default only fires when the KEY IS ABSENT -- a tenant with `ui_url: ""` (exactly how the
    AMER 6Y9 tenant was saved, since the form leaves it blank) returns "" and produced a
    malformed hostless URL. Worse, when the key really was missing it silently defaulted every
    tenant to the EMEA UI host regardless of region. Now derives the UI host from the tenant's
    OWN base_url when ui_url isn't set, using the same api-<region> -> <region>1 convention
    already used in onesource_platform.py, and fails loudly rather than guessing a region.)
    """
    cfg = _tc.get_product_tenant("otp")
    ui_base = (cfg.get("ui_url") or "").strip().rstrip("/")
    if not ui_base:
        import re
        api_base = (cfg.get("base_url") or "").strip().rstrip("/")
        if not api_base:
            raise ValueError(
                "OTP OData needs a UI host, but the active OTP tenant has neither ui_url nor "
                "base_url set. Fill in the tenant's UI URL in Settings."
            )
        # api-emea.onesourcetax.com -> emea1.onesourcetax.com ; api.onesourcetax.com -> www...
        ui_base = re.sub(r"api-(\w+)\.onesourcetax\.com", r"\g<1>1.onesourcetax.com", api_base)
        ui_base = re.sub(r"//api\.onesourcetax\.com", "//www.onesourcetax.com", ui_base)
        if ui_base == api_base:
            raise ValueError(
                f"OTP OData could not derive a UI host from base_url '{api_base}' for the active "
                f"OTP tenant, and no ui_url is configured. Set the tenant's UI URL in Settings "
                f"rather than risk querying the wrong region."
            )
    return f"{ui_base}/tax-provision"


def _otp_odata_headers_extra() -> dict:
    """(fixed 2026-08-11) This defaulted the instance id to the literal string "8533871" -- the
    GFN DEMO instance. That is the exact hardcoded-fallback bug documented as fixed across six
    call sites on 2026-08-06; this seventh site was missed. On any tenant without an
    otp_instance_id (e.g. the newly-added AMER 6Y9), every OData query would have been silently
    answered against GFN's demo data, returning a confident, well-formed answer about entirely
    the wrong company with nothing in the response indicating the substitution. Now routes
    through _otp_instance_id, which raises _OtpInstanceMissing instead of guessing.
    """
    from tools.onesource_platform import _otp_instance_id
    cfg = _tc.get_product_tenant("otp")
    return {"x-OneSourceInstanceId": _otp_instance_id(cfg)}


async def _otp_odata_get(path: str, params: dict = None) -> dict:
    try:
        token = await _get_otp_token()
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        headers.update(_otp_odata_headers_extra())
        async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
            resp = await client.get(
                f"{_otp_odata_base()}/{path.lstrip('/')}",
                headers=headers,
                params=params or {},
            )
            # OData on the UI server returns HTML login page when session expired
            if resp.status_code in (302, 301) or (resp.headers.get("content-type", "").startswith("text/html")):
                return {"error": "otp_odata_session_expired", "message": "OTP OData requires an active ONESOURCE browser session. Your session has expired — log back into ONESOURCE (emea1.onesourcetax.com) and retry.", "status": resp.status_code}
            resp.raise_for_status()
            try:
                return resp.json()
            except Exception:
                content = resp.text[:200]
                if "<html" in content.lower() or "<!doctype" in content.lower():
                    return {"error": "otp_odata_session_expired", "message": "OTP OData returned an HTML login page — your ONESOURCE session has expired. Log back in and retry."}
                return {"error": f"Non-JSON response: {content}"}
    except Exception as e:
        return {"error": str(e)}


async def _otp_odata_post(path: str, body: dict = None) -> dict:
    try:
        token = await _get_otp_token()
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}
        headers.update(_otp_odata_headers_extra())
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{_otp_odata_base()}/{path.lstrip('/')}",
                headers=headers,
                json=body or {},
            )
            resp.raise_for_status()
            try:
                return resp.json()
            except Exception:
                return {"success": True, "status": resp.status_code}
    except Exception as e:
        return {"error": str(e)}


async def otp_odata_tax_provision(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP tax provision calculations via OData. Supports $filter e.g. 'DatasetName eq 2024'."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/TaxProvision", params)


async def otp_odata_tax_provision_detail(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP tax provision detail records via OData."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/TaxProvisionDetail", params)


async def otp_odata_etr(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP effective tax rate (ETR) data — profit and adjustments for the period."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/EffectiveTaxRate", params)


async def otp_odata_deferred_balances(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP deferred tax balances (tax effected) via OData."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/deferred-balances", params)


async def otp_odata_deferred_balances_federal(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP federal deferred tax balances via OData."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/deferred-balances-federal", params)


async def otp_odata_deferred_balances_state(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP state deferred tax balances via OData."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/deferred-balances-state", params)


async def otp_odata_deferred_workpaper(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP deferred workpaper detail — temporary difference beginning/ending balances."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/deferred-workpaper", params)


async def otp_odata_component_detail(filter: str = "", top: int = 100, skip: int = 0, select: str = "") -> dict:
    """Query OTP component detail — line-items from Tax Provision and Trial Balance."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    if select:
        params["$select"] = select
    return await _otp_odata_get("odata/v1/component-detail", params)


async def otp_odata_taxes_payable(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP taxes payable details via OData."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/Payable", params)


async def otp_odata_sign_off_status(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP sign-off workflow status records via OData."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/SignOffStatus", params)


async def otp_odata_state_provision(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP state provision data broken out by state via OData."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/StateProvision", params)


async def otp_odata_state_provision_detail(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP state provision detail via OData."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/StateProvisionDetail", params)


async def otp_odata_subconsolidation(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP subconsolidation records via OData."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/Subconsolidation", params)


async def otp_odata_questionnaire(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP questionnaire records (questions and answers) via OData."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/Questionnaire", params)


async def otp_odata_rollup(filter: str = "", top: int = 100, skip: int = 0) -> dict:
    """Query OTP rollup details (data tiering definitions) via OData."""
    params = {"$top": top, "$skip": skip}
    if filter:
        params["$filter"] = filter
    return await _otp_odata_get("odata/v1/rollup", params)


async def otp_odata_get_sync_info() -> dict:
    """Get the last OTP datalake sync information: status, timestamp, and next scheduled sync."""
    return await _otp_odata_get("odata/v1/get-last-sync-info")


async def otp_odata_get_sync_history() -> dict:
    """Get history of all OTP datalake sync runs (manual and scheduled)."""
    return await _otp_odata_get("odata/v1/get-sync-history")


async def otp_odata_trigger_sync() -> dict:
    """Trigger an on-demand OTP datalake sync to refresh analytical data. REQUIRES confirmation."""
    return await _otp_odata_post("odata/v1/trigger-sync")


TOOLS = [
    {"name": "otp_odata_tax_provision", "description": "Query OTP tax provision calculations via OData. filter: OData $filter expression e.g. 'DatasetName eq 2024'. top/skip for pagination.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer", "default": 100}, "skip": {"type": "integer", "default": 0}}, "required": []}},
    {"name": "otp_odata_tax_provision_detail", "description": "Query OTP tax provision detail records via OData.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_etr", "description": "Query OTP effective tax rate (ETR) data — profit and adjustments for the period.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_deferred_balances", "description": "Query OTP deferred tax balances (tax effected) via OData.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_deferred_balances_federal", "description": "Query OTP federal deferred tax balances via OData.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_deferred_balances_state", "description": "Query OTP state deferred tax balances via OData.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_deferred_workpaper", "description": "Query OTP deferred workpaper detail — temporary difference beginning/ending balances.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_component_detail", "description": "Query OTP component detail — line-items from Tax Provision and Trial Balance.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}, "select": {"type": "string"}}, "required": []}},
    {"name": "otp_odata_taxes_payable", "description": "Query OTP taxes payable details via OData.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_sign_off_status", "description": "Query OTP sign-off workflow status records via OData.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_state_provision", "description": "Query OTP state provision data broken out by state via OData.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_state_provision_detail", "description": "Query OTP state provision detail via OData.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_subconsolidation", "description": "Query OTP subconsolidation records via OData.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_questionnaire", "description": "Query OTP questionnaire records (questions and answers) via OData.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_rollup", "description": "Query OTP rollup details (data tiering definitions) via OData.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "top": {"type": "integer"}, "skip": {"type": "integer"}}, "required": []}},
    {"name": "otp_odata_get_sync_info", "description": "Get the last OTP datalake sync info: status, timestamp, next scheduled.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "otp_odata_get_sync_history", "description": "Get history of all OTP datalake sync runs.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "otp_odata_trigger_sync", "description": "Trigger an on-demand OTP datalake sync. REQUIRES CONFIRMATION.", "input_schema": {"type": "object", "properties": {}, "required": []}},
]

HANDLERS = {
    "otp_odata_tax_provision": lambda args: otp_odata_tax_provision(**args),
    "otp_odata_tax_provision_detail": lambda args: otp_odata_tax_provision_detail(**args),
    "otp_odata_etr": lambda args: otp_odata_etr(**args),
    "otp_odata_deferred_balances": lambda args: otp_odata_deferred_balances(**args),
    "otp_odata_deferred_balances_federal": lambda args: otp_odata_deferred_balances_federal(**args),
    "otp_odata_deferred_balances_state": lambda args: otp_odata_deferred_balances_state(**args),
    "otp_odata_deferred_workpaper": lambda args: otp_odata_deferred_workpaper(**args),
    "otp_odata_component_detail": lambda args: otp_odata_component_detail(**args),
    "otp_odata_taxes_payable": lambda args: otp_odata_taxes_payable(**args),
    "otp_odata_sign_off_status": lambda args: otp_odata_sign_off_status(**args),
    "otp_odata_state_provision": lambda args: otp_odata_state_provision(**args),
    "otp_odata_state_provision_detail": lambda args: otp_odata_state_provision_detail(**args),
    "otp_odata_subconsolidation": lambda args: otp_odata_subconsolidation(**args),
    "otp_odata_questionnaire": lambda args: otp_odata_questionnaire(**args),
    "otp_odata_rollup": lambda args: otp_odata_rollup(**args),
    "otp_odata_get_sync_info": lambda args: otp_odata_get_sync_info(),
    "otp_odata_get_sync_history": lambda args: otp_odata_get_sync_history(),
    "otp_odata_trigger_sync": lambda args: otp_odata_trigger_sync(),
}
