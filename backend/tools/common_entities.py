"""
ONESOURCE Common Entities connector.
Administration API: {base}/administration/v1/entities
Rollup API:         {base}/entities/entities-rollup/v1/rollups
Auth: administration.entities scope (urn:tr:onesource:auth:api:administration.entities)
"""

import time
import httpx

_ce_token_cache: dict = {}

async def _get_ce_token() -> str:
    """Get token using administration.entities scope.

    (fixed 2026-08-11) Previously read `oct_client_id`/`oct_client_secret` off the tenant
    DIRECTLY, bypassing tenant_config.resolve_product_credentials -- so a tenant configured with
    only the generic client_id/client_secret (the normal case since the credential redesign, and
    exactly how the AMER 6Y9 tenant is saved) authenticated with EMPTY credentials here. Also
    keyed its token cache on client_id+scope but not the HOST, so switching region reused a
    token minted against the old host.
    """
    now = time.time()
    import tenant_config as _tc
    cfg = _tc.get_product_tenant("platform")
    client_id, client_secret = _tc.resolve_product_credentials(cfg, "platform")
    scope = cfg.get("entities_scope", "urn:tr:onesource:auth:api:administration.entities")
    base = _tc.resolve_service_base("entities")
    cache_key = f"{client_id}:{scope}:{base}"
    if (_ce_token_cache.get("value") and _ce_token_cache.get("expires_at", 0) > now + 60
            and _ce_token_cache.get("key") == cache_key):
        return _ce_token_cache["value"]
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(f"{base}/oauth2/v1/token",
            data={"grant_type": "client_credentials", "client_id": client_id,
                  "client_secret": client_secret, "scope": scope})
        resp.raise_for_status()
    token = resp.json().get("access_token", "")
    _ce_token_cache.update({"value": token, "expires_at": now + 1799, "key": cache_key})
    return token

def _ce_base() -> str:
    """Common-entities base URL — routed via the shared service resolver (2026-08-11)."""
    import tenant_config as _tc
    return _tc.resolve_service_base("entities")


def _ce_headers(token: str, *, content_type: bool = False) -> dict[str, str]:
    """Build Common Entities headers from resolved Platform client context."""
    from tools.onesource_oauth_contract import resolved_client_manager_context

    client_id, client_number = resolved_client_manager_context("platform")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    if content_type:
        headers["Content-Type"] = "application/json"
    if client_id:
        headers["X-ONESOURCE-Client-Id"] = client_id
    if client_number:
        headers["X-ONESOURCE-Client-Number"] = client_number
    return headers


# â”€â”€ Internal HTTP helpers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

async def _ce_get(path: str, params: dict = None) -> dict:
    token = await _get_ce_token()
    headers = _ce_headers(token)
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{_ce_base()}/{path.lstrip('/')}",
            headers=headers,
            params=params or {},
            timeout=20,
        )
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _ce_post(path: str, body: dict) -> dict:
    token = await _get_ce_token()
    headers = _ce_headers(token, content_type=True)
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{_ce_base()}/{path.lstrip('/')}",
            headers=headers,
            json=body,
            timeout=30,
        )
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _ce_put(path: str, body: dict) -> dict:
    token = await _get_ce_token()
    headers = _ce_headers(token, content_type=True)
    async with httpx.AsyncClient() as client:
        resp = await client.put(
            f"{_ce_base()}/{path.lstrip('/')}",
            headers=headers,
            json=body,
            timeout=30,
        )
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _ce_patch(path: str, body: dict) -> dict:
    token = await _get_ce_token()
    headers = _ce_headers(token, content_type=True)
    async with httpx.AsyncClient() as client:
        resp = await client.patch(
            f"{_ce_base()}/{path.lstrip('/')}",
            headers=headers,
            json=body,
            timeout=20,
        )
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


async def _ce_delete(path: str) -> dict:
    token = await _get_ce_token()
    headers = _ce_headers(token)
    async with httpx.AsyncClient() as client:
        resp = await client.delete(
            f"{_ce_base()}/{path.lstrip('/')}",
            headers=headers,
            timeout=20,
        )
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return {"success": True, "status": resp.status_code}


# â”€â”€ ENTITIES â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

