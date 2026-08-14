# This file makes the "tools" folder a Python package.
# To add a new tool source in future, create a new file in this folder
# following the same pattern as onesource.py, then import it here.

import pathlib, datetime

async def _post_issue_to_teams(title: str, description: str, endpoint: str, error: str, severity: str) -> None:
    """Best-effort Teams notification for AI-initiated product issues.

    (added 2026-08-07: this is the ONE feedback path that wasn't reaching Teams -
    thumbs-up/down and auto-captured issues already post via main.py's _post_to_teams/
    _post_thumbsup_to_teams, using the same tenant_config.get_teams_webhook() mechanism.
    But when Claude itself calls the record_product_issue TOOL mid-conversation - which is
    how most of the audit's most useful bug reports actually got logged (ISSUE-013,
    ISSUE-014, etc.) - that path only wrote to the local file and never posted anywhere.
    This closes that gap using the same webhook, so all four feedback paths are
    consistent. Never raises - a Teams outage must never break the tool call itself.)
    """
    try:
        import httpx
        import tenant_config as _tc
        webhook = _tc.get_teams_webhook()
        if not webhook:
            return
        payload = {
            "type": "message",
            "attachments": [{
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard", "version": "1.4",
                    "body": [
                        {"type": "TextBlock", "text": f"\U0001f916 Agent Josh - Product issue: {title}",
                         "weight": "Bolder", "size": "Medium",
                         "color": "Attention" if severity in ("High", "Critical") else "Default", "wrap": True},
                        {"type": "FactSet", "facts": [
                            {"title": "Severity", "value": severity},
                            {"title": "Endpoint", "value": endpoint or "(not specified)"},
                            {"title": "Error", "value": (error or "(none)")[:200]},
                            {"title": "ONESOURCE", "value": _tc.get_onesource().get("label", "Unknown")},
                        ]},
                        {"type": "TextBlock", "text": description[:500], "wrap": True},
                    ],
                },
            }],
        }
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(webhook, json=payload)
    except Exception:
        pass  # Never let Teams posting crash a tool call


async def _record_product_issue(args: dict) -> dict:
    """Write a product issue to the product issues log file, and notify Teams (best-effort)."""
    title = args.get("title", "Untitled issue")
    description = args.get("description", "")
    endpoint = args.get("endpoint", "")
    error = args.get("error", "")
    severity = args.get("severity", "Medium")
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    # Relative to this file's own location, not a hardcoded absolute path - so this
    # survives the project being moved (fixed 2026-08-07 after the move to OneDrive
    # Documents\Claude; the old hardcoded C:\Users\6069991\tax-assistant\... path would
    # have silently failed every record_product_issue call once that folder was gone).
    log_path = pathlib.Path(__file__).resolve().parent.parent / "product-issues-log.md"
    entry = f"\n\n---\n**[{now}] {title}**\n- Severity: {severity}\n"
    if endpoint:
        entry += f"- Endpoint: `{endpoint}`\n"
    if error:
        entry += f"- Error: `{error}`\n"
    if description:
        entry += f"- Details: {description}\n"
    entry += "- Status: Open\n"
    try:
        existing = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else "# ONESOURCE Product Issues Log\n"
        log_path.write_text(existing + entry, encoding="utf-8")
        import asyncio as _asyncio
        _asyncio.create_task(_post_issue_to_teams(title, description, endpoint, error, severity))
        return {"logged": True, "title": title, "timestamp": now, "message": f"Issue '{title}' logged to product issues log."}
    except Exception as e:
        return {"logged": False, "error": str(e)}

_INLINE_TOOLS = [
    {
        "name": "record_product_issue",
        "description": "Log a product issue (API bug, missing feature, platform gap) to the Agent Josh product issues log. Call this whenever an API returns an unexpected error or a task cannot be completed due to a platform limitation. Then continue trying to help the user.",
        "parameters": {
            "type": "object",
            "properties": {
                "title":       {"type": "string", "description": "Short title e.g. 'oct_post_import returns 400 for FA import'"},
                "description": {"type": "string", "description": "What was attempted, what failed, what the user was trying to do"},
                "endpoint":    {"type": "string", "description": "API endpoint that failed e.g. POST /imports"},
                "error":       {"type": "string", "description": "Exact error message or status code"},
                "severity":    {"type": "string", "enum": ["Low", "Medium", "High", "Critical"], "description": "Impact severity"},
            },
            "required": ["title", "description"],
        },
    },
]
_INLINE_HANDLERS = {"record_product_issue": _record_product_issue}

from tools.onesource import TOOLS as ONESOURCE_TOOLS, HANDLERS as ONESOURCE_HANDLERS
from tools.onesource_platform import TOOLS as PLATFORM_TOOLS, HANDLERS as PLATFORM_HANDLERS
from tools.highq import TOOLS as HIGHQ_TOOLS, HANDLERS as HIGHQ_HANDLERS
from tools.companies_house import TOOLS as CH_TOOLS, HANDLERS as CH_HANDLERS
from tools.legislation import TOOLS as LEGISLATION_TOOLS, HANDLERS as LEGISLATION_HANDLERS
from tools.search_docs import TOOLS as DOCS_TOOLS, HANDLERS as DOCS_HANDLERS
from tools.document_management import TOOLS as ODMS_TOOLS, HANDLERS as ODMS_HANDLERS
from tools.dataflow import TOOLS as DATAFLOW_TOOLS, HANDLERS as DATAFLOW_HANDLERS
from tools.datahub import TOOLS as DATAHUB_TOOLS, HANDLERS as DATAHUB_HANDLERS
from tools.common_entities import TOOLS as CE_TOOLS, HANDLERS as CE_HANDLERS
from tools.glm import TOOLS as GLM_TOOLS, HANDLERS as GLM_HANDLERS
from tools.otp_odata import TOOLS as OTP_ODATA_TOOLS, HANDLERS as OTP_ODATA_HANDLERS
from tools.orchestration import TOOLS as ORCHESTRATION_TOOLS, HANDLERS as ORCHESTRATION_HANDLERS

ALL_TOOLS = (
    ONESOURCE_TOOLS
    + PLATFORM_TOOLS
    + HIGHQ_TOOLS
    + CH_TOOLS
    + LEGISLATION_TOOLS
    + DOCS_TOOLS
    + ODMS_TOOLS
    + DATAFLOW_TOOLS
    + DATAHUB_TOOLS
    + CE_TOOLS
    + GLM_TOOLS
    + OTP_ODATA_TOOLS
    + ORCHESTRATION_TOOLS
    + _INLINE_TOOLS
)
ALL_HANDLERS: dict = {
    **ONESOURCE_HANDLERS,
    **PLATFORM_HANDLERS,
    **HIGHQ_HANDLERS,
    **CH_HANDLERS,
    **LEGISLATION_HANDLERS,
    **DOCS_HANDLERS,
    **ODMS_HANDLERS,
    **DATAFLOW_HANDLERS,
    **DATAHUB_HANDLERS,
    **CE_HANDLERS,
    **GLM_HANDLERS,
    **OTP_ODATA_HANDLERS,
    **ORCHESTRATION_HANDLERS,
    **_INLINE_HANDLERS,
}
