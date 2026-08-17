"""
Companies House (UK) API connector.

Endpoint: https://api.company-information.service.gov.uk
Auth: HTTP Basic — API key as username, empty password.
The API key is read from the per-user Agent Josh configuration store.
"""

import base64
import hashlib
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

CH_BASE = "https://api.company-information.service.gov.uk"
CH_DOCUMENT_BASE = "https://document-api.company-information.service.gov.uk"
_COMPANY_NUMBER = re.compile(r"^(?:\d{8}|[A-Z]\d{7}|[A-Z]{2}\d{6})$")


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


async def _ch_document_get(
    path: str, *, accept: str = "application/json", follow_redirects: bool = False
) -> httpx.Response:
    async with httpx.AsyncClient(timeout=30, follow_redirects=follow_redirects) as client:
        response = await client.get(
            f"{CH_DOCUMENT_BASE}/{path.lstrip('/')}",
            headers={"Authorization": _ch_auth(), "Accept": accept},
        )
        response.raise_for_status()
        return response


def normalise_company_number(value: str) -> str:
    """Return the canonical eight-character UK company number or raise."""
    cleaned = re.sub(r"[\s-]+", "", str(value or "").upper())
    if cleaned.isdigit() and len(cleaned) <= 8:
        cleaned = cleaned.zfill(8)
    if not _COMPANY_NUMBER.fullmatch(cleaned):
        raise ValueError("registration_number must be a valid eight-character UK company number")
    return cleaned


def _normalise_company_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9]+", " ", str(value or "").upper()).strip()
    tokens = cleaned.split()
    replacements = {
        "LTD": "LIMITED",
        "PLC": "PUBLIC LIMITED COMPANY",
    }
    if tokens and tokens[-1] in replacements:
        tokens = tokens[:-1] + replacements[tokens[-1]].split()
    return " ".join(tokens)


def _document_id(document_metadata_url: str) -> str:
    parsed = urlparse(str(document_metadata_url or ""))
    path = parsed.path if parsed.scheme else str(document_metadata_url or "")
    parts = [part for part in path.split("/") if part]
    if len(parts) < 2 or parts[-2] != "document":
        raise ValueError("Companies House filing has no valid document metadata link")
    return parts[-1]


# ── Public functions ──────────────────────────────────────────────────────────

async def ch_lookup(registration_number: str) -> dict:
    """
    Look up a UK company by Companies House registration number.
    Returns company name, registered address, incorporation date, SIC codes,
    active director count, accounts reference date, and jurisdiction.
    If you only have a company name (not a number), use ch_search() first.
    """
    try:
        registration_number = normalise_company_number(registration_number)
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

        accounts = data.get("accounts", {})
        last_accounts = accounts.get("last_accounts", {})
        next_accounts = accounts.get("next_accounts", {})
        confirmation_statement = data.get("confirmation_statement", {})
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
            "last_accounts_made_up_to": last_accounts.get("made_up_to", ""),
            "last_accounts_type": last_accounts.get("type", ""),
            "next_accounts_due_on": next_accounts.get("due_on", ""),
            "next_accounts_period_end_on": next_accounts.get("period_end_on", ""),
            "confirmation_statement_last_made_up_to": confirmation_statement.get("last_made_up_to", ""),
            "confirmation_statement_next_due": confirmation_statement.get("next_due", ""),
            "has_been_liquidated": bool(data.get("has_been_liquidated", False)),
            "has_charges": bool(data.get("has_charges", False)),
            "has_insolvency_history": bool(data.get("has_insolvency_history", False)),
            "registered_office_is_in_dispute": bool(data.get("registered_office_is_in_dispute", False)),
            "active_directors": director_count,
            "source_url": f"{CH_BASE}/company/{registration_number}",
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
        registration_number = normalise_company_number(registration_number)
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
        registration_number = normalise_company_number(registration_number)
        data = await _ch_get(
            f"company/{registration_number}/filing-history",
            params={"items_per_page": max_results, "category": "accounts"},
        )
        items = data.get("items", [])
        results = []
        for item in items:
            links = item.get("links", {})
            document_url = links.get("document_metadata", "")
            try:
                document_id = _document_id(document_url)
            except ValueError:
                document_id = ""
            results.append({
                "date": item.get("date", ""),
                "description": item.get("description", ""),
                "type": item.get("type", ""),
                "document_url": document_url,
                "document_id": document_id,
                "transaction_id": links.get("self", "").split("/")[-1] if links.get("self") else "",
                "pages": item.get("pages"),
            })
        return {
            "company_number": registration_number,
            "total_filings": data.get("total_count", len(results)),
            "accounts": results,
            "source_url": f"{CH_BASE}/company/{registration_number}/filing-history?category=accounts",
        }
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return {"error": f"Company {registration_number} not found"}
        return {"error": f"Companies House API error: {e.response.status_code}"}
    except Exception as e:
        return {"error": str(e)}


