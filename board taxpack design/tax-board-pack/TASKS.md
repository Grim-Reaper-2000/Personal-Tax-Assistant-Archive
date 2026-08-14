# Work backlog

Phased so that no phase is blocked on ONESOURCE Tax Provision access. Each phase
ends in something demonstrable rather than a partially wired integration.

## Phase 1 — Compliance pack from the tax calendar

Proves the pipeline end to end against a system we can already reach, and is a
useful deliverable on its own.

- [x] Establish how obligation data leaves ONESOURCE Tax Calendar: API, scheduled
      export, or report. Record the answer in `adapters/README.md`. — DONE 2026-08-07,
      confirmed live: REST API, `due-dates/v1`, all fields verified against 767 real
      obligations on GFN.
- [ ] Agree the definition of "filed" with the tax team. Prepared-but-unapproved
      must not count toward the board metric. — Proposed 2026-08-07 from live status
      data (`isCompleteState` already excludes `Approved/Signed-off`) — see
      `adapters/README.md`. Awaiting confirmation before coding.
- [x] Implement `adapters/tax-calendar.js` — DONE 2026-08-07. Calls the Agent Josh
      backend's new `/board-pack/calendar/obligations` endpoint (paginated, correctly
      joins isCompleteState — see BACKLOG.md #3 for the bug this works around).
      Fixture NOT YET committed — run `npm run demo:phase1` against a live backend
      first, see below.
- [ ] Build a pack containing only the compliance and governance sections and
      confirm it renders and reconciles. — Harness written
      (`scripts/demo-phase1-live-compliance.js`, `npm run demo:phase1`): overlays a
      real live extract onto the sample dataset's other 11 sections (full
      `adapters/index.js` can't run yet — 5 adapters are still stubs). NOT YET RUN
      against a live backend — needs `start.bat` running, then
      `npm run demo:phase1` from this folder. Once it runs clean, commit the fixture
      captured by that run under `adapters/fixtures/`.
- [ ] Show it to one Head of Tax and write down what they ask for that is missing.

**Scope decision, 2026-08-07:** stopping here for now. Tax Calendar data is confirmed
solid, but OTP is still blocked (0/27 datasets matched on a live group test) and a
7-entity OCT/OSR group only produced 1 usable PCTCT figure — Phase 2/3 and any
consolidated multi-entity pack would be spending effort against data that isn't ready.
Resume once OTP access (or its Excel fallback) is sorted and a consistent demo entity
group exists across OCT/OSR/OTP.

## Phase 2 — HighQ registers for the judgement sections

The sections that get the most board discussion and that no ONESOURCE product
holds.

- [ ] Design the risk register iSheet. Column names must match
      `schema/board-pack.schema.json` exactly.
- [ ] Design the controversy tracker iSheet, including amount provided as
      distinct from gross exposure. This tracker is also the confirmed source for
      `compliance.metrics.materialAuditFindings` (decided 2026-08-07 — see
      `adapters/README.md`, Tax Calendar section) — a count of open/material rows.
      Not OCT/OSR review queries (those are internal QC, not audit findings) and not
      OTP (no confirmed endpoint for this).
- [ ] Design the governance controls iSheet.
- [ ] Implement `adapters/highq-registers.js` over the existing HighQ MCP
      connector.
- [ ] Implement quarter-on-quarter carry-forward so the trend column has a basis.
- [ ] Confirm the build still fails when a row has no named owner. That failure
      is the feature.

## Phase 3 — Provision and rate bridge

- [ ] Agree the interim workbook template with the tax team. Resist additions:
      the template in `adapters/excel-fallback.js` is already sufficient.
- [ ] Wire `excel-fallback.js` into the orchestrator behind a source flag.
- [ ] Produce a full nine-section pack from live calendar plus HighQ plus the
      workbook. This is the first genuinely complete pack.
- [ ] In parallel, resolve ONESOURCE Tax Provision data access.
- [ ] Implement `adapters/otp.js`. Acceptance test: the bridge reconciles to the
      reported rate within 0.05pp with no plug figure.
- [ ] Verify the same dataset produces identical output through both paths.

## Phase 4 — Narrative layer

Only after the numbers are trustworthy. Commentary on figures that keep moving is
wasted effort.

- [ ] Compute period-on-period deltas for every headline figure and expose them
      to the narrative step.
- [ ] Draft the ETR movement commentary, the cash tax variance explanation and
      the thirty-second CFO summary from those deltas.
- [ ] Add anomaly flags: a rate outside the approved range, an exposure movement
      above a threshold, a filing percentage below target.
- [ ] Build the review loop — the model drafts, the Head of Tax edits, the pack
      re-renders. Editing must not require touching JSON by hand.
- [ ] Enforce in code that the narrative step cannot write to a numeric field.

## Phase 5 — Distribution

- [ ] PPTX export from the same canonical dataset for the ten-slide version.
- [ ] Publish to a HighQ site with version history, so the pack has an audit
      trail and prior quarters stay retrievable.
- [ ] Approval workflow: draft, in review, approved. The watermark is already
      driven by `meta.status`.
- [ ] Board member follow-up questions answered against the canonical dataset
      rather than the rendered document.

## Deliberately out of scope for now

- Indirect tax. Different audience, different cadence, different data.
- Transfer pricing documentation. Related but a separate deliverable.
- Real-time dashboards. The board meets quarterly; a quarterly artifact is the
  right shape.

## Reuse worth remembering

The same canonical dataset should also produce the Senior Accounting Officer
certification, the published tax strategy, and the country-by-country reporting
narrative. Keep the schema general enough that those are additions rather than
rewrites — it is a stronger case than the board pack alone.
