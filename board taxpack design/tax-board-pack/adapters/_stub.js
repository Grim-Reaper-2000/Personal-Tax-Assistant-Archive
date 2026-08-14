'use strict';

/** Shared helper for unimplemented adapters. Loads a committed fixture if one
 *  exists so downstream work can proceed, otherwise reports itself unavailable
 *  with the investigation notes attached. */

const fs = require('fs');
const path = require('path');

function fromFixture(name, systemLabel, notes) {
  const p = path.join(__dirname, 'fixtures', `${name}.json`);
  if (fs.existsSync(p)) {
    const fixture = JSON.parse(fs.readFileSync(p, 'utf8'));
    return {
      data: fixture.data,
      provenance: {
        system: systemLabel,
        environment: 'Fixture',
        extractedAt: fixture.capturedAt || new Date().toISOString(),
        status: 'cached',
        note: 'Committed fixture, not a live extract. Do not issue a pack built on fixtures.',
        recordCount: fixture.recordCount,
      },
      warnings: ['Built from a committed fixture rather than a live extract.'],
    };
  }
  const err = new Error(`not implemented — ${notes}`);
  err.notImplemented = true;
  throw err;
}

module.exports = { fromFixture };
