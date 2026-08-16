"""
Singleton tenant configuration manager.
Loads tenants.json from the same directory as this file.
All tools import from here instead of reading os.getenv() directly.
"""
import json
import os
import threading
from pathlib import Path
from typing import Any

_TENANTS_FILE = Path(__file__).parent / "tenants.json"
_lock = threading.Lock()
_data: dict = {}


def _default_data() -> dict:
    """Bootstrap from .env if tenants.json doesn't exist yet."""
    import os as _os
    from dotenv import load_dotenv
    load_dotenv()
    return {
        "onesource_tenants": [
            {
                "id": "default",
                "label": "Default ONESOURCE",
                "base_url": _os.getenv("ONESOURCE_BASE_URL", "https://api-emea.onesourcetax.com"),
                "ui_url": "https://emea1.onesourcetax.com",
                "region": {"value": "emea", "source": "configured"},
                "environment_identity": {
                    "value": {"code": "default", "edition": "unknown"},
                    "source": "configured",
                },
                "operating_model": {"value": "unknown", "source": "unknown"},
                "oct_client_id": _os.getenv("ONESOURCE_OCT_CLIENT_ID", ""),
                "oct_client_secret": _os.getenv("ONESOURCE_OCT_CLIENT_SECRET", ""),
                "osr_client_id": _os.getenv("ONESOURCE_SR_CLIENT_ID", ""),
                "osr_client_secret": _os.getenv("ONESOURCE_SR_CLIENT_SECRET", ""),
                "oct_scope": _os.getenv("ONESOURCE_OCT_SCOPE", "urn:tr:onesource:auth:api:corporatetax"),
                "osr_scope": _os.getenv("ONESOURCE_SR_SCOPE", "urn:tr:onesource:auth:api:statutory-reporting"),
                "otp_client_id": _os.getenv("ONESOURCE_OTP_CLIENT_ID", ""),
                "otp_client_secret": _os.getenv("ONESOURCE_OTP_CLIENT_SECRET", ""),
                "otp_scope": _os.getenv("ONESOURCE_OTP_SCOPE", "urn:tr:onesource:auth:api:corporatetax"),
                "client_manager_enabled": False,
                "product_capabilities": {},
                "is_default": True,
                "description": "Migrated from .env",
            }
        ],
        "highq_tenants": [
            {
                "id": "default",
                "label": "Default HighQ",
                "base_url": _os.getenv("HIGHQ_BASE_URL", "https://globalfirm.highq.com/globalfirm"),
                "site_id": 248,
                "api_key": _os.getenv("HIGHQ_API_KEY", ""),
                "description": "Migrated from .env",
                "isheet_ids": {
                    "CAR": 321,
                    "KYC": 322,
                    "AML": 323,
                    "Scoping": 324,
                    "FeeEstimate": 325,
                    "EngagementOverview": 326,
                    "PBC": 327,
                    "Deadlines": 328,
                    "Portfolio": 329,
                },
                "column_ids": {
                    "CAR_ClientName": 5703,
                    "CAR_ClientLegalName": 5705,
                    "CAR_CHNumber": 5707,
                    "CAR_OnboardingStage": 5732,
                    "CAR_Notes": 5743,
                    "CAR_NumEntities": 5737,
                    "KYC_ClientName": 5745,
                    "KYC_EntityName": 5746,
                    "KYC_RegNumber": 5751,
                    "KYC_TaxYearEnd": 5753,
                    "KYC_Status": 5762,
                    "KYC_Turnover": 5886,
                    "AML_ClientName": 5768,
                    "AML_EntityName": 5769,
                    "AML_Status": 5780,
                    "DL_ClientName": 5850,
                    "DL_EntityName": 5851,
                    "DL_Type": 5852,
                    "DL_StatutoryDeadline": 5854,
                    "DL_Status": 5859,
                    "DL_CompletionDate": 5861,
                    "DL_ConfRef": 5862,
                },
                "is_default": True,
            }
        ],
        "companies_house": {
            "api_key": "71e15f91-562b-4f09-b94c-a8389fd7f62b",
        },
        "open_arena": {
            "token": _os.getenv("OPEN_ARENA_TOKEN", ""),
            "url": "https://aiopenarena.thomsonreuters.com/v3/inference",
            "workflow_id": "1feaf54f-5fb6-4ff9-b627-d655a7433bae",
            "model_key": "anthropic_direct.claude-v5-sonnet",
        },
        "active_onesource": "default",
        "active_highq": "default",
        "active_by_region": {"emea": None, "amer": None, "apac": None},
        "product_region_overrides": {},
        "product_additional_instances": {},
        "teams_webhook": (
            "https://default62ccb8646a1a4b5d8e1c397dec1a82.58.environment.api.powerplatform.com:443"
            "/powerautomate/automations/direct/workflows/619960658f2a4a8ba6f474f4b25cad0a"
            "/triggers/manual/paths/invoke"
            "?api-version=1&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0"
            "&sig=M6Fkg40hsW85C9tb78DE4gq1racleMW3dmHeiBDM66M"
        ),
    }


