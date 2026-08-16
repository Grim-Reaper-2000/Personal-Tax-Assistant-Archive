# Agent Josh — Setup Guide
## How to configure your tenants and credentials

---

## What you need before you start

Agent Josh connects to the systems you already have access to. You will need credentials for each system you want to use. You do not need credentials for systems you don't use — Josh works with whatever you have.

---

## 1. ONESOURCE Credentials

Each ONESOURCE environment (tenant) needs an **OAuth Client ID and Client Secret**. These are created in the ONESOURCE API Administration area.

### How to get your ONESOURCE OAuth credentials

1. Log into your ONESOURCE environment (e.g. `emea1.onesourcetax.com`)
2. Click the **grid icon** (top left) → **API Admin**
3. Click **Applications** in the left menu
4. Click **+ Add Application**
5. Fill in:
   - **Application Name:** AgentJosh (or your name, e.g. "JignaAgentJosh")
   - **Application Type:** Machine Application
   - **Authentication Method:** Client ID and Client Secret
6. Click **Save**
7. The application appears in the list — click the **key icon** (🔑) to view credentials
8. Copy the **Client ID** and **Client Secret** — paste these into Agent Josh Settings

### What URL to use

| Environment | API Base URL | UI URL |
|---|---|---|
| EMEA (most common) | https://api-emea.onesourcetax.com | https://emea1.onesourcetax.com |
| AMER | https://api.onesourcetax.com | https://na.onesourcetax.com |
| APAC | https://api-apac.onesourcetax.com | https://apac.onesourcetax.com |

If you are not sure which region you use, look at the URL when you are logged into ONESOURCE. The subdomain tells you: `emea1`, `na`, or `apac`.

### Client Manager
Leave **Client Manager enabled** unchecked unless you are specifically using ONESOURCE in a firm/managed service context (i.e. you log in and see a client list with multiple firms). Corporate users should always leave this unchecked.

### Product credentials and routing
Do not assume one credential pair covers every product. Agent Josh can store product-specific OCT, OSR, OTP and other authorised routes in the per-user configuration. Configure only what the target tenant/application is approved to use; product enablement, client context and OAuth scope are separate facts.

---

## 2. HighQ Credentials

HighQ credentials are only needed if you have a HighQ Collaborate licence. If you are using ONESOURCE standalone (no HighQ), skip this section.

### How to get your HighQ Bearer Token

1. Log into your HighQ instance (e.g. `yourfirm.highq.com`)
2. Go to **System Admin** → **API Applications**
3. Click **Add** to create a new application:
   - **Application Name:** AgentJosh
   - **Application Type:** User Generated
   - **Token expiry:** Set to maximum (e.g. 28 days / 1 month)
4. Save the application
5. Click the application name to view it
6. Note the numeric **Application ID** from the URL (e.g. `?editApplicationID=125`)
7. To generate a token:
   - Navigate to: `https://yourfirm.highq.com/yourtenantname/authorize.action?response_type=code&client_id=APPLICATION_ID&redirect_uri=https://yourfirm.highq.com/yourtenantname/dashboard.action`
   - Replace `APPLICATION_ID` with the number from step 6
   - Page redirects — copy the `code=XXXXX` value from the URL
   - Exchange for a token using the instructions in the developer portal or ask your HighQ admin

### What you need for Agent Josh Settings

| Field | Where to find it |
|---|---|
| Label | Any name you choose (e.g. "MyFirm Client Portal") |
| Base URL | Your HighQ URL + tenant name, e.g. `https://myfirm.highq.com/myfirm` |
| Site ID | Open the site in HighQ, look at the URL: `metaData.siteID=248` — the number is your Site ID |
| API Key / Bearer Token | The token generated in step 7 above |

**Note:** HighQ bearer tokens expire. The expiry is set when you create the API application. Set it to the maximum allowed to reduce how often you need to refresh it.

---

## 3. Open Arena Token (TR AI Platform)

This powers the AI brain of Agent Josh. It uses your Thomson Reuters employee account.

### How to refresh the Open Arena token

1. Go to [AI Platform](https://aiplatform.thomsonreuters.com) (requires Zscaler)
2. Open **Ask Claude Sonnet 5** (or any experience)
3. Click the **`</>`** icon in the left sidebar (API access)
4. Click **Copy Access Token**
5. Paste into Agent Josh Settings → Open Arena Token → **Save token**

**Important:** This token expires every 24 hours. You will see an error in Josh when it expires. Refresh it using the steps above — takes about 30 seconds.

**Quick shortcut:** If you added the Josh bookmarklet to your browser, just go to the AI Platform page and click it — the token updates automatically.

---

## 4. Companies House API Key (UK only)

Used to look up UK company information automatically. Optional — only needed for UK onboarding workflows.

### How to get a Companies House API key

1. Go to [developer.company-information.service.gov.uk](https://developer.company-information.service.gov.uk)
2. Register for a free account (any email address)
3. Create an application — select **Live** environment
4. Copy the **API Key**
5. Paste into Agent Josh Settings → Companies House API Key

**Free and unlimited** — no cost, no rate limit issues for normal use.

---

## 5. Adding tenants in Agent Josh

Once you have your credentials:

1. Open Agent Josh (click the TR icon in your browser toolbar)
2. Click **⚙️ Settings** in the top right of the panel
3. Under **ONESOURCE Tenants** → click **＋ Add ONESOURCE Tenant**
4. Fill in your credentials and click **Test Connection** — you should see ✓ Connected
5. Click **Save**
6. Click **Set as Default** if this is your main ONESOURCE environment
7. Repeat for any additional ONESOURCE tenants or HighQ tenants

### Switching between tenants

- In Settings, click **Activate** next to any tenant to switch to it
- The header shows which tenants are currently active: `GFN · GlobalFirm`
- You can switch ONESOURCE and HighQ independently

---

## 6. What if I don't have one of these systems?

That's fine. Agent Josh works with whatever you have configured:
- **No HighQ?** Skip the HighQ section. All HighQ tools will simply not be used.
- **No OTP?** Skip — Josh won't show OTP options if the credentials aren't set.
- **No Companies House key?** Skip — UK company lookup won't work but everything else will.

---

## Troubleshooting

| Problem | Solution |
|---|---|
| "Token expired" error | Refresh Open Arena token (Section 3 above) |
| "Access denied" on ONESOURCE | Check your Client ID/Secret are correct; verify your account has access to that product |
| "Connection failed" on Test | Check the Base URL is correct for your region; check credentials are copied correctly without spaces |
| HighQ "Unauthorised" | Bearer token may have expired — generate a new one (Section 2 above) |
| Josh not responding | Check the backend is running: open a browser tab to `http://localhost:8000/health` |

---

## Sharing your configuration with colleagues

**Your credentials are stored locally on your machine** in the stable per-user application configuration store. On Windows the default is `%LOCALAPPDATA%\AgentJosh\tenants.json`; it is outside the Git checkout and shared by that user's local Agent Josh clones/worktrees. `backend/tenants.json` is legacy migration input only and is ignored by Git.

When a colleague or a second machine sets up Agent Josh, it starts with its own empty per-user configuration and must add only locally authorised tenants. Never copy the ASUS store to a work machine, attach it to a ticket/PR, or place it in Git.

If you want to share the list of tenant names (not credentials) so a colleague knows which environments to add, you can share this guide with a note of which environments are available to your team.

---

For clean-clone engineering setup and the complete environment-variable contract, see `docs/BOOTSTRAP.md`.