async def ch_resolve_company(
    company_name: str | None = None, registration_number: str | None = None
) -> dict:
    """Resolve exactly one UK company and fail closed on every ambiguous name search."""
    supplied_name = str(company_name or "").strip()
    supplied_number = str(registration_number or "").strip()
    if bool(supplied_name) == bool(supplied_number):
        return {
            "status": "invalid_input",
            "resolved": False,
            "error": "provide_exactly_one_of_company_name_or_registration_number",
            "candidates": [],
        }

    if supplied_number:
        try:
            company_number = normalise_company_number(supplied_number)
        except ValueError as exc:
            return {
                "status": "invalid_input",
                "resolved": False,
                "error": str(exc),
                "candidates": [],
            }
        profile = await ch_lookup(company_number)
        if not profile.get("found"):
            return {
                "status": "not_found",
                "resolved": False,
                "error": profile.get("error", "company_not_found"),
                "candidates": [],
            }
        return {
            "status": "resolved",
            "resolved": True,
            "resolution_method": "registration_number",
            "company_number": profile["company_number"],
            "company_name": profile["company_name"],
            "profile": profile,
            "candidates": [],
        }

    search = await ch_search(supplied_name, items_per_page=100)
    if search.get("error"):
        return {
            "status": "source_error",
            "resolved": False,
            "error": search["error"],
            "candidates": [],
        }
    candidates = search.get("results", [])
    if int(search.get("total_results", len(candidates)) or 0) > len(candidates):
        return {
            "status": "ambiguous",
            "resolved": False,
            "error": "company_name_search_truncated",
            "query": supplied_name,
            "candidates": candidates,
        }
    query_key = _normalise_company_name(supplied_name)
    exact = [
        item for item in candidates
        if _normalise_company_name(item.get("company_name", "")) == query_key
    ]
    eligible = exact if exact else (candidates if len(candidates) == 1 and search.get("total_results", 0) == 1 else [])
    if len(eligible) != 1:
        return {
            "status": "ambiguous" if candidates else "not_found",
            "resolved": False,
            "error": "company_name_ambiguous" if candidates else "company_name_not_found",
            "query": supplied_name,
            "candidates": candidates,
            "exact_name_match_count": len(exact),
        }

    selected = eligible[0]
    profile = await ch_lookup(selected["company_number"])
    if not profile.get("found"):
        return {
            "status": "source_error",
            "resolved": False,
            "error": profile.get("error", "resolved_profile_unavailable"),
            "candidates": candidates,
        }
    return {
        "status": "resolved",
        "resolved": True,
        "resolution_method": "exact_legal_name" if exact else "single_search_result",
        "company_number": profile["company_number"],
        "company_name": profile["company_name"],
        "profile": profile,
        "candidates": candidates,
    }