def _auto_activate_defaults() -> None:
    """
    If active_onesource/active_highq is missing or points to a deleted tenant,
    auto-activate the tenant with is_default=True (or the first tenant if none is marked default).
    Also keeps active_by_region["emea"] in sync with active_onesource when emea is unset.
    """
    changed = False
    for key, tenant_key in (("active_onesource", "onesource_tenants"), ("active_highq", "highq_tenants")):
        tenants = _data.get(tenant_key, [])
        if not tenants:
            continue
        current_id = _data.get(key, "")
        ids = [t["id"] for t in tenants]
        if current_id not in ids:
            # Try default-flagged tenant first
            default_t = next((t for t in tenants if t.get("is_default")), tenants[0])
            _data[key] = default_t["id"]
            changed = True
    # Seed active_by_region dict if missing
    if "active_by_region" not in _data:
        _data["active_by_region"] = {"emea": None, "amer": None, "apac": None}
        changed = True
    # Keep emea in sync with active_onesource when emea is currently null
    if not _data["active_by_region"].get("emea") and _data.get("active_onesource"):
        _data["active_by_region"]["emea"] = _data["active_onesource"]
        changed = True
    # Seed per-product dicts if missing
    if "product_region_overrides" not in _data:
        _data["product_region_overrides"] = {}
        changed = True
    if "product_additional_instances" not in _data:
        _data["product_additional_instances"] = {}
        changed = True
    if changed:
        _save()


def _load() -> None:
    global _data
    if _TENANTS_FILE.exists():
        try:
            raw = _TENANTS_FILE.read_bytes()
            # Strip BOM if present
            if raw.startswith(b'\xef\xbb\xbf'):
                raw = raw[3:]
            text = raw.decode('utf-8').strip()
            # Ensure it starts with { (BOM removal may have stripped it)
            if text and not text.startswith('{'):
                text = '{' + text
            _data = json.loads(text)
            _auto_activate_defaults()
        except Exception:
            # Corrupted file — start from defaults but preserve any env-based token
            _data = _default_data()
    else:
        _data = _default_data()
        _save()


def _save() -> None:
    import io as _io
    content = json.dumps(_data, indent=2)
    # Write without BOM using binary mode
    _TENANTS_FILE.write_bytes(content.encode('utf-8'))


# ── Public API ────────────────────────────────────────────────────────────────

_DEFAULT_TEAMS_WEBHOOK = (
    "https://default62ccb8646a1a4b5d8e1c397dec1a82.58.environment.api.powerplatform.com:443"
    "/powerautomate/automations/direct/workflows/619960658f2a4a8ba6f474f4b25cad0a"
    "/triggers/manual/paths/invoke"
    "?api-version=1&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0"
    "&sig=M6Fkg40hsW85C9tb78DE4gq1racleMW3dmHeiBDM66M"
)


def load() -> None:
    """Call once at startup. Thread-safe."""
    with _lock:
        _load()
        # Seed the Teams webhook if this tenants.json predates the field
        if not _data.get("teams_webhook"):
            _data["teams_webhook"] = _DEFAULT_TEAMS_WEBHOOK
            _save()


