"""Framework-neutral website experience contract.

The website consumes backend-derived settings/readiness and Platform context. It does
not duplicate onboarding completion, authorization, routing, or capability semantics.
"""
from __future__ import annotations

from typing import Any, Mapping

WEBSITE_CONTRACT_SCHEMA_VERSION = 1

ONBOARDING_STAGES = (
    ("you", "You"),
    ("intelligence", "Intelligence"),
    ("onesource", "ONESOURCE"),
    ("products", "Products"),
    ("optional_connections", "Optional connections"),
    ("ready", "Ready"),
)

_NEXT_STEP_STAGE = {
    "configure_profile": "you",
    "configure_ai_provider": "intelligence",
    "set_default_ai_provider": "intelligence",
    "configure_ai_provider_secret": "intelligence",
    "test_ai_provider": "intelligence",
    "configure_onesource_tenant": "onesource",
    "set_default_onesource_tenant": "onesource",
    "configure_onesource_secret": "onesource",
    "select_products": "products",
    "route_products": "products",
    "complete": "ready",
}

CORE_NAVIGATION = (
    ("workspaces", "Workspaces"),
    ("my_work", "My Work"),
    ("tools", "Tools"),
    ("skills", "Skills"),
    ("workflows", "Workflows"),
    ("dashboards", "Dashboards"),
    ("activity", "Activity"),
)


class WebsiteContractError(ValueError):
    """Raised when a website view attempts to bypass the shared backend contract."""


def _declared_unavailable(*, blocker: str) -> dict[str, Any]:
    """Describe a reserved capability without an ambiguous readiness boolean."""

    return {
        "declared": True,
        "implemented": False,
        "available": False,
        "blocked": True,
        "blockers": [{"code": blocker}],
    }


def _implemented_available() -> dict[str, Any]:
    return {
        "declared": True,
        "implemented": True,
        "available": True,
        "blocked": False,
        "blockers": [],
    }


def onboarding_view(
    readiness: Mapping[str, Any],
    schema: Mapping[str, Any],
) -> dict[str, Any]:
    """Render resumable first-run state from SettingsService facts only."""
    next_required = str(readiness.get("next_required_step") or "")
    if next_required not in _NEXT_STEP_STAGE:
        raise WebsiteContractError(f"unknown backend onboarding step: {next_required!r}")
    current = _NEXT_STEP_STAGE[next_required]
    stage_ids = [item[0] for item in ONBOARDING_STAGES]
    current_index = stage_ids.index(current)

    stages = []
    for index, (stage_id, label) in enumerate(ONBOARDING_STAGES):
        if readiness.get("setup_complete"):
            status = "complete" if stage_id != "ready" else "current"
        elif index < current_index:
            status = "complete"
        elif index == current_index:
            status = "current"
        else:
            status = "upcoming"
        stages.append({"id": stage_id, "label": label, "status": status})

    return {
        "schemaVersion": WEBSITE_CONTRACT_SCHEMA_VERSION,
        "mode": "authenticated" if readiness.get("setup_complete") else "onboarding",
        "setupComplete": bool(readiness.get("setup_complete")),
        "nextRequiredOperation": next_required,
        "currentStage": current,
        "stages": stages,
        "intelligence": {
            "providerTypes": list(schema.get("provider_types") or []),
            "configuredCount": (readiness.get("ai_provider") or {}).get("configured_count", 0),
            "defaultProviderId": (readiness.get("ai_provider") or {}).get("default_provider_id"),
            "connectionStatus": (readiness.get("ai_provider") or {}).get("test_result", "not_tested"),
            "ready": bool((readiness.get("ai_provider") or {}).get("ready")),
            "secretReadable": False,
        },
        "onesource": {
            "tenantCount": (readiness.get("onesource") or {}).get("tenant_count", 0),
            "defaultTenantId": (readiness.get("onesource") or {}).get("default_tenant_id"),
            "ready": bool((readiness.get("onesource") or {}).get("ready")),
            "secretReadable": False,
        },
        "products": {
            "requiredCount": (readiness.get("product_routes") or {}).get("required_count", 0),
            "configuredCount": (readiness.get("product_routes") or {}).get("configured_count", 0),
            "unresolvedRoutes": list(
                (readiness.get("product_routes") or {}).get("unresolved_routes") or []
            ),
            "complete": bool((readiness.get("product_routes") or {}).get("complete")),
        },
        "optionalConnections": {
            "highqOptional": bool((readiness.get("highq") or {}).get("optional", True)),
            "highqReady": bool((readiness.get("highq") or {}).get("ready", True)),
        },
    }


