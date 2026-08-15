# Agent Josh — Quick Reference

## Opening Josh

Click the **Thomson Reuters icon** in the Chrome toolbar.  
If not visible: click the puzzle piece icon → pin Agent Josh.

Backend must be running: `http://localhost:8000/health` → `{"status":"ok"}`

---

## Key Commands

| What to type | What happens |
|---|---|
| `morning briefing` | Sweep of everything that needs attention today: deadlines, KYC, onboarding, flags |
| `list datasets` | Show all ONESOURCE datasets on the active tenant |
| `what is the PCTCT for [entity] [year]?` | Query computation data for that entity and period |
| `compare [entity] this year vs last year` | Year-on-year comparison of key computation figures |
| `check filing readiness for [client]` | Cross-system check of filing status across entities |
| `create due date for [entity] [obligation]` | Create a due date in the ONESOURCE Calendar |
| `look up [company] on Companies House` | Companies House search — returns registered details and officers |
| `what does CTM01005 say?` | Retrieve the full text of that HMRC Manual section |
| `section 1 CTA 2009` | Retrieve the legislative text of that provision |
| `what can you do with ONESOURCE?` | Full list of Josh's ONESOURCE capabilities |
| `show workings for [figure]` | Step-by-step breakdown of how Josh calculated or found a figure |

---

## Confidence Flags

| Flag | Meaning |
|---|---|
| ✅ | Figure came directly from the ONESOURCE or HighQ API — reliable |
| ⚠️ | Josh calculated this from API data — verify the arithmetic |
| ❌ | Josh inferred this without data — do not use for filing or presentation |

Every response includes a **SOURCES** section showing exactly where the data came from.

---

## Switching Tenants

⚙️ Settings → find the tenant you want → click **Activate**

The active tenant name is shown in the Josh panel header.

---

## Refreshing Your Open Arena Token

Open Arena tokens expire every 24 hours.

1. Ensure Zscaler is active.
2. Go to [https://aiplatform.thomsonreuters.com](https://aiplatform.thomsonreuters.com)
3. Open Ask Claude Sonnet → API Access panel → copy the token.
4. ⚙️ Settings → Open Arena Token → paste → Save.

**Faster:** use the bookmarklet (drag from the Setup Guide to your bookmarks bar — click it on the AI Platform page to copy the token automatically).

---

## Uploading a File

Click the **paperclip icon** in the Josh panel.  
Supported formats: Excel (.xlsx), CSV.  
Josh extracts the data and offers to import it to ONESOURCE.

---

## Getting Help

Click **?** in the Josh panel → describe your issue → Submit.

Or contact Josh Allen, Solutions Engineering, Thomson Reuters.

---

## Backend Health Check

`http://localhost:8000/health` — should return `{"status":"ok"}`

If not, follow the startup and troubleshooting steps in
[Installation-Guide.md](Installation-Guide.md). Developers should use
[development.md](development.md).
