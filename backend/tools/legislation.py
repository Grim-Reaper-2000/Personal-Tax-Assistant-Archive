"""
UK legislation and HMRC manual search tools.

All endpoints are public — no authentication required.

Sources:
  - GOV.UK Search API  : https://www.gov.uk/api/search.json
  - GOV.UK Content API : https://www.gov.uk/api/content/...
  - legislation.gov.uk : https://www.legislation.gov.uk/
"""

import asyncio
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

import httpx

# ── Helpers ───────────────────────────────────────────────────────────────────

# HMRC manual abbreviation → slug
MANUAL_SLUG_MAP: dict[str, str] = {
    "CTM":  "corporate-tax-manual",
    "BIM":  "business-income-manual",
    "CA":   "capital-allowances-manual",
    "INTM": "international-manual",
    "CFM":  "corporate-finance-manual",
    "CG":   "capital-gains-manual",
}

# Known statute shortcuts: abbreviation → (leg_type, year, number)
KNOWN_STATUTES: dict[str, tuple[str, int, int]] = {
    "CTA2009":   ("ukpga", 2009, 4),
    "CTA 2009":  ("ukpga", 2009, 4),
    "CTA2010":   ("ukpga", 2010, 4),
    "CTA 2010":  ("ukpga", 2010, 4),
    "TCGA1992":  ("ukpga", 1992, 12),
    "TCGA 1992": ("ukpga", 1992, 12),
    "ITTOIA2005":("ukpga", 2005, 5),
    "ITTOIA 2005":("ukpga", 2005, 5),
    "ITA2007":   ("ukpga", 2007, 3),
    "ITA 2007":  ("ukpga", 2007, 3),
    "TIOPA2010": ("ukpga", 2010, 8),
    "TIOPA 2010":("ukpga", 2010, 8),
}

# legislation.gov.uk CLML namespace
LEG_NS = "http://www.legislation.gov.uk/namespaces/legislation"


class _HTMLStripper(HTMLParser):
    """Minimal HTML-to-plaintext converter."""
    def __init__(self):
        super().__init__()
        self._parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def result(self) -> str:
        text = " ".join(self._parts)
        # Collapse excessive whitespace
        return re.sub(r"\s{2,}", " ", text).strip()


def _strip_html(html: str) -> str:
    stripper = _HTMLStripper()
    try:
        stripper.feed(html)
        return stripper.result()
    except Exception:
        return re.sub(r"<[^>]+>", " ", html).strip()


async def _get_with_retry(
    url: str,
    params: dict | None = None,
    headers: dict | None = None,
    timeout: int = 15,
    accept_202: bool = False,
) -> httpx.Response:
    """
    GET with rate-limit (429) handling and optional 202-retry for legislation.gov.uk.
    - 429: wait 10 s, retry once.
    - 202: wait 5 s, retry up to 2 times (legislation.gov.uk content generation).
    """
    for attempt in range(3):
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            r = await client.get(url, params=params, headers=headers or {})

        if r.status_code == 429:
            if attempt < 2:
                await asyncio.sleep(10)
                continue
            r.raise_for_status()

        if accept_202 and r.status_code == 202:
            if attempt < 2:
                await asyncio.sleep(5)
                continue
            # Give up — return the 202 so the caller can handle it
            return r

        return r

    return r  # fallback (shouldn't reach here)


# ── Tool 1: search_hmrc_manual ─────────────────────────────────────────────────

