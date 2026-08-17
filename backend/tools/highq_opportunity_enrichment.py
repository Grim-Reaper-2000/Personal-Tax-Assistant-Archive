"""Deterministic Companies House -> HighQ opportunity enrichment workflow.

This is deliberately narrower than client onboarding.  It resolves and preserves
public facts and source evidence, then reports all professional acceptance and
setup gates as downstream work.  It never provisions ONESOURCE or publishes a
client-visible request.

Canonical remote contracts:
- Companies House Public Data API: search, company profile, officers, filing history
- Companies House Document API: GET /document/{id} and /document/{id}/content
- HighQ OpenAPI: getISheetItems, insertISheetItems, editIsheetItem,
  getFolderList, insertDocumentV and getDocumentInfo
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from copy import deepcopy
from typing import Any


_SHEETS = ("car", "entity", "financial_profile")
_VOLATILE_FIELDS = {"source_checked_at", "document_retrieved_at"}


def _normalise_text(value: Any) -> str:
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", str(value or "").upper()).split())


def _normalise_number(value: Any) -> str:
    return re.sub(r"[\s-]+", "", str(value or "").upper())


def _string(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ", ".join(_string(item) for item in value)
    if isinstance(value, dict):
        return json.dumps(value, sort_keys=True, separators=(",", ":"))
    return str(value)


def _walk_dicts(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_dicts(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_dicts(child)


def _folder_files(result: dict) -> list[dict]:
    files: list[dict] = []
    for item in _walk_dicts(result.get("data", result)):
        name = item.get("filename") or item.get("fileName") or item.get("name") or item.get("title")
        file_id = item.get("fileid") or item.get("fileId") or item.get("id")
        kind = str(item.get("type") or item.get("itemtype") or "").lower()
        if name and file_id and ("file" in kind or "document" in kind or "folder" not in kind):
            files.append({"id": str(file_id), "name": str(name), "raw": item})
    unique = {(item["id"], item["name"]): item for item in files}
    return list(unique.values())


def _document_info_has_hash(result: dict, expected_sha256: str) -> bool:
    """Require the stored document metadata/version note to attest the source hash."""
    if not result.get("success") or not expected_sha256:
        return False
    expected = expected_sha256.lower()
    return any(
        expected in str(value).lower()
        for item in _walk_dicts(result.get("data", result))
        for value in item.values()
        if isinstance(value, (str, int, float))
    )


def _highq_config() -> dict:
    import tenant_config

    highq = tenant_config.get_highq()
    workflow = deepcopy(highq.get("opportunity_enrichment", {}))
    workflow.setdefault("site_id", highq.get("site_id"))
    return workflow


def _validate_mapping(config: dict) -> list[dict]:
    errors: list[dict] = []
    if not config.get("accounts_folder_id"):
        errors.append({"code": "accounts_folder_not_configured"})
    sheets = config.get("sheets", {})
    for name in _SHEETS:
        sheet = sheets.get(name, {})
        if not sheet.get("isheet_id"):
            errors.append({"code": "isheet_not_configured", "sheet": name})
            continue
        columns = sheet.get("columns", {})
        match_fields = sheet.get("match_fields", [])
        if not match_fields:
            errors.append({"code": "match_fields_not_configured", "sheet": name})
        for field in match_fields:
            if not columns.get(field):
                errors.append({"code": "match_column_not_configured", "sheet": name, "field": field})
    for sheet_name, field in (("car", "client_name"), ("entity", "legal_name"), ("entity", "company_number")):
        if not sheets.get(sheet_name, {}).get("columns", {}).get(field):
            errors.append({"code": "required_factual_column_not_configured", "sheet": sheet_name, "field": field})
    financial_columns = sheets.get("financial_profile", {}).get("columns", {})
    for required in ("company_number", "filing_transaction_id", "source_provenance"):
        if not financial_columns.get(required):
            errors.append({"code": "provenance_column_not_configured", "sheet": "financial_profile", "field": required})
    return errors


def _source_provenance(profile: dict, document: dict, officers: dict) -> dict:
    filing = document["filing"]
    return {
        "source_system": "Companies House",
        "company_number": profile["company_number"],
        "company_profile_url": profile.get("source_url", ""),
        "officers_url": f"https://api.company-information.service.gov.uk/company/{profile['company_number']}/officers",
        "filing_history_url": f"https://api.company-information.service.gov.uk/company/{profile['company_number']}/filing-history?category=accounts",
        "filing_transaction_id": filing.get("transaction_id", ""),
        "document_id": document.get("document_id", ""),
        "document_metadata_url": document.get("source_metadata_url", ""),
        "document_content_url": document.get("source_content_url", ""),
        "document_sha256": document.get("sha256", ""),
        "document_content_length": document.get("content_length", 0),
        "retrieved_at": document.get("retrieved_at", ""),
        "active_officer_count": officers.get("active_officers", 0),
    }


def _semantic_values(
    *, client_name: str, opportunity_reference: str, profile: dict, officers: dict, document: dict
) -> dict[str, dict[str, str]]:
    filing = document["filing"]
    officer_names = [item.get("name", "") for item in officers.get("officers", []) if item.get("name")]
    provenance = _source_provenance(profile, document, officers)
    common = {
        "client_name": client_name,
        "opportunity_reference": opportunity_reference,
        "legal_name": profile.get("company_name", ""),
        "company_number": profile.get("company_number", ""),
        "company_status": profile.get("company_status", ""),
        "source_checked_at": document.get("retrieved_at", ""),
        "source_url": profile.get("source_url", ""),
    }
    return {
        "car": common,
        "entity": {
            **common,
            "company_type": profile.get("company_type", ""),
            "jurisdiction": profile.get("jurisdiction", ""),
            "date_of_creation": profile.get("date_of_creation", ""),
            "registered_address": profile.get("registered_address", ""),
            "sic_codes": profile.get("sic_codes", []),
            "accounts_reference_date": profile.get("accounts_reference_date", ""),
            "last_accounts_made_up_to": profile.get("last_accounts_made_up_to", ""),
            "officer_count": officers.get("active_officers", 0),
            "officer_names": officer_names,
        },
        "financial_profile": {
            **common,
            "period_end": profile.get("last_accounts_made_up_to", ""),
            "accounts_type": profile.get("last_accounts_type", ""),
            "filing_date": filing.get("date", ""),
            "filing_type": filing.get("type", ""),
            "filing_transaction_id": filing.get("transaction_id", ""),
            "document_id": document.get("document_id", ""),
            "source_metadata_url": document.get("source_metadata_url", ""),
            "source_content_url": document.get("source_content_url", ""),
            "document_filename": document.get("filename", ""),
            "document_sha256": document.get("sha256", ""),
            "document_content_length": document.get("content_length", 0),
            "document_retrieved_at": document.get("retrieved_at", ""),
            "source_provenance": provenance,
        },
    }


def _mapped_fields(sheet: dict, values: dict[str, Any]) -> dict[str, str]:
    columns = sheet.get("columns", {})
    return {
        str(columns[name]): _string(value)
        for name, value in values.items()
        if columns.get(name) and value not in (None, "", [])
    }


def _row_semantic(record: dict, sheet: dict, field: str) -> str:
    column_id = str(sheet.get("columns", {}).get(field, ""))
    return str(record.get("columns", {}).get(column_id, ""))


def _matches(record: dict, sheet: dict, desired: dict, match_fields: list[str]) -> bool:
    for field in match_fields:
        actual = _row_semantic(record, sheet, field)
        expected = desired.get(field, "")
        normaliser = _normalise_number if field == "company_number" else _normalise_text
        if normaliser(actual) != normaliser(expected):
            return False
    return True


def _material_hash(plan: dict) -> str:
    stable_actions = []
    for action in plan.get("actions", []):
        column_map = action.get("column_map", {})
        ignored_ids = {
            str(column_map.get(name, ""))
            for name in (*_VOLATILE_FIELDS, "source_provenance")
            if column_map.get(name)
        }
        stable_actions.append(
            {
                "kind": action.get("kind"),
                "sheet": action.get("sheet"),
                "isheet_id": action.get("isheet_id"),
                "item_id": action.get("item_id"),
                "folder_id": action.get("folder_id"),
                "filename": action.get("filename"),
                "existing_file_id": action.get("existing_file_id"),
                "document_id": action.get("document_id"),
                "filing_transaction_id": action.get("filing_transaction_id"),
                "sha256": action.get("sha256"),
                "content_length": action.get("content_length"),
                "fields": {
                    key: value
                    for key, value in action.get("fields", {}).items()
                    if key not in ignored_ids
                },
                "match_fields": action.get("match_fields", []),
            }
        )
    material = {
        "classification": plan.get("classification"),
        "company_number": plan.get("profile", {}).get("company_number"),
        "legal_name": plan.get("profile", {}).get("company_name"),
        "actions": stable_actions,
        "safety": plan.get("safety", {}),
    }
    raw = json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _readiness(public_status: str, highq_status: str) -> dict:
    downstream = [
        "independence_and_conflicts",
        "kyc_aml_and_client_acceptance",
        "discovery_and_service_scoping",
        "fee_estimate_and_commercial_approval",
        "proposal_and_engagement_document_automation",
        "client_approval_and_signature",
        "detailed_setup_planning",
        "highq_workspace_provisioning",
        "onesource_provisioning",
        "pbc_and_evidence_collection",
        "data_onboarding_and_professional_confirmation",
        "delivery_handoff",
    ]
    return {
        "read_only": True,
        "overall": "not_ready_for_acceptance_or_delivery",
        "public_entity_enrichment": public_status,
        "highq_factual_reconciliation": highq_status,
        "professional_completion_claimed": False,
        "onesource_provisioning_authorized": False,
        "client_visible_publication_authorized": False,
        "downstream_gates": [
            {"id": gate, "status": "not_assessed", "evidence": []}
            for gate in downstream
        ],
        "boundary": (
            "Companies House and HighQ factual evidence do not complete professional conflicts, "
            "independence, KYC, AML, sanctions, PEP, adverse-media or client-acceptance gates."
        ),
    }


async def _upload_accounts(module: Any, folder_id: int, document: dict) -> dict:
    cfg = module._cfg()
    provenance = _source_provenance(document["profile"], document, document["officers"])
    version_note = json.dumps(provenance, sort_keys=True, separators=(",", ":"))
    try:
        async with module.httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{cfg['base']}/api/1/files/content",
                params={"parentfolderid": int(folder_id), "overrideduplicate": "false"},
                headers=module._auth_header(),
                files={
                    "file": (
                        document["filename"],
                        document["content"],
                        document["content_type"],
                    )
                },
                data={
                    "filename": document["filename"],
                    "versionnote": version_note,
                    "notification": "false",
                },
            )
        if response.status_code in (401, 403):
            raise module._PermDenied("files/content", response.status_code, response.text[:200])
        if not response.is_success:
            return {
                "success": False,
                "error": "highq_accounts_upload_failed",
                "http_status": response.status_code,
                "detail": response.text[:2000],
            }
        return {"success": True, "http_status": response.status_code}
    except module._PermDenied as exc:
        return exc.payload
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def install_highq_opportunity_enrichment(module: Any, companies_house_module: Any) -> None:
    async def _build_plan(
        company_name: str = "",
        registration_number: str = "",
        client_name: str = "",
        opportunity_reference: str = "",
        *,
        include_binary: bool = False,
    ) -> dict:
        config = _highq_config()
        mapping_errors = _validate_mapping(config)
        if mapping_errors:
            return {
                "status": "blocked_configuration",
                "classification": "conflict",
                "write_executed": False,
                "exceptions": mapping_errors,
                "proposed_write": None,
                "readiness": _readiness("not_started", "blocked"),
            }

        resolution = await companies_house_module.ch_resolve_company(
            company_name=company_name or None,
            registration_number=registration_number or None,
        )
        if not resolution.get("resolved"):
            return {
                "status": "blocked_resolution",
                "classification": "conflict" if resolution.get("status") == "ambiguous" else "new",
                "write_executed": False,
                "resolution": resolution,
                "exceptions": [{"code": resolution.get("error", "company_resolution_failed")}],
                "proposed_write": None,
                "readiness": _readiness("blocked", "not_started"),
            }

        profile = resolution["profile"]
        officers, accounts_document = await asyncio.gather(
            companies_house_module.ch_get_officers(profile["company_number"]),
            companies_house_module.ch_download_latest_accounts(profile["company_number"]),
        )
        exceptions = []
        if officers.get("error"):
            exceptions.append({"code": "officers_unavailable", "detail": officers["error"]})
        if not accounts_document.get("success"):
            exceptions.append(
                {
                    "code": accounts_document.get("error", "latest_accounts_unavailable"),
                    "detail": {key: value for key, value in accounts_document.items() if key != "content"},
                }
            )
        if exceptions:
            return {
                "status": "blocked_enrichment",
                "classification": "conflict",
                "write_executed": False,
                "resolution": resolution,
                "exceptions": exceptions,
                "proposed_write": None,
                "readiness": _readiness("blocked", "not_started"),
            }

        resolved_client_name = str(client_name or profile["company_name"]).strip()
        values = _semantic_values(
            client_name=resolved_client_name,
            opportunity_reference=opportunity_reference,
            profile=profile,
            officers=officers,
            document=accounts_document,
        )
        sheets = config["sheets"]
        row_results = await asyncio.gather(
            *(module._fetch_isheet_all_pages(int(sheets[name]["isheet_id"])) for name in _SHEETS)
        )
        folder_result = await module.highq_list_folder_items(int(config["accounts_folder_id"]))
        if not folder_result.get("success"):
            return {
                "status": "blocked_highq_read",
                "classification": "conflict",
                "write_executed": False,
                "resolution": resolution,
                "exceptions": [{"code": "accounts_folder_read_failed", "detail": folder_result}],
                "proposed_write": None,
                "readiness": _readiness("complete", "blocked"),
            }

        records = dict(zip(_SHEETS, row_results))
        car = sheets["car"]
        entity = sheets["entity"]
        car_matches = [
            item for item in records["car"]
            if _normalise_text(_row_semantic(item, car, "client_name")) == _normalise_text(resolved_client_name)
        ]
        entity_by_number = [
            item for item in records["entity"]
            if _normalise_number(_row_semantic(item, entity, "company_number")) == _normalise_number(profile["company_number"])
        ]
        entity_name_collisions = [
            item for item in records["entity"]
            if _normalise_text(_row_semantic(item, entity, "legal_name")) == _normalise_text(profile["company_name"])
            and _normalise_number(_row_semantic(item, entity, "company_number")) != _normalise_number(profile["company_number"])
        ]
        if len(car_matches) > 1 or len(entity_by_number) > 1 or entity_name_collisions or (entity_by_number and not car_matches):
            conflicts = []
            if len(car_matches) > 1:
                conflicts.append({"code": "duplicate_client_group", "count": len(car_matches)})
            if len(entity_by_number) > 1:
                conflicts.append({"code": "duplicate_company_number", "count": len(entity_by_number)})
            if entity_name_collisions:
                conflicts.append({"code": "legal_name_registration_conflict", "count": len(entity_name_collisions)})
            if entity_by_number and not car_matches:
                conflicts.append({"code": "orphan_entity_requires_group_confirmation"})
            return {
                "status": "blocked_conflict",
                "classification": "conflict",
                "write_executed": False,
                "resolution": resolution,
                "exceptions": conflicts,
                "proposed_write": None,
                "readiness": _readiness("complete", "blocked"),
            }

        classification = (
            "new" if not car_matches and not entity_by_number
            else "new_entity" if car_matches and not entity_by_number
            else "refresh"
        )
        actions: list[dict] = []
        for name in _SHEETS:
            sheet = sheets[name]
            desired_semantic = values[name]
            matches = [
                record for record in records[name]
                if _matches(record, sheet, desired_semantic, sheet["match_fields"])
            ]
            if len(matches) > 1:
                return {
                    "status": "blocked_conflict",
                    "classification": "conflict",
                    "write_executed": False,
                    "resolution": resolution,
                    "exceptions": [{"code": "duplicate_sheet_key", "sheet": name, "count": len(matches)}],
                    "proposed_write": None,
                    "readiness": _readiness("complete", "blocked"),
                }
            fields = _mapped_fields(sheet, desired_semantic)
            existing = matches[0] if matches else None
            changed = {
                column: value
                for column, value in fields.items()
                if not existing or str(existing.get("columns", {}).get(column, "")) != value
            }
            if existing:
                ignored_ids = {
                    str(sheet.get("columns", {}).get(field, ""))
                    for field in (*_VOLATILE_FIELDS, "source_provenance")
                    if sheet.get("columns", {}).get(field)
                }
                material_changed = {key: value for key, value in changed.items() if key not in ignored_ids}
                changed = changed if material_changed else {}
            if name == "car" and existing:
                # A CAR row represents the confirmed client group.  A subsidiary/entity
                # enrichment must never overwrite the group's legal identity fields.
                changed = {}
            actions.append(
                {
                    "kind": "create_isheet_row" if existing is None else ("update_isheet_row" if changed else "adopt_isheet_row"),
                    "sheet": name,
                    "isheet_id": int(sheet["isheet_id"]),
                    "item_id": str(existing.get("item_id", "")) if existing else "",
                    "fields": changed if existing else fields,
                    "semantic_fields": desired_semantic,
                    "column_map": sheet.get("columns", {}),
                    "match_fields": sheet["match_fields"],
                }
            )

        filename = accounts_document["filename"]
        file_matches = [item for item in _folder_files(folder_result) if _normalise_text(item["name"]) == _normalise_text(filename)]
        if len(file_matches) > 1:
            return {
                "status": "blocked_conflict",
                "classification": "conflict",
                "write_executed": False,
                "resolution": resolution,
                "exceptions": [{"code": "duplicate_accounts_document", "filename": filename, "count": len(file_matches)}],
                "proposed_write": None,
                "readiness": _readiness("complete", "blocked"),
            }
        if file_matches:
            existing_info = await module.highq_get_document_info(file_matches[0]["id"])
            if not _document_info_has_hash(existing_info, accounts_document["sha256"]):
                return {
                    "status": "blocked_conflict",
                    "classification": "conflict",
                    "write_executed": False,
                    "resolution": resolution,
                    "exceptions": [
                        {
                            "code": "accounts_document_provenance_unverified",
                            "filename": filename,
                            "file_id": file_matches[0]["id"],
                        }
                    ],
                    "proposed_write": None,
                    "readiness": _readiness("complete", "blocked"),
                }
        actions.insert(
            0,
            {
                "kind": "adopt_accounts_document" if file_matches else "upload_accounts_document",
                "folder_id": int(config["accounts_folder_id"]),
                "filename": filename,
                "existing_file_id": file_matches[0]["id"] if file_matches else "",
                "document_id": accounts_document["document_id"],
                "filing_transaction_id": accounts_document["filing"].get("transaction_id", ""),
                "sha256": accounts_document["sha256"],
                "content_length": accounts_document["content_length"],
            },
        )
        write_actions = [action for action in actions if action["kind"] not in {"adopt_accounts_document", "adopt_isheet_row"}]
        plan = {
            "status": "ready_for_approval" if write_actions else "no_changes_required",
            "classification": classification,
            "write_executed": False,
            "resolution": {
                key: value for key, value in resolution.items() if key != "profile"
            },
            "profile": profile,
            "officers": officers,
            "latest_accounts": {key: value for key, value in accounts_document.items() if key != "content"},
            "actions": actions,
            "exceptions": [],
            "safety": {
                "no_onesource_provisioning": True,
                "no_client_visible_publication": True,
                "no_professional_acceptance_claim": True,
                "duplicate_handling": "fail_closed",
            },
            "readiness": _readiness("complete", "pending" if write_actions else "verified"),
        }
        plan_hash = _material_hash(plan)
        plan["plan_hash"] = plan_hash
        plan["proposed_write"] = (
            {
                "tool": "highq_apply_opportunity_enrichment",
                "arguments": {
                    "company_name": company_name,
                    "registration_number": registration_number,
                    "client_name": client_name,
                    "opportunity_reference": opportunity_reference,
                    "expected_plan_hash": plan_hash,
                },
                "summary": f"{len(write_actions)} factual HighQ change(s); no ONESOURCE or client-visible action",
            }
            if write_actions
            else None
        )
        if include_binary:
            accounts_document["profile"] = profile
            accounts_document["officers"] = officers
            plan["_binary_document"] = accounts_document
        return plan

    async def highq_plan_opportunity_enrichment(
        company_name: str = "",
        registration_number: str = "",
        client_name: str = "",
        opportunity_reference: str = "",
    ) -> dict:
        return await _build_plan(
            company_name,
            registration_number,
            client_name,
            opportunity_reference,
        )

    async def highq_apply_opportunity_enrichment(
        expected_plan_hash: str,
        company_name: str = "",
        registration_number: str = "",
        client_name: str = "",
        opportunity_reference: str = "",
    ) -> dict:
        plan = await _build_plan(
            company_name,
            registration_number,
            client_name,
            opportunity_reference,
            include_binary=True,
        )
        if plan.get("status") not in {"ready_for_approval", "no_changes_required"}:
            plan.pop("_binary_document", None)
            return {**plan, "status": "conflict_before_write", "write_attempted": False}
        if plan.get("plan_hash") != expected_plan_hash:
            plan.pop("_binary_document", None)
            return {
                "success": False,
                "status": "conflict_before_write",
                "write_attempted": False,
                "expected_plan_hash": expected_plan_hash,
                "actual_plan_hash": plan.get("plan_hash"),
                "classification": "conflict",
                "readiness": _readiness("complete", "blocked"),
            }
        if plan["status"] == "no_changes_required":
            plan.pop("_binary_document", None)
            return {**plan, "success": True, "write_attempted": False, "readiness": _readiness("complete", "verified")}

        document = plan.pop("_binary_document")
        results: list[dict] = []
        file_id = ""
        document_verified = False
        for action in plan["actions"]:
            kind = action["kind"]
            if kind == "adopt_accounts_document":
                file_id = action["existing_file_id"]
                info = await module.highq_get_document_info(file_id)
                document_verified = _document_info_has_hash(info, action["sha256"])
                results.append({"kind": kind, "success": document_verified, "write_attempted": False, "file_id": file_id, "verification": info})
                continue
            if kind == "upload_accounts_document":
                result = await _upload_accounts(module, action["folder_id"], document)
                if result.get("success"):
                    readback = await module.highq_list_folder_items(action["folder_id"])
                    matches = [
                        item for item in _folder_files(readback)
                        if _normalise_text(item["name"]) == _normalise_text(action["filename"])
                    ]
                    if len(matches) == 1:
                        file_id = matches[0]["id"]
                        info = await module.highq_get_document_info(file_id)
                        document_verified = bool(info.get("success"))
                        result.update({"verified": document_verified, "file_id": file_id, "document_info": info})
                        if not document_verified:
                            result.update({"success": False, "error": "accounts_document_info_readback_failed"})
                    else:
                        result.update({"success": False, "verified": False, "error": "accounts_document_readback_failed"})
                results.append({"kind": kind, "write_attempted": True, **result})
                continue
            if kind == "adopt_isheet_row":
                results.append({"kind": kind, "sheet": action["sheet"], "success": True, "write_attempted": False})
                continue

            if action["sheet"] == "financial_profile" and not document_verified:
                results.append(
                    {
                        "kind": kind,
                        "sheet": action["sheet"],
                        "success": False,
                        "write_attempted": False,
                        "error": "accounts_document_dependency_failed",
                    }
                )
                continue

            fields = dict(action["fields"])
            highq_file_column = action.get("column_map", {}).get("highq_file_id")
            if action["sheet"] == "financial_profile" and highq_file_column and file_id:
                fields[str(highq_file_column)] = file_id
            if kind == "create_isheet_row":
                result = await module.hq_add_isheet_row(action["isheet_id"], fields)
            else:
                result = await module.highq_update_isheet_item(action["isheet_id"], action["item_id"], fields)
            verification = {"verified": False}
            if result.get("success"):
                records = await module._fetch_isheet_all_pages(action["isheet_id"])
                desired = action["semantic_fields"]
                sheet = {
                    "columns": action["column_map"],
                    "match_fields": action["match_fields"],
                }
                matches = [item for item in records if _matches(item, sheet, desired, action["match_fields"])]
                expected_fields = dict(fields)
                verification = {
                    "verified": len(matches) == 1 and all(
                        str(matches[0].get("columns", {}).get(column, "")) == value
                        for column, value in expected_fields.items()
                    ),
                    "match_count": len(matches),
                }
                if not verification["verified"]:
                    result = {**result, "success": False, "error": "isheet_readback_failed"}
            results.append(
                {
                    "kind": kind,
                    "sheet": action["sheet"],
                    "write_attempted": True,
                    **result,
                    "verification": verification,
                }
            )

        failed = [item for item in results if not item.get("success")]
        return {
            "success": not failed,
            "status": "completed" if not failed else "partial_failure",
            "classification": plan["classification"],
            "plan_hash": plan["plan_hash"],
            "write_attempted": any(item.get("write_attempted") for item in results),
            "results": results,
            "failed": failed,
            "latest_accounts": plan["latest_accounts"],
            "readiness": _readiness("complete", "verified" if not failed else "partial_failure"),
            "excluded_actions": ["onesource_provisioning", "client_visible_publication"],
        }

    functions = {
        "highq_plan_opportunity_enrichment": highq_plan_opportunity_enrichment,
        "highq_apply_opportunity_enrichment": highq_apply_opportunity_enrichment,
    }
    for name, function in functions.items():
        setattr(module, name, function)
        module.HANDLERS[name] = lambda args, function=function: function(**args)

    identity_properties = {
        "company_name": {"type": "string", "description": "Registered or trading name. Supply this OR registration_number, never both."},
        "registration_number": {"type": "string", "description": "UK Companies House number. Supply this OR company_name, never both."},
        "client_name": {"type": "string", "description": "Confirmed HighQ client-group name; defaults to the resolved legal name."},
        "opportunity_reference": {"type": "string", "description": "Optional HighQ opportunity/source reference retained as factual provenance."},
    }
    tools = [
        {
            "name": "highq_plan_opportunity_enrichment",
            "description": (
                "Read-only first Prospect-to-Delivery slice. Resolve a company name OR UK registration number fail-closed, "
                "retrieve Companies House profile/officers and the actual latest accounts PDF, hash it, reconcile factual "
                "CAR/entity/financial-profile rows and the evidence folder, classify new/new_entity/refresh/conflict, and "
                "return an exact HighQ plan plus explicit uncompleted acceptance/setup gates. Makes no writes."
            ),
            "input_schema": {"type": "object", "properties": identity_properties, "required": []},
            "authorization": {
                "risk": "read_only",
                "classification_source": "prospect-to-delivery:first_slice_read_only_plan",
            },
        },
        {
            "name": "highq_apply_opportunity_enrichment",
            "description": (
                "Apply one approved, unchanged factual HighQ opportunity-enrichment plan: preserve the actual Companies House "
                "accounts PDF with provenance and reconcile CAR/entity/financial-profile rows idempotently with readback. "
                "Never provisions ONESOURCE, publishes client-visible requests, or claims conflicts/KYC/AML completion."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    **identity_properties,
                    "expected_plan_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                },
                "required": ["expected_plan_hash"],
            },
            "authorization": {
                "risk": "write",
                "classification_source": "prospect-to-delivery:approved_highq_factual_reconciliation_batch",
            },
        },
    ]
    by_name = {tool.get("name"): tool for tool in module.TOOLS}
    for tool in tools:
        if tool["name"] in by_name:
            by_name[tool["name"]].clear()
            by_name[tool["name"]].update(tool)
        else:
            module.TOOLS.append(tool)
