# HighQ Collaborate API -- How-To Reference

## Common patterns and lessons learned

*(Redacted for distribution 2026-08-07: the original doc had a live App Secret and Bearer Token in plain text — those specific values are stripped below. Everything else is unchanged. If you need real credentials for your own HighQ instance, generate your own per the Setup Guide — never reuse another instance's token.)*

---

## Authentication

### Getting a bearer token (OAuth Authorization Code flow)

1. Navigate to this URL in browser while logged in:
```
https://{hostname}/{tenant}/authorize.action?response_type=code&client_id={appID}&redirect_uri={redirectURL}
```
2. Page redirects -- copy the `code=XXXXX` from the URL
3. Exchange via PowerShell:
```powershell
$code = "PASTE_CODE_HERE"
$body = "grant_type=authorization_code&client_id={appID}&client_secret={secret}&code=$code&redirect_uri={redirectURL}"
$r = Invoke-RestMethod -Uri "https://{hostname}/{tenant}/api/oauth2/token" -Method POST -Body $body -ContentType "application/x-www-form-urlencoded"
$token = $r.access_token
```
Token expiry is configurable -- set to 1 month (2419200 seconds) on JA-Integration app. Refresh token also returned and does not expire.

### Refreshing the token (no browser required)
```powershell
$body = "grant_type=refresh_token&client_id={appID}&client_secret={secret}&refresh_token={refresh_token}"
$r = Invoke-RestMethod -Uri "https://{hostname}/{tenant}/api/oauth2/token" -Method POST -Body $body -ContentType "application/x-www-form-urlencoded"
$newToken = $r.access_token
$newRefresh = $r.refresh_token  # save this for next refresh
```
**PAD unattended pattern:** Store access_token + refresh_token in PAD secure variables. On 401 response, call refresh endpoint automatically -- no browser needed. Only the very first token requires a browser step.

**Key limitation from developer portal:** HighQ does NOT support client_credentials grant type. Initial token always requires browser authentication screen. No workaround exists -- this is by design. Plan for manual one-time token generation when setting up PAD flows.

**Key lesson:** client_id is the NUMERIC app ID (found in edit page URL `?editApplicationID=X`), not the app name.

---

## Sites

### List all sites
```powershell
$xml = [xml](Invoke-RestMethod -Uri "https://{host}/{tenant}/api/1/sites" -Headers @{Authorization="Bearer $token"})
$xml.sites.site | Select-Object id, sitename
```
API version: **1**

### Create a site
```powershell
$body = '<site><sitename>My Site</sitename><sitedescription>Description</sitedescription></site>'
$xml = [xml](Invoke-RestMethod -Uri "https://{host}/{tenant}/api/1/sites" -Headers @{Authorization="Bearer $token"; "Content-Type"="application/xml"} -Method POST -Body $body)
$xml.site.id  # new site ID
```

### Enable modules on a site
```powershell
$body = '<site><module><isheet enable="1"/><task enable="1"/><event enable="1"/><people enable="1"/><activity enable="1"/></module></site>'
Invoke-RestMethod -Uri "https://{host}/{tenant}/api/1/sites/{siteid}" -Headers @{Authorization="Bearer $token"; "Content-Type"="application/xml"} -Method PUT -Body $body
```
**Key lesson:** API PUT to enable modules may silently succeed but iSheets must also be ticked in the UI (Site Admin → Modules) before iSheet creation works.

---

## iSheets

### Create an iSheet
```powershell
$body = "<isheet><title>Sheet Name</title><description>Description</description></isheet>"
$response = curl.exe -s -X POST "https://{host}/{tenant}/api/3/isheets/admin?siteid={siteid}" `
    -H "Authorization: Bearer $token" `
    -H "Content-Type: application/xml" `
    -d $body
# Response contains <id>XXXX</id>
```
API version: **3**. Endpoint: `/isheets/admin`. siteid MUST be query param.

**Key lessons:**
- Use `curl.exe` not `Invoke-RestMethod` -- avoids XML parsing issues
- siteid as header returns 403 "siteid queryparam is required"
- iSheets module must be enabled in UI before creation works
- API versions 1, 8, 9, 13, 15, 20 all return 404 for this endpoint -- only v3 works

### List iSheets on a site
```powershell
$xml = [xml](Invoke-RestMethod -Uri "https://{host}/{tenant}/api/3/isheets/admin?siteid={siteid}" -Headers @{Authorization="Bearer $token"})
$xml.isheets.isheet | Select-Object id, title
```

### Create an iSheet record (data row)
`POST /api/3/isheet/{isheetid}/items?siteid={siteid}`
```powershell
$xml = "<?xml version=`"1.0`" encoding=`"UTF-8`"?><isheet><data><item><column attributecolumnid=`"XXXX`"><rawdata><value>VALUE</value></rawdata></column></item></data></isheet>"
$xml | Out-File "$env:TEMP\hq-rec.xml" -Encoding utf8 -NoNewline
$r = curl.exe -s -X POST "https://{host}/{tenant}/api/3/isheet/{id}/items?siteid={siteid}" -H "Authorization: Bearer $token" -H "Content-Type: application/xml" --data-binary "@$env:TEMP\hq-rec.xml"
# Returns progressivekey -- poll: curl.exe -s -X POST ".../api/3/progressivekeystatus/{key}?siteid={siteid}"
```
Key lessons:
- Use `attributecolumnid` not `columnid` in items endpoint
- Must use `--data-binary "@file"` not `-d` (encoding issues)
- Mandatory choice columns reject if value doesn't match exactly -- temporarily make non-mandatory for seeding
- Returns progressivekey for async processing

### Create an iSheet view with filter
`POST /api/3/isheets/admin/{isheetid}/views?siteid={siteid}`
```xml
<isheetview>
  <title>View Name</title>
  <markasdefault>0</markasdefault>
  <columns><column><columnid>XXXX</columnid></column></columns>
  <viewfilter>
    <row><rowid>1</rowid><columnid>XXXX</columnid><operatorid>1</operatorid><oprand>FilterValue</oprand><logicaltype>1</logicaltype></row>
  </viewfilter>
</isheetview>
```
Key lessons:
- `logicaltype` must be `1` (NOT "AND"/"OR" -- those fail)
- Must include at least one `<column><columnid>` or returns error
- operatorid 1 = equals

### iSheet permissions
`PUT /api/3/isheets/admin/{isheetid}/permissions?siteid={siteid}`

**Key lesson -- system groups vs site groups:**
- System groups (created via System admin → Group admin) do NOT appear in iSheet permissions matrix
- Site groups (created via Site admin → User management → Groups → Add) DO appear
- Always create site-level groups for iSheet permissions -- system groups are for system-wide settings only

**Correct XML format (usergrouptype="2" for groups):**
```xml
<isheetpermissions usergrouptype="2" ispermissionenable="1">
  <isheetpermission>
    <id>178</id>
    <isheetview><all>true</all></isheetview>
    <isheetedit><all>true</all></isheetedit>
  </isheetpermission>
</isheetpermissions>
```
Empty response = success. GET also returns empty -- verify via UI.

### How to create site groups (summary)
1. Go to Site → Admin → User management → Groups → Add
2. Fill in name, description, optionally copy permissions from existing group
3. Save -- group appears immediately in iSheet permissions matrix
4. To add users: Admin → User management → Users → click user → Groups → search and add

**Why not system groups:** System groups exist platform-wide but do NOT appear in the iSheet permissions matrix or site group user search. Create site-level groups for all site-specific access control.

**Module permissions for groups:**
`POST /{version}/sites/{siteid}/groups/{groupid}/modulepermissions`
Controls which modules (Home, Files, Tasks, Events, Custom Pages) the group can access.
iSheet access is NOT in this modal -- it is set per-iSheet via Manage permissions.

**iSheet access default:** All site members can see all iSheets by default. Enable permissions on an iSheet only when you need to RESTRICT access.

### Add a column to an iSheet
`POST /api/3/isheets/admin/{isheetid}/columns?siteid={siteid}`

**Key lesson:** Must include `<section>` in the XML body -- without it returns 403 "section is required". Get the section ID from an existing column on the same iSheet first.

Returns a progressive key -- poll to confirm success:
```powershell
$body = "<?xml version=`"1.0`" encoding=`"UTF-8`"?><columns><column><name>Column Name</name><type>1</type><section>SECTION_ID</section><columnspecificdetail><mandatory>0</mandatory><columnwidth>150</columnwidth><allowsearch>1</allowsearch></columnspecificdetail></column></columns>"
$body | Out-File "$env:TEMP\hq-col.xml" -Encoding utf8 -NoNewline
$r = curl.exe -s -X POST "https://{host}/{tenant}/api/3/isheets/admin/{isheetid}/columns?siteid={siteid}" -H "Authorization: Bearer $token" -H "Content-Type: application/xml" --data-binary "@$env:TEMP\hq-col.xml"
# Response contains <columnid>XXXX</columnid> directly (no progressive key needed in practice)
```

Column types: 1=Text, 2=Multi-line text, 3=Choice, 4=Number, 5=Date, 6=User lookup, 7=URL

**Get section ID:** Read any existing user column from the iSheet -- the `<section>` value is the section ID to reuse.

---

## Groups

### Create a group
```powershell
$body = "<group><name>GroupName</name><description>Description</description></group>"
curl.exe -s -X POST "https://{host}/{tenant}/api/20/groups" -H "Authorization: Bearer $token" -H "Content-Type: application/xml" -d $body
```
API version: **20**

**Key lessons:**
- GET /groups only returns system groups (sourceTypeId=1) -- user-created groups invisible to API GET
- Get group IDs from the UI edit page URL: `?systemGroup.groupID=X`
- "Already exists" error on POST confirms group was created even if GET doesn't show it

### Get group ID
Go to System admin → Group admin → click group → Edit. Group ID is in URL: `?systemGroup.groupID=X`

---

## External Services

### List external services
```powershell
$xml = [xml](Invoke-RestMethod -Uri "https://{host}/{tenant}/api/20/externalservices" -Headers @{Authorization="Bearer $token"})
$xml.externalServices.externalService | Select-Object id, name, status
```
API version: **20** (v1 returns 404)

### Execute an external service
```javascript
// Browser console
fetch('/{tenant}/api/20/externalservices/{id}/execute', {method:'POST', credentials:'include', headers:{'Content-Type':'application/json'}, body:'{"key":"value"}'}).then(r=>r.text()).then(d=>console.log(d))
```
**Key lesson:** HighQ validates outbound proxy -- if host not whitelisted you get "Unable to identify proxy for host: X". Requires infrastructure team to whitelist the domain.

---

## Navigation

### API version for navigation
`/api/9/navigation` -- version 9

---

## Known Limitations & Blockers

1. **External Services OAuth scope** -- HighQ OAuth 2.0 doesn't send `scope` parameter. ONESOURCE requires scope. Workaround: header-based auth with static token (limited lifetime).
2. **External Service outbound proxy** -- the ONESOURCE API host must be whitelisted on HighQ infrastructure. Raises "Unable to identify proxy for host" error.
3. **Cross-iSheet workflow rules** -- "Update iSheet record" action only updates the triggering record, not records on other iSheets. Workaround: External Service middleware.
4. **Column creation via REST API** -- Returns HTTP 500. Must use browser console with internal form action or `--data-binary @file` with curl.exe.
5. **iSheet creation API version** -- Only v3 `/isheets/admin` works. All other versions 404.
6. **Group GET via API** -- Only returns system groups. User-created groups must have IDs retrieved from UI edit page URL.
7. **Bearer token via client_credentials** -- Not supported for "User generated" API applications. Must use authorization_code flow with browser redirect.

---

## ONESOURCE Product Coverage by Jurisdiction

| Jurisdiction | Product | Cloud Status |
|---|---|---|
| UK | OCT | Live ✅ |
| Australia | OCT | Live ✅ |
| South Africa | OCT | Live ✅ |
| Malaysia | OCT | Live ✅ |
| Ireland | OCT | Not on cloud yet |
| Netherlands | OCT | End of 2026 |
| United States | OIT (Income Tax) | Live ✅ |
| Canada | Separate product | |
| Brazil | Separate product | |

OCT Template dropdown options for iSheet: UK Corporate Tax / Australia Corporate Tax / South Africa Corporate Tax / Malaysia Corporate Tax / Ireland Corporate Tax / Netherlands Corporate Tax

---

## Configuring your own HighQ instance (site/app setup pattern)

The values below are specific to one demo instance and are **not shipped here** — set up your own via the Setup Guide (App Applications → Add, and Site Admin → iSheets) and record your own site ID, app ID, and iSheet/column IDs the same way. The structure below is the template to follow, not a value to reuse:

| Item | What to record |
|---|---|
| Site | Your site name |
| Site ID | From the site URL |
| App ID | From your API application's edit page URL |
| App Secret | Generate your own — never share |
| Redirect URL | Your dashboard action URL |
| External Service (if used) | Name + ID from External Services admin |
| iSheet IDs | One per iSheet you create (Client Acceptance Register, KYC Register, etc.) |
| Bearer Token | Generate your own per the Authentication section above |

### Files Module -- Folder API pattern
- Create folder: `POST /api/1/folders?parentfolderid={id}` -- body: `<folder><name>X</name><accessInherited>1</accessInherited></folder>`
- Upload file: `POST /api/1/files/content` -- multipart/form-data, params: `parentfolderid`, `filename`, `file`
- Design your own folder structure per client (e.g. Annual Accounts / Corporation Tax / Tax Provision / AML Documents / Engagement Letters / Correspondence subfolders per client)

### Files module -- access notes
- Files must be added to site navigation containers manually (Admin → Navigation) to be visible in the menu
- Set folder-level permissions per client group so each client group can only see their own client folder, not others'
- Folder permissions: Files module → folder → ... → Manage permissions (UI only, same as iSheets)

### PAD Flow patterns (for reference, adapt to your own site)
- CH Lookup flow: upload downloaded accounts PDF to the client's Annual Accounts folder
- New client onboarding flow: create a client root folder + standard subfolders using the folder create API
