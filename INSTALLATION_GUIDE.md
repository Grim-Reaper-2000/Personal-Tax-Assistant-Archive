# Agent Josh — Installation Guide
## For Thomson Reuters ONESOURCE Users

---

## What is Agent Josh?

Agent Josh is the shared finance/tax agent core and service. The Chrome sidebar is its current contextual client surface; web/mobile and approved API/MCP clients are additional current or planned surfaces.

Developers and coding agents should use `docs/BOOTSTRAP.md` for clean-machine setup and `docs/CURRENT-STATUS.md` for the durable project handoff. Those files override historical package-oriented wording in this user guide.

---

## Prerequisites

- **Chrome** browser (or Chromium-based: Edge, Brave)
- **Windows** PC (the backend server runs locally)
- **Python 3.10+** installed ([python.org](https://www.python.org/downloads/))
- **ONESOURCE machine app credentials** — Consumer Key and Secret from the ONESOURCE Developer Portal
- **Open Arena access** — TR internal AI platform (requires Zscaler connection)

---

## Step 1: Install the Backend Server

The backend runs on your local machine and handles all ONESOURCE API calls.
`start.bat` creates a local virtual environment and installs `requirements.txt`
automatically when needed.

### 1a. Get the files

Clone the repository so the installation can be reproduced and updated from the same `main` branch:

```powershell
git clone https://github.com/Taxsource/agent-josh.git
cd agent-josh
```

It contains:
```
agent-josh/
  backend/         ← the server
  extension/       ← the Chrome extension
```

### 1b. Install Python dependencies

Open PowerShell at the repository root and run:

```powershell
py -3 -m venv backend\venv
backend\venv\Scripts\python -m pip install -r backend\requirements.txt
backend\venv\Scripts\python -m pip install -r backend\requirements-dev.txt
```

### 1c. Credentials — local only

No credentials are included in the repository. Offline tests/evaluations need none. For runtime use, add only the product and inference access authorised for this machine through Agent Josh Settings. The stable Windows store is `%LOCALAPPDATA%\AgentJosh\tenants.json`, outside Git.

Never commit, share, or copy `.env`, `tenants.json`, tokens, client IDs/secrets, API keys, or secret-bearing webhooks. Personal ASUS credentials and work-machine credentials remain separate local state.

### 1d. Start the backend server

```powershell
cd agent-josh\backend
.\start.bat
```

You'll see: `Tax Research Assistant backend running on http://localhost:8000`

**Keep this terminal window open** while using Agent Josh.

> **Tip:** Create a shortcut or batch file to start the server automatically.

---

## Step 2: Install the Chrome Extension

### 2a. Open Chrome Extensions

Navigate to `chrome://extensions` in Chrome.

### 2b. Enable Developer Mode

Toggle **Developer mode** on (top right).

### 2c. Load the extension

Click **Load unpacked** and select the `tax-assistant/extension` folder.

Agent Josh will appear in your Chrome toolbar. You'll see the TR logo icon.

### 2d. Pin it (recommended)

Click the puzzle piece icon in Chrome toolbar → find Agent Josh → click the pin icon.

---

## Step 3: First-Time Setup in Agent Josh

### 3a. Open the panel

Click the Agent Josh icon in the Chrome toolbar. The sidebar opens.

### 3b. Check the connection

Look at the top of the panel:
- **Green "live" indicator** = backend connected ✅
- **Red "offline"** = backend not running — start it (Step 1d)

### 3c. Open Settings (⚙️ gear icon)

1. Click the gear icon in the top right
2. Under **ONESOURCE Tenants** → confirm your tenant is shown and marked **ACTIVE**
3. Under **Open Arena Token** → paste a fresh token (see below)

### 3d. Get your Open Arena token

1. Go to the policy-approved Thomson Reuters AI Platform entry point (requires the appropriate work network controls)
2. Log in with your TR credentials (ESSO)
3. You'll see **Ask Claude Sonnet 5** — this is the correct chain
4. Click the **`</> API access`** button in the bottom-left corner of the page
5. In the panel that opens, click **`Copy Access Token`**
6. Paste it in Agent Josh → Settings (⚙️) → **Open Arena Token** field → click **Save token**

The token lasts **24 hours**. Agent Josh shows an expiry countdown in Settings — when it says expired, just repeat steps 1–6 to refresh it.

---

## Step 4: Test It's Working

1. Click the **≡ Actions** grid icon in the header
2. Find **"List all datasets"** under Corporate Tax
3. Click it — Josh should return your OCT datasets within ~15 seconds

If it works, you're set up correctly.

---

## Daily Use

### Starting Agent Josh each day

1. Start the backend server (Step 1d) — needs to be running
2. Open Chrome and click the Agent Josh icon
3. Check the green "live" indicator
4. If the Open Arena token shows as expired (in Settings), refresh it

### Using actions

- Click **≡** (grid icon) to see all 500+ pre-built actions organised by product
- Or just type what you need in plain English
- Actions that need context (which dataset, which entity etc.) will first fetch a list from ONESOURCE so you can pick — no need to type IDs

### Switching tenants

- Click the **ONESOURCE chip** in the header (shows current active tenant)
- Or open Settings → click **Activate** next to a different tenant
- Everything automatically routes to the new tenant

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Green indicator shows red "offline" | Start the backend server: `cd tax-assistant\backend && py main.py` |
| "Token expired" in Settings | Get a new token from aiplatform.thomsonreuters.com → User Details |
| Action says "permission_denied" | The API product may not be subscribed on your machine app — check the Developer Portal |
| Action asks for info I don't have | Josh will fetch lists from ONESOURCE so you can pick — just say what you need generally |
| Can't connect to Open Arena | Check Zscaler is connected |

---

## Giving Feedback

- **👍 Thumbs up** — mark a response as helpful. Logged for analysis.
- **👎 Thumbs down** — mark a response as wrong or unhelpful. A text box appears to describe what went wrong. This is automatically sent to the admin team for review.
- **? Help button** → **Submit Issue** — for more detailed problem reports

Your feedback is reviewed regularly and used to improve Josh.

---

## Privacy & Security

- All ONESOURCE data stays on your machine and within TR systems
- Credentials are stored in the per-user application configuration store outside the Git checkout
- Conversations are processed by TR's Open Arena AI (internal, ISRM-compliant)
- No data leaves the Thomson Reuters network

---

*For support or to request new features, contact: Josh Allen (josh.allen@thomsonreuters.com)*
