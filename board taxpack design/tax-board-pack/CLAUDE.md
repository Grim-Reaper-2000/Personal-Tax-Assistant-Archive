# Agent Josh — Board Tax Pack Generator

## What this project is

A pipeline that turns data held across the ONESOURCE suite into a board-ready
tax report as HTML and PDF. The audience is the Board, the CFO and the Audit
Committee — not the tax department.

The pack has ten sections: executive summary with RAG dashboard, effective tax
rate and bridge, cash tax, tax risk, audit and controversy, Pillar Two and
regulatory change, provision and deferred tax, strategy and value creation,
compliance metrics, and governance. Weighting is roughly 30% performance,
50% risk, 20% forward outlook. It is deliberately not a compliance report.

## Current state

Working: the render pipeline. `build.js` reads a canonical JSON file, validates
and reconciles it, and emits a static print-ready HTML document. Run
`node build.js` to see it against sample data.

Not working: the extraction. Every adapter in `adapters/` is a stub. **That is
the work.** Your job is to figure out how to populate the canonical JSON from
real systems.

## The architecture, and why

```
ONESOURCE systems ──▶ adapters/ ──▶ canonical JSON ──▶ build.js ──▶ HTML/PDF
                                          ▲
                     HighQ iSheets ───────┤
                     (risk, controversy)  │
                     narrative layer ─────┘
                     (commentary only)
```

`schema/board-pack.schema.json` is the contract and the most important file in
the repo. Adapters produce it; the renderer consumes it. Neither knows anything
about the other. This decoupling exists for a specific reason: we cannot
currently get data out of ONESOURCE Tax Provision, and we refuse to let that
block the rest of the build. Write adapters against the schema, not against
whatever API you happen to find first.

## Hard rules — do not break these

1. **Never compute a reportable figure with a language model.** Every number
   comes from a system query or a named human assertion. `lib/validate.js`
   recomputes each derived total and fails the build on a mismatch. If a build
   fails, the adapter is wrong — do not widen the tolerance.

2. **Every figure carries provenance.** A `sourceRef` records the system, the
   record reference, the extraction timestamp and a drill-through URL. Sections
   sourced from human judgement must name who asserted them (`assertedBy`), and
   they render with a visible "management estimate" badge. An Audit Committee
   that asks "where did 22.1% come from" must get an answer from the document.

3. **No client-side JavaScript in the output.** The pack is a static archival
   document. It must render identically in five years with no network access.
   The only script in the output is the print button, which is marked
   `.no-print`.

4. **The model drafts narrative, never data.** Acceptable model output:
   commentary explaining a movement, anomaly flags, the thirty-second CFO
   summary. Unacceptable: any figure, total, percentage or rating.

5. **Materiality.** The board wants material regulatory changes, not all 147 of
   them. Filter in the adapter, not in the template.

6. **Brand.** The output follows Thomson Reuters brand: Clario, TR Orange
   (#D64000) on every asset, one foundational colour (Bold Navy #011B35 here,
   appropriate for finance and risk content), logo and copyright footer on every
   page, Title Case headings and sentence case body. One deliberate override is
   recorded: RAG status needs three hues, which breaches the one-secondary-pair
   rule. Every chip therefore also carries a letter and a text label so the pack
   never depends on colour alone.

## How to approach the extraction

Do not guess at API shapes. For each system, in this order:

1. Check whether an MCP connector already exists for it and inspect the tools it
   exposes. HighQ connectors are already available and expose iSheet and
   document APIs.
2. Find the published API documentation for the product and read the
   authentication model and the report or export endpoints before writing code.
3. Where no API exists, establish what scheduled export the product can produce
   (CSV, Excel, XML) and write an adapter that ingests that instead. A scheduled
   export ingested reliably beats an API integration that does not exist.
4. Write the adapter to emit its slice of the canonical schema, with a fixture
   captured from a real response saved under `adapters/fixtures/`. Fixtures let
   the rest of the work proceed when a system is unreachable.

Record what you learn in `adapters/README.md`. That file is the memory of this
investigation — assume the next session starts with no context beyond it.

## The sections with no system of record

Tax risk, audit and controversy, governance and part of value creation do not
live in ONESOURCE. They live in the Head of Tax's judgement. The proposal here
is to persist them as HighQ iSheets — one row per risk, per open case, per
control — and have the adapter read them through the HighQ MCP connector. This
gives a record that carries forward between quarters, a named owner per row, and
an audit trail of who changed what. It is also where the tax team already keeps
controversy documents.

Do not solve this by prompting a model to invent risk ratings.

## Commands

```
node build.js                                  # build from sample data
node build.js --data data/<file>.json          # build from another dataset
node build.js --out dist/q2-2026.html
node scripts/to-pdf.js dist/board-pack.html    # requires playwright chromium
```

## Definition of done for a phase

A phase is complete when: the adapter runs unattended against a real
environment, a fixture is committed, `node build.js` passes with no
reconciliation errors, and the provenance appendix shows the source as `live`
rather than `manual-upload`.
