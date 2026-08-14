'use strict';

/**
 * ONESOURCE Tax Calendar
 *
 * Feeds: compliance.metrics, compliance.byJurisdiction, compliance.upcomingDeadlines
 *
 * Route: calls the Agent Josh backend (localhost:8000), not ONESOURCE directly — decided
 * 2026-08-07 so this adapter reuses working OAuth, pagination and the corrected
 * isCompleteState join rather than re-implementing them. See adapters/README.md for the
 * full investigation and adapters/README.md's "Architecture" decision for why.
 *
 * All facts below were confirmed live against the GFN tenant, 2026-08-07 —
 * `GET /board-pack/calendar/diagnostic`, 767 real obligations. Nothing here is guessed.
 *
 *  - "Filed" = status.isCompleteState === true (Completed / Submitted/Paid only).
 *    Confirmed live: "Approved/Signed-off" is deliberately isCompleteState=false on this
 *    tenant — internal sign-off does NOT count as filed. No invented rule; the tenant's
 *    own status model already draws this line correctly.
 *  - Tax type filter is "Income Tax", NEVER "Corporation Tax" — confirmed "Corporation
 *    Tax" is not a valid TaxType value on this tenant; corporate income tax is filed
 *    under the global "Income Tax" taxonomy (a live sample: "Netherlands Corporate Tax
 *    Preliminary Instalment Payment" carries taxType: ["Income Tax"]).
 *  - Period basis: returnsFiledPct is due-in-quarter, not cumulative (decided
 *    2026-08-07) — the denominator is obligations whose dueDate falls inside
 *    [ctx.periodStart, ctx.periodEnd].
 *  - materialAuditFindings is deliberately NOT populated here (decided 2026-08-07) — it
 *    is not a Tax Calendar concept. It belongs to Phase 2's HighQ controversy tracker.
 *    Left absent rather than fabricated as 0. See adapters/README.md.
 *  - RAG thresholds below (byJurisdiction, upcomingDeadlines) are a first proposal, not
 *    yet reviewed by the tax team — flag for review alongside the Phase 1 demo, same as
 *    TASKS.md already asks ("show it to one Head of Tax and write down what's missing").
 */

const JOSH_BACKEND = process.env.AGENT_JOSH_BACKEND_URL || 'http://localhost:8000';

/** ctx.period is expected as "Q<n> <year>" (e.g. "Q2 2026"), matching the CLI default in
 *  adapters/index.js. Falls back to deriving the quarter from periodEnd's month if the
 *  period string doesn't parse, so a differently-formatted ctx still produces a sane
 *  date range rather than silently defaulting to something wrong. */
function quarterStart(period, periodEnd) {
  const m = /Q([1-4])\s+(\d{4})/i.exec(period || '');
  if (m) {
    const q = Number(m[1]);
    const year = Number(m[2]);
    const startMonth = (q - 1) * 3; // 0-based
    return `${year}-${String(startMonth + 1).padStart(2, '0')}-01`;
  }
  const end = new Date(`${periodEnd}T00:00:00Z`);
  if (Number.isNaN(end.getTime())) return periodEnd; // last resort — same as periodEnd
  const q = Math.floor(end.getUTCMonth() / 3);
  return `${end.getUTCFullYear()}-${String(q * 3 + 1).padStart(2, '0')}-01`;
}

function jurisdictionStatus(row) {
  // First-cut RAG rule, not yet tax-team-reviewed (see file header):
  // red = anything overdue and still open; amber = filed % below 90; green = otherwise.
  if (row.overdueOpen > 0) return 'red';
  if (row.due > 0 && row.filed / row.due < 0.9) return 'amber';
  return 'green';
}