async def search_hmrc_manual(
    query: str,
    manual: str | None = None,
    count: int = 10,
) -> dict:
    """
    Search HMRC internal manuals via the GOV.UK Search API.
    manual: abbreviation (CTM, BIM, CA, INTM, CFM, CG) or full slug.
    Returns a list of matching sections with section_id, title, link, manual_name.
    """
    try:
        params: dict[str, object] = {
            "q": query,
            "filter_format": "hmrc_manual_section",
            "count": min(int(count), 20),
        }

        # Resolve manual abbreviation → slug and include in query
        if manual:
            slug = MANUAL_SLUG_MAP.get(manual.upper(), manual.lower())
            # GOV.UK search API doesn't support filter_manual_slug directly
            # Instead restrict by including the manual name in the query
            params["q"] = f"{query} {slug.replace('-', ' ')}"

        r = await _get_with_retry(
            "https://www.gov.uk/api/search.json",
            params=params,
        )
        if r.status_code == 404:
            return {"query": query, "results": [], "message": "No results found."}
        r.raise_for_status()
        data = r.json()

        results = []
        for item in data.get("results", []):
            link = item.get("link", "")
            # Extract section_id from link like /hmrc-internal-manuals/corporate-tax-manual/ctm01005
            section_id = link.rstrip("/").split("/")[-1].upper() if link else ""
            manual_name = item.get("manual", {}).get("title", "") if isinstance(item.get("manual"), dict) else ""
            results.append({
                "section_id":  section_id,
                "title":       item.get("title", ""),
                "link":        f"https://www.gov.uk{link}" if link.startswith("/") else link,
                "manual_name": manual_name or item.get("index_topics", [""])[0] if item.get("index_topics") else manual_name,
            })

        return {
            "query": query,
            "manual_filter": manual or "all",
            "total": data.get("total", len(results)),
            "results": results,
        }
    except Exception as e:
        return {"error": str(e)}


# ── Tool 2: get_hmrc_section ───────────────────────────────────────────────────

async def get_hmrc_section(manual_slug: str, section_id: str) -> dict:
    """
    Fetch the full text of a specific HMRC manual section via the GOV.UK Content API.
    manual_slug: e.g. 'corporate-tax-manual'
    section_id:  e.g. 'CTM01005'
    """
    try:
        # Resolve abbreviation if passed as manual_slug
        slug = MANUAL_SLUG_MAP.get(manual_slug.upper(), manual_slug.lower())
        sid  = section_id.lower()

        r = await _get_with_retry(
            f"https://www.gov.uk/api/content/hmrc-internal-manuals/{slug}/{sid}",
        )
        if r.status_code == 404:
            return {
                "error": f"Section {section_id} not found in {slug}. "
                         "Use search_hmrc_manual to find the correct section ID."
            }
        r.raise_for_status()
        data = r.json()

        details = data.get("details", {})
        body_html = details.get("body", "")
        body_text = _strip_html(body_html) if body_html else ""

        # Breadcrumbs
        breadcrumbs = [
            b.get("title", "") for b in data.get("links", {}).get("parent", [])
            if b.get("title")
        ]

        return {
            "section_id":  section_id.upper(),
            "manual_slug": slug,
            "title":       data.get("title", ""),
            "body":        body_text[:8000],   # cap to avoid blowing context window
            "updated_at":  data.get("public_updated_at", ""),
            "url":         f"https://www.gov.uk/hmrc-internal-manuals/{slug}/{sid}",
            "breadcrumbs": breadcrumbs,
        }
    except Exception as e:
        return {"error": str(e)}


# ── Tool 3: search_legislation ────────────────────────────────────────────────

