'use strict';

/**
 * ONESOURCE Statutory Reporting
 *
 * Feeds: provision entity-level detail, appendix jurisdiction analysis
 *
 * Investigation notes:
 *  - Decide early whether the tax charge is retrievable as structured data per
 *    entity or only inside a rendered statutory account. If only rendered,
 *    parsing is likely not worth it — the group consolidation is the better
 *    source and this adapter should be dropped rather than forced.
 *  - Useful even if the provision path stays blocked: entity-level charges give
 *    a cross-check on the group numbers, which is worth having.
 */

const { fromFixture } = require('./_stub');

module.exports = {
  name: 'osr',

  async extract(ctx, credentials) {
    // TODO: implement. Until then, fall back to a fixture if one is committed.
    return fromFixture('osr', 'ONESOURCE Statutory Reporting', 'determine whether the tax note is available as structured data');
  },
};
