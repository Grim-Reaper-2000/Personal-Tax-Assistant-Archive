"""Recover the current public ONESOURCE DataFlow catalogue contract.

This credential-free capture writes the exact published metadata response, the
exact catalogue-embedded API-reference wrapper, each embedded OpenAPI document,
and deterministic evidence/index files derived only from those public sources.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


CONTENT_BASE = "https://api.thomsonreuters.com/developer-experience/content/v1"
CATALOGUE_SLUG = "api-onesource-dataflow-onesource-dataflow-apis"
USER_AGENT = "Personal-Tax-Assistant dataflow-recovery/1.0 (+public-source)"
HTTP_METHODS = frozenset(
    {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
)
URN_PATTERN = re.compile(r"urn:tr:[A-Za-z0-9:._{}+-]+")


def _fetch(url: str, *, timeout: float = 60.0, attempts: int = 3) -> bytes:
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            request = Request(
                url,
                headers={"Accept": "application/json", "User-Agent": USER_AGENT},
            )
            with urlopen(request, timeout=timeout) as response:
                return response.read()
        except (HTTPError, URLError, TimeoutError) as error:
            last_error = error
            if isinstance(error, HTTPError) and error.code < 500 and error.code != 429:
                break
            if attempt + 1 < attempts:
                time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"public recovery request failed for {url}") from last_error


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _pretty_json(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _reference_slugs(metadata: dict[str, Any]) -> list[str]:
    resources = (metadata.get("pages") or {}).get("Resources") or {}
    links = resources.get("API Reference") or []
    return sorted(
        {
            str(item.get("Content") or "").strip()
            for item in links
            if isinstance(item, dict)
            and item.get("Type") == "link"
            and str(item.get("Content") or "").strip()
        }
    )


def _strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _documented_urns(metadata: dict[str, Any]) -> list[str]:
    return sorted(
        {
            match.group(0)
            for text in _strings(metadata.get("pages") or {})
            for match in URN_PATTERN.finditer(text)
        }
    )


def _operation_index(spec: dict[str, Any], *, document_id: str) -> list[dict[str, Any]]:
    operations: list[dict[str, Any]] = []
    for path, path_item in sorted((spec.get("paths") or {}).items()):
        path_parameters = path_item.get("parameters") or []
        for method, operation in path_item.items():
            if method.lower() not in HTTP_METHODS:
                continue
            operations.append(
                {
                    "document_id": document_id,
                    "method": method.upper(),
                    "path": path,
                    "operation_id": operation.get("operationId"),
                    "summary": operation.get("summary"),
                    "description": operation.get("description"),
                    "tags": operation.get("tags") or [],
                    "deprecated": bool(operation.get("deprecated")),
                    "parameters": path_parameters + (operation.get("parameters") or []),
                    "request_body": operation.get("requestBody"),
                    "responses": operation.get("responses") or {},
                    "security": operation.get("security"),
                    "servers": operation.get("servers"),
                }
            )
    return sorted(operations, key=lambda item: (item["path"], item["method"]))


def _markdown_index(
    manifest: dict[str, Any], operations: list[dict[str, Any]]
) -> bytes:
    lines = [
        "# Current ONESOURCE DataFlow operation index",
        "",
        "Generated from the exact credential-free public OpenAPI captured in this directory.",
        "Missing vendor operation IDs are reported as `absent`; none are synthesized.",
        "",
        "| Method | Path | operationId | Summary |",
        "|---|---|---|---|",
    ]
    for item in operations:
        operation_id = item["operation_id"] or "absent"
        summary = str(item["summary"] or "").replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| `{item['method']}` | `{item['path']}` | `{operation_id}` | {summary} |"
        )
    lines.extend(
        [
            "",
            f"Catalogue slug: `{CATALOGUE_SLUG}`",
            f"Retrieved: `{manifest['retrieved_at_utc']}`",
            "",
        ]
    )
    return "\n".join(lines).encode("utf-8")


def recover(
    output_dir: Path,
    *,
    fetch: Callable[[str], bytes] = _fetch,
    retrieved_at_utc: str | None = None,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    metadata_url = f"{CONTENT_BASE}/strapi/apis/{CATALOGUE_SLUG}?status=published"
    reference_url = f"{CONTENT_BASE}/strapi/{CATALOGUE_SLUG}/api-reference"
    metadata_bytes = fetch(metadata_url)
    metadata = json.loads(metadata_bytes.decode("utf-8"))
    if metadata.get("slug") != CATALOGUE_SLUG:
        raise ValueError(f"unexpected DataFlow catalogue slug: {metadata.get('slug')}")
    if _reference_slugs(metadata) != [CATALOGUE_SLUG]:
        raise ValueError("published DataFlow catalogue does not link its current slug")

    reference_bytes = fetch(reference_url)
    reference_document = json.loads(reference_bytes.decode("utf-8"))
    if not isinstance(reference_document, list) or not reference_document:
        raise ValueError("current DataFlow catalogue returned no reference records")

    metadata_name = f"{CATALOGUE_SLUG}.metadata.raw.json"
    reference_name = f"{CATALOGUE_SLUG}.reference.raw.json"
    (output_dir / metadata_name).write_bytes(metadata_bytes)
    (output_dir / reference_name).write_bytes(reference_bytes)

    manifest: dict[str, Any] = {
        "schema_version": 1,
        "retrieved_at_utc": retrieved_at_utc
        or datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "authority": "official_public_thomson_reuters_developer_portal",
        "credentials_used": False,
        "catalogue": {
            "catalogue_slug": CATALOGUE_SLUG,
            "api_id": metadata.get("apiId"),
            "api_name": metadata.get("apiName"),
            "product": metadata.get("product"),
            "last_updated": metadata.get("lastUpdated"),
            "metadata": {
                "source_url": metadata_url,
                "file": metadata_name,
                "bytes": len(metadata_bytes),
                "sha256": _sha256(metadata_bytes),
            },
            "reference": {
                "reference_id": CATALOGUE_SLUG,
                "transport": "catalog_embedded",
                "source_url": reference_url,
                "file": reference_name,
                "bytes": len(reference_bytes),
                "sha256": _sha256(reference_bytes),
            },
            "documents": [],
        },
    }
    all_operations: list[dict[str, Any]] = []
    for ordinal, record in enumerate(reference_document, start=1):
        payload = record.get("openApi")
        if not isinstance(payload, str):
            raise ValueError(f"reference record {ordinal} has no raw OpenAPI text")
        raw_openapi = payload.encode("utf-8")
        spec = json.loads(payload)
        document_id = str(record.get("documentId") or f"ordinal-{ordinal}")
        version = str(
            record.get("version") or (spec.get("info") or {}).get("version") or "unknown"
        )
        openapi_name = (
            f"{CATALOGUE_SLUG}__{version}__{document_id}.openapi.raw.json"
        )
        (output_dir / openapi_name).write_bytes(raw_openapi)
        canonical = _pretty_json(spec)
        operations = _operation_index(spec, document_id=document_id)
        all_operations.extend(operations)
        manifest["catalogue"]["documents"].append(
            {
                "ordinal": ordinal,
                "document_id": document_id,
                "title": record.get("title"),
                "version": record.get("version"),
                "default": bool(record.get("default")),
                "openapi_version": spec.get("openapi") or spec.get("swagger"),
                "api_title": (spec.get("info") or {}).get("title"),
                "api_version": (spec.get("info") or {}).get("version"),
                "servers": spec.get("servers") or [],
                "security": spec.get("security"),
                "security_schemes": ((spec.get("components") or {}).get("securitySchemes") or {}),
                "path_count": len(spec.get("paths") or {}),
                "operation_count": len(operations),
                "operation_id_present_count": sum(
                    operation["operation_id"] is not None for operation in operations
                ),
                "operation_id_absent_count": sum(
                    operation["operation_id"] is None for operation in operations
                ),
                "component_schema_count": len(
                    ((spec.get("components") or {}).get("schemas") or {})
                ),
                "raw_openapi_file": openapi_name,
                "raw_openapi_bytes": len(raw_openapi),
                "raw_openapi_sha256": _sha256(raw_openapi),
                "canonical_pretty_bytes": len(canonical),
                "canonical_pretty_sha256": _sha256(canonical),
            }
        )

    operation_index = {
        "schema_version": 1,
        "catalogue_slug": CATALOGUE_SLUG,
        "operation_count": len(all_operations),
        "operations": all_operations,
    }
    evidence = {
        "schema_version": 1,
        "authority": manifest["authority"],
        "credentials_used": False,
        "metadata": {
            "api_id": metadata.get("apiId"),
            "api_name": metadata.get("apiName"),
            "slug": metadata.get("slug"),
            "product": metadata.get("product"),
            "description": metadata.get("description"),
            "capabilities": metadata.get("capabilities") or [],
            "requires_auth": metadata.get("requires_auth"),
            "access_level": metadata.get("access_level"),
            "documented_urns": _documented_urns(metadata),
        },
        "openapi_documents": manifest["catalogue"]["documents"],
        "operation_index_file": "operation-index.json",
    }
    (output_dir / "operation-index.json").write_bytes(_pretty_json(operation_index))
    (output_dir / "operation-index.md").write_bytes(
        _markdown_index(manifest, all_operations)
    )
    (output_dir / "evidence.json").write_bytes(_pretty_json(evidence))
    (output_dir / "manifest.json").write_bytes(_pretty_json(manifest))
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    manifest = recover(args.output_dir)
    print(
        json.dumps(
            {
                "output_dir": str(args.output_dir),
                "catalogue_slug": manifest["catalogue"]["catalogue_slug"],
                "document_count": len(manifest["catalogue"]["documents"]),
                "operation_count": sum(
                    document["operation_count"]
                    for document in manifest["catalogue"]["documents"]
                ),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
