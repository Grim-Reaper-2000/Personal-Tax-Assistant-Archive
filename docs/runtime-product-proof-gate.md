# Product runtime proof gate

Agent Josh features are not called working merely because contract and unit tests pass.

Required evidence levels:

1. Repository/contract tests pass.
2. The real product shell is launched in Chromium and the user journey is exercised from the Tool Library through context selection, exact approval, positive readback and Audit Trail evidence.
3. Live HighQ and ONESOURCE reads are executed through the same product endpoints in a credentialed environment.
4. A live write is proven only against an explicitly designated test subject/client, with single-use approval and positive readback. It is never run automatically on push.

The push workflow proves level 2 with a zero-network rehearsal transport and labels it as rehearsal throughout. The manual `run_live_reads` workflow gate proves level 3 only when the protected `agent-josh-live-proof` environment has the exact credentials. Until that run succeeds, `liveEnvironmentProven` remains false.
