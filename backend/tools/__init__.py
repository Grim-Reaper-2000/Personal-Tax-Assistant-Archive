# This file makes the "tools" folder a Python package.
# To add a new tool source in future, create a new file in this folder
# following the same pattern as onesource.py, then import it here.

import pathlib, datetime

async def _post_issue_to_teams(title: str, description: str, endpoint: str, error: str, severity: str) -> None:
    """Best-effort Teams notification for AI-initiated product issues."""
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
        pass


async def _record_product_issue(args: dict) -> dict:
    """Write a product issue to the product issues log file, and notify Teams (best-effort)."""
    title = args.get("title", "Untitled issue")
    description = args.get("description", "")
    endpoint = args.get("endpoint", "")
    error = args.get("error", "")
    severity = args.get("severity", "Medium")
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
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

_INLINE_TOOLS = [{
    "name": "record_product_issue",
    "description": "Log a product issue (API bug, missing feature, platform gap) to the Agent Josh product issues log. Call this whenever an API returns an unexpected error or a task cannot be completed due to a platform limitation. Then continue trying to help the user.",
    "parameters": {"type":"object","properties":{"title":{"type":"string"},"description":{"type":"string"},"endpoint":{"type":"string"},"error":{"type":"string"},"severity":{"type":"string","enum":["Low","Medium","High","Critical"]}},"required":["title","description"]},
    "authorization": {
        "risk": "externally_consequential",
        "classification_source": "explicit_local_log_and_teams_notification",
    },
}]
_INLINE_HANDLERS = {"record_product_issue": _record_product_issue}

# Import product modules first, then install the source-backed shared OAuth and
# product-contract corrections before exposing their tool catalogues.
import tools.onesource as _onesource_module
import tools.onesource_platform as _platform_module
import tools.dataflow as _dataflow_module
import tools.datahub as _datahub_module
import tools.glm as _glm_module
import tools.otp_odata as _otp_odata_module
import tools.orchestration as _orchestration_module
import tools.common_entities as _common_entities_module
from tools.onesource_oauth_contract import (
    install_oct_scope_contract,
    install_shared_client_manager_contract,
)
from tools.calendar_contract import install_calendar_contract
from tools.glm_contract import install_glm_contract
from tools.common_accounts_contract import install_common_accounts_contract
from tools.client_mapping_contract import install_client_mapping_contract
from tools.oct_dataset_contract import install_oct_dataset_contract
from tools.oct_import_contract import install_oct_import_contract
from tools.oct_reports_exports_contract import install_oct_reports_exports_contract
from tools.oct_master_data_contract import install_oct_master_data_contract
from tools.oct_tax_mapping_contract import install_oct_tax_mapping_contract
from tools.oct_coa_contract import install_oct_coa_contract
from tools.dataflow_contract import install_dataflow_contract
from tools.dataflow_business_intent_contract import install_dataflow_business_intent_contract
from tools.datahub_contract import install_datahub_contract
from tools.datahub_ingest_contract import install_datahub_ingest_contract
from tools.datahub_ingest_discovery_contract import install_datahub_ingest_discovery_contract
from tools.datahub_blueprint_contract import install_datahub_blueprint_contract
from tools.datahub_job_contract import install_datahub_job_contract
from tools.datahub_template_contract import install_datahub_template_contract
from tools.datahub_collection_contract import install_datahub_collection_contract
from tools.datahub_collection_metadata_contract import install_datahub_collection_metadata_contract
from tools.datahub_topic_contract import install_datahub_topic_contract
from tools.datahub_query_comparisons_contract import install_datahub_query_comparisons_contract
from tools.datahub_query_comparison_writes_contract import install_datahub_query_comparison_writes_contract
from tools.orchestration_contract import install_orchestration_contract
from tools.common_entities_contract import install_common_entities_contract
from tools.common_entities_capability_contract import install_common_entities_capability_contract
from tools.osr_business_intent_contract import install_osr_business_intent_contract
from tools.otp_business_intent_contract import install_otp_business_intent_contract

