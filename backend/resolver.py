"""
resolver.py — slot filling for financial queries.

Takes a user question, extracts entity names and periods mentioned,
matches them against the available OneSource datasets, and returns
a structured context object telling the panel what's confirmed and what's missing.
"""

import re
from dataclasses import dataclass, field


# ── Period extraction ─────────────────────────────────────────────────────────

MONTH_MAP = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6,
    "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}


def extract_years(text: str) -> list[int]:
    """Extract all 4-digit years (2000-2099) mentioned in the text."""
    return [int(y) for y in re.findall(r"\b(20\d{2})\b", text)]


def extract_periods(text: str) -> list[dict]:
    """
    Extract period references from text. Returns list of dicts with 'year' and optional 'month'.
    Handles: "2024", "year ending 31 December 2024", "FY2024", "2024/25", "Q1 2024" etc.
    """
    periods = []
    seen_years = set()
    text_lower = text.lower()

    # Pattern: "year ending [date] [year]" or "year ended [date] [year]"
    for m in re.finditer(r"year\s+end(?:ing|ed)\s+(?:\d{1,2}\s+)?(\w+)\s+(20\d{2})", text_lower):
        month_str, year_str = m.group(1), m.group(2)
        year = int(year_str)
        month = MONTH_MAP.get(month_str)
        if year not in seen_years:
            periods.append({"year": year, "month": month, "label": m.group(0)})
            seen_years.add(year)

    # Pattern: "FY2024" or "FY 2024"
    for m in re.finditer(r"\bfy\s*(20\d{2})\b", text_lower):
        year = int(m.group(1))
        if year not in seen_years:
            periods.append({"year": year, "label": f"FY{year}"})
            seen_years.add(year)

    # Pattern: "2024/25" or "2024-25"
    for m in re.finditer(r"\b(20\d{2})[/-]\d{2}\b", text_lower):
        year = int(m.group(1))
        if year not in seen_years:
            periods.append({"year": year, "label": m.group(0)})
            seen_years.add(year)

    # Plain years — only if nothing else found
    if not periods:
        for year in extract_years(text):
            if year not in seen_years:
                periods.append({"year": year, "label": str(year)})
                seen_years.add(year)

    return periods


# ── Entity/dataset matching ───────────────────────────────────────────────────

