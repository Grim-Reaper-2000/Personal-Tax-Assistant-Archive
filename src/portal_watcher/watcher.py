"""Archive ingestion, live watch orchestration, and report generation."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .client import (
    CONTENT_BASE,
    DEFAULT_PRODUCTS,
    PORTAL_BASE,
    PublicPortalClient,
    PublicPortalError,
    collect_reference_ids,
    expand_reference_records,
    parse_openapi,
)
from .semantic import build_signature, semantic_diff
from .mcp import extract_mcp_document_facts


SCHEMA_VERSION = 1


def ingest_extraction(
    extraction_root: Path,
    baseline_dir: Path,
    *,
    zip_path: Path | None = None,
) -> dict[str, Any]:
    """Verify a public extraction and emit a raw-free normalized baseline."""

    source_manifest = _read_json(extraction_root / "manifest.json")
    rows = source_manifest.get("entries") or []
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["apiPageId"]].append(row)

    signatures: dict[str, Any] = {}
    entries: list[dict[str, Any]] = []
    verified = 0
    for api_page_id, api_rows in sorted(grouped.items()):
        first = api_rows[0]
        retrieved_rows = sorted(
            (row for row in api_rows if row.get("retrievalStatus") == "retrieved"),
            key=lambda row: str(row.get("file") or ""),
        )
        specs: list[dict[str, Any]] = []
        ordinal_by_reference: dict[str, int] = defaultdict(int)
        for row in retrieved_rows:
            relative_file = Path(row["file"])
            source_file = extraction_root / relative_file
            digest = _sha256_bytes(source_file.read_bytes())
            if digest != row.get("sha256"):
                raise ValueError(f"SHA-256 mismatch for {relative_file.as_posix()}")
            spec = _read_json(source_file)
            reference_id = str(row.get("referenceId") or "unknown")
            ordinal_by_reference[reference_id] += 1
            ordinal = ordinal_by_reference[reference_id]
            descriptor = _spec_descriptor(
                api_page_id=api_page_id,
                reference_id=reference_id,
                source_record_id=None,
                ordinal=ordinal,
                spec=spec,
                sha256=digest,
                original_file=relative_file.as_posix(),
            )
            specs.append(descriptor)
            signatures[descriptor["specKey"]] = build_signature(spec)
            verified += 1

        references = sorted(
            {
                str(row["referenceId"])
                for row in api_rows
                if row.get("referenceId")
            }
        )
        unavailable = [row for row in api_rows if row.get("retrievalStatus") != "retrieved"]
        status = "retrieved" if specs else str(first.get("retrievalStatus") or "not-retrieved")
        reason = "" if specs else str((unavailable[0] if unavailable else first).get("reason") or "")
        entries.append(
            {
                "apiPageId": api_page_id,
                "catalogTitle": first.get("catalogTitle") or api_page_id,
                "products": sorted({str(row.get("product") or "") for row in api_rows if row.get("product")}),
                "apiPageUrl": first.get("apiPageUrl") or f"{PORTAL_BASE}/pages/api-catalog/{api_page_id}",
                "metadataUrl": first.get("metadataUrl") or f"{CONTENT_BASE}/strapi/apis/{api_page_id}?status=published",
                "referenceIds": references,
                "retrievalStatus": status,
                "reason": reason,
                "specifications": specs,
            }
        )

    generated_at = source_manifest.get("summary", {}).get("generatedAt") or _utc_now()
    baseline = {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": generated_at,
        "source": "completed public Developer Portal extraction",
        "scope": {
            "products": sorted(
                {
                    product
                    for entry in entries
                    for product in entry.get("products", [])
                }
            ),
            "catalogUrls": source_manifest.get("summary", {}).get("catalogUrls", {}),
        },
        "entries": entries,
    }
    zip_digest = _sha256_bytes(zip_path.read_bytes()) if zip_path and zip_path.exists() else None
    provenance = {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": generated_at,
        "extractionDirectoryName": extraction_root.name,
        "sourceManifestSha256": _sha256_bytes((extraction_root / "manifest.json").read_bytes()),
        "sourceCsvSha256": _sha256_bytes((extraction_root / "manifest.csv").read_bytes()),
        "sourceReadmeSha256": _sha256_bytes((extraction_root / "README.md").read_bytes()),
        "zipFileName": zip_path.name if zip_path else None,
        "zipSha256": zip_digest,
        "catalogEntryCount": len(entries),
        "verifiedSpecificationCount": verified,
        "rawSpecificationsCommitted": False,
    }
    baseline_dir.mkdir(parents=True, exist_ok=True)
    _write_json(baseline_dir / "manifest.json", baseline)
    _write_json_compact(baseline_dir / "semantic-signatures.json", signatures)
    _write_json(baseline_dir / "archive-provenance.json", provenance)
    return provenance


def run_watch(
    *,
    baseline_dir: Path,
    state_dir: Path,
    report_dir: Path,
    products: Iterable[str] = DEFAULT_PRODUCTS,
    client: PublicPortalClient | None = None,
    discovered_catalog: list[dict[str, Any]] | None = None,
    discovered_mcp_catalog: list[dict[str, Any]] | None = None,
    workflow_registry: dict[str, Any] | None = None,
    planner_registry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run one complete watch, preserving raw versions only in ignored state."""

    client = client or PublicPortalClient()
    state_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    previous_manifest_path = state_dir / "manifest.json"
    previous_signatures_path = state_dir / "semantic-signatures.json"
    previous_manifest = _read_json(
        previous_manifest_path if previous_manifest_path.exists() else baseline_dir / "manifest.json"
    )
    previous_signatures = _read_json(
        previous_signatures_path
        if previous_signatures_path.exists()
        else baseline_dir / "semantic-signatures.json"
    )

    catalog = discovered_catalog if discovered_catalog is not None else client.discover_catalog(products)
    current_entries: list[dict[str, Any]] = []
    current_signatures: dict[str, Any] = {}
    for catalog_entry in catalog:
        current_entries.append(
            _retrieve_entry(catalog_entry, client, state_dir, current_signatures)
        )

    if discovered_mcp_catalog is not None:
        mcp_catalog = discovered_mcp_catalog
    elif hasattr(client, "discover_mcp_catalog"):
        mcp_catalog = client.discover_mcp_catalog(products)
    else:
        mcp_catalog = []
    current_mcp_sources = [
        _retrieve_mcp_source(item, client, state_dir) for item in mcp_catalog
    ]

    current_manifest = {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": _utc_now(),
        "source": "live public Developer Portal watch",
        "scope": {"products": sorted(set(products))},
        "entries": sorted(current_entries, key=lambda item: item["apiPageId"].lower()),
        "mcpSources": sorted(
            current_mcp_sources, key=lambda item: item["sourceId"].lower()
        ),
    }
    report = compare_snapshots(
        previous_manifest,
        current_manifest,
        previous_signatures,
        current_signatures,
    )
    if workflow_registry is not None:
        from .workflow import assess_watcher_impact

        report["workflowImpact"] = assess_watcher_impact(report, workflow_registry)
        if planner_registry is not None:
            from .planner import assess_planner_impact

            report["plannerImpact"] = assess_planner_impact(
                report["workflowImpact"], planner_registry
            )
    _write_json(state_dir / "manifest.json", current_manifest)
    _write_json(state_dir / "semantic-signatures.json", current_signatures)
    _write_json(report_dir / "report.json", report)
    (report_dir / "report.md").write_text(render_markdown(report), encoding="utf-8")
    return report


