# Agent Josh — Known Beta Limitations

*Last updated 2026-08-07. These are known platform/subscription gaps, not bugs in Josh — no need to report these via thumbs-down, they're already tracked.*

---

## Not working yet, and why

| Area | What you'll see | Why |
|---|---|---|
| **GLM (General Ledger Manager)** | Any GLM action fails immediately | The API product isn't currently subscribed on this machine app — a Developer Portal gap, not a code issue. Raised with TR, unresolved as of this writing. |
| **Calendar — creating or updating due dates** | Write actions return a permission error even though reading due dates works fine | This tenant currently has read-only access to Calendar. Reading deadlines, checking overdue items, and browsing the obligation catalogue all work; creating or editing a due date doesn't yet. |
| **OTP — "list instances" / firm-level features** | Returns not-found on a corporate tenant | These endpoints only apply to firm (multi-client) tenants. On a corporate tenant, datasets are queried directly — this is expected, not broken. |
| **Group ETR / effective tax rate figures** | `group_etr_bridge` shows profit and expected tax at the statutory rate, but no ETR | There's no single reliable line in the underlying computation report identifying the actual tax charge — rather than guess and risk a wrong number, Josh reports what it can verify (PBT, expected tax) and says plainly what it can't. |
| **Reference library search (`search_api_docs`)** | May return nothing for very new or niche questions | Covers OCT, OSR, OTP, DataFlow, DataHub, GLM, Platform Admin, Calendar, and HighQ at a "how it works" level — not every possible edge case. |

---

## Working, but worth knowing the shape of

- **Platform Admin (users/groups/clients)** — works, but only as far as your machine app's access level. If an action returns "permission denied," check with your ONESOURCE admin whether the relevant API product is subscribed before assuming it's a Josh problem.
- **Client Manager features** — only apply if your tenant has Client Manager enabled. On a standard corporate tenant, client-related actions will correctly say the tenant isn't enabled for client management.
- **HighQ** — entirely optional. If you don't have a HighQ licence, skip that setup step; every HighQ-specific action will simply not be offered.

---

## If you hit something not listed here

That's exactly what the thumbs-down button is for — it's genuinely useful, reaches the team automatically, and every report helps. This list is only for the things we already know about, so you don't spend time reporting something that's already being chased.