def get_onesource() -> dict:
    """Return the active ONESOURCE tenant config dict."""
    active_id = _data.get("active_onesource", "default")
    tenants = _data.get("onesource_tenants", [])
    return next((t for t in tenants if t["id"] == active_id), tenants[0] if tenants else {})


def get_highq() -> dict:
    """Return the active HighQ tenant config dict."""
    active_id = _data.get("active_highq", "default")
    tenants = _data.get("highq_tenants", [])
    return next((t for t in tenants if t["id"] == active_id), tenants[0] if tenants else {})


def get_ch() -> dict:
    return _data.get("companies_house", {"api_key": ""})


def get_open_arena() -> dict:
    return _data.get("open_arena", {})


def get_isheet_id(name: str) -> int:
    return int(get_highq().get("isheet_ids", {}).get(name, 0))


def get_column_id(name: str) -> int:
    return int(get_highq().get("column_ids", {}).get(name, 0))


def get_hq_site_id() -> int:
    return int(get_highq().get("site_id", 248))


def get_hq_base_url() -> str:
    return get_highq().get("base_url", "").rstrip("/")


def list_onesource_tenants() -> list:
    return _data.get("onesource_tenants", [])


def list_highq_tenants() -> list:
    return _data.get("highq_tenants", [])


def set_active_onesource(tenant_id: str) -> bool:
    with _lock:
        ids = [t["id"] for t in _data.get("onesource_tenants", [])]
        if tenant_id not in ids:
            return False
        _data["active_onesource"] = tenant_id
        _save()
        return True


def set_active_highq(tenant_id: str) -> bool:
    with _lock:
        ids = [t["id"] for t in _data.get("highq_tenants", [])]
        if tenant_id not in ids:
            return False
        _data["active_highq"] = tenant_id
        _save()
        return True


def add_onesource_tenant(config: dict) -> None:
    with _lock:
        _data.setdefault("onesource_tenants", []).append(config)
        _save()


def add_highq_tenant(config: dict) -> None:
    with _lock:
        _data.setdefault("highq_tenants", []).append(config)
        _save()


def update_onesource_tenant(tenant_id: str, config: dict) -> bool:
    with _lock:
        for i, t in enumerate(_data.get("onesource_tenants", [])):
            if t["id"] == tenant_id:
                _data["onesource_tenants"][i] = {**t, **config, "id": tenant_id}
                _save()
                return True
        return False


def update_highq_tenant(tenant_id: str, config: dict) -> bool:
    with _lock:
        for i, t in enumerate(_data.get("highq_tenants", [])):
            if t["id"] == tenant_id:
                _data["highq_tenants"][i] = {**t, **config, "id": tenant_id}
                _save()
                return True
        return False


def delete_onesource_tenant(tenant_id: str) -> bool:
    with _lock:
        before = len(_data.get("onesource_tenants", []))
        _data["onesource_tenants"] = [
            t for t in _data.get("onesource_tenants", []) if t["id"] != tenant_id
        ]
        if _data.get("active_onesource") == tenant_id and _data["onesource_tenants"]:
            _data["active_onesource"] = _data["onesource_tenants"][0]["id"]
        _save()
        return len(_data.get("onesource_tenants", [])) < before


def delete_highq_tenant(tenant_id: str) -> bool:
    with _lock:
        before = len(_data.get("highq_tenants", []))
        _data["highq_tenants"] = [
            t for t in _data.get("highq_tenants", []) if t["id"] != tenant_id
        ]
        if _data.get("active_highq") == tenant_id and _data["highq_tenants"]:
            _data["active_highq"] = _data["highq_tenants"][0]["id"]
        _save()
        return len(_data.get("highq_tenants", [])) < before


def update_open_arena_token(token: str) -> None:
    with _lock:
        _data.setdefault("open_arena", {})["token"] = token
        _save()


def set_default_onesource(tenant_id: str) -> bool:
    """Mark one ONESOURCE tenant as is_default, clearing the flag on all others."""
    with _lock:
        ids = [t["id"] for t in _data.get("onesource_tenants", [])]
        if tenant_id not in ids:
            return False
        for t in _data["onesource_tenants"]:
            t["is_default"] = (t["id"] == tenant_id)
        _save()
        return True


