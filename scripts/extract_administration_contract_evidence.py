"""Extract reviewable operation/schema evidence from recovered Administration APIs."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


HTTP_METHODS = {
    "get",
    "put",
    "post",
    "delete",
    "options",
    "head",
    "patch",
    "trace",
}
SCOPE_PATTERN = re.compile(r"urn:tr:[A-Za-z0-9:._-]+")
EVENT_PATTERN = re.compile(r"(?:event|subscription|webhook)", re.IGNORECASE)
APPLICATION_PATTERN = re.compile(r"(?:api[ -]?application|machine[ -]?application)", re.IGNORECASE)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _pretty(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def extract(recovery_dir: Path) -> list[Path]:
    manifest = _read_json(recovery_dir / "manifest.json")
    outputs: list[Path] = []
    markdown = [
        "# Recovered ONESOURCE Administration operation index",
        "",
        "Generated from the exact public OpenAPI files in this directory. An empty",
        "vendor operation ID is reported as `absent`; no identifier is invented.",
        "",
    ]
    for entry in manifest["entries"]:
        metadata_path = recovery_dir / entry["metadata"]["file"]
        metadata_text = metadata_path.read_text(encoding="utf-8-sig")
        metadata = json.loads(metadata_text)
        document = entry["documents"][0]
        spec_path = recovery_dir / document["raw_openapi_file"]
        spec = _read_json(spec_path)
        operations: list[dict[str, Any]] = []
        for path, path_item in (spec.get("paths") or {}).items():
            path_parameters = path_item.get("parameters") or []
            for method, operation in path_item.items():
                if method.casefold() not in HTTP_METHODS:
                    continue
                effective_security = (
                    operation["security"]
                    if "security" in operation
                    else spec.get("security") or []
                )
                searchable = " ".join(
                    [
                        path,
                        str(operation.get("summary") or ""),
                        str(operation.get("description") or ""),
                        " ".join(str(tag) for tag in operation.get("tags") or []),
                    ]
                )
                operations.append(
                    {
                        "method": method.upper(),
                        "path": path,
                        "operation_id": operation.get("operationId"),
                        "operation_id_status": (
                            "present" if operation.get("operationId") else "absent"
                        ),
                        "summary": operation.get("summary"),
                        "description": operation.get("description"),
                        "tags": operation.get("tags") or [],
                        "parameters": path_parameters
                        + (operation.get("parameters") or []),
                        "request_body": operation.get("requestBody"),
                        "responses": operation.get("responses") or {},
                        "effective_security": effective_security,
                        "event_or_subscription_candidate": bool(
                            EVENT_PATTERN.search(searchable)
                        ),
                        "machine_application_candidate": bool(
                            APPLICATION_PATTERN.search(searchable)
                        ),
                    }
                )

        present_ids = [
            operation["operation_id"]
            for operation in operations
            if operation["operation_id"]
        ]
        evidence = {
            "schema_version": 1,
            "catalogue": {
                "catalogue_id": entry["catalogue_id"],
                "api_id": entry["api_id"],
                "api_name": entry["api_name"],
                "slug": entry["slug"],
                "last_updated": entry["last_updated"],
                "metadata_source": entry["metadata"],
                "reference_source": entry["reference"],
                "document": document,
            },
            "metadata": {
                "capabilities": metadata.get("capabilities") or [],
                "description": metadata.get("description"),
                "product": metadata.get("product"),
                "industry": metadata.get("industry"),
                "requires_auth": metadata.get("requires_auth"),
                "access_level": metadata.get("access_level"),
                "documented_oauth_scopes": sorted(
                    {value.rstrip(".") for value in SCOPE_PATTERN.findall(metadata_text)}
                ),
                "page_groups": list((metadata.get("pages") or {}).keys()),
            },
            "openapi": {
                "version": spec.get("openapi") or spec.get("swagger"),
                "info": spec.get("info") or {},
                "servers": spec.get("servers") or [],
                "root_security": spec.get("security") or [],
                "security_schemes": (spec.get("components") or {}).get(
                    "securitySchemes"
                )
                or {},
                "openapi_declared_oauth_scopes": sorted(
                    {
                        scope
                        for scheme in (
                            (spec.get("components") or {}).get("securitySchemes")
                            or {}
                        ).values()
                        for flow in (scheme.get("flows") or {}).values()
                        for scope in (flow.get("scopes") or {})
                    }
                ),
                "path_count": len(spec.get("paths") or {}),
                "operation_count": len(operations),
                "operation_ids_present": present_ids,
                "operation_id_present_count": len(present_ids),
                "operation_id_absent_count": len(operations) - len(present_ids),
                "event_or_subscription_operations": [
                    {key: operation[key] for key in ("method", "path", "operation_id")}
                    for operation in operations
                    if operation["event_or_subscription_candidate"]
                ],
                "machine_application_operations": [
                    {key: operation[key] for key in ("method", "path", "operation_id")}
                    for operation in operations
                    if operation["machine_application_candidate"]
                ],
                "operations": operations,
                "component_schemas": (spec.get("components") or {}).get("schemas")
                or {},
            },
        }
        output_path = recovery_dir / f"{entry['slug']}.evidence.json"
        output_path.write_text(_pretty(evidence), encoding="utf-8")
        outputs.append(output_path)
        markdown.extend(
            [
                f"## {entry['api_name']}",
                "",
                f"- Catalogue id: `{entry['catalogue_id']}`",
                f"- API Reference id: `{entry['reference']['reference_id']}`",
                f"- Document id: `{document['document_id']}`",
                f"- Paths: {len(spec.get('paths') or {})}",
                f"- Operations: {len(operations)}",
                "",
                "| Method | Path | Vendor operationId | Summary |",
                "|---|---|---|---|",
            ]
        )
        for operation in operations:
            operation_id = operation["operation_id"] or "absent"
            summary = str(operation["summary"] or "").replace("|", "\\|")
            markdown.append(
                f"| `{operation['method']}` | `{operation['path']}` | "
                f"`{operation_id}` | {summary} |"
            )
        markdown.append("")
    index_path = recovery_dir / "operation-index.md"
    index_path.write_text("\n".join(markdown), encoding="utf-8")
    outputs.append(index_path)
    return outputs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--recovery-dir", required=True, type=Path)
    args = parser.parse_args()
    outputs = extract(args.recovery_dir)
    print(json.dumps({"evidence_files": [str(path) for path in outputs]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
