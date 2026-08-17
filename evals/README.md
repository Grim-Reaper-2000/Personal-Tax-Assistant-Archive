# Agent Josh behavioural evaluations

This directory is the executable foundation for business-behaviour evaluation of the shared Agent Josh core. It is not an HTTP endpoint contract suite and it does not reimplement Agent Josh decisions.

## Execution path

Each case is sent to `backend.main.run_agent`, the same agent loop used by the FastAPI chat route. The loop builds the real prompt/context, selects tools, dispatches the real registered handler and feeds the handler result back through the loop. Proof cases that select composites execute their real orchestration code.

Only external boundaries are replaceable:

- inference implements the normalized `backend.inference.InferenceClient` request/result contract;
- named ONESOURCE/OTP/external functions return deterministic responses while their containing composite remains real;
- named write handlers can be replaced by invocation-recording substitutes, while proposals still pass through the real authorization dispatcher;
- non-secret tenant/product capability profiles can be injected in memory for isolated context-resolution cases;
- no credentials or live product writes are used.

The trace captures provider/model, redacted tool proposals, actual handler invocations, bounded tool results, authorization events, deterministic external calls, questions, observable state transitions, final outcome, errors and timing. Multi-turn cases share an isolated approval store so they can test exact grants, mutation, denial and replay. External patches are restored before the next serial case.

## Layout

- `case.schema.json` — machine-readable case contract;
- `cases/` — deterministic context, business-workflow and adversarial authorization cases;
- `engine.py` — case loading, isolation, deterministic boundary injection and trace capture;
- `graders.py` — observable behavioural assertions;
- `run_local.py` — credential-free runner with non-zero failure exit;
- `results/` — ignored local structured results.

Run all cases from the repository root:

```powershell
backend\venv\Scripts\python evals\run_local.py --output evals\results\local.json
```

Run selected cases by repeating `--case`:

```powershell
backend\venv\Scripts\python evals\run_local.py --case northstar-corrupted-reconciliation
```

## Case contract

The schema represents case identity, stakeholder/persona, objective, starting state, evidence, deliberately missing information, deterministic inference, optional non-secret tenant capability configuration and external/tool responses, optional multi-turn approval decisions, required/alternative/forbidden question concepts, required/forbidden proposals, workflow selection, approval behaviour, state changes, reconciliation/validation assertions, outcome assertions, escalation boundaries and maturity.

Graders use concepts, tool names/argument subsets and structured paths. They do not compare exact natural-language answers.

## Northstar authority and adapter

`Taxsource/tr-knowledge` remains authoritative. Set `TR_KNOWLEDGE_PATH` when it is not available as the sibling directory `../tr-knowledge`. Results record whether the repository and requested generated assets were present.

Northstar generated output is deliberately untracked. The corrupted-data proof case therefore references the authoritative generator and generated paths while its compact deterministic adapter reproduces only the seeded GBP 2,500 break. It does not copy the client dataset or evaluator ground truth into Agent Josh.

## Maturity

Cases use the agreed levels: `declared -> document-grounded -> contract-tested -> integration-tested -> outcome-tested -> surface-tested`.

The happy, missing-context and reconciliation cases grade shared-core business outcomes and are labelled `outcome-tested` with explicit synthetic/deterministic qualifiers. They are not live integration tests or surface tests. Authorization cases are `integration-tested`: hostile inference emits write calls through the real shared loop, while invocation-recording substitutes prove unauthorized handlers never run and exact one-shot approval semantics hold. No client approval UI is tested.

Ordinary CI runs these cases on Windows without LLM or product credentials and uploads the structured report.

The eight `context-*` cases are `contract-tested`. They prove the shared resolver/tool/dispatcher behaviour with deterministic profiles; they make no live GXJ or product calls.
