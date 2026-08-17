"""Canonical Common Accounts contract corrections.

Sources:
- tr-knowledge/api-specs/platform/common-accounts-service-10.json
- tr-knowledge/api-specs/platform/ONESOURCE-OAuth2-Authentication.json

The Common Accounts service publishes supported prediction/apply endpoints and optional
Client Manager headers.  This shim replaces legacy browser/private prediction routes with
those public APIs while keeping the broader client-assertion OAuth migration separate.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from tools.onesource_oauth_contract import compose_scopes


def explicit_client_context() -> tuple[str, str]:
    """Return explicitly supplied Client Manager id/number without inventing CM mode."""
    import request_context

    surface = request_context.get_structured_context()
    cm = surface.get("client_manager") if isinstance(surface.get("client_manager"), dict) else {}
    client = surface.get("client") if isinstance(surface.get("client"), dict) else {}
    client_id = cm.get("client_id") or client.get("client_manager_id") or ""
    client_number = cm.get("client_number") or client.get("client_manager_number") or ""
    return str(client_id).strip(), str(client_number).strip()


def _headers(token: str, *, include_client_headers: bool = True, content_type: bool = False) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    if content_type:
        headers["Content-Type"] = "application/json"
    if include_client_headers:
        client_id, client_number = explicit_client_context()
        if client_id:
            headers["X-ONESOURCE-Client-Id"] = client_id
        if client_number:
            headers["X-ONESOURCE-Client-Number"] = client_number
    return headers


def _raise_api_error(module: Any, resp: httpx.Response, hint: str) -> None:
    module._check_perm(resp, hint)
    if resp.is_success:
        return
    try:
        detail = resp.json()
    except Exception:
        detail = resp.text or "(empty body)"
    raise httpx.HTTPStatusError(
        f"HTTP {resp.status_code}: {detail}", request=resp.request, response=resp
    )


def install_common_accounts_contract(module: Any) -> None:
    """Install source-backed Common Accounts auth/context and prediction operations."""

    async def _get_accounts_token() -> str:
        now = time.time()
        cfg = module._cfg()
        app_id, app_secret = module._tc.resolve_product_credentials(cfg, "oct")
        base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
        base_scope = cfg.get("admin_scope", "urn:tr:onesource:auth:api:administration.accounts")
        cm_client_id, _ = explicit_client_context()
        scopes = compose_scopes(base_scope, cm_client_id)
        cache = module._accounts_token_cache
        cache_key = (app_id, base, scopes)
        if (
            cache.get("value")
            and cache.get("expires_at", 0) > now + 60
            and cache.get("key") == cache_key
        ):
            return cache["value"]

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{base}/oauth2/v1/token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": app_id,
                    "client_secret": app_secret,
                    "scopes": scopes,
                },
            )
            resp.raise_for_status()
            result = resp.json()
        token = result.get("access_token") or result.get("token", "")
        cache.update({
            "value": token,
            "expires_at": now + 1799,
            "key": cache_key,
            "client_manager_client_id": cm_client_id or None,
        })
        return token

    async def onesource_predict_account_hierarchy(chart_id: str, account_codes: list) -> dict:
        """Predict/apply FH mappings for up to 100 chart account codes via Common Accounts."""
        try:
            if not isinstance(account_codes, list) or not account_codes:
                return {"error": "account_codes must be a non-empty list of account codes."}
            if len(account_codes) > 100:
                return {"error": "Common Accounts accepts at most 100 account codes per synchronous prediction request."}
            token = await _get_accounts_token()
            path = f"{chart_id}/accounts/predictions"
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{module._coa_base()}/{path}",
                    headers=_headers(token, include_client_headers=True, content_type=True),
                    json={"code": [str(code) for code in account_codes]},
                )
            _raise_api_error(module, resp, path)
            return resp.json() if resp.text else {"success": True}
        except module._PermDenied as e:
            return e.payload
        except Exception as e:
            return {"error": str(e)}

    async def onesource_predict_account_hierarchy_job(chart_id: str) -> dict:
        """Trigger documented async FH prediction for unmapped accounts (first 10K)."""
        try:
            token = await _get_accounts_token()
            path = f"{chart_id}/accounts/predictions/job"
            async with httpx.AsyncClient(timeout=30) as client:
                # The canonical operation documents only chart_of_accounts_id here; unlike
                # neighbouring operations it does not document Client Id/Number headers.
                resp = await client.post(
                    f"{module._coa_base()}/{path}",
                    headers=_headers(token, include_client_headers=False),
                )
            _raise_api_error(module, resp, path)
            return resp.json() if resp.text else {"success": True}
        except module._PermDenied as e:
            return e.payload
        except Exception as e:
            return {"error": str(e)}

    async def onesource_approve_account_hierarchy(chart_id: str, account_code: str) -> dict:
        """Approve an AI-assigned hierarchy mapping via the documented Common Accounts API."""
        try:
            token = await _get_accounts_token()
            path = f"{chart_id}/accounts/{account_code}/approve-hierarchy"
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    f"{module._coa_base()}/{path}",
                    headers=_headers(token, include_client_headers=True),
                )
            _raise_api_error(module, resp, path)
            return resp.json() if resp.text else {"success": True}
        except module._PermDenied as e:
            return e.payload
        except Exception as e:
            return {"error": str(e)}

    module._get_accounts_token = _get_accounts_token
    module.onesource_predict_account_hierarchy = onesource_predict_account_hierarchy
    module.onesource_predict_account_hierarchy_job = onesource_predict_account_hierarchy_job
    module.onesource_approve_account_hierarchy = onesource_approve_account_hierarchy

    descriptions = {
        "onesource_predict_account_hierarchy": (
            "Predict and apply financial-hierarchy mappings for up to 100 account codes using "
            "the public ONESOURCE Common Accounts API."
        ),
        "onesource_predict_account_hierarchy_job": (
            "Trigger the public Common Accounts async hierarchy-prediction job for unmapped "
            "accounts in a chart (first 10K). REQUIRES CONFIRMATION."
        ),
        "onesource_approve_account_hierarchy": (
            "Approve an AI-assigned financial-hierarchy mapping through the public Common "
            "Accounts API. REQUIRES CONFIRMATION."
        ),
    }
    for tool in module.TOOLS:
        name = tool.get("name")
        if name in descriptions:
            tool["description"] = descriptions[name]
