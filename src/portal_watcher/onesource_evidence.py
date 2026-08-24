"""Sanitized evidence and coverage accounting for live ONESOURCE validation."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping


OUTCOMES = {
    "PASS_LIVE_READ",
    "PASS_LIVE_WRITE_VERIFIED",
    "PASS_LIVE_DELETE_VERIFIED",
    "PASS_LIVE_ASYNC_VERIFIED",
    "AUTH_SCOPE_BLOCKED",
    "PRODUCT_NOT_ENABLED",
    "SKIPPED_BY_GXJ_CONFIG",
    "CONTRACT_MISMATCH",
    "RESPONSE_SHAPE_MISMATCH",
    "RISK_BLOCKED",
    "FAILED",
}
PASS_OUTCOMES = {
    "PASS_LIVE_READ",
    "PASS_LIVE_WRITE_VERIFIED",
    "PASS_LIVE_DELETE_VERIFIED",
    "PASS_LIVE_ASYNC_VERIFIED",
}
COVERAGE_STATES = {"EXECUTED+PASS", "EXECUTED+FAIL", "BLOCKED", "NOT_ENABLED", "OUT_OF_SCOPE"}
SENSITIVE_KEY = re.compile(
    r"(?:authorization|bearer|token|secret|password|credential|api[-_]?key|client[-_]?secret)",
    re.IGNORECASE,
)
URL_VALUE = re.compile(r"https?://", re.IGNORECASE)
PII_KEY = re.compile(
    r"(?:email|phone|address|contact|tax[-_]?id|ein|duns|person|user[-_]?name|login)",
    re.IGNORECASE,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def stable_fingerprint(value: Any) -> str:
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _structural_fingerprint(value: Any, prefix: str | None) -> str:
    def reduce(item: Any) -> Any:
        if item is None:
            return None
        if isinstance(item, bool):
            return "boolean"
        if isinstance(item, (int, float)):
            return "number"
        if isinstance(item, str):
            return {
                "type": "string",
                "length": len(item),
                "synthetic_prefix_match": bool(prefix and item.startswith(prefix)),
            }
        if isinstance(item, list):
            return [reduce(child) for child in item[:100]] + (["truncated"] if len(item) > 100 else [])
        if isinstance(item, Mapping):
            return {
                str(key): reduce(child)
                for key, child in sorted(item.items(), key=lambda pair: str(pair[0]))
                if not SENSITIVE_KEY.search(str(key)) and not PII_KEY.search(str(key))
            }
        return type(item).__name__

    return stable_fingerprint(reduce(value))


def sanitize_shape(value: Any, *, prefix: str | None = None) -> dict[str, Any]:
    """Return bounded structural evidence without retaining values or raw bodies."""

    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, (int, float)):
        return {"type": "number"}
    if isinstance(value, str):
        result: dict[str, Any] = {
            "type": "string",
            "length": len(value),
            "fingerprint": _structural_fingerprint(value, prefix),
        }
        if prefix and value.startswith(prefix):
            result["synthetic_prefix_match"] = True
        return result
    if isinstance(value, list):
        item_types = sorted({sanitize_shape(item, prefix=prefix)["type"] for item in value[:25]})
        return {
            "type": "array",
            "count": len(value),
            "item_types": item_types,
            "fingerprint": _structural_fingerprint(value, prefix),
        }
    if isinstance(value, Mapping):
        safe_keys = sorted(
            str(key)
            for key in value
            if not SENSITIVE_KEY.search(str(key)) and not PII_KEY.search(str(key))
        )
        return {
            "type": "object",
            "key_count": len(value),
            "keys": safe_keys[:80],
            "fingerprint": _structural_fingerprint(value, prefix),
        }
    return {"type": type(value).__name__, "fingerprint": stable_fingerprint(str(value))}


def sanitize_request_shape(
    *, method: str, path_template: str, query: Mapping[str, Any] | None = None,
    headers: Mapping[str, Any] | None = None, body: Any = None,
) -> dict[str, Any]:
    header_names = sorted(
        str(key) for key in (headers or {}) if not SENSITIVE_KEY.search(str(key))
    )
    body_keys = []
    if isinstance(body, Mapping):
        body_keys = sorted(str(key) for key in body if not SENSITIVE_KEY.search(str(key)))
    elif isinstance(body, list) and body and isinstance(body[0], Mapping):
        body_keys = sorted(str(key) for key in body[0] if not SENSITIVE_KEY.search(str(key)))
    return {
        "method": method.upper(),
        "path_template": path_template,
        "query_keys": sorted(str(key) for key in (query or {})),
        "header_names": header_names,
        "body_type": "array" if isinstance(body, list) else "object" if isinstance(body, Mapping) else "none",
        "body_keys": body_keys,
    }


def assert_sanitized(value: Any) -> None:
    rendered = json.dumps(value, sort_keys=True, ensure_ascii=False)
    if re.search(r"Bearer\s+[A-Za-z0-9._~+/-]{8,}", rendered, re.IGNORECASE):
        raise ValueError("evidence contains a bearer credential")
    if re.search(r"\b(?:sk|eyJ)[-_A-Za-z0-9.]{18,}\b", rendered):
        raise ValueError("evidence contains a recognizable credential")
    for key in _walk_keys(value):
        if SENSITIVE_KEY.fullmatch(key) or key.lower() in {"raw_body", "response_body", "request_body"}:
            raise ValueError(f"evidence contains forbidden field: {key}")
    for item in _walk_strings(value):
        if URL_VALUE.search(item) and "developers.thomsonreuters.com" not in item:
            raise ValueError("evidence contains a non-public URL")


def _walk_keys(value: Any) -> Iterable[str]:
    if isinstance(value, Mapping):
        for key, item in value.items():
            yield str(key)
            yield from _walk_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_keys(item)


def _walk_strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _walk_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_strings(item)


@dataclass
class EvidenceLedger:
    run_id: str
    prefix: str
    tenant: str = "GXJ"
    entries: list[dict[str, Any]] = field(default_factory=list)
    coverage: dict[str, dict[str, Any]] = field(default_factory=dict)
    routes: dict[str, dict[str, Any]] = field(default_factory=dict)

    def account_capability(
        self, operation: Mapping[str, Any], product: str, *, in_scope: bool,
        reason_code: str | None = None,
    ) -> None:
        capability_id = str(operation["capabilityId"])
        if capability_id in self.coverage:
            raise ValueError(f"duplicate coverage capability: {capability_id}")
        provenance = dict(operation.get("provenance") or {})
        self.coverage[capability_id] = {
            "capability_id": capability_id,
            "product": product,
            "method": str(operation.get("method") or ""),
            "path": str(operation.get("path") or ""),
            "summary": str(operation.get("summary") or operation.get("operationId") or ""),
            "source_spec_key": provenance.get("specKey"),
            "source_reference_id": provenance.get("referenceId"),
            "source_sha256": provenance.get("sha256"),
            "scope_status": "IN_SCOPE" if in_scope else "OUT_OF_SCOPE",
            "coverage_state": "BLOCKED" if in_scope else "OUT_OF_SCOPE",
            "outcome": "RISK_BLOCKED" if in_scope else None,
            "reason_code": reason_code or ("NOT_YET_EXECUTED" if in_scope else "PRODUCT_OR_SURFACE_EXCLUDED"),
            "evidence_ids": [],
            "maturity": "contract-tested",
        }

    def add_entry(self, entry: Mapping[str, Any]) -> str:
        value = dict(entry)
        outcome = str(value.get("outcome") or "")
        if outcome not in OUTCOMES:
            raise ValueError(f"invalid outcome: {outcome}")
        capability_id = str(value.get("capability_id") or "")
        if capability_id not in self.coverage:
            raise ValueError(f"unaccounted capability: {capability_id}")
        test_type = str(value.get("test_type") or "")
        if outcome in {"PASS_LIVE_WRITE_VERIFIED", "PASS_LIVE_DELETE_VERIFIED"}:
            if value.get("before_state") is None or value.get("after_state") is None:
                raise ValueError("verified writes require before and after evidence")
            verification = value.get("verification_result")
            if not isinstance(verification, Mapping) or verification.get("verified") is not True:
                raise ValueError("verified writes require a positive readback result")
        if test_type == "delete" and outcome == "PASS_LIVE_DELETE_VERIFIED":
            cleanup = value.get("cleanup_result")
            if not isinstance(cleanup, Mapping) or cleanup.get("verified") is not True:
                raise ValueError("verified deletes require verified cleanup evidence")
        evidence_id = str(value.get("evidence_id") or f"{self.run_id}-E{len(self.entries)+1:04d}")
        value["evidence_id"] = evidence_id
        value["maturity"] = _maturity_for(outcome)
        value.setdefault("timestamp", utc_now())
        value.setdefault("tenant", self.tenant)
        assert_sanitized(value)
        self.entries.append(value)
        row = self.coverage[capability_id]
        row["evidence_ids"].append(evidence_id)
        row["outcome"] = outcome
        row["reason_code"] = value.get("reason_code")
        row["maturity"] = value["maturity"]
        if outcome in PASS_OUTCOMES:
            row["coverage_state"] = "EXECUTED+PASS"
        elif outcome == "PRODUCT_NOT_ENABLED":
            row["coverage_state"] = "NOT_ENABLED"
        elif outcome in {"RISK_BLOCKED", "AUTH_SCOPE_BLOCKED", "SKIPPED_BY_GXJ_CONFIG"} and not value.get("executed"):
            row["coverage_state"] = "BLOCKED"
        else:
            row["coverage_state"] = "EXECUTED+FAIL" if value.get("executed") else "BLOCKED"
        return evidence_id

    def block(self, capability_id: str, *, outcome: str, reason_code: str) -> str:
        row = self.coverage[capability_id]
        return self.add_entry({
            "product": row["product"],
            "capability_id": capability_id,
            "source": {
                "spec_key": row["source_spec_key"],
                "reference_id": row["source_reference_id"],
                "sha256": row["source_sha256"],
            },
            "method": row["method"],
            "path": row["path"],
            "route": "not_executed",
            "test_type": _test_type(row["method"], row["summary"]),
            "request_shape": sanitize_request_shape(method=row["method"], path_template=row["path"]),
            "status": {"http_status": None, "result_status": reason_code, "latency_ms": None},
            "returned_identifier": None,
            "before_state": None,
            "after_state": None,
            "verification_result": {"verified": False, "reason_code": reason_code},
            "cleanup_result": {"status": "not_applicable", "verified": False},
            "outcome": outcome,
            "maturity": "contract-tested",
            "reason_code": reason_code,
            "executed": False,
        })

    def finalize_unexecuted(self, *, writes_enabled: bool) -> None:
        for capability_id, row in self.coverage.items():
            if row["scope_status"] == "OUT_OF_SCOPE" or row["evidence_ids"]:
                continue
            method = row["method"].upper()
            reason = "WRITE_FLAG_NOT_ENABLED" if method != "GET" and not writes_enabled else "NOT_EXECUTED_RISK_BLOCKED"
            self.block(capability_id, outcome="RISK_BLOCKED", reason_code=reason)

    def document(self) -> dict[str, Any]:
        coverage_rows = sorted(self.coverage.values(), key=lambda item: (item["product"], item["capability_id"]))
        summary = _summary(coverage_rows, self.entries)
        value = {
            "schema_version": 1,
            "run_id": self.run_id,
            "synthetic_prefix": self.prefix,
            "tenant": self.tenant,
            "generated_at": utc_now(),
            "summary": summary,
            "route_detection": self.routes,
            "entries": self.entries,
            "coverage": coverage_rows,
        }
        assert_sanitized(value)
        return value

    def write(self, evidence_dir: Path) -> dict[str, Path]:
        evidence_dir.mkdir(parents=True, exist_ok=True)
        document = self.document()
        json_path = evidence_dir / "ledger.json"
        csv_path = evidence_dir / "ledger.csv"
        coverage_path = evidence_dir / "coverage.csv"
        report_path = evidence_dir / "report.md"
        json_path.write_text(json.dumps(document, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        _write_entries_csv(csv_path, self.entries)
        _write_coverage_csv(coverage_path, document["coverage"])
        report_path.write_text(render_report(document), encoding="utf-8")
        return {"json": json_path, "csv": csv_path, "coverage": coverage_path, "report": report_path}


def _maturity_for(outcome: str) -> str:
    return {
        "PASS_LIVE_READ": "live-read-tested",
        "PASS_LIVE_WRITE_VERIFIED": "live-write-verified",
        "PASS_LIVE_DELETE_VERIFIED": "live-delete-verified",
        "PASS_LIVE_ASYNC_VERIFIED": "live-write-verified",
    }.get(outcome, "contract-tested")


def _test_type(method: str, summary: str) -> str:
    method = method.upper()
    if method == "GET":
        return "read"
    if method == "DELETE":
        return "delete"
    if re.search(r"trigger|generate|recalculate|submit|sync|publish|download", summary, re.IGNORECASE):
        return "action"
    if method == "POST":
        return "create"
    return "update"


def _summary(coverage: list[dict[str, Any]], entries: list[dict[str, Any]]) -> dict[str, Any]:
    in_scope = [row for row in coverage if row["scope_status"] == "IN_SCOPE"]
    states = Counter(row["coverage_state"] for row in in_scope)
    passed = sum(1 for row in in_scope if row["coverage_state"] == "EXECUTED+PASS")
    executed = sum(1 for row in in_scope if row["coverage_state"].startswith("EXECUTED"))
    by_test = {key: Counter() for key in ("read", "write", "delete", "async", "action")}
    for entry in entries:
        if not entry.get("executed"):
            continue
        raw_kind = str(entry.get("test_type") or "action")
        if entry.get("outcome") == "PASS_LIVE_ASYNC_VERIFIED":
            kind = "async"
        elif raw_kind in {"create", "update"}:
            kind = "write"
        elif raw_kind in by_test:
            kind = raw_kind
        else:
            kind = "action"
        by_test[kind]["executed"] += 1
        if entry.get("outcome") in PASS_OUTCOMES:
            by_test[kind]["passed"] += 1
    return {
        "total_accounted": len(coverage),
        "total_in_scope": len(in_scope),
        "out_of_scope": len(coverage) - len(in_scope),
        "executed": executed,
        "passed": passed,
        "failed": states["EXECUTED+FAIL"],
        "blocked": states["BLOCKED"],
        "not_enabled": states["NOT_ENABLED"],
        "skipped": sum(1 for row in in_scope if row.get("outcome") == "SKIPPED_BY_GXJ_CONFIG"),
        "by_test_type": {
            key: {"executed": value["executed"], "passed": value["passed"]}
            for key, value in by_test.items()
        },
        "outcomes": dict(sorted(Counter(row.get("outcome") or "NONE" for row in coverage).items())),
    }


def _write_entries_csv(path: Path, entries: list[dict[str, Any]]) -> None:
    fields = [
        "evidence_id", "product", "capability_id", "method", "path", "route", "test_type",
        "timestamp", "http_status", "result_status", "latency_ms", "returned_identifier",
        "verification_result", "cleanup_result", "outcome", "maturity", "reason_code", "executed",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for entry in entries:
            status = entry.get("status") or {}
            writer.writerow({
                **{key: entry.get(key) for key in fields},
                "http_status": status.get("http_status"),
                "result_status": status.get("result_status"),
                "latency_ms": status.get("latency_ms"),
                "verification_result": json.dumps(entry.get("verification_result"), sort_keys=True),
                "cleanup_result": json.dumps(entry.get("cleanup_result"), sort_keys=True),
            })


def _write_coverage_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = [
        "product", "capability_id", "method", "path", "summary", "scope_status",
        "coverage_state", "outcome", "reason_code", "maturity", "source_spec_key",
        "source_reference_id", "source_sha256", "evidence_ids",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "evidence_ids": ";".join(row.get("evidence_ids") or [])})


def render_report(document: Mapping[str, Any]) -> str:
    summary = document["summary"]
    lines = [
        "# GXJ live capability validation",
        "",
        f"Run `{document['run_id']}` used synthetic prefix `{document['synthetic_prefix']}`.",
        "Tax Provision Classic and the newer Tax Provision product are excluded from this live-validation programme.",
        "No raw response body, bearer credential, customer data, or private URL is retained.",
        "",
        "## Summary",
        "",
        "| Measure | Count |",
        "| --- | ---: |",
    ]
    for key in (
        "total_accounted", "total_in_scope", "out_of_scope", "executed", "passed",
        "failed", "blocked", "skipped", "not_enabled",
    ):
        lines.append(f"| {key.replace('_', ' ').title()} | {summary[key]} |")
    lines.extend(["", "### Executed evidence by test type", "", "| Type | Executed entries | Passed entries |", "| --- | ---: | ---: |"])
    for kind in ("read", "write", "delete", "async", "action"):
        counts = summary["by_test_type"][kind]
        lines.append(f"| {kind.title()} | {counts['executed']} | {counts['passed']} |")
    lines.extend(["", "## Route detection", ""])
    routes = document.get("route_detection") or {}
    if not routes:
        lines.append("No live route was detected.")
    else:
        lines.extend(["| Product | Tenant Client Manager | Product route | Evidence |", "| --- | --- | --- | --- |"])
        for product, route in sorted(routes.items()):
            lines.append(
                f"| {product} | {str(route.get('tenant_client_manager_enabled', False)).lower()} | "
                f"{route.get('product_route', 'unknown')} | {route.get('evidence_id') or route.get('reason_code') or 'none'} |"
            )
    grouped = defaultdict(list)
    for row in document["coverage"]:
        grouped[row["product"]].append(row)
    for product, rows in sorted(grouped.items()):
        counts = Counter(row["coverage_state"] for row in rows)
        lines.extend([
            "", f"## {product}", "",
            f"Accounted: {len(rows)}; pass: {counts['EXECUTED+PASS']}; fail: {counts['EXECUTED+FAIL']}; "
            f"blocked: {counts['BLOCKED']}; not enabled: {counts['NOT_ENABLED']}; out of scope: {counts['OUT_OF_SCOPE']}.",
            "", "| Capability | Method/path | Coverage | Outcome | Evidence |", "| --- | --- | --- | --- | --- |",
        ])
        for row in rows:
            evidence = ", ".join(f"`{item}`" for item in row.get("evidence_ids") or []) or "—"
            lines.append(
                f"| `{row['capability_id']}` | `{row['method']} {row['path']}` | {row['coverage_state']} | "
                f"{row.get('outcome') or row.get('reason_code') or '—'} | {evidence} |"
            )
    visible = [entry for entry in document["entries"] if (entry.get("cleanup_result") or {}).get("status") == "preserved_for_ui_confirmation"]
    lines.extend(["", "## Visible synthetic artefacts", ""])
    if visible:
        for entry in visible:
            lines.append(
                f"- `{entry.get('returned_identifier') or document['synthetic_prefix']}` in {entry['product']} "
                f"(evidence `{entry['evidence_id']}`). Look for the `{document['synthetic_prefix']}` prefix."
            )
    else:
        lines.append("No artefact was safely preserved in this run.")
    lines.extend([
        "", "## Maturity model", "",
        "- `contract-tested`: public contract and local policy only; no successful live call.",
        "- `synthetic-planner-tested`: deterministic synthetic planning passed; no live product result.",
        "- `live-read-tested`: an authorized live read returned and its response shape was checked.",
        "- `live-write-verified`: before/action/after readback proved the intended live state change.",
        "- `live-delete-verified`: deletion/finalization was followed by a disappearance/final-state read.",
        "", "Generated from `ledger.json`; `ledger.csv` and `coverage.csv` provide machine-readable rows.", "",
    ])
    return "\n".join(lines)
