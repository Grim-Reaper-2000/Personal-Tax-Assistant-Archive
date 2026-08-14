#!/usr/bin/env node
'use strict';

/**
 * Build a board tax pack from a canonical JSON data file.
 *
 *   node build.js --data data/q2-2026-sample.json
 *   node build.js --data data/q2-2026-sample.json --out dist/q2-2026.html
 *   node build.js --data data/q2-2026-sample.json --allow-warnings
 *
 * Exits non-zero if any figure fails to reconcile. That is the point: a pack
 * that does not tie must never reach a distribution list.
 */

const fs = require('fs');
const path = require('path');
const { validate } = require('./lib/validate');
const { render } = require('./lib/render');

function arg(name, fallback) {
  const i = process.argv.indexOf(`--${name}`);
  return i > -1 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}
const flag = (name) => process.argv.includes(`--${name}`);

const ROOT = __dirname;
const dataPath = path.resolve(ROOT, arg('data', 'data/q2-2026-sample.json'));
const outPath = path.resolve(ROOT, arg('out', 'dist/board-pack.html'));

function embedFonts() {
  const dir = path.join(ROOT, 'assets', 'fonts');
  const faces = [
    ['Clario-Regular.woff2', 400],
    ['Clario-Medium.woff2', 500],
    ['Clario-Bold.woff2', 700],
  ];
  return faces.map(([file, weight]) => {
    const p = path.join(dir, file);
    if (!fs.existsSync(p)) {
      console.warn(`  ! Font missing: ${file} — the pack will fall back to Arial.`);
      return '';
    }
    const b64 = fs.readFileSync(p).toString('base64');
    return `@font-face{font-family:'Clario';src:url(data:font/woff2;base64,${b64}) format('woff2');font-weight:${weight};font-style:normal;font-display:swap;}`;
  }).join('\n');
}

function readLogo() {
  const p = path.join(ROOT, 'assets', 'tr-logo.svg');
  if (!fs.existsSync(p)) {
    console.warn('  ! assets/tr-logo.svg missing — cover will render without the logo.');
    return '';
  }
  return fs.readFileSync(p, 'utf8').replace(/<\?xml[^>]*\?>/, '').trim();
}

function main() {
  console.log(`\nBoard tax pack build`);
  console.log(`  data: ${path.relative(ROOT, dataPath)}`);

  if (!fs.existsSync(dataPath)) {
    console.error(`\n  FAIL  Data file not found: ${dataPath}`);
    process.exit(2);
  }

  let data;
  try {
    data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));
  } catch (err) {
    console.error(`\n  FAIL  Could not parse JSON: ${err.message}`);
    process.exit(2);
  }

  const { errors, warnings, derived } = validate(data);

  if (warnings.length) {
    console.log(`\n  ${warnings.length} warning(s):`);
    warnings.forEach((w) => console.log(`    - ${w}`));
  }

  if (errors.length) {
    console.error(`\n  FAIL  ${errors.length} reconciliation error(s):`);
    errors.forEach((e) => console.error(`    - ${e}`));
    console.error('\n  No output written. Fix the adapter, not the tolerance.\n');
    process.exit(1);
  }

  if (warnings.length && !flag('allow-warnings')) {
    console.log('\n  Warnings present. Continuing (pass --allow-warnings to silence this note).');
  }

  const css = fs.readFileSync(path.join(ROOT, 'templates', 'pack.css'), 'utf8');
  const html = render(data, derived, {
    css,
    fontCss: embedFonts(),
    logoSvg: readLogo(),
    confidentiality: arg('confidentiality', 'Confidential'),
  });

  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  fs.writeFileSync(outPath, html, 'utf8');

  console.log(`\n  PASS  All derived totals reconcile.`);
  console.log(`  Reconciled: ETR bridge, tax charge, deferred tax, exposure movement.`);
  console.log(`  Computed:   cash tax totals, net forecast, value delivered, pipeline, aggregate exposure.`);
  console.log(`\n  Written: ${path.relative(ROOT, outPath)} (${(html.length / 1024).toFixed(0)} KB)`);
  console.log(`  To produce the PDF, open the file and use Save as PDF, or run:`);
  console.log(`    npx playwright install chromium && node scripts/to-pdf.js ${path.relative(ROOT, outPath)}\n`);
}

main();
