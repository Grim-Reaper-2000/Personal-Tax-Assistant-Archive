"""Document-grounded ONESOURCE OAuth contract corrections.

This module is intentionally small and isolated so the legacy ONESOURCE connector can
consume corrections from the canonical OAuth OpenAPI contract without duplicating the
large product connector.

Canonical source:
    tr-knowledge/api-specs/platform/ONESOURCE-OAuth2-Authentication.json

The source contract states that multiple values in ``scopes`` are separated by comma
and that Client Manager context is represented by a client scope of the form
``urn:tr:onesourcetax:auth:client:{client_id}``.
"""

from __future__ import annotations

from typing import Any

CLIENT_SCOPE_PREFIX = "urn:tr:onesourcetax:auth:client:"
SCOPE_SEPARATOR = ","


def compose_scopes(product_scope: str, client_id: str = "") -> str:
    """Compose the documented ONESOURCE OAuth ``scopes`` string.

    Keep the product scope exactly as configured for the tenant.  Client Manager adds
    a second scope; it does not replace the product scope and it does not change the OCT
    resource path.
    """
    scopes = [str(product_scope).strip()]
    if client_id:
        scopes.append(f"{CLIENT_SCOPE_PREFIX}{str(client_id).strip()}")
    return SCOPE_SEPARATOR.join(scope for scope in scopes if scope)


def install_oct_scope_contract(onesource_module: Any) -> None:
    """Install the source-backed Firm OCT scope composer on the legacy connector.

    This is deliberately limited to scope composition.  The existing credential flow
    is left untouched until a tenant is configured with the client-assertion material
    required by the published client_credentials contract; changing credential type
    implicitly would break existing configured tenants.
    """
    resolve_client_id = onesource_module._oct_client_scope_id

    def _oct_effective_scope(explicit_client_id: str | None = None) -> tuple[str, str]:
        product_scope = onesource_module._cfg()["oct_scope"]
        client_id = resolve_client_id(explicit_client_id)
        return compose_scopes(product_scope, client_id), client_id

    onesource_module._oct_effective_scope = _oct_effective_scope
