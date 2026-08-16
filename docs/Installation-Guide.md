# Installation Guide

For a Git clone, developer dependencies, environment/secret matrix, machine policy, and credential-free validation, use [BOOTSTRAP.md](BOOTSTRAP.md). This page covers the current Windows/Chrome end-user surface.

## Before You Begin

### Prerequisites

| Requirement | Notes |
|---|---|
| Google Chrome | Required. The extension is Chrome-only. |
| ONESOURCE access | You will need a Client ID and Client Secret from your ONESOURCE API Admin panel. |
| Zscaler (TR network) | Required to access Open Arena (aiplatform.thomsonreuters.com). Must be active on your machine. |
| Windows and Python | The backend runs on Windows and requires Python 3.10+ with the Windows `py` launcher. Dependencies are installed into a local virtual environment. |

You do not need Node.js for the main application. Install Python 3.10+ with the
Windows `py` launcher; `start.bat` manages the backend virtual environment and
Python packages.

---

## What Is in the Package

```
agent-josh/
├── backend/
│   ├── start.bat               ← Double-click to start the backend
│   ├── main.py                 ← Backend entry point (for manual start)
│   └── requirements.txt        ← Python package list installed by start.bat
├── extension/
│   ├── manifest.json
│   ├── panel.html
│   └── ...                     ← All extension files
└── docs/
    ├── About-Agent-Josh.md
    ├── Installation-Guide.md   ← This document
    ├── How-To-Use.md
    ├── Release-Notes.md
    └── Quick-Reference.md
```

---

## Step 1: Start the Backend

The backend is a local service that handles all connections to ONESOURCE, HighQ, and Open Arena. It must be running whenever you use Josh.

**Easiest method (Windows):**

1. Open the `backend` folder in the Git checkout.
2. Double-click `start.bat`. It creates `venv` and installs `requirements.txt` as needed.
3. A terminal window will open. Leave it running in the background.

**Alternative (terminal):**

1. Open a terminal or PowerShell window.
2. Navigate to the `backend` folder.
3. Run: `.\venv\Scripts\python main.py`

**Verify the backend is running:**

Open Chrome and go to: `http://localhost:8000/health`

You should see: `{"status":"ok"}`

If you see an error or a blank page, the backend is not running. Check the terminal window for error messages and refer to the Troubleshooting section below.

> The backend must be running each time you use Josh. You may wish to add `start.bat` to your Windows startup items if you use Josh daily.

---

## Step 2: Install the Chrome Extension

1. Open Google Chrome.
2. In the address bar, type: `chrome://extensions` and press Enter.
3. In the top-right corner, enable **Developer Mode** using the toggle.
4. Click **Load unpacked**.
5. In the file browser, navigate to the `extension` folder inside the package and select it.
6. The Thomson Reuters icon will appear in your Chrome toolbar.
7. Click the puzzle piece icon in the toolbar and pin Agent Josh so the icon is always visible.

---

## Step 3: Configure Your First ONESOURCE Tenant

1. Click the TR icon in the Chrome toolbar to open the Josh panel.
2. Click the settings icon (⚙️) in the top-right of the panel.
3. Select **Download Setup Guide** and follow the on-screen instructions, or proceed directly:
4. Click **Add Tenant**.
5. Enter:
   - **Tenant name** — a label of your choosing (e.g., "Client A Production")
   - **Client ID** — from your ONESOURCE API Admin panel
   - **Client Secret** — from your ONESOURCE API Admin panel
   - **Base URL** — your ONESOURCE environment URL
6. Click **Test Connection**. You should see a green confirmation.
7. Click **Save**, then **Set as Default** if this is your primary tenant.

Repeat for additional tenants as needed. There is no limit on the number of tenants you can configure.

The saved settings live in `%LOCALAPPDATA%\AgentJosh\tenants.json` by default, outside the checkout. Never add that file, `.env`, or credential values to Git. Separate machines use separate locally authorised settings.

---

## Step 4: Configure Your Open Arena Token

Open Arena is the Thomson Reuters AI gateway that powers Josh's responses. You need a personal access token from the TR AI Platform.

**Obtaining your token:**

1. Ensure Zscaler is active.
2. Go to: [https://aiplatform.thomsonreuters.com](https://aiplatform.thomsonreuters.com)
3. Sign in with your Thomson Reuters credentials.
4. Open the **Ask Claude Sonnet** interface (or the equivalent model listed).
5. Open the **API Access** panel (usually via your profile or a settings icon).
6. Copy the **Access Token**.

**Adding the token to Josh:**

1. Click ⚙️ in the Josh panel.
2. Scroll to **Open Arena Token**.
3. Paste the token and click **Save**.

**Using the bookmarklet (alternative):**

The Setup Guide includes a bookmarklet that automates token retrieval from the AI Platform page. Drag it to your bookmarks bar and click it while on the AI Platform page — it will copy the token directly to Josh without manual pasting.

> **Note:** Open Arena tokens expire after 24 hours. You will need to refresh the token daily. The bookmarklet is the fastest way to do this.

---

## Step 5: Verify Everything Works

With the backend running and your tenant and token configured:

1. Click the TR icon to open the Josh panel.
2. Type: `hello` and press Enter.
   - Josh should respond with a greeting. If it does not, check the backend is running and the Open Arena token is set.
3. Type: `list my ONESOURCE datasets` and press Enter.
   - Josh should return a list of datasets from your configured tenant. If it returns an error, verify your tenant credentials using **Test Connection** in Settings.

---

## Troubleshooting

### The backend will not start

- Check that no other application is using port 8000. You can check in PowerShell with: `netstat -ano | findstr :8000`
- Review the terminal output for specific error messages.
- Ensure you are running `start.bat` from the `backend` folder, not from a different location.

### The extension is not loading

- Confirm Developer Mode is enabled in `chrome://extensions`.
- Confirm you selected the `extension` folder (which contains `manifest.json`), not the parent package folder.
- If the extension appears with an error icon, click **Details** to see the specific error.

### Connection errors when talking to ONESOURCE

- Click ⚙️ → select your tenant → **Test Connection**. The error message will indicate whether it is a credentials issue or a network issue.
- Confirm the Base URL matches your ONESOURCE environment exactly, including the protocol (`https://`).
- Check that your Client ID and Secret are still valid in the ONESOURCE API Admin panel.

### Josh is not responding / Open Arena errors

- Confirm your Open Arena token is set in Settings and has not expired (tokens last 24 hours).
- Confirm Zscaler is active — Open Arena is not accessible without it.
- Refresh your token using the AI Platform page or the bookmarklet.

### The health check page shows an error

- The backend is not running. Start it using `start.bat`.
- If the bat file opens and closes immediately, open a terminal in the `backend` folder and run `.\start.bat` to see the full error output.
