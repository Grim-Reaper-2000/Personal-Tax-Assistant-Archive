"""Credential-free client for the public Thomson Reuters Developer Portal."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


PORTAL_BASE = "https://developers.thomsonreuters.com"
CONTENT_BASE = "https://api.thomsonreuters.com/developer-experience/content/v1"
TOKEN_URL = "https://api.thomsonreuters.com/coveo/search/v1/token"
COVEO_ORGANIZATION = "thomsonreuterscorporationproductionqtwil74p"
COVEO_SEARCH_URL = (
    "https://platform.cloud.coveo.com/rest/search/v2?"
    + urlencode({"organizationId": COVEO_ORGANIZATION})
)
DEFAULT_PRODUCTS = (
    "HighQ",
    "ONESOURCE",
    "ONESOURCE Administration",
    "ONESOURCE Calendar",
    "ONESOURCE Corporate Tax",
    "ONESOURCE Data Hub",
    "ONESOURCE DataFlow",
    "ONESOURCE Documents",
    "ONESOURCE General Ledger Manager",
    "ONESOURCE Income Tax",
    "ONESOURCE Statutory Reporting",
    "ONESOURCE Tax Provision",
    "ONESOURCE Tax Provision Classic",
    "ONESOURCE Workflow",
)
HIGHQ_MCP_PAGE_ID = "mcp-highq-highq-mcp"
HIGHQ_MCP_PAGE_URL = f"{PORTAL_BASE}/pages/mcps/{HIGHQ_MCP_PAGE_ID}"
HIGHQ_MCP_CONTENT_URL = (
    f"{CONTENT_BASE}/strapi/mcp/{HIGHQ_MCP_PAGE_ID}?"
    + urlencode({"status": "published"})
)


@dataclass(frozen=True)
class PublicPortalError(Exception):
    """A public portal request failed without exposing response contents."""

    message: str
    status: int | None = None
    url: str | None = None

    def __str__(self) -> str:
        status = f"HTTP {self.status}: " if self.status else ""
        return f"{status}{self.message}"


class PublicPortalClient:
    """Small standard-library HTTP client with bounded retries."""

    def __init__(
        self,
        *,
        timeout: float = 30.0,
        retries: int = 3,
        delay: float = 0.1,
        user_agent: str = "Personal-Tax-Assistant portal-watcher/0.1 (+public-source)",
    ) -> None:
        self.timeout = timeout
        self.retries = retries
        self.delay = delay
        self.user_agent = user_agent

    def request_json(
        self,
        url: str,
        *,
        method: str = "GET",
        body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        encoded = None if body is None else json.dumps(body).encode("utf-8")
        request_headers = {
            "Accept": "application/json",
            "User-Agent": self.user_agent,
            **({"Content-Type": "application/json"} if body is not None else {}),
            **(headers or {}),
        }
        last_error: Exception | None = None
        for attempt in range(self.retries):
            try:
                request = Request(
                    url,
                    data=encoded,
                    headers=request_headers,
                    method=method,
                )
                with urlopen(request, timeout=self.timeout) as response:
                    return json.loads(response.read().decode("utf-8"))
            except HTTPError as error:
                last_error = PublicPortalError(
                    "public request was rejected",
                    status=error.code,
                    url=url,
                )
                if error.code < 500 and error.code != 429:
                    break
            except (URLError, TimeoutError, json.JSONDecodeError) as error:
                last_error = PublicPortalError(type(error).__name__, url=url)
            if attempt + 1 < self.retries:
                time.sleep(0.4 * (attempt + 1))
        if isinstance(last_error, PublicPortalError):
            raise last_error
        raise PublicPortalError("public request failed", url=url)

    def discover_catalog(
        self, products: Iterable[str] = DEFAULT_PRODUCTS
    ) -> list[dict[str, Any]]:
        """Rediscover selected catalogue entries through the portal's public search."""

        token_document = self.request_json(
            TOKEN_URL,
            method="POST",
            body={"searchHub": "TRDevXSearch"},
        )
        token = token_document.get("token") if isinstance(token_document, dict) else None
        if not token:
            raise PublicPortalError("public catalogue token was not returned", url=TOKEN_URL)

        search = self.request_json(
            COVEO_SEARCH_URL,
            method="POST",
            headers={"Authorization": f"Bearer {token}"},
            body={
                "searchHub": "TRDevXSearch",
                "aq": "@tr_devx_type==api",
                "fieldsToInclude": [
                    "tr_devx_apiid",
                    "tr_devx_products",
                    "tr_devx_industry",
                    "tr_devx_description",
                    "tr_devx_type",
                ],
                "numberOfResults": 1000,
            },
        )
        allowed = set(products)
        discovered: dict[str, dict[str, Any]] = {}
        for result in search.get("results", []):
            raw = result.get("raw") or {}
            api_id = _first(raw.get("tr_devx_apiid"))
            result_products = _strings(raw.get("tr_devx_products"))
            matched_products = sorted(allowed.intersection(result_products))
            if not api_id or not matched_products:
                continue
            existing = discovered.get(api_id)
            if existing:
                existing["products"] = sorted(
                    set(existing["products"]).union(matched_products)
                )
                continue
            discovered[api_id] = {
                "apiPageId": api_id,
                "catalogTitle": result.get("title") or api_id,
                "products": matched_products,
                "description": _first(raw.get("tr_devx_description")) or "",
                "industry": _first(raw.get("tr_devx_industry")) or "",
                "apiPageUrl": f"{PORTAL_BASE}/pages/api-catalog/{api_id}",
                "metadataUrl": (
                    f"{CONTENT_BASE}/strapi/apis/{api_id}?"
                    + urlencode({"status": "published"})
                ),
            }
        return sorted(discovered.values(), key=lambda item: item["apiPageId"].lower())

    def discover_mcp_catalog(
        self, products: Iterable[str] = ("HighQ",)
    ) -> list[dict[str, Any]]:
        """Discover published MCP entries through the credential-free portal search index."""

        token_document = self.request_json(
            TOKEN_URL,
            method="POST",
            body={"searchHub": "TRDevXSearch"},
        )
        token = token_document.get("token") if isinstance(token_document, dict) else None
        if not token:
            raise PublicPortalError("public catalogue token was not returned", url=TOKEN_URL)
        search = self.request_json(
            COVEO_SEARCH_URL,
            method="POST",
            headers={"Authorization": f"Bearer {token}"},
            body={
                "searchHub": "TRDevXSearch",
                "aq": "@tr_devx_type==mcp",
                "fieldsToInclude": [
                    "tr_devx_products",
                    "tr_devx_capabilities",
                    "tr_devx_description",
                    "tr_devx_acc_level",
                    "tr_devx_type",
                    "permanentid",
                    "transactionid",
                    "sysindexeddate",
                    "rsspublishdate",
                ],
                "numberOfResults": 1000,
            },
        )
        allowed = set(products)
        entries = []
        for result in search.get("results", []):
            raw = result.get("raw") or {}
            result_products = sorted(allowed.intersection(_strings(raw.get("tr_devx_products"))))
            if not result_products:
                continue
            raw_url = str(result.get("clickUri") or raw.get("clickableuri") or "")
            page_id = raw_url.rstrip("/").rsplit("/", 1)[-1] if raw_url else ""
            if not page_id:
                continue
            page_url = f"{PORTAL_BASE}/pages/mcps/{page_id}"
            entries.append(
                {
                    "sourceId": page_id,
                    "sourceType": "MCP",
                    "title": result.get("title") or raw.get("tr_devx_title") or page_id,
                    "products": result_products,
                    "description": result.get("excerpt") or raw.get("description") or "",
                    "capabilities": sorted(_strings(raw.get("tr_devx_capabilities"))),
                    "pageUrl": page_url,
                    "contentUrl": f"{CONTENT_BASE}/strapi/mcp/{page_id}?status=published",
                    "accessLevel": raw.get("tr_devx_acc_level"),
                    "searchPermanentId": raw.get("permanentid"),
                    "searchTransactionId": str(raw.get("transactionid") or "") or None,
                    "searchIndexedAtEpochMs": raw.get("sysindexeddate"),
                    "searchPublishedAtEpochMs": raw.get("rsspublishdate"),
                }
            )
        return sorted(entries, key=lambda item: item["sourceId"].lower())

    def get_metadata(self, api_page_id: str) -> Any:
        return self.request_json(
            f"{CONTENT_BASE}/strapi/apis/{api_page_id}?"
            + urlencode({"status": "published"})
        )

    def get_reference(self, reference_id: str) -> Any:
        return self.request_json(
            f"{CONTENT_BASE}/documents/api-reference/{reference_id}"
        )

    def get_catalog_reference(self, api_slug: str) -> Any:
        """Retrieve a current catalogue-embedded API Reference by API slug."""

        return self.request_json(
            f"{CONTENT_BASE}/strapi/{api_slug}/api-reference"
        )

    def get_mcp_metadata(self, source_id: str) -> Any:
        return self.request_json(
            f"{CONTENT_BASE}/strapi/mcp/{source_id}?"
            + urlencode({"status": "published"})
        )

    def pause(self) -> None:
        if self.delay:
            time.sleep(self.delay)