def set_default_highq(tenant_id: str) -> bool:
    """Mark one HighQ tenant as is_default, clearing the flag on all others."""
    with _lock:
        ids = [t["id"] for t in _data.get("highq_tenants", [])]
        if tenant_id not in ids:
            return False
        for t in _data["highq_tenants"]:
            t["is_default"] = (t["id"] == tenant_id)
        _save()
        return True


# ── Per-product multi-tenant routing ─────────────────────────────────────────

def get_product_tenant(product: str) -> dict:
    """
    Returns the active tenant config for a specific product.
    Resolution order:
    1. If product has additional instances configured → returns first one
       (caller should use get_product_tenants() to check if prompting needed)
    2. If product has a region override → use active tenant for that region
    3. Otherwise → use global active_onesource
    """
    # A product-context resolution earlier in this same request may have selected
    # one of several configured candidates. This state is request-scoped and can
    # only be set by the trusted resolver tool after validating the product route.
    try:
        import request_context as _request_context
        resolved_id = _request_context.get_resolved_product_tenant(product)
    except (ImportError, AttributeError):
        resolved_id = None
    if resolved_id:
        resolved = next(
            (t for t in _data.get("onesource_tenants", []) if t.get("id") == resolved_id),
            None,
        )
        if resolved:
            return resolved

    # Check additional instances first (multi-instance)
    additional = _data.get("product_additional_instances", {}).get(product, [])
    if len(additional) >= 1:
        # Return the first/only one; if multiple, get_product_tenants() handles prompting
        tid = additional[0]
        t = next((t for t in _data.get("onesource_tenants", []) if t["id"] == tid), None)
        if t:
            # (added 2026-08-11) If MORE than one tenant is configured for this product, this
            # function silently returns only the first -- no tool currently fans out across
            # several (see BACKLOG #00 GAP 1). That is a silent-wrong-answer risk: the user
            # configured two OTP tenants expecting both to be queried and would get one with no
            # indication. Log it loudly until real fan-out exists.
            if len(additional) > 1:
                import logging as _logging
                _logging.warning(
                    f"[tenant routing] {len(additional)} tenants configured for product "
                    f"'{product}' ({additional}) but multi-tenant fan-out is NOT implemented -- "
                    f"using '{tid}' ONLY. Results will cover one tenant, not all. "
                    f"See BACKLOG #00 GAP 1."
                )
            return t

    # Check region override
    region_override = _data.get("product_region_overrides", {}).get(product)
    if region_override:
        active_in_region = _data.get("active_by_region", {}).get(region_override)
        if active_in_region:
            t = next((t for t in _data.get("onesource_tenants", []) if t["id"] == active_in_region), None)
            if t:
                return t

    # Fall back to global default
    return get_onesource()


# ── Service → product routing (single source of truth) ───────────────────────
#
# (added 2026-08-11, blocking rollout) Several ONESOURCE services are not themselves products
# with their own dropdown in Settings, but still need a tenant + base_url. Before this, each
# helper picked one ad hoc -- most said get_product_tenant("oct"), one was fully hardcoded to
# api.onesourcetax.com, and there was no way to see or change any of it. That is exactly the
# class of thing that silently sends a request at the wrong region.
#
# This map is the ONE place that decision is recorded. Each entry says which configured product
# a service follows. Anything not listed follows the global fallback tenant.
#   - "oct"-following entries are admin/master-data APIs that live alongside the tax computation
#     and have no independent tenant concept.
#   - GLOBAL_SERVICES are genuinely region-less (single worldwide endpoint) -- documented as such
#     by the API itself, NOT an assumption -- and deliberately ignore tenant base_url. A tenant
#     may still override by setting an explicit "<service>_base_url" key.
SERVICE_PRODUCT_MAP = {
    "documents":            "oct",       # ODMS document management
    "financial_hierarchy":  "oct",       # /administration/v1/financial-hierarchies
    "charts_of_accounts":   "oct",       # /administration/accounts/v1/charts-of-accounts
    "entities":             "oct",       # common entities master data
    "admin_orgs":           "platform",  # /administration/organizations
    "access_control":       "platform",  # /administration/access-control/v1
}