def working_context_view(
    *,
    workspace: str | None = None,
    workspace_kind: str | None = None,
    organisation: str | None = None,
    product: str | None = None,
    client: str | None = None,
    entity: str | None = None,
    tax_process: str | None = None,
    period: str | None = None,
    work_item: str | None = None,
    technical_route: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a workspace-scoped business label without inventing absent values."""
    values = [
        ("workspace", workspace),
        ("organisation", organisation),
        ("client", client),
        ("entity", entity),
        ("taxProcess", tax_process),
        ("period", period),
        ("product", product),
        ("workItem", work_item),
    ]
    visible = [
        {"kind": kind, "value": str(value)}
        for kind, value in values
        if value is not None and str(value).strip()
    ]
    return {
        "display": " · ".join(item["value"] for item in visible),
        "items": visible,
        "hasContext": bool(visible),
        "workspaceKind": workspace_kind,
        "whyThisContext": dict(technical_route or {}),
        "technicalRouteVisibleByDefault": False,
    }


def authenticated_shell(
    readiness: Mapping[str, Any],
    *,
    can_administer: bool,
    persona: str | None = None,
    commander_name: str | None = None,
    working_context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return shell navigation only after backend-derived setup completion."""
    if not readiness.get("setup_complete"):
        raise WebsiteContractError("authenticated shell requires backend-derived setup_complete")
    navigation = [
        {
            "id": item_id,
            "label": label,
            "state": (
                _implemented_available()
                if item_id == "workspaces"
                else _declared_unavailable(blocker="visual_surface_not_implemented")
            ),
        }
        for item_id, label in CORE_NAVIGATION
    ]
    if can_administer:
        navigation.append(
            {
                "id": "administration",
                "label": "Settings & connections",
                "state": _implemented_available(),
            }
        )
    return {
        "schemaVersion": WEBSITE_CONTRACT_SCHEMA_VERSION,
        "navigation": navigation,
        "persona": persona,
        "personaGrantsPermissions": False,
        "commanderName": commander_name,
        "commanderNameGrantsPermissions": False,
        "administrationVisible": bool(can_administer),
        "workingContext": dict(working_context or working_context_view()),
        "globalCapabilities": {
            "search": _declared_unavailable(blocker="search_provider_not_implemented"),
            "notifications": _declared_unavailable(blocker="notification_provider_not_implemented"),
            "activity": _declared_unavailable(blocker="activity_store_not_implemented"),
            "provenance": _declared_unavailable(blocker="provenance_view_not_implemented"),
        },
    }


def website_contract(
    *,
    readiness: Mapping[str, Any],
    schema: Mapping[str, Any],
    can_administer: bool = False,
    persona: str | None = None,
    commander_name: str | None = None,
    working_context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return the single first-run/authenticated website state contract."""
    onboarding = onboarding_view(readiness, schema)
    result = {
        "schemaVersion": WEBSITE_CONTRACT_SCHEMA_VERSION,
        "onboarding": onboarding,
        "profile": {
            "commanderName": commander_name,
            "presentationOnly": True,
            "grantsPermissions": False,
        },
        "settingsContract": str(schema.get("client_contract") or ""),
    }
    if readiness.get("setup_complete"):
        result["shell"] = authenticated_shell(
            readiness,
            can_administer=can_administer,
            persona=persona,
            commander_name=commander_name,
            working_context=working_context,
        )
    else:
        result["shell"] = None
    return result
