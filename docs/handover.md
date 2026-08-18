# Two-way handover and reconciliation

The handover framework moves clean-room implementation work into the corporate
environment while allowing only sanitized knowledge summaries to return. It is
not a repository synchronization mechanism and must not be used to bypass normal
corporate security, DLP, legal, source-control, or transfer-channel controls.

```text
Personal R&D
    -> policy-filtered integration pack
    -> TR Claude reconciliation report and approval
    -> corporate Agent Josh implementation
    -> sanitized, source-code-free sync pack
    -> Personal R&D knowledge state
```

Source code flows one way: Personal to TR. Sanitized knowledge may flow both
ways. No TR-owned repository is required or permitted when producing a personal
integration pack.

## Personal to TR integration pack

Run from a clean personal repository checkout with Python 3.11 or newer:

```powershell
$env:PYTHONPATH = "src"
python -m portal_watcher.handover_cli export
```

The thin wrapper is equivalent:

```powershell
./scripts/tr-handover.ps1 export
```

By default the timestamped ZIP and mutable state are stored below the gitignored
`.handover-state/` directory. Use `--output`, `--state-dir`, or `--baseline` to
override those defaults. `--timestamp` fixes the RFC 3339 generation time and
`--no-update-state` suppresses the baseline update, which allows reproducibility
checks in isolated output directories.

The command:

- requires a clean working tree and reads committed Git objects only;
- uses `.handover-state/last-personal-export.json` as the next baseline;
- calculates an operation-level capability delta from the committed registry;
- includes changed allow-listed implementation/docs/tests and records exclusions;
- emits public-source IDs, URLs, and SHA-256 values without raw vendor contracts;
- scans included text for common secrets and internal-only URL forms;
- builds a sanitized one-commit Git bundle containing the approved delta only;
- hashes every packaged file other than `SHA256SUMS.txt`; and
- validates the staged directory and final ZIP before updating state.

The synthetic transfer branch is deliberate. Bundling the original personal
branch could carry deleted or unrelated historical blobs that are outside the
current allow-list. `TRANSFER-MANIFEST.json` retains the exact original source and
baseline SHAs, while the importable transfer branch contains only approved delta
files plus handover metadata.

Required pack files are:

- `CHANGE-SUMMARY.md`
- `ARCHITECTURE-NOTES.md`
- `CAPABILITY-DELTA.json`
- `PUBLIC-SOURCE-PROVENANCE.json`
- `ACCEPTANCE-TESTS.md`
- `CLAUDE-RECONCILIATION-PROMPT.md`
- `EXPORT-POLICY.json`
- `TRANSFER-MANIFEST.json`
- `SHA256SUMS.txt`
- an importable `.bundle` below `git/`
- allow-listed changed files below `implementation/`

Validate a received pack independently:

```powershell
./scripts/tr-handover.ps1 validate-export .handover-state/exports/<pack>.zip
```

The first export has no prior baseline and is therefore a full allow-listed
snapshot/delta with `baselineCommitSha: null`. Each successful later export uses
the previous source commit as its baseline and remains self-describing.

## TR-side Claude reconciliation

`handover/CLAUDE-RECONCILIATION-PROMPT.md` is copied into every export. It requires
Claude Code to compare against the current Agent Josh repository and produce a
report before implementation with these sections:

- ALREADY PRESENT
- BETTER IN AGENT JOSH
- BETTER IN CLEAN-ROOM VERSION
- MISSING FROM AGENT JOSH
- CONFLICTS
- PROPOSED CHANGES
- DO NOT PORT

The report is an approval gate. Corporate reviewers decide which changes are
useful. Anything Agent Josh already does better is preserved, and contract or
synthetic evidence must never be mislabeled as live validation.

For the public capability review milestone,
`handover/templates/AGENT-JOSH-SEMANTIC-RECONCILIATION.template.json` provides one
public-prefilled row per reviewed operation. Its authoritative schema is
`handover/schemas/agent-josh-semantic-reconciliation.schema.json`. The fields
`CURRENT AGENT JOSH STATUS`, `MATCH/MISSING/CONFLICT/SUPERSEDED`, `RECOMMENDED
ACTION`, and `TEST REQUIREMENT` remain null in the personal repository and are
completed only during corporate reconciliation. No corporate repository or
status data is read to generate the template.

## TR to Personal sanitized sync pack

The return path carries summaries, not artifacts from a private repository. The
authoritative structure is `handover/schemas/tr-sync-pack.schema.json`, with a
starting file at `handover/templates/TR-SYNC-PACK.template.json`.

Permitted sections are architecture decisions, capability status changes,
public-API corrections, bugs and lessons learned, known gaps, integration
outcomes, test/behavior summaries, and the personal export identifiers consumed
by TR. Each pack includes an attestation that an approved corporate channel was
used and that an appropriate reviewer confirmed it contains summaries only.

The return pack must not contain proprietary source code, credentials or secrets,
customer data, internal URLs/endpoints, copied internal documentation, private
repository paths/contents, or material that would identify a customer. Automated
validation checks schema boundaries and common leak patterns, but it cannot
determine whether prose is proprietary; corporate review and DLP remain mandatory.

Validate, then ingest an approved JSON pack:

```powershell
./scripts/tr-handover.ps1 validate-sync C:/approved-transfer/TR-SYNC-PACK.json
./scripts/tr-handover.ps1 ingest-sync C:/approved-transfer/TR-SYNC-PACK.json
```

Ingestion performs all validation before writes, keeps the canonical accepted
summary under `.handover-state/sync-history/`, updates
`.handover-state/clean-room-knowledge.json`, and records the last consumed pack in
`.handover-state/last-tr-sync.json`. Duplicate IDs are idempotent only when the
content hash is identical. Mutable state is gitignored to avoid accidental onward
transfer; the files under `handover/state-templates/` document their stable shape.

## Security limitations

Pattern scanning reduces accidental leakage; it is not a substitute for human
classification, DLP, security review, or an approved transfer service. A public
URL in provenance says where a contract record originated, not that an endpoint
is accessible, licensed, correct, or live-tested. Stop the transfer whenever the
classification or authorization of any material is uncertain.
