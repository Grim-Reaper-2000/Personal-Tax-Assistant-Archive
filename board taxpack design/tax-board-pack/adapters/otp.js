'use strict';

/**
 * ONESOURCE Tax Provision
 *
 * Feeds: etr, provision, cashTax.byRegion, controversy uncertain tax positions
 *
 * Investigation notes:
 *  - BLOCKED. Data access is not currently available. Do not let this stall the
 *    project: implement excel-fallback.js against an agreed workbook template so
 *    the pack is usable now, then swap the source when access lands. Because
 *    both paths emit the same schema slice, that swap is a configuration change.
 *  - The interim workbook needs only: statutory rate, each reconciling item as a
 *    signed percentage-point impact, current and deferred tax expense, deferred
 *    tax assets and liabilities, and cash taxes paid by region. Resist scope
 *    creep — a short template gets returned, a long one does not.
 *  - When access is restored, the first test is that the bridge reconciles to
 *    the reported rate within 0.05pp without a plug figure.
 */

const { fromFixture } = require('./_stub');

module.exports = {
  name: 'otp',

  async extract(ctx, credentials) {
    // TODO: implement. Until then, fall back to a fixture if one is committed.
    return fromFixture('otp', 'ONESOURCE Tax Provision', 'API access unavailable; build the Excel ingest path first');
  },
};
