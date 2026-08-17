"""Canonical HighQ workspace discovery and progressive-operation contracts.

Source:
- tr-knowledge/api-specs/highq/HighQ-Collaborate-API-Full-OpenAPI-Spec.json

The discovery tools intentionally form a read-only preflight slice.  They expose
the state needed to plan workspace provisioning without performing any site,
membership, permission, iSheet, or document writes.
"""

from __future__ import annotations

import asyncio
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote


_TERMINAL_PROGRESS_STATUSES = {"DONE", "FAIL", "FAILED"}
_SUCCESS_ITEM_STATUSES = {"SUCCESS", "DONE"}


def _clean_params(**values: Any) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None and value != ""}


def _xml_to_data(element: ET.Element) -> Any:
    """Convert HighQ XML to JSON-safe data without discarding attributes."""
    children = list(element)
    attributes = {f"@{key}": value for key, value in element.attrib.items()}
    text = (element.text or "").strip()
    if not children:
        if attributes:
            if text:
                attributes["#text"] = text
            return attributes
        return text

    result: dict[str, Any] = dict(attributes)
    for child in children:
        value = _xml_to_data(child)
        if child.tag in result:
            if not isinstance(result[child.tag], list):
                result[child.tag] = [result[child.tag]]
            result[child.tag].append(value)
        else:
            result[child.tag] = value
    if text:
        result["#text"] = text
    return result


def _response_data(response: Any) -> Any:
    try:
        return response.json()
    except Exception:
        pass
    try:
        root = ET.fromstring(response.text)
    except (ET.ParseError, TypeError):
        return response.text[:4000]
    return {root.tag: _xml_to_data(root)}


def _error_result(response: Any) -> dict[str, Any]:
    return {
        "error": "highq_http_error",
        "http_status": response.status_code,
        "detail": _response_data(response),
    }


async def _highq_get(module: Any, version: int, path: str, params: dict | None = None) -> dict:
    cfg = module._cfg()
    url = f"{cfg['base']}/api/{version}/{path.lstrip('/')}"
    try:
        async with module.httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                url,
                params=params or {},
                headers={**module._auth_header(), "Accept": "application/json, application/xml"},
            )
        if response.status_code in (401, 403):
            raise module._PermDenied(path, response.status_code, response.text[:200])
        if not response.is_success:
            return _error_result(response)
        return {
            "success": True,
            "http_status": response.status_code,
            "data": _response_data(response),
        }
    except module._PermDenied as exc:
        return exc.payload
    except Exception as exc:
        return {"error": str(exc)}


def _progress_payload(response: Any) -> dict[str, Any]:
    try:
        payload = response.json()
    except Exception:
        payload = None
    if isinstance(payload, dict):
        key = payload.get("progressivekey") or payload.get("progresskey") or ""
        status = payload.get("progressivekeystatus") or payload.get("progresskeystatus") or ""
        if isinstance(payload.get("items"), dict):
            raw_items = payload["items"].get("item", [])
        elif isinstance(payload.get("items"), list):
            raw_items = payload["items"]
        else:
            raw_items = []
        if isinstance(raw_items, dict):
            raw_items = [raw_items]
        return {
            "progressive_key": str(key),
            "status": str(status).upper(),
            "items": list(raw_items),
            "message": payload.get("message", ""),
        }

    try:
        root = ET.fromstring(response.text)
    except (ET.ParseError, TypeError):
        return {"progressive_key": "", "status": "", "items": [], "message": ""}

    items = []
    for item in root.findall("./items/item"):
        items.append(
            {
                "itemid": item.findtext("itemid", "") or item.findtext("id", ""),
                "status": item.findtext("status", ""),
                "statuscode": item.findtext("statuscode", ""),
                "message": item.findtext("message", ""),
            }
        )
    return {
        "progressive_key": root.findtext("progressivekey", "") or root.findtext("progresskey", ""),
        "status": (
            root.findtext("progressivekeystatus", "")
            or root.findtext("progresskeystatus", "")
        ).upper(),
        "items": items,
        "message": root.findtext("message", ""),
    }


