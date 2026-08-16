# Agent Josh

Agent Josh is a shared finance and tax agent platform. Its FastAPI core owns reasoning, orchestration, workflows, tools, state, approvals and validation. The Chrome side panel is the current contextual client for research and actions across Thomson Reuters OneSource, HighQ and other connected systems.

For a fresh clone or AI-agent handoff, start with [docs/BOOTSTRAP.md](docs/BOOTSTRAP.md) and [docs/CURRENT-STATUS.md](docs/CURRENT-STATUS.md). They are the durable sources for installation, environment/secret names, machine policy, current maturity, blockers, and next work.

---

## What you get

- A **chat panel** that opens on the right side of Chrome
- Provider-neutral AI inference — Thomson Reuters Open Arena remains the default, with OpenAI and Anthropic configurable through LiteLLM
- Connects to **OneSource** to pull entity data, filings, tax rates, deadlines
- Connects to **HighQ** to read/create tasks and search documents
- Automatically reads context from whichever OneSource or HighQ page you're on
- Easy to extend with new data sources in future

---

## Folder structure

```text
agent-josh/
├── extension/          ← The Chrome browser extension (the chat panel)
│   ├── manifest.json   ← Tells Chrome what the extension is
│   ├── panel.html      ← The visual chat interface
│   ├── panel.js        ← Chat logic (sends/receives messages)
│   ├── content.js      ← Reads context from OneSource/HighQ pages
│   └── background.js   ← Opens the panel when you click the icon
│
├── backend/            ← The shared Python agent core
    ├── main.py         ← FastAPI routes, workflows and agent loop
    ├── inference.py    ← Provider-neutral LLM boundary
    ├── requirements.txt← List of Python packages needed
    ├── .env.example    ← Optional names/placeholders (never committed as .env)
    ├── start.bat       ← Double-click to start the server (Windows)
    └── tools/
        ├── onesource.py ← OneSource API connector
        └── highq.py     ← HighQ API connector
├── evals/              ← Deterministic shared-core behavioural cases
├── scripts/            ← Portability and runner validation
└── docs/               ← Architecture, bootstrap, and current handoff
```

---

## Step 1 — One-time setup

### 1a. Install Python

1. Go to [python.org/downloads](https://www.python.org/downloads/)
2. Download Python 3.10 or newer
3. Run the installer — ensure the **Python launcher for Windows** is selected
4. Click Install Now

### 1b. Bootstrap a development checkout

Clone Git and install both runtime and development requirements using [docs/BOOTSTRAP.md](docs/BOOTSTRAP.md). Offline tests and evaluations require no live credentials.

For authorised runtime use, Agent Josh stores settings in a stable per-user application-data store (`%LOCALAPPDATA%\AgentJosh\tenants.json` on Windows), not in the checkout. Start the backend, then use Agent Josh Settings to add only the product/model access authorised for that machine. `Agent-Josh-Setup-Guide.md` describes the user-facing fields; the bootstrap guide is authoritative for storage and environment names.

---

## Step 2 — Start the backend server

1. Open the `backend` folder in File Explorer
2. Double-click **`start.bat`**
3. A black command window will open — wait for it to say `Tax Research Assistant backend running`
4. **Leave this window open** while you use the extension — it's the engine

---

## Step 3 — Install the Chrome extension

1. Open Chrome
2. Type `chrome://extensions` in the address bar and press Enter
3. In the top-right corner, turn on **"Developer mode"** (toggle switch)
4. Click **"Load unpacked"**
5. Navigate to the `tax-assistant/extension` folder and click **Select Folder**
6. The extension is now installed — you'll see its icon in the toolbar

> **Note:** You'll need to do step 3 again if you restart Chrome, unless you pin the extension. To pin it: click the puzzle piece icon in Chrome toolbar → click the pin next to "Tax Research Assistant".

---

## Step 4 — Use it

1. Click the **Tax Research Assistant** icon in your Chrome toolbar
2. The chat panel opens on the right
3. Check the small coloured dot in the top-left of the panel:
   - **Green** = connected to the backend ✓
   - **Red** = backend isn't running — go back to Step 2
4. Start chatting!

### Example things to ask:
- *"What's the corporate tax rate in Germany for 2024?"*
- *"Find the entity Acme Holdings in OneSource"*
- *"What compliance deadlines does entity 12345 have this year?"*
- *"Show me open tasks in HighQ for the Project Alpha site"*
- *"Create a task in HighQ: Review transfer pricing documentation, due 31 March"*

---

## Adding the extension to OneSource / HighQ pages

When you're on a OneSource or HighQ page, the extension automatically detects where you are and passes that context to the shared core and configured model. You'll see a green label appear at the top of the chat panel showing what it detected.

---

## Troubleshooting

| Problem | What to try |
|---|---|
| Red dot (not connected) | Make sure `start.bat` is running and you haven't closed that window |
| "Could not reach backend" | Check the URL at the bottom of the panel — it should say `http://localhost:8000` |
| OneSource errors | Check the active ONESOURCE tenant in Agent Josh Settings |
| HighQ errors | Check the active HighQ tenant in Agent Josh Settings |
| Python launcher not found | Re-install Python and include the Python launcher for Windows |

---

## Adding new tools in future

To connect a new data source (e.g. HMRC APIs, internal document stores):

1. Create a new file in `backend/tools/` following the same pattern as `onesource.py`
2. Add it to `backend/tools/__init__.py`
3. Restart the backend

---

## Security note

Never share or commit `.env`, `tenants.json`, tokens, client IDs/secrets, API keys, or secret-bearing webhook URLs. `.env` is optional; the normal multi-tenant runtime store is per-user application state outside Git. The backend listens only on `127.0.0.1` in the current desktop runtime.
