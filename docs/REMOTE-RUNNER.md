# Constrained ASUS self-hosted runner

This runbook defines the intended local GitHub Actions execution tier for Agent Josh. It is preparation for a future Windows self-hosted runner on the ASUS; it does **not** assume that a runner is currently registered.

## Purpose

Cloud CI remains authoritative for ordinary offline tests. The ASUS runner exists only for capabilities that genuinely require the local Windows/demo environment, for example:

- PowerShell-specific integration checks;
- starting the Agent Josh backend on loopback;
- focused Chrome-extension smoke checks;
- explicitly approved read-only integration checks against configured demo environments;
- narrowly scoped local workflows that cannot run in GitHub-hosted CI.

The runner is not a general remote shell and must not become a way to execute arbitrary repository code with access to local credentials.

## Trust boundary

Treat the ASUS runner as a privileged execution tier.

Required safeguards:

1. **Private repository only.** Do not attach the runner to public repositories.
2. **Repository-scoped runner.** Prefer a runner registered only to `Taxsource/agent-josh`, not an organisation-wide runner.
3. **Dedicated labels.** Require labels such as `self-hosted`, `windows`, `x64`, and `agent-josh-local`; workflows must target the dedicated label set rather than generic `self-hosted`.
4. **Manual or trusted-branch entry points.** Local-integration workflows should use `workflow_dispatch` and/or trusted `main`/protected branches. Do not execute pull-request code from forks or arbitrary unreviewed refs on this runner.
5. **No generic command input.** A workflow must not accept a free-form shell/PowerShell command from dispatch inputs.
6. **Least privilege.** GitHub workflow `permissions` should default to `contents: read`; grant additional permissions only for a specific job that needs them.
7. **No production credentials.** The runner may use only approved demo/test credentials necessary for the scoped check.
8. **No secrets in repository files, artifacts or logs.** Credentials remain in approved machine-local or GitHub Environment/Actions secret storage and must not be echoed.
9. **Read-only by default.** Product integration jobs should be read-only unless a separate workflow is explicitly designed for an authorised write test with the Agent Josh machine authorization boundary intact.
10. **No unattended write testing.** Automated CI must never create, update, delete, submit or otherwise mutate live product state merely because the self-hosted runner can reach it.
11. **Separate local state from source.** Tenant configuration, browser profiles and credentials are machine-local and excluded from Git.
12. **Kill/cleanup processes.** Workflows that start the backend or browser must clean up only the processes they started and must not reset unrelated machine state.

## Recommended installation model

Use the official GitHub repository Settings → Actions → Runners registration flow when the runner is actually installed. Do not commit registration tokens or runner credentials.

Recommended host setup:

- dedicated Windows user account for the runner where practical;
- runner work directory outside the source checkout used for interactive development;
- automatic Windows updates and supported Python/Node/Git versions;
- no administrative privileges unless a specific validated task genuinely needs them;
- service mode only after interactive smoke validation succeeds;
- local firewall rules kept as restrictive as normal Agent Josh use permits.

The registration token is short-lived and should be entered only during installation. It must never be copied into Git, documentation, issue comments or workflow inputs.

## Runner labels

Use a dedicated label set so local jobs cannot accidentally land on an unrelated self-hosted runner:

```yaml
runs-on: [self-hosted, windows, x64, agent-josh-local]
```

If additional privileged capabilities are introduced later, use an additional explicit label rather than assuming every `agent-josh-local` runner has them.

## Execution tiers

### Tier 1 — GitHub-hosted cloud CI

Always preferred for:

- compilation;
- unit/contract tests;
- deterministic behavioural evaluations;
- tool-registry export;
- generated-data validation;
- provider-neutral/offline checks.

No product credentials are required.

### Tier 2 — ASUS local integration

Use only where local capability is material:

- Windows/PowerShell integration;
- backend startup/health smoke test;
- Chrome/local extension integration;
- approved demo-environment read checks;
- machine-specific integration that cannot be represented by deterministic mocks.

A Tier 2 result must be labelled honestly. A successful runner job does not by itself prove a business outcome unless the workflow validates the resulting state/outcome.

### Tier 3 — explicit authorised live write validation

Not part of the initial runner setup. If introduced later, it requires a separate reviewed workflow, explicit user authorization, narrow environment scope, post-action state verification, and preservation of the shared `AuthorizedToolDispatcher` boundary. Never generalise a Tier 2 smoke workflow into write access.

## Initial runner smoke contract

Before enabling product integration, prove only the machine/runtime boundary:

1. runner has the expected dedicated labels;
2. repository checkout succeeds;
3. PowerShell executes;
4. Python and Node are present;
5. the offline backend suite can run without credentials;
6. the backend can start on loopback and respond to a local health/docs request without requiring a live product write;
7. runner logs contain no credential values;
8. processes started by the smoke job are stopped at the end.

Use `scripts/runner-self-check.ps1` for the non-secret host prerequisites. It intentionally does not inspect or print credential values.

## Workflow design rules

When the first self-hosted workflow is added:

- use a dedicated file such as `.github/workflows/local-integration.yml`;
- start with `workflow_dispatch` only;
- use fixed enumerated inputs, never arbitrary commands or URLs;
- use `permissions: contents: read` unless more is demonstrably required;
- pin execution to `[self-hosted, windows, x64, agent-josh-local]`;
- check out only the trusted ref being validated;
- run the self-check before local integration;
- keep demo/product checks read-only initially;
- redact/avoid secrets in all command output;
- upload only non-secret test/evaluation evidence;
- use timeouts and cleanup steps;
- do not make success on this runner a prerequisite for ordinary contributors to run the offline suite.

## Work-machine portability

The ASUS runner is an optional integration tier, not the source of project state. Everything needed for design, coding, tests and deterministic evaluation must remain in Git so work can continue on another machine even when the runner is offline.

Work-machine policy remains separate: Agent Josh runtime inference on the work machine must be capable of being locked to Open Arena. Self-hosted runner setup must not hard-code an inference provider into business logic.

## Activation checklist

Before registering/enabling the runner:

- confirm the ASUS is using the intended Windows account;
- confirm `agent-josh` and `tr-knowledge` are current and clean;
- run `scripts/runner-self-check.ps1` locally;
- register the runner at repository scope with the dedicated label;
- verify no production credentials are present in the runner environment;
- create/review the initial manual smoke workflow as a separate PR;
- run a credential-free smoke job first;
- inspect logs/artifacts for accidental environment or secret disclosure;
- only then consider read-only demo integration jobs.

Do not add live-write workflows as part of runner activation.