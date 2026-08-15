# How to Use Agent Josh

## Opening the Panel

Click the Thomson Reuters icon in your Chrome toolbar at any time, on any page. The Josh panel opens as a floating sidebar. It does not navigate you away from whatever you are working on.

If the icon is not visible, click the puzzle piece icon in the toolbar and pin Agent Josh.

---

## Morning Briefing

When you open Josh for the first time each day, it automatically runs a sweep of your connected systems and presents a morning briefing. This covers:

- Upcoming deadlines and due dates from the ONESOURCE Calendar
- Entities or clients with outstanding KYC requirements
- HighQ onboarding pipeline status (if HighQ is configured)
- Any items that have changed status since your last session

You can also trigger the briefing at any time by typing: `morning briefing`

The briefing is the recommended way to start your working day with Josh. It surfaces the items that need attention without you having to check each system individually.

---

## Asking Questions

Josh understands natural language. You do not need to use specific commands or syntax. Describe what you want to know, and Josh will query the appropriate system and return the answer.

**Examples:**

- *"What is the PCTCT for ACME UK 2024?"*
- *"Show me the effective tax rate for Hartley Paper for the current period."*
- *"Which entities in the ACME group have not yet filed?"*
- *"What is the deferred tax balance for Morrison Holdings?"*

Be as specific as possible. Including the entity name and year in your question gives Josh the best chance of returning the right figure immediately without needing to ask a follow-up.

If Josh does not have enough information to answer, it will ask you to clarify rather than guess.

---

## Taking Actions

Josh can make changes in ONESOURCE and HighQ on your behalf — but it will always ask you to confirm before executing any write operation. You will see a confirmation prompt that describes exactly what Josh is about to do. Approve it explicitly before Josh proceeds.

**Examples:**

- *"Update the KYC status for Hartley Paper to Verified."*
- *"Create a due date for ACME UK 2024 corporation tax return — 31 December 2025."*
- *"Add a new user to the ACME tenant — Jane Smith, read-only access."*

If you do not approve the confirmation prompt, no change is made.

---

## Working With ONESOURCE

### Finding Datasets and Entities

- *"List my ONESOURCE datasets."*
- *"Show me the entities in the ACME group."*
- *"Which datasets are currently open?"*

### Reading Computation Figures

Ask for any figure by name, entity, and period. Josh queries the ONESOURCE computation engine and returns the figure with a source reference.

- *"What is the PCTCT for ACME UK 2024?"*
- *"Show me the tax on profits for Morrison Holdings 2023."*
- *"What is the deferred tax charge for this period?"*

### Comparing Year on Year

- *"Compare ACME UK 2024 versus 2023."*
- *"Show me how the effective tax rate has changed over the last three years."*

### Checking Filing Status

- *"Which entities in the ACME group are ready to file?"*
- *"Check filing readiness for Hartley Paper."*
- *"Are there any entities with a status of 'Awaiting Review'?"*

### Creating Due Dates in the Calendar

- *"Create a due date for ACME UK — corporation tax return — due 31 December 2025."*
- *"What due dates do I have coming up in the next 30 days?"*

### Managing Users and Permissions

If you have administrator access on your ONESOURCE tenant:

- *"Add a new user — Jane Smith — to the ACME environment."*
- *"What access does John Brown have on the Hartley Paper dataset?"*
- *"Show me all users on the ACME tenant."*

Josh will only execute user management actions if your API credentials carry the necessary permissions.

---

## Working With HighQ

If HighQ is configured in your Josh settings, you can query and update HighQ data alongside ONESOURCE.

### Checking Client Onboarding Status

- *"What is the onboarding status for Hartley Paper?"*
- *"Show me all clients where KYC is outstanding."*

### Updating Deadlines

- *"Update the filing deadline for ACME UK on HighQ to 31 January 2026."*
- *"Mark the engagement letter for Morrison Holdings as received."*

### Morning Briefing From HighQ

HighQ data is included automatically in the morning briefing. To query it directly:

- *"Show me the HighQ onboarding pipeline."*
- *"Which clients have outstanding items on HighQ?"*

---

## Uploading Files

Click the paperclip icon in the Josh panel to attach a file.

Josh supports Excel (.xlsx) and CSV files. When you upload a file, Josh analyses its contents and identifies the data that is relevant to your ONESOURCE datasets. It then presents a summary of what it found and asks whether you want to import the data.

Confirm the import and Josh will push the data to the appropriate ONESOURCE dataset via the API.

This is particularly useful for source data from clients that arrives in spreadsheet format and would otherwise require manual re-entry.

---

## Switching Tenants

If you have configured multiple ONESOURCE or HighQ tenants:

1. Click ⚙️ in the Josh panel.
2. You will see a list of all configured tenants.
3. Click **Activate** next to the tenant you want to work with.
4. The active tenant is shown in the header of the Josh panel.

You can switch tenants at any time without restarting the backend or the extension.

---

## Understanding Josh's Answers

Every figure or piece of data that Josh returns is accompanied by a confidence flag. This tells you how directly the data came from the source system.

| Flag | Meaning |
|---|---|
| ✅ | The figure came directly from the ONESOURCE or HighQ API. It is a raw value from the system and can be relied on as such. |
| ⚠️ | Josh calculated this figure using data from the API. The underlying data is real, but verify the arithmetic before relying on the result. |
| ❌ | Josh inferred this without direct data from the system. Do not use this figure for a filing or a client-facing document. |

**SOURCES section.** Every response includes a SOURCES section that lists the specific API endpoint, dataset, and period that the data came from. Where possible, these are clickable links that take you directly to the relevant location in ONESOURCE.

**Show workings.** If you want to understand how Josh arrived at a figure, ask: *"Show workings for [figure]."* Josh will break down the calculation step by step, including the raw values and the arithmetic applied.

---

## Saving Conversations

Click the 📄 button in the Josh panel to save the current conversation to your local history. Saved conversations appear in the history sidebar and can be reopened for reference.

History is stored locally on your machine. It is not uploaded to any server or visible to anyone else.

---

## Tips for Getting the Best Results

**Be specific.** *"ACME UK 2024"* is more effective than *"ACME"*. Include the entity name, the year, and the specific figure you are looking for wherever possible.

**Use context within a conversation.** Josh remembers everything that has been said in the current conversation. You can refer back to earlier answers: *"You showed me the PCTCT for ACME UK earlier — what is the equivalent for Morrison Holdings?"*

**Correct Josh if it is wrong.** If Josh returns an incorrect figure or misunderstands your question, tell it: *"That is not right — the figure should be X."* Josh will reconsider its answer. Always verify against the SOURCES section if you suspect an error.

**Discover what Josh can do.** If you are unsure whether Josh can help with something, ask: *"What can you do with ONESOURCE?"* or *"What can you do with HighQ?"* Josh will return a list of available capabilities for each system.

---

## Giving Feedback

- Use **thumbs up** to mark a response as helpful.
- Use **thumbs down** to describe an incorrect or unhelpful response.
- Use the **Help** button and **Submit Issue** for a detailed problem report.

Feedback may be recorded locally and sent to the configured administrative
feedback channel for review. Do not include credentials or access tokens in a
feedback description.
