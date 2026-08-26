"""Print a concise canonical inventory of Administration async/file candidates.

This is a discovery aid only. It never invents relationships between operations
and never changes runtime authority. The report is generated directly from the
committed canonical capability registry so an explicit async binding can be
added only where submit/status/result operations are actually documented.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY = ROOT / "specs/tr-public-portal/capability-registry/registry.json"
TOKENS = (
    "async",
    "job",
    "queue",
    "notification",
    "import",
    "export",
    "report",
    "download",
    "upload",
    "status",
    "file",
    "progress",
)


def _text(operation: Mapping[str, Any]) -> str:
    values = (
        operation.get("operationId"),
        operation.get("summary"),
        operation.get("description"),
        operation.get("path"),
        (operation.get("api") or {}).get("title"),
        (operation.get("catalogue") or {}).get("title"),
    )
    return " ".join(str(value or "") for value in values).casefold()


def _candidate(operation: Mapping[str, Any]) -> bool:
    products = {str(value) for value in operation.get("products") or ()}
    if "ONESOURCE Administration" not in products:
        return False
    indicators = operation.get("indicators") or {}
    if bool((indicators.get("asyncOrJob") or {}).get("inferred")):
        return True
    if bool((indicators.get("binaryOrFileResponse") or {}).get("inferred")):
        return True
    text = _text(operation)
    return any(token in text for token in TOKENS)


def _response(value: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": str(value.get("statusCode") or ""),
        "description": value.get("description"),
        "contentTypes": list(value.get("contentTypes") or ()),
        "schemaReferences": list(value.get("schemaReferences") or ()),
        "schemaTypes": list(value.get("schemaTypes") or ()),
        "headers": [
            {
                "name": item.get("name"),
                "type": item.get("type"),
                "description": item.get("description"),
            }
            for item in value.get("headers") or ()
            if isinstance(item, Mapping)
        ],
    }


def _record(operation: Mapping[str, Any]) -> dict[str, Any]:
    indicators = operation.get("indicators") or {}
    request_body = operation.get("requestBody") or {}
    return {
        "capabilityId": operation.get("capabilityId"),
        "catalogue": (operation.get("catalogue") or {}).get("title"),
        "api": (operation.get("api") or {}).get("title"),
        "apiVersion": (operation.get("api") or {}).get("version"),
        "method": operation.get("method"),
        "path": operation.get("path"),
        "operationId": operation.get("operationId"),
        "summary": operation.get("summary"),
        "description": operation.get("description"),
        "classification": operation.get("classification") or {},
        "asyncInferred": bool((indicators.get("asyncOrJob") or {}).get("inferred")),
        "binaryInferred": bool(
            (indicators.get("binaryOrFileResponse") or {}).get("inferred")
        ),
        "parameters": [
            {
                "name": item.get("name"),
                "in": item.get("in"),
                "required": bool(item.get("required")),
                "type": item.get("type"),
                "format": item.get("format"),
                "description": item.get("description"),
            }
            for item in operation.get("parameters") or ()
            if isinstance(item, Mapping)
        ],
        "requestBody": {
            "present": bool(request_body.get("present")),
            "required": bool(request_body.get("required")),
            "contentTypes": list(request_body.get("contentTypes") or ()),
            "schemaReferences": list(request_body.get("schemaReferences") or ()),
            "schemaTypes": list(request_body.get("schemaTypes") or ()),
        },
        "responses": [
            _response(item)
            for item in operation.get("responses") or ()
            if isinstance(item, Mapping)
        ],
    }


def build_report(registry: Mapping[str, Any]) -> dict[str, Any]:
    records = [
        _record(operation)
        for operation in registry.get("operations") or ()
        if isinstance(operation, Mapping) and _candidate(operation)
    ]
    records.sort(
        key=lambda item: (
            str(item.get("catalogue") or ""),
            str(item.get("api") or ""),
            str(item.get("path") or ""),
            str(item.get("method") or ""),
        )
    )
    return {
        "schemaVersion": 1,
        "authority": "committed_canonical_capability_registry",
        "relationshipsInferred": False,
        "candidateCount": len(records),
        "asyncInferredCount": sum(bool(item["asyncInferred"]) for item in records),
        "binaryInferredCount": sum(bool(item["binaryInferred"]) for item in records),
        "items": records,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    registry = json.loads(args.registry.read_text(encoding="utf-8-sig"))
    report = build_report(registry)
    payload = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8", newline="\n")
    print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
