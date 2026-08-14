#!/usr/bin/env node
'use strict';

/**
 * Phase 1 demonstration harness — TASKS.md: "Build a pack containing only the
 * compliance and governance sections and confirm it renders and reconciles."
 *
 * This is NOT the production pipeline. adapters/index.js is the real orchestrator, and
 * it can't be used for this yet: 5 of its 6 adapters are still stubs, so running it now
 * would fail checkRequired on every section they own (etr, cashTax, risk, controversy,
 * pillarTwo, provision, opportunities). Once Phase 2/3 land, retire this script and use
 * adapters/index.js directly.
 *
 * What this does instead: take the existing full sample dataset (which already has
 * realistic placeholder data in every required section) and overlay ONLY
 * data.compliance with a real live extract from tax-calendar.js. Every other section
 * stays sample data, clearly so — this proves the live extraction and the render/
 * reconcile pipeline work end to end, without pretending the whole pack is real.
 *
 *   node scripts/demo-phase1-live-compliance.js
 *   node scripts/demo-phase1-live-compliance.js --period "Q2 2026" --period-end 2026-06-30
 */

const fs = require('fs');
const path = require('path');
const taxCalendar = require('../adapters/tax-calendar');

function arg(name, fallback) {
  const i = process.argv.indexOf(`--${name}`);
  return i > -1 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}

async function main() {
  const ctx = {
    period: arg('period', 'Q2 2026'),
    periodEnd: arg('period-end', '2026-06-30'),
    currency: arg('currency', 'GBP'),
  };

  console.log(`\nPhase 1 demo — live Tax Calendar extract, sample data everywhere else`);
  console.log(`  period: ${ctx.period} (ending ${ctx.periodEnd})\n`);

  const samplePath = path.join(__dirname, '..', 'data', 'q2-2026-sample.json');
  const sample = JSON.parse(fs.readFileSync(samplePath, 'utf8'));

  const result = await taxCalendar.extract(ctx, {});

  if (result.warnings && result.warnings.length) {
    console.log('  Warnings from tax-calendar.js:');
    result.warnings.forEach((w) => console.log(`    - ${w}`));
  }

  if (result.provenance.status === 'unavailable') {
    console.error(`\n  Tax Calendar extraction unavailable: ${result.provenance.note}`);
    console.error('  Falling back to the sample compliance section unchanged.\n');
  } else {
    console.log(`\n  Live extract OK — ${result.provenance.recordCount} obligations, status: live.`);
    sample.compliance = { ...sample.compliance, ...result.data.compliance };
    sample.provenance = sample.provenance || { sources: [] };
    sample.provenance.sources = [
      ...(sample.provenance.sources || []).filter((s) => s.system !== 'tax-calendar'),
      result.provenance,
    ];
  }

  const outPath = path.join(__dirname, '..', 'data', 'phase1-live-compliance.json');
  fs.writeFileSync(outPath, JSON.stringify(sample, null, 2));
  console.log(`\n  Written: ${path.relative(path.join(__dirname, '..'), outPath)}`);
  console.log(`  Next:    node build.js --data data/phase1-live-compliance.json --out dist/phase1-demo.html\n`);
}

main().catch((err) => { console.error(`\n  FAIL  ${err.stack}\n`); process.exit(1); });