install_oct_scope_contract(_onesource_module)
install_oct_dataset_contract(_onesource_module)
install_oct_import_contract(_onesource_module)
install_oct_reports_exports_contract(_onesource_module)
install_oct_master_data_contract(_onesource_module)
install_oct_tax_mapping_contract(_onesource_module)
install_oct_coa_contract(_onesource_module)
install_osr_business_intent_contract(_onesource_module)
install_shared_client_manager_contract(
    dataflow_module=_dataflow_module,
    datahub_module=_datahub_module,
    platform_module=_platform_module,
    glm_module=_glm_module,
)
install_dataflow_contract(_dataflow_module)
install_dataflow_business_intent_contract(_dataflow_module)
install_datahub_contract(_datahub_module)
install_datahub_ingest_contract(_datahub_module)
install_datahub_ingest_discovery_contract(_datahub_module)
install_datahub_blueprint_contract(_datahub_module)
install_datahub_job_contract(_datahub_module)
install_datahub_template_contract(_datahub_module)
install_datahub_collection_contract(_datahub_module)
install_datahub_collection_metadata_contract(_datahub_module)
install_datahub_topic_contract(_datahub_module)
install_datahub_query_comparisons_contract(_datahub_module)
install_datahub_query_comparison_writes_contract(_datahub_module)
install_calendar_contract(_platform_module)
install_glm_contract(_glm_module)
install_common_accounts_contract(_platform_module)
install_client_mapping_contract(_platform_module)
install_orchestration_contract(_orchestration_module)
install_common_entities_contract(_common_entities_module)
install_common_entities_capability_contract(_common_entities_module)
install_otp_business_intent_contract(_platform_module, _otp_odata_module)

ONESOURCE_TOOLS = _onesource_module.TOOLS
ONESOURCE_HANDLERS = _onesource_module.HANDLERS
PLATFORM_TOOLS = _platform_module.TOOLS
PLATFORM_HANDLERS = _platform_module.HANDLERS
DATAFLOW_TOOLS = _dataflow_module.TOOLS
DATAFLOW_HANDLERS = _dataflow_module.HANDLERS
DATAHUB_TOOLS = _datahub_module.TOOLS
DATAHUB_HANDLERS = _datahub_module.HANDLERS
GLM_TOOLS = _glm_module.TOOLS
GLM_HANDLERS = _glm_module.HANDLERS
ORCHESTRATION_TOOLS = _orchestration_module.TOOLS
ORCHESTRATION_HANDLERS = _orchestration_module.HANDLERS

from tools.oit import TOOLS as OIT_TOOLS, HANDLERS as OIT_HANDLERS
from tools.highq import TOOLS as HIGHQ_TOOLS, HANDLERS as HIGHQ_HANDLERS
from tools.companies_house import TOOLS as CH_TOOLS, HANDLERS as CH_HANDLERS
from tools.legislation import TOOLS as LEGISLATION_TOOLS, HANDLERS as LEGISLATION_HANDLERS
from tools.search_docs import TOOLS as DOCS_TOOLS, HANDLERS as DOCS_HANDLERS
CE_TOOLS = _common_entities_module.TOOLS
CE_HANDLERS = _common_entities_module.HANDLERS
OTP_ODATA_TOOLS = _otp_odata_module.TOOLS
OTP_ODATA_HANDLERS = _otp_odata_module.HANDLERS
from tools.context import TOOLS as CONTEXT_TOOLS, HANDLERS as CONTEXT_HANDLERS
from authorization import annotate_tool_authorization


def _dedupe_tools(tools: list[dict]) -> list[dict]:
    """Return one schema per tool name, with the last definition winning.

    Handler dictionaries already have normal Python last-write-wins semantics. Applying
    the same rule to schemas prevents duplicate tool declarations being sent to the model
    while preserving the newer/later definition from legacy modules that contain aliases
    or an extended replacement schema.
    """
    by_name: dict[str, dict] = {}
    order: list[str] = []
    for tool in tools:
        name = tool.get("name", "")
        if not name:
            continue
        if name not in by_name:
            order.append(name)
        by_name[name] = tool
    return [by_name[name] for name in order]


_RAW_TOOLS = (
    ONESOURCE_TOOLS + PLATFORM_TOOLS + OIT_TOOLS + HIGHQ_TOOLS + CH_TOOLS + LEGISLATION_TOOLS + DOCS_TOOLS
    + DATAFLOW_TOOLS + DATAHUB_TOOLS + CE_TOOLS + GLM_TOOLS + OTP_ODATA_TOOLS + ORCHESTRATION_TOOLS
    + CONTEXT_TOOLS + _INLINE_TOOLS
)
ALL_TOOLS = annotate_tool_authorization(_dedupe_tools(_RAW_TOOLS))
ALL_HANDLERS: dict = {
    **ONESOURCE_HANDLERS, **PLATFORM_HANDLERS, **OIT_HANDLERS, **HIGHQ_HANDLERS, **CH_HANDLERS,
    **LEGISLATION_HANDLERS, **DOCS_HANDLERS, **DATAFLOW_HANDLERS, **DATAHUB_HANDLERS,
    **CE_HANDLERS, **GLM_HANDLERS, **OTP_ODATA_HANDLERS, **ORCHESTRATION_HANDLERS, **CONTEXT_HANDLERS,
    **_INLINE_HANDLERS,
}
