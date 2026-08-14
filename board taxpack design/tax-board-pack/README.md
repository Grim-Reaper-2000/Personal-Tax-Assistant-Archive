# Agent Josh — Board Tax Pack Generator

Turns ONESOURCE data into a board-ready tax report as HTML and PDF.

## Quick start

```bash
node build.js                        # build the pack from sample data
open dist/board-pack.html            # review, then Save as PDF from the browser
```

Optional, for unattended PDF generation:

```bash
npm i -D playwright && npx playwright install chromium
node scripts/to-pdf.js dist/board-pack.html
```

## What is here

| Path | Purpose |
|---|---|
| `schema/board-pack.schema.json` | **The contract.** Adapters produce this; the renderer consumes it |
| `data/q2-2026-sample.json` | Sample dataset with illustrative figures |
| `lib/validate.js` | Recomputes and reconciles every derived total; fails the build on a mismatch |
| `lib/render.js` | Emits the static HTML pack |
| `templates/pack.css` | Thomson Reuters print stylesheet |
| `adapters/` | One module per source system. All stubs — this is the work |
| `build.js` | Validate, render, write |
| `CLAUDE.md` | Project brief and hard rules |
| `TASKS.md` | Phased backlog |

## The two ideas worth understanding

**The schema is the decoupling point.** We cannot currently get data out of
ONESOURCE Tax Provision. Rather than let that block everything, adapters are
written against the schema instead of against whatever API is reachable. The
Excel fallback and the eventual live integration emit the same slice, so
swapping between them is a configuration change.

**The build refuses to produce a pack that does not tie.** The rate bridge, tax
charge, deferred tax and exposure movement are all recomputed from components
and checked. A mismatch stops the build with a message naming the discrepancy.
Try it:

```bash
node build.js --data data/q2-2026-sample.json    # passes
# edit etr.current to 21.4, then rebuild:
#   FAIL  ETR bridge does not reconcile: steps sum to 22.1% but etr.current is 21.4%
```

A language model drafts commentary in this pipeline. It never produces a figure.

## Adding a period

1. Run the adapters: `node adapters/index.js --period "Q3 2026" --out data/q3-2026.json`
2. Fill any gaps the adapters could not reach.
3. Build: `node build.js --data data/q3-2026.json --out dist/q3-2026.html`
4. Set `meta.status` to `approved` once signed off, which removes the draft stamp.

## Sample figures

Everything in `data/q2-2026-sample.json` is illustrative and relates to a
fictional group. It exists so the render layer can be developed and reviewed
before any real data is connected.