async def ch_download_latest_accounts(registration_number: str) -> dict:
    """Return latest accounts metadata plus binary content for trusted internal workflows."""
    registration_number = normalise_company_number(registration_number)
    filings = await ch_get_filed_accounts(registration_number, max_results=100)
    if filings.get("error"):
        return {"success": False, "error": filings["error"]}
    available = [item for item in filings.get("accounts", []) if item.get("document_id")]
    latest = max(available, key=lambda item: item.get("date", ""), default=None)
    if latest is None:
        return {"success": False, "error": "no_filed_accounts_document"}

    document_id = latest["document_id"]
    try:
        metadata_response = await _ch_document_get(f"document/{document_id}")
        metadata = metadata_response.json()
        resources = metadata.get("resources", {})
        if "application/pdf" not in resources:
            return {
                "success": False,
                "error": "latest_accounts_pdf_unavailable",
                "document_id": document_id,
                "available_content_types": sorted(resources),
            }
        content_response = await _ch_document_get(
            f"document/{document_id}/content",
            accept="application/pdf",
            follow_redirects=True,
        )
        content = content_response.content
        if not content:
            return {"success": False, "error": "latest_accounts_document_empty", "document_id": document_id}
        retrieved_at = datetime.now(timezone.utc).isoformat()
        source_period = latest.get("date") or "undated"
        transaction_id = latest.get("transaction_id") or document_id
        filename = f"{registration_number}-accounts-{source_period}-{transaction_id}.pdf"
        return {
            "success": True,
            "company_number": registration_number,
            "filing": latest,
            "document_id": document_id,
            "document_metadata": metadata,
            "content_type": "application/pdf",
            "content_length": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
            "retrieved_at": retrieved_at,
            "source_metadata_url": f"{CH_DOCUMENT_BASE}/document/{document_id}",
            "source_content_url": f"{CH_DOCUMENT_BASE}/document/{document_id}/content",
            "filename": filename,
            "content": content,
        }
    except httpx.HTTPStatusError as exc:
        return {
            "success": False,
            "error": "companies_house_document_api_error",
            "http_status": exc.response.status_code,
            "document_id": document_id,
        }
    except Exception as exc:
        return {"success": False, "error": str(exc), "document_id": document_id}


async def ch_get_latest_accounts_evidence(registration_number: str) -> dict:
    """Retrieve and hash the actual latest accounts without returning binary content."""
    evidence = await ch_download_latest_accounts(registration_number)
    evidence.pop("content", None)
    return evidence


# ── Tool definitions for Claude ───────────────────────────────────────────────

TOOLS = [
    {
        "name": "ch_resolve_company",
        "description": (
            "Deterministically resolve exactly one UK company from a company name OR registration number. "
            "Name searches fail closed and return candidates when there is not exactly one safe match; this tool never selects the first fuzzy result."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "company_name": {"type": "string", "minLength": 1},
                "registration_number": {"type": "string", "minLength": 1},
            },
            "required": [],
        },
        "authorization": {"risk": "read_only", "classification_source": "official_companies_house_public_data_api:search+company_profile"},
    },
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
    {
        "name": "ch_get_latest_accounts_evidence",
        "description": (
            "Retrieve the actual latest filed accounts from the official Companies House Document API, "
            "verify PDF availability, and return its SHA-256, byte length, filing metadata and source provenance without exposing binary content."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "registration_number": {
                    "type": "string",
                    "description": "Canonical UK company number, e.g. '05187330' or 'SC123456'",
                }
            },
            "required": ["registration_number"],
        },
        "authorization": {"risk": "read_only", "classification_source": "official_companies_house_document_api:metadata+content"},
    },
]

HANDLERS = {
    "ch_resolve_company":        lambda args: ch_resolve_company(**args),
    "ch_search":             lambda args: ch_search(**args),
    "ch_lookup":             lambda args: ch_lookup(**args),
    "ch_get_officers":       lambda args: ch_get_officers(**args),
    "ch_get_filed_accounts": lambda args: ch_get_filed_accounts(**args),
    "ch_get_latest_accounts_evidence": lambda args: ch_get_latest_accounts_evidence(**args),
}