async def search_legislation(
    query: str,
    leg_type: str = "ukpga",
    year: int | None = None,
) -> dict:
    """
    Search UK legislation by title via legislation.gov.uk Atom feed.
    leg_type defaults to ukpga (UK Public General Acts).
    Returns matching acts with title, year, number, type, url.
    """
    try:
        params: dict[str, object] = {
            "title": query,
            "type": leg_type,
            "results-count": 20,
        }
        if year:
            params["year"] = year

        await asyncio.sleep(0.5)   # polite delay for legislation.gov.uk

        r = await _get_with_retry(
            "https://www.legislation.gov.uk/search/data.feed",
            params=params,
            headers={"Accept": "application/atom+xml"},
        )
        if r.status_code == 404:
            return {"query": query, "results": [], "message": "No results found."}
        r.raise_for_status()

        # Parse Atom feed
        try:
            root = ET.fromstring(r.text)
        except ET.ParseError as exc:
            return {"error": f"Failed to parse Atom feed: {exc}"}

        atom_ns = "http://www.w3.org/2005/Atom"
        dc_ns   = "http://purl.org/dc/elements/1.1/"

        results = []
        for entry in root.findall(f"{{{atom_ns}}}entry"):
            title_el = entry.find(f"{{{atom_ns}}}title")
            link_el  = entry.find(f"{{{atom_ns}}}link[@rel='alternate']")
            if link_el is None:
                link_el = entry.find(f"{{{atom_ns}}}link")

            link_href = (link_el.get("href", "") if link_el is not None else "")

            # Extract year/number/type from URL like
            # https://www.legislation.gov.uk/ukpga/2009/4
            parts = link_href.rstrip("/").split("/")
            l_type = parts[-3] if len(parts) >= 3 else leg_type
            l_year = parts[-2] if len(parts) >= 2 else str(year or "")
            l_num  = parts[-1] if len(parts) >= 1 else ""

            results.append({
                "title":  title_el.text.strip() if title_el is not None and title_el.text else "",
                "year":   l_year,
                "number": l_num,
                "type":   l_type,
                "url":    link_href,
            })

        return {
            "query":   query,
            "type":    leg_type,
            "total":   len(results),
            "results": results,
        }
    except Exception as e:
        return {"error": str(e)}


# ── Tool 4: get_legislation_section ───────────────────────────────────────────

async def get_legislation_section(
    leg_type: str,
    year: int,
    number: int,
    section: str | int,
) -> dict:
    """
    Fetch the text of a specific section of UK legislation via legislation.gov.uk XML.
    Parses CLML XML and extracts all leg:Text elements.
    Handles HTTP 202 (content generating) with retry.
    """
    try:
        await asyncio.sleep(0.5)   # polite delay

        url = (
            f"https://www.legislation.gov.uk"
            f"/{leg_type}/{year}/{number}/section/{section}/data.xml"
        )

        r = await _get_with_retry(url, accept_202=True)

        if r.status_code == 404:
            return {
                "error": (
                    f"Section {section} not found in {leg_type}/{year}/{number}. "
                    "Check the section number or try search_legislation to confirm the act details."
                )
            }
        if r.status_code == 202:
            return {
                "error": (
                    "legislation.gov.uk is still generating this content. "
                    "Please try again in a few seconds."
                )
            }
        r.raise_for_status()

        # Parse CLML XML
        try:
            root = ET.fromstring(r.content)
        except ET.ParseError as exc:
            return {"error": f"Failed to parse legislation XML: {exc}"}

        # Extract title from P1 or Number/Title elements
        title = ""
        ns = LEG_NS
        for tag in [f"{{{ns}}}Title", f"{{{ns}}}Number"]:
            el = root.find(f".//{tag}")
            if el is not None and el.text:
                title = el.text.strip()
                break

        # Extract all Text elements and join
        text_parts: list[str] = []
        for text_el in root.findall(f".//{{{ns}}}Text"):
            # Get all text content including tail text of child elements
            raw = "".join(text_el.itertext()).strip()
            if raw:
                text_parts.append(raw)

        full_text = "\n\n".join(text_parts) if text_parts else ""

        # Cap at 8000 chars to stay within context budget
        if len(full_text) > 8000:
            full_text = full_text[:8000] + "\n\n[truncated — section continues]"

        return {
            "section_number": str(section),
            "title":          title,
            "text":           full_text,
            "url":            url.replace("/data.xml", ""),
            "act":            f"{leg_type}/{year}/{number}",
        }
    except Exception as e:
        return {"error": str(e)}


# ── Additional tools ─────────────────────────────────────────────────────────

