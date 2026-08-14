'use strict';

/**
 * HighQ registers
 *
 * Feeds: risk.register, controversy.openCases, governance.controls, opportunities manual lines
 *
 * Investigation notes:
 *  - Start here. HighQ MCP connectors are already available and expose iSheet
 *    APIs, so this is the quickest route to a section no other system can fill.
 *  - Design the iSheet columns to match the schema field names exactly, so this
 *    adapter is a straight mapping rather than a translation layer.
 *  - Every row needs an owner and a last-reviewed date. The schema requires
 *    assertedBy for anything sourced here, and the build fails without it — by
 *    design, because an unowned risk rating in a board pack is worse than none.
 *  - Carry rows forward between quarters so the pack can show movement. A risk
 *    register without history cannot support a trend column.
 */

const { fromFixture } = require('./_stub');

module.exports = {
  name: 'highq-registers',

  async extract(ctx, credentials) {
    // TODO: implement. Until then, fall back to a fixture if one is committed.
    return fromFixture('highq-registers', 'HighQ registers', 'design the iSheets first, then map them');
  },
};