async def ce_list_entities(search: str = "", status: str = "") -> dict:
    try:
        params: dict = {}
        if search:
            params["search"] = search
        if status:
            params["status"] = status
        return await _ce_get("administration/v1/entities", params=params)
    except Exception as e:
        return {"error": str(e)}


async def ce_create_entity(name: str, code: str, country: str = "GB", short_name: str = "", entity_type: str = "", effective_date: str = "") -> dict:
    """Create a new platform entity.
    API: POST /administration/v1/entities — body is a JSON array of EntityBaseDTO objects.
    Spec fields: code (entity ID/code), name, country (ISO), short_name, entity_type, effective_date.
    Returns the created entity via EntityResponse wrapper.
    """
    try:
        item: dict = {"name": name, "code": code, "country": country}
        if short_name:
            item["short_name"] = short_name
        if entity_type:
            item["entity_type"] = entity_type
        if effective_date:
            item["effective_date"] = effective_date
        # API expects an array even for single entity
        return await _ce_post("administration/v1/entities", [item])
    except Exception as e:
        return {"error": str(e)}


async def ce_get_entity(entity_id: str) -> dict:
    try:
        return await _ce_get(f"administration/v1/entities/{entity_id}")
    except Exception as e:
        return {"error": str(e)}


async def ce_update_entity(
    entity_id: str,
    # Names
    name: str = "", short_name: str = "", name1: str = "", name2: str = "", description: str = "",
    dba_assumed_name: str = "",
    # Identifiers
    code: str = "", pbac: str = "", sic: str = "", duns: str = "", ein: str = "", entity_number: str = "",
    # Primary Location
    country: str = "", address: str = "", city: str = "", state: str = "", zip: str = "",
    locations: str = "",
    # Tax and Registration
    registering_agent: str = "", tax_id_jurisdiction: str = "", registration_date: str = "",
    registration_end_date: str = "", renewal_date: str = "",
    tax_id_address: str = "", tax_id_city: str = "", tax_id_state: str = "",
    tax_id_zip: str = "", tax_id_country: str = "",
    country_of_incorporation: str = "", state_of_incorporation: str = "",
    # Entity Classification
    entity_type: str = "", entity_designations_taxed_as: str = "",
    entity_designations_us_return_type: str = "", us_return_type: str = "",
    source_of_data_for_tax_return: str = "", international_filing_type: str = "",
    level_of_consolidation_elimination: str = "", foreign_entity_designation: str = "",
    # Dates
    incorporation_date: str = "", tax_year_beginning_date: str = "", tax_year_ending_date: str = "",
    financial_beginning_date: str = "", financial_ending_date: str = "", date_dissolved: str = "",
    year_of_startup: str = "", month_in_which_tax_year_ends: str = "",
    week_day_in_which_tax_year_ends: str = "", method_used: str = "",
    # Currency
    local_currency: str = "", base_currency: str = "", functional_currency: str = "",
    reporting_currency: str = "",
    # Ownership
    owner_type: str = "", part_of_gaap_consolidated_group: str = "",
    part_of_provision_filing_group: str = "", part_of_ifrs_filing_group: str = "",
    # Contact
    phone_number: str = "", fax_number: str = "", email_address: str = "",
    main_contact: str = "", main_title: str = "", main_phone: str = "",
    additional_contact: str = "", additional_title: str = "", additional_phone: str = "",
    # Principal Place of Business
    principal_place_of_business_country: str = "", principal_place_of_business_state: str = "",
    # Applications — array of IRI strings e.g. ["CalendarApp","StatutoryReporting"]
    related_apps: list = None,
    # Calendar: [{jurisdiction, type, date}] e.g. [{"jurisdiction":"United Kingdom","type":"Incorporation","date":"2024-01-01"}]
    incorporation_qualification_details: list = None,
) -> dict:
    """Update an entity using PUT /administration/v1/entities/{entityId}.
    Only sends fields that are explicitly provided (non-empty string or non-None list).
    All fields map directly to EntityBaseDTO spec field names.
    IMPORTANT date formats: tax_year_*/financial_* use mm-dd only; incorporation/registration dates use yyyy-mm-dd.
    incorporation_qualification_details: list of {jurisdiction, type, date} for Calendar app.
    """
    try:
        locs = locals()
        skip = {"entity_id"}
        body = {k: v for k, v in locs.items() if k not in skip and v != "" and v is not None}
        return await _ce_put(f"administration/v1/entities/{entity_id}", body)
    except Exception as e:
        return {"error": str(e)}