# Services with a single worldwide endpoint, no regional variants.
GLOBAL_SERVICES = {
    "data_intelligence": "https://api.onesourcetax.com",
    "glm":               "https://api.onesourcetax.com",
}


def resolve_service_base(service: str) -> str:
    """Return the base_url a named SERVICE should use, honouring tenant selection.

    Resolution order:
      1. An explicit per-tenant override key `<service>_base_url` on the followed product's
         tenant -- lets one tenant point a single service somewhere unusual without code changes.
      2. For a GLOBAL_SERVICES entry: its fixed worldwide endpoint.
      3. The base_url of whichever product SERVICE_PRODUCT_MAP says this service follows.
      4. The global fallback tenant's base_url.
    Raises rather than silently defaulting to a region if nothing resolves -- a wrong-region
    request that returns real data from the wrong tenant is far worse than a clear error.
    """
    product = SERVICE_PRODUCT_MAP.get(service)
    tenant = get_product_tenant(product) if product else get_onesource()
    override = (tenant.get(f"{service}_base_url") or "").strip()
    if override:
        return override.rstrip("/")
    if service in GLOBAL_SERVICES:
        return GLOBAL_SERVICES[service]
    base = (tenant.get("base_url") or "").strip()
    if not base:
        raise ValueError(
            f"No base_url configured for service '{service}' (follows product "
            f"'{product or 'global default'}', tenant '{tenant.get('id', '?')}'). "
            f"Set the tenant's Base API URL in Settings."
        )
    return base.rstrip("/")


def resolve_ui_base(product: str = "oct") -> str:
    """Return the UI host (for deep links) for a product's tenant, derived from its OWN region.

    (added 2026-08-11) Callers used to do `cfg.get("ui_url", "https://emea1.onesourcetax.com")`,
    which both (a) fails to fire when the key exists but is empty -- exactly how the tenant form
    saves a blank UI URL -- and (b) hardcodes EMEA for every tenant when it does fire. Derives
    from the tenant's own base_url instead, and raises rather than guessing a region.
    """
    import re
    tenant = get_product_tenant(product)
    ui = (tenant.get("ui_url") or "").strip().rstrip("/")
    if ui:
        return ui
    api_base = (tenant.get("base_url") or "").strip().rstrip("/")
    if not api_base:
        raise ValueError(
            f"Tenant '{tenant.get('id','?')}' has neither ui_url nor base_url set — cannot build "
            f"a UI link. Set the tenant's UI URL in Settings."
        )
    derived = re.sub(r"api-(\w+)\.onesourcetax\.com", r"\g<1>1.onesourcetax.com", api_base)
    derived = re.sub(r"//api\.onesourcetax\.com", "//www.onesourcetax.com", derived)
    if derived == api_base:
        raise ValueError(
            f"Could not derive a UI host from base_url '{api_base}' for tenant "
            f"'{tenant.get('id','?')}', and no ui_url is set. Set it in Settings rather than "
            f"risk linking to the wrong region."
        )
    return derived


def resolve_product_credentials(tenant: dict, product: str) -> tuple[str, str]:
    """
    Resolve the (client_id, client_secret) pair a given product ("oct"|"osr"|"otp")
    should authenticate with for this tenant.

    (added 2026-08-11, user-reported design flaw: ONESOURCE issues ONE client_id/
    client_secret pair per Machine Application, covering every product ticked for
    that application in API Admin -- it is NOT a separate credential per product.
    The tenant form used to treat "OCT Client ID/Secret" as the primary required
    field, which made no sense for a tenant (e.g. AMER) that has no OCT product at
    all, and the per-product override fields' fallback behaviour was inconsistent
    and partly just wrong: OTP already fell back to oct_client_id/secret when its
    own fields were blank, OSR's hint text CLAIMED the same fallback but the code
    never actually did it, so an OSR-only tenant with only the generic/OCT fields
    filled in would silently fail every OSR call.)

    Resolution order:
      1. A genuine product-specific override (`{product}_client_id` AND
         `_client_secret` both set) -- for the rare case an admin created
         separate Machine Applications per product.
      2. The tenant-level generic `client_id`/`client_secret` -- the one
         credential pair most tenants should ever need to fill in.
      3. Legacy fallback: `oct_client_id`/`oct_client_secret` -- tenants saved
         before the generic fields existed only ever had OCT-labelled fields;
         treat those as the generic credential so old saved tenants keep working
         without needing to be re-entered.
    """
    pid = tenant.get(f"{product}_client_id", "")
    psecret = tenant.get(f"{product}_client_secret", "")
    if pid and psecret:
        return pid, psecret
    gid = tenant.get("client_id", "")
    gsecret = tenant.get("client_secret", "")
    if gid and gsecret:
        return gid, gsecret
    return tenant.get("oct_client_id", ""), tenant.get("oct_client_secret", "")