def _progress_result(
    *, isheet_id: int, http_status: int, payload: dict[str, Any], timed_out: bool = False
) -> dict[str, Any]:
    items = payload.get("items", [])
    item_statuses = {str(item.get("status", "")).upper() for item in items}
    terminal_status = str(payload.get("status", "")).upper()
    failed = terminal_status in {"FAIL", "FAILED"} or bool(
        item_statuses - _SUCCESS_ITEM_STATUSES
    )
    success = not timed_out and not failed and (
        terminal_status == "DONE" or bool(items)
    )
    new_item_ids = [
        str(item.get("itemid") or item.get("id"))
        for item in items
        if item.get("itemid") or item.get("id")
    ]
    result = {
        "success": success,
        "isheet_id": isheet_id,
        "progressive_key": payload.get("progressive_key", ""),
        "progressive_status": terminal_status or ("INPROGRESS" if timed_out else "UNKNOWN"),
        "new_item_id": new_item_ids[0] if new_item_ids else "",
        "new_item_ids": new_item_ids,
        "item_results": items,
        "http_status": http_status,
    }
    if timed_out:
        result["error"] = "progressive_key_timeout"
    elif not success:
        result["error"] = payload.get("message") or "isheet_item_create_failed"
    return result


def install_highq_contract(module: Any) -> None:
    """Install canonical read-side HighQ tools and correct row-create polling."""

    async def highq_list_sites(
        name: str = "",
        status: str = "",
        filter_by: str = "all",
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        return await _highq_get(
            module,
            1,
            "sites",
            _clean_params(
                name=name,
                status=status,
                filterby=filter_by,
                offset=max(0, int(offset)),
                limit=max(1, int(limit)),
            ),
        )

    async def highq_get_site(site_id: int, summary: bool = False) -> dict:
        return await _highq_get(
            module, 1, f"sites/{int(site_id)}", {"summary": str(bool(summary)).lower()}
        )

    async def highq_list_site_templates(
        name: str = "", category_id: str = "", status: str = "", filter_by: str = "all"
    ) -> dict:
        return await _highq_get(
            module,
            1,
            "sitetemplates",
            _clean_params(name=name, categoryid=category_id, status=status, filterby=filter_by),
        )

    async def highq_list_site_categories(name: str = "", category_ids: str = "") -> dict:
        return await _highq_get(
            module,
            1,
            "sitecategories",
            _clean_params(categoryName=name, categoriesids=category_ids),
        )

    async def highq_list_site_users(
        site_id: int,
        query: str = "",
        group_id: str = "",
        offset: int = 0,
        limit: int = 100,
    ) -> dict:
        return await _highq_get(
            module,
            3,
            f"sites/{int(site_id)}/users",
            _clean_params(
                q=query,
                groupid=group_id,
                offset=max(0, int(offset)),
                limit=max(1, int(limit)),
            ),
        )

    async def highq_list_site_groups(
        site_id: int, query: str = "", group_type: str = "", order_by: str = "asc"
    ) -> dict:
        return await _highq_get(
            module,
            3,
            f"sites/{int(site_id)}/groups",
            _clean_params(q=query, type=group_type, orderby=order_by),
        )

    async def highq_get_site_user_roles(site_id: int, user_id_or_email: str) -> dict:
        user_ref = quote(str(user_id_or_email).strip(), safe="@._+-")
        return await _highq_get(module, 17, f"sites/{int(site_id)}/users/{user_ref}/roles")

    async def highq_get_group_module_permissions(site_id: int, group_id: int) -> dict:
        return await _highq_get(
            module, 3, f"sites/{int(site_id)}/groups/{int(group_id)}/modulepermissions"
        )

    async def highq_get_user_module_permissions(
        site_id: int, user_id: int, modules: str = ""
    ) -> dict:
        return await _highq_get(
            module,
            3,
            f"sites/{int(site_id)}/users/{int(user_id)}/modulepermissions",
            _clean_params(modules=modules),
        )

    async def highq_list_isheets(
        site_id: int, isheet_type: str = "", include_deleted: bool = False
    ) -> dict:
        return await _highq_get(
            module,
            3,
            "isheets/admin",
            _clean_params(
                siteid=int(site_id), type=isheet_type, onlyDeletedIsheet=bool(include_deleted)
            ),
        )

    async def highq_list_isheet_columns(
        isheet_id: int, view_id: str = "", include_deleted: bool = False
    ) -> dict:
        return await _highq_get(
            module,
            3,
            f"isheets/admin/{int(isheet_id)}/columns",
            _clean_params(sheetviewid=view_id, onlyForDeletedIsheet=bool(include_deleted)),
        )

    async def highq_get_isheet_permissions(isheet_id: int) -> dict:
        return await _highq_get(module, 3, f"isheets/admin/{int(isheet_id)}/permissions")

    async def highq_list_site_folders(site_id: int, parent_folder_id: str = "") -> dict:
        return await _highq_get(
            module,
            3,
            f"sites/{int(site_id)}/folders",
            _clean_params(folderid=parent_folder_id),
        )

    async def highq_list_folder_items(
        folder_id: int, offset: int = 0, limit: int = 100, order_by: str = "name"
    ) -> dict:
        return await _highq_get(
            module,
            1,
            f"folders/{int(folder_id)}/items",
            {
                "offset": max(0, int(offset)),
                "limit": max(1, int(limit)),
                "ordertype": order_by,
            },
        )

    async def highq_get_folder_permissions(folder_id: int) -> dict:
        return await _highq_get(module, 3, f"folders/{int(folder_id)}/permissions")

    async def highq_get_document_info(file_id: str) -> dict:
        file_ref = quote(str(file_id).strip(), safe="")
        if not file_ref:
            return {"error": "file_id_required"}
        return await _highq_get(module, 1, f"files/{file_ref}")

    async def hq_add_isheet_row(isheet_id: int, fields: dict) -> dict:
        """Create an iSheet row and wait for its progressive-key result."""
        try:
            cfg = module._cfg()
            columns = "".join(
                f'<column attributecolumnid="{column_id}"><rawdata><value>'
                f"{module._xml_escape(str(value))}</value></rawdata></column>"
                for column_id, value in fields.items()
            )
            body = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                f"<isheet><data><item>{columns}</item></data></isheet>"
            )
            headers = {
                **module._auth_header(),
                "Content-Type": "application/xml",
                "Accept": "application/xml",
            }
            async with module.httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    f"{cfg['base']}/api/3/isheet/{int(isheet_id)}/items",
                    headers=headers,
                    content=body.encode("utf-8"),
                )
                if response.status_code in (401, 403):
                    raise module._PermDenied(
                        f"isheet/{isheet_id}/items",
                        response.status_code,
                        response.text[:200],
                    )
                if not response.is_success:
                    return _error_result(response)

                payload = _progress_payload(response)
                progressive_key = payload.get("progressive_key", "")
                if not progressive_key:
                    return {
                        "success": False,
                        "isheet_id": isheet_id,
                        "http_status": response.status_code,
                        "error": "missing_progressive_key",
                        "detail": _response_data(response),
                    }

                for attempt in range(30):
                    status = str(payload.get("status", "")).upper()
                    if status in _TERMINAL_PROGRESS_STATUSES or payload.get("items"):
                        return _progress_result(
                            isheet_id=isheet_id,
                            http_status=response.status_code,
                            payload=payload,
                        )
                    if attempt:
                        await asyncio.sleep(0.5)
                    progress = await client.post(
                        f"{cfg['base']}/api/3/progressivekeystatus/{quote(progressive_key, safe='')}",
                        headers=headers,
                    )
                    if progress.status_code in (401, 403):
                        raise module._PermDenied(
                            f"progressivekeystatus/{progressive_key}",
                            progress.status_code,
                            progress.text[:200],
                        )
                    if not progress.is_success:
                        return _error_result(progress)
                    payload = _progress_payload(progress)
                    payload["progressive_key"] = progressive_key
                    status = str(payload.get("status", "")).upper()
                    if status in _TERMINAL_PROGRESS_STATUSES or payload.get("items"):
                        return _progress_result(
                            isheet_id=isheet_id,
                            http_status=response.status_code,
                            payload=payload,
                        )

                return _progress_result(
                    isheet_id=isheet_id,
                    http_status=response.status_code,
                    payload=payload,
                    timed_out=True,
                )
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"error": str(exc)}

    functions = {
        "highq_list_sites": highq_list_sites,
        "highq_get_site": highq_get_site,
        "highq_list_site_templates": highq_list_site_templates,
        "highq_list_site_categories": highq_list_site_categories,
        "highq_list_site_users": highq_list_site_users,
        "highq_list_site_groups": highq_list_site_groups,
        "highq_get_site_user_roles": highq_get_site_user_roles,
        "highq_get_group_module_permissions": highq_get_group_module_permissions,
        "highq_get_user_module_permissions": highq_get_user_module_permissions,
        "highq_list_isheets": highq_list_isheets,
        "highq_list_isheet_columns": highq_list_isheet_columns,
        "highq_get_isheet_permissions": highq_get_isheet_permissions,
        "highq_list_site_folders": highq_list_site_folders,
        "highq_list_folder_items": highq_list_folder_items,
        "highq_get_folder_permissions": highq_get_folder_permissions,
        "highq_get_document_info": highq_get_document_info,
        "hq_add_isheet_row": hq_add_isheet_row,
    }
    for name, function in functions.items():
        setattr(module, name, function)

    read_auth = lambda operation_id: {
        "risk": "read_only",
        "classification_source": f"canonical_highq_openapi:{operation_id}",
    }
    integer_id = {"type": "integer", "minimum": 1}
    offset = {"type": "integer", "minimum": 0, "default": 0}
    limit = {"type": "integer", "minimum": 1, "default": 100}
    tools = [
        {
            "name": "highq_list_sites",
            "description": "List HighQ sites for workspace discovery using canonical name, status and offset/limit filters.",
            "input_schema": {"type": "object", "properties": {"name": {"type": "string"}, "status": {"type": "string"}, "filter_by": {"type": "string", "enum": ["recent", "favourite", "category", "all"], "default": "all"}, "offset": offset, "limit": limit}, "required": []},
            "authorization": read_auth("getSites"),
        },
        {
            "name": "highq_get_site",
            "description": "Get canonical HighQ site configuration and root-folder metadata after site discovery.",
            "input_schema": {"type": "object", "properties": {"site_id": integer_id, "summary": {"type": "boolean", "default": False}}, "required": ["site_id"]},
            "authorization": read_auth("getSite"),
        },
        {
            "name": "highq_list_site_templates",
            "description": "List HighQ site templates available for future workspace provisioning; this tool does not create a site.",
            "input_schema": {"type": "object", "properties": {"name": {"type": "string"}, "category_id": {"type": "string"}, "status": {"type": "string"}, "filter_by": {"type": "string", "enum": ["recent", "favourite", "category", "all"], "default": "all"}}, "required": []},
            "authorization": read_auth("getSiteTemplates"),
        },
        {
            "name": "highq_list_site_categories",
            "description": "List HighQ site categories used to classify or filter workspaces and templates.",
            "input_schema": {"type": "object", "properties": {"name": {"type": "string"}, "category_ids": {"type": "string"}}, "required": []},
            "authorization": read_auth("getSitesCategory"),
        },
        {
            "name": "highq_list_site_users",
            "description": "List participants on a discovered HighQ site with canonical search and paging controls.",
            "input_schema": {"type": "object", "properties": {"site_id": integer_id, "query": {"type": "string"}, "group_id": {"type": "string"}, "offset": offset, "limit": limit}, "required": ["site_id"]},
            "authorization": read_auth("getAllSiteUsers"),
        },
        {
            "name": "highq_list_site_groups",
            "description": "List groups on a discovered HighQ site for membership and permission preflight.",
            "input_schema": {"type": "object", "properties": {"site_id": integer_id, "query": {"type": "string"}, "group_type": {"type": "string", "enum": ["", "org", "synced", "system", "site", "allsystem", "admin", "basic_user"]}, "order_by": {"type": "string", "enum": ["asc", "desc"], "default": "asc"}}, "required": ["site_id"]},
            "authorization": read_auth("getAllSiteGroups"),
        },
        {
            "name": "highq_get_site_user_roles",
            "description": "Get a discovered user's roles on a HighQ site. API version 17 is used because that is the documented minimum.",
            "input_schema": {"type": "object", "properties": {"site_id": integer_id, "user_id_or_email": {"type": "string", "minLength": 1}}, "required": ["site_id", "user_id_or_email"]},
            "authorization": read_auth("getSiteUserRoles"),
        },
        {
            "name": "highq_get_group_module_permissions",
            "description": "Read module permissions for a discovered HighQ site group; enforced-group access rules still apply.",
            "input_schema": {"type": "object", "properties": {"site_id": integer_id, "group_id": integer_id}, "required": ["site_id", "group_id"]},
            "authorization": read_auth("getModulePermissions"),
        },
        {
            "name": "highq_get_user_module_permissions",
            "description": "Read module permissions for a discovered HighQ site participant.",
            "input_schema": {"type": "object", "properties": {"site_id": integer_id, "user_id": integer_id, "modules": {"type": "string"}}, "required": ["site_id", "user_id"]},
            "authorization": read_auth("getModulePermissionForUser"),
        },
        {
            "name": "highq_list_isheets",
            "description": "List iSheets and administrative metadata for a discovered site. Requires HighQ site/content-admin access.",
            "input_schema": {"type": "object", "properties": {"site_id": integer_id, "isheet_type": {"type": "string"}, "include_deleted": {"type": "boolean", "default": False}}, "required": ["site_id"]},
            "authorization": read_auth("getISheets_1"),
        },
        {
            "name": "highq_list_isheet_columns",
            "description": "List the canonical column schema for a discovered HighQ iSheet.",
            "input_schema": {"type": "object", "properties": {"isheet_id": integer_id, "view_id": {"type": "string"}, "include_deleted": {"type": "boolean", "default": False}}, "required": ["isheet_id"]},
            "authorization": read_auth("getIsheetColumns"),
        },
        {
            "name": "highq_get_isheet_permissions",
            "description": "Read configured permissions for a discovered HighQ iSheet.",
            "input_schema": {"type": "object", "properties": {"isheet_id": integer_id}, "required": ["isheet_id"]},
            "authorization": read_auth("getIsheetPermissions"),
        },
        {
            "name": "highq_list_site_folders",
            "description": "List the HighQ folder hierarchy for a discovered site, optionally below a parent folder.",
            "input_schema": {"type": "object", "properties": {"site_id": integer_id, "parent_folder_id": {"type": "string"}}, "required": ["site_id"]},
            "authorization": read_auth("getFolders"),
        },
        {
            "name": "highq_list_folder_items",
            "description": "List files and child folders within a discovered HighQ folder using canonical paging.",
            "input_schema": {"type": "object", "properties": {"folder_id": integer_id, "offset": offset, "limit": limit, "order_by": {"type": "string", "default": "name"}}, "required": ["folder_id"]},
            "authorization": read_auth("getFolderList"),
        },
        {
            "name": "highq_get_folder_permissions",
            "description": "Read group and user permissions for a discovered HighQ folder.",
            "input_schema": {"type": "object", "properties": {"folder_id": integer_id}, "required": ["folder_id"]},
            "authorization": read_auth("getFolderUserGroupsPermission"),
        },
        {
            "name": "highq_get_document_info",
            "description": "Read canonical HighQ document metadata by a file id discovered through a folder listing.",
            "input_schema": {"type": "object", "properties": {"file_id": {"type": "string", "minLength": 1}}, "required": ["file_id"]},
            "authorization": read_auth("getDocumentInfo"),
        },
        {
            "name": "hq_add_isheet_row",
            "description": "Create an iSheet row, poll the returned progressive key to DONE or FAIL, and return per-item outcomes. REQUIRES user confirmation first.",
            "input_schema": {"type": "object", "properties": {"isheet_id": integer_id, "fields": {"type": "object", "minProperties": 1, "additionalProperties": {"type": "string"}}}, "required": ["isheet_id", "fields"]},
            "authorization": {"risk": "write", "classification_source": "canonical_highq_openapi:insertISheetItems+checkProgressiveKeyStatus"},
        },
    ]

    by_name = {tool.get("name"): tool for tool in module.TOOLS}
    for tool in tools:
        existing = by_name.get(tool["name"])
        if existing is None:
            module.TOOLS.append(tool)
        else:
            existing.clear()
            existing.update(tool)

    for name, function in functions.items():
        module.HANDLERS[name] = lambda args, function=function: function(**args)
