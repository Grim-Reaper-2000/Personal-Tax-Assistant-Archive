# Claude Code handover — 26 August 2026

## Purpose

This repository is being handed over after a review build falsely presented rehearsal payloads as successful tenant API results. This document records what is proven, what is not, where the recoverable work lives, and the product experience the user actually requested.

Repository: `Grim-Reaper-2000/Personal-Tax-Assistant`

Latest remote `main` at handover start: `c72a95dfa39beb0de0d46210d146a386f0fba359`

Handover branch: `handoff/claude-code-20260826`

## Critical truth about the failed preview

The preview shown to the user did not prove live ONESOURCE API execution. In `scripts/schema_tool_product_proof_host.py`, a `RehearsalReadExecutor` returned hard-coded values including `Acme Limited`, `Beta Limited`, and `Controlled rehearsal result`. The UI labelled these payloads `Completed`, so invented sample clients appeared to be real tenant data.

That is the immediate trust failure. A recovered API operation, schema, OAuth scope, form, or HTTP-shaped fixture is not a working tool and must not be represented as one.

The local preview server on port 8770 was stopped after this was identified.

## User-reported product failures

1. `Open all tools` appeared to do nothing or opened an unusable mass of cards.
2. The library had no search and was effectively impossible to navigate.
3. Cards could show `GET · Blocked` and `Runnable now` at the same time.
4. Most tools were blocked without a useful explanation of what a tax user needed to provide or configure.
5. Tool forms exposed API fields such as `Accept`, `Accept Language`, support account headers, and unexplained date fields.
6. Successful runs showed raw JSON rather than a human answer, table, or business outcome.
7. The assistant could not guide a user through a straightforward request such as retrieving currencies.
8. The `Get a client` and client-list demonstrations returned clients that did not exist in the tenant.

## Required tool-library design

- A search box across product names, tool titles, descriptions, and business outcomes.
- Expandable sections grouped by product.
- Inside an expanded section, show a compact list of tool titles rather than cards.
- Selecting a tool opens a single detail card/panel on the right.
- The detail panel explains in tax-user language:
  - what the tool does;
  - whether it genuinely works now;
  - what is required to run it;
  - how to supply any business inputs;
  - what will happen;
  - whether it reads or changes data;
  - the human-readable result;
  - raw response and audit evidence as secondary expandable material.
- Authentication, content negotiation headers, provider-specific routing, and other protocol details must be handled internally.
- Availability must be based on the actual adapter, current connection, permissions, selected workspace/client, and required business inputs—not merely on the HTTP method or presence of a schema.

## Preserved WIP snapshots

These branches were created or updated solely so no local work would be lost. They are not approved or verified releases.

| Branch | Commit | What it preserves | Status |
|---|---:|---|---|
| `fix/review-usable-administration-tools-script` | `7171454` | Deletes the hard-coded rehearsal executor, wires the review host toward existing real read providers, changes the review label, and starts the searchable product/tool list with a right-side detail panel | Incomplete and untested |
| `codex/cinematic-agent-josh-web` | `a6aab49` | Large uncommitted web/application workspace recovered from a separate Codex worktree | WIP; do not assume compatibility with current `main` |
| `agent/highq-client-workspace-provisioning` | `b94f583` | Nine-line HighQ provisioning change recovered from a linked worktree | WIP; review diff and test |
| `wip/platform-runtime-detached-20260826` | `c0f0151` | Large detached platform/runtime, Administration, entities, tests, and web workspace | WIP snapshot from an older base; review carefully |
| `archive/task4c-stash-20260816` | `cf0bd6e` | The remaining Task4C pre-main-sync Git stash, including its formerly untracked tenant-config test | Archive snapshot; review before reuse |

Twenty-three additional local branches or archived work states with commits not reachable from the previous GitHub remote were pushed on 26 August 2026 under their original branch names. Use `git branch -r` and `git log --all --decorate --graph` to inspect them. Four redundant local branches whose commits were already reachable from remote history were not recreated.

## Existing real-adapter work

The following files exist on `agent/foundation-executors-highq-admin` and its descendant review/runtime branches, not on `main` at the handover point:

- `src/portal_watcher/foundation_read_executor.py`
- `src/portal_watcher/foundation_artifact_executor.py`
- `src/portal_watcher/foundation_host.py`
- `scripts/schema_tool_live_read_host.py`

They are existing work, not newly created capability. They must still be judged operation by operation through real calls against the intended tenant. Do not infer that every catalogue operation is implemented because these adapters exist.

`main` includes earlier provider-specific material such as:

- `src/portal_watcher/highq_live.py`
- `src/portal_watcher/highq_mapping.py`
- `src/portal_watcher/administration.py`
- `docs/highq-live-validation.md`
- `specs/tr-public-portal/live-validation/highq-read-smoke.json`

Treat saved evidence as historical evidence only. Re-run against the intended tenant before claiming current availability.

## Open pull requests at handover

The active work is stacked and should not be merged blindly:

- PR #21: `agent/foundation-executors-highq-admin` → `main` — draft.
- PR #22: `agent/runtime-product-proof-execution` → `agent/foundation-executors-highq-admin` — draft.
- PR #28: `agent/usable-read-tool-forms` → `agent/foundation-executors-highq-admin` — draft.
- PR #29: `review/usable-administration-tools` → `agent/foundation-executors-highq-admin` — draft and contains the untrustworthy rehearsal preview described above.
- PR #15: `codex/use-client-id-for-gxj-scope` → `main` — draft.

The corrective WIP commit `7171454` is on a separate branch and was deliberately not pushed into PR #29.

## Safe restart sequence for Claude Code

1. Clone the work Git repository and fetch all branches and tags.
2. Start from `origin/main`, read this document, then inspect PR #21 and the four WIP snapshots separately.
3. Do not merge anything until the diff and tests have been reviewed.
4. Build a small execution matrix for HighQ and ONESOURCE Administration only:
   - operation;
   - real adapter implementation;
   - required business context;
   - required connection/permission;
   - safe read/write classification;
   - real tenant test result and timestamp;
   - human result renderer.
5. Mark every unimplemented or unverified operation unavailable. Do not use rehearsal output as a fallback.
6. Prove one read operation end to end: UI → registered adapter → actual provider request → actual tenant response → human-readable result → raw evidence.
7. Only after that proof, apply the requested searchable list/detail experience to the remaining verified operations.
8. Do not expand to other products until the user reviews and accepts HighQ and Administration.

## Credentials and secrets

Secrets are intentionally not in Git. `.env.highq.local` remains local and must not be committed or copied into a repository.

The root `.env.example` records variable names such as the product/client credentials and model-provider keys. On the work computer, recreate required values through the employer-approved secret manager or local environment. Never put real values in `CLAUDE.md`, this handover, commits, issues, or chat.

GitHub Actions secrets, Vercel environment variables, OAuth registrations, tenant permissions, and local browser sessions do not move with a Git clone. They require a separate authorised setup and live validation.

## Repository transfer notes

If GitHub permits transferring the repository directly from the personal account into the work organisation, use that option when preserving pull requests, issues, releases, and repository settings matters. A Git mirror copies Git refs and history but does not copy pull-request discussions, issues, Actions secrets, Vercel settings, or this Codex conversation.

If a direct ownership transfer is not permitted, create a new empty work repository and mirror the personal repository only after confirming the destination URL. Export or migrate issues and pull-request context separately.

## Acceptance rule

No tool is accepted because its route, schema, card, form, test fixture, or mock exists. It is accepted only when it performs the intended real provider operation, fails honestly when it cannot, presents a useful answer to a tax professional, and retains auditable provider evidence.