async function extract(ctx, credentials) {
  const periodStart = ctx.periodStart || quarterStart(ctx.period, ctx.periodEnd);
  const url = `${JOSH_BACKEND}/board-pack/calendar/obligations`
    + `?period_start=${encodeURIComponent(periodStart)}`
    + `&period_end=${encodeURIComponent(ctx.periodEnd)}`
    + `&tax_type=${encodeURIComponent('Income Tax')}`;

  let res;
  try {
    res = await fetch(url, { signal: AbortSignal.timeout(30000) });
  } catch (err) {
    return {
      data: {},
      provenance: {
        system: 'tax-calendar', environment: 'ONESOURCE Calendar (via Agent Josh backend)',
        extractedAt: new Date().toISOString(), status: 'unavailable',
        note: `Could not reach Agent Josh backend at ${JOSH_BACKEND}: ${err.message}. `
            + `Is start.bat running?`,
      },
      warnings: [`tax-calendar: backend unreachable (${err.message}) — compliance section will be blank.`],
    };
  }

  if (!res.ok) {
    return {
      data: {},
      provenance: {
        system: 'tax-calendar', environment: 'ONESOURCE Calendar (via Agent Josh backend)',
        extractedAt: new Date().toISOString(), status: 'unavailable',
        note: `Backend returned HTTP ${res.status}.`,
      },
      warnings: [`tax-calendar: backend returned HTTP ${res.status}.`],
    };
  }

  const payload = await res.json();
  if (payload.error) {
    return {
      data: {},
      provenance: {
        system: 'tax-calendar', environment: 'ONESOURCE Calendar (via Agent Josh backend)',
        extractedAt: new Date().toISOString(), status: 'unavailable',
        note: payload.error,
      },
      warnings: [`tax-calendar: ${payload.error}`],
    };
  }

  const obligations = payload.obligations || [];
  const warnings = [];
  const extractedAt = payload.extracted_at || new Date().toISOString();
  const source = {
    system: 'tax-calendar',
    reference: `due-dates/v1, TaxType=Income Tax, ${periodStart}..${ctx.periodEnd}`,
    extractedAt,
  };

  if (obligations.length === 0) {
    warnings.push('tax-calendar: 0 obligations returned for this period — confirm the '
      + 'period range and tax_type filter before trusting a 0% or blank compliance section.');
  }

  const returnsDue = obligations.length;
  const filed = obligations.filter((o) => o.isFiled);
  const lateFilings = filed.filter((o) => o.dateComplete && o.dateComplete > o.dueDate).length;
  const returnsFiledPct = returnsDue ? Math.round((filed.length / returnsDue) * 1000) / 10 : 0;

  // byJurisdiction — appendix detail only, per schema comment.
  const today = (ctx.periodEnd || new Date().toISOString().slice(0, 10));
  const byJurisdictionMap = new Map();
  for (const o of obligations) {
    const key = o.jurisdiction || '(unspecified)';
    if (!byJurisdictionMap.has(key)) {
      byJurisdictionMap.set(key, { jurisdiction: key, due: 0, filed: 0, overdueOpen: 0, nextDeadline: null });
    }
    const row = byJurisdictionMap.get(key);
    row.due += 1;
    if (o.isFiled) row.filed += 1;
    else if (o.dueDate < today) row.overdueOpen += 1;
    if (!o.isFiled && (!row.nextDeadline || o.dueDate < row.nextDeadline)) row.nextDeadline = o.dueDate;
  }
  const byJurisdiction = [...byJurisdictionMap.values()].map((r) => ({
    jurisdiction: r.jurisdiction,
    due: r.due,
    filed: r.filed,
    status: jurisdictionStatus(r),
    ...(r.nextDeadline ? { nextDeadline: r.nextDeadline } : {}),
  }));

  // upcomingDeadlines — not-yet-filed obligations, soonest first, capped for board
  // readability (materiality per CLAUDE.md hard rule 5 — filter here, not in the template).
  const UPCOMING_CAP = 15;
  const upcomingDeadlines = obligations
    .filter((o) => !o.isFiled)
    .sort((a, b) => (a.dueDate < b.dueDate ? -1 : 1))
    .slice(0, UPCOMING_CAP)
    .map((o) => ({
      obligation: o.obligation || '(unnamed obligation)',
      jurisdiction: o.jurisdiction || '(unspecified)',
      dueDate: o.dueDate,
      status: o.dueDate < today ? 'red' : 'amber',
    }));
  if (obligations.filter((o) => !o.isFiled).length > UPCOMING_CAP) {
    warnings.push(`tax-calendar: ${obligations.filter((o) => !o.isFiled).length} open obligations `
      + `exist; showing the ${UPCOMING_CAP} soonest on the board page.`);
  }

  return {
    data: {
      compliance: {
        metrics: {
          returnsFiledPct,
          returnsDue,
          lateFilings,
          openFilings: returnsDue - filed.length,
          // materialAuditFindings deliberately omitted — see file header.
          source,
        },
        byJurisdiction,
        upcomingDeadlines,
      },
    },
    provenance: {
      system: 'tax-calendar',
      environment: 'ONESOURCE Calendar (via Agent Josh backend)',
      extractedAt,
      status: 'live',
      recordCount: returnsDue,
    },
    warnings,
  };
}

module.exports = { name: 'tax-calendar', extract };
