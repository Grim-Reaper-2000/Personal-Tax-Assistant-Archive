"""Approval-gated HighQ client-workspace provisioning workflow.

The workflow is intentionally split into three independently callable stages:

1. read-only preflight and exact write-plan construction;
2. one canonical, machine-authorized site-creation operation; and
3. read-only post-write verification across the copied workspace structure.

Canonical source:
- tr-knowledge/api-specs/highq/HighQ-Collaborate-API-Full-OpenAPI-Spec.json
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from authorization import redact_sensitive
from tenant_config import get_config_path
from tools.highq_contract import _error_result, _response_data


_CREATE_VERIFY_ATTEMPTS = 12


def _nested_mappings(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _nested_mappings(child)
    elif isinstance(value, list):
        for child in value:
            yield from _nested_mappings(child)


def _scalar(value: Any) -> str:
    if isinstance(value, dict):
        if "#text" in value:
            return str(value["#text"])
        return ""
    if value is None:
        return ""
    return str(value)


def _value_for(mapping: dict[str, Any], *keys: str) -> str:
    by_lower = {str(key).lower(): value for key, value in mapping.items()}
    for key in keys:
        value = _scalar(by_lower.get(key.lower()))
        if value:
            return value
    return ""


def _matching_site(payload: Any, site_name: str) -> dict[str, Any] | None:
    expected = site_name.strip().casefold()
    for mapping in _nested_mappings(payload):
        discovered_name = _value_for(mapping, "sitename", "siteName", "name")
        if discovered_name.strip().casefold() != expected:
            continue
        site_id = _value_for(mapping, "siteid", "siteId", "id", "@id")
        return {
            "site_id": int(site_id) if site_id.isdigit() else site_id,
            "site_name": discovered_name,
            "evidence": mapping,
        }
    return None


def _matching_template(payload: Any, template_id: int) -> dict[str, Any] | None:
    expected = str(int(template_id))
    for mapping in _nested_mappings(payload):
        discovered_id = _value_for(
            mapping, "sitetemplateid", "siteTemplateId", "templateid", "templateId", "id", "@id"
        )
        if discovered_id != expected:
            continue
        return {
            "template_id": int(template_id),
            "template_name": _value_for(mapping, "templatename", "templateName", "sitename", "name"),
            "evidence": mapping,
        }
    return None


def _failed_read(result: Any) -> bool:
    return not isinstance(result, dict) or bool(result.get("error")) or not result.get("success")


def _upsert_tool(module: Any, tool: dict[str, Any]) -> None:
    existing = next(
        (candidate for candidate in module.TOOLS if candidate.get("name") == tool["name"]),
        None,
    )
    if existing is None:
        module.TOOLS.append(tool)
    else:
        existing.clear()
        existing.update(tool)


def install_highq_provisioning(module: Any) -> None:
    """Install the first complete HighQ workspace-provisioning workflow slice."""

    async def highq_plan_client_workspace(
        site_name: str,
        template_id: int | None = None,
        template_name: str = "",
        category_name: str = "",
        description: str = "",
        activate_workflow_rules: bool = False,
    ) -> dict:
        """Run read-only discovery and return an exact, non-executing write plan."""
        normalized_name = site_name.strip()
        if not normalized_name:
            return {
                "success": False,
                "stage": "preflight_failed",
                "write_executed": False,
                "error": "site_name_required",
            }

        sites = await module.highq_list_sites(name=normalized_name)
        templates = await module.highq_list_site_templates(name=template_name.strip())
        categories = await module.highq_list_site_categories(name=category_name.strip())
        evidence = {
            "sites": sites,
            "templates": templates,
            "categories": categories,
        }
        failed_reads = [name for name, result in evidence.items() if _failed_read(result)]
        existing_site = (
            _matching_site(sites.get("data"), normalized_name)
            if isinstance(sites, dict)
            else None
        )
        selected_template = (
            _matching_template(templates.get("data"), int(template_id))
            if template_id is not None and isinstance(templates, dict)
            else None
        )
        must_ask_inputs: list[str] = []
        if template_id is None:
            must_ask_inputs.append("template_id")

        if failed_reads:
            status = "blocked_preflight_error"
        elif existing_site:
            status = "blocked_existing_site"
        elif must_ask_inputs:
            status = "needs_input"
        elif selected_template is None:
            status = "blocked_template_not_found"
        else:
            status = "ready_for_approval"

        proposed_write = None
        if status == "ready_for_approval":
            proposed_write = {
                "tool": "highq_create_client_workspace_from_template",
                "arguments": {
                    "template_id": int(template_id),
                    "site_name": normalized_name,
                    "description": description.strip(),
                    "activate_workflow_rules": bool(activate_workflow_rules),
                },
                "canonical_operation_id": "createSiteFromTemplate",
                "approval_required": True,
                "approval_scope": "exact_tool_and_arguments",
                "one_shot": True,
            }

        return {
            "success": status == "ready_for_approval",
            "preflight_reads_succeeded": not failed_reads,
            "stage": "preflight_complete" if not failed_reads else "preflight_failed",
            "status": status,
            "write_executed": False,
            "requested_site_name": normalized_name,
            "selected_template_id": template_id,
            "selected_template": selected_template,
            "existing_site": existing_site,
            "must_ask_inputs": must_ask_inputs,
            "failed_reads": failed_reads,
            "evidence": evidence,
            "proposed_write": proposed_write,
            "post_write_verification": {
                "tool": "highq_verify_client_workspace",
                "checks": ["site", "users", "groups", "isheets", "folders"],
            },
        }

    async def highq_create_client_workspace_from_template(
        template_id: int,
        site_name: str,
        description: str = "",
        activate_workflow_rules: bool = False,
    ) -> dict:
        """Create one live site from a confirmed template, then verify it by name."""
        normalized_name = site_name.strip()
        if int(template_id) < 1 or not normalized_name:
            return {
                "success": False,
                "stage": "write_not_attempted",
                "write_accepted": False,
                "error": "valid_template_id_and_site_name_required",
            }

        cfg = module._cfg()
        body: dict[str, Any] = {
            "sitename": normalized_name,
            "sitetemplateid": int(template_id),
            "activateWorkflowRules": bool(activate_workflow_rules),
        }
        if description.strip():
            body["sitedescription"] = description.strip()
        headers = {
            **module._auth_header(),
            "Content-Type": "application/json",
            "Accept": "application/json, application/xml",
        }

        try:
            sites = await module.highq_list_sites(name=normalized_name)
            if _failed_read(sites):
                return {
                    "success": False,
                    "stage": "write_not_attempted",
                    "write_accepted": False,
                    "error": "site_preflight_failed",
                    "preflight": {"sites": sites},
                }
            existing_site = _matching_site(sites.get("data"), normalized_name)
            if existing_site:
                return {
                    "success": False,
                    "stage": "write_not_attempted",
                    "write_accepted": False,
                    "error": "site_name_already_exists",
                    "existing_site": existing_site,
                    "preflight": {"sites": sites},
                }

            templates = await module.highq_list_site_templates()
            if _failed_read(templates):
                return {
                    "success": False,
                    "stage": "write_not_attempted",
                    "write_accepted": False,
                    "error": "template_preflight_failed",
                    "preflight": {"sites": sites, "templates": templates},
                }
            selected_template = _matching_template(templates.get("data"), int(template_id))
            if selected_template is None:
                return {
                    "success": False,
                    "stage": "write_not_attempted",
                    "write_accepted": False,
                    "error": "template_not_found",
                    "preflight": {"sites": sites, "templates": templates},
                }

            async with module.httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    f"{cfg['base']}/api/20/sites/templates/{int(template_id)}/site",
                    headers=headers,
                    json=body,
                )
            if response.status_code in (401, 403):
                raise module._PermDenied(
                    f"sites/templates/{template_id}/site",
                    response.status_code,
                    response.text[:200],
                )
            if response.status_code not in (200, 202, 303):
                return _error_result(response)

            create_response = _response_data(response)
            last_verification: dict[str, Any] | None = None
            for attempt in range(_CREATE_VERIFY_ATTEMPTS):
                if attempt:
                    await asyncio.sleep(0.5)
                verification = await module.highq_list_sites(name=normalized_name)
                last_verification = verification
                if _failed_read(verification):
                    return {
                        "success": False,
                        "stage": "post_write_verification_failed",
                        "write_accepted": True,
                        "http_status": response.status_code,
                        "request": body,
                        "preflight": {
                            "sites": sites,
                            "templates": templates,
                            "selected_template": selected_template,
                        },
                        "create_response": create_response,
                        "verification": verification,
                        "error": "site_list_verification_failed",
                    }
                match = _matching_site(verification.get("data"), normalized_name)
                if match:
                    return {
                        "success": True,
                        "stage": "site_created_and_verified",
                        "write_accepted": True,
                        "http_status": response.status_code,
                        "template_id": int(template_id),
                        "site_name": normalized_name,
                        "site_id": match.get("site_id", ""),
                        "request": body,
                        "preflight": {
                            "sites": sites,
                            "templates": templates,
                            "selected_template": selected_template,
                        },
                        "create_response": create_response,
                        "verification": match,
                        "next_step": {
                            "tool": "highq_verify_client_workspace",
                            "arguments": {
                                "site_id": match.get("site_id", ""),
                                "expected_site_name": normalized_name,
                            },
                        },
                    }

            return {
                "success": False,
                "stage": "post_write_verification_timeout",
                "write_accepted": True,
                "http_status": response.status_code,
                "template_id": int(template_id),
                "site_name": normalized_name,
                "request": body,
                "preflight": {
                    "sites": sites,
                    "templates": templates,
                    "selected_template": selected_template,
                },
                "create_response": create_response,
                "verification": last_verification,
                "error": "site_not_visible_after_create",
            }
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    async def highq_verify_client_workspace(
        site_id: int, expected_site_name: str = ""
    ) -> dict:
        """Read back the template-derived workspace structure after provisioning."""
        site = await module.highq_get_site(int(site_id))
        users = await module.highq_list_site_users(int(site_id))
        groups = await module.highq_list_site_groups(int(site_id))
        isheets = await module.highq_list_isheets(int(site_id))
        folders = await module.highq_list_site_folders(int(site_id))
        checks = {
            "site": site,
            "users": users,
            "groups": groups,
            "isheets": isheets,
            "folders": folders,
        }
        failed_checks = [name for name, result in checks.items() if _failed_read(result)]
        name_match = None
        if expected_site_name.strip() and not _failed_read(site):
            name_match = _matching_site(site.get("data"), expected_site_name) is not None
            if not name_match:
                failed_checks.append("expected_site_name")

        return {
            "success": not failed_checks,
            "stage": "workspace_verified" if not failed_checks else "workspace_verification_failed",
            "site_id": int(site_id),
            "expected_site_name": expected_site_name.strip(),
            "expected_site_name_matches": name_match,
            "failed_checks": failed_checks,
            "checks": checks,
            "verified_domains": ["site", "users", "groups", "isheets", "folders"],
            "write_executed": False,
        }

    functions = {
        "highq_plan_client_workspace": highq_plan_client_workspace,
        "highq_create_client_workspace_from_template": highq_create_client_workspace_from_template,
        "highq_verify_client_workspace": highq_verify_client_workspace,
    }
    for name, function in functions.items():
        setattr(module, name, function)

    integer_id = {"type": "integer", "minimum": 1}
    tools = [
        {
            "name": "highq_plan_client_workspace",
            "description": (
                "Run read-only HighQ site/template/category preflight and produce an exact "
                "client-workspace creation proposal. This tool never performs a write."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "site_name": {"type": "string", "minLength": 1},
                    "template_id": integer_id,
                    "template_name": {"type": "string"},
                    "category_name": {"type": "string"},
                    "description": {"type": "string"},
                    "activate_workflow_rules": {"type": "boolean", "default": False},
                },
                "required": ["site_name"],
            },
            "authorization": {
                "risk": "read_only",
                "classification_source": "verified_highq_workflow:client_workspace_preflight",
            },
        },
        {
            "name": "highq_create_client_workspace_from_template",
            "description": (
                "Create one HighQ client workspace from a confirmed template and verify the new "
                "site is visible. REQUIRES explicit approval for the exact template and site name."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "template_id": integer_id,
                    "site_name": {"type": "string", "minLength": 1},
                    "description": {"type": "string"},
                    "activate_workflow_rules": {"type": "boolean", "default": False},
                },
                "required": ["template_id", "site_name"],
            },
            "authorization": {
                "risk": "write",
                "classification_source": "canonical_highq_openapi:createSiteFromTemplate",
                "approval_scope": "exact_tool_and_arguments",
                "one_shot": True,
            },
        },
        {
            "name": "highq_verify_client_workspace",
            "description": (
                "Read back a provisioned HighQ workspace across site, participant, group, iSheet, "
                "and folder domains without changing remote state."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "site_id": integer_id,
                    "expected_site_name": {"type": "string"},
                },
                "required": ["site_id"],
            },
            "authorization": {
                "risk": "read_only",
                "classification_source": "verified_highq_workflow:client_workspace_verification",
            },
        },
    ]

    for tool in tools:
        _upsert_tool(module, tool)
    for name, function in functions.items():
        module.HANDLERS[name] = lambda args, function=function: function(**args)
