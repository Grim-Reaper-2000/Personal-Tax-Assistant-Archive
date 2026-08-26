"""Report canonical ONESOURCE Administration async candidates and lifecycles.

This is a discovery aid only. It never invents relationships between operations
and never changes runtime authority. Reports are generated directly from the
committed canonical capability registry. Submit/status/result/readback
relationships appear only when an explicit binding overlay supplies exact
canonical operation IDs and correlation semantics.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from portal_watcher.canonical_async_lifecycle import (
    ASYNC_LIFECYCLE_CONTRACT,
    compile_async_lifecycle_registry,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY = ROOT / "specs/tr-public-portal/capability-registry/registry.json"
DEFAULT_BINDINGS = (
    ROOT
    / "specs/agent-josh/adapters/canonical_async_lifecycle_bindings.json"
)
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


def _administration(operation: Mapping[str, Any]) -> bool:
    return "ONESOURCE Administration" in {
        str(value) for value in operation.get("products") or ()
    }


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


def _async(operation: Mapping[str, Any]) -> bool:
    indicators = operation.get("indicators") or {}
    return bool((indicators.get("asyncOrJob") or {}).get("inferred"))


def _candidate(operation: Mapping[str, Any]) -> bool:
    if not _administration(operation):
        return False
    indicators = operation.get("indicators") or {}
    if _async(operation):
        return True
    if bool((indicators.get("binaryOrFileResponse") or {}).get("inferred")):
        return True
    text = _text(operation)
    return any(token in text for token in TOKENS)


def _api_key(operation: Mapping[str, Any]) -> tuple[str, str, str]:
    return (
        str((operation.get("catalogue") or {}).get("title") or ""),
        str((operation.get("api") or {}).get("title") or ""),
        str((operation.get("api") or {}).get("version") or ""),
    )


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
        "products": list(operation.get("products") or ()),
        "catalogue": (operation.get("catalogue") or {}).get("title"),
        "api": (operation.get("api") or {}).get("title"),
        "apiVersion": (operation.get("api") or {}).get("version"),
        "method": operation.get("method"),
        "path": operation.get("path"),
        "operationId": operation.get("operationId"),
        "summary": operation.get("summary"),
        "description": operation.get("description"),
        "classification": operation.get("classification") or {},
        "asyncInferred": _async(operation),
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


def _sorted(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records.sort(
        key=lambda item: (
            str(item.get("catalogue") or ""),
            str(item.get("api") or ""),
            str(item.get("path") or ""),
            str(item.get("method") or ""),
        )
    )
    return records


def build_candidate_report(registry: Mapping[str, Any]) -> dict[str, Any]:
    records = _sorted(
        [
            _record(operation)
            for operation in registry.get("operations") or ()
            if isinstance(operation, Mapping) and _candidate(operation)
        ]
    )
    return {
        "schemaVersion": 1,
        "mode": "candidates",
        "authority": "committed_canonical_capability_registry",
        "relationshipsInferred": False,
        "candidateCount": len(records),
        "asyncInferredCount": sum(bool(item["asyncInferred"]) for item in records),
        "binaryInferredCount": sum(bool(item["binaryInferred"]) for item in records),
        "items": records,
    }


def build_async_neighbourhood_report(
    registry: Mapping[str, Any]
) -> dict[str, Any]:
    operations = [
        operation
        for operation in registry.get("operations") or ()
        if isinstance(operation, Mapping) and _administration(operation)
    ]
    seeds = [operation for operation in operations if _async(operation)]
    api_keys = {_api_key(operation) for operation in seeds}
    records = _sorted(
        [_record(operation) for operation in operations if _api_key(operation) in api_keys]
    )
    return {
        "schemaVersion": 1,
        "mode": "async_neighbourhood",
        "authority": "committed_canonical_capability_registry",
        "relationshipsInferred": False,
        "asyncSeedCount": len(seeds),
        "apiFamilyCount": len(api_keys),
        "operationCount": len(records),
        "seedCapabilityIds": [
            str(operation.get("capabilityId")) for operation in seeds
        ],
        "items": records,
    }


def build_async_lifecycle_report(
    registry: Mapping[str, Any],
    bindings: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    report = compile_async_lifecycle_registry(
        registry,
        bindings,
        product="ONESOURCE Administration",
    )
    return {
        **report,
        "mode": "async_lifecycle",
        "bindingContract": ASYNC_LIFECYCLE_CONTRACT,
        "scopeNote": (
            "The product tag selects ONESOURCE Administration-labelled operations; "
            "catalogue and API family fields remain authoritative for the actual "
            "operation surface."
        ),
    }


def _load_bindings(path: Path | None) -> list[Mapping[str, Any]]:
    if path is None:
        return []
    if not path.exists():
        raise FileNotFoundError(f"async lifecycle binding overlay not found: {path}")
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(value, Mapping):
        if value.get("schemaVersion") != 1:
            raise ValueError("async lifecycle binding overlay schemaVersion must be 1")
        if value.get("relationshipsInferred") is not False:
            raise ValueError(
                "async lifecycle binding overlay must explicitly disable relationship inference"
            )
        rows = value.get("bindings")
    else:
        rows = value
    if not isinstance(rows, list) or any(
        not isinstance(item, Mapping) for item in rows
    ):
        raise ValueError("async lifecycle binding overlay must contain a bindings array")
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--bindings", type=Path, default=DEFAULT_BINDINGS)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--mode",
        choices=("candidates", "async-neighbourhood", "async-lifecycle"),
        default="candidates",
    )
    args = parser.parse_args(argv)
    registry = json.loads(args.registry.read_text(encoding="utf-8-sig"))
    if args.mode == "async-neighbourhood":
        report = build_async_neighbourhood_report(registry)
    elif args.mode == "async-lifecycle":
        report = build_async_lifecycle_report(
            registry,
            _load_bindings(args.bindings),
        )
    else:
        report = build_candidate_report(registry)
    payload = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8", newline="\n")
    print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