async def ce_disable_entity(entity_id: str) -> dict:
    try:
        return await _ce_patch(f"administration/v1/entities/{entity_id}", {"status": "DISABLED"})
    except Exception as e:
        return {"error": str(e)}


async def ce_delete_entity(entity_id: str) -> dict:
    try:
        return await _ce_delete(f"administration/v1/entities/{entity_id}")
    except Exception as e:
        return {"error": str(e)}


async def ce_get_entity_versions(entity_id: str) -> dict:
    try:
        return await _ce_get(f"administration/v1/entities/{entity_id}/versions")
    except Exception as e:
        return {"error": str(e)}


async def ce_get_custom_field_types() -> dict:
    try:
        return await _ce_get("administration/v1/entities/custom-field/types")
    except Exception as e:
        return {"error": str(e)}


async def ce_list_custom_fields() -> dict:
    try:
        return await _ce_get("administration/v1/entities/custom-field")
    except Exception as e:
        return {"error": str(e)}


async def ce_create_custom_field(name: str, field_type: str, values: list | None = None) -> dict:
    """Create a custom field on entities.
    field_type: one of the names returned by ce_get_custom_field_types() - call that first
    (as of 2026-08-06 on this tenant: 1=Text, 2=Long Text, 3=Dropdown, 4=Numerical, 5=Date).
    values: required for Dropdown-type fields (list of option strings); omit otherwise.

    (fixed 2026-08-06: real DTO is {display_name, type_id, values} - was sending
    {name, fieldType, description}, none of which exist on the schema. Confirmed live:
    the as-coded body 400'd with "Custom Field Display Name is required".)
    """
    try:
        type_map = {"text": 1, "long text": 2, "dropdown": 3, "numerical": 4, "date": 5}
        type_id = type_map.get(field_type.strip().lower())
        if type_id is None:
            try:
                type_id = int(field_type)
            except (TypeError, ValueError):
                return {"error": f"Unknown field_type '{field_type}'. Call ce_get_custom_field_types() for valid values, or pass its numeric id directly."}
        body: dict = {"display_name": name, "type_id": type_id}
        if values:
            body["values"] = values
        return await _ce_post("administration/v1/entities/custom-field", body)
    except Exception as e:
        return {"error": str(e)}


# â”€â”€ ROLLUPS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

async def ce_list_rollups() -> dict:
    try:
        return await _ce_get("entities/entities-rollup/v1/rollups")
    except Exception as e:
        return {"error": str(e)}


async def ce_create_rollup(name: str, description: str = "") -> dict:
    try:
        body: dict = {"name": name}
        if description:
            body["description"] = description
        return await _ce_post("entities/entities-rollup/v1/rollups", body)
    except Exception as e:
        return {"error": str(e)}


async def ce_get_rollup(rollup_id: str) -> dict:
    try:
        return await _ce_get(f"entities/entities-rollup/v1/rollups/{rollup_id}")
    except Exception as e:
        return {"error": str(e)}


async def ce_get_rollup_nodes(rollup_id: str) -> dict:
    try:
        return await _ce_get(f"entities/entities-rollup/v1/rollups/{rollup_id}/nodes")
    except Exception as e:
        return {"error": str(e)}


async def ce_add_entity_to_rollup(rollup_id: str, entity_id: str, percentage_share: float = 100.0, parent_id: str | None = None) -> dict:
    """Add an entity to a rollup as a node.
    rollup_id: an INTEGER id (e.g. 2983), not a GUID - use ce_list_rollups() to find it.
    percentage_share: ownership percentage this node represents (default 100).
    parent_id: node id of the parent node, for nested rollups; omit for a top-level node.

    (fixed 2026-08-06: real NodeRequest schema is {id, version_id, parent_id, percentage_share} -
    was sending {"entityId": entity_id}, which 400'd with "Invalid Payload format". Confirmed live:
    the corrected shape gets past validation entirely - a bogus rollup_id now correctly 404s with
    "Rollup id not found" instead of a body-validation error.)
    """
    try:
        body = {"id": entity_id, "version_id": 1, "parent_id": parent_id, "percentage_share": percentage_share}
        return await _ce_post(f"entities/entities-rollup/v1/rollups/{rollup_id}/nodes", body)
    except Exception as e:
        return {"error": str(e)}