# Hard-coded current UK tax rates (FY2025/26) as authoritative fallback
_KNOWN_RATES = {
    "ct_main_rate":            {"rate": "25%", "effective": "FY2023 onwards", "source": "Finance Act 2021"},
    "ct_small_profits_rate":   {"rate": "19%", "threshold": "£50,000", "source": "Finance Act 2021"},
    "ct_marginal_relief_lower": {"amount": "£50,000"},
    "ct_marginal_relief_upper": {"amount": "£250,000"},
    "bank_surcharge":          {"rate": "3%", "effective": "FY2023 onwards"},
    "diverted_profits_tax":    {"rate": "31%", "effective": "FY2023 onwards"},
    "income_tax_basic":        {"rate": "20%", "band": "£12,570–£50,270"},
    "income_tax_higher":       {"rate": "40%", "band": "£50,270–£125,140"},
    "income_tax_additional":   {"rate": "45%", "band": "Over £125,140"},
    "capital_gains_basic":     {"rate": "18%", "effective": "October 2024 onwards"},
    "capital_gains_higher":    {"rate": "24%", "effective": "October 2024 onwards"},
}


async def get_hmrc_rate(rate_type: str, tax_year: str | None = None) -> dict:
    """
    Returns current UK tax rates. Falls back to hard-coded known rates if HMRC manual
    search is unavailable. rate_type e.g. 'corporation tax', 'CT main rate', 'CGT', 'income tax'.
    """
    try:
        rt = rate_type.lower()

        # Try HMRC manual search first
        if "corporation" in rt or "ct" in rt:
            manual, query = "CTM", "corporation tax rate"
        elif "capital gains" in rt or "cgt" in rt:
            manual, query = "CG", "capital gains tax rates"
        elif "income tax" in rt:
            manual, query = "BIM", "income tax rates bands"
        elif "bank" in rt:
            manual, query = "CTM", "bank surcharge rate"
        elif "diverted" in rt:
            manual, query = "INTM", "diverted profits tax rate"
        else:
            manual, query = "CTM", f"{rate_type} rate"

        search_result = await search_hmrc_manual(query=query, manual=manual, count=3)

        return {
            "rate_type":    rate_type,
            "tax_year":     tax_year or "FY2025/26",
            "known_rates":  _KNOWN_RATES,
            "hmrc_search":  search_result.get("results", []),
            "note": "Known rates hard-coded from Finance Act 2021/2024. Always verify against current HMRC guidance.",
        }
    except Exception as e:
        return {"error": str(e), "known_rates": _KNOWN_RATES}


async def get_tax_calendar(jurisdiction: str = "UK") -> dict:
    """
    Returns key UK tax dates and deadlines. Covers CT payment, returns, and CH filing deadlines.
    """
    return {
        "jurisdiction": jurisdiction,
        "corporation_tax": {
            "ct_return_deadline":        "12 months after end of accounting period",
            "ct_payment_small":          "9 months and 1 day after end of accounting period",
            "ct_payment_large_qip_1":    "6 months 14 days into accounting period",
            "ct_payment_large_qip_2":    "9 months 14 days into accounting period",
            "ct_payment_large_qip_3":    "3 months 14 days after end of accounting period",
            "ct_payment_large_qip_4":    "3 months 14 days after CT due date",
            "large_company_threshold":   "Taxable profit > £1.5m (or group equivalent)",
        },
        "companies_house": {
            "accounts_filing_deadline":  "9 months after end of accounting period (private), 6 months (public)",
            "confirmation_statement":    "Within 14 days of review period end (annually)",
        },
        "vat": {
            "return_deadline":           "1 month and 7 days after end of VAT period",
            "payment_deadline":          "Same as return — via Making Tax Digital",
        },
        "employer": {
            "paye_monthly":              "19th of following month (22nd electronic)",
            "p60_deadline":              "31 May",
            "p11d_deadline":             "6 July",
        },
        "source": "HMRC official guidance — verify specific dates at gov.uk/hmrc",
    }