def compare_snapshots(
    previous: dict[str, Any],
    current: dict[str, Any],
    previous_signatures: dict[str, Any],
    current_signatures: dict[str, Any],
) -> dict[str, Any]:
    """Compare two watcher snapshots without making network requests."""

    catalog_changes: list[dict[str, Any]] = []
    spec_changes: list[dict[str, Any]] = []
    semantic_changes: list[dict[str, Any]] = []
    mcp_changes: list[dict[str, Any]] = []
    old_entries = {entry["apiPageId"]: entry for entry in previous.get("entries", [])}
    new_entries = {entry["apiPageId"]: entry for entry in current.get("entries", [])}
    old_mcp = {entry["sourceId"]: entry for entry in previous.get("mcpSources", [])}
    new_mcp = {entry["sourceId"]: entry for entry in current.get("mcpSources", [])}

    for source_id in sorted(set(old_mcp) - set(new_mcp)):
        mcp_changes.append(_event("mcp_source_removed", source_id, old_mcp[source_id], None))
    for source_id in sorted(set(new_mcp) - set(old_mcp)):
        mcp_changes.append(_event("mcp_source_added", source_id, None, new_mcp[source_id]))
    for source_id in sorted(set(old_mcp).intersection(new_mcp)):
        before = old_mcp[source_id]
        after = new_mcp[source_id]
        if before.get("retrievalStatus") != after.get("retrievalStatus"):
            mcp_changes.append(
                _event(
                    "mcp_access_status_changed",
                    source_id,
                    before.get("retrievalStatus"),
                    after.get("retrievalStatus"),
                )
            )
        if before.get("httpStatus") != after.get("httpStatus"):
            mcp_changes.append(
                _event(
                    "mcp_http_status_changed",
                    source_id,
                    before.get("httpStatus"),
                    after.get("httpStatus"),
                )
            )
        if before.get("contentSha256") != after.get("contentSha256") and (
            before.get("contentSha256") or after.get("contentSha256")
        ):
            mcp_changes.append(
                _event(
                    "mcp_content_hash_changed",
                    source_id,
                    before.get("contentSha256"),
                    after.get("contentSha256"),
                )
            )
        if before.get("catalogFingerprint") != after.get("catalogFingerprint"):
            mcp_changes.append(
                _event(
                    "mcp_catalog_metadata_changed",
                    source_id,
                    before.get("catalogFingerprint"),
                    after.get("catalogFingerprint"),
                )
            )

    for api_id in sorted(set(old_entries) - set(new_entries)):
        catalog_changes.append(_event("catalog_entry_removed", api_id, old_entries[api_id], None))
    for api_id in sorted(set(new_entries) - set(old_entries)):
        catalog_changes.append(_event("catalog_entry_added", api_id, None, new_entries[api_id]))
    for api_id in sorted(set(old_entries).intersection(new_entries)):
        before = old_entries[api_id]
        after = new_entries[api_id]
        old_refs = set(before.get("referenceIds") or [])
        new_refs = set(after.get("referenceIds") or [])
        for reference_id in sorted(new_refs - old_refs):
            catalog_changes.append(
                _event("api_reference_exposed", f"{api_id}:{reference_id}", None, reference_id)
            )
        for reference_id in sorted(old_refs - new_refs):
            catalog_changes.append(
                _event("api_reference_removed", f"{api_id}:{reference_id}", reference_id, None)
            )
        old_status = before.get("retrievalStatus")
        new_status = after.get("retrievalStatus")
        if old_status != new_status:
            category = (
                "previously_unavailable_now_public"
                if old_status != "retrieved" and new_status == "retrieved"
                else "availability_status_changed"
            )
            catalog_changes.append(_event(category, api_id, old_status, new_status))

    old_specs = _spec_map(previous)
    new_specs = _spec_map(current)
    for key in sorted(set(old_specs) - set(new_specs)):
        spec_changes.append(_event("published_spec_removed", key, old_specs[key], None))
    for key in sorted(set(new_specs) - set(old_specs)):
        spec_changes.append(_event("published_spec_added", key, None, new_specs[key]))
    compared_pairs: set[tuple[str, str]] = set()
    for key in sorted(set(old_specs).intersection(new_specs)):
        if old_specs[key].get("sha256") == new_specs[key].get("sha256"):
            continue
        spec_changes.append(
            _event(
                "spec_hash_changed",
                key,
                old_specs[key].get("sha256"),
                new_specs[key].get("sha256"),
            )
        )
        if key in previous_signatures and key in current_signatures:
            compared_pairs.add((key, key))
            semantic_changes.append(
                {
                    "beforeSpecKey": key,
                    "afterSpecKey": key,
                    **semantic_diff(previous_signatures[key], current_signatures[key]),
                }
            )

    old_families = _family_map(old_specs)
    new_families = _family_map(new_specs)
    for family in sorted(set(old_families).intersection(new_families)):
        removed = [key for key in old_families[family] if key not in new_specs]
        added = [key for key in new_families[family] if key not in old_specs]
        if len(removed) == 1 and len(added) == 1:
            pair = (removed[0], added[0])
            if pair not in compared_pairs and all(
                key in signatures
                for key, signatures in (
                    (pair[0], previous_signatures),
                    (pair[1], current_signatures),
                )
            ):
                semantic_changes.append(
                    {
                        "beforeSpecKey": pair[0],
                        "afterSpecKey": pair[1],
                        "versionTransition": True,
                        **semantic_diff(
                            previous_signatures[pair[0]], current_signatures[pair[1]]
                        ),
                    }
                )

    semantic_change_count = sum(item["changeCount"] for item in semantic_changes)
    breaking_change_count = sum(item["breakingChangeCount"] for item in semantic_changes)
    meaningful = bool(catalog_changes or spec_changes or semantic_change_count or mcp_changes)
    stable_payload = {
        "catalogChanges": catalog_changes,
        "specificationChanges": spec_changes,
        "semanticDiffs": semantic_changes,
        "mcpChanges": mcp_changes,
    }
    return {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": current.get("generatedAt") or _utc_now(),
        "meaningfulChanges": meaningful,
        "summary": {
            "catalogChangeCount": len(catalog_changes),
            "specificationChangeCount": len(spec_changes),
            "semanticChangeCount": semantic_change_count,
            "likelyBreakingChangeCount": breaking_change_count,
            "mcpChangeCount": len(mcp_changes),
            "currentCatalogEntryCount": len(new_entries),
            "currentSpecificationCount": len(new_specs),
            "currentMcpSourceCount": len(new_mcp),
        },
        **stable_payload,
        "changeFingerprint": _sha256_text(_canonical_json(stable_payload)),
    }


