# Release Notes

## Version 1.0 — July 2026

Initial release of Agent Josh.

---

### ONESOURCE Corporate Tax (OCT)

- Computation queries: retrieve any figure from the CT computation by entity and period
- Sheet data: query individual computation sheets and cell values
- Reports: run and retrieve standard OCT reports
- Imports: push data to OCT datasets from Excel and CSV uploads
- Filing status: query entity and group filing readiness

### ONESOURCE Statutory Reporting (OSR)

- Entity queries: retrieve entity information and reporting status
- Period queries: check period status and filing progress

### ONESOURCE Tax Provision (OTP)

- Dataset queries: list and retrieve OTP datasets
- Provision queries: retrieve current tax provision figures

### ONESOURCE Platform

- User management: list, add, and manage users (where your credentials carry admin access)
- Client management: create and update client records (where enabled on your tenant)
- Calendar: query and create due dates and filing deadlines
- Documents: retrieve documents stored in the ONESOURCE document store

### HighQ Collaborate

- iSheet queries: read data from any iSheet in your configured HighQ instance
- iSheet updates: write data back to HighQ iSheets (with confirmation)
- Client onboarding: query onboarding pipeline status and KYC flags
- Deadline tracking: query and update HighQ deadline records

### Reference Sources

- **Companies House:** UK company lookup and officer information via the Companies House API
- **HMRC Manuals:** search and full section retrieval across CTM, BIM, CA, INTM, CFM, and CG
- **UK Legislation:** full text retrieval from legislation.gov.uk, covering CTA 2009, CTA 2010, TCGA 1992, TIOPA 2010, and additional acts

### Platform Capabilities

- **Multi-tenant:** configure and switch between multiple ONESOURCE and HighQ environments within a single Josh installation
- **Permission-aware:** Josh handles gracefully any situation where your credentials do not carry access to a particular system, product, or dataset — it reports the limitation clearly rather than failing silently
- **Auditability:** confidence flags (✅ ⚠️ ❌) and source links are included on every figure returned, with a "show workings" capability for calculated values
- **Morning briefing:** an automated daily sweep of deadlines, KYC status, onboarding pipeline, and flagged items across all connected systems
- **File upload:** Excel (.xlsx) and CSV upload with automatic data extraction and ONESOURCE import

---

## Known Limitations in Version 1.0

The following limitations are present in the initial release and are being addressed in v1.1:

| Limitation | Detail |
|---|---|
| Open Arena token expiry | Tokens issued by the TR AI Platform expire after 24 hours. You must refresh your token manually each day. A bookmarklet is provided to streamline this — see the Installation Guide. |
| HighQ bearer token expiry | HighQ bearer tokens expire according to your app configuration, typically every 28 days. Josh will notify you when a token has expired and prompt you to re-authenticate. |
| File upload formats | Only Excel (.xlsx) and CSV are supported in v1.0. PDF, Word (.docx), and iXBRL upload are planned for v1.1. |
| SharePoint and Teams | Integration with SharePoint document libraries and Teams channels is not available in v1.0. |
| EUR-Lex | EU legislation (EUR-Lex) is not available in v1.0. UK legislation only. |

---

## Coming in Version 1.1

The following capabilities are in development and are planned for the v1.1 release:

- **PDF, Word, and iXBRL extraction:** upload source documents in these formats and Josh will extract the relevant data for ONESOURCE import
- **SharePoint integration:** query and retrieve documents from SharePoint document libraries without leaving Josh
- **Teams channel integration:** surface Josh briefings and alerts into nominated Teams channels
- **EUR-Lex and OECD Model Rules:** extend the legislation reference capability to EU law and the OECD Pillar Two model rules
- **OTP full surface:** complete rate reconciliation and deferred tax schedule queries for ONESOURCE Tax Provision
- **Governance tools:** environment-level governance and configuration reporting for ACME-structured ONESOURCE deployments
- **Document audit trail:** integrity verification and audit trail for documents retrieved or submitted via Josh

---

*Agent Josh is an internal Thomson Reuters tool developed by Solutions Engineering. For questions or feedback, contact Josh Allen.*
