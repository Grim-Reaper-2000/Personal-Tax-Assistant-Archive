# Installing Agent Josh

This is the human-facing installation guide. Developers should use
[development.md](development.md) for environment and test commands.

## Prerequisites

- Windows
- Google Chrome or another compatible Chromium browser
- Python 3.10 or newer with the Windows `py` launcher
- Access to Thomson Reuters Open Arena when AI responses are required
- Credentials for each ONESOURCE or HighQ environment you intend to use

Node.js is not required for the main extension/backend application. It is used
only by the separate board-pack prototype.

## Start the backend

Open the repository's `backend` folder and double-click `start.bat`, or run:

```powershell
cd backend
.\start.bat
```

The script creates or reuses `backend\venv`, installs runtime dependencies from
`requirements.txt`, and starts the backend locally. Verify it at:

```text
http://localhost:8000/health
```

The terminal must remain open while using Agent Josh.

## Install the Chrome extension

1. Open `chrome://extensions`.
2. Enable **Developer mode**.
3. Select **Load unpacked**.
4. Choose this repository's `extension` folder, which contains `manifest.json`
   and the side-panel entrypoint `panel.html`.
5. Pin Agent Josh from Chrome's extensions menu if desired.

## Configure access

Open Agent Josh, select **Settings**, and configure the environments you use.
Follow [../Agent-Josh-Setup-Guide.md](../Agent-Josh-Setup-Guide.md) for:

- ONESOURCE tenant credentials and regional URLs
- HighQ credentials
- Open Arena token refresh
- optional Companies House configuration
- tenant switching and credential troubleshooting

Configuration is stored locally. `backend/tenants.json` and `backend/.env` are
Git-ignored and must not be shared or committed.

## Verify the installation

1. Confirm `/health` returns a response with `"status":"ok"`.
2. Confirm the side-panel indicator is green.
3. Add a fresh Open Arena token in Settings if AI chat reports an expired or
   missing token.
4. Use **Test Connection** for each configured tenant before running actions.

## Troubleshooting

- **Backend offline:** run `backend\start.bat` and review its terminal output.
- **Port already used:** run `netstat -ano | findstr :8000`.
- **Extension will not load:** select the `extension` folder, not the repository
  root, and inspect errors in `chrome://extensions`.
- **ONESOURCE or HighQ errors:** check the active tenant and use **Test
  Connection** in Settings.
- **Open Arena errors:** confirm network access and refresh the token described
  in the setup guide.

For everyday commands, see [Quick-Reference.md](Quick-Reference.md).