def render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Thomson Reuters public API and MCP watch",
        "",
        f"Generated: `{report['generatedAt']}`",
        "",
        f"Meaningful changes: **{'yes' if report['meaningfulChanges'] else 'no'}**",
        "",
        "| Signal | Count |",
        "|---|---:|",
        f"| Catalogue changes | {summary['catalogChangeCount']} |",
        f"| Specification changes | {summary['specificationChangeCount']} |",
        f"| Semantic changes | {summary['semanticChangeCount']} |",
        f"| Likely breaking changes | {summary['likelyBreakingChangeCount']} |",
        f"| MCP source changes | {summary['mcpChangeCount']} |",
        f"| Current catalogue entries | {summary['currentCatalogEntryCount']} |",
        f"| Current published specifications | {summary['currentSpecificationCount']} |",
        f"| Current MCP sources | {summary['currentMcpSourceCount']} |",
        "",
    ]
    for heading, key in (
        ("Catalogue changes", "catalogChanges"),
        ("Specification changes", "specificationChanges"),
        ("MCP source changes", "mcpChanges"),
    ):
        lines.extend([f"## {heading}", ""])
        events = report[key]
        if not events:
            lines.extend(["None.", ""])
        else:
            for event in events:
                lines.append(f"- `{event['category']}` — `{event['subject']}`")
            lines.append("")

    lines.extend(["## Semantic OpenAPI changes", ""])
    flattened = [
        (diff, change)
        for diff in report["semanticDiffs"]
        for change in diff["changes"]
    ]
    if not flattened:
        lines.extend(["None.", ""])
    else:
        for diff, change in flattened[:200]:
            marker = " **likely breaking**" if change["breaking"] else ""
            lines.append(
                f"- `{change['category']}` — `{change['subject']}`{marker} "
                f"(`{diff['beforeSpecKey']}` → `{diff['afterSpecKey']}`)"
            )
        if len(flattened) > 200:
            lines.append(f"- … {len(flattened) - 200} additional changes are in `report.json`.")
        lines.append("")
    if "workflowImpact" in report:
        impact = report["workflowImpact"]
        lines.extend(["## Workflow impact", ""])
        if not impact["impacted_workflows"]:
            lines.extend(["No registered workflows are linked to the changed specifications.", ""])
        else:
            lines.append(
                f"**{impact['impacted_workflow_count']} workflow(s) require review before reuse.**"
            )
            lines.append("")
            for item in impact["impacted_workflows"]:
                lines.append(
                    f"- `{item['workflow_id']}` - " + "; ".join(item["reasons"])
                )
        lines.append("")
    if "plannerImpact" in report:
        impact = report["plannerImpact"]
        lines.extend(["## Runtime-planner impact", ""])
        if not impact["impacted_planner_assets"]:
            lines.extend(["No planner intents or evaluations are linked to the changed workflows.", ""])
        else:
            lines.extend(
                [
                    f"**{impact['impacted_intent_profile_count']} intent profile(s) and "
                    f"{impact['impacted_evaluation_count']} evaluation(s) require review.**",
                    "",
                ]
            )
            for item in impact["impacted_planner_assets"]:
                lines.append(
                    f"- `{item['workflow_id']}` - profiles: "
                    + ", ".join(f"`{value}`" for value in item["intent_profile_ids"])
                    + "; evaluations: "
                    + ", ".join(f"`{value}`" for value in item["evaluation_ids"])
                )
            lines.append("")
    lines.extend(
        [
            "## Provenance and limitations",
            "",
            "This report uses only the public Developer Portal search, published "
            "metadata, public API-reference endpoints, and the credential-free search index's "
            "MCP publication records. It uses no Thomson Reuters credentials or internal endpoints. "
            "A 401, including from an MCP content endpoint marked SIGNED_IN_USERS, is recorded as "
            "access-restricted; authentication is not attempted.",
            "",
            f"Change fingerprint: `{report['changeFingerprint']}`",
            "",
        ]
    )
    return "\n".join(lines)


