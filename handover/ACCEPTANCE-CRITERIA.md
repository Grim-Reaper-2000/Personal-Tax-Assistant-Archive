# Acceptance criteria

The TR-side reviewer should verify the following before accepting any ported change:

- `SHA256SUMS.txt` verifies every packaged file other than itself.
- `TRANSFER-MANIFEST.json` identifies the exact source and baseline commits.
- The imported Git bundle exposes only the manifest-named sanitized transfer branch.
- Every implementation file is listed in the manifest and change summary.
- Raw vendor specifications, secrets, credentials, caches, internal URLs, and
  non-allow-listed files are absent.
- Capability additions, removals, and changes match `CAPABILITY-DELTA.json`.
- Public API statements trace to `PUBLIC-SOURCE-PROVENANCE.json` records and hashes.
- The required reconciliation report is reviewed before implementation begins.
- Approved changes preserve superior Agent Josh behavior and include regression tests.
- Contract, synthetic, sanitized-observation, and live-test evidence remain distinct.
- Any external-effect behavior retains explicit approval and post-action verification.
- A sanitized return summary uses the published TR sync-pack schema and an approved
  corporate transfer channel.
