"""
ONESOURCE Platform tools: User Management, Client Management, Calendar/Due Dates,
Documents (ODMS), and OTP (Tax Provision).

Auth: OAuth2 client_credentials — same credentials as onesource.py unless otherwise noted.
Base URLs vary by API family; all read from tenant_config.get_onesource().
"""

import asyncio
import base64
import time
from typing import Any

import httpx
import tenant_config as _tc

# ── Base URLs ─────────────────────────────────────────────────────────────────
# Platform Admin APIs: use the ACTIVE tenant's base_url (same regional routing
# as all other product APIs). The spec defines EMEA/APAC/global variants.
# _admin_base() is called at runtime so it always reflects the current tenant.

def _admin_base() -> str:
    """Admin orgs base URL - routed via the shared service resolver (2026-08-11)."""
    import tenant_config as _tc
    return _tc.resolve_service_base("admin_orgs") + "/administration/organizations"


def _admin_base_for_tenant(tenant: dict) -> str:
    """Admin orgs base for an already-resolved product tenant.

    Product-action preflight may need Client Manager clients from the OCT-routed tenant
    even when the independently configured Platform route points elsewhere.
    """
    base = str(tenant.get("admin_orgs_base_url") or tenant.get("base_url") or "").rstrip("/")
    if not base:
        raise ValueError(f"Tenant '{tenant.get('id', '?')}' has no base_url configured.")
    return base + "/administration/organizations"

def _acl_base() -> str:
    """Access-control base URL — routed via the shared service resolver (2026-08-11)."""
    import tenant_config as _tc
    return _tc.resolve_service_base("access_control") + "/administration/access-control/v1"

def _docs_base() -> str:
    """ODMS base URL — routed via the shared service resolver (2026-08-11)."""
    import tenant_config as _tc
    return _tc.resolve_service_base("documents") + "/odms"

# ── Token caches ──────────────────────────────────────────────────────────────
_oct_token_cache: dict = {}
_otp_token_cache: dict = {}


class _PermDenied(Exception):
    """Raised on 401/403 responses to surface structured permission errors."""
    def __init__(self, tool_hint: str, status_code: int, body: str = ""):
        import tenant_config as _tc
        self.payload = _tc.permission_error_message(tool_hint, status_code, body)
        super().__init__(str(self.payload))


def _check_perm(resp: httpx.Response, tool_hint: str) -> None:
    if resp.status_code in (401, 403):
        raise _PermDenied(tool_hint, resp.status_code, resp.text[:300])


def _cfg(product: str = "platform"):
    import tenant_config as _tc
    return _tc.get_product_tenant(product)


async def _get_oct_token() -> str:
    """Get OCT bearer token (shared cache keyed on client_id)."""
    now = time.time()
    cfg = _cfg()
    # (fixed 2026-08-11) resolve via the shared generic-client_id/secret fallback
    # chain -- see tenant_config.resolve_product_credentials for why.
    client_id, client_secret = _tc.resolve_product_credentials(cfg, "oct")
    base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
    # Cache key includes BASE, not just client_id (2026-08-11): the same credentials pointed at
    # a different region after a tenant switch would otherwise keep serving a token minted
    # against the OLD host, producing auth failures that look like bad credentials.
    cache_key = (client_id, base)
    if (
        _oct_token_cache.get("value")
        and _oct_token_cache.get("expires_at", 0) > now + 60
        and _oct_token_cache.get("key") == cache_key
    ):
        return _oct_token_cache["value"]
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"{base}/oauth2/v1/token",
            data={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
                "scope": cfg.get("oct_scope", "urn:tr:onesource:auth:api:corporatetax"),
            },
        )
        resp.raise_for_status()
        result = resp.json()
    token = result.get("access_token") or result.get("token", "")
    _oct_token_cache.update({"value": token, "expires_at": now + 1799, "key": cache_key})
    return token


async def _get_otp_token() -> str:
    """Get OTP bearer token (may use different credentials)."""
    now = time.time()
    cfg = _cfg("otp")
    # (fixed 2026-08-11) now goes through the shared resolver (generic client_id/
    # secret first, oct_* as final legacy fallback) instead of a one-off ad hoc
    # "otp or oct" check -- same fix as OCT/OSR, kept consistent across all three.
    otp_id, otp_secret = _tc.resolve_product_credentials(cfg, "otp")
    otp_scope  = cfg.get("otp_scope", "urn:tr:onesource:auth:api:taxprovision")
    base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
    # Cache key includes BASE (2026-08-11) -- switching OTP from EMEA to AMER must not reuse a
    # token minted against the EMEA host. See _get_oct_token above.
    cache_key = (otp_id, base)
    if (
        _otp_token_cache.get("value")
        and _otp_token_cache.get("expires_at", 0) > now + 60
        and _otp_token_cache.get("key") == cache_key
    ):
        return _otp_token_cache["value"]
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"{base}/oauth2/v1/token",
            data={
                "grant_type": "client_credentials",
                "client_id": otp_id,
                "client_secret": otp_secret,
                "scope": otp_scope,
            },
        )
        resp.raise_for_status()
        result = resp.json()
    token = result.get("access_token") or result.get("token", "")
    _otp_token_cache.update({"value": token, "expires_at": now + 1799, "key": cache_key})
    return token


_admin_token_cache: dict = {}
_acl_token_cache: dict = {}
_accounts_token_cache: dict = {}

async def _get_accounts_token() -> str:
    """Get token using administration.accounts scope — for COA, financial hierarchy, currencies, jurisdictions."""
    now = time.time()
    cfg = _cfg()
    # (fixed 2026-08-11) via resolve_product_credentials, NOT a direct oct_client_id read --
    # a tenant using only the generic client_id/client_secret authenticated with EMPTY
    # credentials here. Cache key includes base so a region switch can't reuse a stale token.
    client_id, client_secret = _tc.resolve_product_credentials(cfg, "oct")
    scope = cfg.get("admin_scope", "urn:tr:onesource:auth:api:administration.accounts")
    cache_key = f"{client_id}:{scope}:{cfg.get('base_url','')}"   # host included (2026-08-11)
    if (
        _accounts_token_cache.get("value")
        and _accounts_token_cache.get("expires_at", 0) > now + 60
        and _accounts_token_cache.get("key") == cache_key
    ):
        return _accounts_token_cache["value"]
    base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"{base}/oauth2/v1/token",
            data={"grant_type": "client_credentials", "client_id": client_id,
                  "client_secret": client_secret, "scope": scope},
        )
        resp.raise_for_status()
        result = resp.json()
    token = result.get("access_token") or result.get("token", "")
    _accounts_token_cache.update({"value": token, "expires_at": now + 1799, "key": cache_key})
    return token


_entities_token_cache: dict = {}

async def _get_entities_token() -> str:
    """Get token for the Common Entities API — uses administration.entities scope.

    (added 2026-08-06 — onesource_provision_entity_from_ch was calling
    /administration/v1/entities with the corporatetax-scoped token, which the gateway
    rejects with 401 insufficient_scope.)
    """
    now = time.time()
    cfg = _cfg()
    # (fixed 2026-08-11) via resolve_product_credentials, NOT a direct oct_client_id read --
    # a tenant using only the generic client_id/client_secret authenticated with EMPTY
    # credentials here. Cache key includes base so a region switch can't reuse a stale token.
    client_id, client_secret = _tc.resolve_product_credentials(cfg, "oct")
    scope = cfg.get("entities_scope", "urn:tr:onesource:auth:api:administration.entities")
    cache_key = f"{client_id}:{scope}:{cfg.get('base_url','')}"   # host included (2026-08-11)
    if (
        _entities_token_cache.get("value")
        and _entities_token_cache.get("expires_at", 0) > now + 60
        and _entities_token_cache.get("key") == cache_key
    ):
        return _entities_token_cache["value"]
    base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"{base}/oauth2/v1/token",
            data={"grant_type": "client_credentials", "client_id": client_id,
                  "client_secret": client_secret, "scope": scope},
        )
        resp.raise_for_status()
        result = resp.json()
    token = result.get("access_token") or result.get("token", "")
    _entities_token_cache.update({"value": token, "expires_at": now + 1799, "key": cache_key})
    return token


async def _get_admin_token(tenant: dict | None = None) -> str:
    """Get admin token for Users/Groups/Clients API using the ACTIVE tenant only.

    Uses organizations_scope from the active tenant's config. Never falls back to
    another tenant — if the active tenant doesn't have this API product subscribed,
    the call will fail with a clear error so the user knows to check their settings.
    """
    now = time.time()
    cfg = tenant if tenant is not None else _cfg()
    # (fixed 2026-08-11) via resolve_product_credentials, NOT a direct oct_client_id read --
    # a tenant using only the generic client_id/client_secret authenticated with EMPTY
    # credentials here. Cache key includes base so a region switch can't reuse a stale token.
    client_id, client_secret = _tc.resolve_product_credentials(cfg, "oct")
    scope = cfg.get("organizations_scope",
                    "urn:tr:onesource:auth:api:administration.organizations")
    cache_key = f"{client_id}:{scope}:{cfg.get('base_url','')}"   # host included (2026-08-11)
    if (
        _admin_token_cache.get("value")
        and _admin_token_cache.get("expires_at", 0) > now + 60
        and _admin_token_cache.get("key") == cache_key
    ):
        return _admin_token_cache["value"]
    base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"{base}/oauth2/v1/token",
            data={"grant_type": "client_credentials", "client_id": client_id,
                  "client_secret": client_secret, "scope": scope},
        )
        resp.raise_for_status()
        result = resp.json()
    token = result.get("access_token") or result.get("token", "")
    _admin_token_cache.update({"value": token, "expires_at": now + 1799, "key": cache_key})
    return token


async def _get_acl_token() -> str:
    """Get token for Access Control API — uses administration.accesscontrol scope."""
    now = time.time()
    cfg = _cfg()
    # (fixed 2026-08-11) via resolve_product_credentials, NOT a direct oct_client_id read --
    # a tenant using only the generic client_id/client_secret authenticated with EMPTY
    # credentials here. Cache key includes base so a region switch can't reuse a stale token.
    client_id, client_secret = _tc.resolve_product_credentials(cfg, "oct")
    scope = cfg.get("accesscontrol_scope",
                    "urn:tr:onesource:auth:api:administration.accesscontrol")
    cache_key = f"{client_id}:{scope}:{cfg.get('base_url','')}"   # host included (2026-08-11)
    if (
        _acl_token_cache.get("value")
        and _acl_token_cache.get("expires_at", 0) > now + 60
        and _acl_token_cache.get("key") == cache_key
    ):
        return _acl_token_cache["value"]
    base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"{base}/oauth2/v1/token",
            data={"grant_type": "client_credentials", "client_id": client_id,
                  "client_secret": client_secret, "scope": scope},
        )
        resp.raise_for_status()
        result = resp.json()
    token = result.get("access_token") or result.get("token", "")
    _acl_token_cache.update({"value": token, "expires_at": now + 1799, "key": cache_key})
    return token


async def _admin_get(path: str, params: dict | None = None, *, tenant: dict | None = None) -> Any:
    token = await _get_admin_token(tenant)
    base = _admin_base_for_tenant(tenant) if tenant is not None else _admin_base()
    url = f"{base}/{path.lstrip('/')}"
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}, params=params or {})
    _check_perm(resp, path)
    if not resp.is_success:
        try: detail = resp.json()
        except Exception: detail = resp.text or "(empty)"
        raise httpx.HTTPStatusError(f"HTTP {resp.status_code}: {detail}", request=resp.request, response=resp)
    return resp.json()


async def _admin_post(path: str, body: Any) -> Any:
    token = await _get_admin_token()
    url = f"{_admin_base()}/{path.lstrip('/')}"
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}, json=body)
    _check_perm(resp, path)
    if not resp.is_success:
        try: detail = resp.json()
        except Exception: detail = resp.text or "(empty)"
        raise httpx.HTTPStatusError(f"HTTP {resp.status_code}: {detail}", request=resp.request, response=resp)
    return resp.json()


async def _admin_patch(path: str, body: Any) -> Any:
    token = await _get_admin_token()
    url = f"{_admin_base()}/{path.lstrip('/')}"
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.patch(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}, json=body)
    _check_perm(resp, path)
    if not resp.is_success:
        try: detail = resp.json()
        except Exception: detail = resp.text or "(empty)"
        raise httpx.HTTPStatusError(f"HTTP {resp.status_code}: {detail}", request=resp.request, response=resp)
    return resp.json() if resp.text else {"success": True}


async def _admin_delete(path: str) -> Any:
    token = await _get_admin_token()
    url = f"{_admin_base()}/{path.lstrip('/')}"
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.delete(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    _check_perm(resp, path)
    if not resp.is_success:
        try: detail = resp.json()
        except Exception: detail = resp.text or "(empty)"
        raise httpx.HTTPStatusError(f"HTTP {resp.status_code}: {detail}", request=resp.request, response=resp)
    return resp.json() if resp.text else {"success": True}


async def _acl_get(path: str, params: dict | None = None) -> Any:
    """GET against the Access Control v1 API — uses administration.accesscontrol scope."""
    token = await _get_acl_token()
    url = f"{_acl_base()}/{path.lstrip('/')}"
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}, params=params or {})
    _check_perm(resp, path)
    if not resp.is_success:
        try: detail = resp.json()
        except Exception: detail = resp.text or "(empty)"
        raise httpx.HTTPStatusError(f"HTTP {resp.status_code}: {detail}", request=resp.request, response=resp)
    return resp.json()


async def _acl_patch(path: str, body: list | dict) -> Any:
    """PATCH against the Access Control v1 API — uses administration.accesscontrol scope."""
    token = await _get_acl_token()
    url = f"{_acl_base()}/{path.lstrip('/')}"
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.patch(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}, json=body)
    _check_perm(resp, path)
    if not resp.is_success:
        try: detail = resp.json()
        except Exception: detail = resp.text or "(empty)"
        raise httpx.HTTPStatusError(f"HTTP {resp.status_code}: {detail}", request=resp.request, response=resp)
    return resp.json() if resp.text else {"success": True}


def _paged(data: Any, offset: int, limit: int, items_key: str, extra: dict | None = None) -> dict:
    """Normalise a ONESOURCE paged collection into a consistent, honest envelope.

    The Platform/Access-Control APIs return {_links, _meta: {totalItems}, items: [...]}.
    Callers need total_items/has_more so the model can tell the difference between
    "that's everything" and "that's the first page" — without it, a truncated list
    reads as a complete answer.

    (added 2026-08-06 — see the pagination fixes on the Access Control functions below.)
    """
    items = data.get("items", data) if isinstance(data, dict) else data
    total = None
    if isinstance(data, dict):
        meta = data.get("_meta") or {}
        if isinstance(meta, dict):
            total = meta.get("totalItems", meta.get("total"))
    if total is None and isinstance(items, list):
        total = len(items)
    has_more = isinstance(total, int) and (offset + limit) < total
    out: dict = {
        "offset": offset,
        "limit": limit,
        "total_items": total,
        "has_more": has_more,
        items_key: items,
    }
    if has_more:
        out["next_offset"] = offset + limit
        out["note"] = (
            f"Showing items {offset + 1}-{offset + len(items) if isinstance(items, list) else offset + limit} "
            f"of {total}. Call again with offset={offset + limit} to see the rest."
        )
    if extra:
        out.update(extra)
    return out


def _otp_paged(data: Any, offset: int, limit: int, items_key: str, extra: dict | None = None) -> dict:
    """Same as _paged but for the OTP classic APIs, whose meta is {offset, limit, total, sort}.

    (added 2026-08-06 — the OTP list endpoints default to limit=10, so every OTP list tool
    was silently returning only the first 10 rows.)
    """
    return _paged(data, offset, limit, items_key, extra)


_cal_token_cache: dict = {}

async def _get_cal_token() -> str:
    """Get Calendar bearer token using the calendar.duedates scope."""
    now = time.time()
    cfg = _cfg("calendar")
    # (fixed 2026-08-11) see _get_accounts_token -- resolver instead of a direct oct_client_id
    # read, and cache keyed on host as well so a region switch can't reuse a stale token.
    client_id, client_secret = _tc.resolve_product_credentials(cfg, "oct")
    base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
    cache_key = f"{client_id}:{base}"
    if (
        _cal_token_cache.get("value")
        and _cal_token_cache.get("expires_at", 0) > now + 60
        and _cal_token_cache.get("key") == cache_key
    ):
        return _cal_token_cache["value"]
    cal_scope = cfg.get("calendar_scope", "urn:tr:onesource:auth:api:calendar.duedates")
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"{base}/oauth2/v1/token",
            data={"grant_type": "client_credentials", "client_id": client_id,
                  "client_secret": client_secret, "scope": cal_scope},
        )
        resp.raise_for_status()
        result = resp.json()
    token = result.get("access_token", "")
    _cal_token_cache.update({"value": token, "expires_at": now + 1799, "key": cache_key})
    return token


async def _cal_get(path: str, params: dict | None = None) -> Any:
    token = await _get_cal_token()
    base = _cfg("calendar").get("base_url", "https://api-emea.onesourcetax.com")
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(
            f"{base}/calendar/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params=params or {},
        )
    _check_perm(resp, path)
    resp.raise_for_status()
    return resp.json()


async def _cal_post(path: str, body: dict) -> Any:
    token = await _get_cal_token()
    base = _cfg("calendar").get("base_url", "https://api-emea.onesourcetax.com")
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            f"{base}/calendar/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                     "Content-Type": "application/json"},
            json=body,
        )
    _check_perm(resp, path)
    resp.raise_for_status()
    return resp.json()


async def _cal_patch(path: str, body: dict) -> Any:
    token = await _get_cal_token()
    base = _cfg("calendar").get("base_url", "https://api-emea.onesourcetax.com")
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.patch(
            f"{base}/calendar/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                     "Content-Type": "application/json"},
            json=body,
        )
    _check_perm(resp, path)
    resp.raise_for_status()
    return resp.json() if resp.text else {"success": True}


