'use strict';

/**
 * ONESOURCE Corporate Tax UK
 *
 * Feeds: etr.bridge R&D and patent box steps, cashTax.byRegion UK line, opportunities.delivered UK incentives
 *
 * Investigation notes:
 *  - The bridge needs percentage-point impacts, which requires both the benefit
 *    amount and the profit-before-tax denominator from the same extraction.
 *    Confirm the denominator matches the one used in the group provision, or the
 *    bridge will not reconcile and the build will fail.
 *  - R&D and patent box must come through as discrete amounts, not merely as an
 *    effect on the final liability.
 *  - Loss relief and group relief assumptions feed
 *    provision.recoverabilityFocus, which the Audit Committee reads closely.
 */

const { fromFixture } = require('./_stub');

module.exports = {
  name: 'oct-uk',

  async extract(ctx, credentials) {
    // TODO: implement. Until then, fall back to a fixture if one is committed.
    return fromFixture('oct-uk', 'ONESOURCE Corporate Tax UK', 'locate the computation output export');
  },
};
