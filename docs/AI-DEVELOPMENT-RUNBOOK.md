# AI Development Runbook

This document records durable operating rules for coding agents working on Agent Josh across Codex, Claude Code and other approved engineering assistants. It is intentionally about reusable workflow and environment lessons, not one-off session history.

## Continuity rule

No critical project state may live only in an AI conversation or on one machine. Architecture, implementation decisions, tests, evaluation cases, capability mappings, current priorities, known blockers and reusable lessons must be recoverable from Git. Secrets and tenant credentials must never be committed.

Runtime secret configuration is per-user application state, not repository state. All local Codex, Claude, manual-development, Chrome, and web checkouts must use the same stable application-data store (or the same explicit `AGENT_JOSH_CONFIG_DIR`); a checkout-local `backend/tenants.json` is legacy migration input only. Never solve a missing-checkout configuration problem by asking the user to re-enter credentials. If legacy stores disagree, preserve them and report the path-level ambiguity without inspecting or disclosing credential material.

A new machine should be able to clone the repositories, install dependencies, supply its own approved environment variables/secrets, run the offline test/evaluation suite, and continue development without needing prior chat history.

## Standard Codex sandbox and GitHub publication workflow

The normal Codex environment uses the Custom `workspace-write` sandbox. Local `.git` metadata is intentionally protected/read-only. This is expected and is not a reason to switch to Full Access.

The standard publication path is the connected GitHub integration, not local `git push`/`gh` authentication:

1. Implement and test in the local workspace.
2. Run the relevant test/evaluation suite, `git diff --check`, and `git status --short`.
3. Identify the exact intended publication file set.
4. Through the connected GitHub integration, read the latest remote `main`, create/update a focused remote feature branch without force, create the required blobs/tree/commit, and fast-forward the branch.
5. Compare the published branch against `main` and verify only the intended files changed.
6. Open a draft PR and report branch, commit SHA, PR URL and validation results.
7. Do not merge unless the supervising workflow explicitly owns merge/review.

Important lessons:

- `gh auth status` or `git ls-remote origin` may fail inside a Codex process even while the connected GitHub integration is fully authenticated and able to publish. Do not treat host CLI authentication failure as a publication blocker unless the connected GitHub integration itself fails.
- Do not run `gh auth login`, request/paste tokens, recover credentials, or modify GitHub credentials during a normal task. Never inspect credential values.
- Do not repeatedly re-diagnose local `.git` write protection. It is an intentional sandbox boundary.
- Do not create patch/zip handoffs merely because local `.git` is read-only when the connected GitHub integration is available.
- Never force-update a remote branch unless a task explicitly requires it and the reason is documented.
- When publishing through Git data/blob APIs from Windows, verify each created blob against the local Git clean-filter hash and compare the final remote diff before opening the PR. Normalize line endings according to repository Git rules and transfer large files in bounded chunks; command-output caps can otherwise truncate a blob while still returning a successful API response.

## Local checkout reconciliation after remote publication

Publishing through the connected GitHub integration does not automatically update the local `.git` state. The local checkout may therefore remain stale and show the just-published changes as uncommitted.

Before starting a subsequent major task:

1. Compare local changes with the merged remote `main` and prove that the local implementation is represented remotely.
2. Identify and preserve any unrelated/local-only work.
3. Only after equivalence is proven, request narrow approval for the exact local Git operations needed to reconcile the checkout.
4. Synchronize to the latest `origin/main` and leave the repository clean on `main`.
5. Never clean/reset unrelated work automatically.

Do not use Full Access merely to reconcile a checkout.

## What to record as a learning

Record a learning when it is likely to prevent repeated wasted work, incorrect architecture, unsafe behaviour, or a recurring integration mistake.

Good durable learnings include:

- a confirmed API contract or undocumented product behaviour;
- a recurring environment/authentication constraint;
- a publication/deployment workflow that differs from normal Git assumptions;
- a safety boundary that future code must preserve;
- a cross-machine setup requirement;
- a product/environment limitation that changes what can genuinely be integration-tested.

Do not turn the runbook into a chronological session log. One-off command output, temporary CI failures and already-resolved incidental errors do not belong here unless they reveal a reusable rule.

Update the most appropriate source:

- `AGENTS.md`: concise repository-wide coding-agent rules that should be read every task;
- this file: cross-agent development, GitHub, sandbox, portability and environment operating rules;
- architecture docs: architectural decisions and boundaries;
- product/API knowledge files: confirmed integration/product discoveries;
- executable tests/evals: behaviour that can be proved rather than merely documented.

If a new durable lesson is discovered during a task, update the appropriate source in the same focused PR when doing so is directly relevant and low-risk. Do not add speculative lessons.

## Product priorities

Current engineering priority is:

**Tier 1:** OCT, OSR, Platform, Calendar, Workflow, DataFlow and DataHub.

**Tier 2:** OTP, with the known constraint that OData needs to be enabled for many of the higher-value OTP data/integration scenarios.

**Deprioritised:** OIT. In the available demo setup it is relevant only to the AMERS/6Y9 environment and may not be fully enabled. Do not spend major engineering/evaluation effort on OIT unless priority changes.

Capability audits should weight Tier 1 gaps and cross-solution orchestration opportunities above lower-priority product coverage.

## LLM-provider and machine policy

Agent Josh has a provider-neutral inference boundary. Provider choice is an environment/deployment policy, not business logic.

Personal/development machines may use an approved configured provider such as OpenAI, Anthropic or Open Arena without changing Agent Josh workflows.

On the work machine, Agent Josh runtime inference must use Thomson Reuters Open Arena because of enterprise policy. Work-machine configuration should be capable of restricting/locking the allowed provider set to Open Arena rather than relying on a default that could silently change.

Engineering assistants used to modify the source code (for example Claude Code through an approved LiteLLM setup) are separate from the Agent Josh runtime inference-provider policy.

## Cross-machine portability exit criteria

Before any development phase is considered safely handoff-ready:

- source and tests are pushed to Git;
- architecture and current project-state documentation are current;
- setup/dependency instructions are reproducible;
- `.env.example` or equivalent contains variable names/templates only, never secrets;
- provider configuration is environment-driven;
- offline tests and behavioural evaluations are runnable from a clean checkout;
- generated demo-data workflows are reproducible from tracked generators/contracts rather than depending on one laptop;
- known environment-specific limitations are documented honestly;
- current next tasks and blockers can be determined from the repository.

Running out of an AI assistant's credits must never strand the project on a specific machine or conversation.
