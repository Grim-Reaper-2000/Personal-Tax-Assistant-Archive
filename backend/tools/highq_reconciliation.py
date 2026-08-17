"""Approval-batched desired-state reconciliation for HighQ workspaces.

Only canonical operations verified against
``tr-knowledge/api-specs/highq/HighQ-Collaborate-API-Full-OpenAPI-Spec.json``
are used. The workflow is additive: it creates missing groups, memberships,
permissions, folders, iSheets/columns, and enables required modules/settings.
It never removes, disables, publishes, emails, or otherwise overwrites content.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from authorization import redact_sensitive
from tenant_config import get_config_path
from tools.highq_contract import _error_result, _progress_payload, _response_data


_RUN_ROOT: Path | None = None
_RUN_LOCK = threading.RLock()
_COLUMN_POLL_ATTEMPTS = 12
_ALLOWED_PERMISSION_MODULES = {"home", "activity", "files", "wiki", "blog", "tasks", "events"}
_ALLOWED_PERMISSION_FIELDS = {"view", "edit"}
_ALLOWED_ISHEET_FIELDS = {
    "description",
    "accesstype",
    "type",
    "allowsections",
    "allowlookup",
    "displayisheet",
    "searchasdefaultview",
    "enableversion",
    "enablesheetalerter",
    "enablebulkinsertupdate",
    "enablerowlocking",
}
_ALLOWED_COLUMN_FIELDS = {
    "description",
    "status",
    "section",
    "addtodefaultview",
    "columnspecificdetail",
}
_RUN_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


class BlueprintError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _run_root() -> Path:
    return _RUN_ROOT or get_config_path().parent / "highq-provisioning-runs"


def _run_path(run_id: str) -> Path:
    if not _RUN_ID.fullmatch(str(run_id).lower()):
        raise ValueError("invalid_run_id")
    return _run_root() / f"{run_id.lower()}.json"


def _persist_run(record: dict[str, Any]) -> None:
    safe = redact_sensitive(record)
    path = _run_path(str(record["run_id"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    encoded = json.dumps(safe, indent=2, ensure_ascii=False, sort_keys=True).encode("utf-8")
    with _RUN_LOCK:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
            try:
                path.chmod(0o600)
            except OSError:
                pass
        finally:
            if temporary.exists():
                temporary.unlink()


def _read_run(run_id: str) -> dict[str, Any]:
    path = _run_path(run_id)
    if not path.is_file():
        return {"success": False, "error": "run_not_found", "run_id": run_id}
    return {"success": True, "run": json.loads(path.read_text(encoding="utf-8"))}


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
        return str(value.get("#text", ""))
    return "" if value is None else str(value)


def _value(mapping: dict[str, Any], *keys: str) -> str:
    lowered = {str(key).casefold(): value for key, value in mapping.items()}
    for key in keys:
        candidate = _scalar(lowered.get(key.casefold()))
        if candidate:
            return candidate
    return ""


def _entity_matches(payload: Any, name: str, *, name_keys: tuple[str, ...], id_keys: tuple[str, ...]) -> list[dict[str, Any]]:
    expected = name.strip().casefold()
    matches: list[dict[str, Any]] = []
    seen: set[str] = set()
    for mapping in _nested_mappings(payload):
        discovered = _value(mapping, *name_keys)
        if discovered.strip().casefold() != expected:
            continue
        item_id = _value(mapping, *id_keys)
        identity = f"{item_id}:{discovered.casefold()}"
        if identity in seen:
            continue
        seen.add(identity)
        matches.append({"id": int(item_id) if item_id.isdigit() else item_id, "name": discovered, "evidence": mapping})
    return matches


def _group_matches(payload: Any, name: str) -> list[dict[str, Any]]:
    return _entity_matches(payload, name, name_keys=("name", "groupname", "displayname"), id_keys=("id", "groupid", "@id"))


def _isheet_matches(payload: Any, title: str) -> list[dict[str, Any]]:
    return _entity_matches(payload, title, name_keys=("title", "name", "sheetname"), id_keys=("id", "isheetid", "sheetid", "@id"))


def _folder_matches(payload: Any, name: str) -> list[dict[str, Any]]:
    return _entity_matches(payload, name, name_keys=("name", "foldername"), id_keys=("id", "folderid", "@id"))


def _column_matches(payload: Any, name: str) -> list[dict[str, Any]]:
    return _entity_matches(payload, name, name_keys=("name", "title", "columnname"), id_keys=("id", "columnid", "@id"))


def _user_ids(payload: Any) -> set[int]:
    found: set[int] = set()
    for mapping in _nested_mappings(payload):
        raw = _value(mapping, "userid", "userId", "id", "@id")
        if raw.isdigit():
            found.add(int(raw))
    return found


def _group_ids(payload: Any) -> set[int]:
    found: set[int] = set()
    for mapping in _nested_mappings(payload):
        if not _value(mapping, "name", "groupname", "displayname"):
            continue
        raw = _value(mapping, "groupid", "id", "@id")
        if raw.isdigit():
            found.add(int(raw))
    return found


def _failed_read(result: Any) -> bool:
    return not isinstance(result, dict) or bool(result.get("error")) or not result.get("success")


def _subset(expected: Any, actual: Any) -> bool:
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(key in actual and _subset(value, actual[key]) for key, value in expected.items())
    if isinstance(expected, list):
        return isinstance(actual, list) and all(any(_subset(item, candidate) for candidate in actual) for item in expected)
    return str(expected).casefold() == str(actual).casefold()


def _permissions_present(payload: Any, desired: dict[str, Any]) -> bool:
    return any(_subset(desired, mapping) for mapping in _nested_mappings(payload))


def _module_set(value: Any) -> set[str]:
    if isinstance(value, (list, tuple, set)):
        return {str(item).strip().casefold() for item in value if str(item).strip()}
    if isinstance(value, dict):
        value = value.get("#text", "")
    return {item.strip().casefold() for item in re.split(r"[,;|\s]+", str(value or "")) if item.strip()}


def _site_modules(payload: Any) -> set[str]:
    for mapping in _nested_mappings(payload):
        for key, value in mapping.items():
            if str(key).casefold() == "enabledmodules":
                return _module_set(value)
    return set()


def _site_root_folder_id(payload: Any) -> int | None:
    for mapping in _nested_mappings(payload):
        raw = _value(mapping, "sitefolderID", "sitefolderid", "rootfolderid")
        if raw.isdigit():
            return int(raw)
    return None


def _navigation_type(payload: Any) -> int | None:
    for mapping in _nested_mappings(payload):
        raw = _value(mapping, "sitenavigationtype", "siteNavigationType", "navigationtype", "type")
        if raw.isdigit() and int(raw) in {1, 2}:
            return int(raw)
    return None


def _normalize_permissions(value: Any) -> dict[str, Any]:
    if value in (None, {}):
        return {}
    if not isinstance(value, dict):
        raise BlueprintError("group.module_permissions must be an object")
    result: dict[str, Any] = {}
    for module_name, permission in value.items():
        module_key = str(module_name).strip().casefold()
        if module_key not in _ALLOWED_PERMISSION_MODULES or not isinstance(permission, dict):
            raise BlueprintError(f"unsupported group module permission: {module_name}")
        unknown = set(permission) - _ALLOWED_PERMISSION_FIELDS
        if unknown:
            raise BlueprintError(f"unsupported permission fields for {module_key}: {sorted(unknown)}")
        result[module_key] = {str(key): str(item) for key, item in permission.items()}
    return result


def _normalize_blueprint(blueprint: Any) -> dict[str, Any]:
    if not isinstance(blueprint, dict):
        raise BlueprintError("blueprint must be an object")
    blueprint_id = str(blueprint.get("blueprint_id", "")).strip()
    blueprint_version = str(blueprint.get("blueprint_version", "")).strip()
    if not blueprint_id or not blueprint_version:
        raise BlueprintError("blueprint_id and blueprint_version are required")

    groups = []
    group_names: set[str] = set()
    for raw in blueprint.get("groups", []):
        if not isinstance(raw, dict) or not str(raw.get("name", "")).strip():
            raise BlueprintError("every group requires a name")
        name = str(raw["name"]).strip()
        key = name.casefold()
        if key in group_names:
            raise BlueprintError(f"duplicate desired group: {name}")
        group_names.add(key)
        member_ids = sorted({int(item) for item in raw.get("member_user_ids", [])})
        if any(item < 1 for item in member_ids):
            raise BlueprintError(f"invalid member_user_ids for group: {name}")
        copy_from = int(raw.get("copy_permissions_from_group_id", -1))
        if copy_from == 0 or copy_from < -1:
            raise BlueprintError(f"invalid copy_permissions_from_group_id for group: {name}")
        groups.append({
            "name": name,
            "description": str(raw.get("description", "")).strip(),
            "copy_permissions_from_group_id": copy_from,
            "basic_user_group": bool(raw.get("basic_user_group", False)),
            "member_user_ids": member_ids,
            "module_permissions": _normalize_permissions(raw.get("module_permissions", {})),
        })

    folder_by_path: dict[str, dict[str, Any]] = {}
    for raw in blueprint.get("folders", []):
        if not isinstance(raw, dict):
            raise BlueprintError("every folder must be an object")
        parts = [part.strip() for part in str(raw.get("path", "")).replace("\\", "/").split("/") if part.strip()]
        if not parts or any(part in {".", ".."} for part in parts):
            raise BlueprintError("every folder requires a safe relative path")
        for depth in range(1, len(parts) + 1):
            path = "/".join(parts[:depth])
            key = path.casefold()
            is_leaf = depth == len(parts)
            candidate = {
                "path": path,
                "description": str(raw.get("description", "")).strip() if is_leaf else "",
                "access_inherited": int(raw.get("access_inherited", -1)) if is_leaf else -1,
            }
            existing = folder_by_path.get(key)
            if existing and is_leaf and (
                existing["description"] != candidate["description"]
                or existing["access_inherited"] != candidate["access_inherited"]
            ):
                raise BlueprintError(f"conflicting desired folder definitions: {path}")
            if not existing or is_leaf:
                folder_by_path[key] = candidate

    isheets = []
    isheet_titles: set[str] = set()
    for raw in blueprint.get("isheets", []):
        if not isinstance(raw, dict) or not str(raw.get("title", "")).strip():
            raise BlueprintError("every iSheet requires a title")
        title = str(raw["title"]).strip()
        if title.casefold() in isheet_titles:
            raise BlueprintError(f"duplicate desired iSheet: {title}")
        isheet_titles.add(title.casefold())
        unknown = set(raw) - ({"title", "columns"} | _ALLOWED_ISHEET_FIELDS)
        if unknown:
            raise BlueprintError(f"unsupported iSheet fields for {title}: {sorted(unknown)}")
        columns = []
        column_names: set[str] = set()
        for column in raw.get("columns", []):
            if not isinstance(column, dict) or not str(column.get("name", "")).strip():
                raise BlueprintError(f"every column in {title} requires a name")
            name = str(column["name"]).strip()
            if name.casefold() in column_names:
                raise BlueprintError(f"duplicate desired column in {title}: {name}")
            column_names.add(name.casefold())
            column_type = int(column.get("type", 0))
            if column_type < 1:
                raise BlueprintError(f"column type must be a verified positive type id: {title}/{name}")
            column_unknown = set(column) - ({"name", "type"} | _ALLOWED_COLUMN_FIELDS)
            if column_unknown:
                raise BlueprintError(f"unsupported column fields for {title}/{name}: {sorted(column_unknown)}")
            normalized_column = {"name": name, "type": column_type}
            for field in _ALLOWED_COLUMN_FIELDS:
                if field in column:
                    normalized_column[field] = column[field]
            columns.append(normalized_column)
        normalized_sheet = {"title": title, "columns": columns}
        for field in _ALLOWED_ISHEET_FIELDS:
            if field in raw:
                normalized_sheet[field] = raw[field]
        isheets.append(normalized_sheet)

    site = blueprint.get("site", {}) or {}
    if not isinstance(site, dict):
        raise BlueprintError("site must be an object")
    unknown_site = set(site) - {"enabled_modules", "navigation_type"}
    if unknown_site:
        raise BlueprintError(f"unsupported site settings: {sorted(unknown_site)}")
    enabled_modules = sorted({str(item).strip().casefold() for item in site.get("enabled_modules", []) if str(item).strip()})
    navigation_type = site.get("navigation_type")
    if navigation_type is not None and int(navigation_type) not in {1, 2}:
        raise BlueprintError("site.navigation_type must be 1 (automatic) or 2 (custom)")

    return {
        "blueprint_id": blueprint_id,
        "blueprint_version": blueprint_version,
        "groups": groups,
        "folders": sorted(folder_by_path.values(), key=lambda item: (item["path"].count("/"), item["path"].casefold())),
        "isheets": isheets,
        "site": {"enabled_modules": enabled_modules, "navigation_type": int(navigation_type) if navigation_type is not None else None},
    }


def _action(action_id: str, kind: str, target: str, desired: Any, depends_on: list[str] | None = None) -> dict[str, Any]:
    return {"action_id": action_id, "kind": kind, "target": target, "desired": desired, "depends_on": depends_on or []}


async def _folder_state(module: Any, site_id: int, paths: list[str], site_data: Any) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], list[str]]:
    root_id = _site_root_folder_id(site_data)
    found: dict[str, dict[str, Any]] = {}
    exceptions: list[dict[str, Any]] = []
    failed_reads: list[str] = []
    cache: dict[str, dict[str, Any]] = {"": {"id": root_id, "name": "", "evidence": {"site_root_folder_id": root_id}}}
    for desired_path in sorted(paths, key=lambda value: (value.count("/"), value.casefold())):
        parent_key = ""
        for part in desired_path.split("/"):
            current_key = f"{parent_key}/{part}".strip("/")
            if current_key.casefold() in {key.casefold() for key in cache}:
                parent_key = current_key
                continue
            parent = next((value for key, value in cache.items() if key.casefold() == parent_key.casefold()), None)
            parent_id = parent.get("id") if parent else None
            if parent_id in (None, ""):
                exceptions.append({"code": "site_root_folder_id_missing", "target": current_key, "blocking": True})
                break
            read = await module.highq_list_site_folders(site_id, str(parent_id))
            if _failed_read(read):
                failed_reads.append(f"folders:{parent_key or 'root'}")
                break
            matches = _folder_matches(read.get("data"), part)
            if len(matches) > 1:
                exceptions.append({"code": "ambiguous_existing_folder", "target": current_key, "blocking": True, "matches": matches})
                break
            if not matches:
                break
            cache[current_key] = matches[0]
            found[current_key] = matches[0]
            parent_key = current_key
    return found, exceptions, failed_reads


async def _build_plan(module: Any, site_id: int, blueprint: Any) -> dict[str, Any]:
    try:
        desired = _normalize_blueprint(blueprint)
    except (BlueprintError, TypeError, ValueError) as exc:
        return {"success": False, "status": "invalid_blueprint", "write_executed": False, "error": str(exc)}
    if int(site_id) < 1:
        return {"success": False, "status": "invalid_site", "write_executed": False, "error": "site_id must be positive"}

    site, groups_read, users_read, isheets_read = await asyncio.gather(
        module.highq_get_site(int(site_id)),
        module.highq_list_site_groups(int(site_id)),
        module.highq_list_site_users(int(site_id)),
        module.highq_list_isheets(int(site_id)),
    )
    evidence: dict[str, Any] = {"site": site, "groups": groups_read, "users": users_read, "isheets": isheets_read}
    failed_reads = [name for name, result in evidence.items() if _failed_read(result)]
    actions: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    exceptions: list[dict[str, Any]] = []
    preserved_extras: list[dict[str, Any]] = []

    available_user_ids = _user_ids(users_read.get("data")) if not _failed_read(users_read) else set()
    available_group_ids = _group_ids(groups_read.get("data")) if not _failed_read(groups_read) else set()
    for group in desired["groups"]:
        matches = _group_matches(groups_read.get("data"), group["name"]) if not _failed_read(groups_read) else []
        create_id = f"group:create:{group['name'].casefold()}"
        if len(matches) > 1:
            exceptions.append({"code": "ambiguous_existing_group", "target": group["name"], "blocking": True, "matches": matches})
            continue
        group_exists = bool(matches)
        group_id = matches[0]["id"] if matches else None
        if group["copy_permissions_from_group_id"] > 0 and group["copy_permissions_from_group_id"] not in available_group_ids:
            exceptions.append({"code": "copy_permissions_source_group_not_found", "target": group["name"], "source_group_id": group["copy_permissions_from_group_id"], "blocking": True})
        if not group_exists:
            actions.append(_action(create_id, "create_group", group["name"], group))
        else:
            skipped.append({"action_id": create_id, "kind": "create_group", "target": group["name"], "reason": "already_exists", "evidence": matches[0]})

        group_users = None
        group_permissions = None
        if group_exists:
            group_users, group_permissions = await asyncio.gather(
                module.highq_list_group_users(int(site_id), int(group_id)),
                module.highq_get_group_module_permissions(int(site_id), int(group_id)),
            )
            evidence[f"group:{group['name']}:users"] = group_users
            evidence[f"group:{group['name']}:permissions"] = group_permissions
            if _failed_read(group_users):
                failed_reads.append(f"group:{group['name']}:users")
            if group["module_permissions"] and _failed_read(group_permissions):
                failed_reads.append(f"group:{group['name']}:permissions")
        existing_members = _user_ids(group_users.get("data")) if isinstance(group_users, dict) and not _failed_read(group_users) else set()
        extra_members = sorted(existing_members - set(group["member_user_ids"]))
        if extra_members:
            preserved_extras.append({"kind": "group_members", "target": group["name"], "user_ids": extra_members, "reason": "removal_is_out_of_scope"})
        for user_id in group["member_user_ids"]:
            member_action = f"group:{group['name'].casefold()}:member:{user_id}"
            if user_id not in available_user_ids:
                exceptions.append({"code": "desired_user_not_in_site", "target": group["name"], "user_id": user_id, "blocking": True})
            elif user_id in existing_members:
                skipped.append({"action_id": member_action, "kind": "add_group_member", "target": f"{group['name']}:{user_id}", "reason": "already_member"})
            else:
                actions.append(_action(member_action, "add_group_member", f"{group['name']}:{user_id}", {"group_name": group["name"], "user_id": user_id}, [create_id] if not group_exists else []))
        if group["module_permissions"]:
            permission_action = f"group:{group['name'].casefold()}:module-permissions"
            if group_exists and isinstance(group_permissions, dict) and not _failed_read(group_permissions) and _permissions_present(group_permissions.get("data"), group["module_permissions"]):
                skipped.append({"action_id": permission_action, "kind": "set_group_module_permissions", "target": group["name"], "reason": "already_satisfied"})
            else:
                actions.append(_action(permission_action, "set_group_module_permissions", group["name"], {"group_name": group["name"], "permissions": group["module_permissions"]}, [create_id] if not group_exists else []))

    folder_paths = [item["path"] for item in desired["folders"]]
    folder_found, folder_exceptions, folder_failures = await _folder_state(module, int(site_id), folder_paths, site.get("data") if isinstance(site, dict) else {})
    exceptions.extend(folder_exceptions)
    failed_reads.extend(folder_failures)
    for folder in desired["folders"]:
        action_id = f"folder:create:{folder['path'].casefold()}"
        match = next((item for path, item in folder_found.items() if path.casefold() == folder["path"].casefold()), None)
        if match:
            skipped.append({"action_id": action_id, "kind": "create_folder", "target": folder["path"], "reason": "equivalent_path_exists", "evidence": match})
        else:
            parent_path = folder["path"].rsplit("/", 1)[0] if "/" in folder["path"] else ""
            parent_action = f"folder:create:{parent_path.casefold()}" if parent_path and not any(path.casefold() == parent_path.casefold() for path in folder_found) else None
            actions.append(_action(action_id, "create_folder", folder["path"], folder, [parent_action] if parent_action else []))

    for sheet in desired["isheets"]:
        matches = _isheet_matches(isheets_read.get("data"), sheet["title"]) if not _failed_read(isheets_read) else []
        create_id = f"isheet:create:{sheet['title'].casefold()}"
        if len(matches) > 1:
            exceptions.append({"code": "ambiguous_existing_isheet", "target": sheet["title"], "blocking": True, "matches": matches})
            continue
        if not matches:
            actions.append(_action(create_id, "create_isheet", sheet["title"], {key: value for key, value in sheet.items() if key != "columns"}))
            missing_columns = sheet["columns"]
        else:
            skipped.append({"action_id": create_id, "kind": "create_isheet", "target": sheet["title"], "reason": "already_exists", "evidence": matches[0]})
            columns_read = await module.highq_list_isheet_columns(int(matches[0]["id"]))
            evidence[f"isheet:{sheet['title']}:columns"] = columns_read
            if _failed_read(columns_read):
                failed_reads.append(f"isheet:{sheet['title']}:columns")
                missing_columns = []
            else:
                missing_columns = []
                for column in sheet["columns"]:
                    column_matches = _column_matches(columns_read.get("data"), column["name"])
                    if len(column_matches) > 1:
                        exceptions.append({"code": "ambiguous_existing_isheet_column", "target": f"{sheet['title']}/{column['name']}", "blocking": True})
                    elif not column_matches:
                        missing_columns.append(column)
                    else:
                        discovered_type = _value(column_matches[0]["evidence"], "type", "columntypeid", "columnTypeId")
                        if not discovered_type.isdigit():
                            exceptions.append({"code": "isheet_column_type_unverifiable", "target": f"{sheet['title']}/{column['name']}", "expected_type": column["type"], "actual_type": discovered_type or None, "blocking": True})
                        elif int(discovered_type) != int(column["type"]):
                            exceptions.append({"code": "isheet_column_type_conflict", "target": f"{sheet['title']}/{column['name']}", "expected_type": column["type"], "actual_type": int(discovered_type), "blocking": True})
                        else:
                            skipped.append({"action_id": f"isheet:{sheet['title'].casefold()}:column:{column['name'].casefold()}", "kind": "add_isheet_columns", "target": f"{sheet['title']}/{column['name']}", "reason": "already_exists"})
        if missing_columns:
            actions.append(_action(f"isheet:{sheet['title'].casefold()}:columns", "add_isheet_columns", sheet["title"], {"isheet_title": sheet["title"], "columns": missing_columns}, [create_id] if not matches else []))

    desired_modules = set(desired["site"]["enabled_modules"])
    actual_modules = _site_modules(site.get("data")) if not _failed_read(site) else set()
    missing_modules = sorted(desired_modules - actual_modules)
    if missing_modules:
        actions.append(_action("site:enable-modules", "enable_site_modules", str(site_id), {"required": sorted(desired_modules), "preserve": sorted(actual_modules)}))
    elif desired_modules:
        skipped.append({"action_id": "site:enable-modules", "kind": "enable_site_modules", "target": str(site_id), "reason": "already_satisfied"})

    desired_navigation = desired["site"]["navigation_type"]
    if desired_navigation is not None:
        navigation = await module.highq_get_site_navigation_settings(int(site_id))
        evidence["site_navigation"] = navigation
        if _failed_read(navigation):
            failed_reads.append("site_navigation")
        elif _navigation_type(navigation.get("data")) == desired_navigation:
            skipped.append({"action_id": "site:navigation-type", "kind": "set_site_navigation_type", "target": str(site_id), "reason": "already_satisfied"})
        else:
            actions.append(_action("site:navigation-type", "set_site_navigation_type", str(site_id), {"navigation_type": desired_navigation}))

    blocking = bool(failed_reads) or any(item.get("blocking") for item in exceptions)
    if blocking:
        status = "blocked_conflicts"
    elif not actions:
        status = "no_changes_required"
    else:
        status = "ready_for_approval"
    material = {"site_id": int(site_id), "blueprint": desired, "planned": actions, "skipped": [{key: item.get(key) for key in ("action_id", "kind", "target", "reason")} for item in skipped], "exceptions": exceptions, "failed_reads": sorted(set(failed_reads))}
    plan_hash = _hash(material)
    counts: dict[str, int] = {}
    for item in actions:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    proposed_write = None
    if status == "ready_for_approval":
        proposed_write = {"tool": "highq_apply_workspace_blueprint_reconciliation", "arguments": {"site_id": int(site_id), "blueprint": desired, "expected_plan_hash": plan_hash}, "approval_required": True, "approval_scope": "exact_tool_and_arguments", "one_shot": True}
    return {
        "success": status in {"ready_for_approval", "no_changes_required"},
        "status": status,
        "site_id": int(site_id),
        "blueprint": desired,
        "plan_hash": plan_hash,
        "planned": actions,
        "skipped": skipped,
        "failed_reads": sorted(set(failed_reads)),
        "exceptions": exceptions,
        "preserved_extras": preserved_extras,
        "actual_state": evidence,
        "approval_summary": {
            "site_id": int(site_id),
            "blueprint": f"{desired['blueprint_id']} v{desired['blueprint_version']}",
            "change_count": len(actions),
            "changes_by_kind": counts,
            "safety": "Additive only: nothing will be deleted, disabled, published, or communicated.",
        },
        "proposed_write": proposed_write,
        "write_executed": False,
    }


async def _request(module: Any, method: str, version: int, path: str, *, params: dict[str, Any] | None = None, body: Any = None, expected: set[int]) -> dict[str, Any]:
    cfg = module._cfg()
    url = f"{cfg['base']}/api/{version}/{path.lstrip('/')}"
    headers = {**module._auth_header(), "Accept": "application/json, application/xml"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    try:
        async with module.httpx.AsyncClient(timeout=30) as client:
            response = await getattr(client, method.casefold())(url, params=params or {}, headers=headers, **({"json": body} if body is not None else {}))
        if response.status_code in (401, 403):
            raise module._PermDenied(path, response.status_code, response.text[:200])
        if response.status_code not in expected:
            return _error_result(response)
        return {"success": True, "http_status": response.status_code, "data": _response_data(response)}
    except module._PermDenied as exc:
        return exc.payload
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def _resolve_folder(module: Any, site_id: int, path: str) -> dict[str, Any] | None:
    site = await module.highq_get_site(site_id)
    if _failed_read(site):
        return None
    parent_id = _site_root_folder_id(site.get("data"))
    if parent_id is None:
        return None
    current = None
    for part in path.split("/"):
        read = await module.highq_list_site_folders(site_id, str(parent_id))
        if _failed_read(read):
            return None
        matches = _folder_matches(read.get("data"), part)
        if len(matches) != 1:
            return None
        current = matches[0]
        parent_id = int(current["id"])
    return current


async def _resolve_group(module: Any, site_id: int, name: str) -> dict[str, Any] | None:
    read = await module.highq_list_site_groups(site_id, query=name)
    if _failed_read(read):
        return None
    matches = _group_matches(read.get("data"), name)
    return matches[0] if len(matches) == 1 else None


async def _resolve_isheet(module: Any, site_id: int, title: str) -> dict[str, Any] | None:
    read = await module.highq_list_isheets(site_id)
    if _failed_read(read):
        return None
    matches = _isheet_matches(read.get("data"), title)
    return matches[0] if len(matches) == 1 else None


async def _action_satisfied(module: Any, site_id: int, action: dict[str, Any]) -> tuple[bool, Any]:
    kind, desired = action["kind"], action["desired"]
    if kind == "create_group":
        match = await _resolve_group(module, site_id, action["target"])
        return bool(match), match
    if kind == "add_group_member":
        group = await _resolve_group(module, site_id, desired["group_name"])
        if not group:
            return False, {"error": "group_not_found"}
        read = await module.highq_list_group_users(site_id, int(group["id"]))
        return not _failed_read(read) and int(desired["user_id"]) in _user_ids(read.get("data")), read
    if kind == "set_group_module_permissions":
        group = await _resolve_group(module, site_id, desired["group_name"])
        if not group:
            return False, {"error": "group_not_found"}
        read = await module.highq_get_group_module_permissions(site_id, int(group["id"]))
        return not _failed_read(read) and _permissions_present(read.get("data"), desired["permissions"]), read
    if kind == "create_folder":
        match = await _resolve_folder(module, site_id, desired["path"])
        return bool(match), match
    if kind == "create_isheet":
        match = await _resolve_isheet(module, site_id, action["target"])
        return bool(match), match
    if kind == "add_isheet_columns":
        sheet = await _resolve_isheet(module, site_id, desired["isheet_title"])
        if not sheet:
            return False, {"error": "isheet_not_found"}
        read = await module.highq_list_isheet_columns(int(sheet["id"]))
        if _failed_read(read):
            return False, read
        for column in desired["columns"]:
            matches = _column_matches(read.get("data"), column["name"])
            if len(matches) != 1:
                return False, read
            actual_type = _value(matches[0]["evidence"], "type", "columntypeid", "columnTypeId")
            if not actual_type.isdigit():
                return False, {"error": "column_type_unverifiable", "column": column["name"], "expected": column["type"], "actual": actual_type or None}
            if int(actual_type) != int(column["type"]):
                return False, {"error": "column_type_conflict", "column": column["name"], "expected": column["type"], "actual": int(actual_type)}
        return True, read
    if kind == "enable_site_modules":
        read = await module.highq_get_site(site_id)
        return not _failed_read(read) and set(desired["required"]) <= _site_modules(read.get("data")), read
    if kind == "set_site_navigation_type":
        read = await module.highq_get_site_navigation_settings(site_id)
        return not _failed_read(read) and _navigation_type(read.get("data")) == int(desired["navigation_type"]), read
    return False, {"error": "unsupported_action_kind"}


async def _execute_action(module: Any, site_id: int, action: dict[str, Any]) -> dict[str, Any]:
    satisfied, before = await _action_satisfied(module, site_id, action)
    if satisfied:
        return {"success": True, "skipped": True, "reason": "became_satisfied_before_write", "before": before, "write_attempted": False}
    if isinstance(before, dict) and before.get("error") in {"column_type_conflict", "column_type_unverifiable", "unsupported_action_kind"}:
        return {"success": False, "error": before["error"], "before": before, "write_attempted": False}
    kind, desired = action["kind"], action["desired"]
    if kind == "create_group":
        current = await module.highq_list_site_groups(site_id, query=action["target"])
        if _failed_read(current):
            return {"success": False, "error": "group_recheck_failed", "before": current, "write_attempted": False}
        matches = _group_matches(current.get("data"), action["target"])
        if len(matches) > 1:
            return {"success": False, "error": "ambiguous_group_before_write", "before": matches, "write_attempted": False}
        if len(matches) == 1:
            return {"success": True, "skipped": True, "reason": "became_satisfied_before_write", "before": matches[0], "write_attempted": False}
        body = {"name": desired["name"], "copypermissionsfrom": str(desired["copy_permissions_from_group_id"])}
        if desired.get("description"):
            body["description"] = desired["description"]
        if desired.get("basic_user_group"):
            body["basicusergroup"] = 1
        write = await _request(module, "post", 3, f"sites/{site_id}/groups", body=body, expected={200, 201})
    elif kind == "add_group_member":
        group = await _resolve_group(module, site_id, desired["group_name"])
        if not group:
            return {"success": False, "error": "group_not_found", "write_attempted": False}
        write = await _request(module, "put", 3, f"sites/{site_id}/groups/{int(group['id'])}/users", params={"userid": int(desired["user_id"])}, expected={200})
    elif kind == "set_group_module_permissions":
        group = await _resolve_group(module, site_id, desired["group_name"])
        if not group:
            return {"success": False, "error": "group_not_found", "write_attempted": False}
        write = await _request(module, "post", 3, f"sites/{site_id}/groups/{int(group['id'])}/modulepermissions", body=desired["permissions"], expected={200})
    elif kind == "create_folder":
        parent_path = desired["path"].rsplit("/", 1)[0] if "/" in desired["path"] else ""
        if parent_path:
            parent = await _resolve_folder(module, site_id, parent_path)
            parent_id = parent.get("id") if parent else None
        else:
            site = await module.highq_get_site(site_id)
            parent_id = _site_root_folder_id(site.get("data")) if not _failed_read(site) else None
        if not parent_id:
            return {"success": False, "error": "parent_folder_not_found", "write_attempted": False}
        current = await module.highq_list_site_folders(site_id, str(parent_id))
        if _failed_read(current):
            return {"success": False, "error": "folder_recheck_failed", "before": current, "write_attempted": False}
        matches = _folder_matches(current.get("data"), desired["path"].rsplit("/", 1)[-1])
        if len(matches) > 1:
            return {"success": False, "error": "ambiguous_folder_before_write", "before": matches, "write_attempted": False}
        if len(matches) == 1:
            return {"success": True, "skipped": True, "reason": "became_satisfied_before_write", "before": matches[0], "write_attempted": False}
        body = {"name": desired["path"].rsplit("/", 1)[-1], "accessInherited": int(desired["access_inherited"])}
        if desired.get("description"):
            body["description"] = desired["description"]
        write = await _request(module, "post", 1, "folders", params={"parentfolderid": int(parent_id), "allowduplicatefolder": False}, body=body, expected={201})
    elif kind == "create_isheet":
        current = await module.highq_list_isheets(site_id)
        if _failed_read(current):
            return {"success": False, "error": "isheet_recheck_failed", "before": current, "write_attempted": False}
        matches = _isheet_matches(current.get("data"), action["target"])
        if len(matches) > 1:
            return {"success": False, "error": "ambiguous_isheet_before_write", "before": matches, "write_attempted": False}
        if len(matches) == 1:
            return {"success": True, "skipped": True, "reason": "became_satisfied_before_write", "before": matches[0], "write_attempted": False}
        write = await _request(module, "post", 3, "isheets/admin", params={"siteid": site_id}, body=desired, expected={200})
    elif kind == "add_isheet_columns":
        sheet = await _resolve_isheet(module, site_id, desired["isheet_title"])
        if not sheet:
            return {"success": False, "error": "isheet_not_found", "write_attempted": False}
        write = await _request(module, "post", 3, f"isheets/admin/{int(sheet['id'])}/columns", body={"column": desired["columns"]}, expected={200, 202})
        if write.get("success"):
            progress = _progress_payload(type("Response", (), {"json": lambda self: write.get("data"), "text": ""})())
            key = progress.get("progressive_key", "")
            for attempt in range(_COLUMN_POLL_ATTEMPTS if key else 0):
                if attempt:
                    await asyncio.sleep(0.5)
                poll = await _request(module, "post", 3, f"progressivekeystatus/{quote(key, safe='')}", expected={200})
                if not poll.get("success"):
                    write = poll
                    break
                progress = _progress_payload(type("Response", (), {"json": lambda self, data=poll.get("data"): data, "text": ""})())
                if progress.get("status") in {"DONE", "FAIL", "FAILED"}:
                    if progress.get("status") != "DONE":
                        write = {"success": False, "error": "isheet_column_progress_failed", "progress": progress}
                    break
            else:
                if key:
                    write = {"success": False, "error": "isheet_column_progress_timeout", "progress": progress}
    elif kind == "enable_site_modules":
        current = await module.highq_get_site(site_id)
        if _failed_read(current):
            return {"success": False, "error": "site_recheck_failed", "before": current, "write_attempted": False}
        combined = sorted(_site_modules(current.get("data")) | set(desired["required"]))
        write = await _request(module, "put", 1, f"sites/{site_id}", body={"enabledmodules": ",".join(combined)}, expected={200})
    elif kind == "set_site_navigation_type":
        current = await module.highq_get_site_navigation_settings(site_id)
        if _failed_read(current):
            return {"success": False, "error": "site_navigation_recheck_failed", "before": current, "write_attempted": False}
        write = await _request(module, "put", 9, f"site/{site_id}/navigation/setting", params={"sitenavigationtype": int(desired["navigation_type"])}, expected={200})
    else:
        return {"success": False, "error": "unsupported_action_kind", "write_attempted": False}
    if not write.get("success"):
        return {"success": False, "error": write.get("error", "write_failed"), "write": write, "before": before, "write_attempted": True}
    verified, after = await _action_satisfied(module, site_id, action)
    return {"success": bool(verified), "error": None if verified else "readback_verification_failed", "write": write, "before": before, "verification": after, "write_attempted": True}


def _upsert_tool(module: Any, tool: dict[str, Any]) -> None:
    existing = next((candidate for candidate in module.TOOLS if candidate.get("name") == tool["name"]), None)
    if existing is None:
        module.TOOLS.append(tool)
    else:
        existing.clear()
        existing.update(tool)


def install_highq_reconciliation(module: Any) -> None:
    async def highq_list_group_users(site_id: int, group_id: int) -> dict:
        cfg = module._cfg()
        try:
            async with module.httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    f"{cfg['base']}/api/1/sites/{int(site_id)}/groups/{int(group_id)}/users",
                    headers={**module._auth_header(), "Accept": "application/json, application/xml"},
                )
            if response.status_code in (401, 403):
                raise module._PermDenied(f"sites/{site_id}/groups/{group_id}/users", response.status_code, response.text[:200])
            if not response.is_success:
                return _error_result(response)
            return {"success": True, "http_status": response.status_code, "data": _response_data(response)}
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    async def highq_get_site_navigation_settings(site_id: int) -> dict:
        cfg = module._cfg()
        try:
            async with module.httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    f"{cfg['base']}/api/9/site/{int(site_id)}/navigation/setting",
                    headers={**module._auth_header(), "Accept": "application/json, application/xml"},
                )
            if response.status_code in (401, 403):
                raise module._PermDenied(f"site/{site_id}/navigation/setting", response.status_code, response.text[:200])
            if not response.is_success:
                return _error_result(response)
            return {"success": True, "http_status": response.status_code, "data": _response_data(response)}
        except module._PermDenied as exc:
            return exc.payload
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    async def highq_plan_workspace_blueprint_reconciliation(site_id: int, blueprint: dict) -> dict:
        return await _build_plan(module, int(site_id), blueprint)

    async def highq_apply_workspace_blueprint_reconciliation(site_id: int, blueprint: dict, expected_plan_hash: str) -> dict:
        plan = await _build_plan(module, int(site_id), blueprint)
        run_id = str(uuid.uuid4())
        record = {
            "run_id": run_id,
            "workflow": "highq_workspace_blueprint_reconciliation",
            "site_id": int(site_id),
            "blueprint": plan.get("blueprint", blueprint),
            "expected_plan_hash": str(expected_plan_hash),
            "observed_plan_hash": plan.get("plan_hash"),
            "started_at": _now(),
            "completed_at": None,
            "status": "pre_write_recheck",
            "planned": plan.get("planned", []),
            "attempted": [],
            "succeeded": [],
            "skipped": list(plan.get("skipped", [])),
            "failed": [],
            "exceptions": list(plan.get("exceptions", [])),
            "preserved_extras": list(plan.get("preserved_extras", [])),
        }
        if plan.get("status") == "no_changes_required" and plan.get("plan_hash") == expected_plan_hash:
            record.update(status="no_changes_required", completed_at=_now())
            _persist_run(record)
            return {"success": True, "status": "no_changes_required", "run_id": run_id, "evidence_path": str(_run_path(run_id)), "result": record}
        if plan.get("status") != "ready_for_approval" or plan.get("plan_hash") != expected_plan_hash:
            record["status"] = "conflict_before_write"
            record["exceptions"].append({"code": "plan_changed_before_write" if plan.get("plan_hash") != expected_plan_hash else "plan_not_executable", "blocking": True, "expected_plan_hash": expected_plan_hash, "observed_plan_hash": plan.get("plan_hash"), "plan_status": plan.get("status")})
            record["completed_at"] = _now()
            _persist_run(record)
            return {"success": False, "status": record["status"], "run_id": run_id, "write_attempted": False, "evidence_path": str(_run_path(run_id)), "result": record}

        record["status"] = "executing"
        _persist_run(record)
        failed_ids: set[str] = set()
        for action in plan["planned"]:
            if any(dependency in failed_ids for dependency in action.get("depends_on", [])):
                record["skipped"].append({"action_id": action["action_id"], "kind": action["kind"], "target": action["target"], "reason": "dependency_failed"})
                failed_ids.add(action["action_id"])
                _persist_run(record)
                continue
            attempt = {"action_id": action["action_id"], "kind": action["kind"], "target": action["target"], "started_at": _now()}
            record["attempted"].append(attempt)
            _persist_run(record)
            result = await _execute_action(module, int(site_id), action)
            attempt.update(completed_at=_now(), result=result)
            if result.get("success") and result.get("skipped"):
                record["skipped"].append({"action_id": action["action_id"], "kind": action["kind"], "target": action["target"], "reason": result.get("reason")})
            elif result.get("success"):
                record["succeeded"].append({"action_id": action["action_id"], "kind": action["kind"], "target": action["target"], "verification": result.get("verification")})
            else:
                failure = {"action_id": action["action_id"], "kind": action["kind"], "target": action["target"], "error": result.get("error"), "write_attempted": result.get("write_attempted", False), "evidence": result}
                record["failed"].append(failure)
                record["exceptions"].append({"code": "action_failed", "action_id": action["action_id"], "error": result.get("error"), "blocking": True})
                failed_ids.add(action["action_id"])
            _persist_run(record)
        record["completed_at"] = _now()
        record["status"] = "completed" if not record["failed"] else ("partial_failure" if record["succeeded"] else "failed")
        _persist_run(record)
        return {
            "success": not record["failed"],
            "status": record["status"],
            "run_id": run_id,
            "evidence_path": str(_run_path(run_id)),
            "counts": {key: len(record[key]) for key in ("planned", "attempted", "succeeded", "skipped", "failed", "exceptions")},
            "result": record,
        }

    async def highq_get_workspace_reconciliation_run(run_id: str) -> dict:
        try:
            return _read_run(run_id)
        except ValueError as exc:
            return {"success": False, "error": str(exc), "run_id": run_id}

    functions = {
        "highq_list_group_users": highq_list_group_users,
        "highq_get_site_navigation_settings": highq_get_site_navigation_settings,
        "highq_plan_workspace_blueprint_reconciliation": highq_plan_workspace_blueprint_reconciliation,
        "highq_apply_workspace_blueprint_reconciliation": highq_apply_workspace_blueprint_reconciliation,
        "highq_get_workspace_reconciliation_run": highq_get_workspace_reconciliation_run,
    }
    for name, function in functions.items():
        setattr(module, name, function)

    integer_id = {"type": "integer", "minimum": 1}
    tools = [
        {
            "name": "highq_list_group_users",
            "description": "List the users currently in one HighQ site group without changing remote state.",
            "input_schema": {"type": "object", "properties": {"site_id": integer_id, "group_id": integer_id}, "required": ["site_id", "group_id"]},
            "authorization": {"risk": "read_only", "classification_source": "canonical_highq_openapi:getSiteGroupParticipants"},
        },
        {
            "name": "highq_get_site_navigation_settings",
            "description": "Read HighQ site navigation settings without changing remote state.",
            "input_schema": {"type": "object", "properties": {"site_id": integer_id}, "required": ["site_id"]},
            "authorization": {"risk": "read_only", "classification_source": "canonical_highq_openapi:getSiteNavigationSettings"},
        },
        {
            "name": "highq_plan_workspace_blueprint_reconciliation",
            "description": "Preflight a HighQ workspace, compute an additive semantic diff, and return one exact approval plan. Performs no writes.",
            "input_schema": {"type": "object", "properties": {"site_id": integer_id, "blueprint": {"type": "object"}}, "required": ["site_id", "blueprint"]},
            "authorization": {"risk": "read_only", "classification_source": "verified_highq_workflow:workspace_blueprint_reconciliation_plan"},
        },
        {
            "name": "highq_apply_workspace_blueprint_reconciliation",
            "description": "Apply one previously planned additive HighQ workspace blueprint batch after an immediate conflict recheck; verify every change and persist run evidence. REQUIRES one exact approval for the full batch.",
            "input_schema": {"type": "object", "properties": {"site_id": integer_id, "blueprint": {"type": "object"}, "expected_plan_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"}}, "required": ["site_id", "blueprint", "expected_plan_hash"]},
            "authorization": {"risk": "write", "classification_source": "verified_highq_workflow:workspace_blueprint_reconciliation_batch", "approval_scope": "exact_tool_and_arguments", "one_shot": True},
        },
        {
            "name": "highq_get_workspace_reconciliation_run",
            "description": "Retrieve one durable, redacted HighQ blueprint reconciliation run/evidence record by run id.",
            "input_schema": {"type": "object", "properties": {"run_id": {"type": "string", "format": "uuid"}}, "required": ["run_id"]},
            "authorization": {"risk": "read_only", "classification_source": "verified_highq_workflow:workspace_blueprint_reconciliation_evidence"},
        },
    ]
    for tool in tools:
        _upsert_tool(module, tool)
    for name, function in functions.items():
        module.HANDLERS[name] = lambda args, function=function: function(**args)