def collect_reference_ids(node: Any) -> list[str]:
    """Collect API Reference link identifiers from nested public metadata."""

    found: set[str] = set()

    def visit(value: Any) -> None:
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            if value.get("Type") == "link" and isinstance(value.get("Content"), str):
                content = value["Content"].strip()
                if content:
                    found.add(content)
            for child in value.values():
                visit(child)

    visit(node)
    return sorted(found)


def expand_reference_records(node: Any) -> list[dict[str, Any]]:
    """Flatten the public reference response into versioned OpenAPI records."""

    expanded: list[dict[str, Any]] = []

    def visit(value: Any, context: dict[str, Any]) -> None:
        if isinstance(value, list):
            for item in value:
                visit(item, context)
            return
        if not isinstance(value, dict):
            return
        next_context = {
            "sourceRecordId": value.get("documentId")
            or value.get("_id")
            or context.get("sourceRecordId"),
            "sourceTitle": value.get("title") or context.get("sourceTitle"),
            "sourceVersion": value.get("version") or context.get("sourceVersion"),
            "default": value.get("default", context.get("default", False)),
        }
        payload = value.get("openApi", value.get("openapi", value.get("swagger")))
        if payload is not None:
            expanded.append({**next_context, "payload": payload})
        if "documents" in value:
            visit(value["documents"], next_context)

    visit(node, {})
    # Preserve the portal's published order. The original extraction used this
    # order to number multiple records, so it is part of baseline identity.
    return expanded


def parse_openapi(payload: Any) -> dict[str, Any]:
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, str):
        parsed = json.loads(payload)
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("public reference record did not contain an OpenAPI object")


def _strings(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item is not None]
    if value is None:
        return []
    return [str(value)]


def _first(value: Any) -> str | None:
    values = _strings(value)
    return values[0] if values else None