async def ce_remove_entity_from_rollup(rollup_id: str, node_id: str) -> dict:
    try:
        return await _ce_delete(f"entities/entities-rollup/v1/rollups/{rollup_id}/nodes/{node_id}")
    except Exception as e:
        return {"error": str(e)}


async def ce_get_available_entities_for_rollup(rollup_id: str) -> dict:
    try:
        return await _ce_get(f"entities/entities-rollup/v1/rollups/{rollup_id}/available-entities")
    except Exception as e:
        return {"error": str(e)}


# â”€â”€ Tool definitions â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

TOOLS = [
    # Entities
    {
        "name": "ce_list_entities",
        "description": "List all entities in the ONESOURCE platform. Optionally filter by name or status.",
        "input_schema": {
            "type": "object",
            "properties": {"search": {"type": "string"}, "status": {"type": "string"}},
            "required": [],
        },
    },
    {
        "name": "ce_create_entity",
        "description": "Create a new entity in the ONESOURCE Platform. API body is sent as an array per spec. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name":           {"type": "string", "description": "Full legal entity name"},
                "code":           {"type": "string", "description": "Entity code/ID (unique short identifier e.g. UK001)"},
                "country":        {"type": "string", "description": "ISO country code e.g. GB, US, DE (default GB)"},
                "short_name":     {"type": "string", "description": "Optional short name abbreviation"},
                "entity_type":    {"type": "string", "description": "Entity type e.g. Company"},
                "effective_date": {"type": "string", "description": "Effective date (ISO format e.g. 2025-01-01)"},
            },
            "required": ["name", "code"],
        },
    },
    {
        "name": "ce_get_entity",
        "description": "Get full details of a specific platform entity.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}}, "required": ["entity_id"]},
    },
    {
        "name": "ce_update_entity",
        "description": "Update an existing platform entity. Supports all EntityBaseDTO fields. Only sends fields explicitly provided. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id":    {"type": "string", "description": "Platform entity ID (UUID)"},
                "name":         {"type": "string", "description": "Full legal entity name"},
                "short_name":   {"type": "string", "description": "Entity short name/abbreviation"},
                "name1":        {"type": "string", "description": "Return Name Line 1 (used by IT)"},
                "name2":        {"type": "string", "description": "Return Name Line 2 (used by IT)"},
                "description":  {"type": "string", "description": "Entity description/notes (used by TP, CT, TPM)"},
                "dba_assumed_name": {"type": "string", "description": "Doing Business As / Assumed Name"},
                "code":         {"type": "string", "description": "Entity code/identifier"},
                "pbac":         {"type": "string", "description": "Principal Business Activity Code"},
                "sic":          {"type": "string", "description": "Standard Industrial Classification Code"},
                "duns":         {"type": "string", "description": "Dun & Bradstreet / Perm ID Number"},
                "ein":          {"type": "string", "description": "Federal Employer Identification Number (FEIN) e.g. XX-XXXXXXX"},
                "entity_number":{"type": "string", "description": "Entity Number"},
                "country":      {"type": "string", "description": "ISO country code e.g. GB, US"},
                "address":      {"type": "string", "description": "Street address"},
                "city":         {"type": "string", "description": "City"},
                "state":        {"type": "string", "description": "State/Province"},
                "zip":          {"type": "string", "description": "ZIP/Postal Code"},
                "locations":    {"type": "string", "description": "Entity locations"},
                "email_address":{"type": "string", "description": "Company email address"},
                "phone_number": {"type": "string", "description": "Company phone number"},
                "fax_number":   {"type": "string", "description": "Company fax number"},
                "registering_agent": {"type": "string", "description": "Registering agent name"},
                "tax_id_jurisdiction": {"type": "string", "description": "Jurisdiction for Tax ID/Registration"},
                "tax_id_address": {"type": "string", "description": "Address for Tax ID/Registration"},
                "tax_id_city":  {"type": "string", "description": "City for Tax ID/Registration"},
                "tax_id_state": {"type": "string", "description": "State for Tax ID/Registration"},
                "tax_id_zip":   {"type": "string", "description": "ZIP for Tax ID/Registration"},
                "tax_id_country": {"type": "string", "description": "Country for Tax ID/Registration"},
                "registration_date": {"type": "string", "description": "Registration start date (yyyy-mm-dd)"},
                "registration_end_date": {"type": "string", "description": "Registration end date (yyyy-mm-dd)"},
                "renewal_date": {"type": "string", "description": "Renewal date (yyyy-mm-dd)"},
                "country_of_incorporation": {"type": "string", "description": "Country of incorporation"},
                "state_of_incorporation": {"type": "string", "description": "State of incorporation"},
                "entity_type":  {"type": "string", "description": "Entity type (used by IT)"},
                "entity_designations_taxed_as": {"type": "string", "description": "Taxed As IRI (e.g. Corporation)"},
                "entity_designations_us_return_type": {"type": "string", "description": "US Return Type IRI"},
                "us_return_type": {"type": "string", "description": "US Return Type value"},
                "source_of_data_for_tax_return": {"type": "string", "description": "Data source for tax return"},
                "international_filing_type": {"type": "string", "description": "International filing type"},
                "level_of_consolidation_elimination": {"type": "string", "description": "Level of Consolidation/Elimination"},
                "foreign_entity_designation": {"type": "string", "description": "Foreign entity designation"},
                "incorporation_date": {"type": "string", "description": "Incorporation date (yyyy-mm-dd)"},
                "tax_year_beginning_date": {"type": "string", "description": "Tax year start date (mm-dd)"},
                "tax_year_ending_date": {"type": "string", "description": "Tax year end date (mm-dd)"},
                "financial_beginning_date": {"type": "string", "description": "Financial/book year start (mm-dd)"},
                "financial_ending_date": {"type": "string", "description": "Financial/book year end (mm-dd)"},
                "date_dissolved": {"type": "string", "description": "Date dissolved (yyyy-mm-dd)"},
                "year_of_startup": {"type": "string", "description": "R&D Tax Credit Year of Startup (yyyy)"},
                "month_in_which_tax_year_ends": {"type": "string", "description": "52/53 week: month tax year ends"},
                "week_day_in_which_tax_year_ends": {"type": "string", "description": "52/53 week: day tax year ends"},
                "method_used":  {"type": "string", "description": "52/53 week: method used"},
                "local_currency": {"type": "string", "description": "Local currency code"},
                "base_currency": {"type": "string", "description": "Base currency code"},
                "functional_currency": {"type": "string", "description": "Functional currency code"},
                "reporting_currency": {"type": "string", "description": "Reporting currency code"},
                "owner_type":   {"type": "string", "description": "Owner type"},
                "part_of_gaap_consolidated_group": {"type": "string", "description": "Part of GAAP consolidated group (true/false/off)"},
                "part_of_provision_filing_group": {"type": "string", "description": "Part of provision filing group (true/false/off)"},
                "part_of_ifrs_filing_group": {"type": "string", "description": "Part of IFRS filing group (true/false/off)"},
                "main_contact": {"type": "string", "description": "Main contact name"},
                "main_title":   {"type": "string", "description": "Main contact title"},
                "main_phone":   {"type": "string", "description": "Main contact phone"},
                "additional_contact": {"type": "string", "description": "Additional contact name"},
                "additional_title": {"type": "string", "description": "Additional contact title"},
                "additional_phone": {"type": "string", "description": "Additional contact phone"},
                "principal_place_of_business_country": {"type": "string", "description": "Principal place of business country/region"},
                "principal_place_of_business_state": {"type": "string", "description": "Principal place of business state/province"},
                "related_apps": {"type": "array", "items": {"type": "string"}, "description": "List of application IRI strings to associate with the entity e.g. ['CalendarApp','StatutoryReporting','CorporateTax']. Always fetch current value first via ce_get_entity and include existing entries — this replaces the full array."},
                "incorporation_qualification_details": {"type": "array", "items": {"type": "object"}, "description": "Calendar app: list of incorporation/qualification records. Each: {jurisdiction: 'United Kingdom', type: 'Incorporation', date: '2024-01-01'}."},
            },
            "required": ["entity_id"],
        },
    },
    {
        "name": "ce_disable_entity",
        "description": "Disable a platform entity (sets status to DISABLED). REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}}, "required": ["entity_id"]},
    },
    {
        "name": "ce_delete_entity",
        "description": "Delete a platform entity. Irreversible. REQUIRES user confirmation before calling.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}}, "required": ["entity_id"]},
    },
    {
        "name": "ce_get_entity_versions",
        "description": "Get version history of a platform entity.",
        "input_schema": {"type": "object", "properties": {"entity_id": {"type": "string"}}, "required": ["entity_id"]},
    },
    {
        "name": "ce_get_custom_field_types",
        "description": "List all available custom field types for platform entities.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "ce_list_custom_fields",
        "description": "List all custom fields configured for platform entities.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "ce_create_custom_field",
        "description": "Create a new custom field for platform entities. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "field_type": {"type": "string"},
                "description": {"type": "string"},
            },
            "required": ["name", "field_type"],
        },
    },
    # Rollups
    {
        "name": "ce_list_rollups",
        "description": "List all entity rollup groups in the ONESOURCE platform.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "ce_create_rollup",
        "description": "Create a new entity rollup group. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "description": {"type": "string"}},
            "required": ["name"],
        },
    },
    {
        "name": "ce_get_rollup",
        "description": "Get details of a specific entity rollup.",
        "input_schema": {"type": "object", "properties": {"rollup_id": {"type": "string"}}, "required": ["rollup_id"]},
    },
    {
        "name": "ce_get_rollup_nodes",
        "description": "Get all entity nodes (members) in a rollup group.",
        "input_schema": {"type": "object", "properties": {"rollup_id": {"type": "string"}}, "required": ["rollup_id"]},
    },
    {
        "name": "ce_add_entity_to_rollup",
        "description": "Add an entity to a rollup group. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"rollup_id": {"type": "string"}, "entity_id": {"type": "string"}},
            "required": ["rollup_id", "entity_id"],
        },
    },
    {
        "name": "ce_remove_entity_from_rollup",
        "description": "Remove an entity from a rollup group by node ID. REQUIRES user confirmation before calling.",
        "input_schema": {
            "type": "object",
            "properties": {"rollup_id": {"type": "string"}, "node_id": {"type": "string"}},
            "required": ["rollup_id", "node_id"],
        },
    },
    {
        "name": "ce_get_available_entities_for_rollup",
        "description": "Get entities available to be added to a specific rollup.",
        "input_schema": {"type": "object", "properties": {"rollup_id": {"type": "string"}}, "required": ["rollup_id"]},
    },
]

