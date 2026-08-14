# Tax Research Assistant

An AI chat panel for your browser that helps you research tax and accounting topics, and carry out actions in Thomson Reuters OneSource and HighQ.

---

## What you get

- A **chat panel** that opens on the right side of Chrome
- AI powered by **Claude** (Anthropic) — expert in tax and accounting
- Connects to **OneSource** to pull entity data, filings, tax rates, deadlines
- Connects to **HighQ** to read/create tasks and search documents
- Automatically reads context from whichever OneSource or HighQ page you're on
- Easy to extend with new data sources in future

---

## Folder structure

```
tax-assistant/
├── extension/          ← The Chrome browser extension (the chat panel)
│   ├── manifest.json   ← Tells Chrome what the extension is
│   ├── panel.html      ← The visual chat interface
│   ├── panel.js        ← Chat logic (sends/receives messages)
│   ├── content.js      ← Reads context from OneSource/HighQ pages
│   └── background.js   ← Opens the panel when you click the icon
│
└── backend/            ← The Python server (the AI engine)
    ├── main.py         ← Main server — receives questions, calls Claude
    ├── requirements.txt← List of Python packages needed
    ├── .env.example    ← Template for your API keys (copy to .env)
    ├── start.bat       ← Double-click to start the server (Windows)
    └── tools/
        ├── onesource.py ← OneSource API connector
        └── highq.py     ← HighQ API connector
```

---

## Step 1 — One-time setup

### 1a. Install Python

1. Go to [python.org/downloads](https://www.python.org/downloads/)
2. Download the latest version (3.12 or newer)
3. Run the installer — **tick the box that says "Add Python to PATH"**
4. Click Install Now

### 1b. Set up your API keys

1. Open the `backend` folder in File Explorer
2. Find the file called `.env.example`
3. Make a copy of it (right-click → Copy, then right-click → Paste)
4. Rename the copy from `.env.example` to `.env` (just remove `.example`)
5. Open `.env` in Notepad
6. Fill in your keys:

   - **ANTHROPIC_API_KEY** — go to [console.anthropic.com](https://console.anthropic.com), sign in, and create an API key
   - **ONESOURCE_BASE_URL** — from your OneSource API documentation (usually something like `https://api.onesourcetax.com`)
   - **ONESOURCE_CLIENT_ID** and **ONESOURCE_CLIENT_SECRET** — from your OneSource API credentials
   - **HIGHQ_BASE_URL** — your HighQ site address, e.g. `https://yourfirm.highq.com`
   - **HIGHQ_API_KEY** — from HighQ → Settings → Integrations → API

7. Save the file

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

When you're on a OneSource or HighQ page, the extension automatically detects where you are and passes that context to Claude. You'll see a green label appear at the top of the chat panel showing what it detected.

---

## Troubleshooting

| Problem | What to try |
|---|---|
| Red dot (not connected) | Make sure `start.bat` is running and you haven't closed that window |
| "Could not reach backend" | Check the URL at the bottom of the panel — it should say `http://localhost:8000` |
| OneSource errors | Check your `.env` has the correct `ONESOURCE_*` values |
| HighQ errors | Check your `.env` has the correct `HIGHQ_*` values |
| Python not found | Re-install Python and make sure "Add to PATH" is ticked |

---

## Adding new tools in future

To connect a new data source (e.g. HMRC APIs, internal document stores):

1. Create a new file in `backend/tools/` following the same pattern as `onesource.py`
2. Add it to `backend/tools/__init__.py`
3. Restart the backend

---

## Security note

Your `.env` file contains sensitive API keys. Never share it or put it on GitHub.
The backend currently allows all origins — when deploying to a shared server,
ask a developer to restrict `allow_origins` in `main.py` to your specific network.
