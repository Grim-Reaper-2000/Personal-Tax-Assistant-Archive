"""Canonical ONESOURCE Administration + Access Control live adapter.

This module binds only the public method/path pairs proven by the recovered
2026-08-24 contracts. Callers cannot choose methods, paths, origins, scopes, or
credentials. Human user/group access is deliberately separate from API-
application administration.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Callable, Mapping, Protocol, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .client_visibility import ClientVisibilityRoute
from .configuration import OneSourceTenant

ORGANIZATIONS_SCOPE = "urn:tr:onesource:auth:api:administration.organizations"
ACCESS_CONTROL_SCOPE = "urn:tr:onesource:auth:api:administration.accesscontrol"
ORGANIZATIONS_BASE = "/administration/organizations"
ACCESS_CONTROL_BASE = "/administration/access-control/v1"
MAX_RESPONSE_BYTES = 1_048_576
REQUEST_TIMEOUT_SECONDS = 15.0
PAGE_SIZE = 100


class AdministrationAccessAdapterError(RuntimeError):
    """Secret-safe failure at the canonical Administration adapter boundary."""


class ScopedTokenProvider(Protocol):
    def configured(self, *, tenant: OneSourceTenant) -> bool: ...
    def access_token(self, *, tenant: OneSourceTenant, scopes: Sequence[str]) -> str: ...


@dataclass(frozen=True)
class AdministrationAccessHttpResponse:
    status: int
    content_type: str
    body: Any


class AdministrationAccessHttpTransport(Protocol):
    def request(
        self,
        *,
        method: str,
        url: str,
        token: str,
        query: Mapping[str, Any] | None = None,
        body: Any = None,
    ) -> AdministrationAccessHttpResponse: ...


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


class UrllibAdministrationAccessHttpTransport:
    """HTTPS-only transport; fixed operation selection remains in the adapter."""

    def __init__(self) -> None:
        self._opener = build_opener(_RejectRedirects())

    def request(self, *, method: str, url: str, token: str, query=None, body=None):
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.query or parsed.fragment:
            raise AdministrationAccessAdapterError("unsupported_administration_access_url")
        if not (
            parsed.path.startswith(ORGANIZATIONS_BASE)
            or parsed.path.startswith(ACCESS_CONTROL_BASE)
        ):
            raise AdministrationAccessAdapterError("unsupported_administration_access_path")
        target = url
        if query:
            target += "?" + urlencode({k: v for k, v in query.items() if v is not None})
        headers = {
            "Accept": "application/json",
            "Authorization": "Bearer " + token,
            "User-Agent": "Agent-Josh governed-administration-access/1",
        }
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        request = Request(target, data=data, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                payload = response.read(MAX_RESPONSE_BYTES + 1)
                if len(payload) > MAX_RESPONSE_BYTES:
                    raise AdministrationAccessAdapterError("administration_access_response_too_large")
                content_type = str(response.headers.get("Content-Type") or "")
                decoded = json.loads(payload.decode("utf-8")) if payload else None
                return AdministrationAccessHttpResponse(int(response.status), content_type, decoded)
        except HTTPError as error:
            return AdministrationAccessHttpResponse(
                int(error.code), str((error.headers or {}).get("Content-Type") or ""), None
            )
        except (URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError) as error:
            raise AdministrationAccessAdapterError("administration_access_transport_failed") from error


@dataclass(frozen=True)
class AdministrationAccessDeploymentPolicy:
    """Defense-in-depth write switch; coordinator policy remains authoritative too."""

    writes_enabled: bool = False
    designation: str | None = None
    workspace_id: str | None = None
    tenant_id: str | None = None

    def allows(self, route: ClientVisibilityRoute) -> bool:
        return bool(
            self.writes_enabled
            and self.designation in {"demo", "test"}
            and route.designation == self.designation
            and route.workspace_id == self.workspace_id
            and route.tenant_id == self.tenant_id
        )


class OneSourceAdministrationAccessCapability:
    """Implements both governed human-access capability protocols."""

    def __init__(
        self,
        *,
        tenant_for_route: Callable[[ClientVisibilityRoute], OneSourceTenant],
        token_provider: ScopedTokenProvider,
        readiness_provider: Callable[[ClientVisibilityRoute], Mapping[str, Any]],
        policy: AdministrationAccessDeploymentPolicy | None = None,
        transport: AdministrationAccessHttpTransport | None = None,
    ) -> None:
        self._tenant_for_route = tenant_for_route
        self._token_provider = token_provider
        self._readiness_provider = readiness_provider
        self._policy = policy or AdministrationAccessDeploymentPolicy()
        self._transport = transport or UrllibAdministrationAccessHttpTransport()

    def readiness(self, *, route: ClientVisibilityRoute) -> Mapping[str, Any]:
        try:
            tenant = self._tenant(route)
            configured = self._token_provider.configured(tenant=tenant) is True
            external = dict(self._readiness_provider(route))
        except Exception:
            configured = False
            external = {}
        return {
            "configured": configured,
            "tenantRouteReady": bool(external.get("tenantRouteReady")),
            "entitlementReady": bool(external.get("entitlementReady")),
            "scopeReady": bool(external.get("scopeReady")),
            "featureReady": bool(external.get("featureReady")),
            "effectivePermissionReady": bool(external.get("effectivePermissionReady", True)),
            "writesEnabledByAdapterPolicy": self._policy.allows(route),
        }

    def search_users(self, *, route, query: str, limit: int):
        params = {"offset": 0, "limit": min(max(int(limit), 1), PAGE_SIZE)}
        if query:
            params["filter"] = query
        return self._paged(route, ORGANIZATIONS_SCOPE, "/v2/users", params)

    def search_groups(self, *, route, query: str, limit: int):
        params = {"offset": 0, "limit": min(max(int(limit), 1), PAGE_SIZE)}
        if query:
            params["name"] = query
        return self._paged(route, ORGANIZATIONS_SCOPE, "/groups", params)

    def read_client_access(self, *, route, client_id: str):
        cid = self._id(client_id)
        return {
            "users": self._paged(route, ACCESS_CONTROL_SCOPE, f"/clients/{cid}/assigned-users", {}),
            "groups": self._paged(route, ACCESS_CONTROL_SCOPE, f"/clients/{cid}/assigned-groups", {}),
        }

    def read_subject_clients(self, *, route, subject_kind: str, subject_id: str):
        sid = self._id(subject_id)
        if subject_kind == "user":
            path = f"/users/{sid}/assigned-clients"
        elif subject_kind == "group":
            path = f"/groups/{sid}/assigned-clients"
        else:
            raise AdministrationAccessAdapterError("unsupported_human_access_subject")
        return self._paged(route, ACCESS_CONTROL_SCOPE, path, {})

    def patch_subject_clients(self, *, route, subject_kind: str, subject_id: str, operation: str, client_id: str):
        sid = self._id(subject_id)
        cid = self._id(client_id)
        if subject_kind == "user":
            path = f"/users/{sid}/clients"
        elif subject_kind == "group":
            path = f"/groups/{sid}/clients"
        else:
            raise AdministrationAccessAdapterError("unsupported_human_access_subject")
        return self._patch(route, path, ({"op": self._op(operation), "clientId": cid},))

    def read_group_clients(self, *, route, group_id: str):
        return self.read_subject_clients(route=route, subject_kind="group", subject_id=group_id)

    def read_group_users(self, *, route, group_id: str):
        gid = self._id(group_id)
        return self._paged(route, ACCESS_CONTROL_SCOPE, f"/groups/{gid}/assigned-users", {})

    def list_products(self, *, route):
        return self._paged(route, ACCESS_CONTROL_SCOPE, "/products", {})

    def read_group_products(self, *, route, group_id: str):
        gid = self._id(group_id)
        return self._paged(route, ACCESS_CONTROL_SCOPE, f"/groups/{gid}/assigned-products", {})

    def read_group_permissions(self, *, route, group_id: str, product_id: str, client_id: str):
        gid = self._id(group_id)
        return self._paged(
            route,
            ACCESS_CONTROL_SCOPE,
            f"/groups/{gid}/permissions",
            {"productId": self._id(product_id), "clientId": self._id(client_id)},
        )

    def patch_group_clients(self, *, route, group_id: str, operations):
        gid = self._id(group_id)
        body = tuple({"op": self._op(item.get("op")), "clientId": self._id(item.get("clientId"))} for item in operations)
        return self._patch(route, f"/groups/{gid}/clients", body)

    def patch_group_products(self, *, route, group_id: str, operations):
        gid = self._id(group_id)
        body = tuple({"op": self._op(item.get("op")), "productId": self._id(item.get("productId"))} for item in operations)
        return self._patch(route, f"/groups/{gid}/assigned-products/bulk", body)

    def patch_group_permissions(self, *, route, group_id: str, operations):
        gid = self._id(group_id)
        if len(operations) > 100:
            raise AdministrationAccessAdapterError("permission_patch_exceeds_100_operations")
        body = tuple({"op": self._op(item.get("op")), "path": self._permission_path(item.get("path"))} for item in operations)
        return self._patch(route, f"/groups/{gid}/permissions", body)

    def _paged(self, route, scope: str, path: str, query: Mapping[str, Any]):
        rows: list[Mapping[str, Any]] = []
        offset = int(query.get("offset", 0) or 0)
        requested_limit = int(query.get("limit", PAGE_SIZE) or PAGE_SIZE)
        page_size = min(max(requested_limit, 1), PAGE_SIZE)
        while True:
            page_query = dict(query)
            page_query.update({"offset": offset, "limit": page_size})
            response = self._request(route, scope, "GET", path, query=page_query)
            self._require(response, {200}, "read")
            page = self._rows(response.body)
            rows.extend(page)
            if len(page) < page_size:
                break
            offset += page_size
            if offset > 100000:
                raise AdministrationAccessAdapterError("administration_access_pagination_limit_exceeded")
        return rows

    def _patch(self, route, path: str, body: Sequence[Mapping[str, Any]]):
        if not self._policy.allows(route):
            raise AdministrationAccessAdapterError("administration_access_writes_disabled")
        response = self._request(route, ACCESS_CONTROL_SCOPE, "PATCH", path, body=list(body))
        if response.status not in {204, 207}:
            raise AdministrationAccessAdapterError(f"administration_access_patch_http_{response.status}")
        return {"httpStatus": response.status, "credentialsOrTokensReturned": False}

    def _request(self, route, scope: str, method: str, path: str, *, query=None, body=None):
        tenant = self._tenant(route)
        base = tenant.api_base_url.rstrip("/")
        prefix = ORGANIZATIONS_BASE if scope == ORGANIZATIONS_SCOPE else ACCESS_CONTROL_BASE
        token = self._token_provider.access_token(tenant=tenant, scopes=(scope,))
        if not token:
            raise AdministrationAccessAdapterError("administration_access_token_unavailable")
        return self._transport.request(method=method, url=base + prefix + path, token=token, query=query, body=body)

    def _tenant(self, route: ClientVisibilityRoute) -> OneSourceTenant:
        tenant = self._tenant_for_route(route)
        if tenant.id != route.tenant_id or str(tenant.region) != route.region:
            raise AdministrationAccessAdapterError("administration_access_route_tenant_mismatch")
        return tenant

    @staticmethod
    def _require(response: AdministrationAccessHttpResponse, statuses: set[int], operation: str) -> None:
        if response.status not in statuses:
            raise AdministrationAccessAdapterError(f"administration_access_{operation}_http_{response.status}")

    @staticmethod
    def _rows(body: Any) -> list[Mapping[str, Any]]:
        if isinstance(body, list):
            return [dict(item) for item in body if isinstance(item, Mapping)]
        if isinstance(body, Mapping):
            for key in ("items", "value", "results", "data"):
                value = body.get(key)
                if isinstance(value, list):
                    return [dict(item) for item in value if isinstance(item, Mapping)]
        raise AdministrationAccessAdapterError("administration_access_collection_schema_unrecognized")

    @staticmethod
    def _id(value: Any) -> str:
        text = str(value or "").strip()
        if not text or len(text) > 255 or any(ch in text for ch in "/?#"):
            raise AdministrationAccessAdapterError("invalid_administration_access_identifier")
        return quote(text, safe="._:@-")

    @staticmethod
    def _op(value: Any) -> str:
        text = str(value or "")
        if text not in {"add", "remove"}:
            raise AdministrationAccessAdapterError("invalid_administration_access_patch_operation")
        return text

    @staticmethod
    def _permission_path(value: Any) -> str:
        text = str(value or "")
        if not text.startswith("/") or len(text) > 1024 or "?" in text or "#" in text:
            raise AdministrationAccessAdapterError("invalid_administration_permission_path")
        return text