HANDLERS: dict = {
    "ce_list_entities":                   lambda args: ce_list_entities(**args),
    "ce_create_entity":                   lambda args: ce_create_entity(**args),
    "ce_get_entity":                      lambda args: ce_get_entity(**args),
    "ce_update_entity":                   lambda args: ce_update_entity(**args),
    "ce_disable_entity":                  lambda args: ce_disable_entity(**args),
    "ce_delete_entity":                   lambda args: ce_delete_entity(**args),
    "ce_get_entity_versions":             lambda args: ce_get_entity_versions(**args),
    "ce_get_custom_field_types":          lambda args: ce_get_custom_field_types(**args),
    "ce_list_custom_fields":              lambda args: ce_list_custom_fields(**args),
    "ce_create_custom_field":             lambda args: ce_create_custom_field(**args),
    "ce_list_rollups":                    lambda args: ce_list_rollups(**args),
    "ce_create_rollup":                   lambda args: ce_create_rollup(**args),
    "ce_get_rollup":                      lambda args: ce_get_rollup(**args),
    "ce_get_rollup_nodes":                lambda args: ce_get_rollup_nodes(**args),
    "ce_add_entity_to_rollup":            lambda args: ce_add_entity_to_rollup(**args),
    "ce_remove_entity_from_rollup":       lambda args: ce_remove_entity_from_rollup(**args),
    "ce_get_available_entities_for_rollup": lambda args: ce_get_available_entities_for_rollup(**args),
}