async def _cal_delete(path: str) -> Any:
    """DELETE against the Calendar API, using the calendar-scoped tenant + token.

    (added 2026-08-06 — onesource_delete_due_date used to hand-roll its own httpx call and
    resolved the base URL from _cfg() (the default/platform product tenant) while correctly
    using the calendar token. Every other Calendar helper uses _cfg("calendar"). On a tenant
    where the calendar product is mapped to a different region that mismatch would send a
    calendar-scoped token to the wrong regional host.)
    """
    token = await _get_cal_token()
    base = _cfg("calendar").get("base_url", "https://api-emea.onesourcetax.com")
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.delete(
            f"{base}/calendar/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
    _check_perm(resp, path)
    resp.raise_for_status()
    return resp.json() if resp.text else {"success": True}


async def _auth_get(path: str, params: dict | None = None) -> Any:
    """GET against the Authorities Services API (administration base, OCT token)."""
    token = await _get_admin_token()
    cfg = _cfg()
    base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(
            f"{base}/administration/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            params=params or {},
        )
    _check_perm(resp, path)
    resp.raise_for_status()
    return resp.json()


async def _docs_get(path: str, product_id: str, params: dict | None = None) -> Any:
    token = await _get_oct_token()
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(
            f"{_docs_base()}/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                     "X-LoneStar-ProductId": product_id},
            params=params or {},
        )
    _check_perm(resp, path)
    resp.raise_for_status()
    return resp.json()


async def _docs_get_binary(path: str, product_id: str, params: dict | None = None) -> dict:
    """GET binary ODMS content without routing it through JSON decoding."""
    token = await _get_oct_token()
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.get(
            f"{_docs_base()}/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "*/*",
                     "X-LoneStar-ProductId": product_id},
            params=params or {},
        )
    _check_perm(resp, path)
    resp.raise_for_status()
    return {
        "content": resp.content,
        "content_type": resp.headers.get("Content-Type", "application/octet-stream"),
        "content_disposition": resp.headers.get("Content-Disposition", ""),
    }


async def _docs_post(path: str, product_id: str, body: dict, params: dict | None = None) -> Any:
    """POST against ODMS. `params` added 2026-08-06 — the document search endpoint takes
    pageSize/pageNumber/sort as QUERY parameters, and this helper had no way to send them."""
    token = await _get_oct_token()
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            f"{_docs_base()}/{path.lstrip('/')}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                     "Content-Type": "application/json", "X-LoneStar-ProductId": product_id},
            json=body,
            params=params or {},
        )
    _check_perm(resp, path)
    resp.raise_for_status()
    return resp.json()


def _otp_raise_for_status(resp: httpx.Response) -> None:
    """Raise on an OTP error response, keeping the API's own explanation.

    (added 2026-08-06 — the OTP helpers used a bare resp.raise_for_status(), which discards
    the response body and produces only "Client error '400 Bad Request' for url ...". The
    OTP APIs return genuinely useful diagnostics there, e.g. "Required property 'id' not
    found in JSON" or "Data type Units is not valid for import type Categories". Throwing
    those away made every OTP payload bug in this module look like an unexplained 400 —
    which is a large part of why several of them went unnoticed. The Platform helpers
    (_admin_get et al) already surfaced the detail; this brings OTP in line.)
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


class _OtpInstanceMissing(RuntimeError):
    """Raised when no OTP instance has been selected for the active tenant."""


def _otp_instance_id(cfg: dict | None = None, override: str = "") -> str:
    """Resolve the OTP instance id for the active tenant, or fail loudly.

    (fixed 2026-08-06 — this used to be `cfg.get("otp_instance_id", "8533871")`, hardcoded
    in six places. 8533871 is the GFN *demo* instance. Any firm tenant whose config omitted
    otp_instance_id would therefore have had every single OTP call silently redirected at
    the demo instance: it would return a confident, well-formed answer about entirely the
    wrong company's tax provision, with nothing in the response to indicate the substitution.
    There is no safe default here, so an unset instance is now an explicit error.)
    (extended 2026-08-11 to handle BOTH tenant editions explicitly, per Josh Allen: "we also
    need to account for situations where the person is connecting to a tenant and otp is firm
    edition - we need to handle both scenarios."

      * CORPORATE / non-firm tenant (GFN, 6Y9): exactly ONE instance. Its id lives in the
        tenant's `otp_instance_id`. Resolution is unambiguous and needs no prompting.
      * FIRM edition tenant: MANY instances, one per client engagement. A single stored id is
        the WRONG model -- picking one silently would return a different client's provision
        data, the single worst failure mode in this whole product. So for a firm tenant the
        resolution is: explicit `override` (the caller/user chose) -> else a single configured
        instance if that's genuinely all there is -> else RAISE, carrying the configured
        instance list so the caller can ask which one.

    The edition comes from the tenant's `otp_firm_edition` flag (set explicitly in Settings, or
    recorded by a successful Discover). `otp_instances` holds the firm tenant's known
    instances as [{"id":..., "name":...}] -- populated by Discover, or entered by hand, since
    the instance-listing API is not currently subscribed on our applications (see BACKLOG #00).
    """
    cfg = cfg if cfg is not None else _cfg("otp")
    instance_id = str(override or "").strip()
    if instance_id:
        return instance_id

    is_firm = bool(cfg.get("otp_firm_edition"))
    configured = [i for i in (cfg.get("otp_instances") or []) if isinstance(i, dict) and i.get("id")]

    if is_firm:
        # A configured default is not proof that a multi-instance Firm context is the
        # client's intended engagement. Only an explicit, discovery-retained override or
        # a genuinely single configured instance is safe to use automatically.
        if len(configured) == 1:
            return str(configured[0]["id"])
        if len(configured) > 1:
            listed = "; ".join(f"{i.get('name') or '(unnamed)'} = {i['id']}" for i in configured)
            raise _OtpInstanceMissing(
                f"This is a FIRM-edition OTP tenant with {len(configured)} instances configured, "
                f"and each one is a different client. Refusing to pick one automatically — ask "
                f"the user which client to use, then pass instance_id explicitly. "
                f"Available: {listed}"
            )
        raise _OtpInstanceMissing(
            "This tenant is marked as FIRM-edition OTP, but no instances are configured for it. "
            "Each firm instance is a different client, so there is no safe default. Add the "
            "client instances in Settings (Edit tenant -> OTP instances), or pass instance_id "
            "explicitly."
        )

    # Corporate / non-firm: exactly one instance, from tenant config.
    instance_id = str(cfg.get("otp_instance_id", "") or "").strip()
    if not instance_id:
        raise _OtpInstanceMissing(
            "No OTP instance ID is set for this tenant. OTP calls are scoped to a specific "
            "instance and there is no safe default — using the wrong one would return another "
            "company's provision data. Set the OTP instance ID in Settings (Edit tenant). On a "
            "corporate tenant it is a single fixed value; find it in the OTP product URL, or "
            "click Discover if the instance-listing API is available on this tenant."
        )
    return instance_id


async def _otp_get(
    path: str,
    params: dict | None = None,
    base_override: str | None = None,
    instance_id: int | str | None = None,
) -> Any:
    token = await _get_otp_token()
    cfg = _cfg("otp")
    base = base_override or cfg.get("base_url", "https://api-emea.onesourcetax.com")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    headers["x-OneSourceInstanceId"] = _otp_instance_id(cfg, str(instance_id or ""))
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(
            f"{base}/tax-provision/{path.lstrip('/')}",
            headers=headers,
            params=params or {},
        )
    _check_perm(resp, path)
    _otp_raise_for_status(resp)
    return resp.json()


async def _otp_post(
    path: str,
    body: dict | list,
    base_override: str | None = None,
    instance_id: int | str | None = None,
) -> Any:
    token = await _get_otp_token()
    cfg = _cfg("otp")
    base = base_override or cfg.get("base_url", "https://api-emea.onesourcetax.com")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "x-OneSourceInstanceId": _otp_instance_id(cfg, str(instance_id or "")),
    }
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{base}/tax-provision/{path.lstrip('/')}",
            headers=headers,
            json=body,
        )
    _check_perm(resp, path)
    _otp_raise_for_status(resp)
    try:
        return resp.json()
    except Exception:
        return {"success": True, "status": resp.status_code}


async def _otp_put(
    path: str,
    body: dict | list,
    base_override: str | None = None,
    instance_id: int | str | None = None,
) -> Any:
    token = await _get_otp_token()
    cfg = _cfg("otp")
    base = base_override or cfg.get("base_url", "https://api-emea.onesourcetax.com")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "x-OneSourceInstanceId": _otp_instance_id(cfg, str(instance_id or "")),
    }
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.put(
            f"{base}/tax-provision/{path.lstrip('/')}",
            headers=headers,
            json=body,
        )
    _check_perm(resp, path)
    _otp_raise_for_status(resp)
    try:
        return resp.json()
    except Exception:
        return {"success": True, "status": resp.status_code}


async def _otp_delete(
    path: str,
    body: dict | list | None = None,
    base_override: str | None = None,
    instance_id: int | str | None = None,
) -> Any:
    token = await _get_otp_token()
    cfg = _cfg("otp")
    base = base_override or cfg.get("base_url", "https://api-emea.onesourcetax.com")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json",
               "x-OneSourceInstanceId": _otp_instance_id(cfg, str(instance_id or ""))}
    async with httpx.AsyncClient(timeout=20) as client:
        if body is not None:
            headers["Content-Type"] = "application/json"
            resp = await client.request(
                "DELETE",
                f"{base}/tax-provision/{path.lstrip('/')}",
                headers=headers,
                json=body,
            )
        else:
            resp = await client.delete(
                f"{base}/tax-provision/{path.lstrip('/')}",
                headers=headers,
            )
    _check_perm(resp, path)
    _otp_raise_for_status(resp)
    try:
        return resp.json()
    except Exception:
        return {"success": True, "status": resp.status_code}


# ── User Management ───────────────────────────────────────────────────────────

async def onesource_list_users(
    name: str | None = None,
    login: str | None = None,
    email: str | None = None,
    status: int | None = None,
    user_type: int | None = None,
    last_login_from: str | None = None,
    last_login_to: str | None = None,
    is_bot_user: bool | None = None,
    sort_by: str | None = None,
    offset: int = 0,
    limit: int = 100,
) -> dict:
    """
    List ONESOURCE users with pagination.
    API: GET /administration/organizations/v1/users
    Params are the canonical Users v1 query filters. last_login_from/last_login_to map
    to the API's `from`/`to` query fields; the other snake-case names map only where the
    wire contract is camelCase (`user_type` -> `type`, `is_bot_user` -> `isBotUser`,
    `sort_by` -> `sortBy`).
    """
    try:
        if offset < 0 or not 1 <= limit <= 1000:
            return {"error": "offset must be >= 0 and limit must be between 1 and 1000."}
        if status is not None and status not in (0, 1, 2, 3):
            return {"error": "status must be 0 (Disabled), 1 (Active), 2 (Awaiting registration), or 3 (Inactive)."}
        if user_type is not None and user_type not in (0, 1, 2, 3, 4):
            return {"error": "user_type must be an integer from 0 to 4."}
        params: dict = {"offset": offset, "limit": limit}
        optional = {
            "name": name,
            "login": login,
            "email": email,
            "status": status,
            "type": user_type,
            "from": last_login_from,
            "to": last_login_to,
            "isBotUser": is_bot_user,
            "sortBy": sort_by,
        }
        params.update({key: value for key, value in optional.items() if value is not None})
        data = await _admin_get("v1/users", params)
        # API returns {_meta: {totalItems}, items: [...]} not SCIM {totalResults, Resources}
        resources = data.get("items", data.get("Resources", [])) if isinstance(data, dict) else data
        if isinstance(data, dict):
            total = data.get("_meta", {}).get("totalItems")
            if total is None:
                total = data.get("totalResults")
            if total is None:
                total = len(resources)
        else:
            total = len(resources)
        # Format each user
        formatted = []
        for u in (resources if isinstance(resources, list) else []):
            # API format: {id, login, name, email, status (1=active), type, lastLogin}
            status_code = u.get("status", u.get("active", 1))
            status_label = "Active" if status_code in (1, True, "active") else "Inactive"
            utype_code = u.get("type", u.get("userType", ""))
            type_label = {0: "Standard", 1: "Admin", 2: "ReadOnly"}.get(utype_code, str(utype_code))
            emails = u.get("emails") or []
            email = (u.get("email")
                     or next((e.get("value","") for e in emails if e.get("primary")), "")
                     or (emails[0].get("value","") if emails else ""))
            name = u.get("name") or u.get("displayName") or ""
            if isinstance(name, dict):
                name = name.get("formatted", "")
            formatted.append({
                "name":       name,
                "login":      u.get("login", u.get("userName", "")),
                "email":      email,
                "status":     status_label,
                "type":       type_label,
                "id":         u.get("id", u.get("universalId", "")),
                "last_login": u.get("lastLogin", ""),
            })
        return {
            "total":       total,
            "offset":      offset,
            "limit":       limit,
            "has_more":    offset + limit < total,
            "users":       formatted,
            "summary":     f"Showing {len(formatted)} of {total} users from offset {offset}",
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_create_user(display_name: str, email: str, login: str | None = None, password: str | None = None, user_type: int = 0) -> dict:
    """Create a new ONESOURCE user.
    API: POST /administration/organizations/v1/users
    Required: name, login, password, email.
    password policy: min 8 chars, must include 3 of: upper, lower, number, symbol; cannot match login.
    user_type: 0=Regular, 1=DataFlow Classic Provider, 2=Audit Manager 3.0 Provider.
    Returns: {location: '/v1/users/{guid}'} on 201 success.
    """
    try:
        if not password:
            return {"error": "password is required. Policy: min 8 chars, must include 3 of: uppercase, lowercase, number, symbol. Cannot match login."}
        body = {
            "name":     display_name,
            "login":    login or email,
            "email":    email,
            "password": password,
            "type":     user_type,
            "enabled":  True,
            "changePasswordNextLogin": True,
        }
        result = await _admin_post("v1/users", body)
        if isinstance(result, dict) and result.get("location"):
            user_id = result["location"].rstrip("/").split("/")[-1]
            return {"success": True, "user_id": user_id, "location": result["location"], "message": f"User '{display_name}' created successfully. ID: {user_id}"}
        return result
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_user(user_id: str) -> dict:
    """Get details for a specific ONESOURCE user by universalId."""
    try:
        return await _admin_get(f"v1/users/{user_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_update_user(
    user_id: str,
    active: bool | None = None,
    display_name: str | None = None,
    email: str | None = None,
    comments: str | None = None,
    notes: str | None = None,
) -> dict:
    """Update a ONESOURCE user — enable/disable, rename, or change email.
    API: PATCH /administration/organizations/v1/users/{userId}
    Body is UpdateUserRequest, a FLAT object: {name, email, enabled, comments, notes, ...}.

    active     -> `enabled`  (True = Enabled, False = Disabled)
    display_name -> `name`   (full name, e.g. "Test User")

    (fixed 2026-08-06 — this was the worst kind of bug: a silent no-op. The function sent a
    SCIM PatchOp envelope {"schemas":[...],"Operations":[{"op":"replace","path":"active",...}]}
    to an endpoint that is not SCIM. Proved live against the GFN tenant: the API ignores
    unknown top-level properties rather than rejecting them, so PATCHing a REAL user with the
    SCIM body would have returned success while changing absolutely nothing. Evidence —
    against a non-existent user id, {"name":"Test User"} returns 404 "User ... was not found"
    (i.e. the field was recognised and validated) whereas the SCIM body, {"active":false} and
    {"displayName":"x"} ALL return the same 404 with no complaint, which is what "silently
    ignored" looks like. The spec's UpdateUserRequest confirms the field names are `name` and
    `enabled`, with additionalProperties:false. Also note the API rejects names containing an
    underscore with 400 "Invalid name.")
    """
    try:
        body: dict = {}
        if active is not None:
            body["enabled"] = active
        if display_name:
            body["name"] = display_name
        if email:
            body["email"] = email
        if comments is not None:
            body["comments"] = comments
        if notes is not None:
            body["notes"] = notes
        if not body:
            return {"error": "No update fields provided"}
        return await _admin_patch(f"v1/users/{user_id}", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_list_groups(
    name: str | None = None,
    comments: str | None = None,
    sort_by: str | None = None,
    offset: int = 0,
    limit: int = 100,
) -> dict:
    """List ONESOURCE user groups, with pagination.
    API: GET /administration/organizations/v1/groups
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).

    (fixed 2026-08-06: had no pagination at all and reported `total` as merely the number
    of rows it happened to receive, so a tenant with more groups than the default page size
    would report a wrong total AND a truncated list. Verified live: offset/limit take effect
    — offset=2&limit=2 returned the 3rd and 4th groups with _meta.totalItems=4 — and the
    real total now comes from _meta.totalItems rather than len(items).)
    """
    try:
        if offset < 0 or not 1 <= limit <= 1000:
            return {"error": "offset must be >= 0 and limit must be between 1 and 1000."}
        params: dict = {"offset": offset, "limit": limit}
        if name is not None:
            params["name"] = name
        if comments is not None:
            params["comments"] = comments
        if sort_by is not None:
            params["sortBy"] = sort_by
        data = await _admin_get("v1/groups", params)
        return _paged(data, offset, limit, "groups")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_create_group(name: str, description: str = "") -> dict:
    """Create a new ONESOURCE user group.
    API: POST /administration/organizations/v1/groups — body is GroupRequest {name, comments}.
    description is sent as the API's `comments` field.

    (fixed 2026-08-06: sent {"name","description"}. The spec's GroupRequest is
    {name, comments} with additionalProperties:false, and GET /v1/groups confirms live
    that groups carry a `comments` field and no `description` field — so the description
    text was being silently dropped and every group was created with empty comments.
    onesource_update_group already used `comments`, so the two were inconsistent.)
    """
    try:
        body: dict = {"name": name}
        if description:
            body["comments"] = description
        return await _admin_post("v1/groups", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_assign_user_to_group(user_id: str, group_id: str) -> dict:
    """Add a user to a group.
    API: PATCH /administration/access-control/v1/groups/{group_id}/users
    Body: array of MapUserOperation: [{op: "add", userId: "..."}]
    Returns 204 on success.
    """
    try:
        return await _acl_patch(
            f"groups/{group_id}/users",
            [{"op": "add", "userId": user_id}],
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_remove_user_from_group(user_id: str, group_id: str) -> dict:
    """Remove a user from a group.
    API: PATCH /administration/access-control/v1/groups/{group_id}/users
    Body: [{op: "remove", userId: "..."}]
    """
    try:
        return await _acl_patch(
            f"groups/{group_id}/users",
            [{"op": "remove", "userId": user_id}],
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_update_group_permissions(group_id: str, add_paths: list[str] | None = None, remove_paths: list[str] | None = None) -> dict:
    """Assign or remove permissions for a group.
    API: PATCH /administration/access-control/v1/groups/{group_id}/permissions
    Body: array of PatchPermissionOperation: [{op: "add"|"remove", path: "/ProductSsoId/Container/Permission/ClientId"}]
    Path format: /{ProductSsoId}/{ContainerIdentifier}/{PermissionIdentifier}/{ClientId}
    e.g. /CorporateTax/AccessPermissions/AuthorizedInCorporateTax/123
    Max 100 operations per request.
    """
    try:
        ops = []
        for p in (add_paths or []):
            ops.append({"op": "add", "path": p})
        for p in (remove_paths or []):
            ops.append({"op": "remove", "path": p})
        if not ops:
            return {"error": "No operations specified — provide add_paths or remove_paths"}
        return await _acl_patch(f"groups/{group_id}/permissions", ops)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_group_users(group_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get users assigned to a group, with pagination.
    API: GET /administration/access-control/v1/groups/{group_id}/assigned-users
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).

    (fixed 2026-08-06: sent no offset/limit at all, so the API's default page size applied
    and any group with more than 100 members was silently truncated with no indication that
    more existed. Verified live: this endpoint honours offset/limit and returns
    _meta.totalItems — GET .../assigned-users?offset=0&limit=2 returned 2 items with
    _meta.totalItems=3 and a _links.next pointer.)
    """
    try:
        data = await _acl_get(f"groups/{group_id}/assigned-users", {"offset": offset, "limit": limit})
        return _paged(data, offset, limit, "users", {"group_id": group_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_assign_client_to_group(client_id: str, group_id: str) -> dict:
    """Assign a client to a group.
    API: PATCH /administration/access-control/v1/groups/{group_id}/clients
    Body: array of MapClientOperation: [{op: "add", clientId: "..."}]

    (fixed 2026-08-06: sent an object {"add":[id],"remove":[]}, which the API cannot even
    deserialise. Confirmed live — that body returns 400 'Cannot deserialize the current JSON
    object ... into type IList<MapClientOperation> because the type requires a JSON array'.
    The array form [{"op":"add","clientId":...}] gets past body validation and reaches the
    group-id check. So every call to this function failed, 100% of the time.)
    """
    try:
        return await _acl_patch(
            f"groups/{group_id}/clients",
            [{"op": "add", "clientId": client_id}],
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_user_permissions(
    user_id: str,
    product_id: str | None = None,
    client_id: str | None = None,
    offset: int = 0,
    limit: int = 100,
) -> dict:
    """Get permissions for a user, optionally filtered by product and/or client.
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).

    (fixed 2026-08-06: sent no offset/limit, so a user with many permissions was silently
    truncated to the API's default page. Now returns total_items/has_more so you can tell
    whether you are looking at the whole permission set.)
    """
    try:
        params: dict = {"offset": offset, "limit": limit}
        if product_id:
            params["productId"] = product_id
        if client_id:
            params["clientId"] = client_id
        data = await _acl_get(f"users/{user_id}/permissions", params)
        return _paged(data, offset, limit, "permissions", {"user_id": user_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_list_products(offset: int = 0, limit: int = 100) -> dict:
    """List all ONESOURCE products available on this tenant.
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).

    (fixed 2026-08-06: sent no offset/limit. Verified live on GFN — the tenant has 46
    products, so the default page happened to cover them all here, but a larger tenant
    would have been silently truncated with no signal. Now returns total_items/has_more.)
    """
    try:
        data = await _acl_get("products", {"offset": offset, "limit": limit})
        return _paged(data, offset, limit, "products")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_group(group_id: str) -> dict:
    """Get details for a specific ONESOURCE group by ID."""
    try:
        return await _admin_get(f"v1/groups/{group_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_update_group(group_id: str, name: str | None = None, description: str | None = None) -> dict:
    """Update a ONESOURCE group name or description."""
    try:
        body: dict = {}
        if name is not None:
            body["name"] = name
        if description is not None:
            body["comments"] = description
        if not body:
            return {"error": "No update fields provided"}
        return await _admin_patch(f"v1/groups/{group_id}", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_delete_group(group_id: str) -> dict:
    """Permanently delete a ONESOURCE group. REQUIRES confirmation."""
    try:
        return await _admin_delete(f"v1/groups/{group_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_delete_client(client_id: str) -> dict:
    """Permanently delete a ONESOURCE client. REQUIRES confirmation."""
    try:
        return await _admin_delete(f"v1/clients/{client_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_client_mappings(client_id: str) -> dict:
    """Get product mapping configuration for a ONESOURCE client."""
    try:
        return await _admin_get(f"v1/clients/{client_id}/client-mappings")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_list_locations() -> dict:
    """List all locations configured in the ONESOURCE customer account."""
    try:
        data = await _admin_get("v1/locations")
        items = data.get("items", data) if isinstance(data, dict) else data
        return {"locations": items}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Access Control API ────────────────────────────────────────────────────────

# All eight assigned/unassigned lookups below were fixed on 2026-08-06. Every one of them
# called _acl_get() with no offset/limit, so the API applied its own default page size and
# the tool returned a truncated list that looked complete — the most dangerous failure mode
# here, because "who has access to this client?" answered from page 1 of N is confidently
# wrong. Verified live against the GFN tenant: these endpoints honour offset/limit (1-1000;
# limit=5000 is rejected with "Invalid limit. limit needs to be between 1-1000 inclusive")
# and return _meta.totalItems plus a _links.next pointer, so total_items/has_more are real
# values from the API rather than inferred.

async def onesource_get_client_assigned_groups(client_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get groups currently assigned to a ONESOURCE client, with pagination.
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).
    (fixed 2026-08-06: no pagination — silently truncated. See note above.)
    """
    try:
        data = await _acl_get(f"clients/{client_id}/assigned-groups", {"offset": offset, "limit": limit})
        return _paged(data, offset, limit, "assigned_groups", {"client_id": client_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_client_unassigned_groups(client_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get groups not yet assigned to a ONESOURCE client, with pagination.
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).
    (fixed 2026-08-06: no pagination — silently truncated. See note above.)
    """
    try:
        data = await _acl_get(f"clients/{client_id}/unassigned-groups", {"offset": offset, "limit": limit})
        return _paged(data, offset, limit, "unassigned_groups", {"client_id": client_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_client_assigned_users(client_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get users currently assigned to a ONESOURCE client, with pagination.
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).
    (fixed 2026-08-06: no pagination — silently truncated. See note above.)
    """
    try:
        data = await _acl_get(f"clients/{client_id}/assigned-users", {"offset": offset, "limit": limit})
        return _paged(data, offset, limit, "assigned_users", {"client_id": client_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_client_unassigned_users(client_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get users not yet assigned to a ONESOURCE client, with pagination.
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).
    (fixed 2026-08-06: no pagination — silently truncated. See note above.)
    """
    try:
        data = await _acl_get(f"clients/{client_id}/unassigned-users", {"offset": offset, "limit": limit})
        return _paged(data, offset, limit, "unassigned_users", {"client_id": client_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_group_assigned_clients(group_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get clients currently assigned to a ONESOURCE group, with pagination.
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).
    (fixed 2026-08-06: no pagination — silently truncated. See note above.)
    NOTE: on a tenant without Client Manager enabled this endpoint returns
    400 "Failed to return clients under an organization." — that is a tenant
    entitlement issue, not a bad request.
    """
    try:
        data = await _acl_get(f"groups/{group_id}/assigned-clients", {"offset": offset, "limit": limit})
        return _paged(data, offset, limit, "assigned_clients", {"group_id": group_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_group_unassigned_clients(group_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get clients not yet assigned to a ONESOURCE group, with pagination.
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).
    (fixed 2026-08-06: no pagination — silently truncated. See note above.)
    NOTE: on a tenant without Client Manager enabled this endpoint returns
    400 "Failed to return clients under an organization."
    """
    try:
        data = await _acl_get(f"groups/{group_id}/unassigned-clients", {"offset": offset, "limit": limit})
        return _paged(data, offset, limit, "unassigned_clients", {"group_id": group_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_group_assigned_users(group_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get users currently assigned to a ONESOURCE group, with pagination.
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).
    (fixed 2026-08-06: no pagination — silently truncated. See note above.)
    """
    try:
        data = await _acl_get(f"groups/{group_id}/assigned-users", {"offset": offset, "limit": limit})
        return _paged(data, offset, limit, "assigned_users", {"group_id": group_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_group_unassigned_users(group_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get users not yet assigned to a ONESOURCE group, with pagination.
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).
    (fixed 2026-08-06: no pagination — silently truncated. Verified live: this group had
    76 unassigned users; with limit=2 the API correctly returned 2 items and
    _meta.totalItems=76, proving the parameters take effect.)
    """
    try:
        data = await _acl_get(f"groups/{group_id}/unassigned-users", {"offset": offset, "limit": limit})
        return _paged(data, offset, limit, "unassigned_users", {"group_id": group_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_group_permissions(group_id: str, product_id: str, client_id: int = 0,
                                           offset: int = 0, limit: int = 100) -> dict:
    """Get permissions assigned to a group for a given product and client, with pagination.
    API: GET /administration/access-control/v1/groups/{group_id}/permissions
    product_id: required — the product SSO ID (e.g. 'CorporateTax', 'LS2TestingStatutoryReporting')
    client_id: optional, defaults to 0 (all clients)
    offset: 0-based index of the first item to return (default 0)
    limit: items per page, 1-1000 (default 100)

    Response includes total_items and has_more so you know whether to call again with a higher
    offset to see the rest.
    (fixed 2026-08-06 — this function never sent offset/limit to the API at all, so every call
    silently returned only the first 100 entries regardless of what was asked for; a 485-entry
    group would always show page 1 with no way to reach entries 101-485. Also removed a verbatim
    duplicate of this function earlier in the file, which had the same bug.)
    """
    try:
        params: dict = {"productId": product_id, "clientId": client_id, "offset": offset, "limit": limit}
        data = await _acl_get(f"groups/{group_id}/permissions", params)
        items = data.get("items", data) if isinstance(data, dict) else data
        total = data.get("_meta", {}).get("totalItems", len(items) if isinstance(items, list) else None) if isinstance(data, dict) else None
        has_more = isinstance(total, int) and (offset + limit) < total
        return {
            "group_id": group_id, "product_id": product_id, "client_id": client_id,
            "offset": offset, "limit": limit, "total_items": total, "has_more": has_more,
            "permissions": items,
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# (removed 2026-08-06: two duplicate definitions used to sit here — a second
# `onesource_update_group_permissions(group_id, operations)` and a second
# `onesource_remove_user_from_group`. Because they were defined LATER in the module they
# shadowed the correct earlier definitions, and both of the shadowing versions were the
# broken ones, so the working code was dead and the broken code was live.
#
# `onesource_update_group_permissions` — the shadowing version sent
# [{op, permissionId, clientId}]. Confirmed live: that body returns 400 "Operation type or
# path can not be empty or null", because the API's PatchPermissionOperation has no
# permissionId/clientId fields at all. The surviving definition (above, using
# add_paths/remove_paths -> [{op, path}]) gets past body validation to the group-id check.
#
# `onesource_remove_user_from_group` — the shadowing version sent [{op, value}]. Confirmed
# live: that returns 400 "Invalida user id(s)." because userId deserialises to null, whereas
# [{op, userId}] reaches the group-id check. The surviving definition (above) uses userId.
#
# Both shadowing definitions have been deleted; the correct earlier ones are now live.)


async def onesource_remove_client_from_group(client_id: str, group_id: str) -> dict:
    """Remove a client from a ONESOURCE group. REQUIRES confirmation.
    API: PATCH /administration/access-control/v1/groups/{group_id}/clients
    Body: array of MapClientOperation: [{op: "remove", clientId: "..."}]

    (fixed 2026-08-06: sent [{op, value}]. Confirmed live — that body returns
    400 "Invalid client id(s)." because clientId deserialises to null, whereas
    [{op:"remove", clientId:...}] gets past body validation to the group-id check.)
    """
    try:
        body = [{"op": "remove", "clientId": client_id}]
        return await _acl_patch(f"groups/{group_id}/clients", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Client Management ─────────────────────────────────────────────────────────

def _require_client_manager(tenant: dict | None = None) -> dict | None:
    import tenant_config as _tc
    cfg = tenant if tenant is not None else _tc.get_onesource()
    if not cfg.get("client_manager_enabled", False):
        label = cfg.get("label", "active")
        return {
            "error": "client_manager_not_enabled",
            "message": (
                f"This action requires Client Manager to be enabled on the {label} tenant. "
                "Contact your ONESOURCE administrator or TR account team to enable it."
            ),
        }
    return None


async def onesource_list_clients(
    name: str | None = None,
    number: str | None = None,
    status: int | None = None,
    sort_by: str | None = None,
    offset: int = 0,
    limit: int = 100,
) -> dict:
    """List ONESOURCE clients (requires client_manager_enabled on tenant).
    offset: 0-based index of the first item (default 0). limit: 1-1000 (default 100).
    status: canonical Client Manager status code (0=Inactive, 1=Active).

    (fixed 2026-08-06 and refined against the canonical query contract in this batch:
     1. offset/limit were hardcoded to 0/100 and not exposed, so there was no way to reach
        client 101 onwards and no signal that more existed. Now parameterised and reporting
        total_items/has_more.
     2. `status` was passed straight through as a raw string. Confirmed live: status='active'
        returns 400 {"errors":{"status":["The value 'active' is not valid."]}} while
        status=1 gets past validation. The public tool now accepts only canonical 0/1 values.)
    """
    return await _list_clients_for_tenant(
        None,
        name=name,
        number=number,
        status=status,
        sort_by=sort_by,
        offset=offset,
        limit=limit,
    )


async def _list_clients_for_tenant(
    tenant: dict | None,
    *,
    name: str | None = None,
    number: str | None = None,
    status: int | None = None,
    sort_by: str | None = None,
    offset: int = 0,
    limit: int = 100,
) -> dict:
    """List clients against an explicit resolved tenant for product preflight."""
    err = _require_client_manager() if tenant is None else _require_client_manager(tenant)
    if err:
        return err
    try:
        if offset < 0 or not 1 <= limit <= 1000:
            return {"error": "offset must be >= 0 and limit must be between 1 and 1000."}
        if status is not None and status not in (0, 1):
            return {"error": "status must be 0 (Inactive) or 1 (Active)."}
        params: dict = {"offset": offset, "limit": limit}
        if name is not None:
            params["name"] = name
        if number is not None:
            params["number"] = number
        if status is not None:
            params["status"] = status
        if sort_by is not None:
            params["sortBy"] = sort_by
        if tenant is None:
            data = await _admin_get("v1/clients", params)
        else:
            data = await _admin_get("v1/clients", params, tenant=tenant)
        return _paged(data, offset, limit, "clients")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_create_client(
    name: str,
    number: str,
    active: bool = True,
    custom_values: dict | None = None,
) -> dict:
    """Create a new ONESOURCE client (requires client_manager_enabled).
    API: POST /administration/organizations/v1/clients — body is ClientRequest
    {name, number, active, customValues}.
    custom_values: dict of up to 10 values. Keys may be the slot numbers "1".."10", or any
    labels — in which case they are assigned to slots 1..10 in the order given.

    (fixed 2026-08-06: flattened custom values to customValue1..customValue10 at the top
    level of the body. The spec's ClientRequest has a single nested `customValues` object
    of type CustomValue, whose properties are literally named "1".."10", and both schemas
    are additionalProperties:false — so the flat keys were not a recognised part of the
    request and the custom values were being dropped.
    NOTE: could not be confirmed end-to-end on the GFN tenant, which has
    client_manager_enabled=false; POST /v1/clients there fails at name validation before
    the custom-value shape is ever evaluated. The nested shape is spec-derived.)
    """
    err = _require_client_manager()
    if err:
        return err
    try:
        body: dict = {"name": name, "number": number, "active": active}
        if custom_values:
            slots: dict = {}
            explicit = {str(k) for k in custom_values} <= {str(i) for i in range(1, 11)}
            for i, (k, v) in enumerate(custom_values.items(), start=1):
                slot = str(k) if explicit else str(i)
                if int(slot) > 10:
                    break
                slots[slot] = str(v)
            if slots:
                body["customValues"] = slots
        return await _admin_post("v1/clients", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_client(client_id: str) -> dict:
    """Get details for a specific ONESOURCE client."""
    try:
        return await _admin_get(f"v1/clients/{client_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_update_client(
    client_id: str,
    name: str | None = None,
    number: str | None = None,
    active: bool | None = None,
) -> dict:
    """Update a ONESOURCE client."""
    try:
        body: dict = {}
        if name is not None:
            body["name"] = name
        if number is not None:
            body["number"] = number
        if active is not None:
            body["active"] = active
        if not body:
            return {"error": "No update fields provided"}
        return await _admin_patch(f"v1/clients/{client_id}", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Calendar / Due Dates ──────────────────────────────────────────────────────

async def onesource_get_due_dates(
    client_id: str | None = None,
    entity: str | None = None,
    status: str | None = None,
    tax_type: str | None = None,
    due_date_from: str | None = None,
    due_date_to: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    """Get ONESOURCE Calendar due dates with rich filtering.

    status: exact status name e.g. 'Open', 'Completed', 'Submitted/Paid'
    due_date_from / due_date_to: YYYY-MM-DD
    offset: 0-based index of the first item (default 0) — use with limit to page through.
    Returns items with id, dueDate, entity {name}, obligation {name}, status {name}, year, taxType.

    (fixed 2026-08-06: exposed `Limit` but had no `Offset`, so there was no way to see past
    the first page and `total` was reported as the number of rows returned rather than the
    real match count. Verified live on the GFN tenant: Limit=2&Offset=2 returns a different
    pair of due dates than Limit=2, and _meta.totalItems reports 767 matches — so the old
    code was reporting "50 due dates" for a 767-row result set.)
    """
    try:
        params: dict = {"Limit": limit, "Offset": offset, "OrderBy": "dueDate", "SortOrder": "asc"}
        if client_id:    params["Client"] = client_id
        if entity:       params["Entity"] = entity
        # status can be "Open" or "Complete" (State param) or a UUID (Status param)
        if status:
            if status.lower() in ("open", "complete"):
                params["State"] = status.capitalize()  # must be "Open" or "Complete"
            else:
                params["Status"] = status  # UUID of a specific status
        if tax_type:     params["TaxType"] = tax_type
        if due_date_from: params["DueDateGte"] = due_date_from
        if due_date_to:   params["DueDateLte"] = due_date_to
        data = await _cal_get("due-dates/v1", params)
        raw = data.get("items", data) if isinstance(data, dict) else data
        if not isinstance(raw, list):
            return {"total": 0, "due_dates": [], "raw": data}
        # Flatten to useful summary — include id so Josh can reference specific items
        items = []
        for d in raw:
            items.append({
                "id": d.get("id", ""),
                "dueDate": d.get("dueDate", ""),
                "year": d.get("year", ""),
                "entity": d.get("entity", {}).get("name", "") if isinstance(d.get("entity"), dict) else d.get("entity", ""),
                "obligation": d.get("obligation", {}).get("name", "") if isinstance(d.get("obligation"), dict) else d.get("obligation", ""),
                "taxType": d.get("taxType", {}).get("name", "") if isinstance(d.get("taxType"), dict) else d.get("taxType", ""),
                "status": d.get("status", {}).get("name", "") if isinstance(d.get("status"), dict) else d.get("status", ""),
                "isComplete": (
                    d.get("status", {}).get("isCompleteState", False) if isinstance(d.get("status"), dict)
                    else d.get("state", {}).get("isCompleteState", False) if isinstance(d.get("state"), dict)
                    else d.get("status", "").lower() in ("completed", "submitted", "submitted/paid", "filed", "closed")
                ),
                "assignedTo": d.get("assignedToUser", {}).get("name", "") if isinstance(d.get("assignedToUser"), dict) else "",
                "jurisdiction": d.get("jurisdiction", {}).get("name", "") if isinstance(d.get("jurisdiction"), dict) else "",
            })
        total = data.get("_meta", {}).get("totalItems", len(items)) if isinstance(data, dict) else len(items)
        has_more = isinstance(total, int) and (offset + limit) < total
        out = {
            "total": total, "returned": len(items), "offset": offset, "limit": limit,
            "has_more": has_more, "due_dates": items,
        }
        if has_more:
            out["next_offset"] = offset + limit
            out["note"] = (f"Showing {len(items)} of {total} matching due dates. "
                           f"Call again with offset={offset + limit} for the next page.")
        return out
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_create_due_date(
    obligation_id: str,
    year: int,
    entity: str,
    year_type: str = "end",
    client: str | None = None,
    assigned_to_user: str | None = None,
) -> dict:
    """Create a scheduled due date from an obligation template.

    year_type: "end" (default) or "start" — whether `year` refers to the tax year's
    END or START. REQUIRED by the API.

    (fixed 2026-08-06: year_type was never sent, so EVERY call to this function failed
    with 400 {"YearType": ["The YearType field is required."]} — confirmed live against
    the GFN tenant. Defaulting to "end" because UK CT obligations are conventionally
    keyed on the accounting period end date.)
    """
    try:
        yt = (year_type or "end").strip().lower()
        if yt not in ("start", "end"):
            return {"error": f"year_type must be 'start' or 'end' (got '{year_type}')."}
        body: dict = {"obligationId": obligation_id, "year": year, "entity": entity, "yearType": yt}
        if client:
            body["client"] = client
        if assigned_to_user:
            body["assignedToUser"] = assigned_to_user
        return await _cal_post("due-dates/v1", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_create_custom_due_date(
    obligation_name: str,
    year: int,
    entity: str,
    due_date: str,
    tax_type: str | list,
    jurisdiction_code: str = "GB",
    obligation_description: str = "",
) -> dict:
    """Create a custom due date (not from an obligation template).

    tax_type: accepts a single string or a list — always sent to the API as an array.
    obligation_description: REQUIRED by the API; defaults to obligation_name if omitted.

    (fixed 2026-08-06: two confirmed-live 400s — taxType was sent as a scalar string
    ("Error converting value ... to List[String]") and obligationDescription was never
    sent at all ("The ObligationDescription field is required."). Every call to this
    function failed. jurisdictionCode is also genuinely required — keep the default.)
    """
    try:
        tt = tax_type if isinstance(tax_type, list) else [tax_type]
        body = {
            "obligationName": obligation_name,
            "obligationDescription": obligation_description or obligation_name,
            "year": year,
            "entity": entity,
            "dueDate": due_date,
            "taxType": tt,
            "jurisdictionCode": jurisdiction_code,
        }
        return await _cal_post("due-dates/v1/custom", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_update_due_date(
    due_date_id: str,
    status: str | None = None,
    due_date: str | None = None,
    comments: str | None = None,
    assigned_to_user: str | None = None,
) -> dict:
    """Update a due date status, date, or assignment.
    status: can be a status name (e.g. 'Submitted/Paid') OR a UUID. If a name is given,
    the function automatically looks up the correct status UUID from the Calendar API.
    Body fields use PascalCase per spec: Status, DueDate, Comments, AssignedToUser."""
    try:
        body: dict = {}
        if status:
            # Resolve status name -> UUID if not already a UUID
            import re as _re
            if not _re.match(r'^[0-9a-f]{8}-[0-9a-f]{4}-', status, _re.IGNORECASE):
                # It's a name — look up the ID
                statuses_data = await _cal_get("due-date-statuses/v1")
                statuses = statuses_data if isinstance(statuses_data, list) else statuses_data.get("items", statuses_data.get("dueDateStatuses", []))
                # Read name/id defensively: the live Calendar API returns lowercase
                # {id, name}, but the published StatusData schema documents {StatusId, Name}.
                # (hardened 2026-08-06: the audit flagged this as a KeyError surfacing as
                # {"error": "'id'"}. Verified live against the GFN tenant that it is NOT a
                # bug today — GET /calendar/due-date-statuses/v1 really does return
                # {"id": "2f1a4fcf-...", "name": "Open", ...}. Kept the lookup working and
                # made it tolerate the documented PascalCase spelling too, so a future
                # server-side change to match the spec cannot silently break status updates.)
                def _sname(s: dict) -> str:
                    return str(s.get("name") or s.get("Name") or "")

                def _sid(s: dict):
                    return s.get("id") or s.get("StatusId") or s.get("statusId")

                matched = next((s for s in statuses if _sname(s).lower() == status.lower()), None)
                if not matched:
                    # Try partial match
                    matched = next((s for s in statuses if status.lower() in _sname(s).lower()), None)
                available = [_sname(s) for s in statuses]
                if not matched:
                    return {"error": f"Status '{status}' not found. Available: {available}"}
                resolved = _sid(matched)
                if not resolved:
                    return {"error": f"Status '{_sname(matched)}' matched but the API returned no id "
                                     f"for it (keys: {sorted(matched)}). Available: {available}"}
                body["Status"] = resolved
            else:
                body["Status"] = status
        if due_date:
            body["DueDate"] = due_date
        if comments:
            body["Comments"] = comments
        if assigned_to_user:
            body["AssignedToUser"] = assigned_to_user
        if not body:
            return {"error": "No update fields provided"}
        return await _cal_patch(f"due-dates/v1/{due_date_id}", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_due_date_statuses() -> dict:
    """Get all available due date statuses from the Calendar API."""
    try:
        return await _cal_get("due-date-statuses/v1")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_due_date(due_date_id: str) -> dict:
    """Get a single Calendar due date by ID."""
    try:
        return await _cal_get(f"due-dates/v1/{due_date_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_due_date_filter_values(field_id: str) -> dict:
    """Get distinct filter values for a specific Calendar due date field (e.g. Entity, TaxType)."""
    try:
        return await _cal_get("due-dates/v1/filters", {"fieldId": field_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_calendar_fields(show_system_fields: bool = False) -> dict:
    """Get all custom and optionally system fields available in the Calendar module."""
    try:
        return await _cal_get("fields/v1", {"showSystemFields": str(show_system_fields).lower()})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_delete_due_date(due_date_id: str) -> dict:
    """Delete a Calendar due date by ID. REQUIRES confirmation.

    (fixed 2026-08-06: this was the only Calendar function that hand-rolled its own HTTP
    call, and it resolved the base URL from _cfg() — the default/platform product tenant —
    while using the calendar-scoped token. Every sibling uses _cfg("calendar"). Now routed
    through the shared _cal_delete helper so tenant resolution, permission handling and
    error handling match the rest of the Calendar family. On the GFN tenant both product
    entries resolve to the same host, so this was a latent multi-tenant bug rather than a
    live failure.)
    """
    try:
        return await _cal_delete(f"due-dates/v1/{due_date_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Authorities Services ──────────────────────────────────────────────────────

async def onesource_list_authorities(
    jurisdiction_type: str | None = None,
    domain_type: str | None = None,
    name: str | None = None,
    offset: int = 0,
    limit: int = 100,
) -> dict:
    """List ONESOURCE authorities (v2 endpoint), optionally filtered by jurisdiction type, domain type, or name."""
    try:
        params: dict = {"offset": offset, "limit": limit}
        filters = []
        if jurisdiction_type:
            filters.append(f"jurisdiction_type eq '{jurisdiction_type}'")
        if domain_type:
            filters.append(f"domain_type eq '{domain_type}'")
        if name:
            filters.append(f"name co '{name}'")
        if filters:
            params["filter"] = " and ".join(filters)
        data = await _auth_get("v2/authorities", params)
        items = data.get("items", data) if isinstance(data, dict) else data
        return {"total": data.get("_meta", {}).get("count", len(items) if isinstance(items, list) else 0), "authorities": items}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_list_obligations(
    jurisdiction_code: str | None = None,
    tax_type: str | None = None,
    deliverable_type: str | None = None,
    search: str | None = None,
    limit: int = 200,
    offset: int = 0,
) -> dict:
    """List obligations from the ONESOURCE Calendar Global Content Library.
    Returns id, name, description, jurisdiction, taxType, deliverableType.
    Use to let the user pick an obligation before creating a due date.
    """
    try:
        params: dict = {"limit": limit, "offset": offset}
        if jurisdiction_code:
            params["jurisdictionCode"] = jurisdiction_code
        if tax_type:
            params["taxType"] = tax_type
        if deliverable_type:
            params["deliverableType"] = deliverable_type
        if search:
            params["name"] = search
        data = await _cal_get("obligations/v1", params)
        items = data.get("items", []) if isinstance(data, dict) else []
        total = data.get("_meta", {}).get("totalItems", len(items)) if isinstance(data, dict) else len(items)
        obligations = []
        for o in items:
            jur = o.get("jurisdiction") or {}
            obligations.append({
                "id":          o.get("id"),
                "name":        o.get("name", ""),
                "description": o.get("description", ""),
                "jurisdiction": jur.get("name", "") if isinstance(jur, dict) else str(jur),
                "taxType":     o.get("taxType", ""),
                "deliverableType": o.get("deliverableType", ""),
            })
        return {"total": total, "obligations": obligations}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Documents (ODMS) ──────────────────────────────────────────────────────────

def _document_product_context_required() -> dict:
    return {
        "error": "document_product_context_required",
        "required_header": "X-LoneStar-ProductId",
        "message": (
            "ONESOURCE Document Management requires the exact tenant product ID for the selected "
            "business target. No authoritative resolver is currently proven, so derive it from "
            "tenant/product configuration and keep it internal; do not guess, hard-code it, or ask "
            "the user to supply an opaque product ID."
        ),
    }


async def onesource_search_documents(
    product_id: str | None = None,
    filters: dict | None = None,
    page_size: int = 20,
    page: int = 1,
    sort: str = "",
) -> dict:
    """Search ONESOURCE Documents for a product.
    API: POST /odms/odms-documents/v1/document/search
    pageSize / pageNumber / sort are QUERY parameters; the BODY is
    DocumentSearchRequestDto = {"filter": {"customFields": [...], "systemFields": [...]}}.
    filters: pass {"customFields": [{"dfEntityId": "UK001"}], "systemFields": [{"createdBy": "..."}]}
    — use onesource_get_document_filters() to discover the available field names.
    sort: "asc:fieldName" or "dsc:fieldName".

    (fixed 2026-08-06: put pageSize/pageNumber in the request body, where the API does not
    look for them, and merged the caller's filters into the top level of the body instead of
    nesting them under `filter`. DocumentSearchRequestDto is additionalProperties:false with
    exactly one property, `filter`, so the old body was wrong in both halves — paging was
    ignored and the filter never applied, meaning searches silently returned an unfiltered
    default page. _docs_post gained a `params` argument to carry the query parameters.
    NOTE: not confirmed end-to-end — the ODMS API product is not subscribed on the GFN
    tenant, so every call to this endpoint returns 401 "Invalid API call as no apiproduct
    match found" before any request validation happens. The shape here is spec-derived.)
    """
    if not product_id:
        return _document_product_context_required()
    try:
        params: dict = {"pageSize": page_size, "pageNumber": page}
        if sort:
            params["sort"] = sort
        filt = dict(filters or {})
        # Tolerate a caller who already nested it under "filter".
        if "filter" in filt and len(filt) == 1:
            filt = filt["filter"] or {}
        body: dict = {"filter": {
            "customFields": filt.get("customFields", []),
            "systemFields": filt.get("systemFields", []),
        }}
        return await _docs_post("odms-documents/v1/document/search", product_id, body, params)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_document(document_id: str, product_id: str | None = None) -> dict:
    """Get metadata after document search has selected a recognizable document."""
    if not product_id:
        return _document_product_context_required()
    try:
        return await _docs_get(f"odms-documents/v1/document/{document_id}", product_id)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_upload_document_to_calendar(
    file_path: str,
    document_date: str,
    description: str,
    due_date_id: str,
) -> dict:
    """Upload a document and link it to a Calendar due date."""
    try:
        token = await _get_oct_token()
        import os
        with open(file_path, "rb") as f:
            file_bytes = f.read()
        filename = os.path.basename(file_path)
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{_docs_base()}/add-documents/v1/calendar",
                headers={"Authorization": f"Bearer {token}"},
                files={"File": (filename, file_bytes)},
                data={
                    "DocumentDate": document_date,
                    "DocumentDescription": description,
                    "CalendarDuedateId": due_date_id,
                },
            )
        _check_perm(resp, "add-documents/v1/calendar")
        resp.raise_for_status()
        return resp.json() if resp.text else {"success": True, "filename": filename}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_upload_document_to_workflow(
    file_path: str,
    document_date: str,
    description: str,
    workflow_id: str,
) -> dict:
    """Upload a document and link it to a Workflow item."""
    try:
        token = await _get_oct_token()
        import os
        with open(file_path, "rb") as f:
            file_bytes = f.read()
        filename = os.path.basename(file_path)
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{_docs_base()}/add-documents/v1/workflow",
                headers={"Authorization": f"Bearer {token}"},
                files={"File": (filename, file_bytes)},
                data={
                    "DocumentDate": document_date,
                    "DocumentDescription": description,
                    "WorkflowId": workflow_id,
                },
            )
        _check_perm(resp, "add-documents/v1/workflow")
        resp.raise_for_status()
        return resp.json() if resp.text else {"success": True, "filename": filename}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_upload_document_to_dataflow(
    file_path: str,
    document_date: str,
    description: str,
    dataflow_request_id: str,
) -> dict:
    """Upload a document to a request selected through DataFlow request discovery."""
    try:
        token = await _get_oct_token()
        import os
        with open(file_path, "rb") as f:
            file_bytes = f.read()
        filename = os.path.basename(file_path)
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{_docs_base()}/add-documents/v1/dataflow",
                headers={"Authorization": f"Bearer {token}"},
                files={"File": (filename, file_bytes)},
                data={
                    "DocumentDate": document_date,
                    "DocumentDescription": description,
                    "DataflowRequestId": dataflow_request_id,
                },
            )
        _check_perm(resp, "add-documents/v1/dataflow")
        resp.raise_for_status()
        return resp.json() if resp.text else {"success": True, "filename": filename}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_download_document(document_id: str, product_id: str | None = None) -> dict:
    """Download ODMS binary content as base64 rather than attempting JSON decoding."""
    if not product_id:
        return _document_product_context_required()
    try:
        result = await _docs_get_binary(
            f"odms-documents/v1/document/{document_id}/file", product_id
        )
        filename = ""
        for part in result.get("content_disposition", "").split(";"):
            if part.strip().lower().startswith("filename="):
                filename = part.split("=", 1)[1].strip().strip('"')
                break
        content = result["content"]
        return {
            "document_id": document_id,
            "filename": filename,
            "content_type": result.get("content_type", "application/octet-stream"),
            "content_length": len(content),
            "encoding": "base64",
            "content_base64": base64.b64encode(content).decode("ascii"),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_document_filters(product_id: str | None = None) -> dict:
    """Get available filter fields for document search on a product."""
    if not product_id:
        return _document_product_context_required()
    try:
        return await _docs_get("odms-documents/v1/document/search/filters", product_id)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── OTP (Tax Provision) ───────────────────────────────────────────────────────

async def otp_list_instances() -> dict:
    """List OTP instances available to the current credentials — works whether or not the
    tenant has accounting-firm edition enabled.

    (RESOLVED 2026-08-11 after four wrong attempts. The correct endpoint is
    `GET {base}/tax-provision/classic-instances/v1/instances`, confirmed from the ONESOURCE
    Tax Provision Postman collection in the reference library
    (`ONESOURCE Tax Provision API - ONEDEMO.postman_collection.json`), whose `BaseURL` variable
    is literally `https://api.onesourcetax.com/tax-provision` and whose "Instances" request is
    `{{BaseURL}}/classic-instances/v1/instances`. It follows the same `classic-*/v1/` convention
    as classic-datasets, classic-bridge and classic-import-export, and works regardless of
    accounting-firm edition -- a corporate tenant simply returns one item.

    WHY THIS TOOK SO LONG, worth recording: the OpenAPI files in the same folder
    (OTP-2016-Instances-API.json and OTP-Firms-Instances-API.json -- byte-identical to each
    other) describe a DIFFERENT, older surface: title "OTP 2016 Firms API", server
    `/tc-firms-services`, paths `/instances` and `/instances/GetTenantInstances/{IsAcountingFirm}`.
    Every variant of that 404'd with an empty body on both a corporate AMER and the EMEA tenant.
    Josh Allen supplied the correct `classic-instances/v1/instances` path early on and it was
    incorrectly dismissed on the grounds that it "doesn't exist in the spec" -- the spec was
    stale, the Postman collection was current, and the user was right. Lesson: when a repo
    carries BOTH OpenAPI specs and a Postman collection, the collection reflects what actually
    works; check it BEFORE concluding a user-supplied path is wrong.

    Response shape (real payload, supplied by the user):
        {"_meta": {"offset":0,"limit":10,"total":1,"sort":"+name"},
         "items": [{"id": 24505218, "name": "ONESOURCE Demo 2"}]}
    """
    try:
        cfg = _cfg("otp")
        base = cfg.get("base_url", "https://api-emea.onesourcetax.com").rstrip("/")
        token = await _get_otp_token()
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"{base}/tax-provision/classic-instances/v1/instances",
                headers=headers,
                params={"limit": 100, "sort": "+name"},
            )
        _check_perm(resp, "classic-instances/v1/instances")
        _otp_raise_for_status(resp)
        data = resp.json()
        items = data.get("items", []) if isinstance(data, dict) else (data or [])
        found = [
            {"id": i.get("id"), "name": i.get("name") or "(unnamed)"}
            for i in items if isinstance(i, dict) and i.get("id") is not None
        ]
        total = (data.get("_meta", {}) or {}).get("total", len(found)) if isinstance(data, dict) else len(found)
        return {
            "instances": found,
            "count": total,
            # A tenant with exactly one instance is corporate/standard; several means firm
            # edition, where each instance is a different CLIENT and must never be auto-picked.
            "likely_firm_edition": len(found) > 1,
            "note": "Use the instance 'id' value in otp_instance_id. If more than one is returned this is a firm-edition tenant -- ask the user which client before running any OTP action.",
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_list_datasets(search: str | None = None, instance_id: str | None = None,
                            offset: int = 0, limit: int = 100) -> dict:
    """List OTP (Tax Provision) datasets for a given instance.
    If instance_id is not provided, uses otp_instance_id from tenant config.
    If neither is set and multiple instances exist, returns instance list for user to select.
    offset: 0-based index of the first item (default 0). limit: page size (default 100).

    (fixed 2026-08-06: never sent a limit, so the OTP API's default of 10 applied. Verified
    live on the GFN demo instance — with no limit the endpoint returned 10 datasets and
    reported _meta {"limit":10,"total":27}; with limit=100 it returned all 27. Every "list
    the datasets" answer was therefore missing 17 of 27 datasets with no indication of it,
    and the `search` filter below was being applied to that truncated first page only, so
    searching for a dataset that existed could correctly report "not found".)
    """
    try:
        cfg = _cfg("otp")
        use_instance_id = instance_id or cfg.get("otp_instance_id", "")

        if not use_instance_id:
            # Auto-discover instances
            instances = await otp_list_instances()
            if instances.get("error"):
                return instances
            items = instances.get("instances", [])
            if len(items) == 1:
                # Only one instance -- use it automatically
                use_instance_id = str(items[0]["id"])
            elif len(items) > 1:
                return {
                    "action_required": "multiple_instances",
                    "message": f"Found {len(items)} OTP instances. Please specify which one to use.",
                    "instances": [{"id": i["id"], "name": i["name"]} for i in items],
                    "hint": "Reply with the instance name or ID to continue, e.g. 'use instance Hartley Group' or 'instance id 8533871'"
                }
            else:
                return {"error": "No OTP instances found for these credentials."}

        data = await _otp_get("classic-datasets/v1/datasets", {"offset": offset, "limit": limit})
        result = _otp_paged(data, offset, limit, "datasets", {"instance_id": use_instance_id})
        if search and isinstance(result["datasets"], list):
            s = search.lower()
            matched = [d for d in result["datasets"] if s in (d.get("name", "") or "").lower()]
            result["datasets"] = matched
            result["matched"] = len(matched)
            result["search"] = search
            if result.get("has_more"):
                result["note"] = (
                    f"Filtered {len(matched)} match(es) out of the {result['limit']} datasets on this "
                    f"page, but the instance has {result['total_items']} datasets in total — this "
                    f"search did NOT cover them all. Re-run with a larger limit or page through "
                    f"with offset to search everything."
                )
        return result
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── NON-FUNCTIONAL: the two stubs below call an endpoint that does not exist ──────────
#
# (investigated 2026-08-06) otp_get_provision_summary and otp_get_rate_reconciliation were
# built on `otp/v1/datasets/{id}/entities/{id}/...`. That base path appears in no ONESOURCE
# spec, and OTP consistently models legal entities as "units", never "entities". Confirmed
# live against the GFN demo instance: every path under `otp/v1/` returns a bare 404 with an
# empty body — including the bare collection `otp/v1/datasets` — whereas a genuinely-missing
# resource under a real base path (e.g. classic-datasets/v1/datasets/999999999/...) returns
# a proper JSON "Resource Not Found" document. An empty 404 on the collection root means the
# route does not exist at all, so this path was fabricated rather than merely stale.
#
# The real equivalents live in the OTP OData API, which is already wired up in
# tools/otp_odata.py:
#   provision summary        -> otp_odata_tax_provision   (GET /odata/v1/TaxProvision)
#   rate reconciliation/ETR  -> otp_odata_etr             (GET /odata/v1/EffectiveTaxRate)
# plus otp_run_report('endingBalanceSummary'|'deferredBalances', ...) for report output.
#
# These two functions are kept (rather than deleted) so the tool names still resolve, but
# they now return an explicit, actionable error instead of a misleading generic 404. They
# deliberately do NOT guess at a replacement URL: the OData endpoints need an interactive
# ONESOURCE browser session, which was not available to verify a redirect end-to-end.

_OTP_SUMMARY_UNAVAILABLE = {
    "error": "endpoint_does_not_exist",
    "message": (
        "This tool was built on a ONESOURCE Tax Provision endpoint that does not exist "
        "(otp/v1/datasets/{id}/entities/{id}/...). Verified 2026-08-06: the whole otp/v1 "
        "base path returns 404 and OTP models legal entities as 'units', not 'entities'. "
        "Use the OTP OData tools instead: otp_odata_tax_provision for provision summary "
        "figures and otp_odata_etr for the effective tax rate reconciliation (both accept "
        "an OData $filter, e.g. \"DatasetId eq 31018\"). For formatted report output use "
        "otp_run_report with reportName 'deferredBalances' or 'endingBalanceSummary'. "
        "Note the OData API requires an active ONESOURCE browser session."
    ),
}


async def otp_get_provision_summary(dataset_id: str, entity_id: str = "") -> dict:
    """Tax provision summary for a dataset, via OData TaxProvision filtered by DatasetId.
    Reimplemented 2026-08-12: the original otp/v1/datasets/.../entities/... path does not exist.
    entity_id is optional — pass a unit ID to filter to one entity.
    """
    try:
        from tools.otp_odata import otp_odata_tax_provision
        f = f"DatasetId eq {dataset_id}"
        result = await otp_odata_tax_provision(filter=f, top=500)
        rows = result.get("value") or result.get("items") or []
        if entity_id:
            rows = [r for r in rows if str(r.get("UnitId","")) == str(entity_id) or str(r.get("EntityId","")) == str(entity_id)]
        if not rows:
            return {"message": "No provision data found.", "dataset_id": dataset_id, "entity_id": entity_id,
                    "hint": "Try otp_odata_tax_provision directly with filter='DatasetId eq {id}' to inspect raw data"}
        return {"dataset_id": dataset_id, "entity_id": entity_id, "rows": len(rows), "data": rows,
                "source": "OData TaxProvision endpoint"}
    except Exception as e:
        return {"error": str(e)}


async def otp_get_rate_reconciliation(dataset_id: str, entity_id: str = "") -> dict:
    """ETR reconciliation for a dataset, via OData EffectiveTaxRate filtered by DatasetId.
    Reimplemented 2026-08-12: the original otp/v1/datasets/.../entities/... path does not exist.
    entity_id is optional — pass a unit ID to filter to one entity.
    """
    try:
        from tools.otp_odata import otp_odata_etr
        f = f"DatasetId eq {dataset_id}"
        result = await otp_odata_etr(filter=f, top=500)
        rows = result.get("value") or result.get("items") or []
        if entity_id:
            rows = [r for r in rows if str(r.get("UnitId","")) == str(entity_id) or str(r.get("EntityId","")) == str(entity_id)]
        if not rows:
            return {"message": "No ETR data found.", "dataset_id": dataset_id, "entity_id": entity_id,
                    "hint": "Try otp_odata_etr directly with filter='DatasetId eq {id}' to inspect raw data"}
        return {"dataset_id": dataset_id, "entity_id": entity_id, "rows": len(rows), "data": rows,
                "source": "OData EffectiveTaxRate endpoint"}
    except Exception as e:
        return {"error": str(e)}


# ── OTP Datasets API ──────────────────────────────────────────────────────────

# The OTP "classic" list endpoints all default to limit=10. None of the functions below
# used to send a limit, so each of them silently returned only the first 10 rows and looked
# like a complete answer. Confirmed live on the GFN demo instance: /datasets returned 10 of
# 27, /subconsolidations 10 of 11, /units 10 of 31. All fixed 2026-08-06 to send offset/limit
# and to surface total_items/has_more from the API's own _meta block.

async def otp_get_dataset_unit_assignments(dataset_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get units active in an OTP dataset.
    offset/limit: page through the assignments (default 0/100).
    (fixed 2026-08-06: no limit sent — truncated at the API default of 10. See note above.)
    """
    try:
        data = await _otp_get(f"classic-datasets/v1/datasets/{dataset_id}/unit-assignments",
                              {"offset": offset, "limit": limit})
        return _otp_paged(data, offset, limit, "unit_assignments", {"dataset_id": dataset_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_dataset_subconsolidation_assignments(dataset_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get subconsolidations assigned to an OTP dataset.
    offset/limit: page through the assignments (default 0/100).
    (fixed 2026-08-06: no limit sent — truncated at the API default of 10. See note above.)
    """
    try:
        data = await _otp_get(f"classic-datasets/v1/datasets/{dataset_id}/subconsolidation-assignments",
                              {"offset": offset, "limit": limit})
        return _otp_paged(data, offset, limit, "subconsolidation_assignments", {"dataset_id": dataset_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_assign_subconsolidation(dataset_id: str, subconsolidation_id: str) -> dict:
    """Assign a subconsolidation to a dataset. REQUIRES confirmation.
    API: POST .../datasets/{datasetId}/subconsolidation-assignments
    Body: AssignItemRequest {"id": <int64>} — required.

    (fixed 2026-08-06: sent {"subconsolidationId": ...}. Confirmed live against a real GFN
    dataset with a deliberately non-existent subconsolidation id: the old body returns
    400 'Required property 'id' not found in JSON', while {"id": ...} gets through to
    'Subconsolidation 999999999 does not exist'. Every call to this function failed.
    The id is int64, so it is coerced from string here.)
    """
    try:
        return await _otp_post(
            f"classic-datasets/v1/datasets/{dataset_id}/subconsolidation-assignments",
            {"id": int(subconsolidation_id)},
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_remove_subconsolidation(dataset_id: str, subconsolidation_id: str) -> dict:
    """Remove a subconsolidation from a dataset. REQUIRES confirmation."""
    try:
        return await _otp_delete(
            f"classic-datasets/v1/datasets/{dataset_id}/subconsolidation-assignments/{subconsolidation_id}"
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_signoff_transitions(dataset_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get sign-off workflow transitions for an OTP dataset.
    offset/limit: page through the transitions (default 0/100).
    (fixed 2026-08-06: no limit sent — truncated at the API default of 10. Particularly
    misleading here, since a partial sign-off history reads as a complete audit trail.)
    """
    try:
        data = await _otp_get(f"classic-datasets/v1/datasets/{dataset_id}/signoff-transitions",
                              {"offset": offset, "limit": limit})
        return _otp_paged(data, offset, limit, "signoff_transitions", {"dataset_id": dataset_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_bridge_profiles(dataset_id: str, offset: int = 0, limit: int = 100) -> dict:
    """Get bridge profiles configured in an OTP dataset.
    offset/limit: page through the profiles (default 0/100).
    (fixed 2026-08-06: same truncation class as the other OTP list endpoints — confirmed
    live that this one also reports _meta {"offset":0,"limit":10,...} when no limit is sent.)
    """
    try:
        data = await _otp_get(f"classic-datasets/v1/datasets/{dataset_id}/bridge-profile",
                              {"offset": offset, "limit": limit})
        return _otp_paged(data, offset, limit, "bridge_profiles", {"dataset_id": dataset_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_create_bridge_profile(dataset_id: str, name: str, params: dict | None = None) -> dict:
    """Add a bridge profile to a dataset. REQUIRES confirmation.
    API: POST /tax-provision/classic-datasets/v1/datasets/{datasetId}/bridge-profile
    Body: BridgeProfileRequestDto {profileName}.

    (fixed 2026-08-06: sent {"name": ...}. The spec's BridgeProfileRequestDto has exactly one
    property, `profileName`. This API family ignores unrecognised properties rather than
    rejecting them — verified live elsewhere in this module — so the old body did not error;
    it created a bridge profile with a NULL name, which is worse than a failure because it
    silently litters the dataset with unnamed profiles. Corroborated live: the bridge-profile
    collection sorts on "+profilename" and its view model field is profileName.)
    """
    try:
        body = {"profileName": name, **(params or {})}
        return await _otp_post(f"classic-datasets/v1/datasets/{dataset_id}/bridge-profile", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_update_bridge_profile(dataset_id: str, params: dict) -> dict:
    """Update a bridge profile in a dataset. REQUIRES confirmation.
    params must be UpdateBridgeProfileRequestDto: {"profileId": <int>, "profileName": "..."}.
    (note 2026-08-06: `profileName` — not `name` — is the correct field, same as create.)
    """
    try:
        p = dict(params or {})
        if "name" in p and "profileName" not in p:
            p["profileName"] = p.pop("name")
        return await _otp_put(f"classic-datasets/v1/datasets/{dataset_id}/bridge-profile", p)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_delete_bridge_profile(dataset_id: str, bridge_profile_id: str) -> dict:
    """Remove a bridge profile from a dataset. REQUIRES confirmation."""
    try:
        return await _otp_delete(
            f"classic-datasets/v1/datasets/{dataset_id}/bridge-profile/{bridge_profile_id}"
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_run_regen(dataset_id: str, dry_run: bool = False) -> dict:
    """Run data regeneration (regen) on an OTP dataset. REQUIRES confirmation."""
    if dry_run:
        return {
            "dry_run": True,
            "would_call": f"PUT /tax-provision/classic-datasets/v1/datasets/{dataset_id}/regen",
            "with_args": {"dataset_id": dataset_id},
            "expected_outcome": "OTP dataset regen would run, recalculating all provision figures from current imported data",
            "message": "DRY RUN — regen was not triggered. Call again with dry_run=False to execute."
        }
    try:
        return await _otp_put(f"classic-datasets/v1/datasets/{dataset_id}/regen", {})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── OTP Subconsolidations API ─────────────────────────────────────────────────

async def otp_list_subconsolidations(offset: int = 0, limit: int = 100) -> dict:
    """List all OTP subconsolidations.
    offset/limit: page through the list (default 0/100).
    (fixed 2026-08-06: no limit sent. Confirmed live — returned 10 of 11 subconsolidations
    with no indication one was missing.)
    """
    try:
        data = await _otp_get("classic-subconsolidations/v1/subconsolidations",
                              {"offset": offset, "limit": limit})
        return _otp_paged(data, offset, limit, "subconsolidations")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_create_subconsolidation(name: str, code: str = "", params: dict | None = None) -> dict:
    """Create a new OTP subconsolidation. REQUIRES confirmation.
    API: POST /tax-provision/classic-subconsolidations/v1/subconsolidations
    Body: CreateSubconsolidationRequest {code, name, parentId?} — code AND name are required.

    (fixed 2026-08-06: omitted the required `code`, so the request was rejected with
    400 "Required property 'code' not found in JSON" — confirmed live. `code` is now a real
    parameter and is validated before the call, because sending an empty string is worse
    than failing: the API accepts blank code+name and auto-creates a placeholder record
    named "New Sub-Consolidation (n)".)
    """
    try:
        if not (name or "").strip():
            return {"error": "name is required to create a subconsolidation."}
        if not (code or "").strip():
            return {"error": "code is required to create a subconsolidation (the short code "
                             "shown in OTP, e.g. '1. APAC'). The API silently creates a "
                             "placeholder 'New Sub-Consolidation' record if it is blank, so "
                             "it is rejected here rather than sent."}
        body: dict = {"name": name, "code": code}
        if params:
            body.update(params)
        return await _otp_post("classic-subconsolidations/v1/subconsolidations", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_subconsolidation_unit_assignments(subconsolidation_id: str,
                                                    offset: int = 0, limit: int = 100) -> dict:
    """Get units assigned to an OTP subconsolidation.
    offset/limit: page through the assignments (default 0/100).
    (fixed 2026-08-06: no limit sent — truncated at the API default of 10.)
    """
    try:
        data = await _otp_get(
            f"classic-subconsolidations/v1/subconsolidations/{subconsolidation_id}/unit-assignments",
            {"offset": offset, "limit": limit})
        return _otp_paged(data, offset, limit, "unit_assignments",
                          {"subconsolidation_id": subconsolidation_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_assign_unit_to_subconsolidation(subconsolidation_id: str, unit_id: str) -> dict:
    """Assign a unit to a subconsolidation. REQUIRES confirmation.
    API: POST .../subconsolidations/{subconsolidationId}/unit-assignments
    Body: AssignItemRequest {"id": <int64>} — required.

    (fixed 2026-08-06: sent {"unitId": ...}. Confirmed live against a real GFN
    subconsolidation with a non-existent unit id: the old body returns 400 'Required
    property 'id' not found in JSON', while {"id": ...} reaches 'Unit 999999999 does not
    exist'. Every call to this function failed.)
    """
    try:
        return await _otp_post(
            f"classic-subconsolidations/v1/subconsolidations/{subconsolidation_id}/unit-assignments",
            {"id": int(unit_id)},
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_remove_unit_from_subconsolidation(subconsolidation_id: str, unit_id: str) -> dict:
    """Remove a unit from a subconsolidation. REQUIRES confirmation."""
    try:
        return await _otp_delete(
            f"classic-subconsolidations/v1/subconsolidations/{subconsolidation_id}/unit-assignments/{unit_id}"
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_bulk_assign_units(subconsolidation_id: str, unit_ids: list) -> dict:
    """Bulk assign multiple units to a subconsolidation. REQUIRES confirmation.
    API: POST .../subconsolidations/{subconsolidationId}/unit-assignments/bulk
    Body: AssignItemsBulkRequest {"ids": [<int64>, ...]} — required.
    Returns a 207 multi-status: each id succeeds or fails independently, so check the
    `multistatus` array rather than assuming all-or-nothing.

    (fixed 2026-08-06: sent {"unitIds": [...]}. Confirmed live — the old body returns
    400 'Required property 'ids' not found in JSON', while {"ids": [...]} returns a 207
    with per-item results. Every call to this function failed.)
    """
    try:
        return await _otp_post(
            f"classic-subconsolidations/v1/subconsolidations/{subconsolidation_id}/unit-assignments/bulk",
            {"ids": [int(u) for u in unit_ids]},
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_bulk_remove_units(subconsolidation_id: str, unit_ids: list) -> dict:
    """Bulk remove multiple units from a subconsolidation. REQUIRES confirmation.
    API: DELETE .../subconsolidations/{subconsolidationId}/unit-assignments/bulk
    Body: AssignItemsBulkRequest {"ids": [<int64>, ...]} — required. Returns 207 multi-status.

    (fixed 2026-08-06: sent {"unitIds": [...]}, rejected with 400 'Required property 'ids'
    not found in JSON' — confirmed live. Every call to this function failed.)
    """
    try:
        return await _otp_delete(
            f"classic-subconsolidations/v1/subconsolidations/{subconsolidation_id}/unit-assignments/bulk",
            body={"ids": [int(u) for u in unit_ids]},
        )
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── OTP Units API ─────────────────────────────────────────────────────────────

async def otp_list_units(offset: int = 0, limit: int = 100) -> dict:
    """List all OTP units (legal entities within the provision).
    offset/limit: page through the list (default 0/100).
    (fixed 2026-08-06: no limit sent. Confirmed live — returned 10 of 31 units, so any
    question of the form "is entity X in the provision?" could be answered wrongly.)
    """
    try:
        data = await _otp_get("classic-units/v1/units", {"offset": offset, "limit": limit})
        return _otp_paged(data, offset, limit, "units")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── OTP Access Management API ─────────────────────────────────────────────────

async def otp_list_roles(offset: int = 0, limit: int = 100) -> dict:
    """List all OTP access management roles (firm-edition only).
    offset/limit: pagination (OTP API caps at 100).
    """
    try:
        return await _otp_get("classic-access/eap/access-management/roles",
                              {"offset": offset, "limit": limit})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── OTP Bridge Import API ─────────────────────────────────────────────────────

_BRIDGE_IMPORT_LEVELS = ("Unit", "Subconsolidated", "Consolidated")
_BRIDGE_IMPORT_FLAGS = (
    "importPTBILocal", "importPTBIReporting", "importPermDiffBook", "importPermDiffTaxBasis",
    "importTempDiffBook", "importTempDiffTaxBasis", "importTempDiffBalanceSheetOnly",
    "importTaxAccounts", "importBookTrialBalance",
)


async def otp_create_bridge_import_job(
    dataset: str,
    import_level: str,
    column_count: int,
    import_flags: list | None = None,
    import_target: str = "",
    bridge_class: str = "",
    subclass: str = "",
    tag: str = "",
    refresh_report_data_on_completion: bool = False,
    dry_run: bool = False,
) -> dict:
    """Step 1 of 2 — create a bridge import job for loading trial balance data into OTP.
    REQUIRES confirmation.
    API: POST /tax-provision/classic-bridge/v1/bridge-import/jobs
    Body: BridgeJobRequest — `dataset`, `importLevel` and `columnCount` are REQUIRED, and at
    least one import* flag must be true or the job request is rejected.

    dataset:      the dataset NAME/identifier (a string, not the numeric datasetId).
    import_level: Unit | Subconsolidated | Consolidated.
    column_count: 4 or 6 — and the CSV you upload in step 2 must have exactly this many columns.
    import_flags: which figures the file carries, e.g. ["importBookTrialBalance"]. Valid:
                  importPTBILocal, importPTBIReporting, importPermDiffBook,
                  importPermDiffTaxBasis, importTempDiffBook, importTempDiffTaxBasis,
                  importTempDiffBalanceSheetOnly, importTaxAccounts, importBookTrialBalance.
    import_target: unit code when import_level=Unit, subconsolidation code when
                  Subconsolidated; ignored for Consolidated.
    bridge_class / subclass: OTP class and subclass — the server rejects the job without
                  them ("In request body Class and SubClass is missing").

    IMPORTANT: creating the job does NOT import anything. The job stays idle until you PUT
    the CSV to it — call otp_upload_bridge_import_file(job_id, file_path) next, then poll
    otp_get_bridge_import_status.

    (fixed 2026-08-06: sent {"datasetId", "bridgeProfileId", "period"}, none of which are
    fields of BridgeJobRequest. Confirmed live — the old body returns 400 listing all three
    genuinely-required properties as missing: 'dataset', 'importLevel', 'columnCount'. Every
    call to this function failed. Also confirmed live that columnCount is validated to 4 or 6
    ("The value provided for field ColumnCount is not valid" for 5), and that the server then
    demands Class/SubClass. The signature changed shape because the old parameters did not
    correspond to anything the API accepts.)
    """
    level = next((l for l in _BRIDGE_IMPORT_LEVELS
                  if l.lower() == str(import_level).strip().lower()), None)
    if level is None:
        return {"error": f"import_level must be one of {', '.join(_BRIDGE_IMPORT_LEVELS)} "
                         f"(got '{import_level}')."}
    if int(column_count) not in (4, 6):
        return {"error": f"column_count must be 4 or 6 (got {column_count}); the CSV uploaded "
                         f"in step 2 must have exactly this many columns."}
    flags = [f for f in (import_flags or []) if f in _BRIDGE_IMPORT_FLAGS]
    bad = [f for f in (import_flags or []) if f not in _BRIDGE_IMPORT_FLAGS]
    if bad:
        return {"error": f"Unknown import flag(s) {bad}. Valid flags: {', '.join(_BRIDGE_IMPORT_FLAGS)}."}
    if not flags:
        return {"error": "At least one import flag must be set or the API rejects the job. "
                         f"Valid flags: {', '.join(_BRIDGE_IMPORT_FLAGS)}."}

    body: dict = {"dataset": str(dataset), "importLevel": level, "columnCount": int(column_count)}
    for f in flags:
        body[f] = True
    if import_target:
        body["importTarget"] = import_target
    if bridge_class:
        body["class"] = bridge_class
    if subclass:
        body["subclass"] = subclass
    if tag:
        body["tag"] = tag
    if refresh_report_data_on_completion:
        body["refreshReportDataOnCompletion"] = True

    if dry_run:
        return {
            "dry_run": True,
            "would_call": "POST /tax-provision/classic-bridge/v1/bridge-import/jobs",
            "with_body": body,
            "expected_outcome": (
                f"A bridge import job would be created for dataset '{dataset}' at "
                f"{level} level with {column_count} columns. No data is imported until the "
                f"CSV is uploaded via otp_upload_bridge_import_file."
            ),
            "message": "DRY RUN — no bridge import job was created. Call again with dry_run=False to execute."
        }
    try:
        result = await _otp_post("classic-bridge/v1/bridge-import/jobs", body)
        if isinstance(result, dict) and result.get("id"):
            result["next_step"] = (
                f"Job {result['id']} created but idle. Upload the CSV with "
                f"otp_upload_bridge_import_file(job_id='{result['id']}', file_path=...), "
                f"then poll otp_get_bridge_import_status."
            )
        return result
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_upload_bridge_import_file(
    job_id: str,
    file_path: str,
    dry_run: bool = False,
    instance_id: int | None = None,
) -> dict:
    """Step 2 of 2 — upload the trial balance CSV to a bridge import job. REQUIRES confirmation.
    API: PUT /tax-provision/classic-bridge/v1/bridge-import/jobs/{jobId}/data-file
    multipart/form-data, single required part `dataFile`.

    The CSV must have exactly the column_count declared when the job was created (4 or 6).
    Uploading the file is what actually starts the import — poll otp_get_bridge_import_status
    afterwards, then otp_get_bridge_import_results for the mapped/unmapped line detail.

    (added 2026-08-06 — this step had NO tool at all, which left the entire bridge import
    pipeline unusable end to end: a job could be created but never fed, so it would sit
    idle forever with no data imported and no error to explain why.)
    """
    import os
    if not os.path.isfile(file_path):
        return {"error": f"File not found: {file_path}"}
    size = os.path.getsize(file_path)
    filename = os.path.basename(file_path)
    if dry_run:
        return {
            "dry_run": True,
            "would_call": f"PUT /tax-provision/classic-bridge/v1/bridge-import/jobs/{job_id}/data-file",
            "with_args": {"job_id": job_id, "file": filename, "size_bytes": size},
            "expected_outcome": f"'{filename}' ({size} bytes) would be uploaded to job {job_id}, starting the import.",
            "message": "DRY RUN — nothing was uploaded. Call again with dry_run=False to execute."
        }
    try:
        token = await _get_otp_token()
        cfg = _cfg("otp")
        base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
        with open(file_path, "rb") as f:
            file_bytes = f.read()
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.put(
                f"{base}/tax-provision/classic-bridge/v1/bridge-import/jobs/{job_id}/data-file",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                         "x-OneSourceInstanceId": _otp_instance_id(cfg, str(instance_id or ""))},
                files={"dataFile": (filename, file_bytes, "text/csv")},
            )
        _check_perm(resp, f"bridge-import/jobs/{job_id}/data-file")
        _otp_raise_for_status(resp)
        out = resp.json() if resp.text else {"success": True}
        if isinstance(out, dict):
            out.setdefault("success", True)
            out["uploaded"] = {"file": filename, "size_bytes": size, "job_id": job_id}
            out["next_step"] = f"Poll otp_get_bridge_import_status('{job_id}'), then otp_get_bridge_import_results."
        return out
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_bridge_import_status(job_id: str) -> dict:
    """Get the status of an OTP bridge import job."""
    try:
        return await _otp_get(f"classic-bridge/v1/bridge-import/jobs/{job_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_bridge_import_results(job_id: str) -> dict:
    """Get the import log/results of a completed bridge import job."""
    try:
        return await _otp_get(f"classic-bridge/v1/bridge-import/jobs/{job_id}/results")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── OTP Import/Export API ─────────────────────────────────────────────────────

_ETL_TYPES = ("Categories", "Data")

_ETL_TYPE_HELP = (
    "etl_type must be 'Categories' or 'Data'. These are the two ETL data-type families in "
    "OTP, and the distinction is NOT import-vs-export — both families can be imported and "
    "exported. 'Categories' covers setup/reference data (currencies, countries, "
    "chart-of-accounts style definitions); 'Data' covers the provision figures themselves "
    "(pre-tax book income, permanent/temporary differences, tax accounts)."
)


async def otp_get_data_types(etl_type: str) -> dict:
    """List the OTP ETL data types in a family, with their CSV column headers.
    API: GET /tax-provision/classic-import-export/v1/data-types/{categories|data}
    etl_type: 'Categories' or 'Data'.

    The value returned here is what you pass as `data_type` to otp_export_data /
    otp_import_data, and the same 'Categories'/'Data' string is the required
    exportType / importType on those calls.

    (added 2026-08-06 — replaces the misleading otp_get_import_data_types /
    otp_get_export_data_types pair, which implied the two endpoints were split by
    import-vs-export direction. They are not: verified live, /data-types/data returns
    meta {"type":"Data"} with 56 entries and /data-types/categories returns
    meta {"type":"Categories"} with 43, and both families are valid in both directions —
    an export of a 'Data' type requires exportType='Data', and an import of the same type
    requires importType='Data'.)
    """
    try:
        canon = next((t for t in _ETL_TYPES if t.lower() == str(etl_type).strip().lower()), None)
        if canon is None:
            return {"error": f"Invalid etl_type '{etl_type}'. {_ETL_TYPE_HELP}"}
        data = await _otp_get(f"classic-import-export/v1/data-types/{canon.lower()}")
        items = data.get("items", data) if isinstance(data, dict) else data
        return {"etl_type": canon, "count": len(items) if isinstance(items, list) else None,
                "data_types": items}
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_import_data_types() -> dict:
    """DEPRECATED NAME — returns the 'Data' ETL data-type family (provision figures:
    pre-tax book income, permanent/temporary differences, tax accounts).

    This is NOT "the data types you can import". Both ETL families can be imported AND
    exported; the axis is Categories vs Data, not import vs export. Prefer
    otp_get_data_types('Data'). Kept as an alias so existing callers keep working.
    (renamed/clarified 2026-08-06 — the old docstring actively misled the model into
    thinking exports could not use these types.)
    """
    return await otp_get_data_types("Data")


async def otp_get_export_data_types() -> dict:
    """DEPRECATED NAME — returns the 'Categories' ETL data-type family (setup/reference
    data: currencies, countries, account definitions).

    This is NOT "the data types you can export". Both ETL families can be imported AND
    exported; the axis is Categories vs Data, not import vs export. Prefer
    otp_get_data_types('Categories'). Kept as an alias so existing callers keep working.
    (renamed/clarified 2026-08-06 — see otp_get_import_data_types.)
    """
    return await otp_get_data_types("Categories")


def _etl_type_or_error(value: str, field: str) -> tuple[str | None, dict | None]:
    canon = next((t for t in _ETL_TYPES if t.lower() == str(value).strip().lower()), None)
    if canon is None:
        return None, {"error": f"Invalid {field} '{value}'. {_ETL_TYPE_HELP}"}
    return canon, None


async def otp_export_data(data_type: str, dataset_id: str, export_type: str = "Data",
                          params: dict | None = None) -> dict:
    """Export a single data type from OTP synchronously.
    API: POST /tax-provision/classic-import-export/v1/export
    Body: SingleExportRequest {dataset, dataType, exportType} — all three REQUIRED.
    export_type: 'Categories' or 'Data' — must match the family `data_type` belongs to
    (see otp_get_data_types).

    (fixed 2026-08-06, two confirmed-live bugs: the dataset was sent as `datasetId` (the
    spec field is `dataset`) and the REQUIRED `exportType` was never sent at all. The old
    body returns 400 "Required property 'exportType' not found in JSON"; with dataset +
    exportType the call proceeds to real data-type validation. Every call failed.)
    """
    try:
        canon, err = _etl_type_or_error(export_type, "export_type")
        if err:
            return err
        body: dict = {"dataType": data_type, "dataset": str(dataset_id), "exportType": canon}
        if params:
            body.update(params)
        return await _otp_post("classic-import-export/v1/export", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_export_bulk(data_types: list, dataset_id: str, export_type: str = "Data") -> dict:
    """Export multiple data types from OTP asynchronously. Returns a job ID for polling.
    API: POST /tax-provision/classic-import-export/v1/export/bulk
    Body: BulkExportRequest {dataset, exportType, items} — all three REQUIRED.
    `items` is the list of data-type names; export_type is 'Categories' or 'Data'.

    (fixed 2026-08-06: sent {"dataTypes": [...], "datasetId": ...}. Confirmed live — that
    body returns 400 with BOTH "Required property 'exportType' not found" and "Required
    property 'items' not found". The list field is `items`, not `dataTypes`. Every call
    to this function failed.)
    """
    try:
        canon, err = _etl_type_or_error(export_type, "export_type")
        if err:
            return err
        body = {"items": list(data_types), "dataset": str(dataset_id), "exportType": canon}
        return await _otp_post("classic-import-export/v1/export/bulk", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_export_job_status(job_id: str) -> dict:
    """Get the status of an OTP export job."""
    try:
        return await _otp_get(f"classic-import-export/v1/export-jobs/{job_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_export_job_results(job_id: str) -> dict:
    """Get the results of a completed OTP export job."""
    try:
        return await _otp_get(f"classic-import-export/v1/export-jobs/{job_id}/results")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_import_data(data_type: str, dataset_id: str, data: list,
                          import_type: str = "Data") -> dict:
    """Import a single data type into OTP synchronously. REQUIRES confirmation.
    API: POST /tax-provision/classic-import-export/v1/import
    Body: SingleImportRequest {dataset, importType, dataType, data} — dataset and
    importType are REQUIRED.
    data: array of rows, each row an array of strings, matching the column headers
    returned by otp_get_data_types for this data_type.
    import_type: 'Categories' or 'Data'.

    (fixed 2026-08-06: sent the dataset as `datasetId` (spec field is `dataset`) and omitted
    the REQUIRED `importType`. Confirmed live — the old body returns 400 "Required property
    'importType' not found in JSON"; the corrected body proceeds to data-type validation.
    Every call to this function failed.)
    """
    try:
        canon, err = _etl_type_or_error(import_type, "import_type")
        if err:
            return err
        body = {"dataType": data_type, "dataset": str(dataset_id),
                "importType": canon, "data": data}
        return await _otp_post("classic-import-export/v1/import", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_import_bulk(imports: list, dataset_id: str, import_type: str = "Data") -> dict:
    """Import multiple data types into OTP asynchronously. REQUIRES confirmation.
    API: POST /tax-provision/classic-import-export/v1/import/bulk
    Body: BulkImportRequest {dataset, importType, items} where each item is
    {"dataType": "...", "data": [[...], ...]}.
    imports: list of {"dataType", "data"} objects (a {"data_type", "rows"} spelling is
    accepted and normalised).

    (fixed 2026-08-06: sent {"imports": [...], "datasetId": ...}. Confirmed live — that body
    returns 400 with BOTH "Required property 'importType' not found" and "Required property
    'items' not found". Every call to this function failed.)
    """
    try:
        canon, err = _etl_type_or_error(import_type, "import_type")
        if err:
            return err
        items = []
        for it in (imports or []):
            if not isinstance(it, dict):
                return {"error": "Each entry in `imports` must be an object with 'dataType' and 'data'."}
            dt = it.get("dataType", it.get("data_type", ""))
            rows = it.get("data", it.get("rows", []))
            if not dt:
                return {"error": "Each entry in `imports` needs a 'dataType' — see otp_get_data_types."}
            items.append({"dataType": dt, "data": rows})
        body = {"items": items, "dataset": str(dataset_id), "importType": canon}
        return await _otp_post("classic-import-export/v1/import/bulk", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_import_job_status(job_id: str) -> dict:
    """Get the status of an OTP import job."""
    try:
        return await _otp_get(f"classic-import-export/v1/import-jobs/{job_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_import_job_results(job_id: str) -> dict:
    """Get the results of a completed OTP import job."""
    try:
        return await _otp_get(f"classic-import-export/v1/import-jobs/{job_id}/results")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── OTP Instances API ─────────────────────────────────────────────────────────

# NOTE (2026-08-06): the whole /tc-firms-services family — including otp_list_instances
# above — returns a bare 404 on the GFN tenant. GFN is a corporate tenant, and these are
# the accounting-FIRM edition services. That is an entitlement/edition gap, not a code bug,
# so the paths below are left as the specs define them; they cannot be exercised here.

async def otp_get_instance_users(
    instance_id: int | None = None, offset: int = 0, limit: int = 100
) -> dict:
    """Get users belonging to an OTP instance.
    API: GET /tc-firms-services/instances/GetUsers (firm edition only)
    offset/limit: page through the users (default 0/100).

    (fixed 2026-08-06, two bugs: (a) no limit was sent, so this list was subject to the same
    default-page truncation as the rest of the OTP APIs; (b) it fell back to the hardcoded
    instance id 8533871 — the GFN demo instance — when the tenant had none configured, which
    would have returned the demo tenant's user list while appearing to answer about the
    firm's own instance. Now resolved through _otp_instance_id, which raises instead.
    NOTE: returns 404 on the GFN corporate tenant — see the note above.)
    """
    try:
        cfg = _cfg("otp")
        use_id = _otp_instance_id(cfg, override=instance_id)
        base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
        token = await _get_otp_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "x-OneSourceInstanceId": use_id,
        }
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(
                f"{base}/tc-firms-services/instances/GetUsers",
                headers=headers,
                params={"offset": offset, "limit": limit},
            )
        _check_perm(resp, "instances/GetUsers")
        _otp_raise_for_status(resp)
        data = resp.json()
        return _paged(data, offset, limit, "users", {"instance_id": use_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_system_parameters(
    instance_id: int | None = None, offset: int = 0, limit: int = 100
) -> dict:
    """Get OTP system parameters.
    API: GET /tc-firms-services/instances/system-parameters (firm edition only)
    offset/limit: page through the parameters (default 0/100).

    (fixed 2026-08-06: no limit sent, and fell back to the hardcoded GFN demo instance id
    8533871 when the tenant had none configured — see otp_get_instance_users.
    NOTE: returns 404 on the GFN corporate tenant — see the note above.)
    """
    try:
        cfg = _cfg("otp")
        use_id = _otp_instance_id(cfg, override=instance_id)
        base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
        token = await _get_otp_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "x-OneSourceInstanceId": use_id,
        }
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(
                f"{base}/tc-firms-services/instances/system-parameters",
                headers=headers,
                params={"offset": offset, "limit": limit},
            )
        _check_perm(resp, "instances/system-parameters")
        if resp.status_code == 404:
            return {
                "error": "not_available",
                "message": (
                    "otp_get_system_parameters is only available on firm-edition OTP tenants. "
                    "The active tenant is a corporate tenant that does not support this endpoint."
                ),
            }
        _otp_raise_for_status(resp)
        data = resp.json()
        return _paged(data, offset, limit, "system_parameters", {"instance_id": use_id})
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── OTP Reports API ───────────────────────────────────────────────────────────

_OTP_REPORT_NAMES = ("deferredBalances", "globalMinimumTaxInputs", "endingBalanceSummary")
_OTP_REPORT_LEVELS = ("units", "subConsolidations", "consolidated", "filingUnit")


async def otp_run_report(report_type: str, dataset_id: str, params: dict | None = None) -> dict:
    """Submit a report run request for OTP. Returns uniqueReportId for polling.
    API: POST /tax-provision/tax-provision-classic-reports/eap/reports-classic
    Body: RunReportParametersViewModel {reportName, datasetId, reportLevel, currency, ...}.

    report_type: one of deferredBalances | globalMinimumTaxInputs | endingBalanceSummary
    (a closed enum — anything else is rejected by the server's JSON deserialiser).
    params: pass at least {"reportLevel": "consolidated"} (or units / subConsolidations /
    filingUnit); most reports also want {"currency": "reporting"|"local"}.

    (fixed 2026-08-06: sent the report name as `reportType`. The spec field is `reportName`,
    and confirmed live the old body fails with {"propertyName":"reportName",
    "errorMessage":"Please provide valid reportName."} — the value deserialised to enum 0
    because the property name did not match. Every call to this function failed. `datasetId`
    was already correct and is unchanged. The enum is now validated client-side, because an
    invalid value otherwise comes back as an opaque .NET deserialisation error naming
    OTP_OrbitTax_API.Domain.Enum.ReportName; and reportLevel is warned about up front since
    the server rejects the request without it: "Please provide valid reportLevel for
    Deferred Balances report".)
    """
    try:
        name = next((r for r in _OTP_REPORT_NAMES
                     if r.lower() == str(report_type).strip().lower()), None)
        if name is None:
            return {"error": f"Invalid report name '{report_type}'. OTP accepts exactly "
                             f"three reports: {', '.join(_OTP_REPORT_NAMES)}."}
        body: dict = {"reportName": name, "datasetId": dataset_id}
        if params:
            body.update(params)
        if not body.get("reportLevel"):
            return {"error": f"reportLevel is required by the OTP report API. Pass it in "
                             f"params, e.g. params={{'reportLevel': 'consolidated'}}. "
                             f"Valid levels: {', '.join(_OTP_REPORT_LEVELS)}."}
        return await _otp_post("tax-provision-classic-reports/eap/reports-classic", body)
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_report_status(report_id: str) -> dict:
    """Get status of an OTP report run request."""
    try:
        return await _otp_get(f"tax-provision-classic-reports/eap/reports-classic/status/{report_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def otp_get_report_data(report_id: str) -> dict:
    """Get the completed OTP report data as JSON."""
    try:
        return await _otp_get(f"tax-provision-classic-reports/eap/reports-classic/{report_id}")
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Compound: provision entity from Companies House ───────────────────────────

async def onesource_provision_entity_from_ch(
    ch_registration_number: str,
    entity_code: str,
) -> dict:
    """
    Provisions a ONESOURCE entity by looking up Companies House and populating
    entity fields automatically. Downloads incorporation documents and latest accounts,
    creates Calendar due dates based on year end.

    Steps:
    1. Fetch company profile and officers from Companies House
    2. Download Certificate of Incorporation and latest accounts (temp files)
    3. Create entity in ONESOURCE Common Entities API
    4. Upload documents to ONESOURCE Documents
    5. Create Calendar due dates (CT Return, CT Payment QIP1, Companies House filing)
    6. Return summary
    """
    import base64 as _b64
    import datetime, tempfile, os

    try:
        import tenant_config as _tc
        ch_key   = _tc.get_ch().get("api_key", "")
        ch_auth  = "Basic " + _b64.b64encode(f"{ch_key}:".encode()).decode()
        ch_base  = "https://api.company-information.service.gov.uk"
        cfg      = _cfg()
        oc_base  = cfg.get("base_url", "https://api-emea.onesourcetax.com")
        ui_url   = cfg.get("ui_url", "https://emea1.onesourcetax.com")
        from tools.onesource_oauth_contract import resolved_client_manager_context
        client_id, client_number = resolved_client_manager_context("oct")

        # ── Step 1: Companies House company profile ───────────────────────────
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(f"{ch_base}/company/{ch_registration_number}", headers={"Authorization": ch_auth})
        if r.status_code == 404:
            return {"success": False, "error": f"Company {ch_registration_number} not found on Companies House"}
        _check_perm(r, "ch_lookup")
        r.raise_for_status()
        ch_data = r.json()

        # ── Step 2: Officers ──────────────────────────────────────────────────
        async with httpx.AsyncClient(timeout=15) as client:
            r_off = await client.get(
                f"{ch_base}/company/{ch_registration_number}/officers",
                params={"items_per_page": 50},
                headers={"Authorization": ch_auth},
            )
        officers = []
        if r_off.is_success:
            items = r_off.json().get("items", [])
            officers = [
                {
                    "name": o.get("name", ""),
                    "role": o.get("officer_role", ""),
                    "appointed": o.get("appointed_on", ""),
                }
                for o in items
                if o.get("officer_role") == "director" and not o.get("resigned_on")
            ]

        company_name = ch_data.get("company_name", "")
        jurisdiction_raw = ch_data.get("jurisdiction", "england-wales")
        if jurisdiction_raw not in ("england-wales", "scotland", "northern-ireland", "wales"):
            return {
                "success": False,
                "error": "unsupported_common_entities_country_mapping",
                "jurisdiction": jurisdiction_raw,
                "action_required": (
                    "Confirm a Common Entities country value from product-specific evidence; "
                    "the API does not define a country code system and Agent Josh will not invent one."
                ),
            }
        country_iso = "GBR"
        sic_codes = ch_data.get("sic_codes", [])
        sic1 = sic_codes[0] if sic_codes else ""
        inc_date = ch_data.get("date_of_creation", "")

        # ── Year end ──────────────────────────────────────────────────────────
        # (fixed 2026-08-06: this used to be `year_end_str = f"2026-{m:02d}-{d:02d}"` — the
        # YEAR WAS HARDCODED to 2026. Every entity provisioned through this tool got a 2026
        # year end regardless of its actual accounting period, and all three Calendar due
        # dates below are derived from it, so the CT return, QIP and Companies House filing
        # dates were all wrong for any company not on a 2026 cycle. The year is now taken
        # from Companies House's own accounts.next_made_up_to (the authoritative next period
        # end), falling back to next_accounts.period_end_on, then last_accounts.made_up_to
        # rolled forward a year, and only as a last resort to the accounting reference date
        # projected onto the next occurrence from today.
        # Note also that the platform Entities API stores tax_year_ending_date /
        # financial_ending_date as a month-day only, in XML gMonthDay form "--MM-DD" —
        # confirmed live: every existing GFN entity reads "--12-31". Sending a full
        # YYYY-MM-DD there was wrong independently of the hardcoded year.)
        accounts = ch_data.get("accounts", {}) or {}
        ard = accounts.get("accounting_reference_date", {}) or {}
        year_end_str = ""
        year_end_label = ""
        year_end_source = ""

        def _parse_iso(value: str) -> "datetime.date | None":
            try:
                return datetime.date.fromisoformat(value) if value else None
            except Exception:
                return None

        ye_date = _parse_iso(accounts.get("next_made_up_to", ""))
        if ye_date:
            year_end_source = "accounts.next_made_up_to"
        if not ye_date:
            ye_date = _parse_iso((accounts.get("next_accounts", {}) or {}).get("period_end_on", ""))
            if ye_date:
                year_end_source = "accounts.next_accounts.period_end_on"
        if not ye_date:
            last = _parse_iso((accounts.get("last_accounts", {}) or {}).get("made_up_to", ""))
            if last:
                try:
                    ye_date = last.replace(year=last.year + 1)
                except ValueError:  # 29 Feb
                    ye_date = last.replace(year=last.year + 1, day=28)
                year_end_source = "accounts.last_accounts.made_up_to + 1 year"
        if not ye_date and ard.get("day") and ard.get("month"):
            # Last resort: project the accounting reference date onto its next occurrence.
            m, d = int(ard["month"]), int(ard["day"])
            today = datetime.date.today()
            for yr in (today.year, today.year + 1):
                try:
                    cand = datetime.date(yr, m, d)
                except ValueError:
                    continue
                if cand >= today:
                    ye_date = cand
                    break
            year_end_source = "accounting_reference_date projected to next occurrence"

        if ye_date:
            import calendar
            year_end_str = ye_date.isoformat()
            year_end_label = f"{ye_date.day:02d} {calendar.month_name[ye_date.month]} {ye_date.year}"

        short_name = company_name.replace(" PUBLIC LIMITED COMPANY", "").replace(" LIMITED", "").replace(" LTD", "").replace(" PLC", "").strip()[:20]

        # ── Step 3: Create entity in ONESOURCE ───────────────────────────────
        # related_apps: (fixed 2026-08-06) this was never set, so entities created by this
        # tool were activated for NO applications — they existed in the platform entity
        # store but were invisible to Calendar, Tax Provision and Statutory Reporting, which
        # is precisely the opposite of what "provision an entity" is supposed to achieve.
        # (It also meant the three Calendar due dates created in step 6 were attached to an
        # entity that Calendar could not see.) The values are ontology IRIs, not short
        # names — confirmed live by reading existing GFN entities, e.g.
        # "http://ontology.onesourcetax.com/core/application:NextGenCalendar".
        _APP_IRI = "http://ontology.onesourcetax.com/core/application:"
        related_apps = [
            f"{_APP_IRI}NextGenCalendar",
            f"{_APP_IRI}CorporateTax",
            f"{_APP_IRI}TaxProvision",
        ]
        # tax_year_ending_date / financial_ending_date are month-day only ("--MM-DD").
        year_end_month_day = f"--{year_end_str[5:]}" if year_end_str else ""
        entity_body = [{
            "code": entity_code,
            "name": company_name,
            "name1": company_name,
            "short_name": short_name,
            "country": country_iso,
            "sic": sic1,
            "incorporation_date": inc_date,
            "tax_year_ending_date": year_end_month_day,
            "financial_ending_date": year_end_month_day,
            "related_apps": related_apps,
            "notes": (
                f"CH: {ch_registration_number} | "
                f"Registered: {ch_data.get('registered_office_address',{}).get('postal_code','')} | "
                f"Directors: {len(officers)}"
            ),
            "status": "ACTIVE",
        }]

        # (fixed 2026-08-06: used _get_oct_token(), i.e. the corporatetax scope, to call the
        # Common Entities API. Confirmed live — GET/POST /administration/v1/entities with an
        # oct-scoped token returns 401 "The access token presented in the request does not
        # have sufficient scope(s)", while the same call with the tenant's entities_scope
        # returns 200. So step 3 could never have created an entity; the function would
        # report entity_created=False and carry on to create due dates for an entity that
        # did not exist.)
        entity_token = await _get_entities_token()
        entity_created = False
        entity_response = {}
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                r_ent = await client.post(
                    f"{oc_base}/administration/v1/entities",
                    headers={
                        "Authorization": f"Bearer {entity_token}",
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                        **({"X-ONESOURCE-Client-Id": str(client_id)} if client_id else {}),
                        **({"X-ONESOURCE-Client-Number": str(client_number)} if client_number else {}),
                    },
                    json=entity_body,
                )
            _check_perm(r_ent, "administration/v1/entities")
            entity_created = r_ent.status_code in (200, 201)
            entity_response = r_ent.json() if r_ent.text else {}
        except _PermDenied as e:
            entity_response = e.payload
        except Exception as e:
            entity_response = {"error": str(e)}

        # ── Step 4: Download documents from Companies House ───────────────────
        documents_downloaded: list[str] = []
        doc_files: list[tuple[str, str, str]] = []  # (filepath, doctype, filename)

        async def _download_ch_doc(category: str, label: str, filename_prefix: str) -> None:
            try:
                async with httpx.AsyncClient(timeout=15) as client:
                    r_fh = await client.get(
                        f"{ch_base}/company/{ch_registration_number}/filing-history",
                        params={"category": category, "items_per_page": 1},
                        headers={"Authorization": ch_auth},
                    )
                items = r_fh.json().get("items", []) if r_fh.is_success else []
                if not items:
                    return
                filing = items[0]
                doc_meta_url = filing.get("links", {}).get("document_metadata", "")
                if not doc_meta_url:
                    return
                doc_id = doc_meta_url.rstrip("/").split("/")[-1]
                async with httpx.AsyncClient(timeout=15) as client:
                    r_meta = await client.get(doc_meta_url, headers={"Authorization": ch_auth})
                doc_url = r_meta.json().get("links", {}).get("document", "") if r_meta.is_success else ""
                if not doc_url:
                    return
                async with httpx.AsyncClient(timeout=30) as client:
                    r_pdf = await client.get(doc_url, headers={"Authorization": ch_auth})
                if r_pdf.is_success:
                    tmp_path = os.path.join(tempfile.gettempdir(), f"{filename_prefix}-{ch_registration_number}.pdf")
                    with open(tmp_path, "wb") as f:
                        f.write(r_pdf.content)
                    documents_downloaded.append(label)
                    doc_files.append((tmp_path, label, f"{filename_prefix}-{short_name}-{ch_registration_number}.pdf"))
            except Exception:
                pass  # Document download is best-effort

        await _download_ch_doc("incorporation", "Certificate of Incorporation", "CertInc")
        await _download_ch_doc("accounts", "Latest Annual Accounts", "Accounts")

        # ── Step 5: Upload documents to ONESOURCE Documents ───────────────────
        docs_uploaded: list[str] = []
        for tmp_path, label, fname in doc_files:
            try:
                doc_token = await _get_oct_token()
                with open(tmp_path, "rb") as f:
                    file_bytes = f.read()
                async with httpx.AsyncClient(timeout=60) as client:
                    r_up = await client.post(
                        f"{_docs_base()}/add-documents/v1/calendar",
                        headers={"Authorization": f"Bearer {doc_token}"},
                        files={"File": (fname, file_bytes, "application/pdf")},
                        data={
                            "DocumentDate": datetime.date.today().isoformat(),
                            "DocumentDescription": f"{label} — {company_name} ({ch_registration_number})",
                        },
                    )
                if r_up.is_success:
                    docs_uploaded.append(label)
            except Exception:
                pass  # Upload best-effort
            finally:
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass

        # ── Step 6: Create Calendar due dates ─────────────────────────────────
        due_dates_created: list[dict] = []
        if year_end_str:
            ye = datetime.date.fromisoformat(year_end_str)

            # CT Return: year end + 12 months
            ct_return_date = ye.replace(year=ye.year + 1)
            r1 = await onesource_create_custom_due_date(
                obligation_name=f"Corporation Tax Return — {company_name}",
                year=ye.year,
                entity=entity_code,
                due_date=ct_return_date.isoformat(),
                tax_type="CorporationTax",
                jurisdiction_code="GB",
            )
            if "error" not in r1:
                due_dates_created.append({"type": "CT Return", "date": ct_return_date.isoformat()})

            # CT QIP 1: (year end - 6 months) + 14 days
            # Simple 6-month subtraction — subtract 6 months from year_end
            qip_month = ye.month - 6
            qip_year  = ye.year
            if qip_month <= 0:
                qip_month += 12; qip_year -= 1
            qip_day = min(ye.day, 28)  # safe across Feb
            qip1_date = (datetime.date(qip_year, qip_month, qip_day) + datetime.timedelta(days=14))
            r2 = await onesource_create_custom_due_date(
                obligation_name=f"CT QIP 1 — {company_name}",
                year=ye.year,
                entity=entity_code,
                due_date=qip1_date.isoformat(),
                tax_type="CorporationTax",
                jurisdiction_code="GB",
            )
            if "error" not in r2:
                due_dates_created.append({"type": "CT Payment (QIP 1)", "date": qip1_date.isoformat()})

            # Companies House filing: year end + 9 months
            ch_month = ye.month + 9
            ch_year  = ye.year
            if ch_month > 12:
                ch_month -= 12; ch_year += 1
            ch_day = min(ye.day, 28)
            ch_filing_date = datetime.date(ch_year, ch_month, ch_day)
            r3 = await onesource_create_custom_due_date(
                obligation_name=f"Companies House Annual Filing — {company_name}",
                year=ye.year,
                entity=entity_code,
                due_date=ch_filing_date.isoformat(),
                tax_type="CompaniesHouseFiling",
                jurisdiction_code="GB",
            )
            if "error" not in r3:
                due_dates_created.append({"type": "Companies House Filing", "date": ch_filing_date.isoformat()})

        return {
            "success": entity_created or (not entity_response.get("error")),
            "entity_code": entity_code,
            "company_name": company_name,
            "ch_number": ch_registration_number,
            "entity_created": entity_created,
            "entity_response": entity_response,
            "documents_downloaded": documents_downloaded,
            "documents_uploaded_to_onesource": docs_uploaded,
            "due_dates_created": due_dates_created,
            "directors": officers,
            "year_end": year_end_label or year_end_str,
            "year_end_date": year_end_str,
            "year_end_derived_from": year_end_source or "unavailable",
            "related_apps_activated": related_apps,
            "jurisdiction": jurisdiction_raw,
            "sic_codes": sic_codes,
            "onesource_link": f"{ui_url}/entities",
            "note": (
                "Entity created and due dates scheduled. "
                "Documents were best-effort — check ONESOURCE Documents for uploads."
            ) if entity_created else (
                "Entity creation may have failed — check entity_response for details. "
                "Due dates and document uploads were still attempted."
            ),
        }

    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"success": False, "error": str(e)}


# ── Workflow API ──────────────────────────────────────────────────────────────

async def onesource_search_workflow_instances(
    workflowTemplateId: str | None = None,
    workflowTemplateKey: str | None = None,
    workflowTemplateName: str | None = None,
    createdDate: str | None = None,
    createdDateGteq: str | None = None,
    createdDateLteq: str | None = None,
    workflowCompleteDate: str | None = None,
    workflowCompleteDateGteq: str | None = None,
    workflowCompleteDateLteq: str | None = None,
    state: str | None = None,
    variables: list[dict] | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict:
    """Search workflow instances using only canonical InstanceSearchRequest fields."""
    if not 0 <= limit <= 100 or offset < 0:
        return {"error": "limit must be between 0 and 100 and offset must be >= 0."}
    body = {
        key: value for key, value in {
            "workflowTemplateId": workflowTemplateId,
            "workflowTemplateKey": workflowTemplateKey,
            "workflowTemplateName": workflowTemplateName,
            "createdDate": createdDate,
            "createdDateGteq": createdDateGteq,
            "createdDateLteq": createdDateLteq,
            "workflowCompleteDate": workflowCompleteDate,
            "workflowCompleteDateGteq": workflowCompleteDateGteq,
            "workflowCompleteDateLteq": workflowCompleteDateLteq,
            "state": state,
            "variables": variables,
        }.items() if value is not None
    }
    try:
        token = await _get_oct_token()
        cfg = _tc.get_product_tenant("platform")
        base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                f"{base}/workflow/Instances/search",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"},
                params={"limit": limit, "offset": offset},
                json=body,
            )
            resp.raise_for_status()
            return resp.json()
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return {"error": "404 from /workflow/Instances/search - this usually means the Workflow module "
                              "isn't licensed/subscribed on this tenant (see ISSUE-015), not a bad filter. "
                              "Confirm with the ONESOURCE admin whether Workflow is enabled before retrying."}
        return {"error": f"Workflow search API error: {e.response.status_code}"}
    except Exception as e:
        return {"error": str(e)}


async def onesource_search_workflow_tasks(
    workflowInstanceId: str | None = None,
    workflowInstanceIdIn: list[str] | None = None,
    workflowTemplateId: str | None = None,
    workflowTemplateKey: str | None = None,
    assignedUser: str | None = None,
    dueDate: str | None = None,
    dueDateLt: str | None = None,
    dueDateGt: str | None = None,
    state: str | None = None,
    variables: list[dict] | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict:
    """Search workflow tasks using only canonical TaskSearchRequest fields."""
    if not 0 <= limit <= 100 or offset < 0:
        return {"error": "limit must be between 0 and 100 and offset must be >= 0."}
    body = {
        key: value for key, value in {
            "workflowInstanceId": workflowInstanceId,
            "workflowInstanceIdIn": workflowInstanceIdIn,
            "workflowTemplateId": workflowTemplateId,
            "workflowTemplateKey": workflowTemplateKey,
            "assignedUser": assignedUser,
            "dueDate": dueDate,
            "dueDateLt": dueDateLt,
            "dueDateGt": dueDateGt,
            "state": state,
            "variables": variables,
        }.items() if value is not None
    }
    try:
        token = await _get_oct_token()
        cfg = _tc.get_product_tenant("platform")
        base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                f"{base}/workflow/Tasks/search",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"},
                params={"limit": limit, "offset": offset},
                json=body,
            )
            resp.raise_for_status()
            return resp.json()
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return {"error": "404 from /workflow/Tasks/search - this usually means the Workflow module "
                              "isn't licensed/subscribed on this tenant (see ISSUE-015), not a bad filter. "
                              "Confirm with the ONESOURCE admin whether Workflow is enabled before retrying."}
        return {"error": f"Workflow search API error: {e.response.status_code}"}
    except Exception as e:
        return {"error": str(e)}


# ── Financial Hierarchy API ───────────────────────────────────────────────────

def _fh_base() -> str:
    """Financial hierarchies base URL — routed via the shared service resolver (2026-08-11)."""
    import tenant_config as _tc
    return _tc.resolve_service_base("financial_hierarchy") + "/administration/v1/financial-hierarchies"

async def onesource_get_financial_hierarchy_nodes(filter: str = "", offset: int = 0, limit: int = 50) -> dict:
    """Get all financial hierarchy nodes in ONESOURCE (paginated).
    Requires the Financial Hierarchies API product subscription on the machine app.
    """
    try:
        token = await _get_accounts_token()
        params = {"offset": offset, "limit": limit}
        if filter:
            params["filter"] = filter
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(f"{_fh_base()}/nodes", headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}, params=params)
            import logging as _log
            _log.warning(f"[financial_hierarchy_nodes] status={resp.status_code} url={resp.url} body[:200]={resp.text[:200]}")
            if resp.status_code in (401, 403):
                return {
                    "error": "financial_hierarchy_not_subscribed",
                    "message": f"HTTP {resp.status_code}: The Financial Hierarchies API product may not be subscribed on the active tenant's machine app, or the administration.accounts scope does not cover this endpoint. Raw: {resp.text[:200]}"
                }
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_financial_hierarchy_branches(offset: int = 0, limit: int = 50) -> dict:
    """Get all financial hierarchy branches — full 4-level path per branch."""
    try:
        token = await _get_accounts_token()
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(f"{_fh_base()}/branches", headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}, params={"offset": offset, "limit": limit})
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_create_financial_hierarchy_node(parent_id: str, name: str, code: str = "") -> dict:
    """Create a custom Level4 financial hierarchy node. REQUIRES confirmation."""
    try:
        token = await _get_accounts_token()
        body = {"name": name}
        if code:
            body["code"] = code
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(f"{_fh_base()}/nodes/{parent_id}/children", headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"}, json=body)
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_update_financial_hierarchy_node(node_id: str, name: str = "", code: str = "") -> dict:
    """Update a financial hierarchy node. REQUIRES confirmation."""
    try:
        token = await _get_accounts_token()
        body = {}
        if name:
            body["name"] = name
        if code:
            body["code"] = code
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.patch(f"{_fh_base()}/nodes/{node_id}", headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"}, json=body)
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


# ── Currencies & Jurisdictions ────────────────────────────────────────────────

def _ref_base() -> str:
    """Return tenant base URL for platform reference APIs (currencies, jurisdictions)."""
    import tenant_config as _tc
    return _tc.get_product_tenant("oct").get("base_url", "https://api.onesourcetax.com")

async def onesource_get_currencies(filter: str = "", offset: int = 0, limit: int = 100) -> dict:
    """Get all currencies configured in ONESOURCE.
    Uses /corporate-tax/v1/master-data/currencies with corporatetax scope.
    """
    try:
        token = await _get_oct_token()
        params = {"offset": offset, "limit": limit}
        if filter:
            params["filter"] = filter
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"{_ref_base()}/corporate-tax/v1/master-data/currencies",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                params=params
            )
            if not resp.is_success:
                try: detail = resp.json()
                except Exception: detail = resp.text[:200]
                return {"error": f"HTTP {resp.status_code}: {detail}"}
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_jurisdictions(filter: str = "", offset: int = 0, limit: int = 100) -> dict:
    """Get all jurisdictions in ONESOURCE.
    Uses /corporate-tax/v1/master-data/jurisdictions with corporatetax scope.
    """
    try:
        token = await _get_oct_token()
        params = {"offset": offset, "limit": limit}
        if filter:
            params["filter"] = filter
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"{_ref_base()}/corporate-tax/v1/master-data/jurisdictions",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                params=params
            )
            if not resp.is_success:
                try: detail = resp.json()
                except Exception: detail = resp.text[:200]
                return {"error": f"HTTP {resp.status_code}: {detail}"}
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_update_jurisdiction(jurisdiction_id: str, alternate_name: str = "", related_apps: list = None) -> dict:
    """Update a jurisdiction's alternate name or related applications. REQUIRES confirmation."""
    try:
        token = await _get_oct_token()
        body = {}
        if alternate_name:
            body["alternateName"] = alternate_name
        if related_apps is not None:
            body["relatedApps"] = related_apps
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.put(f"{_ref_base()}/administration/v2/jurisdictions/{jurisdiction_id}", headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"}, json=body)
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


# ── Common Accounts Service ───────────────────────────────────────────────────

def _coa_base() -> str:
    """Charts-of-accounts base URL — routed via the shared service resolver (2026-08-11)."""
    import tenant_config as _tc
    return _tc.resolve_service_base("charts_of_accounts") + "/administration/accounts/v1/charts-of-accounts"

async def onesource_get_charts_of_accounts() -> dict:
    """List all platform charts of accounts."""
    try:
        token = await _get_accounts_token()
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(_coa_base(), headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_create_chart_of_accounts(
    name: str,
    chart_type: str = "SOURCE",
    accounting_convention: str = "DEBIT_CREDIT",
    description: str = "",
) -> dict:
    """Create a new platform chart of accounts (Common Accounts Service).
    chart_type: SOURCE or MASTER
    accounting_convention: DEBIT_CREDIT or NATURAL_SIGN
    REQUIRES confirmation.
    """
    try:
        token = await _get_accounts_token()
        body: dict = {"name": name, "chart_type": chart_type, "accounting_convention": accounting_convention}
        if description:
            body["description"] = description
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(_coa_base(), headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"}, json=body)
            if not resp.is_success:
                try: detail = resp.json()
                except Exception: detail = resp.text[:200]
                return {"error": f"HTTP {resp.status_code}: {detail}"}
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_chart_of_accounts(chart_id: str) -> dict:
    """Get a specific platform chart of accounts by ID."""
    try:
        token = await _get_accounts_token()
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{_coa_base()}/{chart_id}", headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_chart_accounts(chart_id: str, filter: str = "", top: int = 100) -> dict:
    """Get accounts within a platform chart of accounts."""
    try:
        token = await _get_accounts_token()
        params = {"$top": top}
        if filter:
            params["$filter"] = filter
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{_coa_base()}/{chart_id}/accounts", headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}, params=params)
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_create_chart_accounts(chart_id: str, accounts: list) -> dict:
    """Add accounts to a platform chart of accounts. accounts: [{code, name, ...}]. REQUIRES confirmation."""
    try:
        token = await _get_accounts_token()
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(f"{_coa_base()}/{chart_id}/accounts", headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"}, json=accounts)
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_bulk_import_chart_accounts(chart_id: str, accounts: list = None, parse_id: str = "") -> dict:
    """Bulk import accounts into a platform chart of accounts.

    When called after a COA file upload, pass parse_id (returned by /coa/upload-accounts)
    instead of the accounts list — the backend fetches the accounts from the server-side cache.
    REQUIRES confirmation.
    """
    # Fetch from server-side cache if parse_id provided
    if parse_id and not accounts:
        try:
            import httpx as _httpx
            async with _httpx.AsyncClient(timeout=30) as _c:
                r = await _c.post(
                    "http://localhost:8000/coa/confirm-import",
                    json={"parse_id": parse_id, "chart_id": chart_id}
                )
            return r.json()
        except Exception as e:
            return {"error": f"Could not retrieve parsed accounts: {e}"}

    if not accounts:
        return {"error": "Either accounts list or parse_id required"}

    try:
        token = await _get_accounts_token()
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{_coa_base()}/{chart_id}/accounts/bulk",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"},
                json=accounts
            )
            if not resp.is_success:
                try: detail = resp.json()
                except Exception: detail = resp.text[:200]
                return {"error": f"HTTP {resp.status_code}: {detail}"}
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


def _ui_base() -> str:
    """UI server base URL — uses ui_url from tenant config if set, otherwise derives from api base_url."""
    cfg = _tc.get_onesource()
    if cfg.get("ui_url"):
        return cfg["ui_url"].rstrip("/")
    api_base = cfg.get("base_url", "https://api-emea.onesourcetax.com").rstrip("/")
    import re
    ui_base = re.sub(r"api-(\w+)\.onesourcetax\.com", r"\g<1>1.onesourcetax.com", api_base)
    ui_base = re.sub(r"//api\.onesourcetax\.com", "//www.onesourcetax.com", ui_base)
    return ui_base


def _lonestar_headers(session_cookie: str) -> dict:
    """Headers required by the internal dep-accounts-services endpoint for AI prediction."""
    cfg = _tc.get_onesource()
    account_id = cfg.get("id", "GFN").upper()
    is_cm = str(cfg.get("client_manager_enabled", False)).lower()
    return {
        "Cookie": f"JSESSIONID={session_cookie}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "x-lonestar-accountid": account_id,
        "x-lonestar-iscmenabled": is_cm,
        "x-tr-dep-ca-version": "1",
        "Origin": _ui_base(),
        "Referer": _ui_base() + "/",
    }


def _dep_accounts_url(chart_id: str, path: str) -> str:
    """Build the internal dep-accounts-services URL used by the ONESOURCE UI for AI prediction.
    Derives the region prefix from the ui_url hostname (emea1 → emea1, amer1 → amer1, etc.)"""
    ui = _ui_base()
    # Extract region prefix from hostname: emea1.onesourcetax.com → emea1
    import re
    m = re.search(r"https?://(\w+)\.onesourcetax\.com", ui)
    region_prefix = m.group(1) if m else "emea1"
    return f"{ui}/{region_prefix}/dep-accounts-services-v1-5/charts-of-accounts/v1/{chart_id}/{path}"


async def onesource_predict_account_hierarchy(chart_id: str, account_codes: list) -> dict:
    """AI-predict financial hierarchy for account codes (max 100). Uses internal UI endpoint with
    browser session cookie — requires ONESOURCE to be open in the same browser as Agent Josh."""
    try:
        import request_context
        session = request_context.browser_session_cookie
        if not session:
            return {"error": "AI prediction requires a live ONESOURCE browser session. Open emea1.onesourcetax.com in this browser and log in, then retry."}
        url = _dep_accounts_url(chart_id, "accounts/predictions")
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, headers=_lonestar_headers(session), json={"code": account_codes})
            print(f"[predict-sync] HTTP {resp.status_code} | {resp.text[:150]}")
            if resp.status_code == 200:
                return resp.json()
            return {"error": f"HTTP {resp.status_code}", "detail": resp.text[:300]}
    except Exception as e:
        return {"error": str(e)}


async def onesource_predict_account_hierarchy_job(chart_id: str) -> dict:
    """Trigger async AI hierarchy prediction job for all unmapped accounts (up to 10K).
    Uses the internal ONESOURCE UI endpoint — requires ONESOURCE open in the same browser.
    REQUIRES confirmation."""
    try:
        import request_context
        session = request_context.browser_session_cookie
        if not session:
            return {"error": "AI prediction requires a live ONESOURCE browser session. Open emea1.onesourcetax.com in this browser and log in, then retry."}
        url = _dep_accounts_url(chart_id, "accounts/predictions/job")
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, headers=_lonestar_headers(session))
            print(f"[predict-job] HTTP {resp.status_code} | {resp.text[:150]}")
            if resp.status_code in (200, 202):
                return resp.json()
            return {"error": f"HTTP {resp.status_code}", "detail": resp.text[:300]}
    except Exception as e:
        return {"error": str(e)}


async def onesource_approve_account_hierarchy(chart_id: str, account_code: str) -> dict:
    """Approve AI-assigned financial hierarchy mapping for an account. REQUIRES confirmation."""
    try:
        token = await _get_accounts_token()
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f"{_coa_base()}/{chart_id}/accounts/{account_code}/approve-hierarchy", headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_account_rollups() -> dict:
    """List all account rollups on the ONESOURCE platform."""
    try:
        token = await _get_accounts_token()
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{_coa_base()}/account-rollup", headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_create_account_rollup(name: str, description: str = "") -> dict:
    """Create a new account rollup. REQUIRES confirmation."""
    try:
        token = await _get_accounts_token()
        body = {"name": name}
        if description:
            body["description"] = description
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(f"{_coa_base()}/account-rollup", headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"}, json=body)
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


async def onesource_get_rollup_nodes(rollup_id: str) -> dict:
    """Get nodes in an account rollup."""
    try:
        token = await _get_accounts_token()
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{_coa_base()}/account-rollup/{rollup_id}/nodes", headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


# ── Data Intelligence / Predictive Mapping ────────────────────────────────────

def _di_base() -> str:
    """Data Intelligence API base — a genuinely global (non-regional) endpoint, but now routed
    through the shared resolver (2026-08-11) so it is visible in the tenant-resolution audit and
    can be overridden per tenant via a `data_intelligence_base_url` key if that ever proves
    wrong, instead of being an invisible hardcoded string."""
    import tenant_config as _tc
    return _tc.resolve_service_base("data_intelligence") + "/data-intelligence/financial-hierarchies"

async def onesource_predict_financial_hierarchy(account_names: list, predictions: int = 3, minimum_confidence: float = 0.0) -> dict:
    """AI prediction of financial hierarchy classification from account names.
    Uses the Data Intelligence Predictive Mapping API (Bearer token, global endpoint).
    account_names: list of account name strings to predict hierarchy for.
    predictions: max predictions per name (default 3).
    minimum_confidence: 0.0-1.0 threshold (default 0.0 = return all)."""
    try:
        token = await _get_oct_token()
        body = {"data": account_names, "predictions": predictions, "minimum_confidence": minimum_confidence}
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{_di_base()}/predict-mapping/v1/",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"},
                json=body
            )
            print(f"[di-predict] HTTP {resp.status_code} | {resp.text[:200]}")
            if resp.status_code == 200:
                return resp.json()
            return {"error": f"HTTP {resp.status_code}", "detail": resp.text[:300]}
    except Exception as e:
        return {"error": str(e)}


async def onesource_financial_hierarchy_feedback(predictions: list, feedback: list) -> dict:
    """Provide feedback on financial hierarchy mapping predictions to improve the AI model."""
    try:
        token = await _get_accounts_token()
        body = {"predictions": predictions, "feedback": feedback}
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(f"{_di_base()}/predict-mapping/v1/feedback", headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"}, json=body)
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


# ── Help & Support Search (EAP) ───────────────────────────────────────────────

async def onesource_search_help(query: str, product: str = "", page: int = 1, page_size: int = 10) -> dict:
    """Search ONESOURCE help and support documentation. EAP endpoint -- may not be enabled on all tenants.
    product filter: 'ONESOURCE Calendar' | 'ONESOURCE DataFlow' | 'ONESOURCE Income Tax' | 'ONESOURCE Platform' | 'ONESOURCE Tax Provision' | 'suite: onesource' for all."""
    try:
        import tenant_config as _tc_local
        oa = _tc_local.get_open_arena()
        token = oa.get("token", "")
        body = {
            "q": query,
            "noOfResultsToSkip": (page - 1) * page_size,
            "noOfResultsToSee": page_size,
        }
        if product:
            body["product"] = product
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                f"{_ref_base()}/help-support/eap/search",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"},
                json=body,
            )
            if resp.status_code in (401, 403):
                return {"error": "help_not_enabled", "message": "ONESOURCE Help & Support Search API (EAP) is not enabled on this tenant. Contact your TR account team to request EAP access."}
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"error": str(e)}


# ── Tool definitions for Claude ───────────────────────────────────────────────

TOOLS = [
    # ── User management ──────────────────────────────────────────────────────
    {
        "name": "onesource_list_users",
        "description": "Discover ONESOURCE users by canonical name, login, email, status, type, last-login, bot, sort and pagination filters. Select recognizable users first; retain returned IDs internally for later actions.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Partial display-name match"},
                "login": {"type": "string"},
                "email": {"type": "string"},
                "status": {"type": "integer", "enum": [0, 1, 2, 3], "description": "0 Disabled, 1 Active, 2 Awaiting registration, 3 Inactive"},
                "type": {"type": "integer", "enum": [0, 1, 2, 3, 4], "description": "Canonical user type"},
                "from": {"type": "string", "format": "date-time", "description": "Canonical last-login lower bound"},
                "to": {"type": "string", "format": "date-time", "description": "Canonical last-login upper bound"},
                "isBotUser": {"type": "boolean"},
                "sortBy": {"type": "string", "description": "e.g. name asc"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 1000, "default": 100},
            },
            "additionalProperties": False,
            "required": [],
        },
    },
    {
        "name": "onesource_create_user",
        "description": "Create a new ONESOURCE user. Required: display_name, email, password. Password policy: min 8 chars, must include 3 of uppercase/lowercase/number/symbol, cannot match login. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "display_name": {"type": "string", "description": "Full name of the user"},
                "email":        {"type": "string", "description": "Email address"},
                "login":        {"type": "string", "description": "Login username (defaults to email if omitted)"},
                "password":     {"type": "string", "description": "Password — min 8 chars, 3 of: upper/lower/number/symbol, cannot match login"},
                "user_type":    {"type": "integer", "description": "0=Regular (default), 1=DataFlow Classic Provider, 2=Audit Manager Provider"},
            },
            "required": ["display_name", "email", "password"],
        },
    },
    {
        "name": "onesource_get_user",
        "description": "Get details for a specific ONESOURCE user by universalId.",
        "input_schema": {
            "type": "object",
            "properties": {"user_id": {"type": "string"}},
            "required": ["user_id"],
        },
    },
    {
        "name": "onesource_update_user",
        "description": "Update a ONESOURCE user — activate/deactivate or rename. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "user_id":      {"type": "string"},
                "active":       {"type": "boolean", "description": "True to activate, False to deactivate"},
                "display_name": {"type": "string"},
            },
            "required": ["user_id"],
        },
    },
    {
        "name": "onesource_list_groups",
        "description": "Discover ONESOURCE user groups by canonical name/comments filters with sort and pagination. Select by recognizable group name; retain the returned group ID internally.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "comments": {"type": "string"},
                "sortBy": {"type": "string"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 1000, "default": 100},
            },
            "additionalProperties": False,
            "required": [],
        },
    },
    {
        "name": "onesource_create_group",
        "description": "Create a new ONESOURCE user group. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name":        {"type": "string"},
                "description": {"type": "string"},
            },
            "required": ["name"],
        },
    },
    {
        "name": "onesource_assign_user_to_group",
        "description": "Add a user to a ONESOURCE group. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "user_id":  {"type": "string"},
                "group_id": {"type": "string"},
            },
            "required": ["user_id", "group_id"],
        },
    },
    {
        "name": "onesource_remove_user_from_group",
        "description": "Remove a user from a ONESOURCE group. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "user_id":  {"type": "string", "description": "User ID (GUID)"},
                "group_id": {"type": "string", "description": "Group ID (GUID)"},
            },
            "required": ["user_id", "group_id"],
        },
    },
    {
        "name": "onesource_update_group_permissions",
        "description": "Assign or remove product permissions for a ONESOURCE group. Path format: /{ProductSsoId}/{ContainerIdentifier}/{PermissionIdentifier}/{ClientId} e.g. /CorporateTax/AccessPermissions/AuthorizedInCorporateTax/123. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "group_id":     {"type": "string", "description": "Group ID (GUID)"},
                "add_paths":    {"type": "array", "items": {"type": "string"}, "description": "Permission paths to add"},
                "remove_paths": {"type": "array", "items": {"type": "string"}, "description": "Permission paths to remove"},
            },
            "required": ["group_id"],
        },
    },
    {
        "name": "onesource_get_group_permissions",
        "description": "Get permissions assigned to a ONESOURCE group for a given product.",
        "input_schema": {
            "type": "object",
            "properties": {
                "group_id":   {"type": "string"},
                "product_id": {"type": "string", "description": "Product SSO ID e.g. CorporateTax"},
                "client_id":  {"type": "integer", "description": "Client ID, defaults to 0 (all clients)"},
            },
            "required": ["group_id", "product_id"],
        },
    },
    {
        "name": "onesource_get_group_users",
        "description": "List users assigned to a ONESOURCE group.",
        "input_schema": {
            "type": "object",
            "properties": {
                "group_id": {"type": "string"},
            },
            "required": ["group_id"],
        },
    },
    {
        "name": "onesource_assign_client_to_group",
        "description": "Assign a ONESOURCE client to a group. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string"},
                "group_id":  {"type": "string"},
            },
            "required": ["client_id", "group_id"],
        },
    },
    {
        "name": "onesource_get_user_permissions",
        "description": "Get permissions for a ONESOURCE user, optionally filtered by product and/or client.",
        "input_schema": {
            "type": "object",
            "properties": {
                "user_id":    {"type": "string"},
                "product_id": {"type": "string"},
                "client_id":  {"type": "string"},
            },
            "required": ["user_id"],
        },
    },
    {
        "name": "onesource_list_products",
        "description": "List all ONESOURCE products available on this tenant. Use to check what's licensed before calling product-specific tools.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    # ── Client management ─────────────────────────────────────────────────────
    {
        "name": "onesource_list_clients",
        "description": "Discover ONESOURCE clients by canonical name, number or status with sort and pagination (requires Client Manager). Select by recognizable name/number; retain the returned client ID internally.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "number": {"type": "string"},
                "status": {"type": "integer", "enum": [0, 1], "description": "0 Inactive, 1 Active"},
                "sortBy": {"type": "string"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 1000, "default": 100},
            },
            "additionalProperties": False,
            "required": [],
        },
    },
    {
        "name": "onesource_create_client",
        "description": "Create a new ONESOURCE client (requires client_manager_enabled). REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name":          {"type": "string"},
                "number":        {"type": "string"},
                "active":        {"type": "boolean", "default": True},
                "custom_values": {"type": "object", "description": "Optional key-value pairs for customValue1–10"},
            },
            "required": ["name", "number"],
        },
    },
    {
        "name": "onesource_get_client",
        "description": "Get details for a specific ONESOURCE client by ID.",
        "input_schema": {
            "type": "object",
            "properties": {"client_id": {"type": "string"}},
            "required": ["client_id"],
        },
    },
    {
        "name": "onesource_update_client",
        "description": "Update a ONESOURCE client. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string"},
                "name":      {"type": "string"},
                "number":    {"type": "string"},
                "active":    {"type": "boolean"},
            },
            "required": ["client_id"],
        },
    },
    # ── Calendar / Due Dates ──────────────────────────────────────────────────
    {
        "name": "onesource_get_due_dates",
        "description": "Get ONESOURCE Calendar due dates with rich filtering by client, entity, status, tax type, and date range.",
        "input_schema": {
            "type": "object",
            "properties": {
                "client_id":     {"type": "string"},
                "entity":        {"type": "string"},
                "status":        {"type": "string"},
                "tax_type":      {"type": "string"},
                "due_date_from": {"type": "string", "description": "yyyy-mm-dd"},
                "due_date_to":   {"type": "string", "description": "yyyy-mm-dd"},
            },
            "required": [],
        },
    },
    {
        "name": "onesource_create_due_date",
        "description": "Create a scheduled due date from an obligation ID in the ONESOURCE Calendar. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "obligation_id":    {"type": "string"},
                "year":             {"type": "integer"},
                "entity":           {"type": "string"},
                "client":           {"type": "string"},
                "assigned_to_user": {"type": "string"},
            },
            "required": ["obligation_id", "year", "entity"],
        },
    },
    {
        "name": "onesource_create_custom_due_date",
        "description": "Create a custom due date (not from a template) in the ONESOURCE Calendar. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "obligation_name":   {"type": "string"},
                "year":              {"type": "integer"},
                "entity":            {"type": "string"},
                "due_date":          {"type": "string", "description": "yyyy-mm-dd"},
                "tax_type":          {"type": "string"},
                "jurisdiction_code": {"type": "string", "default": "GB"},
            },
            "required": ["obligation_name", "year", "entity", "due_date", "tax_type"],
        },
    },
    {
        "name": "onesource_update_due_date",
        "description": "Update a ONESOURCE Calendar due date status, date, comments, or assignment. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "due_date_id":      {"type": "string"},
                "status":           {"type": "string"},
                "due_date":         {"type": "string", "description": "yyyy-mm-dd"},
                "comments":         {"type": "string"},
                "assigned_to_user": {"type": "string"},
            },
            "required": ["due_date_id"],
        },
    },
    {
        "name": "onesource_get_due_date_statuses",
        "description": "Get all available due date statuses from the ONESOURCE Calendar API.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    # ── Documents ─────────────────────────────────────────────────────────────
    {
        "name": "onesource_search_documents",
        "description": "Search documents for a known Calendar, Workflow, DataFlow or other business target. Discover valid fields first. product_id is the exact internal X-LoneStar-ProductId context: derive it from authoritative tenant/product configuration, never guess it or ask the user for an opaque ID; omission returns a context-required result.",
        "input_schema": {
            "type": "object",
            "properties": {
                "product_id": {"type": "string", "description": "Internal X-LoneStar-ProductId context; not user homework"},
                "filters": {
                    "type": "object",
                    "description": "Canonical DocumentSearchFilterDto",
                    "properties": {
                        "customFields": {"type": "array", "items": {"type": "object", "additionalProperties": {"type": "string"}}},
                        "systemFields": {"type": "array", "items": {"type": "object", "additionalProperties": {"type": "string"}}},
                    },
                    "additionalProperties": False,
                },
                "page_size":  {"type": "integer", "default": 20},
                "page":       {"type": "integer", "default": 1},
                "sort":       {"type": "string", "description": "asc:fieldName or dsc:fieldName"},
            },
            "additionalProperties": False,
            "required": [],
        },
    },
    {
        "name": "onesource_get_document",
        "description": "Get metadata for a document selected from search by recognizable filename, description and business metadata. document_id and product_id are internal selections, not user homework; missing product context fails clearly.",
        "input_schema": {
            "type": "object",
            "properties": {
                "document_id": {"type": "string"},
                "product_id":  {"type": "string", "description": "Internal X-LoneStar-ProductId context"},
            },
            "required": ["document_id"],
        },
    },
    {
        "name": "onesource_upload_document_to_calendar",
        "description": "Upload a file to a Calendar due date selected first through Calendar search by recognizable obligation/entity/date. Never ask the user for the due-date ID. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "file_path":     {"type": "string"},
                "document_date": {"type": "string", "format": "date-time", "description": "ISO 8601 document date"},
                "description":   {"type": "string"},
                "due_date_id":   {"type": "string"},
            },
            "required": ["file_path", "document_date", "description", "due_date_id"],
        },
    },
    {
        "name": "onesource_upload_document_to_workflow",
        "description": "Upload a file to a workflow instance selected first by template name/key and business variables. Never ask the user for a workflow UUID. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "file_path":     {"type": "string"},
                "document_date": {"type": "string", "format": "date-time"},
                "description":   {"type": "string"},
                "workflow_id":   {"type": "string"},
            },
            "required": ["file_path", "document_date", "description", "workflow_id"],
        },
    },
    {
        "name": "onesource_upload_document_to_dataflow",
        "description": "Upload a file to a DataFlow request selected first through DataFlow request discovery by recognizable client/entity/template/period metadata. Never ask the user for a request UUID. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "document_date": {"type": "string", "format": "date-time"},
                "description": {"type": "string"},
                "dataflow_request_id": {"type": "string", "description": "Internal selection from DataFlow request discovery"},
            },
            "additionalProperties": False,
            "required": ["file_path", "document_date", "description", "dataflow_request_id"],
        },
    },
    {
        "name": "onesource_download_document",
        "description": "Download binary content for a document selected from search. Returns base64 content with filename/type metadata; never treats binary as JSON. IDs are internal selections and missing product context fails clearly.",
        "input_schema": {
            "type": "object",
            "properties": {
                "document_id": {"type": "string"},
                "product_id": {"type": "string", "description": "Internal X-LoneStar-ProductId context"},
            },
            "additionalProperties": False,
            "required": ["document_id"],
        },
    },
    {
        "name": "onesource_get_document_filters",
        "description": "Discover available custom/system document search fields for the selected business product. product_id is internal X-LoneStar context; omission returns a context-required result rather than guessing.",
        "input_schema": {
            "type": "object",
            "properties": {"product_id": {"type": "string", "description": "Internal X-LoneStar-ProductId context; not user homework"}},
            "additionalProperties": False,
            "required": [],
        },
    },
    # ── OTP ───────────────────────────────────────────────────────────────────
    {
        "name": "otp_list_instances",
        "description": "List all OTP instances available. In firm edition each instance = one client. Returns id and name.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "otp_list_datasets",
        "description": "List OTP (Tax Provision) datasets. Requires OTP credentials on the active tenant.",
        "input_schema": {
            "type": "object",
            "properties": {
                "search":      {"type": "string"},
                "instance_id": {"type": "string"},
                "offset":      {"type": "integer", "description": "Pagination offset (default 0)"},
                "limit":       {"type": "integer", "description": "Page size (default 200)"},
            },
            "required": [],
        },
    },
    {
        "name": "otp_get_provision_summary",
        "description": (
            "Get tax provision summary for an OTP dataset — current tax, deferred tax, total provision. "
            "Wraps the OData TaxProvision endpoint filtered by DatasetId. "
            "entity_id is optional: omit for a full-dataset view, pass a unit ID to filter to one entity."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string"},
                "entity_id":  {"type": "string", "description": "Optional — filter to a specific unit/entity"},
            },
            "required": ["dataset_id"],
        },
    },
    {
        "name": "otp_get_rate_reconciliation",
        "description": (
            "Get effective tax rate (ETR) reconciliation data for an OTP dataset. "
            "Wraps the OData EffectiveTaxRate endpoint filtered by DatasetId. "
            "entity_id is optional: omit for full-dataset, pass a unit ID to filter."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string"},
                "entity_id":  {"type": "string", "description": "Optional — filter to a specific unit/entity"},
            },
            "required": ["dataset_id"],
        },
    },
    # ── OTP Datasets extended ─────────────────────────────────────────────────
    {
        "name": "otp_get_dataset_unit_assignments",
        "description": "Get units active in an OTP dataset.",
        "input_schema": {"type": "object", "properties": {
            "dataset_id": {"type": "string"},
            "offset": {"type": "integer"}, "limit": {"type": "integer"},
        }, "required": ["dataset_id"]},
    },
    {
        "name": "otp_get_dataset_subconsolidation_assignments",
        "description": "Get subconsolidations assigned to an OTP dataset.",
        "input_schema": {"type": "object", "properties": {
            "dataset_id": {"type": "string"},
            "offset": {"type": "integer"}, "limit": {"type": "integer"},
        }, "required": ["dataset_id"]},
    },
    {
        "name": "otp_assign_subconsolidation",
        "description": "Assign a subconsolidation to a dataset. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {"dataset_id": {"type": "string"}, "subconsolidation_id": {"type": "string"}},
            "required": ["dataset_id", "subconsolidation_id"],
        },
    },
    {
        "name": "otp_remove_subconsolidation",
        "description": "Remove a subconsolidation from a dataset. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {"dataset_id": {"type": "string"}, "subconsolidation_id": {"type": "string"}},
            "required": ["dataset_id", "subconsolidation_id"],
        },
    },
    {
        "name": "otp_get_signoff_transitions",
        "description": "Get sign-off workflow transitions for an OTP dataset (read-only — approving requires the OTP UI).",
        "input_schema": {"type": "object", "properties": {
            "dataset_id": {"type": "string"},
            "offset": {"type": "integer"}, "limit": {"type": "integer"},
        }, "required": ["dataset_id"]},
    },
    {
        "name": "otp_get_bridge_profiles",
        "description": "Get bridge profiles configured in an OTP dataset.",
        "input_schema": {"type": "object", "properties": {
            "dataset_id": {"type": "string"},
            "offset": {"type": "integer"}, "limit": {"type": "integer"},
        }, "required": ["dataset_id"]},
    },
    {
        "name": "otp_create_bridge_profile",
        "description": "Add a bridge profile to an OTP dataset. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string"},
                "name": {"type": "string"},
                "params": {"type": "object", "description": "Additional bridge profile parameters"},
            },
            "required": ["dataset_id", "name"],
        },
    },
    {
        "name": "otp_update_bridge_profile",
        "description": "Update a bridge profile in an OTP dataset. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string"},
                "params": {"type": "object", "description": "Bridge profile fields to update"},
            },
            "required": ["dataset_id", "params"],
        },
    },
    {
        "name": "otp_delete_bridge_profile",
        "description": "Remove a bridge profile from an OTP dataset. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {"dataset_id": {"type": "string"}, "bridge_profile_id": {"type": "string"}},
            "required": ["dataset_id", "bridge_profile_id"],
        },
    },
    {
        "name": "otp_run_regen",
        "description": "Run data regeneration on an OTP dataset to refresh all computed values. REQUIRES user confirmation first.",
        "input_schema": {"type": "object", "properties": {"dataset_id": {"type": "string"}, "dry_run": {"type": "boolean", "description": "If true, describe what would happen without executing any writes. Safe for use in shared demo environments.", "default": False}}, "required": ["dataset_id"]},
    },
    # ── OTP Subconsolidations ─────────────────────────────────────────────────
    {
        "name": "otp_list_subconsolidations",
        "description": "List all OTP subconsolidations (instance-wide, not dataset-scoped).",
        "input_schema": {"type": "object", "properties": {
            "offset": {"type": "integer"}, "limit": {"type": "integer"},
        }, "required": []},
    },
    {
        "name": "otp_create_subconsolidation",
        "description": "Create a new OTP subconsolidation. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name":   {"type": "string", "description": "Subconsolidation display name"},
                "code":   {"type": "string", "description": "Short unique code (required by the API)"},
                "params": {"type": "object", "description": "Additional subconsolidation parameters"},
            },
            "required": ["name", "code"],
        },
    },
    {
        "name": "otp_get_subconsolidation_unit_assignments",
        "description": "Get units assigned to an OTP subconsolidation.",
        "input_schema": {"type": "object", "properties": {
            "subconsolidation_id": {"type": "string"},
            "offset": {"type": "integer"}, "limit": {"type": "integer"},
        }, "required": ["subconsolidation_id"]},
    },
    {
        "name": "otp_assign_unit_to_subconsolidation",
        "description": "Assign a unit to an OTP subconsolidation. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {"subconsolidation_id": {"type": "string"}, "unit_id": {"type": "string"}},
            "required": ["subconsolidation_id", "unit_id"],
        },
    },
    {
        "name": "otp_remove_unit_from_subconsolidation",
        "description": "Remove a unit from an OTP subconsolidation. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {"subconsolidation_id": {"type": "string"}, "unit_id": {"type": "string"}},
            "required": ["subconsolidation_id", "unit_id"],
        },
    },
    {
        "name": "otp_bulk_assign_units",
        "description": "Bulk assign multiple units to an OTP subconsolidation. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "subconsolidation_id": {"type": "string"},
                "unit_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["subconsolidation_id", "unit_ids"],
        },
    },
    {
        "name": "otp_bulk_remove_units",
        "description": "Bulk remove multiple units from an OTP subconsolidation. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "subconsolidation_id": {"type": "string"},
                "unit_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["subconsolidation_id", "unit_ids"],
        },
    },
    # ── OTP Units & Access ────────────────────────────────────────────────────
    {
        "name": "otp_list_units",
        "description": "List all OTP units (legal entities within the provision) — instance-wide.",
        "input_schema": {"type": "object", "properties": {
            "offset": {"type": "integer"}, "limit": {"type": "integer"},
        }, "required": []},
    },
    {
        "name": "otp_list_roles",
        "description": "List all OTP access management roles (firm-edition tenants only).",
        "input_schema": {"type": "object", "properties": {
            "offset": {"type": "integer"}, "limit": {"type": "integer"},
        }, "required": []},
    },
    # ── OTP Bridge Import ─────────────────────────────────────────────────────
    {
        "name": "otp_create_bridge_import_job",
        "description": (
            "Step 1 of 2 - create a bridge import job for loading trial balance data into OTP. "
            "This does NOT import anything by itself - you MUST also call otp_upload_bridge_import_file "
            "next, or the job stays idle forever. REQUIRES user confirmation first."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset": {"type": "string", "description": "The dataset NAME/identifier - a string, not the numeric datasetId"},
                "import_level": {"type": "string", "enum": ["Unit", "Subconsolidated", "Consolidated"]},
                "column_count": {"type": "integer", "enum": [4, 6], "description": "The CSV uploaded in step 2 must have exactly this many columns"},
                "import_flags": {"type": "array", "items": {"type": "string"}, "description": "At least one required, e.g. ['importBookTrialBalance']"},
                "import_target": {"type": "string", "description": "Unit code (Unit level) or subconsolidation code (Subconsolidated level); ignored for Consolidated"},
                "bridge_class": {"type": "string", "description": "Required by the API - job is rejected without it"},
                "subclass": {"type": "string", "description": "Required by the API - job is rejected without it"},
                "tag": {"type": "string"},
                "refresh_report_data_on_completion": {"type": "boolean"},
                "dry_run": {"type": "boolean", "description": "If true, describe what would happen without executing any writes. Safe for use in shared demo environments.", "default": False},
            },
            "required": ["dataset", "import_level", "column_count", "import_flags"],
        },
    },
    {
        "name": "otp_upload_bridge_import_file",
        "description": (
            "Step 2 of 2, REQUIRED - upload the trial balance CSV to a bridge import job created "
            "by otp_create_bridge_import_job. This is what actually starts the import; without it "
            "the job stays idle forever. The CSV must have exactly the column_count declared at job "
            "creation (4 or 6). REQUIRES confirmation."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "job_id": {"type": "string"},
                "file_path": {"type": "string", "description": "Local path to the CSV file"},
                "dry_run": {"type": "boolean", "default": False},
            },
            "required": ["job_id", "file_path"],
        },
    },
    {
        "name": "otp_get_bridge_import_status",
        "description": "Get the status of an OTP bridge import job.",
        "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]},
    },
    {
        "name": "otp_get_bridge_import_results",
        "description": "Get the import log and results of a completed OTP bridge import job.",
        "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]},
    },
    # ── OTP Import/Export ─────────────────────────────────────────────────────
    {
        "name": "otp_get_data_types",
        "description": (
            "List OTP ETL data types for a given etl_type. 'Categories' = setup/reference data, "
            "'Data' = provision figures - this is NOT an import-vs-export split, both families "
            "work in both directions. Prefer this over the deprecated otp_get_import_data_types / "
            "otp_get_export_data_types aliases."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"etl_type": {"type": "string", "enum": ["Categories", "Data"]}},
            "required": ["etl_type"],
        },
    },
    {
        "name": "otp_get_import_data_types",
        "description": "DEPRECATED alias for otp_get_data_types('Data') - prefer otp_get_data_types.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "otp_get_export_data_types",
        "description": "DEPRECATED alias for otp_get_data_types('Categories') - prefer otp_get_data_types.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "otp_export_data",
        "description": "Export a single data type from OTP synchronously. export_type is REQUIRED.",
        "input_schema": {
            "type": "object",
            "properties": {
                "data_type": {"type": "string", "description": "Data type key from otp_get_data_types"},
                "dataset_id": {"type": "string"},
                "export_type": {"type": "string", "enum": ["Categories", "Data"], "description": "REQUIRED by the API"},
                "params": {"type": "object", "description": "Additional export parameters"},
            },
            "required": ["data_type", "dataset_id", "export_type"],
        },
    },
    {
        "name": "otp_export_bulk",
        "description": "Export multiple data types from OTP asynchronously. Returns a job ID for polling. export_type is REQUIRED.",
        "input_schema": {
            "type": "object",
            "properties": {
                "data_types": {"type": "array", "items": {"type": "string"}},
                "dataset_id": {"type": "string"},
                "export_type": {"type": "string", "enum": ["Categories", "Data"], "description": "REQUIRED by the API"},
            },
            "required": ["data_types", "dataset_id", "export_type"],
        },
    },
    {
        "name": "otp_get_export_job_status",
        "description": "Get the status of an OTP export job.",
        "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]},
    },
    {
        "name": "otp_get_export_job_results",
        "description": "Get the results of a completed OTP export job.",
        "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]},
    },
    {
        "name": "otp_import_data",
        "description": "Import a single data type into OTP synchronously. import_type is REQUIRED. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "data_type":   {"type": "string", "description": "Data type key from otp_get_data_types"},
                "dataset_id":  {"type": "string"},
                "data": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "string"}},
                    "description": (
                        "Array-of-arrays format: first inner array is the header row "
                        "(column names matching the data type's fields), subsequent arrays are data rows. "
                        "E.g. [[\"UnitCode\",\"Amount\"],[\"UK001\",\"1000000\"]]"
                    ),
                },
                "import_type": {"type": "string", "enum": ["Categories", "Data"], "description": "REQUIRED by the API — use 'Data' for standard imports"},
            },
            "required": ["data_type", "dataset_id", "data", "import_type"],
        },
    },
    {
        "name": "otp_import_bulk",
        "description": "Import multiple data types into OTP asynchronously. import_type is REQUIRED. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "imports": {"type": "array", "items": {"type": "object"}, "description": "List of {dataType, data} objects"},
                "dataset_id": {"type": "string"},
                "import_type": {"type": "string", "enum": ["Categories", "Data"], "description": "REQUIRED by the API"},
            },
            "required": ["imports", "dataset_id", "import_type"],
        },
    },
    {
        "name": "otp_get_import_job_status",
        "description": "Get the status of an OTP import job.",
        "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]},
    },
    {
        "name": "otp_get_import_job_results",
        "description": "Get the results of a completed OTP import job.",
        "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]},
    },
    # ── OTP Instances extended ────────────────────────────────────────────────
    {
        "name": "otp_get_instance_users",
        "description": "Get users belonging to an OTP instance (firm-edition tenants only — not available on corporate tenants).",
        "input_schema": {
            "type": "object",
            "properties": {
                "instance_id": {"type": "string", "description": "Instance ID — uses configured default if omitted"},
                "offset": {"type": "integer"}, "limit": {"type": "integer"},
            },
            "required": [],
        },
    },
    {
        "name": "otp_get_system_parameters",
        "description": "Get OTP system parameters for the current instance (firm-edition tenants only — not available on corporate tenants).",
        "input_schema": {"type": "object", "properties": {
            "instance_id": {"type": "string", "description": "Instance ID — uses configured default if omitted"},
            "offset": {"type": "integer"}, "limit": {"type": "integer"},
        }, "required": []},
    },
    # ── OTP Reports ───────────────────────────────────────────────────────────
    {
        "name": "otp_run_report",
        "description": (
            "Submit a report run request for OTP. Returns uniqueReportId for polling with otp_get_report_status. "
            "Only three report types are available: deferredBalances, endingBalanceSummary, taxProvisionSummary."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "report_type": {
                    "type": "string",
                    "enum": ["deferredBalances", "endingBalanceSummary", "taxProvisionSummary"],
                    "description": "Report type — exactly one of the three available OTP report names",
                },
                "dataset_id": {"type": "string"},
                "params": {
                    "type": "object",
                    "description": (
                        "Additional report parameters. reportLevel is required: "
                        "enum ['Consolidated','Subconsolidation','Unit']"
                    ),
                    "properties": {
                        "reportLevel": {
                            "type": "string",
                            "enum": ["Consolidated", "Subconsolidation", "Unit"],
                        },
                    },
                },
            },
            "required": ["report_type", "dataset_id"],
        },
    },
    {
        "name": "otp_get_report_status",
        "description": "Get status of an OTP report run request.",
        "input_schema": {"type": "object", "properties": {"report_id": {"type": "string"}}, "required": ["report_id"]},
    },
    {
        "name": "otp_get_report_data",
        "description": "Get the completed OTP report data as JSON.",
        "input_schema": {"type": "object", "properties": {"report_id": {"type": "string"}}, "required": ["report_id"]},
    },
    # ── Platform Admin — extended groups/clients/locations ───────────────────
    {
        "name": "onesource_get_group",
        "description": "Get details for a specific ONESOURCE group by ID.",
        "input_schema": {
            "type": "object",
            "properties": {"group_id": {"type": "string"}},
            "required": ["group_id"],
        },
    },
    {
        "name": "onesource_update_group",
        "description": "Update a ONESOURCE group name or description. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "group_id":    {"type": "string"},
                "name":        {"type": "string"},
                "description": {"type": "string"},
            },
            "required": ["group_id"],
        },
    },
    {
        "name": "onesource_delete_group",
        "description": "Permanently delete a ONESOURCE group. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {"group_id": {"type": "string"}},
            "required": ["group_id"],
        },
    },
    {
        "name": "onesource_delete_client",
        "description": "Permanently delete a ONESOURCE client. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {"client_id": {"type": "string"}},
            "required": ["client_id"],
        },
    },
    {
        "name": "onesource_get_client_mappings",
        "description": "Get product mapping configuration for a ONESOURCE client (ssoAppId, accountNumber, dataCenterId etc.).",
        "input_schema": {
            "type": "object",
            "properties": {"client_id": {"type": "string"}},
            "required": ["client_id"],
        },
    },
    {
        "name": "onesource_list_locations",
        "description": "List all locations configured in the ONESOURCE customer account.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    # ── Access Control API ────────────────────────────────────────────────────
    {
        "name": "onesource_get_client_assigned_groups",
        "description": "Get groups currently assigned to a ONESOURCE client.",
        "input_schema": {
            "type": "object",
            "properties": {"client_id": {"type": "string"}},
            "required": ["client_id"],
        },
    },
    {
        "name": "onesource_get_client_unassigned_groups",
        "description": "Get groups not yet assigned to a ONESOURCE client (to see what can be added).",
        "input_schema": {
            "type": "object",
            "properties": {"client_id": {"type": "string"}},
            "required": ["client_id"],
        },
    },
    {
        "name": "onesource_get_client_assigned_users",
        "description": "Get users currently assigned to a ONESOURCE client.",
        "input_schema": {
            "type": "object",
            "properties": {"client_id": {"type": "string"}},
            "required": ["client_id"],
        },
    },
    {
        "name": "onesource_get_client_unassigned_users",
        "description": "Get users not yet assigned to a ONESOURCE client.",
        "input_schema": {
            "type": "object",
            "properties": {"client_id": {"type": "string"}},
            "required": ["client_id"],
        },
    },
    {
        "name": "onesource_get_group_assigned_clients",
        "description": "Get clients currently assigned to a ONESOURCE group.",
        "input_schema": {
            "type": "object",
            "properties": {"group_id": {"type": "string"}},
            "required": ["group_id"],
        },
    },
    {
        "name": "onesource_get_group_unassigned_clients",
        "description": "Get clients not yet assigned to a ONESOURCE group.",
        "input_schema": {
            "type": "object",
            "properties": {"group_id": {"type": "string"}},
            "required": ["group_id"],
        },
    },
    {
        "name": "onesource_get_group_assigned_users",
        "description": "Get users currently assigned to a ONESOURCE group.",
        "input_schema": {
            "type": "object",
            "properties": {"group_id": {"type": "string"}},
            "required": ["group_id"],
        },
    },
    {
        "name": "onesource_get_group_unassigned_users",
        "description": "Get users not yet assigned to a ONESOURCE group.",
        "input_schema": {
            "type": "object",
            "properties": {"group_id": {"type": "string"}},
            "required": ["group_id"],
        },
    },
    {
        "name": "onesource_get_group_permissions",
        "description": "Get permissions assigned to a ONESOURCE group for a given product and client.",
        "input_schema": {
            "type": "object",
            "properties": {
                "group_id":   {"type": "string"},
                "product_id": {"type": "string"},
                "client_id":  {"type": "integer", "default": 0, "description": "Client ID (0 for non-client tenants)"},
            },
            "required": ["group_id", "product_id"],
        },
    },
    {
        "name": "onesource_update_group_permissions",
        "description": "Add or remove permissions for a ONESOURCE group. operations is a list of {op, permissionId, clientId} objects. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "group_id":   {"type": "string"},
                "operations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "op":           {"type": "string", "enum": ["add", "remove"]},
                            "permissionId": {"type": "string"},
                            "clientId":     {"type": "integer"},
                        },
                    },
                    "description": "List of permission patch operations",
                },
            },
            "required": ["group_id", "operations"],
        },
    },
    {
        "name": "onesource_remove_user_from_group",
        "description": "Remove a user from a ONESOURCE group. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "user_id":  {"type": "string"},
                "group_id": {"type": "string"},
            },
            "required": ["user_id", "group_id"],
        },
    },
    {
        "name": "onesource_remove_client_from_group",
        "description": "Remove a client from a ONESOURCE group. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string"},
                "group_id":  {"type": "string"},
            },
            "required": ["client_id", "group_id"],
        },
    },
    # ── Calendar extended ─────────────────────────────────────────────────────
    {
        "name": "onesource_get_due_date",
        "description": "Get a single ONESOURCE Calendar due date by ID.",
        "input_schema": {
            "type": "object",
            "properties": {"due_date_id": {"type": "string"}},
            "required": ["due_date_id"],
        },
    },
    {
        "name": "onesource_get_due_date_filter_values",
        "description": "Get distinct filter values for a Calendar field to power dropdowns (e.g. fieldId='Entity', 'TaxType', 'Status').",
        "input_schema": {
            "type": "object",
            "properties": {"field_id": {"type": "string", "description": "Field ID e.g. Entity, TaxType, Status, Jurisdiction"}},
            "required": ["field_id"],
        },
    },
    {
        "name": "onesource_get_calendar_fields",
        "description": "Get all custom (and optionally system) fields configured in the ONESOURCE Calendar module.",
        "input_schema": {
            "type": "object",
            "properties": {"show_system_fields": {"type": "boolean", "default": False}},
            "required": [],
        },
    },
    {
        "name": "onesource_delete_due_date",
        "description": "Delete a ONESOURCE Calendar due date. REQUIRES user confirmation first.",
        "input_schema": {
            "type": "object",
            "properties": {"due_date_id": {"type": "string"}},
            "required": ["due_date_id"],
        },
    },
    # ── Authorities ───────────────────────────────────────────────────────────
    {
        "name": "onesource_list_authorities",
        "description": "List ONESOURCE tax authorities, optionally filtered by jurisdiction type, domain type, or name. Authorities define the regulatory bodies for Calendar obligations.",
        "input_schema": {
            "type": "object",
            "properties": {
                "jurisdiction_type": {"type": "string", "description": "e.g. Country, State"},
                "domain_type":       {"type": "string", "description": "e.g. CorporateTax, VAT"},
                "name":              {"type": "string", "description": "Partial name filter"},
                "offset":            {"type": "integer", "default": 0},
                "limit":             {"type": "integer", "default": 100},
            },
            "required": [],
        },
    },
    # ── Compound: provision from Companies House ──────────────────────────────
    {
        "name": "onesource_provision_entity_from_ch",
        "description": (
            "Provisions a ONESOURCE entity from Companies House data in one call. "
            "Looks up the company, creates the entity in ONESOURCE Common Entities API "
            "(name, incorporation date, SIC, year end, country pre-populated from CH), "
            "downloads the Certificate of Incorporation and latest accounts, "
            "uploads both to ONESOURCE Documents, and creates standard Calendar due dates "
            "(CT Return, CT Payment QIP1, Companies House filing). "
            "Use when asked to 'set up [company] in ONESOURCE', 'create entity for [CH number]', "
            "or 'onboard [company name]'. "
            "entity_code is a short unique identifier (e.g. 'ACME-UK-001'). "
            "Resolves any selected Client Manager client into supported request headers; never ask "
            "the user for a client ID. REQUIRES user confirmation first."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ch_registration_number": {
                    "type": "string",
                    "description": "Companies House registration number, e.g. '05187330'",
                },
                "entity_code": {
                    "type": "string",
                    "description": "Short unique code for the entity, e.g. 'ACME-UK-001'",
                },
            },
            "required": ["ch_registration_number", "entity_code"],
        },
    },
    # ── Workflow API ──────────────────────────────────────────────────────────
    {
        "name": "onesource_search_workflow_instances",
        "description": "Search workflow instances with canonical fields. Start with template name/key and business variables; returned template/instance IDs are internal selections, never user homework. All filters are optional for discovery.",
        "input_schema": {
            "type": "object",
            "properties": {
                "workflowTemplateId": {"type": "string", "description": "Internal ID; prefer name/key for user-led discovery"},
                "workflowTemplateKey": {"type": "string"},
                "workflowTemplateName": {"type": "string"},
                "createdDate": {"type": "string", "format": "date-time"},
                "createdDateGteq": {"type": "string", "format": "date-time"},
                "createdDateLteq": {"type": "string", "format": "date-time"},
                "workflowCompleteDate": {"type": "string", "format": "date-time"},
                "workflowCompleteDateGteq": {"type": "string", "format": "date-time"},
                "workflowCompleteDateLteq": {"type": "string", "format": "date-time"},
                "state": {"type": "string"},
                "variables": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "operator": {"type": "integer", "enum": [0, 1, 2, 3, 4, 5]}, "value": {}}, "additionalProperties": False}},
                "limit": {"type": "integer", "minimum": 0, "maximum": 100, "default": 25},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            },
            "additionalProperties": False,
            "required": [],
        },
    },
    {
        "name": "onesource_search_workflow_tasks",
        "description": "Search workflow tasks with canonical fields. Discover the workflow by template key/name and business variables, then carry instance/task IDs internally; never ask the user for UUIDs. All filters are optional.",
        "input_schema": {
            "type": "object",
            "properties": {
                "workflowInstanceId": {"type": "string", "description": "Internal selection from workflow-instance search"},
                "workflowInstanceIdIn": {"type": "array", "items": {"type": "string"}},
                "workflowTemplateId": {"type": "string", "description": "Internal ID; prefer template key for discovery"},
                "workflowTemplateKey": {"type": "string"},
                "assignedUser": {"type": "string"},
                "dueDate": {"type": "string", "format": "date-time"},
                "dueDateLt": {"type": "string", "format": "date-time"},
                "dueDateGt": {"type": "string", "format": "date-time"},
                "state": {"type": "string"},
                "variables": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "operator": {"type": "integer", "enum": [0, 1, 2, 3, 4, 5]}, "value": {}}, "additionalProperties": False}},
                "limit": {"type": "integer", "minimum": 0, "maximum": 100, "default": 25},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            },
            "additionalProperties": False,
            "required": [],
        },
    },
    # ── Financial Hierarchy API ───────────────────────────────────────────────
    {"name": "onesource_get_financial_hierarchy_nodes", "description": "Get all financial hierarchy nodes in ONESOURCE.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}}, "required": []}},
    {"name": "onesource_get_financial_hierarchy_branches", "description": "Get all financial hierarchy branches (full 4-level paths).", "input_schema": {"type": "object", "properties": {"offset": {"type": "integer"}, "limit": {"type": "integer"}}, "required": []}},
    {"name": "onesource_create_financial_hierarchy_node", "description": "Create a custom Level4 financial hierarchy node. REQUIRES CONFIRMATION.", "input_schema": {"type": "object", "properties": {"parent_id": {"type": "string"}, "name": {"type": "string"}, "code": {"type": "string"}}, "required": ["parent_id", "name"]}},
    {"name": "onesource_update_financial_hierarchy_node", "description": "Update a financial hierarchy node. REQUIRES CONFIRMATION.", "input_schema": {"type": "object", "properties": {"node_id": {"type": "string"}, "name": {"type": "string"}, "code": {"type": "string"}}, "required": ["node_id"]}},
    # ── Currencies & Jurisdictions ────────────────────────────────────────────
    {"name": "onesource_get_currencies", "description": "Get all currencies configured in ONESOURCE.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}}, "required": []}},
    {"name": "onesource_get_jurisdictions", "description": "Get all jurisdictions in ONESOURCE.", "input_schema": {"type": "object", "properties": {"filter": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}}, "required": []}},
    {"name": "onesource_update_jurisdiction", "description": "Update a jurisdiction alternate name or related apps. REQUIRES CONFIRMATION.", "input_schema": {"type": "object", "properties": {"jurisdiction_id": {"type": "string"}, "alternate_name": {"type": "string"}, "related_apps": {"type": "array", "items": {"type": "string"}}}, "required": ["jurisdiction_id"]}},
    # ── Common Accounts Service ───────────────────────────────────────────────
    {"name": "onesource_get_charts_of_accounts", "description": "List all platform charts of accounts.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "onesource_create_chart_of_accounts", "description": "Create a new platform-level Chart of Accounts in the Common Accounts Service. chart_type: SOURCE or MASTER. accounting_convention: DEBIT_CREDIT or NATURAL_SIGN. REQUIRES CONFIRMATION.", "input_schema": {"type": "object", "properties": {"name": {"type": "string", "description": "Name of the chart of accounts"}, "chart_type": {"type": "string", "enum": ["SOURCE", "MASTER"], "description": "SOURCE for source COA, MASTER for master COA"}, "accounting_convention": {"type": "string", "enum": ["DEBIT_CREDIT", "NATURAL_SIGN"], "description": "Accounting convention for the chart"}, "description": {"type": "string"}}, "required": ["name", "chart_type", "accounting_convention"]}},
    {"name": "onesource_get_chart_of_accounts", "description": "Get a specific platform chart of accounts by ID.", "input_schema": {"type": "object", "properties": {"chart_id": {"type": "string"}}, "required": ["chart_id"]}},
    {"name": "onesource_get_chart_accounts", "description": "Get accounts within a platform chart of accounts.", "input_schema": {"type": "object", "properties": {"chart_id": {"type": "string"}, "filter": {"type": "string"}, "top": {"type": "integer"}}, "required": ["chart_id"]}},
    {"name": "onesource_create_chart_accounts", "description": "Add accounts to a platform chart of accounts. REQUIRES CONFIRMATION.", "input_schema": {"type": "object", "properties": {"chart_id": {"type": "string"}, "accounts": {"type": "array", "items": {"type": "object"}}}, "required": ["chart_id", "accounts"]}},
    {"name": "onesource_bulk_import_chart_accounts", "description": "Bulk import accounts into a platform chart of accounts. When called after a file upload, pass chart_id and parse_id — do NOT pass accounts list. REQUIRES CONFIRMATION.", "input_schema": {"type": "object", "properties": {"chart_id": {"type": "string", "description": "Chart of accounts ID"}, "parse_id": {"type": "string", "description": "parse_id returned by the file upload — use this instead of accounts list"}, "accounts": {"type": "array", "items": {"type": "object"}, "description": "Only provide if NOT using parse_id"}}, "required": ["chart_id"]}},
    {"name": "onesource_predict_account_hierarchy", "description": "AI-predict financial hierarchy for account codes (max 100 synchronous). Returns hierarchy predictions.", "input_schema": {"type": "object", "properties": {"chart_id": {"type": "string"}, "account_codes": {"type": "array", "items": {"type": "string"}}}, "required": ["chart_id", "account_codes"]}},
    {"name": "onesource_predict_account_hierarchy_job", "description": "Async AI hierarchy predictions for all unmapped accounts in a chart (max 10K). REQUIRES CONFIRMATION.", "input_schema": {"type": "object", "properties": {"chart_id": {"type": "string"}}, "required": ["chart_id"]}},
    {"name": "onesource_approve_account_hierarchy", "description": "Approve AI-assigned financial hierarchy mapping for an account. REQUIRES CONFIRMATION.", "input_schema": {"type": "object", "properties": {"chart_id": {"type": "string"}, "account_code": {"type": "string"}}, "required": ["chart_id", "account_code"]}},
    {"name": "onesource_get_account_rollups", "description": "List all account rollups on the ONESOURCE platform.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "onesource_create_account_rollup", "description": "Create a new account rollup. REQUIRES CONFIRMATION.", "input_schema": {"type": "object", "properties": {"name": {"type": "string"}, "description": {"type": "string"}}, "required": ["name"]}},
    {"name": "onesource_get_rollup_nodes", "description": "Get nodes in an account rollup.", "input_schema": {"type": "object", "properties": {"rollup_id": {"type": "string"}}, "required": ["rollup_id"]}},
    # ── Data Intelligence / Predictive Mapping ────────────────────────────────
    {"name": "onesource_predict_financial_hierarchy", "description": "AI prediction of financial hierarchy (level 1/2/3) from account names. Uses Data Intelligence API — no session cookie needed, works with machine app token. Pass account names as strings, get back hierarchy predictions with confidence scores.", "input_schema": {"type": "object", "properties": {"account_names": {"type": "array", "items": {"type": "string"}}, "predictions": {"type": "integer", "description": "Max predictions per name (default 3)"}, "minimum_confidence": {"type": "number", "description": "Confidence threshold 0.0-1.0 (default 0.0)"}}, "required": ["account_names"]}},
    {"name": "onesource_financial_hierarchy_feedback", "description": "Provide feedback on AI hierarchy mapping predictions to improve the model.", "input_schema": {"type": "object", "properties": {"predictions": {"type": "array"}, "feedback": {"type": "array"}}, "required": ["predictions", "feedback"]}},
    # ── Help & Support Search (EAP) ───────────────────────────────────────────
    {"name": "onesource_search_help", "description": "Search ONESOURCE help documentation (EAP). product: 'ONESOURCE Tax Provision' | 'ONESOURCE Calendar' | 'ONESOURCE DataFlow' etc.", "input_schema": {"type": "object", "properties": {"query": {"type": "string"}, "product": {"type": "string"}, "page": {"type": "integer"}, "page_size": {"type": "integer"}}, "required": ["query"]}},
]


def _translate_tool_args(args: dict, translations: dict[str, str]) -> dict:
    """Translate model-visible canonical wire names to Python-safe implementation names."""
    return {translations.get(key, key): value for key, value in args.items()}


HANDLERS = {
    "onesource_list_users":                  lambda args: onesource_list_users(**_translate_tool_args(args, {"type": "user_type", "from": "last_login_from", "to": "last_login_to", "isBotUser": "is_bot_user", "sortBy": "sort_by"})),
    "onesource_create_user":                 lambda args: onesource_create_user(**args),
    "onesource_get_user":                    lambda args: onesource_get_user(**args),
    "onesource_update_user":                 lambda args: onesource_update_user(**args),
    "onesource_list_groups":                 lambda args: onesource_list_groups(**_translate_tool_args(args, {"sortBy": "sort_by"})),
    "onesource_create_group":                lambda args: onesource_create_group(**args),
    "onesource_assign_user_to_group":        lambda args: onesource_assign_user_to_group(**args),
    "onesource_remove_user_from_group":      lambda args: onesource_remove_user_from_group(**args),
    "onesource_assign_client_to_group":      lambda args: onesource_assign_client_to_group(**args),
    "onesource_update_group_permissions":    lambda args: onesource_update_group_permissions(**args),
    "onesource_get_group_permissions":       lambda args: onesource_get_group_permissions(**args),
    "onesource_get_group_users":             lambda args: onesource_get_group_users(**args),
    "onesource_get_user_permissions":        lambda args: onesource_get_user_permissions(**args),
    "onesource_list_products":               lambda args: onesource_list_products(**args),
    "onesource_list_clients":                lambda args: onesource_list_clients(**_translate_tool_args(args, {"sortBy": "sort_by"})),
    "onesource_create_client":               lambda args: onesource_create_client(**args),
    "onesource_get_client":                  lambda args: onesource_get_client(**args),
    "onesource_update_client":               lambda args: onesource_update_client(**args),
    "onesource_get_due_dates":               lambda args: onesource_get_due_dates(**args),
    "onesource_create_due_date":             lambda args: onesource_create_due_date(**args),
    "onesource_create_custom_due_date":      lambda args: onesource_create_custom_due_date(**args),
    "onesource_update_due_date":             lambda args: onesource_update_due_date(**args),
    "onesource_get_due_date_statuses":       lambda args: onesource_get_due_date_statuses(**args),
    "onesource_search_documents":            lambda args: onesource_search_documents(**args),
    "onesource_get_document":                lambda args: onesource_get_document(**args),
    "onesource_upload_document_to_calendar": lambda args: onesource_upload_document_to_calendar(**args),
    "onesource_upload_document_to_workflow": lambda args: onesource_upload_document_to_workflow(**args),
    "onesource_upload_document_to_dataflow": lambda args: onesource_upload_document_to_dataflow(**args),
    "onesource_download_document":           lambda args: onesource_download_document(**args),
    "onesource_get_document_filters":        lambda args: onesource_get_document_filters(**args),
    "otp_list_instances":                         lambda args: otp_list_instances(**args),
    "otp_list_datasets":                          lambda args: otp_list_datasets(**args),
    "otp_get_provision_summary":                  lambda args: otp_get_provision_summary(**args),
    "otp_get_rate_reconciliation":                lambda args: otp_get_rate_reconciliation(**args),
    # OTP Datasets extended
    "otp_get_dataset_unit_assignments":           lambda args: otp_get_dataset_unit_assignments(**args),
    "otp_get_dataset_subconsolidation_assignments": lambda args: otp_get_dataset_subconsolidation_assignments(**args),
    "otp_assign_subconsolidation":                lambda args: otp_assign_subconsolidation(**args),
    "otp_remove_subconsolidation":                lambda args: otp_remove_subconsolidation(**args),
    "otp_get_signoff_transitions":                lambda args: otp_get_signoff_transitions(**args),
    "otp_get_bridge_profiles":                    lambda args: otp_get_bridge_profiles(**args),
    "otp_create_bridge_profile":                  lambda args: otp_create_bridge_profile(**args),
    "otp_update_bridge_profile":                  lambda args: otp_update_bridge_profile(**args),
    "otp_delete_bridge_profile":                  lambda args: otp_delete_bridge_profile(**args),
    "otp_run_regen":                              lambda args: otp_run_regen(**args),
    # OTP Subconsolidations
    "otp_list_subconsolidations":                 lambda args: otp_list_subconsolidations(**args),
    "otp_create_subconsolidation":                lambda args: otp_create_subconsolidation(**args),
    "otp_get_subconsolidation_unit_assignments":  lambda args: otp_get_subconsolidation_unit_assignments(**args),
    "otp_assign_unit_to_subconsolidation":        lambda args: otp_assign_unit_to_subconsolidation(**args),
    "otp_remove_unit_from_subconsolidation":      lambda args: otp_remove_unit_from_subconsolidation(**args),
    "otp_bulk_assign_units":                      lambda args: otp_bulk_assign_units(**args),
    "otp_bulk_remove_units":                      lambda args: otp_bulk_remove_units(**args),
    # OTP Units & Access
    "otp_list_units":                             lambda args: otp_list_units(**args),
    "otp_list_roles":                             lambda args: otp_list_roles(**args),
    # OTP Bridge Import
    "otp_create_bridge_import_job":               lambda args: otp_create_bridge_import_job(**args),
    "otp_upload_bridge_import_file":              lambda args: otp_upload_bridge_import_file(**args),
    "otp_get_bridge_import_status":               lambda args: otp_get_bridge_import_status(**args),
    "otp_get_bridge_import_results":               lambda args: otp_get_bridge_import_results(**args),
    # OTP Import/Export
    "otp_get_data_types":                         lambda args: otp_get_data_types(**args),
    "otp_get_import_data_types":                  lambda args: otp_get_import_data_types(**args),
    "otp_get_export_data_types":                  lambda args: otp_get_export_data_types(**args),
    "otp_export_data":                            lambda args: otp_export_data(**args),
    "otp_export_bulk":                            lambda args: otp_export_bulk(**args),
    "otp_get_export_job_status":                  lambda args: otp_get_export_job_status(**args),
    "otp_get_export_job_results":                 lambda args: otp_get_export_job_results(**args),
    "otp_import_data":                            lambda args: otp_import_data(**args),
    "otp_import_bulk":                            lambda args: otp_import_bulk(**args),
    "otp_get_import_job_status":                  lambda args: otp_get_import_job_status(**args),
    "otp_get_import_job_results":                 lambda args: otp_get_import_job_results(**args),
    # OTP Instances extended
    "otp_get_instance_users":                     lambda args: otp_get_instance_users(**args),
    "otp_get_system_parameters":                  lambda args: otp_get_system_parameters(**args),
    # OTP Reports
    "otp_run_report":                             lambda args: otp_run_report(**args),
    "otp_get_report_status":                      lambda args: otp_get_report_status(**args),
    "otp_get_report_data":                        lambda args: otp_get_report_data(**args),
    "onesource_provision_entity_from_ch":         lambda args: onesource_provision_entity_from_ch(**args),
    # Admin extended
    "onesource_get_group":                        lambda args: onesource_get_group(**args),
    "onesource_update_group":                     lambda args: onesource_update_group(**args),
    "onesource_delete_group":                     lambda args: onesource_delete_group(**args),
    "onesource_delete_client":                    lambda args: onesource_delete_client(**args),
    "onesource_get_client_mappings":              lambda args: onesource_get_client_mappings(**args),
    "onesource_list_locations":                   lambda args: onesource_list_locations(**args),
    # Access Control
    "onesource_get_client_assigned_groups":       lambda args: onesource_get_client_assigned_groups(**args),
    "onesource_get_client_unassigned_groups":     lambda args: onesource_get_client_unassigned_groups(**args),
    "onesource_get_client_assigned_users":        lambda args: onesource_get_client_assigned_users(**args),
    "onesource_get_client_unassigned_users":      lambda args: onesource_get_client_unassigned_users(**args),
    "onesource_get_group_assigned_clients":       lambda args: onesource_get_group_assigned_clients(**args),
    "onesource_get_group_unassigned_clients":     lambda args: onesource_get_group_unassigned_clients(**args),
    "onesource_get_group_assigned_users":         lambda args: onesource_get_group_assigned_users(**args),
    "onesource_get_group_unassigned_users":       lambda args: onesource_get_group_unassigned_users(**args),
    "onesource_get_group_permissions":            lambda args: onesource_get_group_permissions(**args),
    "onesource_update_group_permissions":         lambda args: onesource_update_group_permissions(**args),
    "onesource_remove_user_from_group":           lambda args: onesource_remove_user_from_group(**args),
    "onesource_remove_client_from_group":         lambda args: onesource_remove_client_from_group(**args),
    # Calendar extended
    "onesource_get_due_date":                     lambda args: onesource_get_due_date(**args),
    "onesource_get_due_date_filter_values":       lambda args: onesource_get_due_date_filter_values(**args),
    "onesource_get_calendar_fields":              lambda args: onesource_get_calendar_fields(**args),
    "onesource_delete_due_date":                  lambda args: onesource_delete_due_date(**args),
    # Authorities
    "onesource_list_authorities":                 lambda args: onesource_list_authorities(**args),
    # Workflow API
    "onesource_search_workflow_instances":        lambda args: onesource_search_workflow_instances(**args),
    "onesource_search_workflow_tasks":            lambda args: onesource_search_workflow_tasks(**args),
    # Financial Hierarchy API
    "onesource_get_financial_hierarchy_nodes":    lambda args: onesource_get_financial_hierarchy_nodes(**args),
    "onesource_get_financial_hierarchy_branches": lambda args: onesource_get_financial_hierarchy_branches(**args),
    "onesource_create_financial_hierarchy_node":  lambda args: onesource_create_financial_hierarchy_node(**args),
    "onesource_update_financial_hierarchy_node":  lambda args: onesource_update_financial_hierarchy_node(**args),
    # Currencies & Jurisdictions
    "onesource_get_currencies":                   lambda args: onesource_get_currencies(**args),
    "onesource_get_jurisdictions":                lambda args: onesource_get_jurisdictions(**args),
    "onesource_update_jurisdiction":              lambda args: onesource_update_jurisdiction(**args),
    # Common Accounts Service
    "onesource_get_charts_of_accounts":           lambda args: onesource_get_charts_of_accounts(**args),
    "onesource_create_chart_of_accounts":         lambda args: onesource_create_chart_of_accounts(**args),
    "onesource_get_chart_of_accounts":            lambda args: onesource_get_chart_of_accounts(**args),
    "onesource_get_chart_accounts":               lambda args: onesource_get_chart_accounts(**args),
    "onesource_create_chart_accounts":            lambda args: onesource_create_chart_accounts(**args),
    "onesource_bulk_import_chart_accounts":       lambda args: onesource_bulk_import_chart_accounts(**args),
    "onesource_predict_account_hierarchy":        lambda args: onesource_predict_account_hierarchy(**args),
    "onesource_predict_account_hierarchy_job":    lambda args: onesource_predict_account_hierarchy_job(**args),
    "onesource_approve_account_hierarchy":        lambda args: onesource_approve_account_hierarchy(**args),
    "onesource_get_account_rollups":              lambda args: onesource_get_account_rollups(**args),
    "onesource_create_account_rollup":            lambda args: onesource_create_account_rollup(**args),
    "onesource_get_rollup_nodes":                 lambda args: onesource_get_rollup_nodes(**args),
    # Data Intelligence / Predictive Mapping
    "onesource_predict_financial_hierarchy":      lambda args: onesource_predict_financial_hierarchy(**args),
    "onesource_financial_hierarchy_feedback":     lambda args: onesource_financial_hierarchy_feedback(**args),
    # Help & Support Search (EAP)
    "onesource_search_help":                      lambda args: onesource_search_help(**args),
}