def write_csv_summary(report: dict[str, Any], target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["group", "category", "subject", "breaking"])
        writer.writeheader()
        for group, key in (
            ("catalog", "catalogChanges"),
            ("specification", "specificationChanges"),
            ("mcp", "mcpChanges"),
        ):
            for event in report[key]:
                writer.writerow(
                    {"group": group, "category": event["category"], "subject": event["subject"], "breaking": ""}
                )
        for diff in report["semanticDiffs"]:
            for change in diff["changes"]:
                writer.writerow(
                    {
                        "group": "semantic",
                        "category": change["category"],
                        "subject": change["subject"],
                        "breaking": str(change["breaking"]).lower(),
                    }
                )


def _retrieve_entry(
    catalog_entry: dict[str, Any],
    client: PublicPortalClient,
    state_dir: Path,
    signatures: dict[str, Any],
) -> dict[str, Any]:
    entry = {**catalog_entry, "referenceIds": [], "specifications": []}
    api_page_id = entry["apiPageId"]
    try:
        metadata = client.get_metadata(api_page_id)
        client.pause()
    except PublicPortalError as error:
        entry.update(
            retrievalStatus="not-retrieved",
            reason=f"Public metadata request failed: {error}",
        )
        return entry

    documents = metadata.get("Documents", {}) if isinstance(metadata, dict) else {}
    pages = metadata.get("pages", {}) if isinstance(metadata, dict) else {}
    resources = pages.get("Resources", {}) if isinstance(pages, dict) else {}
    legacy_reference_ids = collect_reference_ids(documents.get("API Reference"))
    catalog_reference_ids = collect_reference_ids(resources.get("API Reference"))
    reference_ids = sorted(set(legacy_reference_ids + catalog_reference_ids))
    entry["referenceIds"] = reference_ids
    if not reference_ids:
        entry.update(
            retrievalStatus="no-public-spec",
            reason="The published catalogue entry has no API Reference link.",
        )
        return entry

    failures: list[str] = []
    reference_transports = [
        (reference_id, "legacy_document")
        for reference_id in legacy_reference_ids
    ] + [
        (reference_id, "catalog_embedded")
        for reference_id in catalog_reference_ids
        if reference_id not in legacy_reference_ids
    ]
    for reference_id, reference_transport in reference_transports:
        try:
            if reference_transport == "catalog_embedded":
                records = expand_reference_records(
                    client.get_catalog_reference(reference_id)
                )
                reference_page_url = (
                    f"{PORTAL_BASE}/pages/api-catalog/{reference_id}/api-reference"
                )
                specification_source_url = (
                    f"{CONTENT_BASE}/strapi/{reference_id}/api-reference"
                )
            else:
                records = expand_reference_records(client.get_reference(reference_id))
                reference_page_url = (
                    f"{PORTAL_BASE}/pages/api-reference/{reference_id}"
                )
                specification_source_url = (
                    f"{CONTENT_BASE}/documents/api-reference/{reference_id}"
                )
            client.pause()
        except PublicPortalError as error:
            failures.append(f"{reference_id}: Public specification request failed: {error}")
            continue
        if not records:
            failures.append(f"{reference_id}: public API Reference returned no specification records")
            continue
        for ordinal, record in enumerate(records, start=1):
            try:
                spec = parse_openapi(record["payload"])
                canonical = _pretty_json(spec)
                digest = _sha256_text(canonical)
                descriptor = _spec_descriptor(
                    api_page_id=api_page_id,
                    reference_id=reference_id,
                    source_record_id=record.get("sourceRecordId"),
                    ordinal=ordinal,
                    spec=spec,
                    sha256=digest,
                    original_file=None,
                    reference_transport=reference_transport,
                    reference_page_url=reference_page_url,
                    specification_source_url=specification_source_url,
                )
                archive_path = (
                    state_dir
                    / "specs"
                    / _slug(api_page_id)
                    / _slug(reference_id)
                    / _slug(descriptor["apiVersion"])
                    / f"{digest}.json"
                )
                archive_io_path = _io_path(archive_path)
                archive_io_path.parent.mkdir(parents=True, exist_ok=True)
                if not archive_io_path.exists():
                    archive_io_path.write_text(canonical, encoding="utf-8")
                descriptor["localArchivePath"] = archive_path.relative_to(state_dir).as_posix()
                entry["specifications"].append(descriptor)
                signatures[descriptor["specKey"]] = build_signature(spec)
            except (ValueError, json.JSONDecodeError) as error:
                failures.append(f"{reference_id} record {ordinal}: invalid OpenAPI JSON ({error})")

    if entry["specifications"]:
        entry.update(retrievalStatus="retrieved", reason="; ".join(failures))
    else:
        entry.update(retrievalStatus="not-retrieved", reason="; ".join(failures))
    return entry


