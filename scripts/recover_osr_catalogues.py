"""Recover current public OSR and adjacent Administration contracts.

The Thomson Reuters developer portal currently uses two public API-reference
transports.  Older catalogue records link UUID documents while newer records
embed OpenAPI text behind their catalogue slug.  This credential-free capture
supports both and preserves the exact response bytes before deriving an index.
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
USER_AGENT = "Personal-Tax-Assistant osr-catalogue-recovery/1.0 (+public-source)"
HTTP_METHODS = frozenset(
    {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
)
URN_PATTERN = re.compile(r"urn:tr:[A-Za-z0-9:._{}+-]+")

OSR_TARGETS = (
    "api-onesource-statutory-reporting-data",
    "api-onesource-statutory-reporting-reports",
    "api-onesource-statutory-reporting-entity-structure",
    "api-onesource-statutory-reporting-entities-and-periods",
    "api-onesource-statutory-reporting-journals",
    "api-onesource-statutory-reporting-period-setup-1",
    "api-onesource-statutory-reporting-operations",
    "api-onesource-statutory-reporting-administration",
)

# These contracts supply common entity/account/currency reference data or the
# Administration gates adjacent to an OSR workflow.  Inclusion is discovery
# only; it grants no execution authority.
ADJACENT_ADMINISTRATION_TARGETS = (
    "3E627370-5DCD-8F88-9E9B-B6108A1C5AED",  # Accounts API
    "9f06ab86-77ad-5e5b-a242-4af9b5f10ac5",  # Currencies API
    "22172088-83f0-5c0a-b3fd-45a6f9c97a73",  # ONESOURCE Entities APIs
    "6CEB5AD8-579E-0914-09FB-B9DDA5E42CD7",  # Jurisdiction API
    "2A8320F8-60E8-2D73-A3F0-0D097B720566",  # Financial Hierarchy API
    "f56b3c8a-dcd4-4b96-bb21-9023b33d807a",  # API Administration
    "2468d181-17b9-5a37-9067-585fde0fec3f",  # Users / Groups / Clients
    "7a49fd43-37a3-5e9f-9c0c-2cf9ba832f41",  # Access Control
)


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


def _strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _metadata_value(metadata: dict[str, Any], lower: str, legacy: str) -> Any:
    return metadata.get(lower) if lower in metadata else metadata.get(legacy)


def _reference_ids(metadata: dict[str, Any]) -> list[str]:
    roots = (metadata.get("pages"), metadata.get("Documents"))
    found: set[str] = set()
    for root in roots:
        resources = (root or {}).get("Resources") or root or {}
        links = resources.get("API Reference") or {}
        if isinstance(links, dict):
            links = links.get("API Reference") or []
        for item in links if isinstance(links, list) else []:
            if not isinstance(item, dict) or item.get("Type") != "link":
                continue
            value = str(item.get("Content") or "").strip()
            if value:
                found.add(value)
    return sorted(found)


def _documented_urns(metadata: dict[str, Any]) -> list[str]:
    return sorted(
        {
            match.group(0)
            for text in _strings(metadata)
            for match in URN_PATTERN.finditer(text)
        }
    )


def _reference_url(reference_id: str, *, embedded: bool) -> str:
    if embedded:
        return f"{CONTENT_BASE}/strapi/{reference_id}/api-reference"
    return f"{CONTENT_BASE}/documents/api-reference/{reference_id}"


def _operation_index(
    spec: dict[str, Any], *, catalogue_key: str, document_id: str, api_version: str
) -> list[dict[str, Any]]:
    operations: list[dict[str, Any]] = []
    for path, path_item in sorted((spec.get("paths") or {}).items()):
        path_parameters = path_item.get("parameters") or []
        for method, operation in path_item.items():
            if method.lower() not in HTTP_METHODS:
                continue
            operations.append(
                {
                    "catalogue_key": catalogue_key,
                    "document_id": document_id,
                    "api_version": api_version,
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


def _oauth_scopes(spec: dict[str, Any]) -> list[str]:
    schemes = ((spec.get("components") or {}).get("securitySchemes") or {})
    return sorted(
        {
            scope
            for scheme in schemes.values()
            for flow in ((scheme.get("flows") or {}).values())
            for scope in ((flow.get("scopes") or {}).keys())
        }
    )


def _security_requirement_scopes(spec: dict[str, Any]) -> dict[str, list[str]]:
    """Return scopes exactly named by root or operation security requirements."""
    found: dict[str, set[str]] = {}
    requirements = list(spec.get("security") or [])
    for path_item in (spec.get("paths") or {}).values():
        for method, operation in path_item.items():
            if method.lower() in HTTP_METHODS:
                requirements.extend(operation.get("security") or [])
    for requirement in requirements:
        for scheme, scopes in requirement.items():
            found.setdefault(str(scheme), set()).update(str(scope) for scope in scopes)
    return {scheme: sorted(scopes) for scheme, scopes in sorted(found.items())}


def _regions(spec: dict[str, Any]) -> list[str]:
    regions: set[str] = set()
    for server in spec.get("servers") or []:
        url = str(server.get("url") or "").lower()
        if "api-emea." in url:
            regions.add("EMEA")
        elif "api-apac." in url:
            regions.add("APAC")
        elif "api.onesourcetax.com" in url:
            regions.add("GLOBAL")
    return sorted(regions)


def _schema_evidence(spec: dict[str, Any]) -> list[dict[str, Any]]:
    schemas = ((spec.get("components") or {}).get("schemas") or {})
    return [
        {
            "name": name,
            "canonical_sha256": _sha256(_pretty_json(schema)),
            "type": schema.get("type") if isinstance(schema, dict) else None,
            "required": schema.get("required") or [] if isinstance(schema, dict) else [],
        }
        for name, schema in sorted(schemas.items())
    ]


def recover(
    output_dir: Path,
    *,
    fetch: Callable[[str], bytes] = _fetch,
    retrieved_at_utc: str | None = None,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    retrieved = retrieved_at_utc or datetime.now(UTC).isoformat().replace("+00:00", "Z")
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "retrieved_at_utc": retrieved,
        "authority": "official_public_thomson_reuters_developer_portal",
        "credentials_used": False,
        "catalogues": [],
    }
    operations: list[dict[str, Any]] = []
    schema_index: list[dict[str, Any]] = []

    targets = tuple((item, "osr") for item in OSR_TARGETS) + tuple(
        (item, "adjacent_administration") for item in ADJACENT_ADMINISTRATION_TARGETS
    )
    for target, family in targets:
        metadata_url = f"{CONTENT_BASE}/strapi/apis/{target}?status=published"
        metadata_bytes = fetch(metadata_url)
        metadata = json.loads(metadata_bytes.decode("utf-8"))
        catalogue_key = str(_metadata_value(metadata, "slug", "APIId") or target)
        api_name = _metadata_value(metadata, "apiName", "APIName")
        product = _metadata_value(metadata, "product", "Product")
        reference_ids = _reference_ids(metadata)
        if len(reference_ids) != 1:
            raise ValueError(
                f"expected one API Reference for {target}, found {reference_ids}"
            )
        reference_id = reference_ids[0]
        embedded = reference_id == catalogue_key and catalogue_key.startswith("api-")
        reference_url = _reference_url(reference_id, embedded=embedded)
        reference_bytes = fetch(reference_url)
        reference_document = json.loads(reference_bytes.decode("utf-8"))
        if not isinstance(reference_document, list) or not reference_document:
            raise ValueError(f"no public reference records returned for {target}")

        safe_key = catalogue_key.lower()
        metadata_name = f"{safe_key}.metadata.raw.json"
        reference_name = f"{safe_key}.reference.raw.json"
        (output_dir / metadata_name).write_bytes(metadata_bytes)
        (output_dir / reference_name).write_bytes(reference_bytes)
        entry: dict[str, Any] = {
            "family": family,
            "target": target,
            "catalogue_key": catalogue_key,
            "api_id": _metadata_value(metadata, "apiId", "APIId"),
            "api_name": api_name,
            "product": product,
            "last_updated": _metadata_value(metadata, "lastUpdated", "LastUpdated"),
            "documented_urns": _documented_urns(metadata),
            "metadata": {
                "source_url": metadata_url,
                "file": metadata_name,
                "bytes": len(metadata_bytes),
                "sha256": _sha256(metadata_bytes),
            },
            "reference": {
                "reference_id": reference_id,
                "transport": "catalog_embedded" if embedded else "uuid_document",
                "source_url": reference_url,
                "file": reference_name,
                "bytes": len(reference_bytes),
                "sha256": _sha256(reference_bytes),
            },
            "documents": [],
        }
        for ordinal, record in enumerate(reference_document, start=1):
            payload = record.get("openApi")
            if not isinstance(payload, str):
                raise ValueError(
                    f"reference record {ordinal} for {target} has no raw OpenAPI text"
                )
            raw_openapi = payload.encode("utf-8")
            spec = json.loads(payload)
            document_id = str(record.get("documentId") or f"ordinal-{ordinal}")
            api_version = str(
                record.get("version")
                or (spec.get("info") or {}).get("version")
                or "unknown"
            )
            openapi_name = (
                f"{safe_key}__{api_version}__{document_id}.openapi.raw.json"
            )
            (output_dir / openapi_name).write_bytes(raw_openapi)
            canonical = _pretty_json(spec)
            document_operations = _operation_index(
                spec,
                catalogue_key=catalogue_key,
                document_id=document_id,
                api_version=api_version,
            )
            operations.extend(document_operations)
            schemas = _schema_evidence(spec)
            schema_index.extend(
                {
                    "catalogue_key": catalogue_key,
                    "document_id": document_id,
                    "api_version": api_version,
                    **schema,
                }
                for schema in schemas
            )
            entry["documents"].append(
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
                    "regions": _regions(spec),
                    "security": spec.get("security"),
                    "security_schemes": (
                        (spec.get("components") or {}).get("securitySchemes") or {}
                    ),
                    "oauth_scopes": _oauth_scopes(spec),
                    "security_requirement_scopes": _security_requirement_scopes(spec),
                    "path_count": len(spec.get("paths") or {}),
                    "operation_count": len(document_operations),
                    "operation_id_present_count": sum(
                        item["operation_id"] is not None
                        for item in document_operations
                    ),
                    "operation_id_absent_count": sum(
                        item["operation_id"] is None
                        for item in document_operations
                    ),
                    "component_schema_count": len(schemas),
                    "raw_openapi_file": openapi_name,
                    "raw_openapi_bytes": len(raw_openapi),
                    "raw_openapi_sha256": _sha256(raw_openapi),
                    "canonical_pretty_bytes": len(canonical),
                    "canonical_pretty_sha256": _sha256(canonical),
                }
            )
        manifest["catalogues"].append(entry)

    operation_index = {
        "schema_version": 1,
        "retrieved_at_utc": retrieved,
        "operation_count": len(operations),
        "operations": operations,
    }
    schemas = {
        "schema_version": 1,
        "retrieved_at_utc": retrieved,
        "schema_count": len(schema_index),
        "schemas": schema_index,
    }
    (output_dir / "operation-index.json").write_bytes(_pretty_json(operation_index))
    (output_dir / "schema-index.json").write_bytes(_pretty_json(schemas))
    (output_dir / "manifest.json").write_bytes(_pretty_json(manifest))
    return manifest


def reconcile_historical(
    manifest: dict[str, Any], historical: dict[str, Any]
) -> dict[str, Any]:
    """Compare current canonical hashes with the bounded 2026-08-18 snapshot."""
    prior_by_target: dict[str, list[dict[str, Any]]] = {}
    for item in historical.get("entries") or []:
        prior_by_target.setdefault(str(item.get("apiPageId") or "").lower(), []).append(
            item
        )
    comparisons: list[dict[str, Any]] = []
    for catalogue in manifest["catalogues"]:
        prior = prior_by_target.get(str(catalogue["target"]).lower(), [])
        if not prior:
            prior = prior_by_target.get(
                str(catalogue["catalogue_key"]).lower(), []
            )
        prior_hashes = sorted(
            str(item["sha256"])
            for item in prior
            if item.get("retrievalStatus") == "retrieved" and item.get("sha256")
        )
        current_hashes = sorted(
            document["canonical_pretty_sha256"]
            for document in catalogue["documents"]
        )
        comparisons.append(
            {
                "family": catalogue["family"],
                "target": catalogue["target"],
                "api_name": catalogue["api_name"],
                "historical_statuses": sorted(
                    {str(item.get("retrievalStatus")) for item in prior}
                ),
                "historical_document_hashes": prior_hashes,
                "current_document_hashes": current_hashes,
                "current_documents_absent_from_historical_hashes": sorted(
                    set(current_hashes) - set(prior_hashes)
                ),
                "historical_documents_absent_from_current_hashes": sorted(
                    set(prior_hashes) - set(current_hashes)
                ),
            }
        )
    return {
        "schema_version": 1,
        "historical_retrieved_at_utc": historical.get("retrievedAt"),
        "current_retrieved_at_utc": manifest["retrieved_at_utc"],
        "comparisons": comparisons,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--historical-manifest", type=Path)
    args = parser.parse_args()
    manifest = recover(args.output_dir)
    if args.historical_manifest:
        historical = json.loads(args.historical_manifest.read_text(encoding="utf-8"))
        reconciliation = reconcile_historical(manifest, historical)
        (args.output_dir / "historical-reconciliation.json").write_bytes(
            _pretty_json(reconciliation)
        )
    print(
        json.dumps(
            {
                "output_dir": str(args.output_dir),
                "catalogue_count": len(manifest["catalogues"]),
                "document_count": sum(
                    len(entry["documents"]) for entry in manifest["catalogues"]
                ),
                "operation_count": sum(
                    document["operation_count"]
                    for entry in manifest["catalogues"]
                    for document in entry["documents"]
                ),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
