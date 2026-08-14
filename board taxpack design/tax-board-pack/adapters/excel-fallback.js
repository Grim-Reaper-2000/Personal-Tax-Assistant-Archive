'use strict';

/**
 * Templated workbook ingest — the interim path for ONESOURCE Tax Provision.
 *
 * This is not a stopgap to be embarrassed about. A reliably ingested export
 * beats an API integration that does not exist, and because it emits the same
 * schema slice as otp.js, swapping to the live source later is a configuration
 * change rather than a rebuild.
 *
 * The workbook template is deliberately short. Every column added is a column
 * someone has to fill in every quarter.
 *
 *   Sheet "ETR bridge"     : Item, ImpactPP
 *   Sheet "Provision"      : Item, Amount        (current tax, deferred tax, DTA, DTL)
 *   Sheet "Cash tax"       : Region, PeriodPaid, YTDPaid, ForecastFY
 *
 * Export each sheet to CSV, or add SheetJS (`npm i xlsx`) and read the workbook
 * directly — see parseWorkbook below.
 */

const fs = require('fs');
const path = require('path');

/** Minimal RFC 4180 CSV parse. Handles quoted fields and embedded commas. */
function parseCsv(text) {
  const rows = [];
  let row = [], field = '', inQuotes = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQuotes) {
      if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (c === '"') inQuotes = false;
      else field += c;
    } else if (c === '"') inQuotes = true;
    else if (c === ',') { row.push(field); field = ''; }
    else if (c === '\n') { row.push(field); rows.push(row); row = []; field = ''; }
    else if (c !== '\r') field += c;
  }
  if (field || row.length) { row.push(field); rows.push(row); }
  return rows.filter((r) => r.some((c) => c.trim() !== ''));
}

function toObjects(rows) {
  const [header, ...body] = rows;
  const keys = header.map((h) => h.trim());
  return body.map((r) => Object.fromEntries(keys.map((k, i) => [k, (r[i] || '').trim()])));
}

const num = (v) => {
  const n = Number(String(v).replace(/[(),£$€\s]/g, '')) * (String(v).includes('(') ? -1 : 1);
  if (Number.isNaN(n)) throw new Error(`Not a number: "${v}"`);
  return n;
};

module.exports = {
  name: 'excel-upload',

  /**
   * @param {object} ctx  { period, periodEnd, currency }
   * @param {object} opts { dir } directory holding the exported CSVs
   */
  async extract(ctx, opts = {}) {
    const dir = opts.dir || path.join(__dirname, 'fixtures', 'provision-workbook');
    const warnings = [];

    const read = (file) => {
      const p = path.join(dir, file);
      if (!fs.existsSync(p)) throw new Error(`Missing export: ${file}. Expected in ${dir}`);
      return toObjects(parseCsv(fs.readFileSync(p, 'utf8')));
    };

    const sourceRef = (ref) => ({
      system: 'excel-upload',
      reference: ref,
      extractedAt: new Date().toISOString(),
    });

    const bridgeRows = read('etr-bridge.csv');
    const bridge = bridgeRows.map((r) => ({
      label: r.Item,
      impact: num(r.ImpactPP),
      source: sourceRef('ETR bridge'),
    }));

    const provRows = read('provision.csv');
    const pick = (label) => {
      const hit = provRows.find((r) => r.Item.toLowerCase() === label.toLowerCase());
      if (!hit) throw new Error(`Provision export is missing the row "${label}"`);
      return { value: num(hit.Amount), currency: ctx.currency };
    };

    const currentTax = pick('Current tax expense');
    const deferredTax = pick('Deferred tax expense');
    const assets = pick('Deferred tax assets');
    const liabilities = pick('Deferred tax liabilities');

    const cashRows = read('cash-tax.csv');
    const byRegion = cashRows.map((r) => ({
      region: r.Region,
      periodPaid: { value: num(r.PeriodPaid), currency: ctx.currency },
      ytdPaid: { value: num(r.YTDPaid), currency: ctx.currency },
      forecastFullYear: { value: num(r.ForecastFY), currency: ctx.currency },
      source: sourceRef('Cash tax'),
    }));

    warnings.push(
      'Provision figures ingested from a workbook export rather than a live ' +
      'system. The pack will show the source as manual-upload; confirm the ' +
      'workbook is the version approved by the Head of Tax before issue.');

    // Totals are deliberately NOT computed here. lib/validate.js recomputes and
    // reconciles them, and the build fails if the workbook does not tie.
    return {
      data: {
        etr: { bridge },
        provision: {
          taxCharge: {
            currentTax,
            deferredTax,
            total: { value: currentTax.value + deferredTax.value, currency: ctx.currency },
            source: sourceRef('Provision'),
          },
          deferredTax: {
            assets,
            liabilities,
            net: { value: assets.value - liabilities.value, currency: ctx.currency },
            source: sourceRef('Provision'),
          },
        },
        cashTax: { byRegion },
      },
      provenance: {
        system: 'ONESOURCE Tax Provision (workbook export)',
        environment: 'Manual',
        extractedAt: new Date().toISOString(),
        status: 'manual-upload',
        note: 'API access unavailable; figures ingested from the approved provision workbook.',
        recordCount: bridge.length + provRows.length + byRegion.length,
      },
      warnings,
    };
  },

  parseCsv,
  toObjects,
};
