"""Recover the current public ONESOURCE Administration catalogue contracts.

This is a credential-free evidence capture. It writes exact response bytes for
published metadata and reference wrappers, plus the exact embedded OpenAPI text.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


CONTENT_BASE = "https://api.thomsonreuters.com/developer-experience/content/v1"
USER_AGENT = "Personal-Tax-Assistant administration-recovery/1.0 (+public-source)"
TARGETS = (
    {
        "catalogue_id": "2468d181-17b9-5a37-9067-585fde0fec3f",
        "expected_slug": (
            "api-onesource-administration-onesource-administration-"
            "users-groups-clients"
        ),
    },
    {
        "catalogue_id": "7a49fd43-37a3-5e9f-9c0c-2cf9ba832f41",
        "expected_slug": (
            "api-onesource-administration-onesource-administration-access-control"
        ),
    },
)


def _fetch(url: str, *, timeout: float = 30.0, attempts: int = 3) -> bytes:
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
                time.sleep(0.4 * (attempt + 1))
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


def recover(
    output_dir: Path,
    *,
    fetch: Callable[[str], bytes] = _fetch,
    retrieved_at_utc: str | None = None,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "retrieved_at_utc": retrieved_at_utc
        or datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "authority": "official_public_thomson_reuters_developer_portal",
        "credentials_used": False,
        "entries": [],
    }

    for target in TARGETS:
        catalogue_id = target["catalogue_id"]
        metadata_url = (
            f"{CONTENT_BASE}/strapi/apis/{catalogue_id}?status=published"
        )
        metadata_bytes = fetch(metadata_url)
        metadata = json.loads(metadata_bytes.decode("utf-8"))
        slug = str(metadata.get("slug") or "")
        if slug != target["expected_slug"]:
            raise ValueError(f"unexpected catalogue slug for {catalogue_id}: {slug}")
        reference_slugs = _reference_slugs(metadata)
        if reference_slugs != [slug]:
            raise ValueError(
                f"unexpected API Reference links for {catalogue_id}: {reference_slugs}"
            )

        metadata_name = f"{slug}.metadata.raw.json"
        (output_dir / metadata_name).write_bytes(metadata_bytes)
        reference_url = f"{CONTENT_BASE}/strapi/{slug}/api-reference"
        reference_bytes = fetch(reference_url)
        reference_document = json.loads(reference_bytes.decode("utf-8"))
        if not isinstance(reference_document, list) or not reference_document:
            raise ValueError(f"no reference records returned for {catalogue_id}")
        reference_name = f"{slug}.reference.raw.json"
        (output_dir / reference_name).write_bytes(reference_bytes)

        entry: dict[str, Any] = {
            "catalogue_id": catalogue_id,
            "api_id": metadata.get("apiId"),
            "api_name": metadata.get("apiName"),
            "slug": slug,
            "last_updated": metadata.get("lastUpdated"),
            "metadata": {
                "source_url": metadata_url,
                "file": metadata_name,
                "bytes": len(metadata_bytes),
                "sha256": _sha256(metadata_bytes),
            },
            "reference": {
                "reference_id": slug,
                "transport": "catalog_embedded",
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
                    f"reference record {ordinal} for {catalogue_id} has no raw OpenAPI text"
                )
            raw_openapi = payload.encode("utf-8")
            spec = json.loads(payload)
            document_id = str(record.get("documentId") or f"ordinal-{ordinal}")
            version = str(record.get("version") or (spec.get("info") or {}).get("version") or "unknown")
            openapi_name = f"{slug}__{version}__{document_id}.openapi.raw.json"
            (output_dir / openapi_name).write_bytes(raw_openapi)
            canonical = _pretty_json(spec)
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
                    "path_count": len(spec.get("paths") or {}),
                    "raw_openapi_file": openapi_name,
                    "raw_openapi_bytes": len(raw_openapi),
                    "raw_openapi_sha256": _sha256(raw_openapi),
                    "canonical_pretty_bytes": len(canonical),
                    "canonical_pretty_sha256": _sha256(canonical),
                }
            )
        manifest["entries"].append(entry)

    manifest_bytes = _pretty_json(manifest)
    (output_dir / "manifest.json").write_bytes(manifest_bytes)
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
                "catalogue_count": len(manifest["entries"]),
                "document_count": sum(
                    len(entry["documents"]) for entry in manifest["entries"]
                ),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
