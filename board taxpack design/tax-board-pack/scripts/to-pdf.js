#!/usr/bin/env node
'use strict';

/**
 * Print the built HTML to PDF with headless Chromium.
 *
 *   npm i -D playwright && npx playwright install chromium
 *   node scripts/to-pdf.js dist/board-pack.html
 *
 * Chromium is used rather than a PDF library because the pack's layout, page
 * breaks and embedded fonts are defined in CSS. Printing the same file the
 * reviewer saw in the browser guarantees the PDF matches it.
 */

const path = require('path');
const fs = require('fs');

async function main() {
  const input = path.resolve(process.argv[2] || 'dist/board-pack.html');
  const output = input.replace(/\.html$/, '.pdf');

  if (!fs.existsSync(input)) {
    console.error(`Not found: ${input}\nRun node build.js first.`);
    process.exit(2);
  }

  let chromium;
  try {
    ({ chromium } = require('playwright'));
  } catch {
    console.error(
      'Playwright is not installed.\n' +
      '  npm i -D playwright && npx playwright install chromium\n' +
      'Alternatively open the HTML and use the browser Save as PDF button.');
    process.exit(2);
  }

  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto(`file://${input}`, { waitUntil: 'load' });
  await page.emulateMedia({ media: 'print' });
  await page.pdf({
    path: output,
    format: 'A4',
    printBackground: true,
    preferCSSPageSize: true,
    displayHeaderFooter: false,
  });
  await browser.close();

  const kb = (fs.statSync(output).size / 1024).toFixed(0);
  console.log(`Written ${path.relative(process.cwd(), output)} (${kb} KB)`);
}

main().catch((err) => { console.error(err.message); process.exit(1); });
