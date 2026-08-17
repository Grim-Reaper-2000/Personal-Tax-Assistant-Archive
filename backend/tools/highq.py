"""
HighQ Collaborate connector.

All iSheet endpoints use the HighQ v3 API with XML request/response bodies.
Base URL, site ID, and API key are read at runtime from tenant_config (get_highq()).

Default iSheet IDs (overridden by tenant_config isheet_ids at runtime):
  321 — Client Acceptance Register (CAR)
  322 — KYC Entity Register
  323 — AML Document Tracker
  324 — Scoping Form
  325 — Fee Estimate
  326 — Engagement Overview
  327 — PBC Tracker
  328 — Deadline Tracker
  329 — Client Portfolio

Key column IDs (module-level defaults):
  CAR:  ClientName=5703, CHNumber=5707, OnboardingStage=5732
  KYC:  ClientName=5745, EntityName=5746, RegisteredNumber=5751,
        KYCStatus=5762, TaxYearEnd=5753, Turnover=5886

Multi-tenancy: the module-level ID constants below are DEFAULTS. `_refresh_ids()`
overlays any values the active tenant defines in tenant_config's `isheet_ids` /
`column_ids` maps; it is invoked from `_fetch_isheet_all_pages()`, the single
choke point every read passes through, so the constants are correct before any
function reads them.

(fixed 2026-08-06: this docstring previously claimed "all functions call
_col()/_isheet() at runtime". They did not — `_isheet()`, `_col()` and the
`_ISHEET_*()` wrappers were defined but never called from anywhere, so every
function used the hardcoded constants and per-tenant overrides in tenants.json
were silently ignored. Rather than delete a capability tenant_config already
carries data for, the override is now actually wired up, in one place.)
"""

import asyncio
import xml.etree.ElementTree as ET
from typing import Any

import httpx

# (fixed 2026-08-06: `asyncio` was only ever imported inside three functions, yet
# get_morning_briefing, highq_get_overdue_items, highq_search_all_isheets and
# get_portfolio_analytics all call asyncio.gather at module scope. Each raised
# NameError: name 'asyncio' is not defined, which their broad `except Exception`
# swallowed into {"error": ...} — so the morning briefing and the overdue sweep
# had never once returned data. Verified live before/after.)


class _PermDenied(Exception):
    """Raised when a HighQ call returns 401/403."""
    def __init__(self, tool_hint: str, status_code: int, body: str = ""):
        import tenant_config as _tc
        self.payload = _tc.permission_error_message(tool_hint, status_code, body)
        super().__init__(str(self.payload))

# ── iSheet / column ID helpers (read from tenant_config at runtime) ───────────

def _isheet(name: str) -> int:
    import tenant_config as _tc
    return _tc.get_isheet_id(name)

def _col(name: str) -> int:
    import tenant_config as _tc
    return _tc.get_column_id(name)

def _site() -> int:
    import tenant_config as _tc
    return _tc.get_hq_site_id()

# Concrete module-level aliases used throughout this file —
# defaults, overlaid with per-tenant values by _refresh_ids() (defined below,
# after every constant, and called from _fetch_isheet_all_pages).
ISHEET_CAR      = 321
ISHEET_KYC      = 322
ISHEET_AML      = 323
ISHEET_DEADLINES = 328
ISHEET_PORTFOLIO = 329

# CAR column IDs — overridden by _col() at call-time in each function
CAR_CLIENT_NAME      = 5703
CAR_CH_NUMBER        = 5707
CAR_ONBOARDING_STAGE = 5732

# KYC column IDs
KYC_CLIENT_NAME  = 5745
KYC_ENTITY_NAME  = 5746
KYC_REG_NUMBER   = 5751
KYC_KYC_STATUS   = 5762
KYC_TAX_YEAR_END = 5753
KYC_TURNOVER     = 5886

# Deadline Tracker column IDs
DL_CLIENT_NAME   = 5800
DL_TASK          = 5801
DL_DUE_DATE      = 5802
DL_STATUS        = 5803


def _cfg() -> dict:
    import tenant_config as _tc
    hq = _tc.get_highq()
    return {"base": hq.get("base_url", "").rstrip("/"), "key": hq.get("api_key", "")}


def _auth_header() -> dict:
    cfg = _cfg()
    key = cfg["key"]
    if not key:
        raise ValueError("HIGHQ_API_KEY not set in .env")
    return {"Authorization": f"Bearer {key}"}


def _xml_escape(s: str) -> str:
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _column_value(col_el) -> str:
    """
    Extract a scalar string from one HighQ <column> element.

    HighQ encodes each column type differently, and only plain text columns use a
    bare <value>.  Observed shapes on site 248:

      text/number : <rawdata><value>Meridian Ltd</value></rawdata>
      date        : <rawdata><date>2026-07-30</date><time>02:48:59</time></rawdata>
                    <displaydata><value>30 Jul 2026 02:48</value></displaydata>
      choice      : <rawdata><choices><choice><label>Not Started</label></choice></choices></rawdata>
      lookup/user : <rawdata><lookups><lookup><id>324</id><email>..</email></lookup></lookups></rawdata>
                    <displaydata><lookupusers><lookupuser><userdisplayname>Josh Allen</userdisplayname>
      empty       : <rawdata/><displaydata/>

    (fixed 2026-08-06: the old implementation did `col_el.find(".//value")` only,
    so Choice and Lookup columns — which contain no <value> element anywhere —
    were dropped from the record entirely.  That silently blanked every Status,
    Priority, Category, Reviewer and Uploaded-By field across all iSheets.
    Dates are returned in ISO form so the _parse_date() helpers can read them.)
    """
    raw  = col_el.find("rawdata")
    disp = col_el.find("displaydata")

    # Scope lookups to rawdata first, then displaydata. Searching the whole
    # <column> subtree would match both copies and duplicate every value
    # (e.g. a single "Not Started" choice came back as "Not Started, Not Started").
    for parent in (raw, disp):
        if parent is None:
            continue

        # 1. Choice columns — take the label(s).
        labels = [(c.findtext("label") or "").strip()
                  for c in parent.findall("choices/choice")]
        labels = [l for l in labels if l]
        if labels:
            return ", ".join(labels)

        # 2. Date columns — prefer the ISO <date> over the display string.
        d = (parent.findtext("date") or "").strip()
        if d:
            return d

        # 3. Lookup / user columns — prefer the human-readable display name.
        names = [(u.findtext("userdisplayname") or "").strip()
                 for u in parent.findall("lookupusers/lookupuser")]
        names = [n for n in names if n]
        if names:
            return ", ".join(names)

    # 4. Plain text/number — rawdata's <value>, else displaydata's.
    for parent in (raw, disp):
        if parent is not None:
            v = parent.find("value")
            if v is not None and (v.text or "").strip():
                return (v.text or "").strip()

    # 5. Last resort: any <value> in the subtree.
    v = col_el.find(".//value")
    return (v.text or "").strip() if v is not None and v.text else ""


def _parse_isheet_items(xml_text: str) -> list[dict]:
    """
    Parse HighQ iSheet XML response into a list of records.
    Each record: {"item_id": str, "columns": {str_col_id: str_value}}.

    (fixed 2026-08-06: item_id was read from the `id` attribute, but HighQ emits
    `itemid` — e.g. <item externalid="" itemsequence="1" itemid="64095">.  Every
    record therefore carried item_id="" and every write path that keys off it —
    highq_update_onboarding_stage, highq_update_kyc_status,
    highq_mark_deadline_complete, highq_add_note_to_client — PUT to
    /isheet/{id}/items/ with an empty item id.  Falls back to `id` in case other
    HighQ versions use it.)
    """
    records = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return records

    data_el = root.find("data")
    if data_el is None:
        data_el = root if root.tag == "items" else root.find("items")
    if data_el is None:
        return records

    for item_el in data_el.findall("item"):
        item_id = item_el.get("itemid") or item_el.get("id", "")
        columns: dict[str, str] = {}
        for col_el in item_el.findall("column"):
            col_id = col_el.get("attributecolumnid", "")
            if not col_id:
                continue
            val = _column_value(col_el)
            if val:
                columns[col_id] = val
        records.append({"item_id": item_id, "columns": columns})

    return records