def normalise(s: str) -> str:
    """Lowercase, remove punctuation and common suffixes for fuzzy matching."""
    s = s.lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    # Remove common legal suffixes
    for suffix in ["limited", "ltd", "plc", "llp", "inc", "corp", "holdings", "group", "the"]:
        s = re.sub(rf"\b{suffix}\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def score_match(query_norm: str, dataset_name_norm: str) -> float:
    """
    Return a match score 0-1 between query entity name and dataset name.
    Uses word overlap — simple but effective for entity names.
    """
    q_words = set(query_norm.split())
    d_words = set(dataset_name_norm.split())
    if not q_words or not d_words:
        return 0.0
    overlap = q_words & d_words
    # Score = overlap / union, biased toward query coverage
    query_coverage = len(overlap) / len(q_words)
    dataset_coverage = len(overlap) / len(d_words)
    return (query_coverage * 0.7) + (dataset_coverage * 0.3)


def match_entities(question: str, datasets: list[dict], threshold: float = 0.4) -> list[dict]:
    """
    Extract entity candidates from the question and find matching datasets.
    Returns datasets sorted by match score above threshold.
    """
    # Build normalised dataset index
    indexed = [(d, normalise(d["name"])) for d in datasets]

    # Extract candidate entity phrases from the question.
    # We try noun phrases: sequences of capitalised words (2-5 words).
    candidates = re.findall(r"\b([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){1,4})\b", question)
    if not candidates:
        # Fallback: use the whole question
        candidates = [question]

    candidate_norms = [normalise(c) for c in candidates]

    scored = []
    seen_ids = set()
    for d, d_norm in indexed:
        best_score = 0.0
        for c_norm in candidate_norms:
            s = score_match(c_norm, d_norm)
            if s > best_score:
                best_score = s
        if best_score >= threshold and d["datasetId"] not in seen_ids:
            scored.append((best_score, d))
            seen_ids.add(d["datasetId"])

    scored.sort(key=lambda x: -x[0])
    return [d for _, d in scored]


# ── Main resolve function ─────────────────────────────────────────────────────

@dataclass
class ResolveResult:
    # Confirmed slots
    confirmed_datasets: list[dict] = field(default_factory=list)
    confirmed_periods: list[int] = field(default_factory=list)

    # What needs user input
    entity_candidates: list[dict] = field(default_factory=list)  # multiple matches to pick from
    period_missing: bool = False

    # Whether we have everything needed
    @property
    def ready(self) -> bool:
        return bool(self.confirmed_datasets) and bool(self.confirmed_periods)

    @property
    def needs_entity_pick(self) -> bool:
        return len(self.entity_candidates) > 1

    @property
    def needs_entity_confirm(self) -> bool:
        return len(self.entity_candidates) == 1 and not self.confirmed_datasets


def resolve(question: str, datasets: list[dict], confirmed_dataset_id: str | None = None, confirmed_period: int | None = None) -> ResolveResult:
    """
    Main entry point. Given a question and available datasets, return a ResolveResult
    indicating what's confirmed and what still needs user input.
    """
    result = ResolveResult()

    # ── Period ────────────────────────────────────────────────────────────────
    if confirmed_period:
        result.confirmed_periods = [confirmed_period]
    else:
        periods = extract_periods(question)
        if periods:
            result.confirmed_periods = [p["year"] for p in periods]
        else:
            result.period_missing = True

    # ── Entity/dataset ────────────────────────────────────────────────────────
    if confirmed_dataset_id:
        # User already confirmed — find dataset in list
        match = next((d for d in datasets if d["datasetId"] == confirmed_dataset_id), None)
        if match:
            result.confirmed_datasets = [match]
        return result

    # Try to match entity from question
    matched = match_entities(question, datasets)

    # ── Multi-period YoY auto-resolution ──────────────────────────────────────
    # If multiple periods are mentioned AND we can find exactly one dataset per period
    # for the matched entity, auto-confirm all of them — no picker needed.
    if len(result.confirmed_periods) > 1 and matched:
        datasets_per_period = {}
        for period in result.confirmed_periods:
            period_matches = [d for d in matched if d.get("year") == period]
            if len(period_matches) == 1:
                datasets_per_period[period] = period_matches[0]
            elif len(period_matches) > 1:
                # Still ambiguous for this period — take highest scored (first)
                datasets_per_period[period] = period_matches[0]

        if len(datasets_per_period) == len(result.confirmed_periods):
            # All periods resolved — auto-confirm, no picker
            result.confirmed_datasets = list(datasets_per_period.values())
            return result

    # Filter by confirmed period if we have one
    if result.confirmed_periods and matched:
        period_filtered = [d for d in matched if d.get("year") in result.confirmed_periods]
        if period_filtered:
            matched = period_filtered

    # ── Single period / entity resolution ─────────────────────────────────────
    if len(matched) == 0:
        result.entity_candidates = []
    elif len(matched) == 1:
        # Exactly one match — auto-confirm, no picker needed
        # Entity + period uniquely identifies a dataset; no need to ask
        result.confirmed_datasets = matched
        result.confirmed_periods = [matched[0].get("year")] if matched[0].get("year") else result.confirmed_periods
    else:
        # Still ambiguous — check if top match is significantly better scored
        # If entity name is clearly stated in question, the top match should be definitive
        entity_in_question = any(
            normalise(cand.split("—")[0].strip()) in normalise(question)
            for cand in [m.get("name", "") for m in matched[:3]]
        )
        if entity_in_question and len(matched) <= 3:
            # High confidence — auto-confirm top match per period
            result.confirmed_datasets = matched[:len(result.confirmed_periods)] if result.confirmed_periods else matched[:1]
        else:
            # Genuinely ambiguous — show picker (capped at 10)
            result.entity_candidates = matched[:10]

    return result
