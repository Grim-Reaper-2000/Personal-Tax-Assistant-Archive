"""
Companies House (UK) API connector.

Endpoint: https://api.company-information.service.gov.uk
Auth: HTTP Basic — API key as username, empty password.
The API key is read from the per-user Agent Josh configuration store.
"""

import base64
import httpx

CH_BASE = "https://api.company-information.service.gov.uk"


def _ch_api_key() -> str:
    import tenant_config as _tc
    return _tc.get_ch().get("api_key", "")


def _ch_auth() -> str:
    api_key = _ch_api_key()
    if not api_key:
        raise ValueError("Companies House API key is not configured in Agent Josh Settings.")
    raw = f"{api_key}:".encode()
    return "Basic " + base64.b64encode(raw).decode()


async def _ch_get(path: str, params: dict | None = None) -> dict:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(
            f"{CH_BASE}/{path.lstrip('/')}",
            headers={"Authorization": _ch_auth()},
            params=params or {},
        )
        r.raise_for_status()
        return r.json()


# ── Public functions ──────────────────────────────────────────────────────────

async def ch_lookup(registration_number: str) -> dict:
    """
    Look up a UK company by Companies House registration number.
    Returns company name, registered address, incorporation date, SIC codes,
    active director count, accounts reference date, and jurisdiction.
    If you only have a company name (not a number), use ch_search() first.
    """
    try:
        data = await _ch_get(f"company/{registration_number}")

        # Registered address
        addr = data.get("registered_office_address", {})
        address_parts = [
            addr.get("address_line_1", ""),
            addr.get("address_line_2", ""),
            addr.get("locality", ""),
            addr.get("postal_code", ""),
            addr.get("country", ""),
        ]
        registered_address = ", ".join(p for p in address_parts if p)

        # Accounts reference date
        ard = data.get("accounts", {}).get("accounting_reference_date", {})
        accounts_ref = ""
        if ard.get("day") and ard.get("month"):
            accounts_ref = f"{int(ard['day']):02d}/{int(ard['month']):02d}"

        # Jurisdiction label
        jurisdiction_raw = data.get("jurisdiction", "")
        jurisdiction_map = {
            "england-wales": "England & Wales",
            "scotland": "Scotland",
            "northern-ireland": "Northern Ireland",
            "wales": "Wales",
        }
        jurisdiction = jurisdiction_map.get(
            jurisdiction_raw,
            jurisdiction_raw.replace("-", " ").title() if jurisdiction_raw else "UK",
        )

        # Get active director count via officers endpoint (best effort)
        director_count = 0
        try:
            officers_data = await _ch_get(
                f"company/{registration_number}/officers",
                params={"items_per_page": 100},
            )
            officers = officers_data.get("items", [])
            director_count = sum(
                1 for o in officers
                if o.get("officer_role") == "director" and not o.get("resigned_on")
            )
        except Exception:
            pass

        return {
            "found": True,
            "company_name": data.get("company_name", ""),
            "company_number": data.get("company_number", registration_number),
            "company_status": data.get("company_status", ""),
            "company_type": data.get("type", ""),
            "jurisdiction": jurisdiction,
            "date_of_creation": data.get("date_of_creation", ""),
            "registered_address": registered_address,
            "sic_codes": data.get("sic_codes", []),
            "accounts_reference_date": accounts_ref,
            "active_directors": director_count,
        }
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return {"found": False, "error": f"Company {registration_number} not found on Companies House"}
        return {"found": False, "error": f"Companies House API error: {e.response.status_code}"}
    except Exception as e:
        return {"found": False, "error": str(e)}


async def ch_search(company_name: str, items_per_page: int = 10) -> dict:
    """
    Search Companies House for companies matching a name.
    Returns up to items_per_page results with company name, number, status, and type.
    Use this when the user provides a company name rather than a registration number.
    """
    try:
        data = await _ch_get(
            "search/companies",
            params={"q": company_name, "items_per_page": items_per_page},
        )
        items = data.get("items", [])
        results = []
        for item in items:
            addr = item.get("address", {})
            address_parts = [
                addr.get("address_line_1", ""),
                addr.get("address_line_2", ""),
                addr.get("locality", ""),
                addr.get("postal_code", ""),
            ]
            registered_address = ", ".join(p for p in address_parts if p)
            results.append({
                "company_name":   item.get("title", ""),
                "company_number": item.get("company_number", ""),
                "company_status": item.get("company_status", ""),
                "company_type":   item.get("company_type", ""),
                "date_of_creation": item.get("date_of_creation", ""),
                "registered_address": registered_address,
                "snippet":        item.get("snippet", ""),
            })
        return {
            "query":        company_name,
            "total_results": data.get("total_results", len(results)),
            "items_returned": len(results),
            "results":      results,
        }
    except httpx.HTTPStatusError as e:
        return {"error": f"Companies House search API error: {e.response.status_code}"}
    except Exception as e:
        return {"error": str(e)}


