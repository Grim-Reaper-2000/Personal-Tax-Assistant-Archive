"""
Local reference library search tools.

Searches markdown documentation files stored in OneDrive to answer
questions about API capabilities, integration patterns, and product features.
"""

import os
import re
from typing import Any

# ── Reference file registry ───────────────────────────────────────────────────

# fixed 2026-08-07: bundled directly into the app under backend/reference_docs/ instead
# of pointing at a personal OneDrive path. This was the second portability bug of the
# day (after the tenants.json/product-issues-log.md ones) - a path under
# C:\Users\6069991\... would never resolve on a colleague's machine, distribution
# packaging or not. Bundling also let us redact the live secrets that were sitting in
# HighQ-API-How-To.md before it went out - see that file's header note.
_REF_BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reference_docs")

REFERENCE_FILES: dict[str, dict[str, Any]] = {
    "OCT": {
        "path": os.path.join(_REF_BASE, "OCT-Product-Reference.md"),
        "label": "OneSource Corporate Tax (OCT)",
        "tags": ["onesource", "oct", "corporate tax", "ct600", "dataset", "import", "report"],
    },
    "OCT_SHEETS": {
        "path": os.path.join(_REF_BASE, "OCT-Sheet-Metadata-Reference.md"),
        "label": "OCT Sheet Context Reference (import targets, analysedAs, Combined Analysis)",
        "tags": ["oct", "sheet", "import", "analysedAs", "combined analysis", "income statement",
                 "expense analysis", "blockcontext", "sheetcontext", "trial balance"],
    },
    "OSR": {
        "path": os.path.join(_REF_BASE, "OSR-Product-Reference.md"),
        "label": "OneSource Statutory Reporting (OSR)",
        "tags": ["osr", "statutory", "accounts", "annual accounts", "financial statements"],
    },
    "HighQ": {
        "path": os.path.join(_REF_BASE, "HighQ-API-How-To.md"),
        "label": "HighQ API How-To",
        "tags": ["highq", "isheet", "collaborate", "api", "xml", "bearer token"],
    },
    "Design": {
        "path": os.path.join(_REF_BASE, "Agent-Josh-Design-Vision.md"),
        "label": "Agent Josh Design Vision",
        "tags": ["agent josh", "design", "vision", "architecture", "capabilities"],
    },
    # fixed 2026-08-07: these 9 files were written to reference_docs/ during the same
    # session as the ones above, but never actually registered here - meaning
    # search_api_docs could not find DataFlow/DataHub/GLM/Platform Admin/OTP/External
    # Data/Orchestration/Calendar content at all, regardless of whether the files existed
    # on disk. Content and registration are two separate steps; this was missing the
    # second one.
    "OTP": {
        "path": os.path.join(_REF_BASE, "OTP-Product-Reference.md"),
        "label": "OneSource Tax Provision (OTP)",
        "tags": ["otp", "tax provision", "deferred tax", "etr", "bridge import", "subconsolidation", "unit", "odata"],
    },
    "PlatformAdmin": {
        "path": os.path.join(_REF_BASE, "Platform-Admin-Product-Reference.md"),
        "label": "ONESOURCE Platform Administration",
        "tags": ["platform admin", "users", "groups", "clients", "access control", "permissions", "administration.organizations"],
    },
    "Calendar": {
        "path": os.path.join(_REF_BASE, "Compliance-Deadlines-Reference.md"),
        "label": "ONESOURCE Calendar & Compliance Deadlines",
        "tags": ["calendar", "due date", "deadline", "obligation", "compliance", "authority", "overdue"],
    },
    "DataFlow": {
        "path": os.path.join(_REF_BASE, "DataFlow-Product-Reference.md"),
        "label": "ONESOURCE DataFlow (Next Gen)",
        "tags": ["dataflow", "request", "checkout", "checkin", "range", "nextgendataflow"],
    },
    "DataHub": {
        "path": os.path.join(_REF_BASE, "DataHub-Product-Reference.md"),
        "label": "ONESOURCE DataHub",
        "tags": ["datahub", "blueprint", "template", "ingestion", "job", "collection", "pipeline"],
    },
    "GLM": {
        "path": os.path.join(_REF_BASE, "GLM-Product-Reference.md"),
        "label": "ONESOURCE General Ledger Manager (GLM)",
        "tags": ["glm", "general ledger", "master trial balance", "recordset", "query service"],
    },
    "ExternalData": {
        "path": os.path.join(_REF_BASE, "External-Data-Reference.md"),
        "label": "External Data Sources (Companies House, HMRC, Legislation)",
        "tags": ["companies house", "hmrc", "manual", "legislation", "ctm", "bim", "ca", "intm", "cfm", "cg"],
    },
    "Orchestration": {
        "path": os.path.join(_REF_BASE, "Orchestration-Pipelines-Reference.md"),
        "label": "Agent Josh Orchestration & Pipelines",
        "tags": ["orchestration", "pipeline", "reconciliation", "board pack", "onboarding", "quality control", "dry run"],
    },
    "Limitations": {
        "path": os.path.join(_REF_BASE, "Known-Beta-Limitations.md"),
        "label": "Known Beta Limitations",
        "tags": ["limitation", "known issue", "not working", "beta", "blocked", "subscription"],
    },
}