# Concept → HMRC manual mapping
_CONCEPT_MANUAL_MAP: dict[str, tuple[str, str]] = {
    "associated companies":      ("CTM", "associated companies"),
    "qip":                       ("CTM", "quarterly instalment payment large company"),
    "group relief":              ("CTM", "group relief surrenderable losses"),
    "loan relationships":        ("CTM", "loan relationships creditor debtor"),
    "intangible assets":         ("CTM", "intangible assets regime"),
    "hybrid mismatch":           ("INTM", "hybrid mismatch arrangement"),
    "transfer pricing":          ("INTM", "transfer pricing UK legislation"),
    "cfc":                       ("INTM", "controlled foreign company CFC rules"),
    "r&d":                       ("CTM", "research development enhanced deduction"),
    "capital allowances":        ("CA", "plant and machinery annual investment allowance"),
    "loss relief":               ("CTM", "trading losses carry forward"),
    "corporate interest":        ("CFM", "corporate interest restriction"),
    "substantial shareholding":  ("CTM", "substantial shareholding exemption"),
    "diverted profits":          ("INTM", "diverted profits tax"),
}


async def explain_tax_concept(concept: str) -> dict:
    """
    Explains a UK tax concept with HMRC manual references.
    Searches the appropriate HMRC manual and returns guidance with citations.
    """
    try:
        cl = concept.lower().strip()

        # Find best manual/query
        manual, query = "CTM", concept
        for key, (m, q) in _CONCEPT_MANUAL_MAP.items():
            if key in cl:
                manual, query = m, q
                break

        search_result = await search_hmrc_manual(query=query, manual=manual, count=5)
        results = search_result.get("results", [])

        # Fetch first result's full text
        first_text = {}
        if results:
            first = results[0]
            link = first.get("link", "")
            parts = link.rstrip("/").split("/")
            if len(parts) >= 2:
                section_id = parts[-1].upper()
                slug = parts[-3] if len(parts) >= 3 else manual.lower()
                first_text = await get_hmrc_section(slug, section_id)

        return {
            "concept":       concept,
            "manual":        manual,
            "search_results": results,
            "primary_section": first_text,
            "note": f"Always verify against current HMRC guidance. Manual: {MANUAL_SLUG_MAP.get(manual, manual)}",
        }
    except Exception as e:
        return {"error": str(e)}


# ── Tool definitions for Claude ───────────────────────────────────────────────

