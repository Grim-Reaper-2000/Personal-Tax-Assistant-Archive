'use strict';

/**
 * Adapter orchestrator. Runs every registered adapter, merges the slices into a
 * single canonical dataset, and writes it for build.js to consume.
 *
 *   node adapters/index.js --period "Q3 2026" --out data/q3-2026.json
 *
 * An adapter that fails does not stop the run. It records itself as unavailable
 * in provenance so the gap is visible in the finished pack rather than silent.
 */

const fs = require('fs');
const path = require('path');

const ADAPTERS = [
  require('./tax-calendar'),
  require('./oct-uk'),
  require('./osr'),
  require('./otp'),
  require('./orbitax-gmt'),
  require('./highq-registers'),
];

/** Deep merge that refuses to overwrite. Two adapters claiming the same field is
 *  a design error and should surface as one, not be resolved by ordering. */
function merge(target, source, owner, conflicts, pathPrefix = '') {
  for (const [key, value] of Object.entries(source)) {
    const p = pathPrefix ? `${pathPrefix}.${key}` : key;
    if (value === undefined) continue;
    if (Array.isArray(value) || value === null || typeof value !== 'object') {
      if (target[key] !== undefined) {
        conflicts.push(`${p} claimed by both ${target.__owner__ || 'earlier adapter'} and ${owner}`);
        continue;
      }
      target[key] = value;
    } else {
      target[key] = target[key] || {};
      merge(target[key], value, owner, conflicts, p);
    }
  }
  return target;
}

async function run(ctx, credentials) {
  const data = {};
  const sources = [];
  const warnings = [];
  const conflicts = [];

  for (const adapter of ADAPTERS) {
    process.stdout.write(`  ${adapter.name.padEnd(22)}`);
    try {
      const result = await adapter.extract(ctx, credentials);
      merge(data, result.data || {}, adapter.name, conflicts);
      if (result.provenance) sources.push(result.provenance);
      (result.warnings || []).forEach((w) => warnings.push(`${adapter.name}: ${w}`));
      console.log(result.provenance ? result.provenance.status : 'ok');
    } catch (err) {
      console.log(`unavailable (${err.message})`);
      sources.push({
        system: adapter.name,
        extractedAt: new Date().toISOString(),
        status: 'unavailable',
        note: err.message,
      });
      warnings.push(`${adapter.name}: extraction failed — ${err.message}`);
    }
  }

  if (conflicts.length) {
    console.error('\n  Field ownership conflicts:');
    conflicts.forEach((c) => console.error(`    - ${c}`));
    throw new Error('Two adapters claim the same field. Fix adapter ownership.');
  }

  data.provenance = {
    generatedAt: new Date().toISOString(),
    generatedBy: 'Agent Josh adapters',
    sources,
    manualInputs: data.provenance ? data.provenance.manualInputs : [],
  };

  return { data, warnings };
}

if (require.main === module) {
  const arg = (n, d) => {
    const i = process.argv.indexOf(`--${n}`);
    return i > -1 && process.argv[i + 1] ? process.argv[i + 1] : d;
  };
  const ctx = {
    period: arg('period', 'Q2 2026'),
    periodEnd: arg('period-end', '2026-06-30'),
    currency: arg('currency', 'GBP'),
  };
  console.log(`\nExtracting for ${ctx.period}\n`);
  run(ctx, {})
    .then(({ data, warnings }) => {
      const out = path.resolve(__dirname, '..', arg('out', 'data/extracted.json'));
      fs.mkdirSync(path.dirname(out), { recursive: true });
      fs.writeFileSync(out, JSON.stringify(data, null, 2));
      if (warnings.length) {
        console.log('\n  Warnings:');
        warnings.forEach((w) => console.log(`    - ${w}`));
      }
      console.log(`\n  Written ${out}`);
      console.log('  Next: node build.js --data ' + path.relative(path.join(__dirname, '..'), out) + '\n');
    })
    .catch((err) => { console.error(`\n  ${err.message}\n`); process.exit(1); });
}

module.exports = { run, merge };