def _retrieve_mcp_source(
    catalog_entry: dict[str, Any],
    client: PublicPortalClient,
    state_dir: Path,
) -> dict[str, Any]:
    """Retrieve an MCP document when credential-free, retaining raw data only in ignored state."""

    stable_catalog = {
        key: catalog_entry.get(key)
        for key in (
            "sourceId",
            "sourceType",
            "title",
            "products",
            "description",
            "capabilities",
            "pageUrl",
            "contentUrl",
            "accessLevel",
            "searchPermanentId",
            "searchTransactionId",
            "searchIndexedAtEpochMs",
            "searchPublishedAtEpochMs",
        )
    }
    meaningful_catalog_fields = (
        "sourceId",
        "sourceType",
        "title",
        "products",
        "description",
        "capabilities",
        "pageUrl",
        "contentUrl",
        "accessLevel",
        "searchPermanentId",
    )
    entry = {
        **stable_catalog,
        "catalogFingerprint": _sha256_text(
            _canonical_json(
                {key: stable_catalog.get(key) for key in meaningful_catalog_fields}
            )
        ),
        "catalogFingerprintScope": list(meaningful_catalog_fields),
        "contentSha256": None,
        "extractedFacts": None,
        "httpStatus": None,
    }
    try:
        document = client.get_mcp_metadata(str(entry["sourceId"]))
        client.pause()
    except PublicPortalError as error:
        entry.update(
            retrievalStatus="catalog-metadata-only",
            reason=f"Public MCP content request failed: {error}",
            httpStatus=error.status,
        )
        return entry
    canonical = _pretty_json(document)
    digest = _sha256_text(canonical)
    archive_path = state_dir / "mcp" / _slug(str(entry["sourceId"])) / f"{digest}.json"
    archive_io_path = _io_path(archive_path)
    archive_io_path.parent.mkdir(parents=True, exist_ok=True)
    if not archive_io_path.exists():
        archive_io_path.write_text(canonical, encoding="utf-8")
    entry.update(
        retrievalStatus="retrieved",
        reason="",
        httpStatus=200,
        contentSha256=digest,
        localArchivePath=archive_path.relative_to(state_dir).as_posix(),
        extractedFacts=extract_mcp_document_facts(document),
    )
    return entry


