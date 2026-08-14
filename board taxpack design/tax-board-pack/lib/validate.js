'use strict';

/**
 * Validation and reconciliation.
 *
 * This module exists to enforce the project's first rule: a language model may
 * draft narrative, but it must never produce a number that reaches the board.
 * Every derived figure in the pack is recomputed here from its components and
 * checked against the value supplied by the adapter. A mismatch fails the build.
 *
 * If you are tempted to relax a tolerance to make a build pass, the adapter is
 * wrong. Fix the adapter.
 */

const TOLERANCE_PP = 0.05;   // percentage points, for ETR reconciliation
const TOLERANCE_CCY = 0.01;  // currency units, for monetary reconciliation

class ValidationError extends Error {}

function fail(errors, msg) {
  errors.push(msg);
}

function sum(values) {
  return values.reduce((a, b) => a + b, 0);
}

function round(n, dp = 2) {
  return Math.round(n * 10 ** dp) / 10 ** dp;
}

/** Required-field walk. Deliberately small — the JSON Schema is the full contract;
 *  this catches the handful of omissions that would render as "undefined". */
function checkRequired(data, errors) {
  const top = [
    'meta', 'executiveSummary', 'etr', 'cashTax', 'risk', 'controversy',
    'pillarTwo', 'provision', 'opportunities', 'compliance', 'governance',
    'outlook', 'provenance',
  ];
  for (const key of top) {
    if (!data[key]) fail(errors, `Missing top-level section: ${key}`);
  }
  if (data.meta) {
    for (const key of ['entityName', 'period', 'reportingCurrency', 'status']) {
      if (!data.meta[key]) fail(errors, `meta.${key} is required`);
    }
  }
}

/** The ETR bridge must reconcile to the reported rate. This is the single most
 *  scrutinised number in the pack. */
function checkEtrBridge(data, errors) {
  const etr = data.etr;
  if (!etr || !Array.isArray(etr.bridge) || etr.bridge.length === 0) return;

  const bridged = sum(etr.bridge.map((s) => s.impact));
  const delta = Math.abs(bridged - etr.current);
  if (delta > TOLERANCE_PP) {
    fail(errors,
      `ETR bridge does not reconcile: steps sum to ${round(bridged, 2)}% but ` +
      `etr.current is ${etr.current}% (difference ${round(delta, 2)}pp, ` +
      `tolerance ${TOLERANCE_PP}pp). Add the missing reconciling item to etr.bridge.`);
  }

  const first = etr.bridge[0];
  if (first && Math.abs(first.impact - etr.statutoryRate) > TOLERANCE_PP) {
    fail(errors,
      `First ETR bridge step (${first.impact}%) should be the statutory rate ` +
      `(${etr.statutoryRate}%). The waterfall renders from this assumption.`);
  }

  if (etr.targetRange) {
    const { low, high } = etr.targetRange;
    if (low >= high) fail(errors, 'etr.targetRange.low must be below high');
  }
}

function checkProvision(data, errors) {
  const p = data.provision;
  if (!p) return;

  if (p.taxCharge) {
    const { currentTax, deferredTax, total } = p.taxCharge;
    if (currentTax && deferredTax && total) {
      const computed = currentTax.value + deferredTax.value;
      if (Math.abs(computed - total.value) > TOLERANCE_CCY) {
        fail(errors,
          `provision.taxCharge does not reconcile: current (${currentTax.value}) + ` +
          `deferred (${deferredTax.value}) = ${round(computed)}, but total is ${total.value}.`);
      }
    }
  }

  if (p.deferredTax) {
    const { assets, liabilities, net } = p.deferredTax;
    if (assets && liabilities && net) {
      const computed = assets.value - liabilities.value;
      if (Math.abs(computed - net.value) > TOLERANCE_CCY) {
        fail(errors,
          `provision.deferredTax does not reconcile: assets (${assets.value}) - ` +
          `liabilities (${liabilities.value}) = ${round(computed)}, but net is ${net.value}.`);
      }
    }
  }
}

function checkExposureMovement(data, errors) {
  const m = data.controversy && data.controversy.exposureMovement;
  if (!m || !m.opening || !m.closing) return;

  const moves = ['settlements', 'newIssues', 'remeasurement']
    .map((k) => (m[k] ? m[k].value : 0));
  const computed = m.opening.value + sum(moves);
  if (Math.abs(computed - m.closing.value) > TOLERANCE_CCY) {
    fail(errors,
      `controversy.exposureMovement does not reconcile: opening (${m.opening.value}) ` +
      `plus movements (${round(sum(moves))}) = ${round(computed)}, but closing is ` +
      `${m.closing.value}.`);
  }
}

function checkCurrencyConsistency(data, errors) {
  const expected = data.meta && data.meta.reportingCurrency;
  if (!expected) return;
  const offenders = new Set();

  (function walk(node, path) {
    if (node === null || typeof node !== 'object') return;
    if (Array.isArray(node)) {
      node.forEach((v, i) => walk(v, `${path}[${i}]`));
      return;
    }
    if (typeof node.currency === 'string' && node.currency !== expected) {
      offenders.add(`${path} (${node.currency})`);
    }
    for (const [k, v] of Object.entries(node)) walk(v, path ? `${path}.${k}` : k);
  })(data, '');

  if (offenders.size > 0) {
    fail(errors,
      `Monetary values not in the reporting currency (${expected}). The pack does ` +
      `not translate — the adapter must. Offending paths: ${[...offenders].join(', ')}`);
  }
}