async def ch_get_officers(registration_number: str) -> dict:
    """
    Get the list of current (active) directors and officers for a UK company.
    Returns officer name, role, and appointment date for each active officer.
    """
    try:
        data = await _ch_get(
            f"company/{registration_number}/officers",
            params={"items_per_page": 100},
        )
        officers = data.get("items", [])
        active = [o for o in officers if not o.get("resigned_on")]

        def _fmt_name(o: dict) -> str:
            name = o.get("name", "")
            # CH returns "SURNAME, Firstname Middlename" — reformat to "Firstname Surname"
            if "," in name:
                parts = name.split(",", 1)
                return f"{parts[1].strip()} {parts[0].strip().title()}"
            return name

        result = []
        for o in active:
            result.append({
                "name":             _fmt_name(o),
                "role":             o.get("officer_role", ""),
                "appointed_on":     o.get("appointed_on", ""),
                "nationality":      o.get("nationality", ""),
                "country_of_residence": o.get("country_of_residence", ""),
                "occupation":       o.get("occupation", ""),
            })

        return {
            "company_number": registration_number,
            "total_officers": len(officers),
            "active_officers": len(active),
            "officers": result,
        }
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return {"error": f"Company {registration_number} not found"}
        return {"error": f"Companies House API error: {e.response.status_code}"}
    except Exception as e:
        return {"error": str(e)}


async def ch_get_filed_accounts(registration_number: str, max_results: int = 5) -> dict:
    """
    Get the most recent filed accounts for a UK company from Companies House.
    Returns filing dates, account types, and document metadata URLs.
    The document_metadata URL can be opened in a browser to view/download the accounts.
    """
    try:
        data = await _ch_get(
            f"company/{registration_number}/filing-history",
            params={"items_per_page": max_results, "category": "accounts"},
        )
        items = data.get("items", [])
        results = []
        for item in items:
            links = item.get("links", {})
            results.append({
                "date": item.get("date", ""),
                "description": item.get("description", ""),
                "type": item.get("type", ""),
                "document_url": links.get("document_metadata", ""),
                "transaction_id": links.get("self", "").split("/")[-1] if links.get("self") else "",
            })
        return {
            "company_number": registration_number,
            "total_filings": data.get("total_count", len(results)),
            "accounts": results,
            "note": "Open the document_url in a browser to view or download the filed accounts PDF.",
        }
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return {"error": f"Company {registration_number} not found"}
        return {"error": f"Companies House API error: {e.response.status_code}"}
    except Exception as e:
        return {"error": str(e)}


# ── Tool definitions for Claude ───────────────────────────────────────────────

TOOLS = [
    {
        "name": "ch_search",
        "description": (
            "Search Companies House by company name. Returns a list of matching UK companies "
            "with their registration numbers, status, and registered address. "
            "Use this first when the user gives a company name but no registration number. "
            "Then use ch_lookup() with the registration number from the results."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "company_name": {
                    "type": "string",
                    "description": "Company name to search for, e.g. 'Acme UK Limited'",
                },
                "items_per_page": {
                    "type": "integer",
                    "description": "Number of results to return (default 10, max 100)",
                    "default": 10,
                },
            },
            "required": ["company_name"],
        },
    },
    {
        "name": "ch_lookup",
        "description": (
            "Look up a UK company on Companies House by its registration number. "
            "Returns company name, registered address, incorporation date, SIC codes, "
            "active director count, accounts reference date, and jurisdiction. "
            "Use this to find company information when given a Companies House registration number."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "registration_number": {
                    "type": "string",
                    "description": "Companies House registration number, e.g. '05187330'",
                },
            },
            "required": ["registration_number"],
        },
    },
    {
        "name": "ch_get_officers",
        "description": (
            "Get the list of current directors and active officers for a UK company from Companies House. "
            "Returns each officer's name, role, and appointment date. "
            "Use this to find out who the directors are for a company."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "registration_number": {
                    "type": "string",
                    "description": "Companies House registration number, e.g. '05187330'",
                },
            },
            "required": ["registration_number"],
        },
    },
    {
        "name": "ch_get_filed_accounts",
        "description": (
            "Get the most recently filed accounts for a UK company from Companies House. "
            "Returns filing dates, account types, and document URLs to view/download the accounts. "
            "Use this when the user wants to see or download a company's filed accounts or annual report."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "registration_number": {
                    "type": "string",
                    "description": "Companies House registration number, e.g. '05187330'",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Number of recent filings to return (default 5)",
                    "default": 5,
                },
            },
            "required": ["registration_number"],
        },
    },
]

HANDLERS = {
    "ch_search":             lambda args: ch_search(**args),
    "ch_lookup":             lambda args: ch_lookup(**args),
    "ch_get_officers":       lambda args: ch_get_officers(**args),
    "ch_get_filed_accounts": lambda args: ch_get_filed_accounts(**args),
}