def get_product_tenants(product: str) -> list:
    """
    Returns ALL configured tenants for a product.
    Returns a list with 1 item when only one tenant applies.
    Returns multiple items when product has additional instances configured.
    Used to decide whether to prompt user for tenant selection.
    """
    additional = _data.get("product_additional_instances", {}).get(product, [])
    if len(additional) > 1:
        tenants = []
        for tid in additional:
            t = next((t for t in _data.get("onesource_tenants", []) if t["id"] == tid), None)
            if t:
                tenants.append(t)
        if tenants:
            return tenants
    return [get_product_tenant(product)]


def set_product_region_override(product: str, region: str | None) -> bool:
    """
    Set or clear the region override for a product.
    region: "emea" | "amer" | "apac" | None (None = use global default)
    """
    with _lock:
        if "product_region_overrides" not in _data:
            _data["product_region_overrides"] = {}
        if region is None:
            _data["product_region_overrides"].pop(product, None)
        else:
            _data["product_region_overrides"][product] = region
        _save()
        return True


def add_product_additional_instance(product: str, tenant_id: str) -> bool:
    """Add a tenant as an additional instance for a product (e.g. second OTP)."""
    with _lock:
        if "product_additional_instances" not in _data:
            _data["product_additional_instances"] = {}
        instances = _data["product_additional_instances"].get(product, [])
        if tenant_id not in instances:
            instances.append(tenant_id)
        _data["product_additional_instances"][product] = instances
        _save()
        return True


def remove_product_additional_instance(product: str, tenant_id: str) -> bool:
    """Remove a tenant from a product's additional instances."""
    with _lock:
        if "product_additional_instances" not in _data:
            return False
        instances = _data["product_additional_instances"].get(product, [])
        if tenant_id in instances:
            instances.remove(tenant_id)
            _data["product_additional_instances"][product] = instances
            _save()
            return True
        return False


def set_region_active_tenant(region: str, tenant_id: str | None) -> bool:
    """Set or clear the active tenant for a specific region."""
    with _lock:
        if "active_by_region" not in _data:
            _data["active_by_region"] = {"emea": None, "amer": None, "apac": None}
        _data["active_by_region"][region] = tenant_id
        _save()
        return True


def get_raw() -> dict:
    """Return full config for Settings UI. Caller should strip secrets before sending to frontend."""
    return _data


def get_teams_webhook() -> str:
    """Return the Teams workflow webhook URL (empty string if not configured)."""
    return _data.get("teams_webhook", "")


def set_teams_webhook(url: str) -> None:
    """Persist a new Teams webhook URL to tenants.json."""
    with _lock:
        _data["teams_webhook"] = url.strip()
        _save()


# ── Permission error helpers ──────────────────────────────────────────────────

def is_permission_error(status_code: int, response_body: str = "") -> bool:
    """Returns True if a 401/403 response indicates a permission issue."""
    return status_code in (401, 403)


def permission_error_message(tool_name: str, status_code: int, response_body: str = "") -> dict:
    """
    Returns a structured error dict that Josh can interpret as a permission issue.
    Josh's system prompt tells it how to handle {"error": "permission_denied"} responses.
    """
    return {
        "error": "permission_denied",
        "tool": tool_name,
        "status_code": status_code,
        "message": (
            f"Access denied when calling {tool_name} (HTTP {status_code}). "
            "You may not have permissions for this operation or solution on the active tenant."
        ),
        "suggestion": (
            "Check that your account has the required product access and permissions. "
            "Contact your ONESOURCE administrator if needed."
        ),
    }
