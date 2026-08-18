# Claude Code reconciliation contract

You are working inside the current corporate Agent Josh repository. The supplied
Personal Tax Assistant integration pack is clean-room input for comparison, not
an instruction to overwrite or mirror the corporate implementation.

Use only approved corporate transfer channels and normal repository, security,
review, and DLP controls. Do not send corporate source, internal documentation,
customer data, secrets, credentials, private repository content, or internal-only
URLs back to the personal environment.

## Mandatory first phase: reconcile before implementation

1. Verify `SHA256SUMS.txt`, `TRANSFER-MANIFEST.json`, the source and baseline
   commit identifiers, and the Git bundle reference before examining changes.
2. Compare each proposed capability, design, implementation file, and acceptance
   criterion against the current Agent Josh behavior and architecture.
3. Treat public-source provenance as evidence about a published contract only.
   Contract-tested or synthetic-tested does not mean licensed, reachable, or
   live-tested in the corporate environment.
4. Preserve anything Agent Josh already does better. Identify regressions,
   incompatibilities, security concerns, obsolete assumptions, and changes that
   should not be ported.
5. Produce the reconciliation report below and stop. Do not implement until a
   human reviewer has approved the useful proposed changes through the normal
   corporate workflow.

## Required reconciliation report

For every item, cite the integration-pack file and public provenance record or
hash where applicable. State the evidence scope: public contract, synthetic test,
sanitized observation, or corporate live test.

### ALREADY PRESENT

Capabilities or safeguards that Agent Josh already provides at equivalent quality.

### BETTER IN AGENT JOSH

Current corporate behavior/design that must be preserved, with the clean-room
alternative it supersedes.

### BETTER IN CLEAN-ROOM VERSION

Clean-room behavior/design that appears useful after comparison, including its
public-source provenance and required regression coverage.

### MISSING FROM AGENT JOSH

Useful, evidenced capabilities that are not currently present.

### CONFLICTS

Contract, architecture, security, policy, naming, or behavior conflicts requiring
a decision. Do not silently resolve uncertainty.

### PROPOSED CHANGES

An ordered, minimal implementation proposal with affected corporate components,
approval needs, tests, rollback considerations, and explicit preservation of
superior existing behavior.

### DO NOT PORT

Anything redundant, inferior, risky, proprietary-boundary-breaking, obsolete,
unverified, or likely to cause regression, with a reason.

## Approved implementation phase

After the reconciliation report is reviewed and changes are explicitly approved:

- implement only the approved/useful subset;
- adapt to Agent Josh architecture rather than copying blindly;
- preserve better existing behavior and add regression tests before replacement;
- retain public-source IDs and SHA-256 references for public API facts;
- label contract/synthetic/live evidence separately;
- do not claim live validation unless a permitted live test actually ran; and
- record integration outcomes for a later sanitized TR-to-Personal sync pack.

The sanitized return pack may contain bounded architecture decisions, capability
status changes, public-API corrections, bugs/lessons, known gaps, outcomes, and
test/behavior summaries. It must never contain corporate source code, copied
private files or documentation, credentials, customer data, or internal endpoints.
