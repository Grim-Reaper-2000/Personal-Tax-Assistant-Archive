'use strict';

/**
 * Orbitax Global Minimum Tax
 *
 * Feeds: pillarTwo.topUpTax, pillarTwo.readiness, pillarTwo.impactJurisdictions
 *
 * Investigation notes:
 *  - Establish whether top-up tax is available per jurisdiction and whether
 *    transitional safe-harbour outcomes are exposed. The board message depends
 *    on separating cash cost from compliance readiness — they are different
 *    stories and conflating them misleads.
 *  - Readiness status is a project state, not a data output. It likely belongs
 *    in the HighQ register alongside the risks rather than here.
 */

const { fromFixture } = require('./_stub');

module.exports = {
  name: 'orbitax-gmt',

  async extract(ctx, credentials) {
    // TODO: implement. Until then, fall back to a fixture if one is committed.
    return fromFixture('orbitax-gmt', 'Orbitax Global Minimum Tax', 'confirm available GloBE outputs and granularity');
  },
};