def _spec_descriptor(
    *,
    api_page_id: str,
    reference_id: str,
    source_record_id: Any,
    ordinal: int,
    spec: dict[str, Any],
    sha256: str,
    original_file: str | None,
    reference_transport: str = "legacy_document",
    reference_page_url: str | None = None,
    specification_source_url: str | None = None,
) -> dict[str, Any]:
    info = spec.get("info") or {}
    version = str(info.get("version") or "unknown")
    title = str(info.get("title") or "unknown")
    # The original extraction did not retain the portal's documentId. Ordinal is
    # therefore the cross-baseline identity; sourceRecordId is retained as extra
    # provenance for all subsequent live runs.
    record_identity = f"ordinal-{ordinal}"
    family_key = "|".join((api_page_id, reference_id, record_identity))
    spec_key = "|".join((family_key, version, title))
    return {
        "specKey": spec_key,
        "specFamilyKey": family_key,
        "apiPageId": api_page_id,
        "referenceId": reference_id,
        "sourceRecordId": source_record_id,
        "recordOrdinal": ordinal,
        "specType": "OpenAPI" if spec.get("openapi") else "Swagger" if spec.get("swagger") else "API description",
        "specVersion": spec.get("openapi") or spec.get("swagger") or "unknown",
        "apiVersion": version,
        "specTitle": title,
        "sha256": sha256,
        "originalFile": original_file,
        "referenceTransport": reference_transport,
        "referencePageUrl": reference_page_url
        or f"{PORTAL_BASE}/pages/api-reference/{reference_id}",
        "specificationSourceUrl": specification_source_url
        or f"{CONTENT_BASE}/documents/api-reference/{reference_id}",
    }


def _spec_map(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        spec["specKey"]: spec
        for entry in manifest.get("entries", [])
        for spec in entry.get("specifications", [])
    }


def _family_map(specs: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = defaultdict(list)
    for key, spec in specs.items():
        result[spec.get("specFamilyKey") or key].append(key)
    return {family: sorted(keys) for family, keys in result.items()}


def _event(category: str, subject: str, before: Any, after: Any) -> dict[str, Any]:
    return {"category": category, "subject": subject, "before": before, "after": after}


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_pretty_json(value), encoding="utf-8")


def _write_json_compact(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_canonical_json(value) + "\n", encoding="utf-8")


def _pretty_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False, sort_keys=False) + "\n"


def _canonical_json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, sort_keys=True)


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:100] or "unknown"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _io_path(path: Path) -> Path:
    """Use Windows extended-length syntax for deeply nested hash archives."""

    absolute = path.resolve()
    if os.name == "nt" and not str(absolute).startswith("\\\\?\\"):
        return Path(f"\\\\?\\{absolute}")
    return absolute
