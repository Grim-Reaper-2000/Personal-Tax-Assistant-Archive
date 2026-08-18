# Deterministic workflow runtime planner

This registry maps business intent to canonical workflows and expands them into plan-only runtime phases. It makes no live API calls.

- Intent profiles: **15**
- Intent evaluations: **30**
- Runtime states: **12**
- Allowed transition edges: **34**
- Live adapters: **0**

## Evaluation outcomes

| Decision | Cases |
|---|---:|
| `ambiguous` | 1 |
| `blocked` | 7 |
| `informational` | 2 |
| `no_match` | 2 |
| `selected` | 18 |

## Product coverage

| Product | Intent profiles | Runnable | Blocked | Evaluation cases |
|---|---:|---:|---:|---:|
| HighQ | 2 | 1 | 1 | 4 |
| ONESOURCE Calendar | 2 | 1 | 1 | 6 |
| ONESOURCE Corporate Tax | 3 | 2 | 1 | 4 |
| ONESOURCE DataFlow | 1 | 1 | 0 | 3 |
| ONESOURCE General Ledger Manager | 1 | 1 | 0 | 1 |
| ONESOURCE Income Tax | 1 | 1 | 0 | 1 |
| ONESOURCE Tax Provision | 1 | 1 | 0 | 1 |
| ONESOURCE Tax Provision Classic | 4 | 2 | 2 | 5 |

## Safety and maturity

- Discovery-backed selections are resolved before user questions; the planner does not ask for technical IDs when registered discovery steps can obtain them.
- Consequential execution remains disabled until every approval boundary has an exact matching scope.
- Blocked workflows and unresolved semantic capabilities cannot become runnable plans.
- Completion is unavailable until every registered verification criterion passes.
- Partial failures stop and report unless workflow metadata explicitly permits retry or continuation.
- The output is contract-tested/synthetic planning evidence, not live execution or success maturity.

## Remaining public-contract gaps

- Exact asynchronous terminal values are often absent or not normalized in the public contracts.
- Tax Provision sync exposes state observation, not proof of synchronized data correctness.
- Public contracts do not establish credentials, licensing, tenant availability, idempotency, or live success.
- Five workflows remain blocked by unresolved semantic capabilities.
