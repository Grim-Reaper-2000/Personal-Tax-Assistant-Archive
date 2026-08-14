'use strict';

/**
 * Render layer. Takes validated pack data plus derived totals and emits a single
 * static HTML document. No client-side JavaScript is required to read the pack —
 * that matters because the PDF is produced by printing this file, and because an
 * archived board paper should still render in ten years.
 *
 * The renderer performs no arithmetic beyond formatting. Every total it prints
 * comes from lib/validate.js.
 */

const CURRENCY_SYMBOL = { GBP: '£', EUR: '€', USD: '$', CHF: 'CHF ', JPY: '¥' };
const UNIT_SUFFIX = { units: '', thousands: 'k', millions: 'm' };

function esc(s) {
  return String(s === undefined || s === null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function money(m) {
  if (!m) return '—';
  const sym = CURRENCY_SYMBOL[m.currency] || `${m.currency} `;
  const suffix = UNIT_SUFFIX[m.unit || 'millions'];
  const abs = Math.abs(m.value);
  const formatted = `${sym}${abs.toLocaleString('en-GB', { maximumFractionDigits: 1 })}${suffix}`;
  return m.value < 0 ? `(${formatted})` : formatted;
}

function moneyRange(r) {
  if (!r) return '—';
  const sym = CURRENCY_SYMBOL[r.currency] || `${r.currency} `;
  const suffix = UNIT_SUFFIX[r.unit || 'millions'];
  if (r.low === r.high) return `${sym}${r.low}${suffix}`;
  return `${sym}${r.low}${suffix} – ${sym}${r.high}${suffix}`;
}

function pct(n, dp = 1) {
  if (n === undefined || n === null) return '—';
  return `${n.toFixed(dp)}%`;
}

function signedPp(n) {
  const v = n.toFixed(1);
  return n < 0 ? `(${Math.abs(n).toFixed(1)})` : v;
}

const RAG_LETTER = { green: 'G', amber: 'A', red: 'R' };
const RAG_LABEL = { green: 'Green', amber: 'Amber', red: 'Red' };

function chip(status) {
  const s = status || 'green';
  return `<span class="chip chip-${s}"><span class="dot" aria-hidden="true">${RAG_LETTER[s]}</span>${RAG_LABEL[s]}</span>`;
}

function trend(t) {
  const map = { improving: 'Improving', stable: 'Stable', increasing: 'Increasing' };
  return map[t] || esc(t);
}

/** Collects every sourceRef into a numbered footnote list rendered in the appendix. */
class SourceIndex {
  constructor() { this.entries = []; this.byKey = new Map(); }

  ref(source) {
    if (!source) return '';
    if (source.system === 'manual') {
      const who = source.assertedBy ? ` — ${esc(source.assertedBy)}` : '';
      return `<span class="badge-manual">Management estimate${who}</span>`;
    }
    const key = `${source.system}|${source.reference || ''}`;
    if (!this.byKey.has(key)) {
      this.entries.push({ n: this.entries.length + 1, ...source });
      this.byKey.set(key, this.entries.length);
    }
    return `<sup class="src">${this.byKey.get(key)}</sup>`;
  }
}

/* ------------------------------------------------------------------ */
/* ETR waterfall                                                      */
/* ------------------------------------------------------------------ */

function wrapLabel(text, maxChars = 14, maxLines = 3) {
  const words = String(text).split(/\s+/);
  const lines = [];
  let line = '';
  for (const w of words) {
    if (!line) { line = w; continue; }
    if ((line + ' ' + w).length <= maxChars) line += ' ' + w;
    else { lines.push(line); line = w; }
  }
  if (line) lines.push(line);
  if (lines.length > maxLines) {
    const kept = lines.slice(0, maxLines);
    kept[maxLines - 1] = kept[maxLines - 1].replace(/\s*\S*$/, '') + '…';
    return kept;
  }
  return lines;
}

function waterfall(etr) {
  const W = 660, PLOT_H = 190, TOP = 26, LABEL_TOP = TOP + PLOT_H + 12;
  const bars = [];
  let cumulative = 0;

  etr.bridge.forEach((step, i) => {
    if (i === 0) {
      cumulative = step.impact;
      bars.push({ label: step.label, from: 0, to: cumulative, kind: 'anchor', impact: step.impact });
    } else {
      const prev = cumulative;
      cumulative += step.impact;
      bars.push({
        label: step.label,
        from: Math.min(prev, cumulative),
        to: Math.max(prev, cumulative),
        kind: step.impact < 0 ? 'decrease' : 'increase',
        impact: step.impact,
      });
    }
  });
  bars.push({ label: 'Reported effective tax rate', from: 0, to: cumulative, kind: 'anchor', impact: cumulative });

  const maxV = Math.max(...bars.map((b) => b.to)) * 1.12;
  const y = (v) => TOP + PLOT_H - (v / maxV) * PLOT_H;

  const slot = W / bars.length;
  const barW = Math.min(56, slot * 0.62);

  const FILL = {
    anchor: 'var(--tr-foundational)',
    decrease: 'var(--rag-green)',
    increase: 'var(--tr-orange)',
  };

  let svg = '';

  // Baseline and target band
  if (etr.targetRange) {
    const yHigh = y(etr.targetRange.high);
    const yLow = y(etr.targetRange.low);
    svg += `<rect x="0" y="${yHigh.toFixed(1)}" width="${W}" height="${(yLow - yHigh).toFixed(1)}" fill="var(--tr-gray-1)"/>`;
    svg += `<text x="${W - 2}" y="${(yHigh - 4).toFixed(1)}" text-anchor="end" font-size="9" fill="var(--tr-gray-4)">Board-approved range ${pct(etr.targetRange.low, 0)}–${pct(etr.targetRange.high, 0)}</text>`;
  }
  svg += `<line x1="0" y1="${TOP + PLOT_H}" x2="${W}" y2="${TOP + PLOT_H}" stroke="var(--tr-gray-3)" stroke-width="0.5"/>`;

  bars.forEach((b, i) => {
    const cx = i * slot + slot / 2;
    const x = cx - barW / 2;
    const yTop = y(b.to);
    const h = Math.max(1.5, y(b.from) - y(b.to));

    svg += `<rect x="${x.toFixed(1)}" y="${yTop.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" fill="${FILL[b.kind]}"/>`;

    // Connector to the next bar
    if (i < bars.length - 1) {
      const yc = b.kind === 'anchor' && i === 0 ? y(b.to) : y(bars[i].to === bars[i].from ? b.to : (b.impact < 0 ? b.from : b.to));
      const nextX = (i + 1) * slot + slot / 2 - barW / 2;
      svg += `<line x1="${(x + barW).toFixed(1)}" y1="${yc.toFixed(1)}" x2="${nextX.toFixed(1)}" y2="${yc.toFixed(1)}" stroke="var(--tr-gray-3)" stroke-width="0.5" stroke-dasharray="2 2"/>`;
    }

    // Value label
    const valText = b.kind === 'anchor' ? pct(b.impact) : `${signedPp(b.impact)}pp`;
    svg += `<text x="${cx.toFixed(1)}" y="${(yTop - 5).toFixed(1)}" text-anchor="middle" font-size="9.5" font-weight="500" fill="var(--tr-graphite)">${esc(valText)}</text>`;

    // Category label
    const lines = wrapLabel(b.label);
    lines.forEach((ln, li) => {
      svg += `<text x="${cx.toFixed(1)}" y="${(LABEL_TOP + li * 11).toFixed(1)}" text-anchor="middle" font-size="8.5" fill="var(--tr-gray-4)">${esc(ln)}</text>`;
    });
  });

  const H = LABEL_TOP + 3 * 11 + 6;
  return `<svg class="waterfall" viewBox="0 0 ${W} ${H}" role="img" aria-label="Effective tax rate bridge from statutory rate to reported rate">${svg}</svg>`;
}

/* ------------------------------------------------------------------ */
/* Risk heat map                                                      */
/* ------------------------------------------------------------------ */

const LEVELS = ['low', 'medium', 'high'];

function heatmap(register) {
  const cells = {};
  for (const impact of LEVELS) for (const lik of LEVELS) cells[`${impact}|${lik}`] = [];
  for (const r of register) {
    const key = `${r.impact}|${r.likelihood}`;
    if (cells[key]) cells[key].push(r);
  }

  const severity = (impact, lik) => {
    const score = LEVELS.indexOf(impact) + LEVELS.indexOf(lik);
    return score >= 3 ? 'hi' : score === 2 ? 'md' : 'lo';
  };

  let html = '<div class="heatmap">';
  for (const impact of ['high', 'medium', 'low']) {
    html += `<div class="row-label">${impact} impact</div>`;
    for (const lik of LEVELS) {
      const items = cells[`${impact}|${lik}`];
      html += `<div class="cell ${severity(impact, lik)}">`;
      for (const it of items) html += `<span class="item">${esc(it.area)}</span>`;
      html += '</div>';
    }
  }
  html += '<div></div>';
  for (const lik of LEVELS) html += `<div class="col-label">${lik} likelihood</div>`;
  html += '</div>';
  return html;
}

/* ------------------------------------------------------------------ */
/* Page helpers                                                       */
/* ------------------------------------------------------------------ */

function pageWrap(inner, ctx, opts = {}) {
  const n = ++ctx.pageNo;
  const header = opts.cover ? '' : `
      <div class="page-header">
        <span class="eyebrow">${esc(opts.eyebrow || '')}</span>
        ${opts.sectionNo ? `<span class="section-no">Section ${esc(opts.sectionNo)}</span>` : ''}
      </div>`;
  const copyright = `© ${ctx.year} Thomson Reuters${n === 1 ? '™' : ''}`;
  return `
  <section class="page${opts.cover ? ' cover' : ''}">
    ${header}
    <div class="page-body">
${inner}
    </div>
    <div class="page-footer">
      <span>${copyright}</span>
      <span>${esc(ctx.meta.entityName)} · ${esc(ctx.meta.period)} · ${ctx.confidentiality}</span>
      <span>Page ${n}</span>
    </div>
  </section>`;
}

/* ------------------------------------------------------------------ */
/* Sections                                                           */
/* ------------------------------------------------------------------ */

function coverPage(d, ctx) {
  const stamp = d.meta.status !== 'approved'
    ? `<div class="draft-stamp">${esc(d.meta.status === 'in-review' ? 'In review — not for distribution' : 'Draft — not for distribution')}</div>` : '';
  const inner = `
      <div class="logo">${ctx.logoSvg}</div>
      <div class="rule"></div>
      ${stamp}
      <h1>Board Tax Report</h1>
      <p class="lede">${esc(d.meta.period)} · Direct tax performance, risk and outlook</p>
      <dl class="meta-grid">
        <div><dt>Entity</dt><dd>${esc(d.meta.entityName)}</dd></div>
        <div><dt>Reporting period</dt><dd>${esc(d.meta.period)}${d.meta.periodEnd ? ` (to ${esc(d.meta.periodEnd)})` : ''}</dd></div>
        <div><dt>Audience</dt><dd>${esc((d.meta.audience || []).join(', '))}</dd></div>
        <div><dt>Prepared by</dt><dd>${esc(d.meta.preparedBy)}</dd></div>
        <div><dt>Reporting currency</dt><dd>${esc(d.meta.reportingCurrency)}, millions unless stated</dd></div>
        <div><dt>Generated</dt><dd>${esc((d.provenance.generatedAt || '').slice(0, 10))} by ${esc(d.provenance.generatedBy || 'Agent Josh')}</dd></div>
      </dl>`;
  return pageWrap(inner, ctx, { cover: true });
}

function executiveSummaryPage(d, ctx, src) {
  const es = d.executiveSummary;
  const rows = es.ragDashboard.map((l) => `
          <tr>
            <td>${esc(l.area)}</td>
            <td>${chip(l.status)}</td>
            <td>${esc(l.commentary)}${src.ref(l.source)}</td>
          </tr>`).join('');

  const decisions = es.boardDecisions.length === 0
    ? '<p>No matters require board approval this period.</p>'
    : `<ul>${es.boardDecisions.map((b) => `<li>${esc(b.decision)} <em>(${esc(b.type)}${b.owner ? `, ${esc(b.owner)}` : ''})</em></li>`).join('')}</ul>`;

  const inner = `
      <h2>Executive Summary</h2>
      <p class="lede">If you read one page, read this one.</p>

      <table>
        <caption>Overall tax position</caption>
        <thead><tr><th style="width:32%">Area</th><th style="width:16%">Status</th><th>Commentary</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>

      <div class="two-col">
        <div>
          <h4>On track</h4>
          <ul>${es.goodNews.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>
        </div>
        <div>
          <h4>Watch items</h4>
          <ul>${es.watchItems.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>
        </div>
      </div>

      <h3>Matters For The Board</h3>
      ${decisions}

      <div class="callout">
        <h4>What the CFO sees in 30 seconds</h4>
        <p>${esc(es.thirtySecondSummary)}</p>
      </div>`;
  return pageWrap(inner, ctx, { eyebrow: 'Executive summary', sectionNo: 1 });
}

function etrPage(d, ctx, src) {
  const e = d.etr;
  const inRange = e.current >= e.targetRange.low && e.current <= e.targetRange.high;
  const bridgeRows = e.bridge.map((s) => `
          <tr><td>${esc(s.label)}${src.ref(s.source)}</td><td class="num">${signedPp(s.impact)}</td></tr>`).join('');

  const inner = `
      <h2>Effective Tax Rate</h2>
      <div class="stat-grid">
        <div class="stat"><div class="value">${pct(e.current)}</div><div class="label">${esc(d.meta.period)}</div></div>
        <div class="stat"><div class="value">${pct(e.prior)}</div><div class="label">${esc(d.meta.priorPeriod || 'Prior period')}</div></div>
        <div class="stat"><div class="value">${pct(e.forecast)}</div><div class="label">Full-year forecast</div></div>
        <div class="stat"><div class="value">${pct(e.targetRange.low, 0)}–${pct(e.targetRange.high, 0)}</div><div class="label">Approved range</div><div class="sub">${inRange ? 'Within range' : 'Outside range'}</div></div>
      </div>

      <h3>Rate Bridge</h3>
      ${waterfall(e)}
      <p class="table-note">Green bars reduce the rate; orange bars increase it. Bars reconcile to the reported rate of ${pct(e.current)}.${src.ref(e.source)}</p>

      <div class="two-col">
        <div>
          <table>
            <caption>Bridge detail (percentage points)</caption>
            <thead><tr><th>Item</th><th class="num">Impact</th></tr></thead>
            <tbody>${bridgeRows}</tbody>
            <tfoot><tr><td>Reported effective tax rate</td><td class="num">${pct(e.current)}</td></tr></tfoot>
          </table>
        </div>
        <div>
          <h4>Commentary</h4>
          <ul>${(e.commentary || []).map((c) => `<li>${esc(c)}</li>`).join('')}</ul>
        </div>
      </div>`;
  return pageWrap(inner, ctx, { eyebrow: 'Effective tax rate', sectionNo: 2 });
}

function cashTaxPage(d, D, ctx, src) {
  const c = d.cashTax;
  const rows = c.byRegion.map((r) => `
          <tr>
            <td>${esc(r.region)}${src.ref(r.source)}</td>
            <td class="num">${money(r.periodPaid)}</td>
            <td class="num">${money(r.ytdPaid)}</td>
            <td class="num">${money(r.forecastFullYear)}</td>
          </tr>`).join('');
  const cur = d.meta.reportingCurrency;
  const fcRows = c.forecast.map((f) => `
          <tr><td>${esc(f.item)}${src.ref(f.source)}</td><td>${esc(f.timing || '')}</td><td class="num">${money(f.amount)}</td></tr>`).join('');

  const variance = c.varianceToBudget;
  const favourable = variance && variance.value < 0;

  const inner = `
      <h2>Cash Tax</h2>
      <p class="lede">Often more relevant to the CFO than the accounting charge.</p>

      <table>
        <caption>Cash taxes paid by region</caption>
        <thead><tr><th>Region</th><th class="num">${esc(d.meta.period)}</th><th class="num">Year to date</th><th class="num">Full-year forecast</th></tr></thead>
        <tbody>${rows}</tbody>
        <tfoot><tr>
          <td>Group total</td>
          <td class="num">${money({ value: D.cashTaxTotals.periodPaid, currency: cur })}</td>
          <td class="num">${money({ value: D.cashTaxTotals.ytdPaid, currency: cur })}</td>
          <td class="num">${money({ value: D.cashTaxTotals.forecastFullYear, currency: cur })}</td>
        </tr></tfoot>
      </table>

      <table>
        <caption>Next twelve months</caption>
        <thead><tr><th>Item</th><th>Timing</th><th class="num">Cash impact</th></tr></thead>
        <tbody>${fcRows}</tbody>
        <tfoot><tr><td colspan="2">Net cash tax outflow</td><td class="num">${money({ value: D.cashTaxForecastNet, currency: cur })}</td></tr></tfoot>
      </table>

      ${variance ? `<div class="callout">
        <h4>Variance to approved budget</h4>
        <p><strong>${money({ value: Math.abs(variance.value), currency: variance.currency })} ${favourable ? 'favourable' : 'adverse'}.</strong> ${esc(c.commentary || '')}</p>
      </div>` : ''}`;
  return pageWrap(inner, ctx, { eyebrow: 'Cash tax', sectionNo: 3 });
}

function riskPage(d, D, ctx, src) {
  const rows = d.risk.register.map((r) => `
          <tr>
            <td>${esc(r.area)}${src.ref(r.source)}</td>
            <td>${chip(r.rating)}</td>
            <td class="num">${moneyRange(r.exposure)}</td>
            <td>${trend(r.trend)}</td>
            <td>${esc(r.owner || '')}</td>
          </tr>`).join('');

  const inner = `
      <h2>Tax Risk</h2>
      <p class="lede">Sourced from the group tax risk register. Placement reflects assessed likelihood and financial impact.</p>

      ${heatmap(d.risk.register)}
      <p class="heatmap-legend">Rows show financial impact; columns show likelihood. Shading is derived from the two, not entered separately.</p>

      <table>
        <caption>Risk register</caption>
        <thead><tr><th>Risk</th><th>Rating</th><th class="num">Exposure</th><th>Trend</th><th>Owner</th></tr></thead>
        <tbody>${rows}</tbody>
        <tfoot><tr><td colspan="2">Aggregate assessed exposure</td><td class="num">${moneyRange({ low: D.exposureLow, high: D.exposureHigh, currency: d.meta.reportingCurrency })}</td><td colspan="2"></td></tr></tfoot>
      </table>

      <div class="callout">
        <h4>Head of Tax assessment</h4>
        <p>${esc(d.risk.headOfTaxAssessment || '')}</p>
      </div>`;
  return pageWrap(inner, ctx, { eyebrow: 'Tax risk', sectionNo: 4 });
}

function controversyPage(d, ctx, src) {
  const c = d.controversy;
  const rows = c.openCases.map((k) => `
          <tr>
            <td>${esc(k.jurisdiction)}${src.ref(k.source)}</td>
            <td>${esc(k.years)}</td>
            <td class="num">${moneyRange(k.exposure)}</td>
            <td class="num">${money(k.provided)}</td>
            <td>${esc(k.status)}</td>
            <td>${esc(k.nextMilestone || '')}</td>
          </tr>`).join('');

  const m = c.exposureMovement;
  const movementRow = (label, val) => val ? `<tr><td>${label}</td><td class="num">${money(val)}</td></tr>` : '';

  const inner = `
      <h2>Audit And Controversy</h2>
      <p class="lede">Open tax authority enquiries and the movement in assessed exposure.</p>

      <table>
        <caption>Open cases</caption>
        <thead><tr><th>Jurisdiction</th><th>Years</th><th class="num">Exposure</th><th class="num">Provided</th><th>Status</th><th>Next milestone</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>

      <div class="two-col">
        <div>
          <table>
            <caption>Exposure movement in period</caption>
            <tbody>
              ${movementRow('Opening exposure', m.opening)}
              ${movementRow('Settlements', m.settlements)}
              ${movementRow('New issues', m.newIssues)}
              ${movementRow('Remeasurement', m.remeasurement)}
            </tbody>
            <tfoot><tr><td>Closing exposure</td><td class="num">${money(m.closing)}</td></tr></tfoot>
          </table>
        </div>
        <div>
          <h4>Note on presentation</h4>
          <p>Exposure is the assessed gross amount at risk, before any provision. The provided column shows the amount recognised in the accounts, which is the figure already reflected in the effective tax rate.</p>
        </div>
      </div>`;
  return pageWrap(inner, ctx, { eyebrow: 'Audit and controversy', sectionNo: 5 });
}

function pillarTwoPage(d, ctx, src) {
  const p = d.pillarTwo;
  const readyRows = p.readiness.map((w) => `
          <tr><td>${esc(w.workstream)}</td><td><span class="status-${w.status}">${esc({ complete: 'Complete', 'in-progress': 'In progress', 'not-started': 'Not started' }[w.status])}</span></td><td>${esc(w.note || '')}</td></tr>`).join('');
  const topUp = p.topUpTax.map((t) => `
        <div class="stat"><div class="value">${money(t.amount)}</div><div class="label">${esc(t.year)}</div><div class="sub">${esc(t.basis || '')}</div></div>`).join('');
  const regRows = (p.otherRegulatory || []).map((r) => `
          <tr><td>${esc(r.change)}</td><td>${esc(r.jurisdiction)}</td><td>${esc(r.effectiveFrom || '')}</td><td class="num">${money(r.estimatedImpact)}</td><td>${esc(r.assessment)}</td></tr>`).join('');

  const inner = `
      <h2>Pillar Two And Regulatory Change</h2>
      <p class="lede">Material changes only. Immaterial local law changes are tracked outside this pack.</p>

      <h3>Estimated Top-Up Tax</h3>
      <div class="stat-grid">${topUp}</div>
      <p class="table-note">Principal impact jurisdictions: ${esc((p.impactJurisdictions || []).join(', '))}.${src.ref((p.topUpTax[0] || {}).source)}</p>

      <table>
        <caption>Implementation readiness</caption>
        <thead><tr><th style="width:34%">Workstream</th><th style="width:18%">Status</th><th>Note</th></tr></thead>
        <tbody>${readyRows}</tbody>
      </table>

      ${regRows ? `<table>
        <caption>Other material regulatory change</caption>
        <thead><tr><th>Change</th><th>Jurisdiction</th><th>Effective</th><th class="num">Impact</th><th>Assessment</th></tr></thead>
        <tbody>${regRows}</tbody>
      </table>` : ''}

      <div class="callout">
        <h4>Message to the board</h4>
        <p>${esc(p.boardMessage || '')}</p>
      </div>`;
  return pageWrap(inner, ctx, { eyebrow: 'Pillar Two and regulatory', sectionNo: 6 });
}

function provisionPage(d, ctx, src) {
  const p = d.provision;
  const recRows = (p.recoverabilityFocus || []).map((r) => `
          <tr><td>${esc(r.item)}</td><td class="num">${money(r.amount)}</td><td>${chip(r.status)}</td><td>${esc(r.assessment)}</td></tr>`).join('');

  const inner = `
      <h2>Tax Provision And Deferred Tax</h2>
      <p class="lede">Prepared for the Audit Committee.</p>

      <div class="two-col">
        <div>
          <table>
            <caption>Tax charge</caption>
            <tbody>
              <tr><td>Current tax expense</td><td class="num">${money(p.taxCharge.currentTax)}</td></tr>
              <tr><td>Deferred tax expense</td><td class="num">${money(p.taxCharge.deferredTax)}</td></tr>
            </tbody>
            <tfoot><tr><td>Total tax charge${src.ref(p.taxCharge.source)}</td><td class="num">${money(p.taxCharge.total)}</td></tr></tfoot>
          </table>
        </div>
        <div>
          <table>
            <caption>Deferred tax balances</caption>
            <tbody>
              <tr><td>Deferred tax assets</td><td class="num">${money(p.deferredTax.assets)}</td></tr>
              <tr><td>Deferred tax liabilities</td><td class="num">${money(p.deferredTax.liabilities)}</td></tr>
              ${p.deferredTax.unrecognised ? `<tr><td>Unrecognised (memo)</td><td class="num">${money(p.deferredTax.unrecognised)}</td></tr>` : ''}
            </tbody>
            <tfoot><tr><td>Net deferred tax asset${src.ref(p.deferredTax.source)}</td><td class="num">${money(p.deferredTax.net)}</td></tr></tfoot>
          </table>
        </div>
      </div>

      <h3>Recoverability Focus</h3>
      <table>
        <thead><tr><th style="width:26%">Item</th><th class="num" style="width:12%">Amount</th><th style="width:14%">Status</th><th>Assessment</th></tr></thead>
        <tbody>${recRows}</tbody>
      </table>

      ${(p.priorYearAdjustments || []).length ? `<h4>Prior year adjustments</h4><ul>${p.priorYearAdjustments.map((a) => `<li>${esc(a)}</li>`).join('')}</ul>` : ''}

      ${p.auditCommitteeNote ? `<div class="callout"><h4>External audit</h4><p>${esc(p.auditCommitteeNote)}</p></div>` : ''}`;
  return pageWrap(inner, ctx, { eyebrow: 'Provision and deferred tax', sectionNo: 7 });
}

function opportunitiesPage(d, D, ctx, src) {
  const o = d.opportunities;
  const cur = d.meta.reportingCurrency;
  const rows = o.delivered.map((i) => `
          <tr><td>${esc(i.initiative)}${src.ref(i.source)}</td><td>${esc(i.basis || '')}</td><td class="num">${money(i.value)}</td></tr>`).join('');
  const pipeRows = (o.pipeline || []).map((i) => `
          <tr><td>${esc(i.initiative)}</td><td class="num">${moneyRange(i.estimatedValue)}</td><td>${esc(i.confidence)}</td><td>${esc(i.timeframe || '')}</td></tr>`).join('');

  const inner = `
      <h2>Tax Strategy And Value Creation</h2>
      <p class="lede">How tax is contributing to earnings and cash, not how tax is administered.</p>

      <table>
        <caption>Value delivered in the year to date</caption>
        <thead><tr><th>Initiative</th><th>Basis</th><th class="num">Value</th></tr></thead>
        <tbody>${rows}</tbody>
        <tfoot><tr><td colspan="2">Total value delivered</td><td class="num">${money({ value: D.valueDelivered, currency: cur })}</td></tr></tfoot>
      </table>

      <table>
        <caption>Pipeline</caption>
        <thead><tr><th>Initiative</th><th class="num">Estimated value</th><th>Confidence</th><th>Timeframe</th></tr></thead>
        <tbody>${pipeRows}</tbody>
        <tfoot><tr><td>Total pipeline</td><td class="num">${moneyRange({ low: D.pipelineLow, high: D.pipelineHigh, currency: cur })}</td><td colspan="2"></td></tr></tfoot>
      </table>

      <div class="two-col">
        <div>
          <h4>Top five risks, next twelve months</h4>
          <ul>${d.outlook.topRisks.map((r) => `<li>${esc(r)}</li>`).join('')}</ul>
        </div>
        <div>
          <h4>Top five opportunities</h4>
          <ul>${d.outlook.topOpportunities.map((r) => `<li>${esc(r)}</li>`).join('')}</ul>
        </div>
      </div>`;
  return pageWrap(inner, ctx, { eyebrow: 'Strategy and outlook', sectionNo: 8 });
}

function appendixCompliancePage(d, ctx, src) {
  const m = d.compliance.metrics;
  const jRows = (d.compliance.byJurisdiction || []).map((j) => `
          <tr><td>${esc(j.jurisdiction)}</td><td class="num">${j.due}</td><td class="num">${j.filed}</td><td>${chip(j.status)}</td><td>${esc(j.nextDeadline || '')}</td></tr>`).join('');
  const dRows = (d.compliance.upcomingDeadlines || []).map((u) => `
          <tr><td>${esc(u.obligation)}</td><td>${esc(u.jurisdiction)}</td><td>${esc(u.dueDate)}</td><td>${chip(u.status)}</td></tr>`).join('');
  const gRows = d.governance.controls.map((c) => `
          <tr><td>${esc(c.area)}</td><td><span class="status-${c.status === 'effective' ? 'complete' : 'in-progress'}">${esc({ effective: 'Effective', 'improvement-needed': 'Improvement needed', deficient: 'Deficient' }[c.status])}</span></td><td>${esc(c.note || '')}</td></tr>`).join('');

  const inner = `
      <h2>Appendix A — Compliance And Governance</h2>

      <div class="stat-grid">
        <div class="stat"><div class="value">${m.returnsFiledPct}%</div><div class="label">Returns filed</div>${m.returnsDue ? `<div class="sub">of ${m.returnsDue} obligations</div>` : ''}</div>
        <div class="stat"><div class="value">${m.lateFilings}</div><div class="label">Late filings</div></div>
        <div class="stat"><div class="value">${m.openFilings}</div><div class="label">Open filings</div></div>
        <div class="stat"><div class="value">${m.materialAuditFindings !== undefined ? m.materialAuditFindings : '—'}</div><div class="label">Material findings</div></div>
      </div>
      <p class="table-note">Compliance metrics are generated directly from the group tax calendar.${src.ref(m.source)}</p>

      <table>
        <caption>Filing status by jurisdiction</caption>
        <thead><tr><th>Jurisdiction</th><th class="num">Due</th><th class="num">Filed</th><th>Status</th><th>Next deadline</th></tr></thead>
        <tbody>${jRows}</tbody>
      </table>

      <table>
        <caption>Upcoming deadlines</caption>
        <thead><tr><th>Obligation</th><th>Jurisdiction</th><th>Due date</th><th>Status</th></tr></thead>
        <tbody>${dRows}</tbody>
      </table>

      <table>
        <caption>Tax control environment</caption>
        <thead><tr><th style="width:34%">Area</th><th style="width:18%">Assessment</th><th>Note</th></tr></thead>
        <tbody>${gRows}</tbody>
      </table>
      <p>${esc(d.governance.conclusion || '')}</p>`;
  return pageWrap(inner, ctx, { eyebrow: 'Appendix A', sectionNo: '9 and 10' });
}

function appendixProvenancePage(d, ctx, src) {
  const sRows = (d.provenance.sources || []).map((s) => `
          <tr><td>${esc(s.system)}</td><td>${esc(s.environment || '')}</td><td>${esc((s.extractedAt || '').replace('T', ' ').replace('Z', ' UTC'))}</td><td>${esc(s.status)}</td><td class="num">${s.recordCount !== undefined ? s.recordCount : ''}</td><td>${esc(s.note || '')}</td></tr>`).join('');

  const fRows = src.entries.map((e) => `
          <tr><td class="num">${e.n}</td><td>${esc(e.system)}</td><td>${esc(e.reference || '')}</td><td>${esc((e.extractedAt || '').replace('T', ' ').replace('Z', ' UTC'))}</td><td>${e.drillThroughUrl ? `<a href="${esc(e.drillThroughUrl)}">Open record</a>` : '<span class="badge-manual">No drill-through</span>'}</td></tr>`).join('');

  const mRows = (d.provenance.manualInputs || []).map((m) => `
          <tr><td>${esc(m.field)}</td><td>${esc(m.assertedBy)}</td><td>${esc((m.assertedAt || '').slice(0, 10))}</td></tr>`).join('');

  const inner = `
      <h2>Appendix B — Data Sources And Provenance</h2>
      <p class="lede">Every figure in this pack traces to a system extract or a named management assertion.</p>

      <table>
        <caption>Source systems</caption>
        <thead><tr><th>System</th><th>Environment</th><th>Extracted</th><th>Status</th><th class="num">Records</th><th>Note</th></tr></thead>
        <tbody>${sRows}</tbody>
      </table>

      <table>
        <caption>Figure references</caption>
        <thead><tr><th class="num" style="width:8%">Ref</th><th>System</th><th>Record</th><th>Extracted</th><th>Drill-through</th></tr></thead>
        <tbody>${fRows}</tbody>
      </table>

      ${mRows ? `<table>
        <caption>Management assertions</caption>
        <thead><tr><th>Field</th><th>Asserted by</th><th>Date</th></tr></thead>
        <tbody>${mRows}</tbody>
      </table>` : ''}

      <div class="callout">
        <h4>Basis of preparation</h4>
        <p>Figures are extracted from source systems without manual adjustment. All derived totals and the rate bridge are recomputed and reconciled at build time; the build fails if any total does not tie. Narrative commentary is drafted from period-on-period movements and reviewed by the Group Head of Tax before issue.</p>
      </div>`;
  return pageWrap(inner, ctx, { eyebrow: 'Appendix B', sectionNo: '—' });
}

/* ------------------------------------------------------------------ */
/* Document                                                           */
/* ------------------------------------------------------------------ */

function render(data, derived, opts = {}) {
  const src = new SourceIndex();
  const ctx = {
    pageNo: 0,
    meta: data.meta,
    year: new Date(data.provenance.generatedAt || Date.now()).getUTCFullYear(),
    confidentiality: opts.confidentiality || 'Confidential',
    logoSvg: opts.logoSvg || '',
  };

  // Cover renders first but its footnote numbering must follow body order, so
  // body pages are built before the cover string is assembled.
  const body = [
    (c) => executiveSummaryPage(data, c, src),
    (c) => etrPage(data, c, src),
    (c) => cashTaxPage(data, derived, c, src),
    (c) => riskPage(data, derived, c, src),
    (c) => controversyPage(data, c, src),
    (c) => pillarTwoPage(data, c, src),
    (c) => provisionPage(data, c, src),
    (c) => opportunitiesPage(data, derived, c, src),
    (c) => appendixCompliancePage(data, c, src),
  ];

  const cover = coverPage(data, ctx);
  const pages = body.map((fn) => fn(ctx)).join('\n');
  const appendixB = appendixProvenancePage(data, ctx, src);

  const foundational = data.meta.foundational === 'racing-green' ? '#123015' : '#011B35';

  return `<!DOCTYPE html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(data.meta.entityName)} — Board Tax Report, ${esc(data.meta.period)}</title>
<meta name="description" content="Board tax report covering effective tax rate, cash tax, risk, controversy, Pillar Two, provision and outlook.">
<style>
${opts.fontCss || ''}
${opts.css || ''}
:root { --tr-foundational: ${foundational}; }
.row-label { font-size: 8.5pt; text-transform: uppercase; letter-spacing: 0.04em; color: var(--tr-gray-4); padding-top: 1.5mm; }
.page { display: flex; flex-direction: column; }
.page-footer { position: static; margin-top: auto; left: auto; right: auto; bottom: auto; }
.page-body { flex: 0 0 auto; }
</style>
</head>
<body>
<div class="toolbar no-print">
  <span>${esc(data.meta.entityName)} · ${esc(data.meta.period)} · ${esc(data.meta.status)}</span>
  <button type="button" onclick="window.print()">Save as PDF</button>
</div>
${cover}
${pages}
${appendixB}
</body>
</html>
`;
}

module.exports = { render, money, moneyRange, pct, esc, SourceIndex };