/** Every figure that reaches the board must be traceable. Judgement-based
 *  sections are allowed to be manual, but the asserter must be named. */
function checkProvenance(data, errors, warnings) {
  const prov = data.provenance;
  if (!prov) return;
  if (!Array.isArray(prov.sources) || prov.sources.length === 0) {
    fail(errors, 'provenance.sources must list at least one system.');
  }

  const noDrillThrough = [];

  (function walk(node, path) {
    if (node === null || typeof node !== 'object') return;
    // The provenance appendix describes extracts, not individual figures — it has
    // its own shape and must not be walked as if it held sourceRefs.
    if (path === 'provenance') return;
    if (Array.isArray(node)) {
      node.forEach((v, i) => walk(v, `${path}[${i}]`));
      return;
    }
    if (node.system && node.extractedAt !== undefined) {
      const needsAsserter = node.system === 'manual' || node.system === 'highq';
      if (needsAsserter && !node.assertedBy) {
        fail(errors,
          `${path}.assertedBy is required when system is "${node.system}" — a human ` +
          `judgement in a board pack needs a named owner.`);
      }
      if (!node.drillThroughUrl && node.system !== 'manual') {
        noDrillThrough.push(`${path} (${node.system})`);
      }
    }
    for (const [k, v] of Object.entries(node)) walk(v, path ? `${path}.${k}` : k);
  })(data, '');

  if (noDrillThrough.length) {
    const shown = noDrillThrough.slice(0, 3).join(', ');
    const more = noDrillThrough.length > 3 ? `, and ${noDrillThrough.length - 3} more` : '';
    warnings.push(
      `${noDrillThrough.length} figure(s) have no drillThroughUrl, so the Audit ` +
      `Committee cannot trace them back to source: ${shown}${more}.`);
  }

  const unavailable = (prov.sources || []).filter((s) => s.status === 'unavailable');
  for (const s of unavailable) {
    warnings.push(`Source "${s.system}" reported unavailable. Affected sections will render with a manual-input badge.`);
  }
}

function checkBoardReadability(data, warnings) {
  const es = data.executiveSummary;
  if (!es) return;
  if (es.thirtySecondSummary && es.thirtySecondSummary.split(/\s+/).length > 120) {
    warnings.push('executiveSummary.thirtySecondSummary is over 120 words. The CFO reads this in 30 seconds — tighten it.');
  }
  const reg = data.pillarTwo && data.pillarTwo.otherRegulatory;
  if (Array.isArray(reg) && reg.length > 6) {
    warnings.push(`pillarTwo.otherRegulatory has ${reg.length} items. The board wants material changes only — raise the materiality threshold.`);
  }
  const risks = data.outlook && data.outlook.topRisks;
  if (Array.isArray(risks) && risks.length > 5) {
    warnings.push('outlook.topRisks should hold at most five items.');
  }
}

/**
 * @param {object} data parsed pack data
 * @returns {{errors: string[], warnings: string[], derived: object}}
 */
function validate(data) {
  const errors = [];
  const warnings = [];

  checkRequired(data, errors);
  checkEtrBridge(data, errors);
  checkProvision(data, errors);
  checkExposureMovement(data, errors);
  checkCurrencyConsistency(data, errors);
  checkProvenance(data, errors, warnings);
  checkBoardReadability(data, warnings);

  // Totals the render layer needs. Computed here, once, so no template ever
  // does arithmetic inline.
  const derived = {};
  if (data.cashTax && Array.isArray(data.cashTax.byRegion)) {
    derived.cashTaxTotals = {
      periodPaid: round(sum(data.cashTax.byRegion.map((r) => r.periodPaid.value))),
      ytdPaid: round(sum(data.cashTax.byRegion.map((r) => r.ytdPaid.value))),
      forecastFullYear: round(sum(data.cashTax.byRegion.map((r) => r.forecastFullYear.value))),
    };
  }
  if (data.cashTax && Array.isArray(data.cashTax.forecast)) {
    derived.cashTaxForecastNet = round(sum(data.cashTax.forecast.map((f) => f.amount.value)));
  }
  if (data.opportunities && Array.isArray(data.opportunities.delivered)) {
    derived.valueDelivered = round(sum(data.opportunities.delivered.map((o) => o.value.value)));
  }
  if (data.opportunities && Array.isArray(data.opportunities.pipeline)) {
    derived.pipelineLow = round(sum(data.opportunities.pipeline.map((o) => o.estimatedValue.low)));
    derived.pipelineHigh = round(sum(data.opportunities.pipeline.map((o) => o.estimatedValue.high)));
  }
  if (data.risk && Array.isArray(data.risk.register)) {
    const withExposure = data.risk.register.filter((r) => r.exposure);
    derived.exposureLow = round(sum(withExposure.map((r) => r.exposure.low)));
    derived.exposureHigh = round(sum(withExposure.map((r) => r.exposure.high)));
  }

  return { errors, warnings, derived };
}

module.exports = { validate, ValidationError, round, sum };
