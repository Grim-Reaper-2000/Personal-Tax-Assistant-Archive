"""
onesource_workbook.py — workbook-aware report discovery for OneSource Corporate Tax.

The product manager's insight: report names map directly to SHEETIMPTYPE range name values
in the workbook XML. So "Provisions" report fetches from sheets where SHEETIMPTYPE = "Provisions".

This module builds a map: { "sheet_type_name" -> [report_ids] }
by reading report definitions and matching their names to known SHEETIMPTYPE patterns.

This solves the core problem of knowing which report to run for a given question.
"""

import re

# ── Known SHEETIMPTYPE → concept mappings ─────────────────────────────────────
# Built from UK Corporate Tax template knowledge + product manager's insight.
# Each entry maps a user concept to the report name pattern in OneSource.

CONCEPT_MAP = {
    # Income statement items
    "legal fees": ["legal and professional fees", "consulting, legal", "legal fees"],
    "legal": ["legal and professional fees", "consulting, legal", "legal fees"],
    "professional fees": ["legal and professional fees", "consulting, legal"],
    "admin": ["administrative expenses", "administration"],
    "depreciation": ["depreciation", "amortisation"],
    "entertaining": ["entertaining", "client entertaining"],
    "advertising": ["advertising"],
    "wages": ["wages", "employee wages", "salaries"],
    "interest": ["finance income", "finance costs", "interest", "loan relationship"],
    "dividends": ["dividends", "exempt dividends"],
    "rent": ["rent", "property"],

    # Tax adjustments
    "capital allowances": ["capital allowances", "annual investment allowance", "aia"],
    "disallowable": ["disallowable", "non-allowable", "non-deductible"],
    "group relief": ["group relief"],
    "research": ["research and development", "r&d", "rdec"],
    "losses": ["losses", "trading losses"],
    "provisions": ["provisions"],

    # Computation items
    "pbt": ["profit before tax", "profit/loss before tax"],
    "pctct": ["profits chargeable", "taxable profit"],
    "reconciliation": ["computation reconciliation", "computational reconciliation"],
}


def find_relevant_reports(question: str, report_definitions: list[dict]) -> list[dict]:
    """
    Given a natural language question and a list of report definitions,
    return the most relevant reports to run.

    Uses SHEETIMPTYPE concept mapping to find reports whose names match
    what the question is asking about.
    """
    q = question.lower()

    # Find which concepts the question mentions
    matched_concepts = []
    for concept, patterns in CONCEPT_MAP.items():
        if concept in q:
            matched_concepts.extend(patterns)

    if not matched_concepts:
        return []

    # Find reports whose names match any of the patterns
    scored = []
    for rep in report_definitions:
        name = rep.get("name", "").lower()
        # Only UK reports
        if "united kingdom" not in name and "uk" not in name:
            continue

        score = 0
        for pattern in matched_concepts:
            if pattern in name:
                score += 2
            elif any(word in name for word in pattern.split()):
                score += 1

        if score > 0:
            scored.append((score, rep))

    scored.sort(key=lambda x: -x[0])
    return [rep for _, rep in scored[:5]]


def get_sheetimptype_for_concept(concept: str) -> list[str]:
    """Return the SHEETIMPTYPE values that correspond to a given concept."""
    c = concept.lower()
    for key, patterns in CONCEPT_MAP.items():
        if key in c or c in key:
            return patterns
    return [c]


# ── Report classification ─────────────────────────────────────────────────────
# Known report IDs for UK that we have confirmed work
UK_REPORT_REGISTRY = {
    # Computation-level
    "computation_reconciliation": 366,    # SHEETIMPTYPE = various - full computation bridge
    "computation_reconciliation_tax": 341, # Computational Reconciliation Per Taxonomy
    "adjustment_of_profit": 353,          # Detailed adj of profit with tags
    "profits_gains": 327,                 # PCTCT summary

    # Specific schedules
    "capital_allowances": 328,            # Capital Allowance Reconciliation
    "capital_allowance_rates": 373,       # Computation Rates

    # Status
    "return_status": 410,
}

# Maps question keywords to the best report ID to run
KEYWORD_TO_REPORT = {
    "legal": 366,
    "professional": 366,
    "depreciation": 366,
    "entertaining": 366,
    "admin": 366,
    "disallow": 366,
    "reconcili": 366,
    "capital allowance": 328,
    "aia": 328,
    "wda": 328,
    "twdv": 312,
    "taxable profit": 327,
    "pctct": 327,
    "profits chargeable": 327,
    "pbt": 353,
    "profit before tax": 353,
    "adjustment": 353,
    "status": 410,
    "draft": 410,
    "filed": 410,
}


def best_report_for_question(question: str) -> int:
    """
    Return the single best report ID to run for a given question.
    Uses keyword matching against known UK report registry.
    Defaults to 366 (Computation Reconciliation) for most computation questions.
    """
    q = question.lower()
    for keyword, rep_id in KEYWORD_TO_REPORT.items():
        if keyword in q:
            return rep_id
    return 366  # default: Computation Reconciliation covers most UK questions
