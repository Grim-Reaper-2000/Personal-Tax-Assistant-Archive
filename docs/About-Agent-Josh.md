# About Agent Josh

This document describes the product and its intended user experience. The
authoritative technical architecture is in [architecture.md](architecture.md),
and the development workflow is in [development.md](development.md).

## What Is Agent Josh?

Agent Josh is an AI assistant built specifically for tax and accounting professionals who use Thomson Reuters ONESOURCE and HighQ. It sits alongside your browser as a lightweight panel, available on any page, and lets you interact with your ONESOURCE tenants and HighQ environment through natural language conversation. Josh is powered by Claude (Anthropic's AI) delivered through Thomson Reuters' secure Open Arena platform, meaning your queries and data remain within Thomson Reuters infrastructure. It is not a general-purpose chatbot: every capability is purpose-built around the ONESOURCE and HighQ product surface, UK tax legislation, HMRC guidance, and the day-to-day workflow of a tax professional.

---

## The Problem Josh Solves

Working across ONESOURCE, HighQ, HMRC Manuals, Companies House, and internal spreadsheets means constant context-switching. Finding a single computation figure can mean navigating multiple menus; checking the status of a client onboarding means opening a separate system; looking up legislation means leaving your workflow entirely. The result is that a significant portion of a tax professional's day is spent on information-gathering and administration rather than on the analysis and advice that creates real value. Josh is designed to eliminate that overhead.

---

## What You Can Achieve With Josh

Rather than listing features, the following describes what Josh allows you to do in practice:

- **Get instant answers about tax return figures** without navigating into reports or opening a dataset. Ask Josh a specific question and it will query ONESOURCE directly and return the figure, with a source link.
- **Ask questions in plain English.** For example: *"What is the effective tax rate for ACME UK this year?"* or *"Show me the PCTCT for Hartley Paper 2024."* No need to know where in ONESOURCE that figure lives.
- **Set up new users, clients, and entities in ONESOURCE through conversation.** Josh walks you through the required fields, confirms with you before making any change, and executes the API call on your behalf.
- **Track deadlines and due dates across your whole portfolio at a glance.** Josh can query the ONESOURCE Calendar and HighQ deadline tracking in a single sweep, giving you a consolidated view without switching between systems.
- **Look up HMRC guidance and UK legislation without leaving your workflow.** Josh has access to the HMRC Manuals (CTM, BIM, CA, INTM, CFM, CG) and UK legislation via legislation.gov.uk. Ask for a specific manual reference or a legislative provision and Josh returns the full text.
- **Upload source data in any format and let Josh extract what ONESOURCE needs.** Drop an Excel or CSV file into the panel and Josh identifies the relevant figures and offers to import them into the correct ONESOURCE dataset.
- **Switch between multiple ONESOURCE environments instantly.** If you work across several tenants — for example, different clients or firms — you can configure all of them in Josh and switch between them with a single click.
- **Start your day with a morning briefing.** When you open Josh, it runs a sweep of your connected systems and surfaces what needs attention: upcoming deadlines, outstanding KYC, entities awaiting sign-off, and anything flagged since yesterday.

---

## How Josh Works

Josh is a browser extension that floats alongside any page in Chrome. It does not require you to navigate away from what you are doing. Underneath the extension, a lightweight local backend handles the connections to external systems.

**Connections and credentials.** Josh connects to your ONESOURCE tenants using OAuth credentials that you configure — your Client ID and Client Secret, scoped to your own access. It connects to HighQ using the bearer token for your HighQ instance. Credentials are stored locally on your machine and are never shared with colleagues or uploaded to a cloud service. Each person who installs Josh configures their own tenants.

**Open Arena (AI).** Josh uses Claude, Anthropic's AI, delivered through Thomson Reuters' Open Arena platform. Open Arena is Thomson Reuters' internal AI gateway and operates within TR's infrastructure. Your queries, the data Josh retrieves, and the AI responses all remain within this environment. Josh accesses Open Arena using a personal access token that you obtain from the TR AI Platform.

**Auditability.** Josh does not expect you to take its word for anything. Every figure it returns is accompanied by a confidence flag and a source reference. The SOURCES section of every response shows exactly which API endpoint returned the data, so you can verify independently if needed. Where Josh has performed a calculation on top of raw data, it distinguishes this clearly from figures that came directly from ONESOURCE.

---

## What Josh Cannot Do

It is important to understand these boundaries:

- **Josh cannot access systems you do not have credentials for.** If you do not have a working API credential for a given ONESOURCE tenant or HighQ instance, Josh cannot reach it.
- **Josh cannot override ONESOURCE permissions.** Your API credentials carry the same access rights as your user account. If you cannot perform an action in the ONESOURCE UI, Josh cannot perform it either.
- **Josh is AI — verify important figures before filing or presenting.** Josh is designed to be accurate and always shows its sources, but AI systems can make mistakes. Treat Josh's output as a starting point, not a final authority, for any figure that will appear in a filing or a client-facing document.
- **Josh does not store conversation history in the cloud.** Conversation history is saved locally only, on your machine. It is not synced, not visible to Thomson Reuters, and not accessible to anyone else.

---

## The Team Behind Josh

Agent Josh was designed and built by Josh Allen, Solutions Engineering, Thomson Reuters. It is an internal presales and productivity tool, developed to demonstrate and accelerate the value of ONESOURCE and HighQ for accounting firm clients.

For questions, issues, or feedback, contact Josh Allen directly or raise a query through the Josh panel using the help (?) button.
