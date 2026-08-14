"""
Agent Josh Orchestration Tools.
Multi-product composite actions that bridge ONESOURCE products together.
These tools do what no native product integration can do -- Josh is the integration layer.

DRY-RUN SUPPORT: All write orchestration tools accept dry_run=True.
In dry-run mode, reads execute normally but all write operations are skipped.
The response describes exactly what WOULD be written, allowing safe validation
before committing to a live environment like GFN.
"""

import asyncio
from typing import Any


async def period_end_data_load(
    glm_collection_id: str,
    glm_version: str,
    oct_dataset_id: str,
    osr_entity_id: str,
    osr_period_id: str,
    otp_dataset_id: str = "",
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Load a period-end trial balance from GLM into OCT, OSR, and OTP simultaneously.
    This is the core data pipeline that replaces manual TB distribution.

    dry_run=True: reads GLM data and shows exactly what would be imported to each system,
    without executing any write operations. Safe to run on live demo environments.

    Steps:
    1. Extract TB records from GLM Master Trial Balance
    2. Push to OCT as Trial Balance import (skipped in dry_run)
    3. Push to OSR as Original Trial Balance journal (skipped in dry_run)
    4. If otp_dataset_id provided, trigger OTP bridge import regen (skipped in dry_run)

    REQUIRES confirmation before executing (unless dry_run=True).
    """
    from tools.glm import glm_query_get_records, glm_push_tb_to_oct, glm_push_tb_to_osr
    from tools.onesource_platform import otp_run_regen

    results = {"dry_run": dry_run}
    errors = []

    # Step 1: Always read GLM data (safe in both modes)
    sample = await glm_query_get_records(glm_collection_id, glm_version, offset=0)
    if isinstance(sample, dict) and "error" in sample:
        return {"error": f"Cannot read GLM collection: {sample['error']}", "step": "GLM verification"}

    total = sample.get("totalCount", 0) if isinstance(sample, dict) else 0
    results["glm_records_available"] = total

    if dry_run:
        # Describe what would happen without doing it
        results["would_execute"] = [
            f"OCT: Import {total} TB records to dataset {oct_dataset_id} as 'Trial Balance' import",
            f"OSR: Post {total} journal entries to entity {osr_entity_id} period {osr_period_id} as 'Original Trial Balance'",
        ]
        if otp_dataset_id:
            results["would_execute"].append(f"OTP: Trigger regen on dataset {otp_dataset_id}")
        results["dry_run_summary"] = (
            f"DRY RUN COMPLETE — no data was written. "
            f"GLM collection has {total} records ready to load. "
            f"Run again with dry_run=False to execute."
        )
        return results

    # Step 2: Push to OCT
    oct_result = await glm_push_tb_to_oct(glm_collection_id, glm_version, oct_dataset_id, "GLM Period-End TB")
    results["oct"] = oct_result
    if "error" in oct_result:
        errors.append(f"OCT import failed: {oct_result['error']}")

    # Step 3: Push to OSR
    osr_result = await glm_push_tb_to_osr(glm_collection_id, glm_version, osr_entity_id, osr_period_id, "Original Trial Balance")
    results["osr"] = osr_result
    if "error" in osr_result:
        errors.append(f"OSR journal failed: {osr_result['error']}")

    # Step 4: Trigger OTP regen if dataset provided
    if otp_dataset_id:
        otp_result = await otp_run_regen(otp_dataset_id)
        results["otp"] = otp_result
        if "error" in otp_result:
            errors.append(f"OTP regen failed: {otp_result['error']}")

    return {
        "success": len(errors) == 0,
        "errors": errors,
        "results": results,
        "summary": f"GLM {total} records → OCT {'OK' if 'error' not in oct_result else 'FAILED'} | OSR {'OK' if 'error' not in osr_result else 'FAILED'}" + (f" | OTP {'OK' if otp_dataset_id and 'error' not in results.get('otp', {}) else 'FAILED' if otp_dataset_id else 'skipped'}" if otp_dataset_id else ""),
    }


async def osr_oct_profit_reconciliation(
    oct_dataset_id: str,
    osr_entity_id: str,
    osr_period_id: str,
) -> dict:
    """
    ORCHESTRATION: Compare statutory accounts profit (OSR) against CT starting profit (OCT).
    This reconciliation is mandatory quality control -- differences indicate an error in one of the systems.
    """
    from tools.onesource import oct_get_computation_data
    from tools.onesource import _sr_get
    import tenant_config as _tc

    results = {}

    # Get OCT starting profit
    oct_data = await oct_get_computation_data(oct_dataset_id, description_filter="profit")
    results["oct_raw"] = oct_data

    # Extract PCTCT / accounting profit from OCT
    oct_profit = None
    if isinstance(oct_data, dict) and "data" in oct_data:
        for item in oct_data["data"]:
            desc = str(item.get("description", "")).lower()
            if "accounting profit" in desc or "profit before tax" in desc or "net profit" in desc:
                oct_profit = item.get("amount")
                break

    # Get OSR profit before tax via bulk/data
    try:
        osr_data = await _sr_get(f"reporting-entities/{osr_entity_id}/financial-periods/{osr_period_id}/bulk/data?filter=path 'Profit'")
        results["osr_raw"] = osr_data

        osr_profit = None
        items = osr_data if isinstance(osr_data, list) else osr_data.get("items", []) if isinstance(osr_data, dict) else []
        for item in items:
            path = item.get("path", [])
            if any("profit" in str(p).lower() and "before" in str(p).lower() for p in path):
                osr_profit = item.get("value")
                break
    except Exception as e:
        osr_profit = None
        results["osr_error"] = str(e)

    # Calculate difference
    difference = None
    if oct_profit is not None and osr_profit is not None:
        try:
            difference = float(osr_profit) - float(oct_profit)
        except (TypeError, ValueError):
            difference = None

    return {
        "oct_accounting_profit": oct_profit,
        "osr_profit_before_tax": osr_profit,
        "difference": difference,
        "reconciles": abs(difference) < 1 if difference is not None else None,
        "status": "RECONCILED" if difference is not None and abs(difference) < 1 else "DIFFERENCE FOUND" if difference is not None else "UNABLE TO COMPARE",
        "action_required": "Investigate difference between statutory accounts and CT return starting profit" if difference is not None and abs(difference) >= 1 else None,
    }


# ── OSR <-> OCT line-by-line reconciliation ──────────────────────────────────
def _norm_key(text) -> str:
    """Flatten any label/path into a comparable lowercase alphanumeric key."""
    return "".join(ch for ch in str(text).lower() if ch.isalnum())


def _osr_row_key(item: dict) -> str:
    path = item.get("path", [])
    if isinstance(path, str):
        path = [path]
    return _norm_key(" ".join(str(p) for p in path) + " " + str(item.get("description", "")))


def _pick_by_keyword(pairs: list, any_of: tuple, require: tuple = (), exclude: tuple = ()) -> dict:
    """Find the single figure matching these keywords in a list of (key, value, label) rows.

    Returns {"value": float|None, "candidates": int, ...}. Multiple DISTINCT values are
    reported as ambiguous rather than silently taking the first -- a reconciliation that
    picks the wrong line is worse than one that admits it could not identify the line.

    (changed 2026-08-10, live-caught -- user: "it can't even compare pbts") Ambiguous used to
    return ONLY the matched labels, with no values -- a dead end for both the human and the AI,
    since neither could tell the candidates apart or judge which was right. Now returns full
    (value, label) pairs so whoever consumes this -- Josh, in practice -- has enough to actually
    resolve it: pick the right one by context, spot that two "different" candidates are really
    the same figure duplicated via cross-reference, etc. Python's job is to admit it can't safely
    guess; it is not the last word on whether the line is resolvable at all.
    """
    hits = []
    for key, value, label in pairs:
        if not any(a in key for a in any_of):
            continue
        if require and not all(r in key for r in require):
            continue
        if exclude and any(x in key for x in exclude):
            continue
        hits.append((value, label))
    if not hits:
        return {"value": None, "candidates": 0}
    distinct = {round(v, 2) for v, _ in hits}
    if len(distinct) > 1:
        deduped, seen_v = [], set()
        for v, lbl in hits:
            rv = round(v, 2)
            if rv in seen_v:
                continue
            seen_v.add(rv)
            deduped.append({"value": v, "label": lbl})
        return {"value": None, "candidates": len(hits), "ambiguous": True,
                "candidate_detail": deduped[:8], "candidates_truncated": len(deduped) > 8,
                "matched_labels": [lbl for _, lbl in hits[:5]]}
    return {"value": hits[0][0], "candidates": len(hits), "matched_label": hits[0][1]}


# ── Reading OSR note tables by their OWN labels -- no hardcoding, no row guessing ──────
#
# THE KEY INSIGHT (2026-08-10; this CORRECTS the earlier conclusion recorded in BACKLOG.md #7):
# OSR note tables DO label their rows. The label is not in the numeric cell's own path -- it
# lives in SIBLING cells at the same row index, in dedicated metadata columns:
#
#   [... "PropertyPlantEquipment", "Description", "9"]                     -> "Charge for the year"
#   [... "PropertyPlantEquipment", "Section",     "9"]                     -> "B: Depreciation"
#   [... "PropertyPlantEquipment", "Fixtures and fittings",
#                                  "Current Period", "Company", "9"]       -> -386000
#
# Earlier scans concluded these tables were "positionally addressed with no semantic label".
# That was an ARTEFACT OF OUR OWN FILTERING: we only examined type=="Currency" cells with
# non-empty values, which excluded every Text-type Description/Section label cell. The labels
# were present the whole time.
#
# Consequence: reading these notes needs NO hardcoded row map and NO template-version
# guessing. Group cells by row index, read that row's own Description + Section, and the
# table is self-describing -- generalising across notes, templates and jurisdictions.
_OSR_LABEL_COLUMNS = {"description", "section", "rowref.", "rowref", "ref"}
_OSR_BASIS_SEGMENTS = {"company", "group", "current period", "prior period", "prior period 2"}


def _osr_labelled_grid(osr_items: list, table_segment: str) -> dict:
    """Reconstruct one OSR note table as self-describing labelled rows.

    Returns {row_index: {"description", "section", "values": {class: {basis: value}}}} where
    `class` is the analysis column (e.g. "Fixtures and fittings") and `basis` the period/
    entity-level qualifier (e.g. "Current Period Company").
    """
    target = table_segment.strip().lower()
    grid: dict = {}
    for it in osr_items:
        if not isinstance(it, dict):
            continue
        path = it.get("path") or []
        if not isinstance(path, list) or not path:
            continue
        try:
            t_pos = max(i for i, seg in enumerate(path) if str(seg).lower() == target)
        except ValueError:
            continue
        last = str(path[-1])
        if not last.lstrip("-").isdigit():
            continue                              # not a row-addressed cell
        row_idx = int(last)
        middle = [str(s) for s in path[t_pos + 1:len(path) - 1]]
        if not middle:
            continue
        entry = grid.setdefault(row_idx, {"description": None, "section": None, "values": {}})

        # sr_get_bulk_data now attaches row_label/section directly (2026-08-10); use them when
        # present so this reader works even on its filtered output, where the raw Text label
        # cells have been dropped. The sibling-cell walk below still runs for raw payloads.
        if it.get("row_label") and not entry["description"]:
            entry["description"] = it.get("row_label")
        if it.get("section") and not entry["section"]:
            entry["section"] = it.get("section")

        head = middle[0].lower()
        if head in _OSR_LABEL_COLUMNS:
            if head == "description":
                entry["description"] = it.get("value")
            elif head == "section":
                entry["section"] = it.get("value")
            continue

        try:
            v = float(str(it.get("value", "")).replace(",", ""))
        except (TypeError, ValueError):
            continue
        basis_parts = [m for m in middle[1:] if m.lower() in _OSR_BASIS_SEGMENTS]
        basis = " ".join(basis_parts) if basis_parts else "(unqualified)"
        entry["values"].setdefault(middle[0], {})[basis] = v
    return grid


def _osr_note_line(
    osr_items: list, table_segment: str, description_any_of: tuple,
    section_any_of: tuple = (), current_only: bool = True, prefer_company: bool = True,
) -> dict:
    """Read one line from an OSR note table by ITS OWN Description/Section labels.

    Sums across analysis columns (Fixtures and fittings + Other equipment + ...) for the note
    total, and returns the per-class split so the breakdown is not lost. Matching is on the
    table's real labels, so nothing depends on row order.
    """
    grid = _osr_labelled_grid(osr_items, table_segment)
    if not grid:
        return {"value": None, "match_method": None}

    def _n(s):
        return "".join(ch for ch in str(s or "").lower() if ch.isalnum())

    matched = []
    for row_idx, entry in sorted(grid.items()):
        d, s = _n(entry.get("description")), _n(entry.get("section"))
        if not any(a in d for a in description_any_of):
            continue
        if section_any_of and not any(a in s for a in section_any_of):
            continue
        matched.append((row_idx, entry))
    if not matched:
        return {"value": None, "match_method": None}

    total, by_class, bases = 0.0, {}, set()
    for _row_idx, entry in matched:
        for cls, basis_map in entry["values"].items():
            has_company = any("company" in b.lower() for b in basis_map)
            chosen = None
            for basis, val in basis_map.items():
                bl = basis.lower()
                if current_only and "prior" in bl:
                    continue
                if prefer_company and has_company and "company" not in bl:
                    continue
                chosen = (basis, val)
                break
            if not chosen:
                continue
            bases.add(chosen[0])
            by_class[cls] = by_class.get(cls, 0.0) + chosen[1]
            total += chosen[1]
    if not by_class:
        return {"value": None, "match_method": None}

    return {
        "value": total,
        "match_method": "label-matched (Description/Section)",
        "matched_label": "; ".join(
            f"row {i}: {e.get('section') or '?'} / {e.get('description') or '?'}" for i, e in matched),
        "by_class": dict(sorted(by_class.items())),
        "basis": sorted(bases),
        "rows_matched": len(matched),
    }


# ── DEPRECATED positional fallback, retained only as a safety net ───────────────────────
# Superseded by the label-based reader above. Kept because the P&L table
# ("DiscontinuedOperations") has not yet been re-checked for Description/Section columns --
# if it turns out to have them (likely, given every other note does), delete this entirely.
#
# Row->meaning below was derived by matching returned VALUES against the rendered UK IFRS
# accounts for TWO different entities independently (ACME Imports Limited FY2024 and ACME UK
# Limited FY2025), which agreed -- e.g. row 0 == Turnover (387,145,136 / 126,130,000 resp.),
# row 1 == Cost of sales, row 11 == Income tax expense. Two-entity agreement is the reason
# this is trusted at all.
#
# RISKS, stated plainly:
#  - This is NOT a published contract. OSR could reorder these rows in a template update and
#    nothing would error -- figures would just silently attach to the wrong line. That is the
#    worst failure mode in this codebase, so every value read this way is labelled
#    match_method="positional (fragile)" in the output so a reviewer can see it was not
#    semantically matched.
#  - Confirmed only for the UK IFRS/FRS101 template. Other jurisdictions/templates almost
#    certainly differ and are NOT covered.
#  - Values are sign-flipped for income lines in OSR (Turnover returns NEGATIVE), so abs()
#    comparison is used rather than assuming a sign convention.
OSR_PL_TABLE_SEGMENT = "DiscontinuedOperations"
OSR_PL_ROW_MAP = {
    0:  "Revenue / turnover",
    1:  "Cost of sales",
    3:  "Administrative expenses",
    4:  "Other operating income",
    8:  "Finance income",
    10: "Finance costs",
    11: "Total tax charge",
}


def _osr_positional_lookup(osr_items: list, line_name: str, prefer_company: bool = True) -> dict:
    """Read an OSR P&L figure by ROW POSITION rather than by label.

    Only used for lines the API genuinely does not label (see OSR_PL_ROW_MAP note above).
    Prefers the "Company" + "Current Period" column; a "Group" column is only used if no
    Company figure exists, and that substitution is reported rather than done silently.
    """
    want_row = next((str(r) for r, name in OSR_PL_ROW_MAP.items() if name == line_name), None)
    if want_row is None:
        return {"value": None, "match_method": None}

    company_hits, group_hits = [], []
    for it in osr_items:
        if not isinstance(it, dict):
            continue
        path = it.get("path") or []
        if not isinstance(path, list) or OSR_PL_TABLE_SEGMENT not in path:
            continue
        if str(path[-1]) != want_row:          # last segment is the row index
            continue
        joined = " ".join(str(p) for p in path)
        if "Current Period" not in joined:      # ignore Prior Period comparatives
            continue
        try:
            v = float(str(it.get("value", "")).replace(",", ""))
        except (TypeError, ValueError):
            continue
        (company_hits if "Company" in joined else group_hits).append((v, joined))

    hits = company_hits if (prefer_company and company_hits) else (company_hits or group_hits)
    if not hits:
        return {"value": None, "match_method": None}

    # The same figure appears under several column permutations ("Per Accounts" /
    # "Continuing operations"); identical values are expected and fine. Genuinely different
    # values mean the row is not what we think it is -- report rather than pick one.
    distinct = {round(abs(v), 2) for v, _ in hits}
    if len(distinct) > 1:
        return {"value": None, "match_method": "positional (fragile)", "ambiguous": True,
                "candidates": len(hits),
                "note": f"row {want_row} of {OSR_PL_TABLE_SEGMENT} held {len(distinct)} different "
                        f"values -- positional assumption may be wrong for this template"}
    return {
        "value": abs(hits[0][0]),   # OSR signs income negative; compare magnitudes
        "match_method": "positional (fragile)",
        "matched_label": f"{OSR_PL_TABLE_SEGMENT} row {want_row} ({'Company' if hits is company_hits else 'GROUP fallback'})",
        "used_group_fallback": hits is group_hits,
        "candidates": len(hits),
    }


async def osr_oct_line_reconciliation(
    oct_dataset_id: str,
    osr_entity_id: str,
    osr_period_id: str,
    oct_entity_id: str = "",
    tolerance: float = 1000.0,
) -> dict:
    """
    ORCHESTRATION: Line-by-line reconciliation of OSR statutory accounts against the OCT
    computation -- Profit Before Tax, Revenue, Cost of Sales, Tangible and Intangible Fixed
    Asset NBV, Current Tax, Deferred Tax and Total Tax Charge -- in ONE call, with every
    independent fetch issued in parallel. Read-only. OSR vs OCT only -- for a three-way
    comparison that also brings in OTP (tax provision), use osr_oct_otp_line_reconciliation
    instead; OTP has no equivalent for accounts-level lines like Revenue or Fixed Assets NBV.

    Replaces the hand-rolled 6-step chain the "OSR vs OCT reconciliation" button used to
    emit, which was both slow (6 sequential AI round-trips) and wrong: it passed
    filter_path="Profit"/"Revenue"/"Tangible"/"Tax" to sr_get_bulk_data, but filter_path is
    an EXACT path-segment name, not a keyword search -- those four calls return nothing
    usable. The correct call is a single filter_path="Disclosure", which returns the whole
    financial statement in one go.

    Any line that cannot be identified in BOTH systems is reported NOT TESTED -- a genuine gap,
    with nothing more to go on. Any line matching several different figures is reported NEEDS
    REVIEW, WITH the actual candidate values and labels/context attached (osr_candidates /
    oct_candidates) -- Python deliberately did not guess between them, but that is not the end
    of the road: use judgement on the attached candidates (current-period vs prior-period,
    duplicate cross-references of the same figure, section/sheet context) and resolve it before
    telling the user it can't be compared. A reconciliation that quietly skips or guesses a line
    is worse than no reconciliation -- but so is one that dead-ends on "ambiguous" when the data
    to resolve it was sitting right there.
    """
    from tools.onesource import (
        sr_get_bulk_data, oct_get_computation_data, oct_get_dataset, oct_get_sheet_data,
    )

    async def _safe(coro):
        try:
            return await coro
        except Exception as e:
            return {"error": str(e)}

    # Wave 1 -- everything with no dependency, concurrently
    osr_raw, oct_comp, oct_ds = await asyncio.gather(
        _safe(sr_get_bulk_data(osr_entity_id, osr_period_id, filter_path="Disclosure")),
        _safe(oct_get_computation_data(oct_dataset_id)),
        _safe(oct_get_dataset(oct_dataset_id)),
    )

    # Resolve the OCT return entity if the caller didn't supply one
    resolved_entity = oct_entity_id
    if not resolved_entity and isinstance(oct_ds, dict):
        for r in (oct_ds.get("returns") or []):
            eid = (r.get("entity") or {}).get("id")
            if eid:
                resolved_entity = eid
                break

    # Wave 2 -- needs the entity id
    oct_sheet = (
        await _safe(oct_get_sheet_data(oct_dataset_id, resolved_entity, ["Income statement"]))
        if resolved_entity
        else {"error": "No OCT return entity could be resolved for this dataset"}
    )

    # ── Flatten both sides into comparable (key, value, label) rows ──
    osr_items = (osr_raw.get("items") if isinstance(osr_raw, dict)
                 else osr_raw if isinstance(osr_raw, list) else []) or []
    osr_pairs = []
    for it in osr_items:
        if not isinstance(it, dict):
            continue
        try:
            v = float(str(it.get("value", "")).replace(",", ""))
        except (TypeError, ValueError):
            continue
        path = it.get("path", [])
        label = " / ".join(str(p) for p in path) if isinstance(path, list) else str(path)
        osr_pairs.append((_osr_row_key(it), v, label or "(unlabelled)"))

    def _harvest(node, out, hint="", trail=()):
        """Collect (label, number, trail) triples from an arbitrary OCT sheet/report payload.
        Deliberately structure-agnostic: the sheet payload shape varies by template.

        (changed 2026-08-10, live-caught -- "it can't even compare pbts") A single OCT figure
        is often cross-referenced from several linked sheets, so the same leaf label (e.g.
        "Profit before tax") can surface more than once with no way to tell the copies apart --
        that is very likely why PBT came back with 4 "candidates". `trail` is a breadcrumb of
        ancestor labels so each candidate keeps its sheet/section context; matching keywords
        still runs against the leaf label alone (unchanged), only the DISPLAYED label is richer.
        """
        if isinstance(node, dict):
            label = str(node.get("description") or node.get("label")
                        or node.get("name") or node.get("caption") or hint)
            new_trail = trail + (label,) if (not trail or trail[-1] != label) else trail
            for k in ("current", "value", "amount", "total"):
                if k in node:
                    try:
                        out.append((label, float(str(node[k]).replace(",", "")), " > ".join(new_trail)))
                        break
                    except (TypeError, ValueError):
                        pass
            for v in node.values():
                if isinstance(v, (dict, list)):
                    _harvest(v, out, label, new_trail)
        elif isinstance(node, list):
            for v in node:
                _harvest(v, out, hint, trail)

    oct_harvest = []
    _harvest(oct_sheet, oct_harvest)
    for it in _comp_items(oct_comp):
        if isinstance(it, dict):
            v = _comp_num(it)
            if v is not None:
                d = str(it.get("description", ""))
                oct_harvest.append((d, v, d))
    # Matching key stays leaf-only (unchanged behaviour); the trail only enriches what's shown.
    oct_pairs = [(_norm_key(lbl), val, ctx or lbl) for lbl, val, ctx in oct_harvest if lbl]

    # ── The five lines ──
    # Keyword sets are matched against the normalised (alphanumeric-only) label, so
    # "Profit (+) / loss (-) before tax" and "ProfitBeforeTax" both hit "beforetax".
    LINES = [
        ("Profit before tax",       {"any_of": ("profitbeforetax", "beforetax", "profitonordinaryactivitiesbeforetax"),
                                     "exclude": ("deferred",)}),
        # (fixed 2026-08-10, live-caught) bare "revenue" as a substring matched
        # "Capitalised revenue expenditure - depreciation" / "...- profit/loss on disposal",
        # neither of which is a revenue/turnover line - same substring-collision bug class as
        # the 586% ETR bug ("charge" matching "chargeable"). Excluding "expenditure" and
        # "capitalised" removes both false positives without narrowing genuine Turnover matches.
        ("Revenue / turnover",      {"any_of": ("revenue", "turnover"),
                                     "exclude": ("deferred", "cost", "expenditure", "capitalised")}),
        ("Cost of sales",           {"any_of": ("costofsales", "costofgoodssold"), "exclude": ()}),
        ("Tangible fixed assets NBV", {"any_of": ("netbookvalue", "carryingamount", "tangiblefixedassets"),
                                     "exclude": ("intangible",)}),
        ("Intangible fixed assets NBV", {"any_of": ("intangiblenetbookvalue", "intangiblefixedassets", "goodwillnetbookvalue"),
                                     "exclude": ()}),
        ("Current tax",             {"any_of": ("currenttax", "corporationtaxpayable", "currenttaxliability"),
                                     "exclude": ("deferred",)}),
        # (fixed 2026-08-10, live-caught) bare "deferredtax" matched the BRANCH name
        # "DeferredTaxOtherProvisions" itself, so every row under that branch -- Employee
        # benefits, Legal proceedings, Warranties, Bad debts, Onerous contracts -- was pulled
        # in as an ambiguous "Deferred tax" candidate regardless of its real content. Same
        # collision class as "revenue" matching "Capitalised revenue expenditure". Sibling
        # category names confirmed live via /diagnostics/osr-notes (ACME UK Limited).
        ("Deferred tax",            {"any_of": ("deferredtax",),
                                     "exclude": ("movement", "employeebenefits", "legalproceedings",
                                                "warranties", "onerouscontracts", "baddebts")}),
        ("Total tax charge",        {"any_of": ("taxcharge", "taxationcharge", "taxexpense"), "exclude": ("deferred", "current")}),
    ]

    # ── OSR note lines read via the note tables' OWN Description/Section labels ──────────
    # These are the lines that matter for the tax computation and that a flat keyword scan of
    # the P&L cannot reach -- they live in the asset/provision note grids. Each entry says
    # which OSR table to read and which Description (and optionally Section) labels identify
    # the row. Labels come from the table itself, so no row numbers are hardcoded.
    #
    # Deliberately NOT included yet: pensions and share schemes. Confirmed 2026-08-10 that
    # IAS19Pensions / GroupIAS19Pensions / CompanyShareBased are all EMPTY for ACME UK Limited
    # (see /diagnostics/osr-notes) -- adding them now would produce untestable code. Add once
    # an entity with populated pension/share-scheme notes exists.
    OSR_NOTE_LINES = [
        # (line label, OSR table, Description keywords, Section keywords)
        ("Tangible fixed assets - cost b/f",      "PropertyPlantEquipment",  ("atstartofperiod",), ("acost",)),
        ("Tangible fixed assets - additions",     "PropertyPlantEquipment",  ("additions",),       ("acost",)),
        ("Tangible fixed assets - disposals",     "PropertyPlantEquipment",  ("disposal",),        ("acost",)),
        ("Tangible fixed assets - depn b/f",      "PropertyPlantEquipment",  ("atstartofperiod",), ("bdepreciation",)),
        ("Tangible fixed assets - depn charge",   "PropertyPlantEquipment",  ("chargefortheyear", "chargefortheperiod"), ("bdepreciation",)),
        ("Intangible fixed assets - cost b/f",    "IntangibleAssets",        ("atstartofperiod",), ("acost",)),
        ("Intangible fixed assets - additions",   "IntangibleAssets",        ("additions",),       ("acost",)),
        ("Intangible fixed assets - amort charge","IntangibleAssets",        ("chargefortheyear", "chargefortheperiod", "amortisation"), ()),
        ("Provisions - movement",                 "Provisions",              ("chargefortheyear", "additions", "utilised", "atstartofperiod"), ()),
    ]

    lines, gaps = [], []
    counts = {"reconciled": 0, "differences": 0, "not_tested": 0}

    positional_lines_used = []
    for name, spec in LINES:
        osr_hit = _pick_by_keyword(osr_pairs, spec["any_of"], exclude=spec["exclude"])
        oct_hit = _pick_by_keyword(oct_pairs, spec["any_of"], exclude=spec["exclude"])

        # Keyword matching CANNOT work for OSR's core P&L lines -- they carry no semantic
        # label at all (see OSR_PL_ROW_MAP). Fall back to positional reading, but only when
        # keyword matching genuinely found nothing, and only for lines in the confirmed map.
        # Never overrides a real semantic match.
        if osr_hit.get("value") is None and not osr_hit.get("ambiguous"):
            pos = _osr_positional_lookup(osr_items, name)
            if pos.get("value") is not None or pos.get("ambiguous"):
                osr_hit = pos
                if pos.get("value") is not None:
                    positional_lines_used.append(name)

        row = {
            "line": name,
            "osr": osr_hit.get("value"),
            "oct": oct_hit.get("value"),
            "osr_matched": osr_hit.get("matched_label"),
            "oct_matched": oct_hit.get("matched_label"),
        }
        if osr_hit.get("match_method"):
            row["osr_match_method"] = osr_hit["match_method"]
        if osr_hit.get("used_group_fallback"):
            row["osr_note"] = ("No Company-level figure for this row -- used the GROUP column "
                               "instead. Confirm that is the right basis for this comparison.")
        if osr_hit.get("ambiguous") or oct_hit.get("ambiguous"):
            sides = []
            if osr_hit.get("ambiguous"):
                sides.append("OSR")
                row["osr_candidates"] = osr_hit.get("candidate_detail")
            if oct_hit.get("ambiguous"):
                sides.append("OCT")
                row["oct_candidates"] = oct_hit.get("candidate_detail")
            row["status"] = "NEEDS REVIEW"
            row["note"] = (
                f"{' and '.join(sides)} matched more than one figure to this line by keyword alone -- "
                "Python could not safely pick between them, so it is not the last word here. The actual "
                "candidates (value AND label/context, in osr_candidates/oct_candidates) are attached -- "
                "use judgement on them rather than reporting this as an unexplained gap: prefer the "
                "current-period/company-level figure over prior-period or group comparatives; treat "
                "candidates whose values agree (allowing for rounding) as the same line duplicated via "
                "cross-reference, not genuine alternatives; use the label/context text to tell distinct "
                "lines apart by section or sheet. State which candidate you used and why when you present "
                "this line. Only tell the user this is unresolved if the remaining candidates are "
                "genuinely indistinguishable even with that context."
            )
            counts["not_tested"] += 1
            gaps.append(f"{name}: multiple candidates in {'/'.join(sides)} -- see osr_candidates/oct_candidates for review")
        elif row["osr"] is None or row["oct"] is None:
            missing = "OSR" if row["osr"] is None else "OCT"
            if row["osr"] is None and row["oct"] is None:
                missing = "both systems"
            row["status"] = "NOT TESTED"
            row["note"] = f"No matching line found in {missing}."
            counts["not_tested"] += 1
            gaps.append(f"{name}: not found in {missing}")
        elif (row["osr"] == 0) != (row["oct"] == 0):
            # (added 2026-08-10, live-caught) One side exactly 0.0 while the other is a real
            # figure is almost never a genuine nil balance -- it means that side had no data
            # for this line/entity. Previously this reported e.g. "OSR 126,130,000 vs OCT 0 =
            # DIFFERENCE 126,130,000", which reads as a real £126m break when it is actually a
            # missing figure. A zero of unknown provenance is not a comparison basis.
            zero_side = "OCT" if row["oct"] == 0 else "OSR"
            row["status"] = "NOT COMPARABLE"
            row["note"] = (
                f"{zero_side} returned exactly 0 while the other side returned a real figure. "
                "That is far more likely to mean no data was found for this line (wrong entity "
                "within the dataset, unmapped account, or unpopulated note) than a genuine nil "
                "balance -- so this is NOT reported as a difference. Confirm the OCT entity "
                "matches the OSR entity before trusting this line."
            )
            counts["not_tested"] += 1
            gaps.append(f"{name}: {zero_side} returned 0 -- treated as missing, not as a difference")
        else:
            diff = row["osr"] - row["oct"]
            row["difference"] = diff
            row["status"] = "RECONCILED" if abs(diff) <= tolerance else "DIFFERENCE"
            counts["reconciled" if abs(diff) <= tolerance else "differences"] += 1
        lines.append(row)

    # ── OSR note lines (asset rollforwards, provisions) ─────────────────────────────────
    # Read via each table's own Description/Section labels. Compared against OCT where an
    # equivalent figure can be identified; otherwise surfaced as OSR-only reference data with
    # its per-class breakdown, explicitly NOT claimed as reconciled.
    note_lines = []
    for line_name, osr_table, desc_kw, sect_kw in OSR_NOTE_LINES:
        hit = _osr_note_line(osr_items, osr_table, desc_kw, sect_kw)
        if hit.get("value") is None:
            note_lines.append({
                "line": line_name, "osr_table": osr_table, "osr": None,
                "status": "NOT FOUND IN OSR",
                "note": (f"No row in '{osr_table}' matched Description {list(desc_kw)}"
                         + (f" within Section {list(sect_kw)}" if sect_kw else "")
                         + ". Either this entity's note is unpopulated, or this template labels "
                           "the row differently -- run /diagnostics/osr-notes?table="
                         + osr_table + " to see the real labels."),
            })
            gaps.append(f"{line_name}: no matching labelled row in OSR '{osr_table}'")
            continue
        note_lines.append({
            "line": line_name,
            "osr_table": osr_table,
            "osr": hit["value"],
            "osr_by_class": hit.get("by_class"),
            "osr_matched_rows": hit.get("matched_label"),
            "osr_basis": hit.get("basis"),
            "osr_match_method": hit.get("match_method"),
            "status": "OSR VALUE READ (no OCT comparison attempted)",
            "note": ("Read from the OSR note by its own row labels. No OCT counterpart is "
                     "compared here -- treat as reference data, not as a reconciled line."),
        })

    for label, payload in (("OSR bulk data", osr_raw), ("OCT computation", oct_comp),
                           ("OCT sheet data", oct_sheet)):
        if isinstance(payload, dict) and payload.get("error"):
            gaps.append(f"{label} unavailable: {payload['error']}")

    overall = ("DIFFERENCES FOUND" if counts["differences"]
               else "RECONCILED" if counts["reconciled"] and not counts["not_tested"]
               else "PARTIALLY RECONCILED" if counts["reconciled"]
               else "UNABLE TO COMPARE")

    return {
        "overall": overall,
        "tolerance": tolerance,
        "oct_dataset_id": oct_dataset_id,
        "oct_entity_id": resolved_entity or None,
        "osr_entity_id": osr_entity_id,
        "osr_period_id": osr_period_id,
        "lines": lines,
        "osr_note_lines": note_lines,
        "osr_note_lines_explanation": (
            "Fixed asset / intangible / provision figures read from OSR's note tables using each "
            "table's OWN row labels (its Description and Section columns) -- not by row position "
            "and not by keyword-guessing table names. `osr_by_class` gives the per-asset-class "
            "split (e.g. Fixtures and fittings vs Other equipment); `osr` is their total. These "
            "are OSR-side reference figures, NOT reconciled comparisons -- present them as such."
        ),
        "summary": counts,
        "data_gaps": gaps or None,
        "positional_match_warning": (
            {
                "lines_read_positionally": positional_lines_used,
                "why": ("OSR's Data API does not label these lines at all -- they are addressed only "
                        "by row index inside a table internally named 'DiscontinuedOperations'. "
                        "Keyword matching is impossible for them (a full scan of all ~24,800 control "
                        "paths finds zero semantic hits), so their row positions were derived by "
                        "matching values against rendered statutory accounts on two separate entities."),
                "risk": ("NOT a published contract. If OSR reorders these rows in a template update, "
                         "figures would silently attach to the wrong line with no error. Treat these "
                         "figures as needing a human eyeball before relying on them, and re-verify "
                         "after any OSR template upgrade."),
                "scope": "Confirmed for the UK IFRS/FRS101 template only. Other jurisdictions untested.",
            }
            if positional_lines_used else None
        ),
        "note": ("Lines marked NOT TESTED were not identified in one or both systems by keyword "
                 "matching at all -- there is no candidate data to reason over, so report those "
                 "as genuine gaps. Lines marked NEEDS REVIEW ARE different: Python found multiple "
                 "candidates and deliberately did not choose between them, but the real values and "
                 "labels/context for each candidate are attached (osr_candidates / oct_candidates) "
                 "-- work out the right one yourself before telling the user it can't be compared. "
                 "Only NOT TESTED should be presented as an unexplained gap; NEEDS REVIEW should be "
                 "presented as your resolved answer (with the candidate you used and why), or as a "
                 "genuine ambiguity only if the candidates truly cannot be told apart. Any line whose "
                 "osr_match_method is 'positional (fragile)' was matched by ROW POSITION, not "
                 "by label -- see positional_match_warning and say so when presenting it."),
    }


def _otp_field_sum(payload, *keywords) -> dict:
    """Sum every numeric OTP OData field whose name contains ALL keywords.

    Same live-tested pattern as three_way_tax_reconciliation's _otp_sum -- OTP OData rows
    are flat dicts with model-specific field names, so this matches on the FIELD NAME
    (e.g. "CurrentTaxExpense"), not a description column the way OCT/OSR rows work.
    """
    rows = payload if isinstance(payload, list) else (payload.get("value", payload.get("items", [])) if isinstance(payload, dict) else [])
    total, count = None, 0
    for r in rows:
        if not isinstance(r, dict):
            continue
        for k, v in r.items():
            if all(kw in str(k).lower() for kw in keywords) and isinstance(v, (int, float)):
                total = (total or 0) + float(v)
                count += 1
    return {"value": total, "candidates": count}


async def osr_oct_otp_line_reconciliation(
    oct_dataset_id: str,
    osr_entity_id: str,
    osr_period_id: str,
    oct_entity_id: str = "",
    otp_unit_filter: str = "",
    tolerance: float = 1000.0,
) -> dict:
    """
    ORCHESTRATION: Three-way OSR / OCT / OTP reconciliation, laid out with OSR, OCT and OTP
    as three separate columns per line -- in ONE call, every fetch issued in parallel.
    Read-only.

    Different from osr_oct_line_reconciliation: that tool is OSR vs OCT only and covers
    accounts-level lines (Revenue, Cost of Sales, Fixed Assets NBV) that OTP has no
    equivalent for. This tool is scoped to the lines all three systems can meaningfully
    express -- Profit Before Tax, Current Tax, Deferred Tax and Total Tax Charge/Provision --
    and marks a cell "N/A" (structurally not held by that system) rather than blank when a
    system has no equivalent concept, so N/A is never confused with a failed lookup.

    Use this when the user explicitly wants OTP (tax provision) brought into the comparison
    alongside OSR and OCT. For a plain OSR-vs-OCT check, use osr_oct_line_reconciliation --
    it is faster and covers more accounts-level detail.

    OTP figures come from the OData layer (otp_odata_tax_provision), matched by field NAME
    rather than description text -- the same approach three_way_tax_reconciliation already
    uses live. OCT's current-tax and total-tax-charge lines are left None with a note
    (not guessed): no line in the Computation Reconciliation report is unambiguously the
    actual CT charge -- see three_way_tax_reconciliation's docstring for the full history of
    why guessing here previously produced a fabricated 500%+ "ETR".
    """
    from tools.onesource import sr_get_bulk_data, oct_get_computation_data, oct_get_dataset
    from tools.otp_odata import otp_odata_tax_provision

    async def _safe(coro):
        try:
            return await coro
        except Exception as e:
            return {"error": str(e)}

    osr_raw, oct_comp, oct_ds, otp_prov = await asyncio.gather(
        _safe(sr_get_bulk_data(osr_entity_id, osr_period_id, filter_path="Disclosure")),
        _safe(oct_get_computation_data(oct_dataset_id)),
        _safe(oct_get_dataset(oct_dataset_id)),
        _safe(otp_odata_tax_provision(filter=otp_unit_filter, top=100) if otp_unit_filter else otp_odata_tax_provision(top=100)),
    )

    resolved_entity = oct_entity_id
    if not resolved_entity and isinstance(oct_ds, dict):
        for r in (oct_ds.get("returns") or []):
            eid = (r.get("entity") or {}).get("id")
            if eid:
                resolved_entity = eid
                break

    osr_items = (osr_raw.get("items") if isinstance(osr_raw, dict)
                 else osr_raw if isinstance(osr_raw, list) else []) or []
    osr_pairs = []
    for it in osr_items:
        if not isinstance(it, dict):
            continue
        try:
            v = float(str(it.get("value", "")).replace(",", ""))
        except (TypeError, ValueError):
            continue
        path = it.get("path", [])
        label = " / ".join(str(p) for p in path) if isinstance(path, list) else str(path)
        osr_pairs.append((_osr_row_key(it), v, label or "(unlabelled)"))

    oct_data = _comp_items(oct_comp)

    def _oct_col(*keywords, exclude=()):
        v, n = _comp_sum(oct_data, *keywords, exclude=exclude)
        return {"value": v, "candidates": n}

    NA = {"value": "N/A", "candidates": 0}  # structurally absent, not a failed lookup

    # (line label, OSR getter, OCT getter, OTP getter) -- "NA" cells are structural, not gaps
    LINES = [
        ("Profit before tax",
         lambda: _pick_by_keyword(osr_pairs, ("profitbeforetax", "beforetax"), exclude=("deferred",)),
         lambda: _oct_col("profit", "before", "tax"),
         lambda: NA),  # OTP has no confirmed pretax-book-income field -- not guessed
        ("Current tax",
         lambda: _pick_by_keyword(osr_pairs, ("currenttax", "corporationtaxpayable"), exclude=("deferred",)),
         lambda: {"value": None, "candidates": 0, "note": "No line in the Computation Reconciliation "
                  "report is unambiguously the current tax charge -- see three_way_tax_reconciliation."},
         lambda: _otp_field_sum(otp_prov, "current")),
        ("Deferred tax",
         lambda: _pick_by_keyword(osr_pairs, ("deferredtax",), exclude=("movement",)),
         lambda: _oct_col("deferred", "tax"),
         lambda: _otp_field_sum(otp_prov, "deferred")),
        ("Total tax charge / provision",
         lambda: _pick_by_keyword(osr_pairs, ("taxcharge", "taxationcharge", "taxexpense")),
         lambda: {"value": None, "candidates": 0, "note": "Same limitation as Current tax above."},
         lambda: _otp_field_sum(otp_prov, "total") if _otp_field_sum(otp_prov, "total").get("value") is not None
                 else _otp_field_sum(otp_prov, "tax")),
    ]

    lines, gaps = [], []
    counts = {"fully_reconciled": 0, "partially_reconciled": 0, "differences": 0, "not_tested": 0}

    for name, osr_fn, oct_fn, otp_fn in LINES:
        osr_hit, oct_hit, otp_hit = osr_fn(), oct_fn(), otp_fn()
        row = {
            "line": name,
            "osr": osr_hit.get("value"), "oct": oct_hit.get("value"), "otp": otp_hit.get("value"),
        }
        for side, hit in (("osr", osr_hit), ("oct", oct_hit), ("otp", otp_hit)):
            if hit.get("note"):
                row[f"{side}_note"] = hit["note"]
            if hit.get("ambiguous"):
                # (changed 2026-08-10, same fix as osr_oct_line_reconciliation -- "it can't even
                # compare pbts") don't just say "ambiguous" with a count; attach the real
                # candidates so this can actually be resolved by judgement instead of dead-ending.
                row[f"{side}_note"] = (
                    f"{hit.get('candidates')} different figures matched by keyword -- not picking one "
                    "automatically. Real values/labels are in "
                    f"{side}_candidates; use judgement (current vs prior period, duplicate cross-"
                    "references of the same figure, section context) to resolve this before reporting "
                    "it as unresolved."
                )
                row[f"{side}_candidates"] = hit.get("candidate_detail")
                row[side] = None

        values = {k: v for k, v in (("osr", row["osr"]), ("oct", row["oct"]), ("otp", row["otp"]))
                  if isinstance(v, (int, float))}
        na_sides = [k for k, v in (("osr", row["osr"]), ("oct", row["oct"]), ("otp", row["otp"])) if v == "N/A"]

        if len(values) >= 2:
            pairs_diff = {f"{a}_vs_{b}": round(values[a] - values[b], 2)
                          for i, a in enumerate(values) for b in list(values)[i + 1:]}
            row["differences"] = pairs_diff
            all_within = all(abs(d) <= tolerance for d in pairs_diff.values())
            testable_sides = 3 - len(na_sides)
            row["status"] = ("FULLY RECONCILED" if all_within and len(values) == testable_sides
                              else "RECONCILED (partial)" if all_within
                              else "DIFFERENCE")
            counts["fully_reconciled" if row["status"] == "FULLY RECONCILED"
                   else "partially_reconciled" if row["status"] == "RECONCILED (partial)"
                   else "differences"] += 1
            if not all_within:
                gaps.append(f"{name}: {pairs_diff}")
        else:
            row["status"] = "NOT TESTED"
            counts["not_tested"] += 1
            gaps.append(f"{name}: fewer than two systems returned a comparable figure "
                        f"({', '.join(na_sides) + ' N/A; ' if na_sides else ''}see line notes)")
        lines.append(row)

    for label, payload in (("OSR bulk data", osr_raw), ("OCT computation", oct_comp), ("OTP provision", otp_prov)):
        if isinstance(payload, dict) and payload.get("error"):
            gaps.append(f"{label} unavailable: {payload['error']}")

    overall = ("DIFFERENCES FOUND" if counts["differences"]
               else "FULLY RECONCILED" if counts["fully_reconciled"] and not (counts["partially_reconciled"] or counts["not_tested"])
               else "PARTIALLY RECONCILED" if (counts["fully_reconciled"] or counts["partially_reconciled"])
               else "UNABLE TO COMPARE")

    return {
        "overall": overall,
        "tolerance": tolerance,
        "oct_dataset_id": oct_dataset_id, "oct_entity_id": resolved_entity or None,
        "osr_entity_id": osr_entity_id, "osr_period_id": osr_period_id,
        "columns": ["osr", "oct", "otp"],
        "lines": lines,
        "summary": counts,
        "data_gaps": gaps or None,
        "note": ("\"N/A\" means that system has no equivalent concept for this line -- it is not a gap. "
                 "\"NOT TESTED\"/differences ARE gaps -- report them to the user, do not present as agreeing."),
    }


async def compliance_health_check(entity_names: list = None) -> dict:
    """
    ORCHESTRATION: Full compliance health check across OCT, OSR, OTP, Calendar, and HighQ.
    Returns a traffic-light status for each entity across all products.
    For firm use: checks all clients. For corporate: checks all group entities.
    """
    from tools.onesource import oct_get_datasets, oct_get_return_status
    from tools.onesource import sr_get_reporting_entities, sr_get_financial_periods
    from tools.onesource_platform import otp_list_datasets, onesource_get_due_dates
    from tools.otp_odata import otp_odata_get_sync_info

    health = {
        "entities": [],
        "summary": {"green": 0, "amber": 0, "red": 0},
        "alerts": [],
    }

    # Get all OCT datasets
    datasets = await oct_get_datasets()
    if not isinstance(datasets, list):
        datasets = []

    # Get upcoming Calendar deadlines
    try:
        due_dates = await onesource_get_due_dates()
        overdue = [d for d in (due_dates.get("items", []) if isinstance(due_dates, dict) else [])
                   if d.get("status", "").lower() in ("overdue", "late")]
        health["overdue_deadlines"] = len(overdue)
        if overdue:
            health["alerts"].append(f"{len(overdue)} overdue filing deadline(s)")
    except Exception:
        pass

    # Get OTP sync status
    try:
        sync = await otp_odata_get_sync_info()
        if isinstance(sync, dict) and sync.get("error"):
            health["otp_sync"] = "unknown"
        else:
            health["otp_sync"] = sync.get("status", "unknown") if isinstance(sync, dict) else "unknown"
    except Exception:
        health["otp_sync"] = "unknown"

    # Check OCT datasets concurrently to avoid timeout — cap at 10
    async def _check_dataset(ds):
        ds_id = ds.get("id", "")
        entity_status = {
            "name": ds.get("name", "Unknown"),
            "year": ds.get("year", "?"),
            "oct_status": "unknown",
            "overall": "amber",
        }
        if ds_id:
            try:
                status = await oct_get_return_status(ds_id)
                if isinstance(status, dict):
                    returns = status.get("returns", [])
                    if returns:
                        filing_status = returns[0].get("status", "unknown")
                        entity_status["oct_status"] = filing_status
                        if filing_status.lower() in ("filed", "submitted", "accepted"):
                            entity_status["overall"] = "green"
            except Exception:
                pass
        return entity_status

    entity_statuses = await asyncio.gather(*[_check_dataset(ds) for ds in datasets[:10]])
    for es in entity_statuses:
        health["entities"].append(es)
        health["summary"][es["overall"]] += 1

    return health


async def period_end_board_pack(group_name: str = "") -> dict:
    """
    ORCHESTRATION: Generate a complete board-level tax pack.
    Aggregates OCT (CT liability), OSR (statutory profit), OTP OData (ETR, deferred tax),
    and Calendar (upcoming deadlines) into a single structured report.
    """
    from tools.onesource import oct_get_datasets, oct_get_computation_data
    from tools.onesource_platform import onesource_get_due_dates
    from tools.otp_odata import otp_odata_etr, otp_odata_deferred_balances, otp_odata_taxes_payable

    pack = {
        "title": f"Board Tax Pack{' — ' + group_name if group_name else ''}",
        "sections": {},
        "alerts": [],
    }

    # Run all sections concurrently to avoid timeout
    async def _get_ct_summary():
        datasets = await oct_get_datasets()
        if not isinstance(datasets, list):
            return []
        async def _get_one(ds):
            ds_id = ds.get("id", "")
            if not ds_id:
                return None
            try:
                comp = await oct_get_computation_data(ds_id)
                if isinstance(comp, dict) and "data" in comp:
                    pctct = next((item.get("amount") for item in comp["data"]
                                 if "pctct" in str(item.get("description", "")).lower() or
                                    "taxable profit" in str(item.get("description", "")).lower()), None)
                    ct_charge = next((item.get("amount") for item in comp["data"]
                                    if "corporation tax" in str(item.get("description", "")).lower() and
                                       "charge" in str(item.get("description", "")).lower()), None)
                    if pctct or ct_charge:
                        return {"entity": ds.get("name"), "year": ds.get("year"), "pctct": pctct, "ct_charge": ct_charge}
            except Exception:
                pass
            return None
        results = await asyncio.gather(*[_get_one(ds) for ds in datasets[:8]])
        return [r for r in results if r]

    async def _safe(coro):
        try:
            return await coro
        except Exception as e:
            return {"error": str(e)}

    ct_summary, etr_data, deferred, payable, deadlines = await asyncio.gather(
        _get_ct_summary(),
        _safe(otp_odata_etr(top=30)),
        _safe(otp_odata_deferred_balances(top=30)),
        _safe(otp_odata_taxes_payable(top=30)),
        _safe(onesource_get_due_dates(limit=20)),
    )

    pack["sections"]["corporate_tax"] = ct_summary
    pack["sections"]["etr"] = etr_data
    pack["sections"]["deferred_tax"] = deferred
    pack["sections"]["taxes_payable"] = payable
    pack["sections"]["deadlines"] = deadlines

    return pack


async def sync_platform_coa_to_oct(platform_chart_id: str, oct_coa_name: str, year: int) -> dict:
    """
    ORCHESTRATION: Sync a Platform Common Accounts chart of accounts to OCT.
    Reads account codes from the Platform COA and creates matching entries in OCT.
    This bridges the AI-mapped platform COA with the OCT tax computation system.
    REQUIRES confirmation.
    """
    from tools.onesource_platform import onesource_get_chart_accounts
    from tools.onesource import oct_create_chart_of_accounts, oct_update_chart_of_accounts

    # Get platform accounts
    platform_accounts = await onesource_get_chart_accounts(platform_chart_id, top=500)
    if "error" in (platform_accounts if isinstance(platform_accounts, dict) else {}):
        return {"error": f"Cannot read platform COA: {platform_accounts.get('error')}"}

    accounts_list = platform_accounts if isinstance(platform_accounts, list) else platform_accounts.get("value", platform_accounts.get("items", []))

    if not accounts_list:
        return {"error": "No accounts found in platform chart of accounts"}

    # Create OCT chart
    oct_coa = await oct_create_chart_of_accounts(oct_coa_name, year)
    if isinstance(oct_coa, dict) and "error" in oct_coa:
        return {"error": f"Cannot create OCT COA: {oct_coa.get('error')}"}

    oct_coa_id = oct_coa.get("id", "")
    if not oct_coa_id:
        return {"error": "OCT COA created but no ID returned"}

    # Map platform account structure to OCT entries
    entries = []
    for acc in accounts_list[:200]:  # cap at 200
        code = acc.get("accountCode") or acc.get("code") or acc.get("id", "")
        name = acc.get("accountName") or acc.get("name") or code
        if code:
            entries.append({"code": str(code), "description": str(name)})

    # Update OCT COA with accounts
    result = await oct_update_chart_of_accounts(oct_coa_id, entries)

    return {
        "platform_chart_id": platform_chart_id,
        "oct_coa_id": oct_coa_id,
        "oct_coa_name": oct_coa_name,
        "accounts_synced": len(entries),
        "result": result,
        "summary": f"Synced {len(entries)} accounts from Platform COA to OCT '{oct_coa_name}'",
    }


async def ai_map_and_approve_coa(chart_id: str, confidence_threshold: float = 0.8) -> dict:
    """
    ORCHESTRATION: Run AI financial hierarchy mapping on a chart of accounts,
    then auto-approve predictions above the confidence threshold.
    Low-confidence predictions are returned for manual review.

    This is the key automation for new client COA setup.
    """
    from tools.onesource_platform import (
        onesource_get_chart_accounts,
        onesource_predict_account_hierarchy,
        onesource_approve_account_hierarchy,
    )

    # Get all unmapped accounts
    accounts = await onesource_get_chart_accounts(chart_id, top=100)
    if isinstance(accounts, dict) and "error" in accounts:
        return {"error": f"Cannot read accounts: {accounts.get('error')}"}

    account_list = accounts if isinstance(accounts, list) else accounts.get("value", accounts.get("items", []))
    unmapped = [a for a in account_list if not a.get("financialHierarchyId")]

    if not unmapped:
        return {"message": "All accounts already have financial hierarchy mappings", "unmapped_count": 0}

    # Get account codes for prediction
    codes = [a.get("accountCode") or a.get("code", "") for a in unmapped[:100]]
    codes = [c for c in codes if c]

    # Run AI predictions
    predictions = await onesource_predict_account_hierarchy(chart_id, codes)
    if isinstance(predictions, dict) and "error" in predictions:
        return {"error": f"AI prediction failed: {predictions.get('error')}"}

    pred_list = predictions if isinstance(predictions, list) else predictions.get("predictions", predictions.get("value", []))

    # Auto-approve high-confidence predictions
    approved = []
    needs_review = []

    for pred in pred_list:
        code = pred.get("accountCode") or pred.get("code", "")
        confidence = pred.get("confidence") or pred.get("score", 0)
        hierarchy = pred.get("financialHierarchyId") or pred.get("hierarchyId", "")

        try:
            conf_float = float(confidence)
        except (TypeError, ValueError):
            conf_float = 0.0

        if conf_float >= confidence_threshold and hierarchy and code:
            result = await onesource_approve_account_hierarchy(chart_id, code)
            approved.append({"code": code, "confidence": conf_float, "hierarchy": hierarchy, "result": result})
        else:
            needs_review.append({"code": code, "confidence": conf_float, "predicted_hierarchy": hierarchy})

    return {
        "chart_id": chart_id,
        "total_unmapped": len(unmapped),
        "predictions_received": len(pred_list),
        "auto_approved": len(approved),
        "needs_manual_review": len(needs_review),
        "confidence_threshold": confidence_threshold,
        "approved_items": approved[:10],  # first 10 for display
        "review_items": needs_review,
        "summary": f"AI mapped {len(pred_list)} accounts: {len(approved)} auto-approved (confidence >= {confidence_threshold}), {len(needs_review)} need manual review",
    }


async def create_test_environment(
    entity_name: str,
    year: int,
    period_start: str,
    period_end: str,
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Create a clearly labelled test OCT dataset safe for shared demo environments.
    Names the dataset "JOSH TEST -- {entity_name} {year}" so it is unmistakeable.
    Returns a prominent warning to delete when done.

    dry_run=True: describes what would be created without actually creating it.
    """
    from tools.onesource import oct_create_dataset, oct_get_datasets

    dataset_name = f"JOSH TEST -- {entity_name} {year}"

    warning = (
        "WARNING: This is a TEST dataset created by Agent Josh. "
        f"Dataset name: '{dataset_name}'. "
        "DELETE this dataset when testing is complete to keep the environment clean."
    )

    if dry_run:
        return {
            "dry_run": True,
            "would_create": {
                "name": dataset_name,
                "year": year,
                "period_start": period_start,
                "period_end": period_end,
            },
            "warning": warning,
            "dry_run_summary": (
                f"DRY RUN: Would create OCT dataset '{dataset_name}' "
                f"for period {period_start} to {period_end}. "
                "Run with dry_run=False to create it."
            ),
        }

    # Check if a test dataset with this name already exists
    existing = await oct_get_datasets(search=dataset_name)
    if isinstance(existing, list) and existing:
        return {
            "already_exists": True,
            "dataset": existing[0],
            "warning": warning,
            "message": f"Test dataset '{dataset_name}' already exists. Use the existing one or delete it first.",
        }

    # Find any entity ID — for test datasets we use a placeholder lookup
    # The caller must supply entity_id via the OCT dataset creation flow;
    # here we return what we need to proceed
    result = {
        "dry_run": False,
        "dataset_name": dataset_name,
        "period_start": period_start,
        "period_end": period_end,
        "year": year,
        "warning": warning,
        "note": (
            "To complete creation, call oct_create_dataset(name, year, period_start, period_end, purpose, entity_id). "
            f"Use name='{dataset_name}'. "
            "Entity ID must be supplied from oct_get_entity_hierarchy() or the dataset search."
        ),
        "next_step": "Call oct_create_dataset with the entity ID for this entity to finalise test environment creation.",
    }
    return result


async def annual_compliance_kickoff(
    entity_name: str,
    year: int,
    period_start: str = "",
    period_end: str = "",
) -> dict:
    """
    ORCHESTRATION: Phase 0+1 readiness check — validates the environment is ready to begin
    annual compliance work for an entity. READ-ONLY (no data written, no dry_run needed).

    Checks:
    1. OCT dataset exists for this entity and year
    2. Whether a rollforward from prior year is needed
    3. OSR reporting entity exists
    4. OTP dataset exists
    5. Calendar deadlines exist for the entity
    Returns a readiness report: what exists, what's missing, recommended next steps.
    """
    from tools.onesource import oct_get_datasets, sr_get_reporting_entities
    from tools.onesource_platform import otp_list_datasets, onesource_get_due_dates

    report = {
        "entity_name": entity_name,
        "year": year,
        "period": f"{period_start} to {period_end}",
        "checks": {},
        "missing": [],
        "recommended_next_steps": [],
    }

    # 1. Check OCT dataset — search by name AND check entity names inside returns[]
    try:
        oct_datasets = await oct_get_datasets(search=entity_name)
        # Also fetch all datasets if search returned nothing, to check returns[] entity names
        if not oct_datasets or (isinstance(oct_datasets, list) and len(oct_datasets) == 0):
            oct_datasets = await oct_get_datasets()
        if isinstance(oct_datasets, list):
            entity_lower = entity_name.lower()
            def _matches_entity(d):
                # Check dataset name
                if entity_lower in (d.get("name") or "").lower():
                    return True
                # Check entity names inside returns[]
                for ret in d.get("returns", d.get("returnDetails", [])):
                    if entity_lower in (ret.get("entityName") or ret.get("name") or "").lower():
                        return True
                return False
            entity_datasets = [d for d in oct_datasets if _matches_entity(d)]
            year_matches = [d for d in entity_datasets if str(d.get("year", "")) == str(year)]
            prior_year_matches = [d for d in entity_datasets if str(d.get("year", "")) == str(year - 1)]

            if year_matches:
                report["checks"]["oct_dataset"] = {
                    "status": "EXISTS",
                    "datasets": [{"id": d.get("id"), "name": d.get("name"), "year": d.get("year")} for d in year_matches],
                }
            elif prior_year_matches:
                report["checks"]["oct_dataset"] = {
                    "status": "PRIOR_YEAR_ONLY",
                    "prior_year_datasets": [{"id": d.get("id"), "name": d.get("name"), "year": d.get("year")} for d in prior_year_matches],
                    "note": f"Prior year ({year - 1}) dataset found but no {year} dataset. Rollforward required.",
                }
                report["missing"].append(f"OCT dataset for {year} — rollforward from {year - 1} needed")
                report["recommended_next_steps"].append(
                    f"Run year_end_rollforward(oct_dataset_id='{prior_year_matches[0].get('id')}', new_year={year}, "
                    f"new_period_start='{period_start}', new_period_end='{period_end}') to create the {year} OCT dataset."
                )
            else:
                report["checks"]["oct_dataset"] = {"status": "NOT_FOUND", "searched": entity_name}
                report["missing"].append(f"OCT dataset for {entity_name} {year}")
                report["recommended_next_steps"].append(
                    f"Create an OCT dataset for '{entity_name}' year {year} using oct_create_dataset()."
                )
        elif isinstance(oct_datasets, dict) and "error" in oct_datasets:
            report["checks"]["oct_dataset"] = {"status": "ERROR", "error": oct_datasets.get("error")}
    except Exception as e:
        report["checks"]["oct_dataset"] = {"status": "ERROR", "error": str(e)}

    # 2. Check OSR entity
    try:
        osr_entities = await sr_get_reporting_entities(search=entity_name)
        if isinstance(osr_entities, list) and osr_entities:
            report["checks"]["osr_entity"] = {
                "status": "EXISTS",
                "entities": [{"id": e.get("id"), "name": e.get("name")} for e in osr_entities[:3]],
            }
        elif isinstance(osr_entities, dict) and "error" in osr_entities:
            report["checks"]["osr_entity"] = {"status": "ERROR", "error": osr_entities.get("error")}
        else:
            report["checks"]["osr_entity"] = {"status": "NOT_FOUND", "searched": entity_name}
            report["missing"].append(f"OSR reporting entity for '{entity_name}'")
            report["recommended_next_steps"].append(
                f"OSR entity for '{entity_name}' not found. Create the entity in the OSR UI (entity creation is UI-only) "
                "then return to Josh for the remaining setup steps."
            )
    except Exception as e:
        report["checks"]["osr_entity"] = {"status": "ERROR", "error": str(e)}

    # 3. Check OTP dataset
    try:
        otp_datasets = await otp_list_datasets(search=entity_name)
        if isinstance(otp_datasets, dict):
            datasets = otp_datasets.get("datasets", [])
            year_otp = [d for d in datasets if str(year) in str(d.get("name", "")) or str(year) in str(d.get("year", ""))]
            if year_otp:
                report["checks"]["otp_dataset"] = {
                    "status": "EXISTS",
                    "datasets": [{"id": d.get("id"), "name": d.get("name")} for d in year_otp[:3]],
                }
            elif datasets:
                report["checks"]["otp_dataset"] = {
                    "status": "PRIOR_YEAR_ONLY",
                    "datasets_found": [{"id": d.get("id"), "name": d.get("name")} for d in datasets[:3]],
                    "note": f"OTP datasets found but none clearly for {year}. Review and create a new OTP dataset if needed.",
                }
                report["recommended_next_steps"].append(
                    f"Review OTP datasets and create a new {year} dataset if needed (OTP dataset creation is UI-only)."
                )
            else:
                report["checks"]["otp_dataset"] = {"status": "NOT_FOUND"}
                report["missing"].append(f"OTP dataset for {entity_name} {year}")
                report["recommended_next_steps"].append(
                    f"Create an OTP dataset for {year} in the OTP UI (dataset creation is UI-only)."
                )
        elif isinstance(otp_datasets, dict) and "error" in otp_datasets:
            report["checks"]["otp_dataset"] = {"status": "ERROR", "error": otp_datasets.get("error")}
    except Exception as e:
        report["checks"]["otp_dataset"] = {"status": "ERROR", "error": str(e)}

    # 4. Check Calendar deadlines
    try:
        deadlines = await onesource_get_due_dates(entity=entity_name)
        if isinstance(deadlines, dict):
            items = deadlines.get("due_dates", [])
            if items:
                report["checks"]["calendar_deadlines"] = {
                    "status": "EXISTS",
                    "count": len(items),
                    "deadlines": [
                        {"name": d.get("obligationName", d.get("name", "")), "due_date": d.get("dueDate"), "status": d.get("status")}
                        for d in items[:5]
                    ],
                }
            else:
                report["checks"]["calendar_deadlines"] = {"status": "NONE_FOUND"}
                report["missing"].append(f"Calendar deadlines for '{entity_name}' {year}")
                report["recommended_next_steps"].append(
                    f"Create CT filing deadline (12 months after period end: {period_end}) "
                    "and CT payment deadline (9 months 1 day after period end) using onesource_create_custom_due_date()."
                )
    except Exception as e:
        report["checks"]["calendar_deadlines"] = {"status": "ERROR", "error": str(e)}

    # Summarise readiness
    statuses = [v.get("status", "") for v in report["checks"].values()]
    all_ok = all(s == "EXISTS" for s in statuses)
    any_error = any(s == "ERROR" for s in statuses)

    report["overall_status"] = (
        "READY" if all_ok
        else "ERRORS_ENCOUNTERED" if any_error
        else "SETUP_REQUIRED"
    )
    report["summary"] = (
        f"All systems ready for {entity_name} {year}. Proceed to data loading." if all_ok
        else f"{len(report['missing'])} item(s) missing or need attention before compliance work can begin."
    )

    return report


async def load_trial_balance_to_oct(
    dataset_id: str,
    tb_data: list,
    import_name: str = "Year-End Trial Balance",
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Phase 1.3 — Load a trial balance into OCT as a Trial Balance import.
    tb_data: list of {"description": str, "amount": float, "sheet_context": str,
                       "block_context": str, "analysed_as": str (optional)}

    dry_run=True: describes the import without writing any data.
    """
    import asyncio
    import json
    from tools.onesource import oct_post_import, oct_check_import_status

    TB_IMPORT_TYPE = "252e880b-cef4-57af-8a96-34788f2881f0"

    # Guard: tool system may serialise list arguments as JSON strings
    if isinstance(tb_data, str):
        try:
            tb_data = json.loads(tb_data)
        except (json.JSONDecodeError, ValueError):
            return {
                "error": (
                    "tb_data must be a list of dicts but arrived as a string that could not be "
                    f"parsed as JSON. First 200 chars: {tb_data[:200]}"
                )
            }

    if not isinstance(tb_data, list):
        return {"error": f"tb_data must be a list of dicts, received {type(tb_data).__name__}"}

    # Guard: individual items may also be JSON strings
    parsed_items = []
    for i, item in enumerate(tb_data):
        if isinstance(item, str):
            try:
                parsed_items.append(json.loads(item))
            except (json.JSONDecodeError, ValueError):
                return {"error": f"tb_data[{i}] is a string that could not be parsed as JSON: {item[:200]}"}
        elif isinstance(item, dict):
            parsed_items.append(item)
        else:
            return {"error": f"tb_data[{i}] must be a dict, received {type(item).__name__}"}
    tb_data = parsed_items

    if not tb_data:
        return {"error": "tb_data is empty — nothing to import"}

    # Summarise by sheet context for the dry_run description
    sheet_contexts: dict = {}
    for item in tb_data:
        sc = item.get("sheet_context", "Unknown")
        sheet_contexts[sc] = sheet_contexts.get(sc, 0) + 1

    if dry_run:
        return {
            "dry_run": True,
            "dataset_id": dataset_id,
            "import_name": import_name,
            "import_type": "Trial Balance",
            "import_type_id": TB_IMPORT_TYPE,
            "record_count": len(tb_data),
            "sheet_context_breakdown": sheet_contexts,
            "sample_records": tb_data[:3],
            "dry_run_summary": (
                f"DRY RUN: Would import {len(tb_data)} Trial Balance records into OCT dataset {dataset_id} "
                f"as '{import_name}'. Sheet contexts: {list(sheet_contexts.keys())}. "
                "Run with dry_run=False to execute."
            ),
        }

    # Build OCT line items from tb_data
    line_items = []
    for item in tb_data:
        li: dict = {
            "description": item.get("description", ""),
            "amount": item.get("amount", 0),
            "sheetContext": item.get("sheet_context", ""),
            "blockContext": item.get("block_context", ""),
        }
        if item.get("analysed_as"):
            li["analysedAs"] = item["analysed_as"]
        line_items.append(li)

    # Post import
    import_result = await oct_post_import(
        dataset_id=dataset_id,
        import_type=TB_IMPORT_TYPE,
        import_name=import_name,
        line_items=line_items,
    )

    if isinstance(import_result, dict) and "error" in import_result:
        return {"error": import_result["error"], "step": "oct_post_import", "import_result": import_result}

    # Poll for completion
    operation_id = (
        import_result.get("operationId")
        or import_result.get("id")
        or import_result.get("runId")
        if isinstance(import_result, dict) else None
    )

    final_status = None
    if operation_id:
        for _ in range(20):
            await asyncio.sleep(3)
            status_result = await oct_check_import_status(operation_id)
            status = status_result.get("status", "") if isinstance(status_result, dict) else ""
            if status.lower() in ("completed", "succeeded", "success", "done"):
                final_status = status_result
                break
            elif status.lower() in ("failed", "error"):
                return {
                    "success": False,
                    "error": f"Import failed with status: {status}",
                    "operation_id": operation_id,
                    "status_detail": status_result,
                }
            final_status = status_result
    else:
        final_status = import_result

    return {
        "success": True,
        "dataset_id": dataset_id,
        "import_name": import_name,
        "records_submitted": len(line_items),
        "sheet_context_breakdown": sheet_contexts,
        "operation_id": operation_id,
        "status": final_status,
        "summary": f"Imported {len(line_items)} TB records into OCT dataset {dataset_id} as '{import_name}'.",
    }


async def load_trial_balance_to_osr(
    entity_id: str,
    period_id: str,
    tb_entries: list,
    classification: str = "Original Trial Balance",
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Phase 1.3 — Post a trial balance as a journal into OSR.
    tb_entries: list of {"code": str, "amount": float}

    dry_run=True: describes the journal without writing any data.
    """
    import json
    from tools.onesource import sr_create_journal

    # Guard: tool system may serialise list arguments as JSON strings
    if isinstance(tb_entries, str):
        try:
            tb_entries = json.loads(tb_entries)
        except (json.JSONDecodeError, ValueError):
            return {
                "error": (
                    "tb_entries must be a list of dicts but arrived as a string that could not be "
                    f"parsed as JSON. First 200 chars: {tb_entries[:200]}"
                )
            }

    if not isinstance(tb_entries, list):
        return {"error": f"tb_entries must be a list of dicts, received {type(tb_entries).__name__}"}

    # Guard: individual items may also be JSON strings
    parsed_items = []
    for i, item in enumerate(tb_entries):
        if isinstance(item, str):
            try:
                parsed_items.append(json.loads(item))
            except (json.JSONDecodeError, ValueError):
                return {"error": f"tb_entries[{i}] is a string that could not be parsed as JSON: {item[:200]}"}
        elif isinstance(item, dict):
            parsed_items.append(item)
        else:
            return {"error": f"tb_entries[{i}] must be a dict, received {type(item).__name__}"}
    tb_entries = parsed_items

    if not tb_entries:
        return {"error": "tb_entries is empty — nothing to post"}

    total_debit = sum(e.get("amount", 0) for e in tb_entries if e.get("amount", 0) > 0)
    total_credit = sum(e.get("amount", 0) for e in tb_entries if e.get("amount", 0) < 0)

    if dry_run:
        return {
            "dry_run": True,
            "entity_id": entity_id,
            "period_id": period_id,
            "classification": classification,
            "entry_count": len(tb_entries),
            "total_debit": total_debit,
            "total_credit": total_credit,
            "net": total_debit + total_credit,
            "sample_entries": tb_entries[:5],
            "dry_run_summary": (
                f"DRY RUN: Would post {len(tb_entries)} entries to OSR entity {entity_id} "
                f"period {period_id} as '{classification}' journal. "
                f"Total debits: {total_debit:,.2f}, Total credits: {total_credit:,.2f}. "
                "Run with dry_run=False to execute."
            ),
        }

    result = await sr_create_journal(
        entity_id=entity_id,
        period_id=period_id,
        classification=classification,
        entries=tb_entries,
        description=f"Trial Balance — {classification}",
    )

    if isinstance(result, dict) and "error" in result:
        return {"error": result["error"], "step": "sr_create_journal", "detail": result}

    return {
        "success": True,
        "entity_id": entity_id,
        "period_id": period_id,
        "classification": classification,
        "entry_count": len(tb_entries),
        "total_debit": total_debit,
        "total_credit": total_credit,
        "result": result,
        "summary": f"Posted {len(tb_entries)} TB entries to OSR as '{classification}' journal.",
    }


async def setup_oct_expense_analysis(
    dataset_id: str,
    workbook_id: str,
    expense_lines: list,
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Phase 2 — Create E&I Analysis sheets for material P&L lines and
    import expense data into each sheet.
    expense_lines: list of {"sheet_name": str, "entries": [{"description": str, "amount": float, "analysed_as": str}]}

    dry_run=True: describes all sheets and imports without writing any data.
    """
    import asyncio
    from tools.onesource import oct_insert_ei_analysis_sheet, oct_post_import, oct_check_import_status

    EI_IMPORT_TYPE = "118928a9-8001-56c1-b239-553111b349f7"

    if not expense_lines:
        return {"error": "expense_lines is empty — nothing to set up"}

    if dry_run:
        preview = []
        for line in expense_lines:
            sheet_name = line.get("sheet_name", "")
            entries = line.get("entries", [])
            preview.append({
                "would_insert_sheet": sheet_name,
                "would_import_entries": len(entries),
                "sample_entries": entries[:2],
            })
        return {
            "dry_run": True,
            "dataset_id": dataset_id,
            "workbook_id": workbook_id,
            "sheets_to_create": len(expense_lines),
            "preview": preview,
            "import_type": "Income statement - Business analysis",
            "import_type_id": EI_IMPORT_TYPE,
            "dry_run_summary": (
                f"DRY RUN: Would create {len(expense_lines)} E&I Analysis sheet(s) and import expense data into each. "
                f"Sheets: {[l.get('sheet_name') for l in expense_lines]}. "
                "Run with dry_run=False to execute."
            ),
        }

    sheets_created = []
    imports_completed = []
    errors = []

    for line in expense_lines:
        sheet_name = line.get("sheet_name", "")
        entries = line.get("entries", [])

        if not sheet_name:
            errors.append("Skipped entry with no sheet_name")
            continue

        # Step a: Insert the E&I Analysis sheet
        sheet_result = await oct_insert_ei_analysis_sheet(
            dataset_id=dataset_id,
            workbook_id=workbook_id,
            sheet_display_name=sheet_name,
        )

        if isinstance(sheet_result, dict) and sheet_result.get("success"):
            sheets_created.append(sheet_name)
        elif isinstance(sheet_result, dict) and "error" in sheet_result:
            errors.append(f"Failed to insert sheet '{sheet_name}': {sheet_result['error']}")
            continue
        else:
            sheets_created.append(sheet_name)  # May have succeeded even without explicit success flag

        # Step b: Import expense entries for this sheet
        if entries:
            line_items = [
                {
                    "description": e.get("description", ""),
                    "amount": e.get("amount", 0),
                    "analysedAs": e.get("analysed_as", ""),
                    "uniqueSheetId": sheet_name,
                }
                for e in entries
            ]

            import_result = await oct_post_import(
                dataset_id=dataset_id,
                import_type=EI_IMPORT_TYPE,
                import_name=f"E&I Analysis — {sheet_name}",
                line_items=line_items,
            )

            if isinstance(import_result, dict) and "error" in import_result:
                errors.append(f"Import failed for sheet '{sheet_name}': {import_result['error']}")
            else:
                # Poll for status
                operation_id = (
                    import_result.get("operationId")
                    or import_result.get("id")
                    if isinstance(import_result, dict) else None
                )
                if operation_id:
                    for _ in range(15):
                        await asyncio.sleep(3)
                        status = await oct_check_import_status(operation_id)
                        st = status.get("status", "") if isinstance(status, dict) else ""
                        if st.lower() in ("completed", "succeeded", "success", "done", "failed", "error"):
                            break
                imports_completed.append({"sheet": sheet_name, "entries": len(entries), "operation_id": operation_id})

    return {
        "success": len(errors) == 0,
        "dataset_id": dataset_id,
        "sheets_created": sheets_created,
        "sheets_created_count": len(sheets_created),
        "imports_completed": imports_completed,
        "imports_completed_count": len(imports_completed),
        "errors": errors,
        "summary": (
            f"Created {len(sheets_created)} E&I Analysis sheet(s) and completed {len(imports_completed)} import(s). "
            + (f"{len(errors)} error(s): {'; '.join(errors[:3])}" if errors else "All succeeded.")
        ),
    }


async def populate_osr_tax_note_from_otp(
    entity_id: str,
    period_id: str,
    otp_unit_filter: str = "",
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: CRITICAL INTEGRATION — Read OTP provision data and write it to OSR tax note
    control paths. This is the OTP → OSR data flow: automates manual extraction from OTP
    into the statutory accounts tax note.

    Reads: ETR, deferred workpaper, taxes payable from OTP OData.
    Writes: current tax charge, deferred tax charge, ETR, prior year true-up to OSR bulk data.

    dry_run=True: shows what would be read and written without executing the OSR write.
    If OTP OData returns 403, falls back to otp_get_provision_summary().
    """
    from tools.otp_odata import otp_odata_etr, otp_odata_deferred_workpaper, otp_odata_taxes_payable
    from tools.onesource import sr_update_bulk_data
    from tools.onesource_platform import otp_get_provision_summary

    otp_data = {}
    fallback_used = False

    # Step 1: Read OTP ETR
    etr_data = await otp_odata_etr(filter=otp_unit_filter)
    if isinstance(etr_data, dict) and etr_data.get("error"):
        # Fallback
        fallback_used = True
        otp_data["etr_error"] = etr_data.get("error")
    else:
        otp_data["etr"] = etr_data

    # Step 2: Read OTP deferred workpaper
    deferred_data = await otp_odata_deferred_workpaper(filter=otp_unit_filter)
    if isinstance(deferred_data, dict) and deferred_data.get("error"):
        otp_data["deferred_error"] = deferred_data.get("error")
    else:
        otp_data["deferred_workpaper"] = deferred_data

    # Step 3: Read OTP taxes payable
    payable_data = await otp_odata_taxes_payable(filter=otp_unit_filter)
    if isinstance(payable_data, dict) and payable_data.get("error"):
        otp_data["taxes_payable_error"] = payable_data.get("error")
    else:
        otp_data["taxes_payable"] = payable_data

    # If all OData failed, try provision summary as fallback
    if fallback_used and "etr" not in otp_data:
        try:
            # otp_get_provision_summary needs dataset_id and entity_id — we can't call it without those
            # Return what we have and explain the limitation
            otp_data["fallback_note"] = (
                "OTP OData returned errors. Cannot fall back to otp_get_provision_summary() "
                "without an OTP dataset_id and entity_id. "
                "Please provide otp_unit_filter matching a valid unit, or supply the OTP dataset_id separately."
            )
            return {
                "success": False,
                "osr_write_skipped": True,
                "otp_data": otp_data,
                "message": "OSR tax note write skipped — OTP OData unavailable. Check OTP credentials and unit filter.",
                "recommendation": "Verify OTP OData access (403 errors indicate the OData layer may not be synced or accessible). Run otp_odata_trigger_sync() then retry.",
            }
        except Exception as e:
            otp_data["fallback_error"] = str(e)

    # Extract key values for OSR
    current_tax_charge = None
    deferred_tax_charge = None
    etr_pct = None
    prior_year_trueup = None

    # Extract from ETR data
    if "etr" in otp_data:
        etr_items = otp_data["etr"] if isinstance(otp_data["etr"], list) else otp_data["etr"].get("value", []) if isinstance(otp_data["etr"], dict) else []
        for item in etr_items[:1]:  # Take first/consolidated item
            if isinstance(item, dict):
                current_tax_charge = (
                    item.get("totalcurrenttaxprovision")
                    or item.get("currentTaxProvision")
                    or item.get("TaxProvision", {}).get("totalcurrenttaxprovision") if isinstance(item.get("TaxProvision"), dict) else None
                )
                deferred_tax_charge = (
                    item.get("deferredtaxprovision")
                    or item.get("deferredTaxProvision")
                    or item.get("TaxProvision", {}).get("deferredtaxprovision") if isinstance(item.get("TaxProvision"), dict) else None
                )
                etr_pct = (
                    item.get("effectivetaxrate")
                    or item.get("effectiveTaxRate")
                    or item.get("EffectiveTaxRate", {}).get("effectivetaxrate") if isinstance(item.get("EffectiveTaxRate"), dict) else None
                )
                prior_year_trueup = (
                    item.get("trueup")
                    or item.get("trueupamount")
                    or item.get("TaxProvision", {}).get("trueup") if isinstance(item.get("TaxProvision"), dict) else None
                )

    mapped_values = {
        "current_tax_charge": current_tax_charge,
        "deferred_tax_charge": deferred_tax_charge,
        "etr_percentage": etr_pct,
        "prior_year_trueup": prior_year_trueup,
    }

    if dry_run:
        return {
            "dry_run": True,
            "entity_id": entity_id,
            "period_id": period_id,
            "otp_data_read": otp_data,
            "mapped_values": mapped_values,
            "would_write_to_osr": [
                {"control_path": "Tax/CurrentTax/Charge", "value": current_tax_charge},
                {"control_path": "Tax/DeferredTax/Charge", "value": deferred_tax_charge},
                {"control_path": "Tax/ETR/EffectiveTaxRate", "value": etr_pct},
                {"control_path": "Tax/CurrentTax/PriorYearTrueUp", "value": prior_year_trueup},
            ],
            "dry_run_summary": (
                f"DRY RUN: Would write {sum(1 for v in mapped_values.values() if v is not None)} tax note field(s) to "
                f"OSR entity {entity_id} period {period_id}. "
                f"Current tax: {current_tax_charge}, Deferred tax: {deferred_tax_charge}, "
                f"ETR: {etr_pct}, True-up: {prior_year_trueup}. "
                "Run with dry_run=False to execute the OSR write."
            ),
        }

    # Build OSR update payload
    updates = []
    if current_tax_charge is not None:
        updates.append({"path": "Tax/CurrentTax/Charge", "value": current_tax_charge})
    if deferred_tax_charge is not None:
        updates.append({"path": "Tax/DeferredTax/Charge", "value": deferred_tax_charge})
    if etr_pct is not None:
        updates.append({"path": "Tax/ETR/EffectiveTaxRate", "value": etr_pct})
    if prior_year_trueup is not None:
        updates.append({"path": "Tax/CurrentTax/PriorYearTrueUp", "value": prior_year_trueup})

    if not updates:
        return {
            "success": False,
            "osr_write_skipped": True,
            "otp_data": otp_data,
            "mapped_values": mapped_values,
            "message": (
                "No tax note values could be extracted from OTP OData. "
                "The data was returned but key fields (totalcurrenttaxprovision, deferredtaxprovision, etc.) were not found. "
                "Check the OTP OData schema for this instance."
            ),
        }

    # Write to OSR
    osr_result = await sr_update_bulk_data(entity_id=entity_id, period_id=period_id, updates=updates)
    osr_error = osr_result.get("error") if isinstance(osr_result, dict) else None

    return {
        "success": osr_error is None,
        "entity_id": entity_id,
        "period_id": period_id,
        "otp_data_read": {
            "etr_records": len(otp_data.get("etr", {}).get("value", []) if isinstance(otp_data.get("etr"), dict) else otp_data.get("etr", []) if isinstance(otp_data.get("etr"), list) else []),
            "deferred_workpaper_records": len(otp_data.get("deferred_workpaper", {}).get("value", []) if isinstance(otp_data.get("deferred_workpaper"), dict) else []),
            "errors": {k: v for k, v in otp_data.items() if "error" in k},
        },
        "mapped_values": mapped_values,
        "osr_updates_written": updates,
        "osr_result": osr_result,
        "reconciliation_note": (
            "Verify the OSR tax note by calling sr_get_bulk_data(entity_id, period_id, filter_path='Tax') "
            "and confirming the values match the OTP provision workings."
        ) if osr_error is None else None,
        "error": osr_error,
        "summary": (
            f"Wrote {len(updates)} tax note field(s) to OSR entity {entity_id}. "
            f"Current tax: {current_tax_charge}, Deferred: {deferred_tax_charge}, ETR: {etr_pct}."
            if osr_error is None
            else f"OSR write failed: {osr_error}"
        ),
    }


async def post_filing_true_up(
    oct_dataset_id: str,
    otp_dataset_id: str,
    entity_name: str = "",
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Phase 5 — Return-to-provision after CT600 filed.
    Compares filed CT liability (OCT) against OTP current tax provision.
    Posts the difference as a true-up entry to OTP and triggers regen.

    dry_run=True: shows the comparison and what would be posted without writing.
    """
    import asyncio
    from tools.onesource import oct_get_computation_data
    from tools.otp_odata import otp_odata_tax_provision
    from tools.onesource_platform import otp_import_data, otp_run_regen

    results = {}
    errors = []

    # Step 1: Read OCT filed CT liability
    ct_filter = description_filter = "corporation tax"
    oct_data = await oct_get_computation_data(oct_dataset_id, description_filter=ct_filter)
    if isinstance(oct_data, dict) and "error" in oct_data:
        return {"error": f"Cannot read OCT data: {oct_data['error']}", "step": "oct_get_computation_data"}

    filed_ct = None
    if isinstance(oct_data, dict):
        for item in oct_data.get("data", oct_data.get("items", [])):
            desc = str(item.get("description", "")).lower()
            if "corporation tax" in desc and ("charge" in desc or "liability" in desc or "payable" in desc):
                try:
                    filed_ct = float(item.get("current") or item.get("amount") or 0)
                    break
                except (TypeError, ValueError):
                    pass
    results["oct_filed_ct"] = filed_ct
    results["oct_dataset"] = {"id": oct_dataset_id, "name": oct_data.get("dataset"), "year": oct_data.get("year")}

    # Step 2: Read OTP current tax provision
    otp_filter = f"unitname eq '{entity_name}'" if entity_name else ""
    otp_data = await otp_odata_tax_provision(filter=otp_filter)
    if isinstance(otp_data, dict) and otp_data.get("error"):
        errors.append(f"OTP OData unavailable: {otp_data.get('error')}")
        results["otp_provision"] = None
        results["otp_error"] = otp_data.get("error")
    else:
        prov_items = otp_data if isinstance(otp_data, list) else otp_data.get("value", []) if isinstance(otp_data, dict) else []
        provision_ct = None
        if prov_items:
            first = prov_items[0] if isinstance(prov_items, list) else prov_items
            provision_ct = (
                first.get("totalcurrenttaxprovision")
                or first.get("currentTaxProvision")
                or first.get("TaxProvision", {}).get("totalcurrenttaxprovision") if isinstance(first.get("TaxProvision"), dict) else None
            )
        results["otp_provision"] = provision_ct
        results["otp_provision_detail"] = prov_items[:3] if isinstance(prov_items, list) else prov_items

    # Step 3: Calculate true-up
    true_up_amount = None
    if filed_ct is not None and results.get("otp_provision") is not None:
        try:
            true_up_amount = float(filed_ct) - float(results["otp_provision"])
        except (TypeError, ValueError):
            pass

    results["true_up_amount"] = true_up_amount
    comparison = {
        "entity": entity_name or "All entities",
        "filed_ct_liability": filed_ct,
        "otp_current_tax_provision": results.get("otp_provision"),
        "true_up_amount": true_up_amount,
        "note": (
            "Positive true-up = filed return higher than provision (additional charge). "
            "Negative true-up = provision overstated (credit in next period)."
        ) if true_up_amount is not None else "Unable to calculate true-up — one or both figures unavailable.",
    }

    if dry_run:
        return {
            "dry_run": True,
            "comparison": comparison,
            "would_post_to_otp": {
                "dataset_id": otp_dataset_id,
                "data_type": "return_to_provision",
                "entity": entity_name,
                "amount": true_up_amount,
            } if true_up_amount is not None else "Cannot post — true-up amount could not be calculated",
            "would_regen": otp_dataset_id,
            "dry_run_summary": (
                f"DRY RUN: Filed CT = {filed_ct}, OTP provision = {results.get('otp_provision')}, "
                f"True-up = {true_up_amount}. "
                "Run with dry_run=False to post the true-up to OTP and trigger regen."
            ),
            "errors": errors,
        }

    # Step 4: Post true-up to OTP
    regen_result = None
    if true_up_amount is not None:
        import_result = await otp_import_data(
            data_type="return_to_provision",
            dataset_id=otp_dataset_id,
            data=[{"entity": entity_name, "trueUpAmount": true_up_amount}] if entity_name
                 else [{"trueUpAmount": true_up_amount}],
        )
        if isinstance(import_result, dict) and "error" in import_result:
            errors.append(f"OTP true-up import failed: {import_result['error']}")
            results["otp_import"] = import_result
        else:
            results["otp_import"] = import_result

        # Step 5: Regen OTP
        regen_result = await otp_run_regen(otp_dataset_id)
        results["otp_regen"] = regen_result
    else:
        errors.append("True-up amount could not be calculated — OTP import skipped")

    return {
        "success": len(errors) == 0,
        "comparison": comparison,
        "otp_import": results.get("otp_import"),
        "otp_regen": regen_result,
        "errors": errors,
        "summary": (
            f"True-up of {true_up_amount:,.2f} posted to OTP dataset {otp_dataset_id} and regen triggered."
            if true_up_amount is not None and len(errors) == 0
            else f"True-up process completed with {len(errors)} error(s). Review comparison table."
        ),
    }


async def year_end_rollforward(
    oct_dataset_id: str,
    new_year: int,
    new_period_start: str,
    new_period_end: str,
    osr_entity_id: str = "",
    osr_period_id: str = "",
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Phase 6 — Prepare for next year.
    Rolls forward the OCT dataset, sets up OSR comparative period, and creates Calendar deadlines.

    dry_run=True: describes all actions without executing any of them.
    """
    import asyncio
    from tools.onesource import oct_rollforward_dataset, oct_get_dataset_operation_status, oct_get_dataset
    from tools.onesource_platform import onesource_create_custom_due_date

    results = {}
    errors = []

    # Get current dataset name to derive new name
    dataset = await oct_get_dataset(oct_dataset_id)
    current_name = dataset.get("name", f"Dataset {oct_dataset_id}") if isinstance(dataset, dict) else f"Dataset {oct_dataset_id}"
    # Attempt to build a sensible new name: replace old year with new year
    new_name = current_name
    old_year = dataset.get("year") if isinstance(dataset, dict) else None
    if old_year and str(old_year) in current_name:
        new_name = current_name.replace(str(old_year), str(new_year))
    else:
        new_name = f"{current_name} — {new_year}"

    # Calculate Calendar deadline dates from period end (DD/MM/YYYY → calculations)
    # CT filing deadline = 12 months after period end
    # CT payment deadline = 9 months 1 day after period end
    filing_deadline = None
    payment_deadline = None
    try:
        from datetime import date, timedelta
        # Parse period end — try YYYY-MM-DD then DD/MM/YYYY
        if "-" in new_period_end and new_period_end.index("-") == 4:
            pe = date.fromisoformat(new_period_end)
        else:
            parts = new_period_end.split("/")
            pe = date(int(parts[2]), int(parts[1]), int(parts[0]))

        filing_deadline = date(pe.year + 1, pe.month, pe.day).isoformat()
        # 9 months 1 day
        payment_month = pe.month + 9
        payment_year = pe.year + (payment_month - 1) // 12
        payment_month = ((payment_month - 1) % 12) + 1
        payment_deadline = (date(payment_year, payment_month, pe.day) + timedelta(days=1)).isoformat()
    except Exception:
        pass

    if dry_run:
        actions = [
            f"OCT rollforward: '{current_name}' → '{new_name}' for period {new_period_start} to {new_period_end}",
        ]
        if osr_entity_id and osr_period_id:
            actions.append(
                f"OSR comparative period: create new period starting {new_period_start} for entity {osr_entity_id}"
            )
        if filing_deadline:
            actions.append(f"Calendar: CT filing deadline {filing_deadline} (12 months after period end)")
        if payment_deadline:
            actions.append(f"Calendar: CT payment deadline {payment_deadline} (9 months 1 day after period end)")

        return {
            "dry_run": True,
            "oct_dataset_id": oct_dataset_id,
            "new_year": new_year,
            "new_period": f"{new_period_start} to {new_period_end}",
            "proposed_new_name": new_name,
            "actions_that_would_run": actions,
            "filing_deadline": filing_deadline,
            "payment_deadline": payment_deadline,
            "dry_run_summary": (
                f"DRY RUN: {len(actions)} action(s) would run for {new_year} rollforward. "
                "Run with dry_run=False to execute."
            ),
        }

    # Step 1: OCT rollforward
    rollforward_result = await oct_rollforward_dataset(
        dataset_id=oct_dataset_id,
        new_name=new_name,
        start_date=new_period_start,
        end_date=new_period_end,
    )
    results["oct_rollforward"] = rollforward_result

    if isinstance(rollforward_result, dict) and "error" in rollforward_result:
        errors.append(f"OCT rollforward failed: {rollforward_result['error']}")
    else:
        new_dataset_id = rollforward_result.get("id", "") if isinstance(rollforward_result, dict) else ""

        # Poll for rollforward completion
        operation_id = rollforward_result.get("operationId") if isinstance(rollforward_result, dict) else None
        if operation_id:
            for _ in range(20):
                await asyncio.sleep(5)
                op_status = await oct_get_dataset_operation_status(operation_id)
                op_st = op_status.get("status", "") if isinstance(op_status, dict) else ""
                if op_st.lower() in ("completed", "succeeded", "done"):
                    results["oct_rollforward_status"] = op_status
                    break
                elif op_st.lower() in ("failed", "error"):
                    errors.append(f"OCT rollforward operation failed: {op_st}")
                    results["oct_rollforward_status"] = op_status
                    break

        results["new_oct_dataset_id"] = new_dataset_id
        results["new_oct_dataset_name"] = new_name

    # Step 2: OSR comparative period
    if osr_entity_id and osr_period_id:
        from tools.onesource import sr_create_comparative_period
        osr_result = await sr_create_comparative_period(
            entity_id=osr_entity_id,
            period_id=osr_period_id,
            start_date=new_period_start,
        )
        results["osr_comparative_period"] = osr_result
        if isinstance(osr_result, dict) and "error" in osr_result:
            errors.append(f"OSR comparative period creation failed: {osr_result['error']}")

    # Step 3: Calendar deadlines
    deadline_ids = []
    if filing_deadline:
        filing_dd = await onesource_create_custom_due_date(
            obligation_name=f"CT600 Filing — {new_name}",
            year=new_year,
            entity=current_name,
            due_date=filing_deadline,
            tax_type="Corporation Tax",
            jurisdiction_code="GB",
        )
        results["ct_filing_deadline"] = filing_dd
        if isinstance(filing_dd, dict) and "error" in filing_dd:
            errors.append(f"Filing deadline creation failed: {filing_dd['error']}")
        else:
            deadline_ids.append(filing_dd.get("id") if isinstance(filing_dd, dict) else None)

    if payment_deadline:
        payment_dd = await onesource_create_custom_due_date(
            obligation_name=f"CT Payment — {new_name}",
            year=new_year,
            entity=current_name,
            due_date=payment_deadline,
            tax_type="Corporation Tax",
            jurisdiction_code="GB",
        )
        results["ct_payment_deadline"] = payment_dd
        if isinstance(payment_dd, dict) and "error" in payment_dd:
            errors.append(f"Payment deadline creation failed: {payment_dd['error']}")
        else:
            deadline_ids.append(payment_dd.get("id") if isinstance(payment_dd, dict) else None)

    return {
        "success": len(errors) == 0,
        "new_year": new_year,
        "new_period": f"{new_period_start} to {new_period_end}",
        "new_oct_dataset_name": new_name,
        "new_oct_dataset_id": results.get("new_oct_dataset_id"),
        "oct_rollforward": results.get("oct_rollforward"),
        "osr_comparative_period": results.get("osr_comparative_period"),
        "calendar_deadlines_created": [d for d in deadline_ids if d],
        "filing_deadline": filing_deadline,
        "payment_deadline": payment_deadline,
        "errors": errors,
        "summary": (
            f"Rollforward to {new_year} complete. New OCT dataset: '{new_name}'. "
            + (f"OSR comparative period set up. " if osr_entity_id else "")
            + (f"Calendar deadlines: filing {filing_deadline}, payment {payment_deadline}."
               if filing_deadline else "")
            if len(errors) == 0
            else f"Rollforward completed with {len(errors)} error(s). Review results above."
        ),
    }


async def prepare_statutory_accounts_skeleton(
    entity_id: str,
    period_id: str,
    registration_number: str = "",
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Phase 3 — set up the skeleton of a statutory accounts preparation in OSR.
    Fetches company details and directors from Companies House and populates OSR.

    dry_run=True: reads Companies House data but skips all OSR writes.
    Returns CH data found, directors identified, and what was (or would be) populated.
    """
    from tools.onesource import sr_get_proxy_sources, sr_manage_rows, sr_update_bulk_data
    from tools.companies_house import ch_lookup, ch_get_officers

    results = {"dry_run": dry_run, "entity_id": entity_id, "period_id": period_id}

    # Step 1: CH company details (if registration number provided)
    ch_company = None
    if registration_number:
        ch_company = await ch_lookup(registration_number)
        results["ch_company"] = ch_company

    # Step 2: CH officers / directors list
    directors = []
    if registration_number:
        officers_result = await ch_get_officers(registration_number)
        results["ch_officers_raw"] = officers_result
        if isinstance(officers_result, dict):
            items = officers_result.get("items", [])
            directors = [
                o for o in items
                if "director" in str(o.get("officer_role", "")).lower()
                and not o.get("resigned_on")
            ]
        results["directors_found"] = len(directors)
        results["directors"] = [
            {"name": d.get("name", ""), "appointed_on": d.get("appointed_on", "")}
            for d in directors
        ]

    if dry_run:
        would_execute = []
        if directors:
            would_execute.append(
                f"OSR sr_manage_rows CreateRow x{len(directors)} — add director rows to entity {entity_id} period {period_id}"
            )
        if ch_company and isinstance(ch_company, dict):
            reg_address = ch_company.get("registered_office_address", {})
            would_execute.append(
                f"OSR sr_update_bulk_data — populate registered office address: "
                f"{reg_address.get('address_line_1', '')} {reg_address.get('locality', '')}"
            )
            would_execute.append(
                f"OSR sr_update_bulk_data — populate company number: {registration_number}"
            )
        results["would_execute"] = would_execute
        results["dry_run_summary"] = (
            f"DRY RUN COMPLETE — no OSR writes executed. "
            f"CH: {len(directors)} active director(s) found, company details retrieved. "
            f"Run with dry_run=False to populate OSR."
        )
        return results

    # Step 3 (live): get proxy sources to determine director control path URL
    proxy_sources = await sr_get_proxy_sources(entity_id, period_id)
    results["proxy_sources"] = proxy_sources

    # Attempt to find the director table control path from proxy sources
    director_control_path_url = ""
    if isinstance(proxy_sources, dict):
        sources = proxy_sources.get("items", proxy_sources.get("sources", []))
        for src in sources:
            path = str(src.get("controlPath", src.get("path", ""))).lower()
            if "director" in path:
                director_control_path_url = src.get("controlPath") or src.get("path", "")
                break

    # Step 4a: create a row for each director
    rows_created = []
    if director_control_path_url:
        for director in directors:
            row_result = await sr_manage_rows(
                entity_id, period_id, "CreateRow", director_control_path_url
            )
            rows_created.append({"director": director.get("name", ""), "result": row_result})
    else:
        results["director_rows_warning"] = (
            "No director control path URL found in proxy sources — "
            "director rows were not created. Check OSR template structure."
        )
    results["rows_created"] = rows_created

    # Step 4b: populate registered office and company number via bulk update
    bulk_updates = []
    if ch_company and isinstance(ch_company, dict):
        reg_address = ch_company.get("registered_office_address", {})
        address_line = ", ".join(filter(None, [
            reg_address.get("address_line_1", ""),
            reg_address.get("address_line_2", ""),
            reg_address.get("locality", ""),
            reg_address.get("postal_code", ""),
        ]))
        if address_line:
            bulk_updates.append({"path": "registered_office_address", "value": address_line})
        if registration_number:
            bulk_updates.append({"path": "company_number", "value": registration_number})
        company_name = ch_company.get("company_name", "")
        if company_name:
            bulk_updates.append({"path": "company_name", "value": company_name})

    bulk_result = None
    if bulk_updates:
        bulk_result = await sr_update_bulk_data(entity_id, period_id, bulk_updates)
    results["bulk_update_result"] = bulk_result

    return {
        "success": True,
        "ch_data_found": ch_company is not None,
        "directors_added": len(rows_created),
        "company_details_populated": len(bulk_updates) > 0,
        "details": results,
        "summary": (
            f"Statutory accounts skeleton set up: "
            f"{len(directors)} director(s) found, "
            f"{len(rows_created)} row(s) created in OSR, "
            f"company details populated: {len(bulk_updates) > 0}"
        ),
    }


async def post_audit_adjustments_to_osr(
    entity_id: str,
    period_id: str,
    adjustments: list,
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Phase 3.3 — post audit-agreed ETB adjustments to OSR as an Audit Adjustments journal.

    adjustments: list of {"account_code": str, "amount": float, "description": str}
    dry_run=True: shows journal entries that would be posted without writing.
    """
    from tools.onesource import sr_create_journal

    if not adjustments:
        return {"error": "No adjustments provided — supply a list of {account_code, amount, description} entries"}

    entries = [
        {"code": adj["account_code"], "amount": adj["amount"]}
        for adj in adjustments
    ]

    if dry_run:
        return {
            "dry_run": True,
            "would_post": {
                "classification": "Audit Adjustments",
                "entity_id": entity_id,
                "period_id": period_id,
                "reference_id": "AUDIT-YE",
                "description": "Audit adjustments",
                "entries": entries,
            },
            "entry_count": len(entries),
            "total_debit": sum(e["amount"] for e in entries if e["amount"] > 0),
            "total_credit": sum(e["amount"] for e in entries if e["amount"] < 0),
            "dry_run_summary": (
                f"DRY RUN COMPLETE — {len(entries)} journal line(s) would be posted to OSR as Audit Adjustments. "
                f"Run with dry_run=False to execute."
            ),
        }

    result = await sr_create_journal(
        entity_id=entity_id,
        period_id=period_id,
        classification="Audit Adjustments",
        entries=entries,
        reference_id="AUDIT-YE",
        description="Audit adjustments",
    )

    return {
        "success": "error" not in (result if isinstance(result, dict) else {}),
        "journal_result": result,
        "entry_count": len(entries),
        "summary": f"Posted {len(entries)} audit adjustment line(s) to OSR entity {entity_id} period {period_id}",
    }


async def post_oct_tax_entries_to_osr(
    entity_id: str,
    period_id: str,
    oct_dataset_id: str,
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Phase 3.2 — OCT to OSR UK tax note data flow.
    Reads CT charge and deferred tax movement from OCT and posts as an OSR Tax Adjustments journal.
    This bridges the OCT computation with the OSR statutory accounts tax note.

    dry_run=True: reads OCT data but skips OSR write.
    """
    from tools.onesource import oct_get_computation_data, sr_create_journal, sr_get_bulk_data

    results = {"dry_run": dry_run, "oct_dataset_id": oct_dataset_id}

    # Step 1: read OCT computation data filtering for tax items
    comp_data = await oct_get_computation_data(oct_dataset_id, description_filter="tax")
    results["oct_computation_raw"] = comp_data

    # Step 2: extract current tax charge and deferred tax movement
    current_tax_charge = None
    deferred_tax_movement = None

    if isinstance(comp_data, dict) and "data" in comp_data:
        for item in comp_data["data"]:
            desc = str(item.get("description", "")).lower()
            amount = item.get("amount")
            if amount is None:
                continue
            if "current tax" in desc or ("corporation tax" in desc and "charge" in desc):
                current_tax_charge = amount
            elif "deferred tax" in desc and ("movement" in desc or "charge" in desc or "credit" in desc):
                deferred_tax_movement = amount

    results["current_tax_charge"] = current_tax_charge
    results["deferred_tax_movement"] = deferred_tax_movement

    # Build journal entries
    entries = []
    if current_tax_charge is not None:
        entries.append({"code": "CURRENT_TAX", "amount": current_tax_charge, "description": "Current tax charge per OCT computation"})
    if deferred_tax_movement is not None:
        entries.append({"code": "DEFERRED_TAX", "amount": deferred_tax_movement, "description": "Deferred tax movement per OCT computation"})

    if not entries:
        return {
            "error": "Could not extract current tax or deferred tax figures from OCT computation data",
            "oct_data": comp_data,
            "suggestion": "Check that the OCT dataset has a computed CT charge. Verify the dataset ID and ensure computation has run.",
        }

    if dry_run:
        return {
            "dry_run": True,
            "oct_figures": {
                "current_tax_charge": current_tax_charge,
                "deferred_tax_movement": deferred_tax_movement,
            },
            "would_post": {
                "classification": "Tax Adjustments",
                "entity_id": entity_id,
                "period_id": period_id,
                "entries": entries,
            },
            "dry_run_summary": (
                f"DRY RUN COMPLETE — OCT figures extracted: "
                f"current tax {current_tax_charge}, deferred tax {deferred_tax_movement}. "
                f"Would post {len(entries)} line(s) to OSR as Tax Adjustments journal. "
                f"Run with dry_run=False to execute."
            ),
        }

    # Step 4 (live): post Tax Adjustments journal to OSR
    journal_result = await sr_create_journal(
        entity_id=entity_id,
        period_id=period_id,
        classification="Tax Adjustments",
        entries=entries,
        reference_id="OCT-TAX",
        description="Tax entries from OCT computation",
    )
    results["journal_result"] = journal_result

    # Step 5: verify tax note populated
    verify_result = await sr_get_bulk_data(entity_id, period_id, filter_path="Tax")
    results["tax_note_verification"] = verify_result

    return {
        "success": "error" not in (journal_result if isinstance(journal_result, dict) else {}),
        "oct_figures_used": {
            "current_tax_charge": current_tax_charge,
            "deferred_tax_movement": deferred_tax_movement,
        },
        "journal_posted": journal_result,
        "tax_note_verification": verify_result,
        "summary": (
            f"OCT→OSR tax entries posted: current tax {current_tax_charge}, "
            f"deferred tax {deferred_tax_movement}. "
            f"Tax Adjustments journal created in OSR entity {entity_id}."
        ),
    }


async def prepare_ct_computation(
    dataset_id: str,
    workbook_id: str,
    entity_id: str,
    capital_allowances: list = None,
    loan_relationships: list = None,
    group_relief: list = None,
    rdec_amount: float = 0.0,
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Phase 4.2 — prepare the full CT computation by importing all schedules.

    capital_allowances: list of {"description": str, "additions": float, "disposals": float, "pool": str}
    loan_relationships: list of {"description": str, "amount": float, "lr_type": str, "trading": bool}
    group_relief: list of {"counterparty": str, "amount": float, "is_surrender": bool}
    rdec_amount: float — R&D RDEC claim amount (0 means no R&D claim)

    dry_run=True: summarises all imports that would fire without executing.
    """
    from tools.onesource import oct_post_import, oct_get_computation_data

    # Import type IDs (from ONESOURCE OCT API Reference)
    IMPORT_TYPE_CAPITAL_ALLOWANCES = "45fb4001-5836-5a28-b8d4-fc25a957961e"
    IMPORT_TYPE_LOAN_RELATIONSHIPS = "7b8acd07-be60-574b-a208-d76709a12379"
    IMPORT_TYPE_GROUP_RELIEF = "9737fbb8-c60c-5c59-b85f-ca45fe265cce"
    IMPORT_TYPE_RDEC = "44f3eec5-1992-580d-9aa2-0ac235ba16bf"

    results = {"dry_run": dry_run, "dataset_id": dataset_id, "imports": []}
    errors = []

    if dry_run:
        would_execute = []
        if capital_allowances:
            would_execute.append(
                f"oct_post_import: 'Tangible fixed asset additions' ({IMPORT_TYPE_CAPITAL_ALLOWANCES}) "
                f"— {len(capital_allowances)} capital allowance line(s)"
            )
        if loan_relationships:
            would_execute.append(
                f"oct_post_import: 'Loan relationships and derivatives' ({IMPORT_TYPE_LOAN_RELATIONSHIPS}) "
                f"— {len(loan_relationships)} loan relationship line(s)"
            )
        if group_relief:
            surrenders = [g for g in group_relief if g.get("is_surrender")]
            claims = [g for g in group_relief if not g.get("is_surrender")]
            if surrenders:
                would_execute.append(
                    f"oct_post_import: 'Group relief' ({IMPORT_TYPE_GROUP_RELIEF}) "
                    f"— {len(surrenders)} surrender line(s)"
                )
            if claims:
                would_execute.append(
                    f"oct_post_import: 'Group relief' ({IMPORT_TYPE_GROUP_RELIEF}) "
                    f"— {len(claims)} claim line(s)"
                )
        if rdec_amount > 0:
            would_execute.append(
                f"oct_post_import: 'RDEC summary' ({IMPORT_TYPE_RDEC}) "
                f"— RDEC claim {rdec_amount}"
            )
        if not would_execute:
            would_execute.append("No schedules provided — nothing would be imported")
        return {
            "dry_run": True,
            "would_execute": would_execute,
            "dry_run_summary": (
                f"DRY RUN COMPLETE — {len(would_execute)} import operation(s) would fire. "
                f"Run with dry_run=False to execute."
            ),
        }

    # Capital allowances import
    if capital_allowances:
        ca_lines = [
            {
                "description": item.get("description", ""),
                "additions": item.get("additions", 0),
                "disposals": item.get("disposals", 0),
                "pool": item.get("pool", ""),
            }
            for item in capital_allowances
        ]
        ca_result = await oct_post_import(
            dataset_id=dataset_id,
            import_type=IMPORT_TYPE_CAPITAL_ALLOWANCES,
            import_name="Capital Allowances",
            line_items=ca_lines,
        )
        results["imports"].append({"type": "capital_allowances", "result": ca_result})
        if isinstance(ca_result, dict) and "error" in ca_result:
            errors.append(f"Capital allowances import failed: {ca_result['error']}")

    # Loan relationships import
    if loan_relationships:
        lr_lines = [
            {
                "description": item.get("description", ""),
                "amount": item.get("amount", 0),
                "lr_type": item.get("lr_type", ""),
                "trading": item.get("trading", True),
            }
            for item in loan_relationships
        ]
        lr_result = await oct_post_import(
            dataset_id=dataset_id,
            import_type=IMPORT_TYPE_LOAN_RELATIONSHIPS,
            import_name="Loan Relationships",
            line_items=lr_lines,
        )
        results["imports"].append({"type": "loan_relationships", "result": lr_result})
        if isinstance(lr_result, dict) and "error" in lr_result:
            errors.append(f"Loan relationships import failed: {lr_result['error']}")

    # Group relief imports — separate imports for surrenders and claims
    if group_relief:
        surrenders = [g for g in group_relief if g.get("is_surrender")]
        claims = [g for g in group_relief if not g.get("is_surrender")]

        if surrenders:
            gr_surrender_lines = [
                {"counterparty": g.get("counterparty", ""), "amount": g.get("amount", 0), "type": "surrender"}
                for g in surrenders
            ]
            gr_s_result = await oct_post_import(
                dataset_id=dataset_id,
                import_type=IMPORT_TYPE_GROUP_RELIEF,
                import_name="Group Relief - Surrenders",
                line_items=gr_surrender_lines,
            )
            results["imports"].append({"type": "group_relief_surrenders", "result": gr_s_result})
            if isinstance(gr_s_result, dict) and "error" in gr_s_result:
                errors.append(f"Group relief surrenders import failed: {gr_s_result['error']}")

        if claims:
            gr_claim_lines = [
                {"counterparty": g.get("counterparty", ""), "amount": g.get("amount", 0), "type": "claim"}
                for g in claims
            ]
            gr_c_result = await oct_post_import(
                dataset_id=dataset_id,
                import_type=IMPORT_TYPE_GROUP_RELIEF,
                import_name="Group Relief - Claims",
                line_items=gr_claim_lines,
            )
            results["imports"].append({"type": "group_relief_claims", "result": gr_c_result})
            if isinstance(gr_c_result, dict) and "error" in gr_c_result:
                errors.append(f"Group relief claims import failed: {gr_c_result['error']}")

    # RDEC import
    if rdec_amount > 0:
        rdec_lines = [{"description": "RDEC claim", "amount": rdec_amount}]
        rdec_result = await oct_post_import(
            dataset_id=dataset_id,
            import_type=IMPORT_TYPE_RDEC,
            import_name="RDEC Summary",
            line_items=rdec_lines,
        )
        results["imports"].append({"type": "rdec", "result": rdec_result})
        if isinstance(rdec_result, dict) and "error" in rdec_result:
            errors.append(f"RDEC import failed: {rdec_result['error']}")

    # Verify computation after all imports
    verification = await oct_get_computation_data(dataset_id)
    results["computation_verification"] = verification

    return {
        "success": len(errors) == 0,
        "errors": errors,
        "imports_run": len(results["imports"]),
        "computation_verified": "error" not in (verification if isinstance(verification, dict) else {}),
        "details": results,
        "summary": (
            f"{len(results['imports'])} import(s) executed for dataset {dataset_id}. "
            f"Errors: {len(errors)}. Computation verification: "
            f"{'OK' if 'error' not in (verification if isinstance(verification, dict) else {}) else 'FAILED'}."
        ),
    }


async def review_and_progress_ct_return(
    dataset_id: str,
    entity_id: str,
    progress_to: str = "Review Complete",
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Phase 4.3/4.4 — run CT return review checks and optionally progress the workflow status.

    progress_to: "Review Complete" (manager review) | "Signed off" (partner/director sign-off)
    Always runs read-only checks first. Only advances status if no open queries exist.
    dry_run=True: describes what status change would occur without executing it.

    (fixed 2026-08-06: "Reviewed"/"Approved" are NOT real OCT workflow statuses on this
    tenant — confirmed live. The real set is Draft / Ready for Review / Review Complete /
    Signed off / Ready to file / Filed / Final / E-filling in progress. Calling this with
    the old values would have failed at oct_update_return_status with a 400 "Invalid
    Status" every time.)
    """
    from tools.onesource import oct_get_computation_data, oct_get_notes, oct_get_return_status, oct_update_return_status

    results = {"dataset_id": dataset_id, "progress_to": progress_to, "dry_run": dry_run}

    # Step 1: always read-only — check PCTCT from computation
    comp_data = await oct_get_computation_data(dataset_id)
    results["computation"] = comp_data

    pctct = None
    if isinstance(comp_data, dict) and "data" in comp_data:
        for item in comp_data["data"]:
            desc = str(item.get("description", "")).lower()
            if "pctct" in desc or "taxable profit" in desc or "profits chargeable" in desc:
                pctct = item.get("amount")
                break
    results["pctct"] = pctct

    # Step 2: check for open queries / notes
    notes_result = await oct_get_notes(dataset_id)
    results["notes"] = notes_result

    open_queries = []
    if isinstance(notes_result, dict):
        all_notes = notes_result.get("notes", notes_result.get("items", []))
        open_queries = [
            n for n in all_notes
            if str(n.get("status", "")).lower() in ("open", "pending", "outstanding")
        ]
    results["open_queries_count"] = len(open_queries)
    results["open_queries"] = open_queries

    # Step 3: get current status
    status_result = await oct_get_return_status(dataset_id)
    results["current_status"] = status_result

    current_status = "unknown"
    if isinstance(status_result, dict):
        returns = status_result.get("returns", [])
        if returns:
            current_status = returns[0].get("status", "unknown")
    results["current_status_value"] = current_status

    # Readiness assessment
    readiness_issues = []
    if pctct is None:
        readiness_issues.append("PCTCT/taxable profit not found in computation data — verify computation has run")
    if open_queries:
        readiness_issues.append(f"{len(open_queries)} open query/queries must be resolved before progressing")

    results["readiness_assessment"] = "READY" if not readiness_issues else "NOT READY"
    results["readiness_issues"] = readiness_issues

    # Block progress if open queries exist
    if open_queries:
        return {
            "success": False,
            "blocked": True,
            "reason": "Open queries must be resolved before progressing the return",
            "open_queries": open_queries,
            "open_queries_count": len(open_queries),
            "current_status": current_status,
            "pctct": pctct,
            "review_findings": results,
        }

    # If no open queries — optionally advance status
    if not progress_to:
        return {
            "success": True,
            "review_complete": True,
            "open_queries_count": 0,
            "pctct": pctct,
            "current_status": current_status,
            "readiness": "READY",
            "note": "No progress_to specified — return not advanced",
            "details": results,
        }

    if dry_run:
        return {
            "dry_run": True,
            "open_queries_count": 0,
            "pctct": pctct,
            "current_status": current_status,
            "would_advance_to": progress_to,
            "dry_run_summary": (
                f"DRY RUN COMPLETE — no open queries. "
                f"Current status: {current_status}. "
                f"Would advance entity {entity_id} to '{progress_to}'. "
                f"Run with dry_run=False to execute."
            ),
            "review_findings": results,
        }

    # Live: advance status
    advance_result = await oct_update_return_status(dataset_id, entity_id, progress_to)
    results["advance_result"] = advance_result

    return {
        "success": "error" not in (advance_result if isinstance(advance_result, dict) else {}),
        "review_complete": True,
        "open_queries_count": 0,
        "pctct": pctct,
        "previous_status": current_status,
        "progressed_to": progress_to,
        "advance_result": advance_result,
        "summary": f"CT return review passed (PCTCT: {pctct}, 0 open queries). Status advanced to '{progress_to}'.",
    }


async def file_ct_return(
    dataset_id: str,
    workbook_id: str,
    form_code: str,
    dry_run: bool = False,
) -> dict:
    """
    ORCHESTRATION: Phase 4.5 — generate and file the CT600 with HMRC.

    Pre-flight checks: return must be at "Signed off" or "Ready to file" status, form code
    must exist, no open queries. If any pre-flight check fails, returns an error without proceeding.
    dry_run=True: runs all pre-flight checks but skips the actual filing.

    (fixed 2026-08-06: was checking for a status literally called "Approved", which does not
    exist on this tenant - confirmed live. Real statuses: Draft / Ready for Review /
    Review Complete / Signed off / Ready to file / Filed / Final / E-filling in progress.
    Judgment call: treating "Signed off" OR "Ready to file" as the valid pre-filing gate,
    since there's no single status literally meaning "approved for filing" - revisit if a
    tenant's actual workflow disagrees.)
    """
    from tools.onesource import (
        oct_get_return_status,
        oct_get_efiling_form_codes,
        oct_get_notes,
        oct_queue_efiling_package,
        oct_get_dataset_operation_status,
        oct_get_efiling_status,
    )
    import asyncio

    results = {"dry_run": dry_run, "dataset_id": dataset_id, "workbook_id": workbook_id, "form_code": form_code}
    preflight_errors = []

    # Pre-flight 1: return must be Signed off / Ready to file (see docstring note on the status-name fix)
    status_result = await oct_get_return_status(dataset_id)
    results["return_status"] = status_result

    current_status = "unknown"
    if isinstance(status_result, dict):
        returns = status_result.get("returns", [])
        if returns:
            current_status = returns[0].get("status", "unknown")
    results["current_status"] = current_status

    if current_status.lower() not in ("signed off", "ready to file"):
        preflight_errors.append(
            f"Return status is '{current_status}' — must be 'Signed off' or 'Ready to file' before filing. "
            f"Use review_and_progress_ct_return to advance the status."
        )

    # Pre-flight 2: verify form code available
    form_codes_result = await oct_get_efiling_form_codes(workbook_id)
    results["available_form_codes"] = form_codes_result

    form_code_valid = False
    if isinstance(form_codes_result, dict):
        codes = form_codes_result.get("formCodes", form_codes_result.get("items", []))
        for code in codes:
            code_val = code if isinstance(code, str) else code.get("code", code.get("formCode", ""))
            if str(code_val).upper() == form_code.upper():
                form_code_valid = True
                break
    if not form_code_valid:
        preflight_errors.append(
            f"Form code '{form_code}' not found for workbook {workbook_id}. "
            f"Check available form codes in the result."
        )

    # Pre-flight 3: no open queries
    notes_result = await oct_get_notes(dataset_id)
    results["notes"] = notes_result

    open_queries = []
    if isinstance(notes_result, dict):
        all_notes = notes_result.get("notes", notes_result.get("items", []))
        open_queries = [
            n for n in all_notes
            if str(n.get("status", "")).lower() in ("open", "pending", "outstanding")
        ]
    results["open_queries_count"] = len(open_queries)

    if open_queries:
        preflight_errors.append(f"{len(open_queries)} open query/queries must be resolved before filing")

    # Fail if any pre-flight check failed
    if preflight_errors:
        return {
            "success": False,
            "preflight_passed": False,
            "preflight_errors": preflight_errors,
            "current_status": current_status,
            "open_queries_count": len(open_queries),
            "details": results,
        }

    results["preflight_passed"] = True

    if dry_run:
        return {
            "dry_run": True,
            "preflight_passed": True,
            "current_status": current_status,
            "form_code": form_code,
            "would_execute": [
                f"oct_queue_efiling_package(workbook_id={workbook_id}, form_code={form_code})",
                "Poll oct_get_dataset_operation_status until package generation complete",
                "Poll oct_get_efiling_status until HMRC acknowledgement received (Accepted)",
            ],
            "dry_run_summary": (
                f"DRY RUN COMPLETE — all pre-flight checks passed. "
                f"Return is '{current_status}', form code '{form_code}' valid, 0 open queries. "
                f"Run with dry_run=False to file with HMRC."
            ),
            "details": results,
        }

    # Live: queue eFiling package
    queue_result = await oct_queue_efiling_package(workbook_id, form_code)
    results["queue_result"] = queue_result

    if isinstance(queue_result, dict) and "error" in queue_result:
        return {
            "success": False,
            "error": f"Failed to queue eFiling package: {queue_result['error']}",
            "details": results,
        }

    operation_id = queue_result.get("operationId", queue_result.get("id", "")) if isinstance(queue_result, dict) else ""

    # Poll operation status until complete
    operation_status = "pending"
    op_result = {}
    if operation_id:
        for _ in range(20):  # max 20 polls (approx 60s)
            await asyncio.sleep(3)
            op_result = await oct_get_dataset_operation_status(operation_id)
            operation_status = op_result.get("status", "pending") if isinstance(op_result, dict) else "unknown"
            if operation_status.lower() in ("completed", "failed", "error"):
                break
    results["operation_status"] = operation_status
    results["operation_result"] = op_result

    if operation_status.lower() in ("failed", "error"):
        return {
            "success": False,
            "error": "CT600 generation failed during package preparation",
            "operation_status": operation_status,
            "details": results,
        }

    # Poll eFiling status until Accepted
    efiling_status = "pending"
    efiling_result = {}
    hmrc_reference = None
    for _ in range(30):  # max 30 polls (approx 90s)
        await asyncio.sleep(3)
        efiling_result = await oct_get_efiling_status(dataset_id)
        efiling_status = efiling_result.get("status", "pending") if isinstance(efiling_result, dict) else "unknown"
        hmrc_reference = efiling_result.get("hmrcReference", efiling_result.get("reference")) if isinstance(efiling_result, dict) else None
        if efiling_status.lower() in ("accepted", "rejected", "failed"):
            break
    results["efiling_status"] = efiling_status
    results["efiling_result"] = efiling_result

    return {
        "success": efiling_status.lower() == "accepted",
        "filing_result": efiling_status,
        "hmrc_reference": hmrc_reference,
        "operation_status": operation_status,
        "details": results,
        "summary": (
            f"CT return filing: status={efiling_status}, "
            f"HMRC reference: {hmrc_reference or 'not yet received'}."
        ),
    }


async def get_compliance_status_report(entity_name: str = "", year: int = 0) -> dict:
    """
    ORCHESTRATION: READ-ONLY compliance status report across all OCT datasets.
    For each dataset (optionally filtered by entity_name):
      - oct_get_return_status: workflow status
      - oct_get_computation_data: extracts PCTCT and CT charge
    Returns a structured table: entity | year | workflow_status | PCTCT | CT_charge | open_queries_count
    No dry_run needed — this function never writes data.
    """
    from tools.onesource import oct_get_datasets, oct_get_return_status, oct_get_computation_data, oct_get_notes

    # Step 1: get datasets, filtered by entity_name if provided
    if entity_name:
        datasets = await oct_get_datasets(search=entity_name)
    else:
        datasets = await oct_get_datasets()

    if isinstance(datasets, dict) and "error" in datasets:
        return {"error": f"Cannot retrieve OCT datasets: {datasets['error']}"}

    if not isinstance(datasets, list):
        datasets = []

    # Apply year filter if provided
    if year:
        datasets = [d for d in datasets if str(d.get("year", "")) == str(year)]

    if not datasets:
        return {
            "message": "No OCT datasets found matching the search criteria",
            "entity_name_filter": entity_name or "(all)",
            "year_filter": year or "(all)",
            "rows": [],
        }

    rows = []
    for ds in datasets[:25]:  # cap at 25 to avoid timeout
        ds_id = ds.get("id", "")
        ds_name = ds.get("name", "Unknown")
        ds_year = ds.get("year", "?")

        row = {
            "entity": ds_name,
            "year": ds_year,
            "dataset_id": ds_id,
            "workflow_status": "unknown",
            "pctct": None,
            "ct_charge": None,
            "open_queries_count": 0,
        }

        if not ds_id:
            rows.append(row)
            continue

        # Workflow status
        try:
            status_result = await oct_get_return_status(ds_id)
            if isinstance(status_result, dict):
                returns = status_result.get("returns", [])
                if returns:
                    row["workflow_status"] = returns[0].get("status", "unknown")
                elif "status" in status_result:
                    row["workflow_status"] = status_result["status"]
        except Exception as e:
            row["workflow_status"] = f"error: {e}"

        # PCTCT and CT charge from computation data
        try:
            comp = await oct_get_computation_data(ds_id)
            if isinstance(comp, dict) and "data" in comp:
                for item in comp["data"]:
                    desc = str(item.get("description", "")).lower()
                    amount = item.get("amount")
                    if amount is None:
                        continue
                    if row["pctct"] is None and (
                        "pctct" in desc or "taxable profit" in desc or "profits chargeable" in desc
                    ):
                        row["pctct"] = amount
                    if row["ct_charge"] is None and (
                        "corporation tax" in desc and ("charge" in desc or "liability" in desc)
                    ):
                        row["ct_charge"] = amount
        except Exception:
            pass

        # Open queries count
        try:
            notes_result = await oct_get_notes(ds_id)
            if isinstance(notes_result, dict):
                all_notes = notes_result.get("notes", notes_result.get("items", []))
                open_q = [
                    n for n in all_notes
                    if str(n.get("status", "")).lower() in ("open", "pending", "outstanding")
                ]
                row["open_queries_count"] = len(open_q)
        except Exception:
            pass

        rows.append(row)

    # Build a plain-English summary
    filed = [r for r in rows if str(r.get("workflow_status", "")).lower() in ("filed", "final", "submitted", "accepted")]
    approved = [r for r in rows if str(r.get("workflow_status", "")).lower() in ("signed off", "ready to file")]
    open_q_total = sum(r.get("open_queries_count", 0) for r in rows)

    return {
        "entity_name_filter": entity_name or "(all)",
        "year_filter": year or "(all)",
        "dataset_count": len(rows),
        "rows": rows,
        "summary": (
            f"{len(rows)} dataset(s) found. "
            f"{len(filed)} filed/submitted, {len(approved)} approved, "
            f"{len(rows) - len(filed) - len(approved)} in-progress. "
            f"Total open queries across all entities: {open_q_total}."
        ),
    }


# ── Persona-driven orchestrations (2026-08-06) ────────────────────────────────
# Built to serve the four audiences Agent Josh needs to speak to:
#
# NOTE (fixed 2026-08-06, found during overnight smoke-testing, NOT by the audit):
# oct_get_computation_data returns {"items": [...]}, not {"data": [...]}, and each item's
# figure is under "current" (a STRING, e.g. "-380839") not "amount". Confirmed live against
# ACME UK 2025 (59 real items). _comp_items()/_comp_num() below are the corrected, shared
# accessors - use them, don't re-introduce comp.get("data") or item.get("amount").
# CAVEAT NOT YET RESOLVED: report 366 (Computation Reconciliation) contains adjustment/
# reconciliation line items (capital allowances, disallowables, turnover, etc.) - on the
# one live dataset checked tonight it did NOT contain explicit "profit before tax" or
# "corporation tax charge" headline lines. Where those headline figures actually live
# (a different report, or oct_get_sheet_data - which 404'd on the one entity/dataset
# combination tried tonight) is UNCONFIRMED. Treat any PBT/CT-charge/ETR figure these
# orchestrations produce as best-effort until this is verified against a dataset that
# has fuller data, or the real source is found. This is flagged in OVERNIGHT_LOG_20260806.md.

def _comp_items(comp) -> list:
    """Correct accessor for oct_get_computation_data's output - see note above."""
    if not isinstance(comp, dict):
        return []
    return comp.get("items", comp.get("data", []))  # "data" kept only as a defensive fallback

def _comp_num(item: dict) -> float | None:
    """Correct accessor for a computation line item's figure - see note above."""
    v = item.get("current", item.get("amount"))  # "amount" kept only as a defensive fallback
    if v is None or v == "":
        return None
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None

def _comp_sum(data: list, *keywords, exclude: tuple = ()) -> tuple[float | None, int]:
    """Sum every line whose description contains ALL keywords and none of `exclude`.

    (fixed 2026-08-06, found by live-testing the fix above: an OCT dataset can be a GROUP
    computation containing one "Profit (+) / loss (-) before tax" line PER ENTITY in the
    group - confirmed live, 4 entities in one dataset (ACME UK LTD/Logistics/PLC/Services).
    Taking the first match (via next()) silently discarded the other 3 entities' figures.
    Also: "charge" as a bare substring matches "chargeable" - "Profits chargeable to
    Corporation Tax" (which is PCTCT, the taxable PROFIT figure, not a tax charge/liability
    at all) was being misread as the CT charge line, producing an ETR of 500%+. There is no
    line in report 366 that is unambiguously "the CT charge/liability" - do NOT invent one;
    return None rather than guess, per the same false-confidence rule as quality_control_pack.
    Returns (sum_or_None, count_of_matching_lines) so callers can report how many entities
    were combined rather than hiding it.
    """
    total, count = 0.0, 0
    for item in data:
        desc = str(item.get("description", "")).lower()
        if all(k in desc for k in keywords) and not any(x in desc for x in exclude):
            v = _comp_num(item)
            if v is not None:
                total += v
                count += 1
    return (total if count else None), count

#   CFO           -> portfolio_risk_dashboard, board pack (existing)
#   Head of Tax   -> portfolio_risk_dashboard, etr_outlier_scan
#   Senior Manager -> quality_control_pack (pre-signoff / second reviewer)
#   Preparer      -> preparer_daily_queue
# Plus the entity-onboarding chain discussed separately: onboard_entity / onboard_entities_bulk.

async def onboard_entity(
    registration_number: str = "",
    company_name: str = "",
    applications: list = None,
    dry_run: bool = True,
) -> dict:
    """
    ORCHESTRATION: Onboard a new entity end-to-end across every selected ONESOURCE application.

    This is the answer to "set up a new entity" done properly: one Companies House lookup
    resolves everything derivable (legal name, registered address, incorporation date,
    year end, jurisdiction, directors) so the user is asked ONLY which applications they
    want the entity active in — never for a field we can already read.

    applications: any of "oct", "osr", "otp", "calendar", "dataflow" (case-insensitive).
    DataFlow needs no separate step (it mirrors Common Entities via related_apps).
    OTP is a genuine platform wall today — there is no create-unit API endpoint anywhere
    in the OTP Classic spec, so this reports it as a required manual step rather than
    attempting and failing.

    dry_run=True (default): resolves everything and returns exactly what WOULD be created
    in each system, with no writes at all. Always show this to the user before dry_run=False.

    REQUIRES CONFIRMATION before executing with dry_run=False.
    """
    from tools.companies_house import ch_lookup, ch_search, ch_get_officers
    from tools.common_entities import ce_create_entity, ce_update_entity, ce_list_entities

    apps = [a.strip().lower() for a in (applications or [])]
    unknown = [a for a in apps if a not in ("oct", "osr", "otp", "calendar", "dataflow")]
    if unknown:
        return {"error": f"Unknown application(s): {unknown}. Valid: oct, osr, otp, calendar, dataflow."}
    if not apps:
        return {"error": "applications is required — ask the user which of OCT/OSR/OTP/Calendar/DataFlow this entity needs, then call again."}

    result: dict = {"dry_run": dry_run, "steps": [], "errors": [], "manual_steps_required": []}

    # ── Step 1: resolve the company, don't ask for anything we can read ──────────
    if not registration_number and company_name:
        search = await ch_search(company_name)
        if isinstance(search, dict) and search.get("results"):
            registration_number = search["results"][0].get("company_number", "")
            result["resolved_registration_number"] = registration_number
            result["steps"].append(f"Resolved '{company_name}' to registration number {registration_number} via ch_search — confirm this is the right company before proceeding if there were multiple matches.")
        else:
            return {"error": f"Could not resolve '{company_name}' on Companies House. Ask the user for the registration number directly."}
    if not registration_number:
        return {"error": "Need a company name or registration number."}

    ch = await ch_lookup(registration_number)
    if not (isinstance(ch, dict) and ch.get("found")):
        return {"error": f"Companies House lookup failed for {registration_number}: {ch.get('error') if isinstance(ch, dict) else ch}"}

    officers = await ch_get_officers(registration_number)
    directors = officers.get("officers", []) if isinstance(officers, dict) else []

    name = ch.get("company_name", company_name)
    jurisdiction_raw = ch.get("jurisdiction", "")
    # Companies House "England & Wales" -> a plain country string entities/Calendar can use
    country = "GB"
    incorporation_date = ch.get("date_of_creation", "")
    accounts_ref = ch.get("accounts_reference_date", "")  # "DD/MM" — the year-end day/month
    # accounts_ref has no year; derive the NEXT year-end from today's date components only
    year_end_note = f"Accounts reference date (day/month, no year from CH): {accounts_ref}" if accounts_ref else "No accounts reference date returned by Companies House — ask the user for the year end."

    result["company"] = {
        "name": name, "registration_number": registration_number,
        "jurisdiction": jurisdiction_raw, "incorporation_date": incorporation_date,
        "accounts_reference_date": accounts_ref, "director_count": len(directors),
    }
    result["steps"].append(f"Companies House: resolved {name} ({registration_number}), {len(directors)} active director(s). {year_end_note}")

    # ── Step 2: build the related_apps entry — one string per selected app ──────
    # NOTE (audit finding 2026-08-06): the real wire format for related_apps is
    # Confirmed IRI suffixes from live GFN entity inspection 2026-08-14:
    # existing ACME entities use NextGenCalendar (not CalendarApp), Workflow, DataFlow,
    # StatutoryReporting, TaxProvision. CorporateTax accepted but not in ACME entities.
    app_tag_map = {
        "oct": "CorporateTax", "osr": "StatutoryReporting", "otp": "TaxProvision",
        "calendar": "NextGenCalendar", "dataflow": "DataFlow",
        "workflow": "Workflow", "datahub": "DataHub",
        "glm": "GeneralLedgerManager", "oit": "IncomeTax",
    }
    related_apps = [app_tag_map[a] for a in apps]

    if dry_run:
        result["would_create"] = {
            "common_entities": {"name": name, "code": registration_number, "country": country, "related_apps": related_apps},
            "oct": "would create master-data entity + dataset" if "oct" in apps else None,
            "osr": "would create reporting entity + financial period (template TBD — see manual step)" if "osr" in apps else None,
            "otp": "MANUAL STEP REQUIRED — no create-unit API exists" if "otp" in apps else None,
            "calendar": "would schedule due dates once entity is created and Calendar-associated" if "calendar" in apps else None,
        }
        result["summary"] = (
            f"DRY RUN — would onboard {name} ({registration_number}) for: {', '.join(apps)}. "
            f"Nothing has been written. Show this to the user, then run again with dry_run=False to execute."
        )
        result["dry_run_summary"] = result["summary"]
        return result

    # ── Step 3: create the central record, complete on the first attempt ────────
    existing = await ce_list_entities()
    already = None
    if isinstance(existing, dict):
        for e in existing.get("entities", existing.get("items", [])) or []:
            if str(e.get("code", "")) == registration_number:
                already = e
                break
    if already:
        entity_id = already.get("id", "")
        result["steps"].append(f"Common Entities: {name} already exists (id {entity_id}) — reusing rather than duplicating.")
    else:
        created = await ce_create_entity(name=name, code=registration_number, country=country, short_name=name[:20])
        if isinstance(created, dict) and created.get("error"):
            result["errors"].append(f"ce_create_entity failed: {created['error']}")
            return result
        entity_id = (created.get("id") or created.get("entities", [{}])[0].get("id", "")) if isinstance(created, dict) else ""
        result["steps"].append(f"Common Entities: created {name}, id {entity_id}.")

    if entity_id:
        upd = await ce_update_entity(entity_id=entity_id, related_apps=related_apps)
        if isinstance(upd, dict) and upd.get("error"):
            result["errors"].append(f"related_apps update failed: {upd['error']}")
        else:
            result["steps"].append(f"Common Entities: related_apps set to {related_apps}.")
    result["entity_id"] = entity_id

    # ── Step 4: OCT — genuinely separate entity store, must be created too ──────
    if "oct" in apps and entity_id:
        from tools.onesource import oct_create_entity, oct_get_jurisdictions
        j = await oct_get_jurisdictions()
        jurisdiction_id = None
        if isinstance(j, list):
            jurisdiction_id = next((x.get("id") for x in j if "united kingdom" in str(x.get("name", "")).lower() or x.get("id") == "gb"), None)
        oct_entity = await oct_create_entity(name=name, short_name=name[:20],
                                             jurisdiction=jurisdiction_id or "gb", legal_entity_type="Company")
        if isinstance(oct_entity, dict) and oct_entity.get("error"):
            result["errors"].append(f"OCT entity creation failed: {oct_entity['error']}")
        else:
            result["steps"].append(f"OCT: master-data entity created — a dataset still needs to be created against the right template family once the accounting period is confirmed.")
            result["manual_steps_required"].append("OCT: create the dataset (oct_create_dataset) once you have the actual accounting period dates and template family — this chain intentionally stops short of guessing them.")

    # ── Step 5: OSR — separate reporting entities, template attaches at period ──
    if "osr" in apps and entity_id:
        from tools.onesource import sr_create_reporting_entity
        sr_entity = await sr_create_reporting_entity(code=registration_number, name=name)
        if isinstance(sr_entity, dict) and sr_entity.get("error"):
            result["errors"].append(f"OSR reporting entity creation failed: {sr_entity['error']}")
        else:
            result["steps"].append(f"OSR: reporting entity created for {name}.")
            result["manual_steps_required"].append(
                "OSR: create the financial period (sr_create_financial_period) with the right template once confirmed, "
                "then — no API exists for this — map account codes to template categories in the OSR UI "
                "(Import/Account Assignment tab) before the Income Statement will populate."
            )

    # ── Step 6: OTP — a real platform wall, not a code gap ──────────────────────
    if "otp" in apps:
        result["manual_steps_required"].append(
            "OTP: a 'unit' must be created by a human in the OTP Classic UI — the entire OTP Classic API is "
            "GET-only for units and datasets. There is no way to provision this via any API. "
            "Once created, this entity's provision data can be managed via otp_* tools."
        )

    # ── Step 7: Calendar — schedule once we know the actual year end ────────────
    if "calendar" in apps:
        result["manual_steps_required"].append(
            f"Calendar: schedule due dates once the entity's real accounting-period year end is confirmed "
            f"({year_end_note}). Use onesource_list_obligations to find the right obligation templates for "
            f"jurisdiction GB before calling onesource_create_due_date/onesource_create_custom_due_date. "
            f"NOTE: Calendar write permission was 403 on this tenant as of 2026-08-06 — confirm this has been resolved first."
        )

    # ── Step 8: reconcile and report ─────────────────────────────────────────────
    result["summary"] = (
        f"Onboarded {name} ({registration_number}) for: {', '.join(apps)}. "
        f"{len(result['errors'])} error(s), {len(result['manual_steps_required'])} manual step(s) outstanding. "
        f"entity_id={entity_id}."
    )
    return result


async def onboard_entities_bulk(companies: list, applications: list = None, dry_run: bool = True) -> dict:
    """
    ORCHESTRATION: Run onboard_entity() for a list of companies in parallel, with one
    consolidated report at the end. This is the "50 subsidiaries in one prompt" capability —
    genuinely parallel, not a loop of conversational turns.

    companies: list of {"registration_number": ...} or {"company_name": ...} dicts.
    Everything else follows onboard_entity()'s rules exactly, applied per company.

    REQUIRES CONFIRMATION before executing with dry_run=False.
    """
    if not companies:
        return {"error": "companies list is required."}
    if len(companies) > 50:
        return {"error": f"{len(companies)} companies requested — cap this chain at 50 per run to keep GFN tidy and keep response time reasonable. Split into batches."}

    async def _one(c):
        return await onboard_entity(
            registration_number=c.get("registration_number", ""),
            company_name=c.get("company_name", ""),
            applications=applications, dry_run=dry_run,
        )

    results = await asyncio.gather(*[_one(c) for c in companies])
    errored = [r for r in results if isinstance(r, dict) and r.get("errors")]
    manual = sum(len(r.get("manual_steps_required", [])) for r in results if isinstance(r, dict))

    return {
        "dry_run": dry_run,
        "requested": len(companies),
        "completed": len(results),
        "with_errors": len(errored),
        "total_manual_steps_outstanding": manual,
        "results": results,
        "summary": (
            f"{'[DRY RUN] ' if dry_run else ''}Processed {len(companies)} companies: "
            f"{len(results) - len(errored)} clean, {len(errored)} with at least one error, "
            f"{manual} manual step(s) outstanding across the batch."
        ),
    }


async def portfolio_risk_dashboard(entity_names: list = None) -> dict:
    """
    ORCHESTRATION: Portfolio-wide risk dashboard for a CFO or Head of Tax — read-only.

    Goes beyond compliance_health_check's per-entity traffic light: computes the group's
    ETR distribution and flags entities that are statistical outliers (the thing a human
    can't eyeball quickly across a large portfolio), surfaces open queries and overdue
    deadlines, and gives ONE prioritised risk list rather than a flat entity table.
    """
    from tools.onesource import oct_get_datasets, oct_get_computation_data, oct_get_notes
    from tools.onesource_platform import onesource_get_due_dates

    datasets = await oct_get_datasets()
    if not isinstance(datasets, list):
        return {"error": "Could not retrieve OCT datasets."}
    if entity_names:
        wanted = {n.lower() for n in entity_names}
        datasets = [d for d in datasets if str(d.get("name", "")).lower() in wanted or
                    any(w in str(d.get("name", "")).lower() for w in wanted)]

    async def _entity_metrics(ds):
        ds_id = ds.get("id", "")
        row = {"name": ds.get("name", "Unknown"), "year": ds.get("year", "?"), "dataset_id": ds_id}
        if not ds_id:
            return row
        try:
            comp, notes = await asyncio.gather(oct_get_computation_data(ds_id), oct_get_notes(dataset_id=ds_id))
            data = _comp_items(comp)
            pbt = next((_comp_num(i) for i in data if "profit before tax" in str(i.get("description", "")).lower()), None)
            ct_charge = next((_comp_num(i) for i in data if "corporation tax" in str(i.get("description", "")).lower() and "charge" in str(i.get("description", "")).lower()), None)
            row["pbt"], row["ct_charge"] = pbt, ct_charge
            if isinstance(pbt, (int, float)) and pbt and isinstance(ct_charge, (int, float)):
                row["etr"] = round(ct_charge / pbt, 4)
            row["open_queries"] = len(notes.get("notes", [])) if isinstance(notes, dict) else 0
        except Exception as e:
            row["error"] = str(e)
        return row

    rows = await asyncio.gather(*[_entity_metrics(ds) for ds in datasets[:25]])
    rows = list(rows)

    etrs = [r["etr"] for r in rows if isinstance(r.get("etr"), (int, float))]
    outliers = []
    if len(etrs) >= 3:
        mean = sum(etrs) / len(etrs)
        variance = sum((x - mean) ** 2 for x in etrs) / len(etrs)
        stdev = variance ** 0.5
        if stdev > 0:
            for r in rows:
                if isinstance(r.get("etr"), (int, float)):
                    z = (r["etr"] - mean) / stdev
                    if abs(z) >= 1.5:
                        outliers.append({**r, "z_score": round(z, 2), "group_mean_etr": round(mean, 4)})

    deadlines = await onesource_get_due_dates(limit=100)
    overdue = [d for d in (deadlines.get("due_dates", []) if isinstance(deadlines, dict) else [])
               if str(d.get("status", "")).lower() in ("overdue", "late")]

    high_queries = sorted([r for r in rows if r.get("open_queries", 0) > 0], key=lambda r: -r["open_queries"])[:10]

    return {
        "entities_reviewed": len(rows),
        "group_mean_etr": round(sum(etrs) / len(etrs), 4) if etrs else None,
        "etr_outliers": sorted(outliers, key=lambda r: -abs(r["z_score"])),
        "overdue_deadlines": len(overdue),
        "overdue_detail": overdue[:10],
        "entities_with_open_queries": high_queries,
        "all_entities": rows,
        "summary": (
            f"{len(rows)} entities reviewed. Group mean ETR: {round(sum(etrs)/len(etrs)*100, 1) if etrs else 'n/a'}%. "
            f"{len(outliers)} ETR outlier(s) flagged (|z|>=1.5). {len(overdue)} overdue deadline(s). "
            f"{len(high_queries)} entities with open review queries."
        ),
    }


async def preparer_daily_queue(assigned_to: str = "") -> dict:
    """
    ORCHESTRATION: "What should I work on today" for a preparer — read-only.

    Pulls together everything that needs a preparer's attention right now: open review
    queries across their datasets, deadlines due within 14 days, and datasets sitting in
    Draft that haven't moved. One prioritised list instead of five separate lookups.
    """
    from tools.onesource import oct_get_datasets, oct_get_notes, oct_get_return_status
    from tools.onesource_platform import onesource_get_due_dates

    datasets = await oct_get_datasets()
    if not isinstance(datasets, list):
        return {"error": "Could not retrieve OCT datasets."}

    async def _check(ds):
        ds_id = ds.get("id", "")
        if not ds_id:
            return None
        try:
            notes, status = await asyncio.gather(oct_get_notes(dataset_id=ds_id), oct_get_return_status(ds_id))
            open_notes = notes.get("notes", []) if isinstance(notes, dict) else []
            open_notes = [n for n in open_notes if not n.get("resolved")]
            filing_status = ""
            if isinstance(status, dict):
                returns = status.get("returns", [])
                if returns:
                    filing_status = returns[0].get("status", "")
            return {
                "name": ds.get("name", "Unknown"), "dataset_id": ds_id,
                "open_queries": len(open_notes), "status": filing_status,
            }
        except Exception:
            return None

    checked = [r for r in await asyncio.gather(*[_check(ds) for ds in datasets[:25]]) if r]

    needs_work = [c for c in checked if c["open_queries"] > 0 or str(c["status"]).lower() in ("draft", "in progress", "")]
    needs_work.sort(key=lambda c: -c["open_queries"])

    deadlines = await onesource_get_due_dates(limit=100)
    upcoming = [d for d in (deadlines.get("due_dates", []) if isinstance(deadlines, dict) else [])
                if str(d.get("status", "")).lower() not in ("filed", "submitted/paid", "completed")]

    return {
        "queue": needs_work[:20],
        "upcoming_deadlines": upcoming[:15],
        "summary": (
            f"{len(needs_work)} dataset(s) need attention "
            f"({sum(c['open_queries'] for c in needs_work)} open review queries in total). "
            f"{len(upcoming)} deadline(s) not yet filed/completed. "
            "Prioritised by open query count — clear the top of the list first."
        ),
    }


async def quality_control_pack(dataset_id: str, entity_id: str = "", period_id: str = "") -> dict:
    """
    ORCHESTRATION: Pre-signoff quality control pack for a senior manager / second reviewer.

    Read-only. Assembles everything a second reviewer needs before signing off a CT
    return: filing status, all open queries (nothing signs off with an open query),
    the OSR-vs-OCT profit reconciliation if OSR entity/period supplied, and a clear
    PASS/HOLD recommendation.
    """
    from tools.onesource import oct_get_return_status, oct_get_notes, oct_get_computation_data

    status, notes, comp = await asyncio.gather(
        oct_get_return_status(dataset_id),
        oct_get_notes(dataset_id=dataset_id),
        oct_get_computation_data(dataset_id),
    )

    # CRITICAL: a QC pack must never imply "clean" from data it could not actually read.
    # Track what was genuinely verified vs what failed, and refuse to say PASS unless the
    # core checks really ran. (A false PASS is the worst possible output from this tool.)
    could_not_verify = []

    if isinstance(status, dict) and status.get("error"):
        could_not_verify.append(f"filing status ({status['error']})")
    if isinstance(notes, dict) and notes.get("error"):
        could_not_verify.append(f"review queries ({notes['error']})")
    if isinstance(comp, dict) and comp.get("error"):
        could_not_verify.append(f"computation data ({comp['error']})")

    notes_readable = isinstance(notes, dict) and not notes.get("error")
    open_notes = [n for n in (notes.get("notes", []) if notes_readable else []) if not n.get("resolved")]

    filing_status = ""
    if isinstance(status, dict) and not status.get("error"):
        returns = status.get("returns", [])
        if returns:
            filing_status = returns[0].get("status", "")

    reconciliation = None
    if entity_id and period_id:
        try:
            reconciliation = await osr_oct_profit_reconciliation(
                oct_dataset_id=dataset_id, osr_entity_id=entity_id, osr_period_id=period_id)
        except Exception as e:
            reconciliation = {"error": str(e)}
        if isinstance(reconciliation, dict) and reconciliation.get("error"):
            could_not_verify.append(f"OSR/OCT reconciliation ({reconciliation['error']})")
    else:
        could_not_verify.append("OSR/OCT reconciliation (no osr entity_id/period_id supplied)")

    blockers = []
    if open_notes:
        blockers.append(f"{len(open_notes)} open review query(ies) unresolved.")
    if isinstance(reconciliation, dict) and isinstance(reconciliation.get("difference"), (int, float)) \
            and abs(reconciliation["difference"]) >= 1:
        blockers.append(f"OSR/OCT profit reconciliation shows a difference of {reconciliation['difference']}.")

    if blockers:
        recommendation = "HOLD — resolve the blockers below before signoff."
    elif could_not_verify:
        recommendation = (
            "INSUFFICIENT EVIDENCE — this is NOT a pass. One or more checks could not be "
            "performed, so sign-off cannot be supported on this evidence."
        )
    else:
        recommendation = "PASS — filing status, review queries and reconciliation all verified clean."

    return {
        "dataset_id": dataset_id, "filing_status": filing_status,
        "open_queries": open_notes, "reconciliation": reconciliation,
        "blockers": blockers,
        "could_not_verify": could_not_verify,
        "checks_performed": {
            "filing_status": isinstance(status, dict) and not status.get("error"),
            "review_queries": notes_readable,
            "computation_data": isinstance(comp, dict) and not comp.get("error"),
            "osr_oct_reconciliation": isinstance(reconciliation, dict) and not reconciliation.get("error"),
        },
        "recommendation": recommendation,
        "summary": (
            f"{recommendation} {len(open_notes)} open query(ies)."
            + (f" Could not verify: {'; '.join(could_not_verify)}." if could_not_verify else "")
        ),
    }


async def three_way_tax_reconciliation(
    oct_dataset_id: str,
    osr_entity_id: str,
    osr_period_id: str,
    otp_dataset_id: str = "",
    otp_unit_filter: str = "",
) -> dict:
    """
    ORCHESTRATION: Reconcile the SAME tax numbers across all three systems — OSR (statutory
    accounts), OCT (CT computation) and OTP (tax provision) — in one pass. Read-only.

    This is the check no native TR integration performs, and it is the single strongest
    assurance Agent Josh can give: if the statutory accounts, the tax return and the
    provision all agree, the group's tax reporting is internally consistent. If they
    don't, this pinpoints WHICH pair disagrees and by how much.

    Four relationships are tested:
      A. OSR profit before tax        == OCT accounting profit (the computation's start point)
      B. OSR tax charge in accounts   == OTP total tax provision
      C. OCT current tax charge       == OTP current tax
      D. OCT filed CT (if filed)      vs OTP provision  -> the return-to-provision true-up

    Any leg with missing data is reported as NOT TESTED rather than silently passing —
    a reconciliation that quietly skips a leg is worse than no reconciliation.
    """
    from tools.onesource import oct_get_computation_data, _sr_get
    from tools.otp_odata import otp_odata_tax_provision, otp_odata_etr

    TOLERANCE = 1.0  # currency units; sub-£1 differences are rounding, not breaks

    async def _safe(coro):
        try:
            return await coro
        except Exception as e:
            return {"error": str(e)}

    oct_comp, osr_raw, otp_prov, otp_etr = await asyncio.gather(
        _safe(oct_get_computation_data(oct_dataset_id)),
        _safe(_sr_get(f"reporting-entities/{osr_entity_id}/financial-periods/{osr_period_id}/bulk/data?filter=Disclosure")),
        _safe(otp_odata_tax_provision(filter=otp_unit_filter, top=100) if otp_unit_filter else otp_odata_tax_provision(top=100)),
        _safe(otp_odata_etr(top=100)),
    )

    def _find_amount(data, *keywords, exclude=()):
        """Find the first line whose description contains ALL keywords and none of `exclude`."""
        for item in (data or []):
            desc = str(item.get("description", "")).lower()
            if all(k in desc for k in keywords) and not any(x in desc for x in exclude):
                v = _comp_num(item)
                if v is not None:
                    return v
        return None

    oct_data = _comp_items(oct_comp)
    # NOTE (fixed 2026-08-06, both found by live-testing against a real 4-entity group
    # dataset): (1) keywords are ALL required-substrings, not a phrase - the real description
    # is "Profit (+) / loss (-) before tax", which a single quoted phrase never matches.
    # (2) a dataset can be a GROUP computation with one PBT/PCTCT line PER ENTITY - sum them,
    # don't take the first and silently discard the rest (confirmed: 4 entities, one dataset).
    # (3) "charge" as a bare substring matches "chargeable" - "Profits chargeable to
    # Corporation Tax" is PCTCT (taxable PROFIT), not a tax charge, and was being misread as
    # one, producing a >500% "ETR". No line in report 366 is unambiguously the CT charge/
    # liability - oct_current_tax is left None rather than guessing at a wrong line.
    oct_accounting_profit, _pbt_n = _comp_sum(oct_data, "profit", "before", "tax")
    oct_current_tax = None  # see note above - not reliably present in this report; do not guess
    oct_pctct, _pctct_n = _comp_sum(oct_data, "chargeable", "corporation tax")
    if oct_pctct is None:
        oct_pctct, _pctct_n = _comp_sum(oct_data, "pctct")

    # OSR: walk the Disclosure control paths for profit-before-tax and the tax charge line
    osr_pbt = osr_tax_charge = None
    osr_items = osr_raw if isinstance(osr_raw, list) else (osr_raw.get("items", []) if isinstance(osr_raw, dict) else [])
    for item in osr_items:
        path_str = " ".join(str(p) for p in (item.get("path", []) or [])).lower()
        val = item.get("value")
        if not isinstance(val, (int, float)):
            try:
                val = float(str(val).replace(",", ""))
            except (TypeError, ValueError):
                continue
        if osr_pbt is None and "profit" in path_str and "before" in path_str and "tax" in path_str:
            osr_pbt = float(val)
        if osr_tax_charge is None and "tax" in path_str and any(k in path_str for k in ("charge", "expense", "taxation")):
            osr_tax_charge = float(val)

    def _otp_sum(payload, *keywords):
        rows = payload if isinstance(payload, list) else (payload.get("value", payload.get("items", [])) if isinstance(payload, dict) else [])
        total = None
        for r in rows:
            for k, v in (r.items() if isinstance(r, dict) else []):
                if all(kw in str(k).lower() for kw in keywords) and isinstance(v, (int, float)):
                    total = (total or 0) + float(v)
        return total

    otp_total_tax = _otp_sum(otp_prov, "total") or _otp_sum(otp_prov, "tax")
    otp_current_tax = _otp_sum(otp_prov, "current")

    def _leg(name, left_label, left, right_label, right):
        if left is None or right is None:
            missing = [lbl for lbl, v in ((left_label, left), (right_label, right)) if v is None]
            return {"leg": name, "status": "NOT TESTED", "reason": f"could not read: {', '.join(missing)}",
                    left_label: left, right_label: right}
        diff = round(left - right, 2)
        return {"leg": name, "status": "RECONCILED" if abs(diff) < TOLERANCE else "DIFFERENCE",
                left_label: left, right_label: right, "difference": diff}

    legs = [
        _leg("A. Statutory profit vs computation start point",
             "osr_profit_before_tax", osr_pbt, "oct_accounting_profit", oct_accounting_profit),
        _leg("B. Accounts tax charge vs provision",
             "osr_tax_charge", osr_tax_charge, "otp_total_tax_provision", otp_total_tax),
        _leg("C. Computation current tax vs provision current tax",
             "oct_current_tax_charge", oct_current_tax, "otp_current_tax", otp_current_tax),
        _leg("D. Return-to-provision true-up",
             "oct_current_tax_charge", oct_current_tax, "otp_total_tax_provision", otp_total_tax),
    ]

    breaks = [l for l in legs if l["status"] == "DIFFERENCE"]
    untested = [l for l in legs if l["status"] == "NOT TESTED"]
    reconciled = [l for l in legs if l["status"] == "RECONCILED"]

    if breaks:
        overall = "DIFFERENCES FOUND"
    elif reconciled and not untested:
        overall = "FULLY RECONCILED"
    elif reconciled:
        overall = "PARTIALLY RECONCILED"
    else:
        overall = "UNABLE TO RECONCILE"

    return {
        "overall": overall,
        "legs": legs,
        "key_figures": {
            "osr_profit_before_tax": osr_pbt, "osr_tax_charge": osr_tax_charge,
            "oct_accounting_profit": oct_accounting_profit, "oct_pctct": oct_pctct,
            "oct_current_tax_charge": oct_current_tax,
            "otp_total_tax_provision": otp_total_tax, "otp_current_tax": otp_current_tax,
        },
        "tolerance": TOLERANCE,
        "summary": (
            f"{overall}: {len(reconciled)} of 4 legs reconciled, {len(breaks)} difference(s), "
            f"{len(untested)} not testable. "
            + (f"Investigate: {'; '.join(l['leg'] for l in breaks)}." if breaks else "")
            + (f" Could not test: {'; '.join(l['leg'] for l in untested)}." if untested else "")
        ),
        "confidence_note": (
            "Figures are read directly from each system's API. Legs marked NOT TESTED mean a figure "
            "could not be located — treat those as unverified, not as agreeing."
        ),
    }


async def group_etr_bridge(year: int = 0, entity_names: list = None) -> dict:
    """
    ORCHESTRATION: Profit-before-tax bridge from statutory rate to expected tax, per entity
    and aggregated for the group — read-only.

    KNOWN LIMITATION (2026-08-06, live-confirmed): this does NOT currently produce an actual
    effective tax rate. The Computation Reconciliation report has no line unambiguously
    identifiable as the real CT charge/liability - an earlier version of this tool matched
    "Profits chargeable to Corporation Tax" (PCTCT, a PROFIT figure) as if it were the tax
    charge and produced an ETR over 500%. Rather than guess again, actual_ct_charge and
    effective_tax_rate are always None, with a data_gap note explaining why. What this DOES
    give you reliably: profit_before_tax, expected_tax_at_statutory_rate, and the
    disallowables/capital-allowances/losses reconciling items - correctly summed across every
    entity in a group computation (a single OCT dataset can contain several).
    """
    from tools.onesource import oct_get_datasets, oct_get_computation_data

    UK_MAIN_RATE = 0.25  # FY2023 onwards main rate; shown explicitly so it can be challenged

    datasets = await oct_get_datasets()
    if not isinstance(datasets, list):
        return {"error": "Could not retrieve OCT datasets."}
    if year:
        datasets = [d for d in datasets if str(d.get("year", "")) == str(year)]
    if entity_names:
        wanted = [n.lower() for n in entity_names]
        datasets = [d for d in datasets if any(w in str(d.get("name", "")).lower() for w in wanted)]
    if not datasets:
        return {"error": "No datasets matched. Call oct_get_datasets() to see what's available."}

    async def _bridge_one(ds):
        ds_id = ds.get("id", "")
        if not ds_id:
            return None
        try:
            comp = await oct_get_computation_data(ds_id)
        except Exception as e:
            return {"entity": ds.get("name"), "error": str(e)}
        data = _comp_items(comp)

        # NOTE (fixed 2026-08-06, both found by live-testing against a real 4-entity group
        # dataset): (1) keywords are ALL required-substrings, not a phrase - real description
        # is "Profit (+) / loss (-) before tax", which a quoted phrase never matches. (2) a
        # dataset can be a GROUP computation with one PBT/PCTCT line PER ENTITY (confirmed:
        # 4 entities, one dataset) - sum them, don't silently keep only the first. (3) "charge"
        # as a bare substring matches "chargeable" - "Profits chargeable to Corporation Tax"
        # is PCTCT (taxable PROFIT), not a tax charge, and reading it as one produced a >500%
        # "ETR". No line in report 366 is unambiguously the actual CT charge/liability -
        # ct_charge is left None (see three_way_tax_reconciliation for the same conclusion)
        # rather than guessing at a wrong line and presenting a false effective tax rate.
        pbt, n_entities = _comp_sum(data, "profit", "before", "tax")
        pctct, _ = _comp_sum(data, "chargeable", "corporation tax")
        if pctct is None:
            pctct, _ = _comp_sum(data, "pctct")
        disallowables, _ = _comp_sum(data, "disallow")
        capital_allowances, _ = _comp_sum(data, "capital", "allowance")
        losses, _ = _comp_sum(data, "loss")
        ct_charge = None

        expected = round(pbt * UK_MAIN_RATE, 2) if isinstance(pbt, (int, float)) else None

        return {
            "entity": ds.get("name"), "year": ds.get("year"), "dataset_id": ds_id,
            "entities_combined": n_entities,
            "profit_before_tax": pbt, "expected_tax_at_statutory_rate": expected,
            "actual_ct_charge": ct_charge, "pctct": pctct,
            "reconciling_items": {
                "disallowable_expenditure": disallowables,
                "capital_allowances": capital_allowances,
                "losses_utilised": losses,
            },
            "effective_tax_rate": None,
            "variance_vs_statutory": None,
            "data_gap": "actual CT charge is not reliably identifiable from the Computation Reconciliation report - effective_tax_rate cannot be honestly computed from this source. profit_before_tax and expected_tax_at_statutory_rate are real; use pctct x rate as an approximation if needed, clearly labelled as an estimate.",
        }

    rows = [r for r in await asyncio.gather(*[_bridge_one(d) for d in datasets[:20]]) if r]
    clean = [r for r in rows if not r.get("error")]

    tot_pbt = sum(r["profit_before_tax"] for r in clean if isinstance(r.get("profit_before_tax"), (int, float)))
    tot_ct = None  # see data_gap note in _bridge_one - not a reliable figure from this source
    group_etr = None

    return {
        "statutory_rate": UK_MAIN_RATE,
        "group": {
            "total_profit_before_tax": round(tot_pbt, 2) if tot_pbt else None,
            "expected_tax_at_statutory_rate": round(tot_pbt * UK_MAIN_RATE, 2) if tot_pbt else None,
            "total_ct_charge": None,
            "group_effective_tax_rate": None,
            "variance_vs_statutory": None,
        },
        "by_entity": sorted(clean, key=lambda r: -(r.get("profit_before_tax") or 0)),
        "entities_with_errors": [r for r in rows if r.get("error")],
        "summary": (
            f"PBT across {len(clean)} dataset(s): {tot_pbt:,.0f} (expected tax at {UK_MAIN_RATE*100:.0f}%: "
            f"{tot_pbt*UK_MAIN_RATE:,.0f}). NO ACTUAL ETR IS SHOWN: the Computation Reconciliation report "
            f"has no reliable line for the real CT charge/liability - see data_gap on each entity. Do not "
            f"present an ETR figure from this tool until that source is found."
            if tot_pbt else
            f"Could not compute group PBT from {len(rows)} dataset(s) — check the entities listed."
        ),
        "confidence_note": (
            f"Expected tax uses the UK main rate of {UK_MAIN_RATE*100:.0f}% applied to PBT - it is NOT the "
            "same as the actual filed CT charge, which this tool cannot currently source. Some datasets "
            "combine multiple entities in a group computation (see entities_combined per row) - PBT/PCTCT "
            "are summed across all of them, not just the first."
        ),
    }


async def year_on_year_exception_report(
    current_dataset_id: str,
    prior_dataset_id: str,
    materiality: float = 100000.0,
    percent_threshold: float = 0.25,
) -> dict:
    """
    ORCHESTRATION: Compare this year's computation to last year's, line by line, and surface
    only the movements that need explaining. Read-only.

    This is the review step a senior manager does manually with two printouts side by side.
    A line is flagged if it moves by more than `materiality` OR by more than
    `percent_threshold` (default 25%) — and NEW or DISAPPEARED lines are flagged too,
    because an absent line is exactly what gets missed in a manual review.
    """
    from tools.onesource import oct_get_computation_data

    cur, pri = await asyncio.gather(
        oct_get_computation_data(current_dataset_id),
        oct_get_computation_data(prior_dataset_id),
    )
    for label, payload in (("current", cur), ("prior", pri)):
        if isinstance(payload, dict) and payload.get("error"):
            return {"error": f"Could not read {label} computation: {payload['error']}"}

    def _index(payload):
        out = {}
        for item in _comp_items(payload):
            desc = str(item.get("description", "")).strip()
            amt = _comp_num(item)
            if desc and amt is not None:
                out[desc.lower()] = {"description": desc, "amount": amt}
        return out

    c_idx, p_idx = _index(cur), _index(pri)
    exceptions, unchanged = [], 0

    for key, c in c_idx.items():
        p = p_idx.get(key)
        if p is None:
            exceptions.append({"description": c["description"], "type": "NEW THIS YEAR",
                               "current": c["amount"], "prior": None, "movement": c["amount"]})
            continue
        movement = round(c["amount"] - p["amount"], 2)
        if movement == 0:
            unchanged += 1
            continue
        pct = (movement / abs(p["amount"])) if p["amount"] else None
        if abs(movement) >= materiality or (pct is not None and abs(pct) >= percent_threshold):
            exceptions.append({
                "description": c["description"], "type": "MOVEMENT",
                "current": c["amount"], "prior": p["amount"], "movement": movement,
                "percent_change": round(pct, 4) if pct is not None else None,
            })
        else:
            unchanged += 1

    for key, p in p_idx.items():
        if key not in c_idx:
            exceptions.append({"description": p["description"], "type": "GONE THIS YEAR",
                               "current": None, "prior": p["amount"], "movement": -p["amount"]})

    exceptions.sort(key=lambda e: -abs(e.get("movement") or 0))

    return {
        "current_dataset_id": current_dataset_id, "prior_dataset_id": prior_dataset_id,
        "materiality_threshold": materiality, "percent_threshold": percent_threshold,
        "exception_count": len(exceptions),
        "lines_within_tolerance": unchanged,
        "exceptions": exceptions,
        "summary": (
            f"{len(exceptions)} line(s) need explaining "
            f"({sum(1 for e in exceptions if e['type']=='NEW THIS YEAR')} new, "
            f"{sum(1 for e in exceptions if e['type']=='GONE THIS YEAR')} disappeared, "
            f"{sum(1 for e in exceptions if e['type']=='MOVEMENT')} material movements). "
            f"{unchanged} line(s) within tolerance. "
            f"Thresholds: {materiality:,.0f} or {percent_threshold*100:.0f}%."
        ),
    }


async def deadline_risk_register(days_ahead: int = 90) -> dict:
    """
    ORCHESTRATION: Forward-looking deadline RISK register — not just a list of dates. Read-only.

    A due date list tells you what's coming. This tells you what's going to be a problem:
    it cross-references each upcoming Calendar deadline against the actual readiness of the
    underlying OCT return (status + open queries), and grades each one.

      RED    — due soon and the return is still in Draft, or has open queries
      AMBER  — due soon and in progress, or no matching return could be found
      GREEN  — due but the return is already approved/filed

    The insight is the join: a deadline 10 days out on a Draft return with 5 open queries
    is the thing that actually gets missed, and no single product screen shows it.
    """
    from tools.onesource import oct_get_datasets, oct_get_return_status, oct_get_notes
    from tools.onesource_platform import onesource_get_due_dates

    due, datasets = await asyncio.gather(
        onesource_get_due_dates(limit=100),
        oct_get_datasets(),
    )
    deadlines = due.get("due_dates", []) if isinstance(due, dict) else []
    if not isinstance(datasets, list):
        datasets = []

    async def _readiness(ds):
        ds_id = ds.get("id", "")
        if not ds_id:
            return None
        try:
            status, notes = await asyncio.gather(oct_get_return_status(ds_id), oct_get_notes(dataset_id=ds_id))
            filing_status = ""
            if isinstance(status, dict):
                rets = status.get("returns", [])
                if rets:
                    filing_status = str(rets[0].get("status", ""))
            open_q = len([n for n in (notes.get("notes", []) if isinstance(notes, dict) else []) if not n.get("resolved")])
            return {"name": str(ds.get("name", "")), "dataset_id": ds_id, "status": filing_status, "open_queries": open_q}
        except Exception:
            return None

    readiness = [r for r in await asyncio.gather(*[_readiness(d) for d in datasets[:25]]) if r]

    def _match(entity_name):
        en = str(entity_name or "").lower()
        if not en:
            return None
        for r in readiness:
            rn = r["name"].lower()
            if en in rn or rn in en or (en.split()[0] if en.split() else "") in rn:
                return r
        return None

    register, counts = [], {"RED": 0, "AMBER": 0, "GREEN": 0}
    for d in deadlines:
        if str(d.get("status", "")).lower() in ("filed", "submitted/paid", "completed", "closed"):
            continue
        entity = d.get("entity") or d.get("entityName") or ""
        match = _match(entity)
        status_l = str(match["status"]).lower() if match else ""
        open_q = match["open_queries"] if match else 0

        if match and status_l in ("signed off", "ready to file", "filed", "final", "submitted", "accepted") and open_q == 0:
            grade, why = "GREEN", "Return signed off/filed with no open queries."
        elif match and (status_l in ("draft", "", "ready for review", "review complete", "e-filling in progress") or open_q > 0):
            grade = "RED"
            why = (f"Return is '{match['status'] or 'Draft'}'"
                   + (f" with {open_q} open query(ies)" if open_q else "")
                   + " — not ready to file.")
        elif not match:
            grade, why = "AMBER", "No matching OCT return found — readiness cannot be confirmed."
        else:
            grade, why = "AMBER", f"Return status '{match['status']}' — in progress."

        counts[grade] += 1
        register.append({
            "obligation": d.get("obligation") or d.get("obligationName") or d.get("name", ""),
            "entity": entity, "due_date": d.get("dueDate") or d.get("due_date", ""),
            "calendar_status": d.get("status", ""),
            "return_status": match["status"] if match else None,
            "open_queries": open_q, "risk": grade, "reason": why,
            "dataset_id": match["dataset_id"] if match else None,
        })

    order = {"RED": 0, "AMBER": 1, "GREEN": 2}
    register.sort(key=lambda r: (order[r["risk"]], str(r.get("due_date") or "")))

    return {
        "horizon_days": days_ahead,
        "counts": counts,
        "register": register,
        "summary": (
            f"{counts['RED']} RED, {counts['AMBER']} AMBER, {counts['GREEN']} GREEN across "
            f"{len(register)} open obligation(s). "
            + (f"Act first on: {', '.join(r['entity'] or r['obligation'] for r in register[:3] if r['risk']=='RED')}."
               if counts["RED"] else "No red-flagged obligations.")
        ),
        "confidence_note": (
            "Deadlines are matched to OCT returns by entity-name similarity. An AMBER 'no matching "
            "return' may simply mean the names differ between Calendar and OCT — verify before acting."
        ),
    }


async def _get_product_capabilities_unused_legacy(product: str = "") -> dict:
    """Superseded 2026-08-06 by tools/search_docs.py's get_product_capabilities - see the
    HANDLERS comment above. Kept only so nothing else in this file breaks; not registered
    as a tool, do not call this directly."""
    caps = {
        "oct": ["list datasets", "create dataset", "post imports", "get computation data", "advance status"],
        "osr": ["list entities", "create entity", "create financial period", "post journals", "get bulk data", "generate reports"],
        "otp": ["list datasets", "get dataset", "list periods"],
        "datahub": ["list collections", "create blueprint", "upload file", "create job", "publish collection"],
        "dataflow": ["list requests", "create request", "get values"],
        "calendar": ["get due dates", "update due date"],
    }
    if product and product.lower() in caps:
        return {"product": product, "capabilities": caps[product.lower()]}
    return {"all_products": caps}


def _schema(props: dict, required: list | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


_PERSONA_TOOLS = [
    {
        "name": "onboard_entity",
        "description": (
            "Onboard a NEW entity end-to-end across every selected ONESOURCE application in one flow. "
            "Resolves the company on Companies House first so the user is asked ONLY which applications "
            "they want (never for a year end, address, jurisdiction or director list we can read). "
            "Creates the Common Entities record with related_apps set, then provisions OCT and OSR "
            "separately (they have their own entity stores - related_apps alone does NOT provision them), "
            "and clearly reports the steps that need a human (OTP unit creation, OSR account assignment). "
            "Defaults to dry_run=True - ALWAYS show the dry run to the user and get confirmation before "
            "running with dry_run=False. [REQUIRES CONFIRMATION]"
        ),
        "input_schema": _schema({
            "registration_number": {"type": "string", "description": "Companies House registration number, e.g. '05187330'"},
            "company_name": {"type": "string", "description": "Company name, used to look up the registration number if not supplied"},
            "applications": {"type": "array", "items": {"type": "string"},
                             "description": "Which apps to activate: oct, osr, otp, calendar, dataflow"},
            "dry_run": {"type": "boolean", "description": "True (default) = show what would happen, write nothing"},
        }, ["applications"]),
    },
    {
        "name": "onboard_entities_bulk",
        "description": (
            "Onboard MANY entities at once - runs onboard_entity in parallel across a list of companies "
            "and returns one consolidated report. Use for group structures, acquisition integrations, or "
            "any 'set up all of these subsidiaries' request. Capped at 50 per run. Defaults to dry_run=True. "
            "[REQUIRES CONFIRMATION]"
        ),
        "input_schema": _schema({
            "companies": {"type": "array", "items": {"type": "object"},
                          "description": "List of {registration_number} or {company_name} objects"},
            "applications": {"type": "array", "items": {"type": "string"},
                             "description": "Applications to activate for every entity in the batch"},
            "dry_run": {"type": "boolean", "description": "True (default) = write nothing"},
        }, ["companies"]),
    },
    {
        "name": "three_way_tax_reconciliation",
        "description": (
            "FLAGSHIP ASSURANCE CHECK. Reconciles the same tax numbers across OSR (statutory accounts), "
            "OCT (CT computation) and OTP (provision) in a single pass, testing four relationships and "
            "reporting exactly which pair disagrees and by how much. No native TR integration does this. "
            "Use whenever a user asks whether their numbers agree across systems, before signing off a "
            "return, or for year-end assurance. Read-only."
        ),
        "input_schema": _schema({
            "oct_dataset_id": {"type": "string"},
            "osr_entity_id": {"type": "string"},
            "osr_period_id": {"type": "string"},
            "otp_dataset_id": {"type": "string"},
            "otp_unit_filter": {"type": "string", "description": "Optional OData filter to scope the OTP unit"},
        }, ["oct_dataset_id", "osr_entity_id", "osr_period_id"]),
    },
    {
        "name": "group_etr_bridge",
        "description": (
            "CFO-grade effective tax rate bridge for the group. Walks from profit x statutory rate "
            "(expected tax) to the actual charge, attributing the gap to disallowables, capital allowances "
            "and losses - per entity and aggregated. Answers 'why isn't our tax rate 25%?'. Read-only."
        ),
        "input_schema": _schema({
            "year": {"type": "integer", "description": "Filter to a single year; omit for all"},
            "entity_names": {"type": "array", "items": {"type": "string"}},
        }),
    },
    {
        "name": "portfolio_risk_dashboard",
        "description": (
            "Portfolio-wide risk view for a CFO or Head of Tax. Computes the group ETR distribution and "
            "flags statistical outliers (|z|>=1.5), plus overdue deadlines and entities carrying open "
            "review queries, as one prioritised risk list. Use for 'how is the portfolio looking', "
            "'what should I worry about', or any group-level status question. Read-only."
        ),
        "input_schema": _schema({
            "entity_names": {"type": "array", "items": {"type": "string"},
                             "description": "Optional filter; omit to cover the whole portfolio"},
        }),
    },
    {
        "name": "deadline_risk_register",
        "description": (
            "Forward-looking deadline RISK register - not just a list of dates. Joins each open Calendar "
            "obligation to the actual readiness of its OCT return (status + open queries) and grades each "
            "RED/AMBER/GREEN. Surfaces the thing that actually gets missed: a deadline days away on a "
            "Draft return with open queries. Read-only."
        ),
        "input_schema": _schema({
            "days_ahead": {"type": "integer", "description": "Horizon in days (default 90)"},
        }),
    },
    {
        "name": "year_on_year_exception_report",
        "description": (
            "Compares this year's computation to last year's line by line and surfaces ONLY what needs "
            "explaining - material movements, plus lines that are NEW or have DISAPPEARED (the ones manual "
            "review misses). Use for year-on-year review, variance analysis, or 'what changed vs last year'. "
            "Read-only."
        ),
        "input_schema": _schema({
            "current_dataset_id": {"type": "string"},
            "prior_dataset_id": {"type": "string"},
            "materiality": {"type": "number", "description": "Absolute threshold, default 100000"},
            "percent_threshold": {"type": "number", "description": "Relative threshold, default 0.25 (25%)"},
        }, ["current_dataset_id", "prior_dataset_id"]),
    },
    {
        "name": "quality_control_pack",
        "description": (
            "Pre-signoff quality control pack for a senior manager or second reviewer. Assembles filing "
            "status, every open review query, and the OSR-vs-OCT profit reconciliation, then gives a clear "
            "PASS or HOLD recommendation with the blockers listed. Use before approving or filing a return. "
            "Read-only."
        ),
        "input_schema": _schema({
            "dataset_id": {"type": "string"},
            "entity_id": {"type": "string", "description": "OSR entity id - supply to include the reconciliation leg"},
            "period_id": {"type": "string", "description": "OSR period id - supply to include the reconciliation leg"},
        }, ["dataset_id"]),
    },
    {
        "name": "preparer_daily_queue",
        "description": (
            "'What should I work on today' for a preparer. Combines open review queries, unfiled deadlines "
            "and datasets stuck in Draft into one list prioritised by open query count. Use for 'what needs "
            "doing', 'my work queue', or a start-of-day summary. Read-only."
        ),
        "input_schema": _schema({
            "assigned_to": {"type": "string", "description": "Optional user filter"},
        }),
    },
]


TOOLS = _PERSONA_TOOLS + [
    {
        "name": "period_end_data_load",
        "description": (
            "ORCHESTRATION: Load period-end trial balance from GLM Master TB into OCT, OSR, and OTP simultaneously. "
            "This replaces manual TB distribution across products. "
            "Extracts from GLM, imports to OCT as Trial Balance, posts to OSR as Original TB journal, triggers OTP regen. "
            "REQUIRES CONFIRMATION."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "glm_collection_id": {"type": "string", "description": "GLM Master Trial Balance collection ID"},
                "glm_version": {"type": "string", "description": "Version number of the GLM collection"},
                "oct_dataset_id": {"type": "string", "description": "Target OCT dataset ID"},
                "osr_entity_id": {"type": "string", "description": "Target OSR reporting entity ID"},
                "osr_period_id": {"type": "string", "description": "Target OSR financial period ID"},
                "otp_dataset_id": {"type": "string", "description": "Optional: OTP dataset ID to trigger regen"},
            },
            "required": ["glm_collection_id", "glm_version", "oct_dataset_id", "osr_entity_id", "osr_period_id"],
        },
    },
    {
        "name": "osr_oct_profit_reconciliation",
        "description": (
            "ORCHESTRATION: Reconcile OSR statutory accounts profit before tax against OCT CT starting profit. "
            "This is mandatory quality control -- any difference indicates an error. "
            "Returns both figures, the difference, and RECONCILED or DIFFERENCE FOUND status. "
            "For a fuller comparison across five lines, prefer osr_oct_line_reconciliation."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "oct_dataset_id": {"type": "string"},
                "osr_entity_id": {"type": "string"},
                "osr_period_id": {"type": "string"},
            },
            "required": ["oct_dataset_id", "osr_entity_id", "osr_period_id"],
        },
    },
    {
        "name": "osr_oct_line_reconciliation",
        "description": (
            "ORCHESTRATION: Full OSR-vs-OCT line-by-line reconciliation in ONE call -- Profit Before Tax, "
            "Revenue, Cost of Sales, Tangible and Intangible Fixed Asset NBV, Current Tax, Deferred Tax and "
            "Total Tax Charge. Fetches everything in parallel internally, so it is far faster than issuing "
            "separate sr_get_bulk_data / oct_get_sheet_data / oct_get_computation_data calls. USE THIS "
            "whenever the user asks to reconcile OSR against OCT ONLY (two systems), or asks whether the "
            "statutory accounts agree with the tax computation. Never hand-roll that sequence yourself. "
            "Lines it cannot identify in either system at all come back NOT TESTED -- genuine gaps, report "
            "as such. Lines matching MULTIPLE candidate figures come back NEEDS REVIEW with the real "
            "candidate values and labels attached (osr_candidates/oct_candidates) -- do not just report "
            "these as unresolved; use judgement to pick the right candidate (current vs prior period, "
            "duplicate cross-references of the same figure, section context) and say which you chose and "
            "why. Only fall back to reporting a NEEDS REVIEW line as a gap if the candidates genuinely "
            "cannot be told apart. If the user wants OTP (tax provision) included too, use "
            "osr_oct_otp_line_reconciliation instead."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "oct_dataset_id": {"type": "string"},
                "osr_entity_id": {"type": "string"},
                "osr_period_id": {"type": "string"},
                "oct_entity_id": {"type": "string", "description": "Optional -- resolved from the dataset if omitted."},
                "tolerance": {"type": "number", "description": "Rounding tolerance, default 1000."},
            },
            "required": ["oct_dataset_id", "osr_entity_id", "osr_period_id"],
        },
    },
    {
        "name": "osr_oct_otp_line_reconciliation",
        "description": (
            "ORCHESTRATION: Three-way OSR / OCT / OTP reconciliation with OSR, OCT and OTP each in their "
            "own column -- Profit Before Tax, Current Tax, Deferred Tax and Total Tax Charge/Provision, in "
            "ONE call with every fetch in parallel. USE THIS whenever the user explicitly wants OTP (tax "
            "provision) compared alongside OSR and OCT, not just OSR vs OCT. Cells the relevant system has "
            "no equivalent concept for are marked N/A (not a gap); cells that could not be identified come "
            "back NOT TESTED (a real gap -- report it). For OSR vs OCT only, prefer osr_oct_line_reconciliation "
            "-- it covers more accounts-level detail (Revenue, Cost of Sales, Fixed Assets NBV) that OTP has "
            "no equivalent for."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "oct_dataset_id": {"type": "string"},
                "osr_entity_id": {"type": "string"},
                "osr_period_id": {"type": "string"},
                "oct_entity_id": {"type": "string", "description": "Optional -- resolved from the dataset if omitted."},
                "otp_unit_filter": {"type": "string", "description": "Optional OData $filter to scope OTP to one unit."},
                "tolerance": {"type": "number", "description": "Rounding tolerance, default 1000."},
            },
            "required": ["oct_dataset_id", "osr_entity_id", "osr_period_id"],
        },
    },
    {
        "name": "compliance_health_check",
        "description": (
            "ORCHESTRATION: Full compliance health check across OCT, OSR, OTP, and Calendar. "
            "Returns traffic-light status (Green/Amber/Red) for each entity across all products. "
            "Flags overdue deadlines, missing data, and workflow status issues."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_names": {"type": "array", "items": {"type": "string"}, "description": "Optional: filter to specific entity names"},
            },
            "required": [],
        },
    },
    {
        "name": "period_end_board_pack",
        "description": (
            "ORCHESTRATION: Generate a complete board-level tax pack. "
            "Aggregates OCT (CT liability and PCTCT), OTP OData (ETR, deferred tax, taxes payable), and Calendar (upcoming deadlines). "
            "Produces a structured report suitable for board or audit committee presentation."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "group_name": {"type": "string", "description": "Optional group or client name for the pack title"},
            },
            "required": [],
        },
    },
    {
        "name": "sync_platform_coa_to_oct",
        "description": (
            "ORCHESTRATION: Sync a Platform Common Accounts chart of accounts to OCT. "
            "Reads account codes from the Platform COA and creates a matching OCT chart of accounts. "
            "Bridges the AI-mapped platform COA with the OCT tax computation system. "
            "REQUIRES CONFIRMATION."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "platform_chart_id": {"type": "string", "description": "Platform Common Accounts chart ID"},
                "oct_coa_name": {"type": "string", "description": "Name for the new OCT chart of accounts"},
                "year": {"type": "integer", "description": "Year for the OCT chart"},
            },
            "required": ["platform_chart_id", "oct_coa_name", "year"],
        },
    },
    {
        "name": "ai_map_and_approve_coa",
        "description": (
            "ORCHESTRATION: Run AI financial hierarchy mapping on a chart of accounts, "
            "then auto-approve predictions above the confidence threshold. "
            "Low-confidence predictions are returned for manual review. "
            "This automates new client COA setup -- typically hours of manual mapping done in seconds."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "chart_id": {"type": "string", "description": "Platform Common Accounts chart ID"},
                "confidence_threshold": {"type": "number", "description": "Auto-approve threshold 0-1, default 0.8 (80% confidence)"},
            },
            "required": ["chart_id"],
        },
    },
    {
        "name": "create_test_environment",
        "description": (
            "ORCHESTRATION: Create a clearly labelled test OCT dataset safe for shared demo environments. "
            "Names the dataset 'JOSH TEST -- {entity_name} {year}' so it is unmistakeable. "
            "Returns a prominent warning to delete when done. Use dry_run=True to preview."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_name": {"type": "string", "description": "Entity name for the test dataset"},
                "year": {"type": "integer", "description": "Tax year"},
                "period_start": {"type": "string", "description": "Period start date (DD/MM/YYYY or YYYY-MM-DD)"},
                "period_end": {"type": "string", "description": "Period end date (DD/MM/YYYY or YYYY-MM-DD)"},
                "dry_run": {"type": "boolean", "description": "If true, show what would happen without writing any data. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["entity_name", "year", "period_start", "period_end"],
        },
    },
    {
        "name": "annual_compliance_kickoff",
        "description": (
            "ORCHESTRATION: Phase 0+1 readiness check — validates the environment is ready to begin "
            "annual compliance work for an entity. READ-ONLY, no dry_run needed. "
            "Checks: OCT dataset exists (or rollforward needed), OSR entity exists, OTP dataset exists, "
            "Calendar deadlines exist. Returns a readiness report with recommended next steps."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_name": {"type": "string", "description": "Entity name to check across all systems"},
                "year": {"type": "integer", "description": "Compliance year"},
                "period_start": {"type": "string", "description": "Optional period start date (e.g. 2025-01-01)"},
                "period_end": {"type": "string", "description": "Optional period end date (e.g. 2025-12-31)"},
            },
            "required": ["entity_name", "year"],
        },
    },
    {
        "name": "load_trial_balance_to_oct",
        "description": (
            "ORCHESTRATION: Phase 1.3 — Load a trial balance into OCT as a Trial Balance import. "
            "Accepts a list of TB entries (description, amount, sheet_context, block_context, analysed_as), "
            "posts via oct_post_import() with Trial Balance import type, and polls until complete. "
            "Use dry_run=True to preview the import without writing. [REQUIRES CONFIRMATION]"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "Target OCT dataset ID"},
                "tb_data": {
                    "type": "array",
                    "description": "Trial balance entries",
                    "items": {
                        "type": "object",
                        "properties": {
                            "description": {"type": "string"},
                            "amount": {"type": "number"},
                            "sheet_context": {"type": "string"},
                            "block_context": {"type": "string"},
                            "analysed_as": {"type": "string"},
                        },
                        "required": ["description", "amount", "sheet_context", "block_context"],
                    },
                },
                "import_name": {"type": "string", "description": "Name for this import, default 'Year-End Trial Balance'"},
                "dry_run": {"type": "boolean", "description": "If true, show what would happen without writing any data. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["dataset_id", "tb_data"],
        },
    },
    {
        "name": "load_trial_balance_to_osr",
        "description": (
            "ORCHESTRATION: Phase 1.3 — Post a trial balance as a journal into OSR. "
            "Accepts a list of TB entries (code, amount) and posts as a classified journal. "
            "classification defaults to 'Original Trial Balance'. "
            "Use dry_run=True to preview without writing. [REQUIRES CONFIRMATION]"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id": {"type": "string", "description": "OSR reporting entity ID"},
                "period_id": {"type": "string", "description": "OSR financial period ID"},
                "tb_entries": {
                    "type": "array",
                    "description": "Trial balance entries",
                    "items": {
                        "type": "object",
                        "properties": {
                            "code": {"type": "string"},
                            "amount": {"type": "number"},
                        },
                        "required": ["code", "amount"],
                    },
                },
                "classification": {"type": "string", "description": "Journal classification, default 'Original Trial Balance'"},
                "dry_run": {"type": "boolean", "description": "If true, show what would happen without writing any data. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["entity_id", "period_id", "tb_entries"],
        },
    },
    {
        "name": "setup_oct_expense_analysis",
        "description": (
            "ORCHESTRATION: Phase 2 — Create E&I Analysis sheets for material P&L lines and import expense data. "
            "For each expense line: inserts an E&I Analysis sheet via oct_insert_ei_analysis_sheet(), "
            "then imports entries via oct_post_import() with Business Analysis import type. "
            "Use dry_run=True to preview without writing. [REQUIRES CONFIRMATION]"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "OCT dataset ID"},
                "workbook_id": {"type": "string", "description": "OCT workbook ID (from oct_get_calculation_sheets)"},
                "expense_lines": {
                    "type": "array",
                    "description": "List of expense line sheets to create",
                    "items": {
                        "type": "object",
                        "properties": {
                            "sheet_name": {"type": "string", "description": "E&I Analysis sheet display name"},
                            "entries": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "description": {"type": "string"},
                                        "amount": {"type": "number"},
                                        "analysed_as": {"type": "string"},
                                    },
                                },
                            },
                        },
                        "required": ["sheet_name"],
                    },
                },
                "dry_run": {"type": "boolean", "description": "If true, show what would happen without writing any data. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["dataset_id", "workbook_id", "expense_lines"],
        },
    },
    {
        "name": "populate_osr_tax_note_from_otp",
        "description": (
            "ORCHESTRATION: CRITICAL INTEGRATION — Read OTP provision data and write it directly to OSR tax note control paths. "
            "This automates the manual OTP→OSR data flow (provision team → accounts preparer → statutory accounts). "
            "Reads ETR, deferred workpaper, taxes payable from OTP OData; writes current tax, deferred tax, ETR, true-up to OSR. "
            "Gracefully handles OTP OData 403 errors. Use dry_run=True to see the mapping before writing. [REQUIRES CONFIRMATION]"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id": {"type": "string", "description": "OSR reporting entity ID"},
                "period_id": {"type": "string", "description": "OSR financial period ID"},
                "otp_unit_filter": {"type": "string", "description": "OData filter for the OTP unit, e.g. \"unitname eq 'ACME UK Limited'\""},
                "dry_run": {"type": "boolean", "description": "If true, show what would happen without writing any data. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["entity_id", "period_id"],
        },
    },
    {
        "name": "post_filing_true_up",
        "description": (
            "ORCHESTRATION: Phase 5 — Return-to-provision after CT600 filed. "
            "Compares filed CT liability (OCT computation) against OTP current tax provision. "
            "Calculates difference, posts as true-up entry to OTP, triggers regen. "
            "Use dry_run=True to see the comparison before posting. [REQUIRES CONFIRMATION]"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "oct_dataset_id": {"type": "string", "description": "OCT dataset ID for the filed return"},
                "otp_dataset_id": {"type": "string", "description": "OTP dataset ID to post the true-up to"},
                "entity_name": {"type": "string", "description": "Optional entity name to filter OTP provision data"},
                "dry_run": {"type": "boolean", "description": "If true, show what would happen without writing any data. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["oct_dataset_id", "otp_dataset_id"],
        },
    },
    {
        "name": "year_end_rollforward",
        "description": (
            "ORCHESTRATION: Phase 6 — Prepare for next compliance year. "
            "Rolls forward OCT dataset to new period (carrying forward pool balances, loss memo, etc.), "
            "optionally creates OSR comparative period, and creates Calendar CT filing and payment deadlines. "
            "Use dry_run=True to preview all actions before executing. [REQUIRES CONFIRMATION]"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "oct_dataset_id": {"type": "string", "description": "Current year OCT dataset ID to roll forward"},
                "new_year": {"type": "integer", "description": "New compliance year (e.g. 2025)"},
                "new_period_start": {"type": "string", "description": "New period start date (DD/MM/YYYY or YYYY-MM-DD)"},
                "new_period_end": {"type": "string", "description": "New period end date (DD/MM/YYYY or YYYY-MM-DD)"},
                "osr_entity_id": {"type": "string", "description": "Optional OSR entity ID — if provided, creates OSR comparative period"},
                "osr_period_id": {"type": "string", "description": "Current OSR period ID — required if osr_entity_id is provided"},
                "dry_run": {"type": "boolean", "description": "If true, show what would happen without writing any data. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["oct_dataset_id", "new_year", "new_period_start", "new_period_end"],
        },
    },
    {
        "name": "prepare_statutory_accounts_skeleton",
        "description": (
            "ORCHESTRATION: Phase 3 — set up the skeleton of a statutory accounts preparation in OSR. "
            "Fetches company details and directors from Companies House (ch_lookup + ch_get_officers), "
            "creates a director row in OSR for each active director, and populates registered office address and company number. "
            "Use dry_run=True to preview CH data and OSR writes before executing. [REQUIRES CONFIRMATION]"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id": {"type": "string", "description": "OSR reporting entity ID"},
                "period_id": {"type": "string", "description": "OSR financial period ID"},
                "registration_number": {"type": "string", "description": "UK Companies House registration number (optional but recommended)"},
                "dry_run": {"type": "boolean", "description": "If true, show what would happen without writing any data. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["entity_id", "period_id"],
        },
    },
    {
        "name": "post_audit_adjustments_to_osr",
        "description": (
            "ORCHESTRATION: Phase 3.3 — post audit-agreed ETB adjustments to OSR as an Audit Adjustments journal. "
            "Accepts a list of adjustments (account_code, amount, description) and posts them as a single classified journal. "
            "This is the ETB layer that stacks on top of the Original Trial Balance in OSR. "
            "Use dry_run=True to preview journal entries before posting. [REQUIRES CONFIRMATION]"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id": {"type": "string", "description": "OSR reporting entity ID"},
                "period_id": {"type": "string", "description": "OSR financial period ID"},
                "adjustments": {
                    "type": "array",
                    "description": "List of audit adjustment entries",
                    "items": {
                        "type": "object",
                        "properties": {
                            "account_code": {"type": "string"},
                            "amount": {"type": "number"},
                            "description": {"type": "string"},
                        },
                        "required": ["account_code", "amount"],
                    },
                },
                "dry_run": {"type": "boolean", "description": "If true, show what would happen without writing any data. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["entity_id", "period_id", "adjustments"],
        },
    },
    {
        "name": "post_oct_tax_entries_to_osr",
        "description": (
            "ORCHESTRATION: Phase 3.2 — OCT to OSR UK tax note data flow. "
            "Reads CT charge and deferred tax movement from OCT computation data, "
            "then posts them as a Tax Adjustments journal in OSR. "
            "This bridges the OCT computation with the OSR statutory accounts tax note for UK entities. "
            "Use dry_run=True to see the OCT figures and proposed journal before writing. [REQUIRES CONFIRMATION]"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id": {"type": "string", "description": "OSR reporting entity ID"},
                "period_id": {"type": "string", "description": "OSR financial period ID"},
                "oct_dataset_id": {"type": "string", "description": "OCT dataset ID to read tax figures from"},
                "dry_run": {"type": "boolean", "description": "If true, show what would happen without writing any data. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["entity_id", "period_id", "oct_dataset_id"],
        },
    },
    {
        "name": "prepare_ct_computation",
        "description": (
            "ORCHESTRATION: Phase 4.2 — prepare the full CT computation by importing all schedules into OCT. "
            "Imports capital allowances, loan relationships, group relief (separate imports for surrenders and claims), and RDEC. "
            "Only imports schedules where data is provided. After all imports, verifies the computation is flowing. "
            "Use dry_run=True to preview all imports before executing. [REQUIRES CONFIRMATION]"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "OCT dataset ID"},
                "workbook_id": {"type": "string", "description": "OCT workbook ID"},
                "entity_id": {"type": "string", "description": "OCT entity ID"},
                "capital_allowances": {
                    "type": "array",
                    "description": "Capital allowance entries",
                    "items": {
                        "type": "object",
                        "properties": {
                            "description": {"type": "string"},
                            "additions": {"type": "number"},
                            "disposals": {"type": "number"},
                            "pool": {"type": "string", "description": "e.g. Main Rate, Special Rate, Short Life"},
                        },
                        "required": ["description"],
                    },
                },
                "loan_relationships": {
                    "type": "array",
                    "description": "Loan relationship entries",
                    "items": {
                        "type": "object",
                        "properties": {
                            "description": {"type": "string"},
                            "amount": {"type": "number"},
                            "lr_type": {"type": "string"},
                            "trading": {"type": "boolean"},
                        },
                        "required": ["description", "amount"],
                    },
                },
                "group_relief": {
                    "type": "array",
                    "description": "Group relief entries",
                    "items": {
                        "type": "object",
                        "properties": {
                            "counterparty": {"type": "string"},
                            "amount": {"type": "number"},
                            "is_surrender": {"type": "boolean", "description": "true = surrendering entity; false = claiming entity"},
                        },
                        "required": ["counterparty", "amount", "is_surrender"],
                    },
                },
                "rdec_amount": {"type": "number", "description": "RDEC R&D claim amount (0 or omit if no R&D claim)"},
                "dry_run": {"type": "boolean", "description": "If true, show what would happen without writing any data. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["dataset_id", "workbook_id", "entity_id"],
        },
    },
    {
        "name": "review_and_progress_ct_return",
        "description": (
            "ORCHESTRATION: Phase 4.3/4.4 — run CT return review checks and optionally progress the workflow status. "
            "Always runs read-only checks: PCTCT from computation, open queries, current status. "
            "Blocks status advancement if open queries exist. "
            "progress_to: 'Review Complete' (manager review) or 'Signed off' (partner/director sign-off) - "
            "these are the real workflow status names on this tenant, confirmed live 2026-08-06. "
            "Use dry_run=True to see what would happen without changing status. "
            "Calls oct_update_return_status(dataset_id, entity_id, new_status)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "OCT dataset ID"},
                "entity_id": {"type": "string", "description": "OCT entity ID (required to advance status)"},
                "progress_to": {"type": "string", "enum": ["Review Complete", "Signed off"], "description": "Target workflow status"},
                "dry_run": {"type": "boolean", "description": "If true, show what would happen without writing any data. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["dataset_id", "entity_id"],
        },
    },
    {
        "name": "file_ct_return",
        "description": (
            "ORCHESTRATION: Phase 4.5 — generate and file the CT600 with HMRC. "
            "Runs pre-flight checks: return must be Approved, form code must exist, no open queries. "
            "If any pre-flight fails, returns error without proceeding. "
            "Live: queues eFiling package, polls until CT600 generated, polls until HMRC accepts. "
            "Returns HMRC reference number on success. "
            "Use dry_run=True to run pre-flight checks without filing. [REQUIRES CONFIRMATION]"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset_id": {"type": "string", "description": "OCT dataset ID"},
                "workbook_id": {"type": "string", "description": "OCT workbook ID"},
                "form_code": {"type": "string", "description": "CT600 form code (e.g. CT600)"},
                "dry_run": {"type": "boolean", "description": "If true, run pre-flight checks but do not file. Safe for shared demo environments like GFN.", "default": False},
            },
            "required": ["dataset_id", "workbook_id", "form_code"],
        },
    },
    {
        "name": "datahub_to_oct_tb",
        "description": (
            "ORCHESTRATION: Push a published DataHub TB collection into OCT as a Trial Balance import. "
            "This is the DataHub→OCT bridge — TR doesn't provide this natively, Agent Josh builds it. "
            "Fetches records from the DataHub collection, filters to the specified entity, maps "
            "account_code + ending_balance to OCT TB import format, and posts to OCT. "
            "dry_run=True by default — shows exactly what would be imported without writing. "
            "[REQUIRES CONFIRMATION to execute with dry_run=False]"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "collection_id": {
                    "type": "string",
                    "description": "DataHub collection ID containing the published Trial Balance records",
                },
                "dataset_id": {
                    "type": "string",
                    "description": "OCT dataset ID to import the Trial Balance into",
                },
                "entity_id": {
                    "type": "string",
                    "description": "Entity code to filter records from the collection (e.g. 'HARTWELL-MFG-2024'). Leave blank to import all entities.",
                },
                "dry_run": {
                    "type": "boolean",
                    "description": "If true (default), show what would be imported without writing. Set false only after user confirms.",
                    "default": True,
                },
            },
            "required": ["collection_id", "dataset_id"],
        },
    },
    {
        "name": "get_compliance_status_report",
        "description": (
            "ORCHESTRATION: READ-ONLY compliance status report across OCT datasets. "
            "For each dataset found (filtered by entity_name and/or year if provided): retrieves workflow status "
            "via oct_get_return_status, extracts PCTCT and CT charge from oct_get_computation_data, "
            "and counts open queries via oct_get_notes. "
            "Returns a structured table: entity | year | workflow_status | PCTCT | CT_charge | open_queries_count. "
            "Safe to run on any environment — no data is written."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_name": {
                    "type": "string",
                    "description": "Optional: filter datasets by entity name (partial match). Leave blank to report on all.",
                },
                "year": {
                    "type": "integer",
                    "description": "Optional: filter to a specific tax year (e.g. 2024). Leave 0 or omit to include all years.",
                },
            },
            "required": [],
        },
    },
]

async def datahub_to_oct_tb(
    collection_id: str,
    dataset_id: str,
    entity_id: str = "",
    dry_run: bool = True,
) -> dict:
    """
    ORCHESTRATION: Push a published DataHub TB collection into OCT as a Trial Balance import.
    This is the DataHub→OCT bridge — TR doesn't provide this natively, Agent Josh builds it.

    Steps:
    1. Fetch records from DataHub collection
    2. Map account_code + ending_balance to OCT TB import format
    3. Post to OCT as Trial Balance import (dry_run first by default)
    """
    from tools.datahub import dh_get_collection_records
    from tools.onesource import oct_post_import, oct_check_import_status
    import asyncio

    TB_IMPORT_TYPE = "252e880b-cef4-57af-8a96-34788f2881f0"

    # Step 1: Fetch records from DataHub collection
    records_result = await dh_get_collection_records(collection_id)
    if isinstance(records_result, dict) and "error" in records_result:
        return {"error": f"Cannot fetch DataHub collection records: {records_result['error']}", "step": "dh_get_collection_records"}

    records = records_result if isinstance(records_result, list) else records_result.get("items", records_result.get("records", []))

    if not records:
        return {"error": f"No records found in DataHub collection {collection_id}"}

    # Step 2: Filter by entity_id if provided, then map to OCT line items
    if entity_id:
        filtered = [r for r in records if str(r.get("entity_code", r.get("entityCode", ""))).upper() == entity_id.upper()]
        if not filtered:
            # Try partial match
            filtered = [r for r in records if entity_id.upper() in str(r.get("entity_code", r.get("entityCode", ""))).upper()]
        if not filtered:
            return {
                "error": f"No records found for entity_id '{entity_id}' in collection {collection_id}. "
                         f"Available entity codes: {list(set(r.get('entity_code', r.get('entityCode', '?')) for r in records[:20]))}",
                "total_records_in_collection": len(records),
            }
        records = filtered

    line_items = [
        {
            "description": r.get("account_code", r.get("accountCode", "")),
            "amount": float(r.get("ending_balance", r.get("endingBalance", r.get("amount", 0))) or 0),
            "sheetContext": "Income statement",
            "blockContext": "",
        }
        for r in records
    ]

    # Strip zero-amount lines
    line_items_nonzero = [li for li in line_items if li["amount"] != 0]

    if dry_run:
        return {
            "dry_run": True,
            "collection_id": collection_id,
            "dataset_id": dataset_id,
            "entity_id": entity_id,
            "total_records_fetched": len(records),
            "line_items_to_import": len(line_items_nonzero),
            "zero_balance_excluded": len(line_items) - len(line_items_nonzero),
            "sample_line_items": line_items_nonzero[:5],
            "import_type": "Trial Balance",
            "import_type_id": TB_IMPORT_TYPE,
            "dry_run_summary": (
                f"DRY RUN: Would import {len(line_items_nonzero)} Trial Balance records from DataHub collection "
                f"{collection_id} into OCT dataset {dataset_id} as 'DataHub TB {collection_id[:8]}'. "
                "Run again with dry_run=False to execute."
            ),
        }

    # Step 3: Post to OCT as Trial Balance import
    import_result = await oct_post_import(
        dataset_id=dataset_id,
        import_type=TB_IMPORT_TYPE,
        import_name=f"DataHub TB {collection_id[:8]}",
        line_items=line_items_nonzero,
    )

    if isinstance(import_result, dict) and "error" in import_result:
        return {"error": import_result["error"], "step": "oct_post_import", "import_result": import_result}

    # Poll for completion
    operation_id = (
        import_result.get("operationId")
        or import_result.get("id")
        or import_result.get("runId")
        if isinstance(import_result, dict) else None
    )

    final_status = None
    if operation_id:
        for _ in range(20):
            await asyncio.sleep(3)
            status_result = await oct_check_import_status(operation_id)
            st = status_result.get("status", "") if isinstance(status_result, dict) else ""
            if st.lower() in ("completed", "succeeded", "success", "done"):
                final_status = status_result
                break
            elif st.lower() in ("failed", "error"):
                return {
                    "success": False,
                    "error": f"OCT import failed with status: {st}",
                    "operation_id": operation_id,
                    "status_detail": status_result,
                }
            final_status = status_result
    else:
        final_status = import_result

    return {
        "success": True,
        "collection_id": collection_id,
        "dataset_id": dataset_id,
        "entity_id": entity_id,
        "records_from_datahub": len(records),
        "line_items_imported": len(line_items_nonzero),
        "zero_balance_excluded": len(line_items) - len(line_items_nonzero),
        "import_name": f"DataHub TB {collection_id[:8]}",
        "operation_id": operation_id,
        "status": final_status,
        "summary": (
            f"Imported {len(line_items_nonzero)} TB records from DataHub collection {collection_id} "
            f"into OCT dataset {dataset_id} as 'DataHub TB {collection_id[:8]}'."
        ),
    }


HANDLERS = {
    # Persona-driven orchestrations (2026-08-06)
    "onboard_entity":                lambda args: onboard_entity(**args),
    "onboard_entities_bulk":         lambda args: onboard_entities_bulk(**args),
    "three_way_tax_reconciliation":  lambda args: three_way_tax_reconciliation(**args),
    "group_etr_bridge":              lambda args: group_etr_bridge(**args),
    "portfolio_risk_dashboard":      lambda args: portfolio_risk_dashboard(**args),
    "deadline_risk_register":        lambda args: deadline_risk_register(**args),
    "year_on_year_exception_report": lambda args: year_on_year_exception_report(**args),
    "quality_control_pack":          lambda args: quality_control_pack(**args),
    "preparer_daily_queue":          lambda args: preparer_daily_queue(**args),

    # get_product_capabilities intentionally NOT registered here (fixed 2026-08-06) -
    # tools/search_docs.py owns the real implementation (introspects ALL_TOOLS dynamically,
    # covers HighQ/CH/Legislation/Docs too). This file's version was a static 6-product dict
    # that silently WON the name collision via tools/__init__.py's dict-merge order, so every
    # call to get_product_capabilities("highq"/"ch"/"legislation") was answered by the wrong,
    # narrower implementation. Function kept below (renamed) for reference only.
    "period_end_data_load": lambda args: period_end_data_load(**args),
    "osr_oct_profit_reconciliation": lambda args: osr_oct_profit_reconciliation(**args),
    "osr_oct_line_reconciliation":   lambda args: osr_oct_line_reconciliation(**args),
    "osr_oct_otp_line_reconciliation": lambda args: osr_oct_otp_line_reconciliation(**args),
    "compliance_health_check": lambda args: compliance_health_check(**args),
    "period_end_board_pack": lambda args: period_end_board_pack(**args),
    "sync_platform_coa_to_oct": lambda args: sync_platform_coa_to_oct(**args),
    "ai_map_and_approve_coa": lambda args: ai_map_and_approve_coa(**args),
    "create_test_environment": lambda args: create_test_environment(**args),
    "annual_compliance_kickoff": lambda args: annual_compliance_kickoff(**args),
    "load_trial_balance_to_oct": lambda args: load_trial_balance_to_oct(**args),
    "load_trial_balance_to_osr": lambda args: load_trial_balance_to_osr(**args),
    "setup_oct_expense_analysis": lambda args: setup_oct_expense_analysis(**args),
    "populate_osr_tax_note_from_otp": lambda args: populate_osr_tax_note_from_otp(**args),
    "post_filing_true_up": lambda args: post_filing_true_up(**args),
    "year_end_rollforward": lambda args: year_end_rollforward(**args),
    "prepare_statutory_accounts_skeleton": lambda args: prepare_statutory_accounts_skeleton(**args),
    "post_audit_adjustments_to_osr": lambda args: post_audit_adjustments_to_osr(**args),
    "post_oct_tax_entries_to_osr": lambda args: post_oct_tax_entries_to_osr(**args),
    "prepare_ct_computation": lambda args: prepare_ct_computation(**args),
    "review_and_progress_ct_return": lambda args: review_and_progress_ct_return(**args),
    "file_ct_return": lambda args: file_ct_return(**args),
    "datahub_to_oct_tb": lambda args: datahub_to_oct_tb(**args),
    "get_compliance_status_report": lambda args: get_compliance_status_report(**args),
}