# Products that aggregate across multiple files
_PRODUCT_FILES: dict[str, list[str]] = {
    "OCT":           ["OCT", "OCT_SHEETS"],
    "OSR":           ["OSR"],
    "OTP":           ["OTP"],
    "HIGHQ":         ["HighQ", "Design"],
    "PLATFORM":      ["PlatformAdmin"],
    "CALENDAR":      ["Calendar"],
    "DATAFLOW":      ["DataFlow"],
    "DATAHUB":       ["DataHub"],
    "GLM":           ["GLM"],
    "CH":            ["ExternalData"],   # Companies House docs now live in the shared External Data file
    "LEGISLATION":   ["ExternalData"],
    "ORCHESTRATION": ["Orchestration"],
    "LIMITATIONS":   ["Limitations"],
    "all":           list(REFERENCE_FILES.keys()),
}


def _read_file(path: str) -> str:
    """Read a file, returning empty string on any error."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except (OSError, IOError):
        return ""


def _extract_excerpts(text: str, keywords: list[str], context_chars: int = 300, max_excerpts: int = 5) -> list[str]:
    """
    Return up to max_excerpts text snippets around keyword matches (case-insensitive).
    Each snippet is context_chars characters either side of the match.
    """
    excerpts = []
    text_lower = text.lower()
    seen_positions: list[int] = []

    for kw in keywords:
        kl = kw.lower()
        start = 0
        while len(excerpts) < max_excerpts:
            pos = text_lower.find(kl, start)
            if pos == -1:
                break
            # Avoid duplicate overlapping excerpts
            if any(abs(pos - sp) < context_chars for sp in seen_positions):
                start = pos + 1
                continue
            seen_positions.append(pos)
            snip_start = max(0, pos - context_chars)
            snip_end   = min(len(text), pos + len(kl) + context_chars)
            snippet    = text[snip_start:snip_end].strip()
            # Add ellipsis markers
            if snip_start > 0:
                snippet = "…" + snippet
            if snip_end < len(text):
                snippet = snippet + "…"
            excerpts.append(snippet)
            start = pos + 1

    return excerpts[:max_excerpts]


# ── Public functions ──────────────────────────────────────────────────────────

async def search_api_docs(query: str, product: str | None = None) -> dict:
    """
    Searches the local reference library for API documentation relevant to the query.
    product: 'OCT', 'OSR', 'HighQ', 'CH', or None for all.
    Returns relevant excerpts (up to 2000 chars total).
    """
    try:
        # Determine which files to search
        if product:
            file_keys = _PRODUCT_FILES.get(product.upper(), list(REFERENCE_FILES.keys()))
        else:
            file_keys = list(REFERENCE_FILES.keys())

        # Tokenise query into keywords (skip very short words)
        stop = {"the", "and", "or", "of", "for", "to", "in", "a", "an", "with", "how", "do", "i", "does"}
        keywords = [w for w in re.split(r"\W+", query.lower()) if len(w) > 2 and w not in stop]
        if not keywords:
            keywords = [query.lower()]

        all_excerpts: list[dict] = []
        total_chars = 0

        for key in file_keys:
            info = REFERENCE_FILES[key]
            text = _read_file(info["path"])
            if not text:
                continue

            excerpts = _extract_excerpts(text, keywords, context_chars=250, max_excerpts=3)
            for exc in excerpts:
                if total_chars + len(exc) > 2000:
                    break
                all_excerpts.append({
                    "source": info["label"],
                    "excerpt": exc,
                })
                total_chars += len(exc)

            if total_chars >= 2000:
                break

        return {
            "query":       query,
            "product":     product or "all",
            "files_searched": [REFERENCE_FILES[k]["label"] for k in file_keys],
            "result_count": len(all_excerpts),
            "excerpts":    all_excerpts,
        }
    except Exception as e:
        return {"error": str(e)}


async def get_product_capabilities(product: str) -> dict:
    """
    Returns what Agent Josh can do with a given product.
    Lists available tools grouped by category.
    """
    try:
        from tools import ALL_TOOLS   # lazy import

        product_upper = product.strip().upper()

        orchestration_names = {
            "onboard_entity", "onboard_entities_bulk", "three_way_tax_reconciliation",
            "group_etr_bridge", "portfolio_risk_dashboard", "deadline_risk_register",
            "year_on_year_exception_report", "quality_control_pack", "preparer_daily_queue",
            "period_end_data_load", "osr_oct_profit_reconciliation",
            "osr_oct_line_reconciliation", "osr_oct_otp_line_reconciliation",
            "compliance_health_check", "period_end_board_pack", "sync_platform_coa_to_oct",
            "ai_map_and_approve_coa", "create_test_environment", "annual_compliance_kickoff",
            "load_trial_balance_to_oct", "load_trial_balance_to_osr",
            "setup_oct_expense_analysis", "populate_osr_tax_note_from_otp",
            "post_filing_true_up", "year_end_rollforward",
            "prepare_statutory_accounts_skeleton", "post_audit_adjustments_to_osr",
            "post_oct_tax_entries_to_osr", "prepare_ct_computation",
            "review_and_progress_ct_return", "file_ct_return", "datahub_to_oct_tb",
            "get_compliance_status_report",
        }
        calendar_names = {
            "onesource_get_due_dates", "onesource_get_due_date", "onesource_create_due_date",
            "onesource_create_custom_due_date", "onesource_update_due_date",
            "onesource_get_due_date_statuses", "onesource_get_due_date_filter_values",
            "onesource_get_calendar_fields", "onesource_list_authorities",
        }
        document_names = {
            "onesource_search_documents", "onesource_get_document",
            "onesource_download_document", "onesource_get_document_filters",
            "onesource_upload_document_to_calendar", "onesource_upload_document_to_workflow",
            "onesource_upload_document_to_dataflow",
        }
        workflow_names = {
            "onesource_search_workflow_instances", "onesource_search_workflow_tasks",
        }
        platform_names = {
            name for name in (tool["name"] for tool in ALL_TOOLS)
            if name.startswith("onesource_")
            and name not in calendar_names | document_names | workflow_names
            and name not in {"onesource_search_help", "onesource_provision_entity_from_ch"}
        }

        category_config: dict[str, dict[str, Any]] = {
            "SUITE": {"prefixes": ("oct_", "sr_", "df_", "dh_", "glm_", "otp_", "oit_", "ce_", "onesource_"), "names": orchestration_names},
            "OCT": {"prefixes": ("oct_",), "names": set()},
            "OSR": {"prefixes": ("sr_",), "names": set()},
            "DATAFLOW": {"prefixes": ("df_",), "names": set()},
            "DATAHUB": {"prefixes": ("dh_",), "names": set()},
            "GLM": {"prefixes": ("glm_",), "names": set()},
            "OTP": {"prefixes": ("otp_", "otp_odata_"), "names": set()},
            "OIT": {"prefixes": ("oit_",), "names": set()},
            "PLATFORM": {"prefixes": (), "names": platform_names},
            "CALENDAR": {"prefixes": (), "names": calendar_names},
            "COMMON_ENTITIES": {"prefixes": ("ce_",), "names": set()},
            "DOCUMENTS": {"prefixes": (), "names": document_names},
            "WORKFLOW": {"prefixes": (), "names": workflow_names},
            "ORCHESTRATION": {"prefixes": (), "names": orchestration_names},
            "HIGHQ": {"prefixes": ("highq_",), "names": {"get_morning_briefing", "check_filing_readiness", "get_group_tax_summary", "get_portfolio_analytics"}},
            "CH": {"prefixes": ("ch_",), "names": set()},
            "LEGISLATION": {"prefixes": (), "names": {"search_hmrc_manual", "get_hmrc_section", "search_legislation", "get_legislation_section", "get_hmrc_rate", "get_tax_calendar", "explain_tax_concept"}},
            "DOCS": {"prefixes": (), "names": {"search_api_docs", "get_product_capabilities"}},
        }
        alias_map = {
            "ONESOURCE": "SUITE", "ONESOURCE SUITE": "SUITE", "SUITE": "SUITE",
            "CORPORATE TAX": "OCT", "ONESOURCE CORPORATE TAX": "OCT",
            "STATUTORY": "OSR", "STATUTORY REPORTING": "OSR",
            "DATA FLOW": "DATAFLOW", "DATA HUB": "DATAHUB",
            "GENERAL LEDGER MANAGER": "GLM", "TAX PROVISION": "OTP",
            "INCOME TAX": "OIT", "ONESOURCE INCOME TAX": "OIT", "US INCOME TAX": "OIT",
            "PLATFORM ADMIN": "PLATFORM", "ADMIN": "PLATFORM",
            "ONESOURCE PLATFORM": "PLATFORM", "COMMON ENTITIES": "COMMON_ENTITIES",
            "COMMON ENTITY SERVICE": "COMMON_ENTITIES", "CES": "COMMON_ENTITIES",
            "ODMS": "DOCUMENTS", "DOCUMENT MANAGEMENT": "DOCUMENTS",
            "ONESOURCE DOCUMENTS": "DOCUMENTS", "ONESOURCE WORKFLOW": "WORKFLOW",
            "COMPANIES HOUSE": "CH", "COMPANIES": "CH",
            "HIGHQ COLLABORATE": "HIGHQ", "HMRC": "LEGISLATION",
            "HMRC MANUALS": "LEGISLATION",
        }
        resolved = alias_map.get(product_upper, product_upper)
        config = category_config.get(resolved)
        if config is None:
            return {
                "error": "unsupported_product",
                "message": f"No capability mapping is defined for '{product}'.",
                "product": product,
                "available_products": sorted(category_config),
                "tool_count": 0,
                "capabilities": [],
                "doc_excerpts": [],
            }
        matching = [
            tool for tool in ALL_TOOLS
            if tool["name"] in config["names"]
            or any(tool["name"].startswith(prefix) for prefix in config["prefixes"])
        ]
        category = resolved

        capabilities = [
            {"tool": t["name"], "description": t["description"][:120] + "…" if len(t["description"]) > 120 else t["description"]}
            for t in matching
        ]

        # Also pull doc excerpt for this product
        doc_product = {
            "PLATFORM": "PLATFORM", "COMMON_ENTITIES": "PLATFORM", "DOCUMENTS": "PLATFORM",
            "WORKFLOW": "PLATFORM", "SUITE": "all",
        }.get(resolved, resolved)
        doc_info = await search_api_docs(
            f"{product} capabilities overview",
            product=doc_product if doc_product in _PRODUCT_FILES else None,
        )

        return {
            "product":       product,
            "category":      category,
            "tool_count":    len(capabilities),
            "capabilities":  capabilities,
            "doc_excerpts":  doc_info.get("excerpts", [])[:2],
        }
    except Exception as e:
        return {"error": str(e)}


# ── Tool definitions for Claude ───────────────────────────────────────────────

TOOLS = [
    {
        "name": "search_api_docs",
        "description": (
            "Searches the local reference library for API documentation. "
            "Use when asked about API capabilities, integration options, or 'how do I...' "
            "questions about ONESOURCE or HighQ. "
            "product can be: OCT, OSR, HighQ, CH (or omit for all). "
            "Returns relevant excerpts from the reference files."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query":   {"type": "string", "description": "What to search for"},
                "product": {"type": "string", "description": "Optional: OCT, OSR, HighQ, CH"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_product_capabilities",
        "description": (
            "Returns what Agent Josh can do with a given product — lists all available tools "
            "and their descriptions for that product. "
            "Use when asked 'what can you do with X?' or 'what ONESOURCE operations are available?'. "
            "product: OCT, OSR, HighQ, CH, Legislation, or Docs."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "product": {"type": "string", "description": "Product name: OCT, OSR, HighQ, CH, Legislation, Docs"},
            },
            "required": ["product"],
        },
    },
]

HANDLERS = {
    "search_api_docs":        lambda args: search_api_docs(**args),
    "get_product_capabilities": lambda args: get_product_capabilities(**args),
}
