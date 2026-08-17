"""Document-grounded ONESOURCE OAuth contract corrections.

Canonical source:
    tr-knowledge/api-specs/platform/ONESOURCE-OAuth2-Authentication.json

The source contract states that multiple values in ``scopes`` are separated by comma
and that Client Manager context is represented by a client scope of the form
``urn:tr:onesourcetax:auth:client:{client_id}``.

Client Manager is a product-context concern, not a tenant-wide switch: products that do
not use Client Manager must continue to request only their product scope.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

CLIENT_SCOPE_PREFIX = "urn:tr:onesourcetax:auth:client:"
SCOPE_SEPARATOR = ","


def compose_scopes(product_scope: str, client_id: str = "") -> str:
    """Compose the documented ONESOURCE OAuth ``scopes`` string."""
    scopes = [str(product_scope).strip()]
    if client_id:
        scopes.append(f"{CLIENT_SCOPE_PREFIX}{str(client_id).strip()}")
    return SCOPE_SEPARATOR.join(scope for scope in scopes if scope)


def resolved_client_manager_context(product: str) -> tuple[str, str]:
    """Return the resolved Client Manager client ID and number for one product.

    Product context is authoritative.  ``not_used`` deliberately returns no client scope;
    ``required`` without a selected client fails closed rather than silently falling back
    to firm/home-account access.  Surface context is accepted only when it explicitly
    carries a Client Manager identifier.
    """
    import request_context

    resolved = request_context.get_resolved_product_context(product)
    if resolved:
        cm = resolved.get("client_manager") or {}
        mode = cm.get("mode", "unknown")
        client = cm.get("client") or {}
        client_id = client.get("id") or cm.get("client_id")
        client_number = client.get("number") or cm.get("client_number")
        if client_id:
            return str(client_id).strip(), str(client_number or "").strip()
        if mode == "not_used":
            return "", ""
        if mode == "required":
            raise RuntimeError(
                f"{product} requires Client Manager context, but no client is selected."
            )

    surface = request_context.get_structured_context()
    surface_cm = surface.get("client_manager") if isinstance(surface.get("client_manager"), dict) else {}
    surface_client = surface.get("client") if isinstance(surface.get("client"), dict) else {}
    client_id = surface_cm.get("client_id") or surface_client.get("client_manager_id")
    client_number = surface_cm.get("client_number") or surface_client.get("client_manager_number")
    return (
        str(client_id).strip() if client_id else "",
        str(client_number).strip() if client_number else "",
    )


def resolved_client_manager_id(product: str) -> str:
    """Return only the resolved Client Manager client ID for compatibility."""
    client_id, _ = resolved_client_manager_context(product)
    return client_id


def product_scopes(product: str, product_scope: str) -> tuple[str, str]:
    """Return ``(scopes, client_id)`` for a product-specific token request."""
    client_id = resolved_client_manager_id(product)
    return compose_scopes(product_scope, client_id), client_id


def install_oct_scope_contract(onesource_module: Any) -> None:
    """Install the source-backed Firm OCT scope composer on the legacy connector."""
    resolve_client_id = onesource_module._oct_client_scope_id

    def _oct_effective_scope(explicit_client_id: str | None = None) -> tuple[str, str]:
        product_scope = onesource_module._cfg()["oct_scope"]
        client_id = resolve_client_id(explicit_client_id)
        return compose_scopes(product_scope, client_id), client_id

    onesource_module._oct_effective_scope = _oct_effective_scope


def _install_simple_product_token(module: Any, *, product: str, function_name: str,
                                  scope_key: str, default_scope: str,
                                  credential_product: str | None = None,
                                  cache_name: str) -> None:
    """Patch a product token helper to add Client Manager scope when resolved.

    This intentionally preserves the connector's current secret-based credential flow;
    client-assertion migration is a separate credential-contract change.
    """
    async def _get_token() -> str:
        now = time.time()
        cfg = module._tc.get_product_tenant(product)
        client_id, client_secret = module._tc.resolve_product_credentials(
            cfg, credential_product or product
        )
        base = cfg.get("base_url", "https://api-emea.onesourcetax.com")
        base_scope = cfg.get(scope_key, default_scope)
        scopes, cm_client_id = product_scopes(product, base_scope)
        cache = getattr(module, cache_name)
        cache_key = (client_id, base, scopes)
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
                    "client_id": client_id,
                    "client_secret": client_secret,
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

    setattr(module, function_name, _get_token)


def install_shared_client_manager_contract(*, dataflow_module: Any, datahub_module: Any,
                                           platform_module: Any, glm_module: Any) -> None:
    """Apply the Client Manager OAuth contract to products that can be client-scoped.

    OTP and OSR are intentionally not patched: their current GXJ product context is not
    Client-Manager-scoped.  Whether a client scope is added for the products below is still
    decided at runtime by each product's resolved context.
    """
    _install_simple_product_token(
        dataflow_module, product="dataflow", function_name="_get_df_token",
        scope_key="dataflow_scope", default_scope="urn:tr:onesource:auth:api:nextgendataflow",
        cache_name="_df_token_cache",
    )
    _install_simple_product_token(
        datahub_module, product="datahub", function_name="_get_dh_token",
        scope_key="datahub_scope", default_scope="urn:tr:onesource:auth:api:datahub",
        cache_name="_dh_token_cache",
    )
    _install_simple_product_token(
        platform_module, product="calendar", function_name="_get_cal_token",
        scope_key="calendar_scope", default_scope="urn:tr:onesource:auth:api:calendar.duedates",
        credential_product="oct", cache_name="_cal_token_cache",
    )

    # GLM currently has no independently confirmed product scope in the repository.  Preserve
    # its existing OCT-scope fallback, but make Client Manager selection product-specific and
    # allow an explicit glm_scope once confirmed/configured.
    if not hasattr(glm_module, "_glm_token_cache"):
        glm_module._glm_token_cache = {}

    async def _get_glm_token() -> str:
        now = time.time()
        cfg = glm_module._tc.get_product_tenant("glm")
        client_id, client_secret = glm_module._tc.resolve_product_credentials(cfg, "glm")
        base = cfg.get("base_url", "https://api.onesourcetax.com")
        base_scope = cfg.get("glm_scope") or cfg.get(
            "oct_scope", "urn:tr:onesource:auth:api:corporatetax"
        )
        scopes, cm_client_id = product_scopes("glm", base_scope)
        cache = glm_module._glm_token_cache
        cache_key = (client_id, base, scopes)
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
                    "client_id": client_id,
                    "client_secret": client_secret,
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

    glm_module._get_oct_token = _get_glm_token