TOOLS = [
    {
        "name": "search_hmrc_manual",
        "description": (
            "Search HMRC internal manuals using the GOV.UK Search API. "
            "Returns matching section titles and IDs. "
            "Use this first to find the right section, then call get_hmrc_section for the full text. "
            "manual can be an abbreviation: CTM (Corporation Tax), BIM (Business Income), "
            "CA (Capital Allowances), INTM (International), CFM (Corporate Finance), CG (Capital Gains)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search terms, e.g. 'loan relationships' or 'connected party definition'",
                },
                "manual": {
                    "type": "string",
                    "description": "Optional manual abbreviation or slug: CTM, BIM, CA, INTM, CFM, CG",
                },
                "count": {
                    "type": "integer",
                    "description": "Number of results to return (default 10, max 20)",
                    "default": 10,
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_hmrc_section",
        "description": (
            "Get the full text of a specific HMRC manual section from GOV.UK. "
            "Use after search_hmrc_manual to retrieve the actual guidance. "
            "Cite the section ID in your response (e.g. 'per CTM01005...')."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "manual_slug": {
                    "type": "string",
                    "description": "Manual slug or abbreviation, e.g. 'corporate-tax-manual' or 'CTM'",
                },
                "section_id": {
                    "type": "string",
                    "description": "Section identifier, e.g. 'CTM01005'",
                },
            },
            "required": ["manual_slug", "section_id"],
        },
    },
    {
        "name": "search_legislation",
        "description": (
            "Search UK legislation by title on legislation.gov.uk. "
            "Returns matching acts with title, year, number, type, and URL. "
            "leg_type defaults to ukpga (UK Public General Acts). "
            "Known shortcuts — use get_legislation_section directly: "
            "CTA 2009=ukpga/2009/4, CTA 2010=ukpga/2010/4, TCGA 1992=ukpga/1992/12, "
            "ITTOIA 2005=ukpga/2005/5, ITA 2007=ukpga/2007/3, TIOPA 2010=ukpga/2010/8."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Title search term, e.g. 'Corporation Tax Act'",
                },
                "leg_type": {
                    "type": "string",
                    "description": "Legislation type: ukpga (default), uksi, ukdsi, asp, etc.",
                    "default": "ukpga",
                },
                "year": {
                    "type": "integer",
                    "description": "Optional year filter",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_legislation_section",
        "description": (
            "Get the text of a specific section of UK legislation from legislation.gov.uk. "
            "Use the known statute coordinates directly without searching: "
            "CTA 2009 s.1 → get_legislation_section('ukpga', 2009, 4, 1), "
            "CTA 2010 s.4 → get_legislation_section('ukpga', 2010, 4, 4), "
            "TCGA 1992 s.1 → get_legislation_section('ukpga', 1992, 12, 1). "
            "Handles HTTP 202 (content generating) with automatic retry."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "leg_type": {
                    "type": "string",
                    "description": "Legislation type, e.g. 'ukpga'",
                },
                "year": {
                    "type": "integer",
                    "description": "Year of the act, e.g. 2009",
                },
                "number": {
                    "type": "integer",
                    "description": "Chapter/number of the act, e.g. 4",
                },
                "section": {
                    "type": "string",
                    "description": "Section number or identifier, e.g. '1' or '1A'",
                },
            },
            "required": ["leg_type", "year", "number", "section"],
        },
    },
    {
        "name": "get_hmrc_rate",
        "description": (
            "Returns current UK tax rates for a given type: CT main rate (25%), "
            "small profits rate (19%), bank surcharge, diverted profits tax, income tax bands, CGT rates. "
            "Searches HMRC manuals and returns hard-coded known rates as fallback. "
            "Always cite the source. rate_type e.g. 'corporation tax', 'CGT', 'income tax'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "rate_type": {"type": "string", "description": "e.g. 'corporation tax', 'CGT', 'income tax'"},
                "tax_year":  {"type": "string", "description": "Optional tax year e.g. '2025/26'"},
            },
            "required": ["rate_type"],
        },
    },
    {
        "name": "get_tax_calendar",
        "description": (
            "Returns key UK tax dates and deadlines: CT payment dates (QIPs for large companies), "
            "CT return deadline, Companies House filing dates, VAT, PAYE. "
            "Use when asked about when something is due."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "jurisdiction": {"type": "string", "description": "Default UK", "default": "UK"},
            },
            "required": [],
        },
    },
    {
        "name": "explain_tax_concept",
        "description": (
            "Explains a UK tax concept with HMRC manual references. "
            "Concepts include: associated companies, QIP, group relief, loan relationships, "
            "intangible assets, hybrid mismatch, transfer pricing, CFC rules, R&D, "
            "capital allowances, loss relief, corporate interest restriction, "
            "substantial shareholding exemption, diverted profits tax."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "concept": {"type": "string", "description": "Tax concept to explain"},
            },
            "required": ["concept"],
        },
    },
]

HANDLERS = {
    "search_hmrc_manual":      lambda args: search_hmrc_manual(**args),
    "get_hmrc_section":        lambda args: get_hmrc_section(**args),
    "search_legislation":      lambda args: search_legislation(**args),
    "get_legislation_section": lambda args: get_legislation_section(**args),
    "get_hmrc_rate":           lambda args: get_hmrc_rate(**args),
    "get_tax_calendar":        lambda args: get_tax_calendar(**args),
    "explain_tax_concept":     lambda args: explain_tax_concept(**args),
}