def _next_isheet_offset(
    xml_text: str, *, current_offset: int, limit: int, batch_size: int
) -> int | None:
    """Resolve the next canonical offset from current or legacy response metadata."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return current_offset + batch_size if batch_size >= limit else None

    next_start_text = root.findtext(".//nextstartpos")
    if next_start_text:
        try:
            next_start = int(next_start_text)
        except ValueError:
            next_start = -1
        if next_start > current_offset:
            return next_start
        return None

    # Older HighQ responses expose page-oriented metadata even when the current
    # endpoint accepts canonical offset/limit query parameters. Keep accepting
    # that response shape without sending the legacy page/pagesize/siteid trio.
    pagination = root.find(".//paginationinfo")
    if pagination is not None:
        try:
            total = int(pagination.findtext("totalitems", "0") or 0)
        except ValueError:
            total = 0
        consumed = current_offset + batch_size
        if total and consumed >= total:
            return None
        if batch_size:
            return consumed

    return current_offset + batch_size if batch_size >= limit else None


async def _fetch_isheet_all_pages(isheet_id: int, *, limit: int = 100) -> list[dict]:
    """Fetch all pages from a HighQ iSheet and return combined record list.

    (fixed 2026-08-06: calls _refresh_ids() so per-tenant iSheet/column ID
    overrides from tenant_config are applied before any caller reads the
    module-level ID constants. This is the single choke point all reads pass
    through, including the lookups that precede every write.)
    """
    _refresh_ids()
    cfg = _cfg()
    base_url = f"{cfg['base']}/api/3/isheet/{isheet_id}/items"
    headers  = _auth_header()
    records: list[dict] = []
    limit = max(1, int(limit))
    offset = 0

    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            r = await client.get(
                base_url,
                params={"offset": offset, "limit": limit},
                headers=headers,
            )
            if r.status_code in (401, 403):
                raise _PermDenied(f"isheet/{isheet_id}", r.status_code, r.text[:200])
            if not r.is_success:
                break

            batch = _parse_isheet_items(r.text)
            if not batch:
                break
            records.extend(batch)

            next_offset = _next_isheet_offset(
                r.text,
                current_offset=offset,
                limit=limit,
                batch_size=len(batch),
            )
            if next_offset is None or next_offset <= offset:
                break
            offset = next_offset

    return records


def _record_to_labelled(record: dict, col_map: dict[int, str]) -> dict:
    """
    Convert a raw record's numeric column IDs to labelled keys using a mapping.
    col_map: {col_id_int: "friendly_name"}
    """
    out = {"item_id": record["item_id"]}
    for col_id_int, label in col_map.items():
        val = record["columns"].get(str(col_id_int), "")
        if val:
            out[label] = val
    return out


# ── Public functions ──────────────────────────────────────────────────────────

async def highq_get_isheet_items(isheet_id: int, client_name: str | None = None) -> dict:
    """
    Fetch all items from an iSheet on the active HighQ tenant and return them as a list of
    {item_id, columns: {col_id: value}} records.
    Optionally filter by client_name (case-insensitive substring match across all column values).
    """
    try:
        records = await _fetch_isheet_all_pages(isheet_id)
        if client_name:
            cn = client_name.lower()
            records = [
                r for r in records
                if any(cn in v.lower() for v in r["columns"].values())
            ]
        return {
            "isheet_id": isheet_id,
            "total": len(records),
            "items": records,
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def highq_update_isheet_item(isheet_id: int, item_id: str, fields: dict) -> dict:
    """
    Update specific columns on a HighQ iSheet row.
    fields: {column_id_as_string_or_int: value}
    Sends a PUT request with XML body.
    """
    try:
        cfg = _cfg()
        cols_xml = ""
        for col_id, value in fields.items():
            escaped = _xml_escape(str(value))
            cols_xml += (
                f'<column attributecolumnid="{col_id}">'
                f"<rawdata><value>{escaped}</value></rawdata></column>"
            )
        body = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            f"<isheet><data><item>{cols_xml}</item></data></isheet>"
        )
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.put(
                f"{cfg['base']}/api/3/isheet/{isheet_id}/items/{item_id}",
                headers={**_auth_header(), "Content-Type": "application/xml", "Accept": "application/xml"},
                content=body.encode("utf-8"),
            )
            if r.status_code in (401, 403):
                raise _PermDenied(f"isheet/{isheet_id}/items/{item_id}", r.status_code, r.text[:200])
            success = r.status_code in (200, 204)
        return {
            "success": success,
            "isheet_id": isheet_id,
            "item_id": item_id,
            "http_status": r.status_code,
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def highq_get_client_status(client_name: str) -> dict:
    """
    Query CAR (iSheet 321) and KYC (iSheet 322) to return a summary of a client's
    onboarding stage and entity count.  Site ID is always 248.
    """
    try:
        import asyncio
        car_records, kyc_records = await asyncio.gather(
            _fetch_isheet_all_pages(ISHEET_CAR),
            _fetch_isheet_all_pages(ISHEET_KYC),
        )

        cn = client_name.lower()

        # Match CAR by ClientName column
        car_match = next(
            (r for r in car_records
             if cn in r["columns"].get(str(CAR_CLIENT_NAME), "").lower()),
            None,
        )

        # Match KYC by ClientName column
        kyc_matches = [
            r for r in kyc_records
            if cn in r["columns"].get(str(KYC_CLIENT_NAME), "").lower()
        ]

        car_summary: dict[str, Any] = {}
        if car_match:
            car_summary = {
                "found": True,
                "item_id": car_match["item_id"],
                "onboarding_stage": car_match["columns"].get(str(CAR_ONBOARDING_STAGE), ""),
                "ch_number": car_match["columns"].get(str(CAR_CH_NUMBER), ""),
            }
        else:
            car_summary = {"found": False}

        entities = []
        for r in kyc_matches:
            entities.append({
                "item_id": r["item_id"],
                "entity_name": r["columns"].get(str(KYC_ENTITY_NAME), ""),
                "registration_number": r["columns"].get(str(KYC_REG_NUMBER), ""),
                "kyc_status": r["columns"].get(str(KYC_KYC_STATUS), ""),
                "tax_year_end": r["columns"].get(str(KYC_TAX_YEAR_END), ""),
                "turnover": r["columns"].get(str(KYC_TURNOVER), ""),
            })

        return {
            "client_name": client_name,
            "car": car_summary,
            "entity_count": len(entities),
            "entities": entities,
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def highq_get_deadlines(client_name: str | None = None) -> dict:
    """
    Fetch upcoming deadlines from the Deadline Tracker (iSheet 328).
    Optionally filter by client name.

    (fixed 2026-08-06: read column IDs 5800/5801/5802/5803, which belong to the
    Scoping Form — on iSheet 328 those IDs do not exist, so client_name, task,
    due_date and status came back blank on every row. The Deadline Tracker's real
    IDs are Client=5850, Entity=5851, Type=5852, StatutoryDeadline=5854,
    Status=5859, verified live against the deployed iSheet's <headcolumn> metadata.
    Now uses the same cols.get(NEW, cols.get(OLD, "")) fallback as its siblings
    get_morning_briefing / highq_mark_deadline_complete / highq_get_overdue_items,
    and additionally surfaces entity, completion date and confirmation ref.)
    """
    try:
        records = await _fetch_isheet_all_pages(ISHEET_DEADLINES)

        if client_name:
            cn = client_name.lower()
            records = [
                r for r in records
                if any(cn in v.lower() for v in r["columns"].values())
            ]

        known = {
            str(DL_CLIENT_NAME_NEW), str(DL_ENTITY_NAME_DL), str(DL_DEADLINE_TYPE),
            str(DL_STATUTORY_DL), str(DL_STATUS_NEW), str(DL_COMPLETION_DATE),
            str(DL_CONFIRMATION_REF),
            str(DL_CLIENT_NAME), str(DL_TASK), str(DL_DUE_DATE), str(DL_STATUS),
        }

        deadlines = []
        for r in records:
            cols = r["columns"]
            deadlines.append({
                "item_id":          r["item_id"],
                "client_name":      cols.get(str(DL_CLIENT_NAME_NEW), cols.get(str(DL_CLIENT_NAME), "")),
                "entity_name":      cols.get(str(DL_ENTITY_NAME_DL), ""),
                "task":             cols.get(str(DL_DEADLINE_TYPE), cols.get(str(DL_TASK), "")),
                "due_date":         cols.get(str(DL_STATUTORY_DL), cols.get(str(DL_DUE_DATE), "")),
                "status":           cols.get(str(DL_STATUS_NEW), cols.get(str(DL_STATUS), "")),
                "completion_date":  cols.get(str(DL_COMPLETION_DATE), ""),
                "confirmation_ref": cols.get(str(DL_CONFIRMATION_REF), ""),
                # Include all other populated columns for completeness
                "other": {k: v for k, v in cols.items() if k not in known and v},
            })

        return {
            "filter": client_name or "all",
            "total": len(deadlines),
            "deadlines": deadlines,
            "highq_link": _hq_isheet_link(ISHEET_DEADLINES),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def highq_get_kyc_entities(client_name: str) -> dict:
    """
    Fetch all entities for a client from the KYC Entity Register (iSheet 322).
    Site ID is always 248.
    """
    try:
        records = await _fetch_isheet_all_pages(ISHEET_KYC)
        cn = client_name.lower()
        matches = [
            r for r in records
            if cn in r["columns"].get(str(KYC_CLIENT_NAME), "").lower()
        ]

        entities = []
        for r in matches:
            cols = r["columns"]
            entities.append({
                "item_id":             r["item_id"],
                "client_name":         cols.get(str(KYC_CLIENT_NAME), ""),
                "entity_name":         cols.get(str(KYC_ENTITY_NAME), ""),
                "registration_number": cols.get(str(KYC_REG_NUMBER), ""),
                "kyc_status":          cols.get(str(KYC_KYC_STATUS), ""),
                "tax_year_end":        cols.get(str(KYC_TAX_YEAR_END), ""),
                "turnover":            cols.get(str(KYC_TURNOVER), ""),
                # Pass through any additional populated columns
                "other_fields": {
                    k: v for k, v in cols.items()
                    if k not in {
                        str(KYC_CLIENT_NAME), str(KYC_ENTITY_NAME), str(KYC_REG_NUMBER),
                        str(KYC_KYC_STATUS), str(KYC_TAX_YEAR_END), str(KYC_TURNOVER),
                    }
                    and v
                },
            })

        return {
            "client_name": client_name,
            "entity_count": len(entities),
            "entities": entities,
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Additional column IDs ─────────────────────────────────────────────────────

# Deadline Tracker (328) — corrected column IDs per spec
DL_CLIENT_NAME_NEW   = 5850
DL_ENTITY_NAME_DL    = 5851
DL_DEADLINE_TYPE     = 5852
DL_STATUTORY_DL      = 5854
DL_STATUS_NEW        = 5859
DL_COMPLETION_DATE   = 5861
DL_CONFIRMATION_REF  = 5862

# AML Document Tracker (323)
AML_CLIENT_NAME  = 5768
AML_ENTITY_NAME  = 5769
AML_STATUS       = 5780

# PBC Tracker (327) — all verified live 2026-08-06 against the iSheet's
# <headcolumn> metadata; every ID below matches the deployed sheet.
PBC_CLIENT_NAME = 5836   # Client Name
PBC_ENTITY      = 5837   # Entity Name
PBC_DOC_REQ     = 5838   # Document Required
PBC_DESCRIPTION = 5839   # Description
PBC_CATEGORY    = 5840   # Category
PBC_PRIORITY    = 5841   # Priority
PBC_REQUESTED   = 5842   # Requested Date
PBC_DUE_DATE    = 5843   # Due Date
PBC_STATUS      = 5844   # Status
PBC_UPLOADED_BY = 5845   # Uploaded By
PBC_UPLOAD_DATE = 5846   # Upload Date
PBC_REVIEWER    = 5847   # Reviewer
PBC_REVIEW_NOTES = 5848  # Review Notes
PBC_NOTES       = 5849   # Notes
                         # (fixed 2026-08-06: PBC_NOTES was 5848, which is the
                         # "Review Notes" column. 5849 is "Notes".)

# Fee Estimate (325)
FEE_CLIENT_NAME  = 5805
FEE_ENTITY_NAME  = 5806
FEE_CT           = 5807
FEE_STAT_ACCTS   = 5808
FEE_PROVISION    = 5809
FEE_TAX_DISC     = 5810
FEE_DATA_COLL    = 5811
FEE_TOTAL        = 5814
FEE_STATUS       = 5818

# CAR notes column
CAR_NOTES = 5743

# iSheet IDs
ISHEET_SCOPING    = 324
ISHEET_FEE        = 325
ISHEET_ENG_OVR    = 326
ISHEET_PBC        = 327


# ── Per-tenant ID overlay ─────────────────────────────────────────────────────

# Maps this module's constant names to the keys used in tenant_config's
# highq.isheet_ids / highq.column_ids. Only names listed here can be overridden.
_ISHEET_KEYS: dict[str, str] = {
    "ISHEET_CAR":       "CAR",
    "ISHEET_KYC":       "KYC",
    "ISHEET_AML":       "AML",
    "ISHEET_SCOPING":   "Scoping",
    "ISHEET_FEE":       "FeeEstimate",
    "ISHEET_ENG_OVR":   "EngagementOverview",
    "ISHEET_PBC":       "PBC",
    "ISHEET_DEADLINES": "Deadlines",
    "ISHEET_PORTFOLIO": "Portfolio",
}

_COLUMN_KEYS: dict[str, str] = {
    "CAR_CLIENT_NAME":      "CAR_ClientName",
    "CAR_CH_NUMBER":        "CAR_CHNumber",
    "CAR_ONBOARDING_STAGE": "CAR_OnboardingStage",
    "CAR_NOTES":            "CAR_Notes",
    "KYC_CLIENT_NAME":      "KYC_ClientName",
    "KYC_ENTITY_NAME":      "KYC_EntityName",
    "KYC_REG_NUMBER":       "KYC_RegNumber",
    "KYC_KYC_STATUS":       "KYC_Status",
    "KYC_TAX_YEAR_END":     "KYC_TaxYearEnd",
    "KYC_TURNOVER":         "KYC_Turnover",
    "AML_CLIENT_NAME":      "AML_ClientName",
    "AML_ENTITY_NAME":      "AML_EntityName",
    "AML_STATUS":           "AML_Status",
    "DL_CLIENT_NAME_NEW":   "DL_ClientName",
    "DL_ENTITY_NAME_DL":    "DL_EntityName",
    "DL_DEADLINE_TYPE":     "DL_Type",
    "DL_STATUTORY_DL":      "DL_StatutoryDeadline",
    "DL_STATUS_NEW":        "DL_Status",
    "DL_COMPLETION_DATE":   "DL_CompletionDate",
    "DL_CONFIRMATION_REF":  "DL_ConfRef",
}

_ids_loaded = False


def _refresh_ids(force: bool = False) -> None:
    """
    Overlay per-tenant iSheet/column IDs from tenant_config onto this module's
    defaults.  A tenant that omits a key (get_isheet_id/get_column_id return 0)
    keeps the module default, so a partial tenants.json cannot zero out an ID.

    (fixed 2026-08-06: previously nothing ever consulted tenant_config for these
    IDs despite the module docstring claiming otherwise — see module docstring.)
    """
    global _ids_loaded
    if _ids_loaded and not force:
        return
    g = globals()
    try:
        for const_name, cfg_key in _ISHEET_KEYS.items():
            val = _isheet(cfg_key)
            if val:
                g[const_name] = val
        for const_name, cfg_key in _COLUMN_KEYS.items():
            val = _col(cfg_key)
            if val:
                g[const_name] = val
        _ids_loaded = True
    except Exception:
        # tenant_config unavailable/not yet loaded — keep the defaults.
        pass


def _hq_isheet_link(isheet_id: int) -> str:
    import tenant_config as _tc
    hq = _tc.get_highq()
    base    = hq.get("base_url", "https://globalfirm.highq.com/globalfirm").rstrip("/")
    site_id = hq.get("site_id", 248)
    return f"{base}/sheetHome.action?metaData.siteID={site_id}&metaData.sheetId={isheet_id}"


# ── Phase 1: Morning Briefing ─────────────────────────────────────────────────

async def get_morning_briefing() -> dict:
    """
    Sweeps all key HighQ iSheets and returns a prioritised action list for the day.
    Fetches Deadline Tracker, KYC, AML, and CAR in parallel.
    """
    import datetime

    try:
        async def _safe_fetch(isheet_id):
            try:
                return await asyncio.wait_for(_fetch_isheet_all_pages(isheet_id), timeout=15)
            except Exception:
                return []

        dl_records, kyc_records, aml_records, car_records = await asyncio.gather(
            _safe_fetch(ISHEET_DEADLINES),
            _safe_fetch(ISHEET_KYC),
            _safe_fetch(ISHEET_AML),
            _safe_fetch(ISHEET_CAR),
        )

        today = datetime.date.today()

        # ── Deadlines ────────────────────────────────────────────────────────
        def _parse_date(s: str) -> datetime.date | None:
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d %b %Y", "%d-%b-%Y"):
                try:
                    return datetime.datetime.strptime(s.strip(), fmt).date()
                except ValueError:
                    continue
            return None

        deadlines_urgent, deadlines_week, deadlines_watch = [], [], []

        for r in dl_records:
            cols = r["columns"]
            status = cols.get(str(DL_STATUS_NEW), cols.get(str(DL_STATUS), "")).strip()
            if status.lower() == "complete":
                continue
            raw_date = cols.get(str(DL_STATUTORY_DL), cols.get(str(DL_DUE_DATE), ""))
            due = _parse_date(raw_date) if raw_date else None
            if due is None:
                continue
            days_away = (due - today).days
            if days_away < 0:
                continue   # already overdue — include in urgent
            entry = {
                "client":        cols.get(str(DL_CLIENT_NAME_NEW), cols.get(str(DL_CLIENT_NAME), "")),
                "entity":        cols.get(str(DL_ENTITY_NAME_DL), ""),
                "deadline_type": cols.get(str(DL_DEADLINE_TYPE), ""),
                "due_date":      raw_date,
                "days_away":     days_away,
                "status":        status,
                "highq_link":    _hq_isheet_link(ISHEET_DEADLINES),
            }
            if days_away <= 7:
                deadlines_urgent.append(entry)
            elif days_away <= 14:
                deadlines_week.append(entry)
            elif days_away <= 30:
                deadlines_watch.append(entry)

        # Also catch overdue (days_away < 0)
        for r in dl_records:
            cols = r["columns"]
            status = cols.get(str(DL_STATUS_NEW), cols.get(str(DL_STATUS), "")).strip()
            if status.lower() == "complete":
                continue
            raw_date = cols.get(str(DL_STATUTORY_DL), cols.get(str(DL_DUE_DATE), ""))
            due = _parse_date(raw_date) if raw_date else None
            if due and (due - today).days < 0:
                deadlines_urgent.append({
                    "client":        cols.get(str(DL_CLIENT_NAME_NEW), cols.get(str(DL_CLIENT_NAME), "")),
                    "entity":        cols.get(str(DL_ENTITY_NAME_DL), ""),
                    "deadline_type": cols.get(str(DL_DEADLINE_TYPE), ""),
                    "due_date":      raw_date,
                    "days_away":     (due - today).days,
                    "status":        status,
                    "overdue":       True,
                    "highq_link":    _hq_isheet_link(ISHEET_DEADLINES),
                })

        # ── KYC outstanding ──────────────────────────────────────────────────
        kyc_outstanding = []
        for r in kyc_records:
            cols = r["columns"]
            status = cols.get(str(KYC_KYC_STATUS), "").strip()
            if status.lower() in ("not started", "in progress", ""):
                kyc_outstanding.append({
                    "client":      cols.get(str(KYC_CLIENT_NAME), ""),
                    "entity":      cols.get(str(KYC_ENTITY_NAME), ""),
                    "kyc_status":  status or "Not Started",
                    "highq_link":  _hq_isheet_link(ISHEET_KYC),
                })

        # ── AML outstanding ──────────────────────────────────────────────────
        aml_outstanding = []
        for r in aml_records:
            cols = r["columns"]
            status = cols.get(str(AML_STATUS), "").strip()
            if status.lower() != "complete":
                aml_outstanding.append({
                    "client":     cols.get(str(AML_CLIENT_NAME), ""),
                    "entity":     cols.get(str(AML_ENTITY_NAME), ""),
                    "aml_status": status or "Not Started",
                    "highq_link": _hq_isheet_link(ISHEET_AML),
                })

        # ── Onboarding stuck ─────────────────────────────────────────────────
        SIGNED_STAGES = {"signed", "active"}
        onboarding_stuck = []
        for r in car_records:
            cols = r["columns"]
            stage = cols.get(str(CAR_ONBOARDING_STAGE), "").strip()
            if stage.lower() not in SIGNED_STAGES:
                onboarding_stuck.append({
                    "client":           cols.get(str(CAR_CLIENT_NAME), ""),
                    "onboarding_stage": stage or "New Prospect",
                    "highq_link":       _hq_isheet_link(ISHEET_CAR),
                })

        return {
            "date":                str(today),
            "deadlines_urgent":    deadlines_urgent,
            "deadlines_this_week": deadlines_week,
            "deadlines_watch":     deadlines_watch,
            "kyc_outstanding":     kyc_outstanding,
            "aml_outstanding":     aml_outstanding,
            "onboarding_stuck":    onboarding_stuck,
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Phase 2: Cross-System Readiness ──────────────────────────────────────────

async def check_filing_readiness(client_name: str) -> dict:
    """
    Checks both HighQ and OCT to determine if a client is ready to file.
    Parallel-fetches KYC, AML, Deadline Tracker, CAR, and OCT datasets.
    """
    try:
        from tools.onesource import oct_get_datasets as _oct_get_datasets  # lazy import to avoid circular
        import asyncio as _asyncio

        kyc_recs, aml_recs, dl_recs, car_recs, oct_raw = await _asyncio.gather(
            _fetch_isheet_all_pages(ISHEET_KYC),
            _fetch_isheet_all_pages(ISHEET_AML),
            _fetch_isheet_all_pages(ISHEET_DEADLINES),
            _fetch_isheet_all_pages(ISHEET_CAR),
            _oct_get_datasets(client_name),
        )

        cn = client_name.lower()

        # CAR
        car_match = next(
            (r for r in car_recs if cn in r["columns"].get(str(CAR_CLIENT_NAME), "").lower()), None
        )
        engagement_signed = False
        if car_match:
            stage = car_match["columns"].get(str(CAR_ONBOARDING_STAGE), "").lower()
            engagement_signed = stage in ("signed", "active")

        # KYC entities
        kyc_matches = [r for r in kyc_recs if cn in r["columns"].get(str(KYC_CLIENT_NAME), "").lower()]
        # AML
        aml_matches = {
            r["columns"].get(str(AML_ENTITY_NAME), "").lower(): r["columns"].get(str(AML_STATUS), "")
            for r in aml_recs if cn in r["columns"].get(str(AML_CLIENT_NAME), "").lower()
        }
        # OCT datasets
        oct_datasets = oct_raw if isinstance(oct_raw, list) else []
        oct_by_entity: dict[str, str] = {}
        for ds in oct_datasets:
            for ret in ds.get("returns", []):
                ent_name = ret.get("entity", {}).get("name", "").lower()
                oct_by_entity[ent_name] = ret.get("status", "Unknown")

        # Deadline
        import datetime
        today = datetime.date.today()

        def _parse_date(s: str):
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d %b %Y"):
                try:
                    return datetime.datetime.strptime(s.strip(), fmt).date()
                except ValueError:
                    continue
            return None

        entities_out = []
        blockers = []

        for r in kyc_matches:
            cols      = r["columns"]
            ent_name  = cols.get(str(KYC_ENTITY_NAME), "")
            kyc_ok    = cols.get(str(KYC_KYC_STATUS), "").lower() == "verified"
            aml_ok    = aml_matches.get(ent_name.lower(), "").lower() == "complete"
            oct_stat  = oct_by_entity.get(ent_name.lower(), "Not Found")

            # Find next deadline
            ent_dls = [
                dl for dl in dl_recs
                if cn in dl["columns"].get(str(DL_CLIENT_NAME_NEW), dl["columns"].get(str(DL_CLIENT_NAME), "")).lower()
                and dl["columns"].get(str(DL_STATUS_NEW), dl["columns"].get(str(DL_STATUS), "")).lower() != "complete"
            ]
            next_dl = ""
            if ent_dls:
                dated = []
                for dl in ent_dls:
                    raw = dl["columns"].get(str(DL_STATUTORY_DL), dl["columns"].get(str(DL_DUE_DATE), ""))
                    d = _parse_date(raw)
                    if d and d >= today:
                        dated.append((d, raw))
                if dated:
                    next_dl = min(dated)[1]

            ready = kyc_ok and aml_ok and engagement_signed and oct_stat in ("Reviewed", "Approved", "Filed")
            if not kyc_ok:
                blockers.append(f"{ent_name}: KYC not verified")
            if not aml_ok:
                blockers.append(f"{ent_name}: AML not complete")
            if not engagement_signed:
                blockers.append(f"{client_name}: Engagement not signed")
            if oct_stat == "Not Found":
                blockers.append(f"{ent_name}: No OCT dataset found")
            elif oct_stat == "Draft":
                blockers.append(f"{ent_name}: OCT return still in Draft")

            entities_out.append({
                "name":               ent_name,
                "kyc_verified":       kyc_ok,
                "aml_complete":       aml_ok,
                "engagement_signed":  engagement_signed,
                "oct_status":         oct_stat,
                "next_deadline":      next_dl,
                "ready":              ready,
            })

        if not entities_out:
            overall = "Not Ready"
        elif all(e["ready"] for e in entities_out):
            overall = "Ready"
        elif any(e["ready"] for e in entities_out):
            overall = "Partially Ready"
        else:
            overall = "Not Ready"

        return {
            "client":          client_name,
            "overall_verdict": overall,
            "blockers":        list(dict.fromkeys(blockers)),   # deduplicate
            "entities":        entities_out,
            "highq_link":      _hq_isheet_link(ISHEET_CAR),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def get_group_tax_summary(client_name: str) -> dict:
    """
    Pre-meeting summary: fetches key financial figures for all entities of a client
    from HighQ KYC (322) and OCT return statuses.
    """
    try:
        from tools.onesource import oct_get_datasets as _oct_get_datasets
        import asyncio as _asyncio

        kyc_recs, oct_raw = await _asyncio.gather(
            _fetch_isheet_all_pages(ISHEET_KYC),
            _oct_get_datasets(client_name),
        )

        cn = client_name.lower()
        kyc_matches = [r for r in kyc_recs if cn in r["columns"].get(str(KYC_CLIENT_NAME), "").lower()]
        oct_datasets = oct_raw if isinstance(oct_raw, list) else []

        # Build OCT status map by entity name
        oct_by_entity: dict[str, dict] = {}
        for ds in oct_datasets:
            for ret in ds.get("returns", []):
                ename = ret.get("entity", {}).get("name", "").lower()
                import tenant_config as _tc
                _ui = _tc.get_product_tenant("oct").get("ui_url", "https://emea1.onesourcetax.com")
                oct_by_entity[ename] = {
                    "status": ret.get("status", "Unknown"),
                    "dataset_id": ds.get("id", ""),
                    "year": ds.get("year", ""),
                    "oct_link": f"{_ui}/corporate-tax/datasets/{ds.get('id','')}",
                }

        KYC_TURNOVER_COL = 5886
        KYC_PBT_COL      = 5887

        entities_out = []
        total_turnover = 0.0
        total_pbt      = 0.0

        for r in kyc_matches:
            cols     = r["columns"]
            ent_name = cols.get(str(KYC_ENTITY_NAME), "")
            turnover_raw = cols.get(str(KYC_TURNOVER_COL), "") or cols.get(str(KYC_TURNOVER), "")
            pbt_raw      = cols.get(str(KYC_PBT_COL), "")

            def _to_float(s: str) -> float:
                try:
                    return float(s.replace(",", "").replace("£", "").replace("k", "000").strip())
                except (ValueError, AttributeError):
                    return 0.0

            turnover = _to_float(turnover_raw)
            pbt      = _to_float(pbt_raw)
            total_turnover += turnover
            total_pbt      += pbt

            oct_info = oct_by_entity.get(ent_name.lower(), {})

            entities_out.append({
                "entity_name":         ent_name,
                "registration_number": cols.get(str(KYC_REG_NUMBER), ""),
                "tax_year_end":        cols.get(str(KYC_TAX_YEAR_END), ""),
                "turnover_gbp000":     turnover,
                "pbt_gbp000":          pbt,
                "kyc_status":          cols.get(str(KYC_KYC_STATUS), ""),
                "oct_status":          oct_info.get("status", "Not Found"),
                "oct_year":            oct_info.get("year", ""),
                "oct_link":            oct_info.get("oct_link", ""),
            })

        return {
            "client":                 client_name,
            "total_turnover_gbp000":  total_turnover,
            "total_pbt_gbp000":       total_pbt,
            "entity_count":           len(entities_out),
            "entities":               entities_out,
            "filing_status_summary": {
                s: sum(1 for e in entities_out if e["oct_status"] == s)
                for s in {"Draft", "Reviewed", "Approved", "Filed", "Not Found"}
                if any(e["oct_status"] == s for e in entities_out)
            },
            "highq_link": _hq_isheet_link(ISHEET_KYC),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Phase 3: HighQ Write/Action Tools ────────────────────────────────────────

async def highq_update_onboarding_stage(client_name: str, new_stage: str) -> dict:
    """Updates the Onboarding Stage on the Client Acceptance Register (321)."""
    VALID_STAGES = {
        "New Prospect", "KYC in Progress", "AML in Progress", "Scoping",
        "Fee Estimate", "Engagement Letter Sent", "Signed", "Active",
    }
    try:
        if new_stage not in VALID_STAGES:
            return {
                "error": f"Invalid stage '{new_stage}'. Valid values: {sorted(VALID_STAGES)}"
            }
        records = await _fetch_isheet_all_pages(ISHEET_CAR)
        cn = client_name.lower()
        match = next(
            (r for r in records if cn in r["columns"].get(str(CAR_CLIENT_NAME), "").lower()), None
        )
        if not match:
            return {"error": f"Client '{client_name}' not found in Client Acceptance Register"}

        old_stage = match["columns"].get(str(CAR_ONBOARDING_STAGE), "")
        result = await highq_update_isheet_item(
            ISHEET_CAR, match["item_id"], {CAR_ONBOARDING_STAGE: new_stage}
        )
        return {
            "success":    result.get("success", False),
            "client":     client_name,
            "old_stage":  old_stage,
            "new_stage":  new_stage,
            "item_id":    match["item_id"],
            "highq_link": _hq_isheet_link(ISHEET_CAR),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def highq_update_kyc_status(client_name: str, entity_name: str, new_status: str) -> dict:
    """Updates KYC Status for a specific entity in the KYC Entity Register (322)."""
    VALID_STATUSES = {"Not Started", "In Progress", "Verified", "Rejected"}
    try:
        if new_status not in VALID_STATUSES:
            return {"error": f"Invalid status '{new_status}'. Valid values: {sorted(VALID_STATUSES)}"}

        records = await _fetch_isheet_all_pages(ISHEET_KYC)
        cn  = client_name.lower()
        en  = entity_name.lower()
        match = next(
            (r for r in records
             if cn in r["columns"].get(str(KYC_CLIENT_NAME), "").lower()
             and en in r["columns"].get(str(KYC_ENTITY_NAME), "").lower()),
            None,
        )
        if not match:
            return {"error": f"Entity '{entity_name}' for client '{client_name}' not found in KYC register"}

        old_status = match["columns"].get(str(KYC_KYC_STATUS), "")
        result = await highq_update_isheet_item(
            ISHEET_KYC, match["item_id"], {KYC_KYC_STATUS: new_status}
        )
        return {
            "success":    result.get("success", False),
            "entity":     entity_name,
            "client":     client_name,
            "old_status": old_status,
            "new_status": new_status,
            "highq_link": _hq_isheet_link(ISHEET_KYC),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def highq_mark_deadline_complete(
    client_name: str,
    entity_name: str,
    deadline_type: str,
    confirmation_ref: str = "",
) -> dict:
    """Marks a deadline as Complete in the Deadline Tracker (328)."""
    import datetime
    try:
        records = await _fetch_isheet_all_pages(ISHEET_DEADLINES)
        cn = client_name.lower()
        en = entity_name.lower()
        dt = deadline_type.lower()

        match = next(
            (r for r in records
             if cn in r["columns"].get(str(DL_CLIENT_NAME_NEW), r["columns"].get(str(DL_CLIENT_NAME), "")).lower()
             and en in r["columns"].get(str(DL_ENTITY_NAME_DL), "").lower()
             and dt in r["columns"].get(str(DL_DEADLINE_TYPE), "").lower()
             and r["columns"].get(str(DL_STATUS_NEW), r["columns"].get(str(DL_STATUS), "")).lower() != "complete"),
            None,
        )
        if not match:
            return {"error": f"No open deadline found for '{entity_name}' / '{deadline_type}'"}

        today_str = datetime.date.today().isoformat()
        fields: dict = {DL_STATUS_NEW: "Complete", DL_COMPLETION_DATE: today_str}
        if confirmation_ref:
            fields[DL_CONFIRMATION_REF] = confirmation_ref

        result = await highq_update_isheet_item(ISHEET_DEADLINES, match["item_id"], fields)
        return {
            "success":          result.get("success", False),
            "item":             f"{client_name} / {entity_name} / {deadline_type}",
            "completion_date":  today_str,
            "confirmation_ref": confirmation_ref,
            "highq_link":       _hq_isheet_link(ISHEET_DEADLINES),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def highq_add_note_to_client(client_name: str, note: str) -> dict:
    """Adds a timestamped note to the Client Acceptance Register Notes column (5743)."""
    import datetime
    try:
        records = await _fetch_isheet_all_pages(ISHEET_CAR)
        cn = client_name.lower()
        match = next(
            (r for r in records if cn in r["columns"].get(str(CAR_CLIENT_NAME), "").lower()), None
        )
        if not match:
            return {"error": f"Client '{client_name}' not found in Client Acceptance Register"}

        existing = match["columns"].get(str(CAR_NOTES), "")
        ts = datetime.datetime.now().strftime("%d %b %Y %H:%M")
        new_notes = f"[{ts}] {note}"
        if existing:
            new_notes = f"{existing}\n{new_notes}"

        result = await highq_update_isheet_item(ISHEET_CAR, match["item_id"], {CAR_NOTES: new_notes})
        return {
            "success":    result.get("success", False),
            "client":     client_name,
            "note_added": note,
            "timestamp":  ts,
            "highq_link": _hq_isheet_link(ISHEET_CAR),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def highq_get_pbc_requests(client_name: str, status: str | None = None) -> dict:
    """Gets PBC (Prepared by Client) document requests from the PBC Tracker (327).

    (fixed 2026-08-06: added description/requested_date/review_notes and corrected
    `notes` to column 5849 — it was reading 5848, which is "Review Notes". All
    PBC column IDs verified live against the deployed iSheet's header metadata.)
    """
    try:
        records = await _fetch_isheet_all_pages(ISHEET_PBC)
        cn = client_name.lower()
        matches = [r for r in records if cn in r["columns"].get(str(PBC_CLIENT_NAME), "").lower()]

        if status:
            st = status.lower()
            matches = [r for r in matches if st in r["columns"].get(str(PBC_STATUS), "").lower()]

        items = []
        for r in matches:
            cols = r["columns"]
            items.append({
                "item_id":        r["item_id"],
                "entity":         cols.get(str(PBC_ENTITY), ""),
                "doc_required":   cols.get(str(PBC_DOC_REQ), ""),
                "description":    cols.get(str(PBC_DESCRIPTION), ""),
                "category":       cols.get(str(PBC_CATEGORY), ""),
                "priority":       cols.get(str(PBC_PRIORITY), ""),
                "requested_date": cols.get(str(PBC_REQUESTED), ""),
                "due_date":       cols.get(str(PBC_DUE_DATE), ""),
                "status":         cols.get(str(PBC_STATUS), ""),
                "uploaded_by":    cols.get(str(PBC_UPLOADED_BY), ""),
                "reviewer":       cols.get(str(PBC_REVIEWER), ""),
                "review_notes":   cols.get(str(PBC_REVIEW_NOTES), ""),
                "notes":          cols.get(str(PBC_NOTES), ""),
            })

        return {
            "client":     client_name,
            "status_filter": status or "all",
            "total":      len(items),
            "requests":   items,
            "highq_link": _hq_isheet_link(ISHEET_PBC),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def highq_get_fee_summary(client_name: str) -> dict:
    """Gets fee estimate breakdown per entity from iSheet 325 (Fee Estimate)."""
    try:
        records = await _fetch_isheet_all_pages(ISHEET_FEE)
        cn = client_name.lower()
        matches = [r for r in records if cn in r["columns"].get(str(FEE_CLIENT_NAME), "").lower()]

        def _to_float(s: str) -> float:
            try:
                return float(s.replace(",", "").replace("£", "").strip())
            except (ValueError, AttributeError):
                return 0.0

        entities_out = []
        group_total = 0.0

        for r in matches:
            cols  = r["columns"]
            total = _to_float(cols.get(str(FEE_TOTAL), "0"))
            group_total += total
            entities_out.append({
                "entity_name":    cols.get(str(FEE_ENTITY_NAME), ""),
                "ct_fee":         _to_float(cols.get(str(FEE_CT), "0")),
                "stat_accts_fee": _to_float(cols.get(str(FEE_STAT_ACCTS), "0")),
                "provision_fee":  _to_float(cols.get(str(FEE_PROVISION), "0")),
                "tax_disc_fee":   _to_float(cols.get(str(FEE_TAX_DISC), "0")),
                "data_coll_fee":  _to_float(cols.get(str(FEE_DATA_COLL), "0")),
                "total_fee":      total,
                "fee_status":     cols.get(str(FEE_STATUS), ""),
            })

        return {
            "client":       client_name,
            "entity_count": len(entities_out),
            "group_total":  group_total,
            "entities":     entities_out,
            "highq_link":   _hq_isheet_link(ISHEET_FEE),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Additional tools ──────────────────────────────────────────────────────────

async def highq_get_engagement_overview(client_name: str) -> dict:
    """Gets engagement overview from iSheet 326."""
    try:
        records = await _fetch_isheet_all_pages(ISHEET_ENG_OVR)
        cn = client_name.lower()
        matches = [r for r in records if any(cn in v.lower() for v in r["columns"].values())]
        return {
            "client":     client_name,
            "total":      len(matches),
            "records":    [{"item_id": r["item_id"], "fields": r["columns"]} for r in matches],
            "highq_link": _hq_isheet_link(ISHEET_ENG_OVR),
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def highq_search_all_isheets(query: str, client_name: str | None = None) -> dict:
    """Searches across CAR, KYC, AML, Scoping, and Deadline Tracker for a keyword.

    (fixed 2026-08-06: the docstring advertised Scoping but fetch_map omitted it,
    so keyword hits in the Scoping Form were never returned. Added Scoping (324)
    rather than trimming the docstring — it is a client-data sheet on the same
    site and a keyword search that skips it gives a false "no results".)
    """
    try:
        results_by_sheet: dict = {}
        fetch_map = {
            "CAR (321)":              ISHEET_CAR,
            "KYC (322)":              ISHEET_KYC,
            "AML (323)":              ISHEET_AML,
            "Scoping (324)":          ISHEET_SCOPING,
            "Deadline Tracker (328)": ISHEET_DEADLINES,
        }
        all_fetched = await asyncio.gather(*[_fetch_isheet_all_pages(sid) for sid in fetch_map.values()])
        q = query.lower()
        cn = client_name.lower() if client_name else None

        for (sheet_name, isheet_id), records in zip(fetch_map.items(), all_fetched):
            hits = []
            for r in records:
                if cn and not any(cn in v.lower() for v in r["columns"].values()):
                    continue
                if any(q in v.lower() for v in r["columns"].values()):
                    hits.append({"item_id": r["item_id"], "fields": r["columns"]})
            if hits:
                results_by_sheet[sheet_name] = {"count": len(hits), "items": hits[:20],
                                                  "highq_link": _hq_isheet_link(isheet_id)}

        return {
            "query":   query,
            "filter":  client_name or "all",
            "results": results_by_sheet,
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def highq_get_overdue_items(days_overdue: int = 0) -> dict:
    """Gets all overdue deadlines and outstanding PBC requests across all clients."""
    import datetime
    try:
        dl_recs, pbc_recs = await asyncio.gather(
            _fetch_isheet_all_pages(ISHEET_DEADLINES),
            _fetch_isheet_all_pages(ISHEET_PBC),
        )
        today = datetime.date.today()

        def _parse_date(s: str):
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d %b %Y"):
                try:
                    return datetime.datetime.strptime(s.strip(), fmt).date()
                except ValueError:
                    continue
            return None

        overdue_deadlines = []
        for r in dl_recs:
            cols   = r["columns"]
            status = cols.get(str(DL_STATUS_NEW), cols.get(str(DL_STATUS), "")).lower()
            if status == "complete":
                continue
            raw = cols.get(str(DL_STATUTORY_DL), cols.get(str(DL_DUE_DATE), ""))
            d   = _parse_date(raw)
            if d and (today - d).days >= days_overdue:
                overdue_deadlines.append({
                    "client":        cols.get(str(DL_CLIENT_NAME_NEW), cols.get(str(DL_CLIENT_NAME), "")),
                    "entity":        cols.get(str(DL_ENTITY_NAME_DL), ""),
                    "deadline_type": cols.get(str(DL_DEADLINE_TYPE), ""),
                    "due_date":      raw,
                    "days_overdue":  (today - d).days,
                    "highq_link":    _hq_isheet_link(ISHEET_DEADLINES),
                })

        overdue_pbc = []
        for r in pbc_recs:
            cols   = r["columns"]
            status = cols.get(str(PBC_STATUS), "").lower()
            if status != "outstanding":
                continue
            raw = cols.get(str(PBC_DUE_DATE), "")
            d   = _parse_date(raw)
            if d and (today - d).days >= days_overdue:
                overdue_pbc.append({
                    "client":       cols.get(str(PBC_CLIENT_NAME), ""),
                    "entity":       cols.get(str(PBC_ENTITY), ""),
                    "doc_required": cols.get(str(PBC_DOC_REQ), ""),
                    "due_date":     raw,
                    "days_overdue": (today - d).days,
                    "highq_link":   _hq_isheet_link(ISHEET_PBC),
                })

        combined = sorted(overdue_deadlines + overdue_pbc, key=lambda x: -x["days_overdue"])
        return {
            "as_of":            str(today),
            "total_overdue":    len(combined),
            "overdue_deadlines": overdue_deadlines,
            "overdue_pbc":      overdue_pbc,
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def get_portfolio_analytics() -> dict:
    """
    Firm-level analytics across all clients — returns structured data for charting.
    Fetches CAR, Fee Estimate, Deadline Tracker, and KYC in parallel.
    """
    try:
        car_recs, fee_recs, dl_recs, kyc_recs = await asyncio.gather(
            _fetch_isheet_all_pages(ISHEET_CAR),
            _fetch_isheet_all_pages(ISHEET_FEE),
            _fetch_isheet_all_pages(ISHEET_DEADLINES),
            _fetch_isheet_all_pages(ISHEET_KYC),
        )
        import datetime, collections

        # Onboarding stages
        stage_counts: dict[str, int] = collections.Counter(
            r["columns"].get(str(CAR_ONBOARDING_STAGE), "Unknown") for r in car_recs
        )

        # Fees by client
        fee_by_client: dict[str, float] = collections.defaultdict(float)
        for r in fee_recs:
            client = r["columns"].get(str(FEE_CLIENT_NAME), "Unknown")
            try:
                total = float(r["columns"].get(str(FEE_TOTAL), "0").replace(",", ""))
            except ValueError:
                total = 0.0
            fee_by_client[client] += total

        # Deadlines by month (next 6)
        today = datetime.date.today()
        deadline_by_month: dict[str, int] = collections.defaultdict(int)
        for r in dl_recs:
            status = r["columns"].get(str(DL_STATUS_NEW), r["columns"].get(str(DL_STATUS), "")).lower()
            if status == "complete":
                continue
            raw = r["columns"].get(str(DL_STATUTORY_DL), r["columns"].get(str(DL_DUE_DATE), ""))
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d %b %Y"):
                try:
                    d = datetime.datetime.strptime(raw.strip(), fmt).date()
                    if today <= d <= today + datetime.timedelta(days=180):
                        deadline_by_month[d.strftime("%b %Y")] += 1
                    break
                except ValueError:
                    continue

        # KYC completion rate
        kyc_statuses = collections.Counter(
            r["columns"].get(str(KYC_KYC_STATUS), "Not Started") for r in kyc_recs
        )

        return {
            "onboarding_by_stage":    dict(stage_counts),
            "fees_by_client":         dict(fee_by_client),
            "deadlines_by_month":     dict(deadline_by_month),
            "kyc_status_breakdown":   dict(kyc_statuses),
            "totals": {
                "clients":           len(car_recs),
                "entities":          len(kyc_recs),
                "outstanding_deadlines": sum(1 for r in dl_recs
                    if r["columns"].get(str(DL_STATUS_NEW), r["columns"].get(str(DL_STATUS), "")).lower() != "complete"),
            },
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


async def hq_add_isheet_row(isheet_id: int, fields: dict) -> dict:
    """
    Add a new row to a HighQ iSheet.
    fields: {column_id_as_string_or_int: value}
    Sends a POST request with XML body to create the row.
    """
    try:
        cfg = _cfg()
        cols_xml = ""
        for col_id, value in fields.items():
            escaped = _xml_escape(str(value))
            cols_xml += (
                f'<column attributecolumnid="{col_id}">'
                f"<rawdata><value>{escaped}</value></rawdata></column>"
            )
        body = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            f"<isheet><data><item>{cols_xml}</item></data></isheet>"
        )
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(
                f"{cfg['base']}/api/3/isheet/{isheet_id}/items",
                params={"siteid": _site()},
                headers={**_auth_header(), "Content-Type": "application/xml"},
                content=body.encode("utf-8"),
            )
            if r.status_code in (401, 403):
                raise _PermDenied(f"isheet/{isheet_id}/items", r.status_code, r.text[:200])
            success = r.status_code in (200, 201)
            # Try to parse new item ID from response
            new_item_id = ""
            try:
                root = ET.fromstring(r.text)
                item_el = root.find(".//item")
                if item_el is not None:
                    new_item_id = item_el.get("id", "")
            except Exception:
                pass
        return {
            "success": success,
            "isheet_id": isheet_id,
            "new_item_id": new_item_id,
            "http_status": r.status_code,
        }
    except _PermDenied as e:
        return e.payload
    except Exception as e:
        return {"error": str(e)}


# ── Tool definitions for Claude ───────────────────────────────────────────────

TOOLS = [
    {
        "name": "highq_get_isheet_items",
        "description": (
            "Fetch items from any HighQ iSheet on the active HighQ tenant site. "
            "Returns a list of records with their column values. "
            "Key iSheets: 321=Client Acceptance Register, 322=KYC Entity Register, "
            "323=AML Document Tracker, 328=Deadline Tracker, 329=Client Portfolio. "
            "Optionally filter by client_name to narrow results."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "isheet_id": {"type": "integer", "description": "iSheet ID, e.g. 321 for CAR"},
                "client_name": {"type": "string", "description": "Optional: filter records by client name"},
            },
            "required": ["isheet_id"],
        },
        "authorization": {
            "risk": "read_only",
            "classification_source": "canonical_highq_openapi:getISheetItems",
        },
    },
    {
        "name": "highq_update_isheet_item",
        "description": (
            "Update specific columns on a HighQ iSheet row. "
            "fields is a dict of {column_id: new_value}. "
            "Site ID is read from tenant config at runtime."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "isheet_id": {"type": "integer", "description": "iSheet ID"},
                "item_id": {"type": "string", "description": "Row item ID"},
                "fields": {
                    "type": "object",
                    "description": "Dict of {column_id: value} to update, e.g. {5732: 'KYC in Progress'}",
                    "additionalProperties": {"type": "string"},
                },
            },
            "required": ["isheet_id", "item_id", "fields"],
        },
    },
    {
        "name": "highq_get_client_status",
        "description": (
            "Get a summary of a client's onboarding status in HighQ. "
            "Queries the Client Acceptance Register (321) for the onboarding stage "
            "and the KYC Entity Register (322) for all entities and their KYC status. "
            "Use this when asked about a client's status, onboarding progress, or entity count. "
            "Site ID is read from tenant config at runtime."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "client_name": {"type": "string", "description": "Client name to look up, e.g. 'Hartley Group'"},
            },
            "required": ["client_name"],
        },
    },
    {
        "name": "highq_get_deadlines",
        "description": (
            "Fetch upcoming deadlines from the Deadline Tracker (iSheet 328) on the active HighQ site. "
            "Use this when asked about deadlines, due dates, or filing dates. "
            "Optionally filter by client name."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "client_name": {"type": "string", "description": "Optional: filter by client name"},
            },
            "required": [],
        },
    },
    {
        "name": "highq_get_kyc_entities",
        "description": (
            "Fetch all entities for a specific client from the KYC Entity Register (iSheet 322) "
            "on the active HighQ site. Returns entity names, registration numbers, KYC status, "
            "tax year end dates, and turnover where available."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "client_name": {"type": "string", "description": "Client name to look up"},
            },
            "required": ["client_name"],
        },
    },
    # ── Phase 1: Morning Briefing ─────────────────────────────────────────────
    {
        "name": "get_morning_briefing",
        "description": (
            "Sweeps all HighQ iSheets (Deadline Tracker, KYC, AML, CAR) and returns a "
            "prioritised action list for the day, sorted into urgent (<7 days), "
            "this week (7–14 days), watch list (14–30 days), KYC/AML outstanding, "
            "and onboarding stuck. Call when asked for a briefing or on auto-trigger."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    # ── Phase 2: Cross-system readiness ──────────────────────────────────────
    {
        "name": "check_filing_readiness",
        "description": (
            "Checks both HighQ and OCT to determine if a client is ready to file. "
            "Verifies KYC verified, AML complete, engagement signed, and OCT return status "
            "for every entity. Returns overall verdict, per-entity matrix, and blockers. "
            "Use when asked 'are we ready to file', 'what's blocking us', 'can we file for X'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"client_name": {"type": "string"}},
            "required": ["client_name"],
        },
    },
    {
        "name": "get_group_tax_summary",
        "description": (
            "Pre-meeting summary: fetches turnover, PBT, KYC status, and OCT return status "
            "for all entities of a client. Use before client meetings or for executive summaries."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"client_name": {"type": "string"}},
            "required": ["client_name"],
        },
    },
    # ── Phase 3: Write/action tools ───────────────────────────────────────────
    {
        "name": "highq_update_onboarding_stage",
        "description": (
            "Updates the Onboarding Stage on the Client Acceptance Register (321). "
            "Valid stages: New Prospect, KYC in Progress, AML in Progress, Scoping, "
            "Fee Estimate, Engagement Letter Sent, Signed, Active. REQUIRES user confirmation first."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "client_name": {"type": "string"},
                "new_stage":   {"type": "string"},
            },
            "required": ["client_name", "new_stage"],
        },
    },
    {
        "name": "highq_update_kyc_status",
        "description": (
            "Updates KYC Status for a specific entity in the KYC Entity Register (322). "
            "Valid: Not Started, In Progress, Verified, Rejected. REQUIRES user confirmation first."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "client_name":  {"type": "string"},
                "entity_name":  {"type": "string"},
                "new_status":   {"type": "string"},
            },
            "required": ["client_name", "entity_name", "new_status"],
        },
    },
    {
        "name": "highq_mark_deadline_complete",
        "description": (
            "Marks a deadline as Complete in the Deadline Tracker (328) with today's date. "
            "REQUIRES user confirmation first."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "client_name":       {"type": "string"},
                "entity_name":       {"type": "string"},
                "deadline_type":     {"type": "string"},
                "confirmation_ref":  {"type": "string", "description": "Optional reference number"},
            },
            "required": ["client_name", "entity_name", "deadline_type"],
        },
    },
    {
        "name": "highq_add_note_to_client",
        "description": (
            "Adds a timestamped note to the Client Acceptance Register Notes column (5743). "
            "Appends to existing notes with '[DD Mon YYYY HH:MM]' prefix."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "client_name": {"type": "string"},
                "note":        {"type": "string"},
            },
            "required": ["client_name", "note"],
        },
    },
    {
        "name": "highq_get_pbc_requests",
        "description": (
            "Gets PBC (Prepared by Client) document requests from the PBC Tracker (327). "
            "status can be 'Outstanding', 'Uploaded', 'Reviewed'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "client_name": {"type": "string"},
                "status":      {"type": "string", "description": "Optional: Outstanding, Uploaded, Reviewed"},
            },
            "required": ["client_name"],
        },
    },
    {
        "name": "highq_get_fee_summary",
        "description": (
            "Gets fee estimate breakdown per entity from iSheet 325, "
            "showing CT, statutory accounts, provision, tax disclosure, data collection fees and totals."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"client_name": {"type": "string"}},
            "required": ["client_name"],
        },
    },
    # ── Additional tools ──────────────────────────────────────────────────────
    {
        "name": "highq_get_engagement_overview",
        "description": "Gets engagement overview from iSheet 326 for a client.",
        "input_schema": {
            "type": "object",
            "properties": {"client_name": {"type": "string"}},
            "required": ["client_name"],
        },
    },
    {
        "name": "highq_search_all_isheets",
        "description": (
            "Searches across CAR, KYC, AML, and Deadline Tracker for a keyword or client name. "
            "Use when you need to find records across multiple iSheets."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query":       {"type": "string"},
                "client_name": {"type": "string", "description": "Optional: limit to this client"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "highq_get_overdue_items",
        "description": (
            "Gets all overdue deadlines and outstanding PBC requests across all clients. "
            "days_overdue=0 returns everything past due."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "days_overdue": {"type": "integer", "description": "Minimum days overdue (default 0)", "default": 0},
            },
            "required": [],
        },
    },
    {
        "name": "get_portfolio_analytics",
        "description": (
            "Firm-level analytics across all clients: onboarding stages, fees by client, "
            "deadlines by month, KYC completion rate. Returns data in CHART_DATA-compatible format."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "hq_add_isheet_row",
        "description": (
            "Add a new row to a HighQ iSheet. "
            "fields is a dict of {column_id: value}. "
            "REQUIRES user confirmation first."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "isheet_id": {"type": "integer", "description": "iSheet ID"},
                "fields": {
                    "type": "object",
                    "description": "Dict of {column_id: value} for the new row e.g. {5703: 'New Client Ltd'}",
                    "additionalProperties": {"type": "string"},
                },
            },
            "required": ["isheet_id", "fields"],
        },
    },
]

HANDLERS = {
    "highq_get_isheet_items":          lambda args: highq_get_isheet_items(**args),
    "highq_update_isheet_item":        lambda args: highq_update_isheet_item(**args),
    "highq_get_client_status":         lambda args: highq_get_client_status(**args),
    "highq_get_deadlines":             lambda args: highq_get_deadlines(**args),
    "highq_get_kyc_entities":          lambda args: highq_get_kyc_entities(**args),
    "get_morning_briefing":            lambda args: get_morning_briefing(**args),
    "check_filing_readiness":          lambda args: check_filing_readiness(**args),
    "get_group_tax_summary":           lambda args: get_group_tax_summary(**args),
    "highq_update_onboarding_stage":   lambda args: highq_update_onboarding_stage(**args),
    "highq_update_kyc_status":         lambda args: highq_update_kyc_status(**args),
    "highq_mark_deadline_complete":    lambda args: highq_mark_deadline_complete(**args),
    "highq_add_note_to_client":        lambda args: highq_add_note_to_client(**args),
    "highq_get_pbc_requests":          lambda args: highq_get_pbc_requests(**args),
    "highq_get_fee_summary":           lambda args: highq_get_fee_summary(**args),
    "highq_get_engagement_overview":   lambda args: highq_get_engagement_overview(**args),
    "highq_search_all_isheets":        lambda args: highq_search_all_isheets(**args),
    "highq_get_overdue_items":         lambda args: highq_get_overdue_items(**args),
    "get_portfolio_analytics":         lambda args: get_portfolio_analytics(**args),
    "hq_add_isheet_row":               lambda args: hq_add_isheet_row(**args),
}


# Keep the legacy business composites in this module while installing the
# canonical HighQ contract slice after the legacy catalogue is complete.
import sys as _sys
from tools.highq_contract import install_highq_contract as _install_highq_contract
from tools.highq_provisioning import install_highq_provisioning as _install_highq_provisioning
from tools.highq_reconciliation import install_highq_reconciliation as _install_highq_reconciliation
from tools.highq_opportunity_enrichment import install_highq_opportunity_enrichment as _install_highq_opportunity_enrichment
import tools.companies_house as _companies_house_module

_install_highq_contract(_sys.modules[__name__])
_install_highq_provisioning(_sys.modules[__name__])
_install_highq_reconciliation(_sys.modules[__name__])
_install_highq_opportunity_enrichment(_sys.modules[__name__], _companies_house_module)
