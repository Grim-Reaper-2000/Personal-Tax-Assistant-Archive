"""Deployment-owned vertical slice for the canonical Platform entity-list read.

The adapter binds exactly one canonical action to one documented Common Entities
operation.  It has no caller-supplied URL/method escape hatch and never returns token
or credential material.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any, Mapping, Protocol, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .configuration import (
    ClientManagerSupport,
    DiscoveryMode,
    OneSourceTenant,
    ProductFamily,
    SecretStore,
    client_manager_route,
)
from .capability_reconciliation import reconcile_platform_actions
from .platform_foundation import Mode
from .platform_runner import ControlledToolRunner
from .settings_service import SettingsService
from .website_security import AuthenticatedPrincipal, HostAuthorizer, PermissionSnapshot


PLATFORM_ENTITIES_ACTION_ID = "platform.entities.list"
COMMON_ENTITIES_PATH = "/administration/v1/entities"
CLIENT_MANAGER_DIRECTORY_PATH = "/administration/organizations/clients"
COMMON_ENTITIES_API_TITLE = "Common Entities service"
COMMON_ENTITIES_API_VERSION = "1.0"
COMMON_ENTITIES_CAPABILITY_ID = "tr-public:2e8620d7d0c0beb48aa74d9096949f365aa0c39c2544ea58cf4a1438ae3bcad5"
PLATFORM_ENTITIES_SCOPE = "urn:tr:onesource:auth:api:administration.entities"
PLATFORM_ORGANIZATIONS_SCOPE = "urn:tr:onesource:auth:api:administration.organizations"
CLIENT_SCOPE_PREFIX = "urn:tr:onesourcetax:auth:client:"
PLATFORM_MACHINE_PERMISSION = "platform.entities.read"
MAX_ENTITY_PAGE = 100
MAX_CLIENT_DIRECTORY_PAGE = 200
MAX_RESPONSE_BYTES = 1_048_576
REQUEST_TIMEOUT_SECONDS = 15.0
_SORT = re.compile(r"[+-]?(?:id|code|name|status|effective_date)")
_SAFE_CLIENT_MANAGER_DIRECTORY_HTTP_BLOCKER = re.compile(
    r"client_manager_directory_http_[1-5][0-9]{2}"
)
_SAFE_ENTITY_FIELDS = ("id", "unit_guid", "code", "name", "status", "country", "effective_date")


class PlatformEntitiesAdapterError(RuntimeError):
    """Safe failure code for the focused Platform entities adapter."""


def platform_entities_scopes(
    tenant: OneSourceTenant,
    client_number: str | None = None,
) -> tuple[str, ...]:
    """Bind Entities and, for Client Manager, the selected Client Number scope."""
    scopes = [PLATFORM_ENTITIES_SCOPE]
    if client_number is not None:
        number = str(client_number).strip()
        if (
            not number
            or len(number) > 128
            or any(character.isspace() or character == "," or ord(character) < 32 for character in number)
        ):
            raise PlatformEntitiesAdapterError("client_number_invalid_for_scope")
        scopes.append(CLIENT_SCOPE_PREFIX + number)
    return tuple(scopes)


class PlatformAccessTokenProvider(Protocol):
    """Deployment-owned OAuth implementation using server-held credentials."""

    def configured(self, *, tenant: OneSourceTenant) -> bool: ...

    def configuration_blocker(self, *, tenant: OneSourceTenant) -> str | None: ...

    def auth_mode(self, *, tenant: OneSourceTenant) -> str: ...

    def access_token(
        self,
        *,
        tenant: OneSourceTenant,
        scopes: Sequence[str],
    ) -> str: ...


class ClientManagerDirectory(Protocol):
    """Product-specific runtime evidence and existing-client discovery seam."""

    def snapshot(self, *, tenant: OneSourceTenant, product: ProductFamily) -> Mapping[str, Any]: ...


@dataclass(frozen=True)
class ClientManagerDirectoryHttpResponse:
    status: int
    content_type: str
    body: Any


class ClientManagerDirectoryHttpTransport(Protocol):
    """Narrow transport for the supported regional client-directory read."""

    def get_clients(
        self,
        *,
        url: str,
        token: str,
        query: Mapping[str, Any],
        timeout_seconds: float,
        max_response_bytes: int,
    ) -> ClientManagerDirectoryHttpResponse: ...


@dataclass(frozen=True)
class PlatformEntitiesHttpResponse:
    status: int
    content_type: str
    body: Any


class PlatformEntitiesHttpTransport(Protocol):
    """Narrow GET-only transport; callers cannot select arbitrary operations."""

    def get_entities(
        self,
        *,
        url: str,
        token: str,
        query: Mapping[str, Any],
        client_id: str | None,
        client_number: str | None,
        timeout_seconds: float,
        max_response_bytes: int,
    ) -> PlatformEntitiesHttpResponse: ...


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


class UrllibClientManagerDirectoryHttpTransport:
    """Production transport restricted to active Client Manager discovery."""

    def __init__(self) -> None:
        self._opener = build_opener(_RejectRedirects())

    def get_clients(
        self,
        *,
        url: str,
        token: str,
        query: Mapping[str, Any],
        timeout_seconds: float,
        max_response_bytes: int,
    ) -> ClientManagerDirectoryHttpResponse:
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.query
            or parsed.fragment
            or not parsed.path.endswith(CLIENT_MANAGER_DIRECTORY_PATH)
        ):
            raise PlatformEntitiesAdapterError("unsupported_client_manager_directory_url")
        request = Request(
            url + "?" + urlencode(query),
            headers={
                "Accept": "application/json",
                "Authorization": "Bearer " + token,
                "User-Agent": "Agent-Josh client-manager-directory/1",
            },
            method="GET",
        )
        try:
            with self._opener.open(request, timeout=timeout_seconds) as response:
                payload = response.read(max_response_bytes + 1)
                if len(payload) > max_response_bytes:
                    raise PlatformEntitiesAdapterError("client_manager_directory_response_too_large")
                content_type = str(response.headers.get("Content-Type") or "")
                body = json.loads(payload.decode("utf-8")) if payload else {}
                return ClientManagerDirectoryHttpResponse(int(response.status), content_type, body)
        except HTTPError as error:
            headers = error.headers or {}
            return ClientManagerDirectoryHttpResponse(
                int(error.code),
                str(headers.get("Content-Type") or ""),
                None,
            )
        except (URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError) as error:
            raise PlatformEntitiesAdapterError("client_manager_directory_transport_failed") from error


class OneSourceClientManagerDirectory:
    """Discover bounded active clients through the supported regional directory."""

    def __init__(
        self,
        token_provider: PlatformAccessTokenProvider,
        *,
        transport: ClientManagerDirectoryHttpTransport | None = None,
    ) -> None:
        self._token_provider = token_provider
        self._transport = transport or UrllibClientManagerDirectoryHttpTransport()
        self._snapshots: dict[str, Mapping[str, Any]] = {}

    def snapshot(self, *, tenant: OneSourceTenant, product: ProductFamily) -> Mapping[str, Any]:
        if product is not ProductFamily.PLATFORM:
            raise PlatformEntitiesAdapterError("unsupported_client_manager_directory_product")
        cached = self._snapshots.get(tenant.id)
        if cached is not None:
            return cached
        token = str(
            self._token_provider.access_token(
                tenant=tenant,
                scopes=(PLATFORM_ORGANIZATIONS_SCOPE,),
            )
        ).strip()
        if not token or len(token) > 16_384:
            raise PlatformEntitiesAdapterError("access_token_unavailable")
        response = self._transport.get_clients(
            url=tenant.api_base_url.rstrip("/") + CLIENT_MANAGER_DIRECTORY_PATH,
            token=token,
            query={
                "offset": 0,
                "limit": MAX_CLIENT_DIRECTORY_PAGE,
                "sortBy": "name asc",
                "status": 1,
            },
            timeout_seconds=REQUEST_TIMEOUT_SECONDS,
            max_response_bytes=MAX_RESPONSE_BYTES,
        )
        if response.status != 200:
            raise PlatformEntitiesAdapterError(f"client_manager_directory_http_{response.status}")
        if "json" not in response.content_type.lower():
            raise PlatformEntitiesAdapterError("client_manager_directory_non_json_response")
        body = response.body
        if not isinstance(body, Mapping) or not isinstance(body.get("items"), list):
            raise PlatformEntitiesAdapterError("client_manager_directory_contract_mismatch")
        items = []
        for raw in body["items"][:MAX_CLIENT_DIRECTORY_PAGE]:
            if not isinstance(raw, Mapping) or raw.get("status") != 1:
                continue
            client_id = str(raw.get("id") or "").strip()
            client_number = str(raw.get("number") or "").strip()
            if not client_id or len(client_id) > 128 or not client_number or len(client_number) > 128:
                continue
            items.append(
                {
                    "id": client_id,
                    "number": client_number,
                    "label": str(raw.get("name") or client_number)[:256],
                }
            )
        snapshot = {"detected": True, "items": items}
        self._snapshots[tenant.id] = snapshot
        return snapshot


class UrllibPlatformEntitiesHttpTransport:
    """Production transport restricted to the Common Entities list operation."""

    def __init__(self) -> None:
        self._opener = build_opener(_RejectRedirects())

    def get_entities(
        self,
        *,
        url: str,
        token: str,
        query: Mapping[str, Any],
        client_id: str | None,
        client_number: str | None,
        timeout_seconds: float,
        max_response_bytes: int,
    ) -> PlatformEntitiesHttpResponse:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.query or parsed.fragment or not parsed.path.endswith(COMMON_ENTITIES_PATH):
            raise PlatformEntitiesAdapterError("unsupported_platform_entities_url")
        headers = {
            "Accept": "application/json",
            "Authorization": "Bearer " + token,
            "User-Agent": "Agent-Josh platform-entities-adapter/1",
        }
        if client_id is not None:
            headers["X-ONESOURCE-Client-Id"] = str(client_id)
            headers["X-ONESOURCE-Client-Number"] = str(client_number)
        request_url = url + "?" + urlencode(query)
        request = Request(request_url, headers=headers, method="GET")
        try:
            with self._opener.open(request, timeout=timeout_seconds) as response:
                payload = response.read(max_response_bytes + 1)
                if len(payload) > max_response_bytes:
                    raise PlatformEntitiesAdapterError("platform_entities_response_too_large")
                content_type = str(response.headers.get("Content-Type") or "")
                body = json.loads(payload.decode("utf-8")) if payload else {}
                return PlatformEntitiesHttpResponse(int(response.status), content_type, body)
        except HTTPError as error:
            headers = error.headers or {}
            return PlatformEntitiesHttpResponse(int(error.code), str(headers.get("Content-Type") or ""), None)
        except (URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError) as error:
            raise PlatformEntitiesAdapterError("platform_entities_transport_failed") from error


class OneSourcePlatformEntitiesAdapter:
    """Exact adapter for ``platform.entities.list`` only."""

    def __init__(
        self,
        settings: SettingsService,
        secrets: SecretStore,
        *,
        token_provider: PlatformAccessTokenProvider,
        transport: PlatformEntitiesHttpTransport,
    ) -> None:
        self.settings = settings
        self.secrets = secrets
        self.token_provider = token_provider
        self.transport = transport

    def configuration_state(self, tenant_id: str | None = None) -> dict[str, Any]:
        config = self.settings.store.load()
        route = config.product_routes.get(ProductFamily.PLATFORM)
        if route is None:
            return self._state(False, "platform_product_route_required")
        candidate_ids = (route.tenant_id, *route.fallback_tenant_ids)
        selected_id = tenant_id or route.tenant_id
        if selected_id not in candidate_ids or selected_id not in config.tenants:
            return self._state(False, "selected_tenant_not_in_platform_route")
        tenant = config.tenants[selected_id]
        blocker_for = getattr(self.token_provider, "configuration_blocker", None)
        try:
            blocker = blocker_for(tenant=tenant) if callable(blocker_for) else None
            token_provider_ready = blocker is None and self.token_provider.configured(tenant=tenant) is True
        except Exception:
            blocker = None
            token_provider_ready = False
        if not token_provider_ready:
            return self._state(False, str(blocker or "oauth_credentials_required"))
        test = config.connection_tests.get(f"onesource_tenant:{tenant.id}")
        if test is None or not test.connected:
            return self._state(False, "connected_tenant_test_required")
        auth_mode_for = getattr(self.token_provider, "auth_mode", None)
        try:
            auth_mode = auth_mode_for(tenant=tenant) if callable(auth_mode_for) else "deployment_owned"
        except Exception:
            auth_mode = "deployment_owned"
        return {
            **self._state(True, None),
            "tenantId": tenant.id,
            "product": ProductFamily.PLATFORM.value,
            "oauthAuthMode": auth_mode,
            "credentialAvailableServerSide": True,
            "liveValidated": False,
        }

    def configured(self) -> bool:
        return bool(self.configuration_state().get("configured"))

    def configured_for_context(self, context: Mapping[str, Any]) -> bool:
        tenant_id = context.get("tenant_id")
        if tenant_id is not None and (not isinstance(tenant_id, str) or not tenant_id):
            return False
        return bool(self.configuration_state(tenant_id).get("configured"))

    def invoke(
        self,
        *,
        action_id: str,
        binding: Mapping[str, Any],
        context: Mapping[str, Any],
        payload: Mapping[str, Any],
        prior_result: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        self._validate_binding(action_id, binding, prior_result)
        tenant_id = str(context.get("tenant_id") or "")
        state = self.configuration_state(tenant_id)
        if not state["configured"]:
            raise PlatformEntitiesAdapterError(str(state["blocker"]))
        config = self.settings.store.load()
        tenant = config.tenants[tenant_id]
        client_mode = str(context.get("client_manager_mode") or DiscoveryMode.NATIVE.value)
        client_id, client_number = self._client_headers(client_mode, context)
        scopes = platform_entities_scopes(tenant, client_number)
        token = str(self.token_provider.access_token(tenant=tenant, scopes=scopes)).strip()
        if not token or len(token) > 16_384:
            raise PlatformEntitiesAdapterError("access_token_unavailable")
        query = self._query(payload)
        response = self.transport.get_entities(
            url=tenant.api_base_url.rstrip("/") + COMMON_ENTITIES_PATH,
            token=token,
            query=query,
            client_id=client_id,
            client_number=client_number,
            timeout_seconds=REQUEST_TIMEOUT_SECONDS,
            max_response_bytes=MAX_RESPONSE_BYTES,
        )
        if response.status != 200:
            raise PlatformEntitiesAdapterError(f"platform_entities_http_{response.status}")
        if "json" not in response.content_type.lower():
            raise PlatformEntitiesAdapterError("platform_entities_non_json_response")
        return self._normalize(response.body, query, tenant_id, client_mode, client_id)

    @staticmethod
    def _state(configured: bool, blocker: str | None) -> dict[str, Any]:
        return {
            "declared": True,
            "implemented": True,
            "configured": configured,
            "contractExecutionReady": True,
            "executionReady": configured,
            "liveValidated": False,
            "blocker": blocker,
        }

    @staticmethod
    def _validate_binding(action_id: str, binding: Mapping[str, Any], prior_result: Mapping[str, Any] | None) -> None:
        if prior_result is not None:
            raise PlatformEntitiesAdapterError("read_adapter_does_not_accept_prior_result")
        expected = {
            "action_id": PLATFORM_ENTITIES_ACTION_ID,
            "capability": COMMON_ENTITIES_CAPABILITY_ID,
            "method": "GET",
            "path": COMMON_ENTITIES_PATH,
            "api_title": COMMON_ENTITIES_API_TITLE,
            "api_version": COMMON_ENTITIES_API_VERSION,
        }
        actual = {
            "action_id": action_id,
            "capability": binding.get("capabilityId"),
            "method": binding.get("method"),
            "path": binding.get("path"),
            "api_title": binding.get("apiTitle"),
            "api_version": binding.get("apiVersion"),
        }
        if actual != expected:
            raise PlatformEntitiesAdapterError("platform_entities_binding_mismatch")

    @staticmethod
    def _query(payload: Mapping[str, Any]) -> dict[str, Any]:
        allowed = {"offset", "limit", "sort", "include_disabled"}
        if set(payload) - allowed:
            raise PlatformEntitiesAdapterError("unsupported_platform_entities_input")
        try:
            offset = int(payload.get("offset", 0))
            limit = int(payload.get("limit", MAX_ENTITY_PAGE))
        except (TypeError, ValueError) as error:
            raise PlatformEntitiesAdapterError("invalid_platform_entities_pagination") from error
        sort = str(payload.get("sort", "id"))
        include_disabled = payload.get("include_disabled", False)
        if offset < 0 or limit < 1 or limit > MAX_ENTITY_PAGE or not _SORT.fullmatch(sort):
            raise PlatformEntitiesAdapterError("invalid_platform_entities_pagination")
        if not isinstance(include_disabled, bool):
            raise PlatformEntitiesAdapterError("invalid_include_disabled")
        return {"offset": offset, "limit": limit, "sort": sort, "include_disabled": include_disabled}

    @staticmethod
    def _client_headers(mode: str, context: Mapping[str, Any]) -> tuple[str | None, str | None]:
        if mode == DiscoveryMode.NATIVE.value:
            return None, None
        if mode != DiscoveryMode.CLIENT_MANAGER.value:
            raise PlatformEntitiesAdapterError("client_manager_readiness_unresolved")
        client_id = str(context.get("client_id") or "").strip()
        client_number = str(context.get("client_number") or "").strip()
        if not client_id or len(client_id) > 128 or not client_number or len(client_number) > 128:
            raise PlatformEntitiesAdapterError("client_selection_required")
        return client_id, client_number

    @classmethod
    def _normalize(
        cls,
        body: Any,
        query: Mapping[str, Any],
        tenant_id: str,
        client_mode: str,
        client_id: str | None,
    ) -> dict[str, Any]:
        if not isinstance(body, Mapping) or not isinstance(body.get("items"), list):
            raise PlatformEntitiesAdapterError("platform_entities_contract_mismatch")
        if body.get("error"):
            raise PlatformEntitiesAdapterError("platform_entities_reported_error")
        raw_items = list(body["items"])
        limit = int(query["limit"])
        normalized = [cls._entity(item) for item in raw_items[:limit]]
        meta = body.get("_meta") if isinstance(body.get("_meta"), Mapping) else {}
        total = cls._non_negative_int(meta.get("total_results"), len(raw_items))
        items_count = cls._non_negative_int(meta.get("items_count"), len(raw_items))
        return {
            "contract": "onesource_common_entities_list_v1",
            "items": normalized,
            "page": {
                "offset": int(query["offset"]),
                "limit": limit,
                "returned": len(normalized),
                "reportedItems": items_count,
                "reportedTotal": total,
                "truncatedByAdapter": len(raw_items) > limit,
            },
            "route": {
                "tenantId": tenant_id,
                "clientManagerMode": client_mode,
                "clientId": client_id,
            },
            "transport": {"httpStatus": 200, "json": True, "bounded": True},
            "credentialsOrTokensReturned": False,
        }

    @staticmethod
    def _entity(value: Any) -> dict[str, Any]:
        if not isinstance(value, Mapping):
            raise PlatformEntitiesAdapterError("platform_entities_contract_mismatch")
        item = {}
        for field in _SAFE_ENTITY_FIELDS:
            raw = value.get(field)
            item[field] = None if raw is None else str(raw)[:256]
        apps = value.get("related_apps")
        item["relatedApps"] = [str(entry)[:128] for entry in apps[:20]] if isinstance(apps, list) else []
        return item

    @staticmethod
    def _non_negative_int(value: Any, fallback: int) -> int:
        try:
            result = int(value)
        except (TypeError, ValueError):
            result = fallback
        return max(0, result)


def verify_platform_entities_read(
    action_id: str,
    context: Mapping[str, Any],
    payload: Mapping[str, Any],
    execution_result: Mapping[str, Any],
    readback_result: Mapping[str, Any],
) -> bool:
    """Validate the bounded normalized read result; mutation readback is not applicable."""
    if action_id != PLATFORM_ENTITIES_ACTION_ID or execution_result is not readback_result:
        return False
    if execution_result.get("contract") != "onesource_common_entities_list_v1":
        return False
    if execution_result.get("credentialsOrTokensReturned") is not False:
        return False
    if execution_result.get("route", {}).get("tenantId") != context.get("tenant_id"):
        return False
    if execution_result.get("transport") != {"httpStatus": 200, "json": True, "bounded": True}:
        return False
    items = execution_result.get("items")
    page = execution_result.get("page") or {}
    return isinstance(items, list) and len(items) <= MAX_ENTITY_PAGE and page.get("returned") == len(items)


class PlatformEntitiesVerticalSlice:
    """Compose Administration routing, context selection, permissions, and runner."""

    def __init__(
        self,
        settings: SettingsService,
        authorizer: HostAuthorizer,
        runner: ControlledToolRunner,
        adapter: OneSourcePlatformEntitiesAdapter,
        *,
        client_manager_directory: ClientManagerDirectory | None = None,
    ) -> None:
        self.settings = settings
        self.authorizer = authorizer
        self.runner = runner
        self.adapter = adapter
        self.client_manager_directory = client_manager_directory

    def resolve_context(
        self,
        principal: AuthenticatedPrincipal,
        *,
        tenant_id: str | None = None,
        client_id: int | str | None = None,
        client_context_required: bool = False,
        auto_select_client: bool = False,
    ) -> dict[str, Any]:
        permissions = self._permissions(principal)
        config = self.settings.store.load()
        route = config.product_routes.get(ProductFamily.PLATFORM)
        if route is None:
            return self._resolution("blocked_configuration", "platform_product_route_required", permissions)
        candidates = [
            {"id": config.tenants[item_id].id, "label": config.tenants[item_id].label, "region": config.tenants[item_id].region.value}
            for item_id in (route.tenant_id, *route.fallback_tenant_ids)
        ]
        if tenant_id is None:
            return {
                **self._resolution("awaiting_tenant_selection", None, permissions),
                "resolver": {"operation": "select_existing", "key": "tenant_id", "items": candidates},
            }
        selected = next((item for item in candidates if item["id"] == tenant_id), None)
        if selected is None:
            return self._resolution("blocked_context", "selected_tenant_not_in_platform_route", permissions)
        configured = self.adapter.configuration_state(tenant_id)
        if not configured["configured"]:
            return self._resolution("blocked_configuration", str(configured["blocker"]), permissions)
        tenant = config.tenants[tenant_id]
        known_client_manager_route = bool(
            tenant.client_manager_enabled
            and route.client_manager_support is ClientManagerSupport.SUPPORTED
            and route.discovery_mode is DiscoveryMode.CLIENT_MANAGER
        )
        if not known_client_manager_route and not client_context_required:
            if client_id is not None:
                return {
                    **self._resolution(
                        "blocked_context",
                        "client_context_not_supported_for_tenant_route",
                        permissions,
                    ),
                    "tenant": selected,
                }
            context = {"tenant_id": tenant_id, "client_manager_mode": DiscoveryMode.NATIVE.value}
            return {
                **self._resolution("ready", None, permissions),
                "tenant": selected,
                "context": context,
                "clientManager": {
                    "mode": DiscoveryMode.NATIVE.value,
                    "ready": True,
                    "resolution": "tenant_level",
                },
            }
        cm = self._client_manager(tenant, route)
        if cm["state"].startswith("blocked_"):
            return {**self._resolution(cm["state"], cm["blocker"], permissions), "tenant": selected}
        if cm["mode"] == DiscoveryMode.CLIENT_MANAGER.value:
            items = cm["items"]
            if client_id is None and auto_select_client:
                client_id = items[0]["id"]
            if client_id is None:
                return {
                    **self._resolution("awaiting_client_selection", None, permissions),
                    "tenant": selected,
                    "resolver": {"operation": "select_existing", "key": "client_id", "items": items},
                }
            chosen = next((item for item in items if str(item["id"]) == str(client_id)), None)
            if chosen is None:
                return self._resolution("blocked_context", "selected_client_not_available", permissions)
            context = {
                "tenant_id": tenant_id,
                "client_manager_mode": DiscoveryMode.CLIENT_MANAGER.value,
                "client_id": chosen["id"],
                "client_number": chosen["number"],
            }
        else:
            context = {"tenant_id": tenant_id, "client_manager_mode": DiscoveryMode.NATIVE.value}
        return {
            **self._resolution("ready", None, permissions),
            "tenant": selected,
            "context": context,
            "clientManager": {"mode": context["client_manager_mode"], "ready": True},
        }

    def plan(
        self,
        principal: AuthenticatedPrincipal,
        *,
        tenant_id: str,
        client_id: int | str | None = None,
        client_context_required: bool = False,
        auto_select_client: bool = False,
        query: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        resolved = self.resolve_context(
            principal,
            tenant_id=tenant_id,
            client_id=client_id,
            client_context_required=client_context_required,
            auto_select_client=auto_select_client,
        )
        if resolved["state"] != "ready":
            return resolved
        permissions = self._permissions(principal)
        return self.runner.plan(
            PLATFORM_ENTITIES_ACTION_ID,
            principal_subject=principal.subject,
            context=resolved["context"],
            payload=dict(query or {}),
            mode=Mode.NORMAL,
            human_permissions=sorted(permissions.human_permissions),
            machine_permissions=self._platform_machine_permissions(permissions),
        )

    def authorize(self, principal: AuthenticatedPrincipal, plan_id: str) -> dict[str, Any]:
        return self.runner.authorize(plan_id, principal_subject=principal.subject)

    def execute(self, principal: AuthenticatedPrincipal, ticket_id: str) -> dict[str, Any]:
        return self.runner.execute(ticket_id, principal_subject=principal.subject)

    def readiness(self, principal: AuthenticatedPrincipal) -> dict[str, Any]:
        permissions = self._permissions(principal)
        config = self.settings.store.load()
        route = config.product_routes.get(ProductFamily.PLATFORM)
        configuration = self.adapter.configuration_state()
        human = PLATFORM_MACHINE_PERMISSION in permissions.human_permissions
        machine = PLATFORM_MACHINE_PERMISSION in self._platform_machine_permissions(permissions)
        configured = bool(configuration["configured"])
        tenant = config.tenants.get(route.tenant_id) if route is not None else None
        known_client_manager_route = bool(
            tenant
            and tenant.client_manager_enabled
            and route.client_manager_support is ClientManagerSupport.SUPPORTED
            and route.discovery_mode is DiscoveryMode.CLIENT_MANAGER
        )
        cm_ready = not known_client_manager_route or self.client_manager_directory is not None
        if not configured:
            blocker = configuration.get("blocker")
        elif not human or not machine:
            blocker = "permission_evidence_required"
        else:
            blocker = "tenant_selection_required"
        return {
            "actionId": PLATFORM_ENTITIES_ACTION_ID,
            "declared": True,
            "implemented": True,
            "configured": configured,
            "humanAuthorised": human,
            "machineAuthorised": machine,
            "authorised": human and machine,
            "contractExecutionReady": True,
            "clientManagerReady": cm_ready,
            "tenantLevelFirst": not known_client_manager_route,
            "contextResolved": False,
            "readyToPlan": configured and human and machine and cm_ready,
            "executionReady": False,
            "liveValidated": False,
            "blocker": blocker,
        }

    def _permissions(self, principal: AuthenticatedPrincipal) -> PermissionSnapshot:
        snapshot = self.authorizer.permission_snapshot(principal)
        if snapshot is None:
            raise PermissionError("permission provider is unavailable")
        return snapshot

    @staticmethod
    def _platform_machine_permissions(permissions: PermissionSnapshot) -> list[str]:
        values = set(permissions.machine_permissions.get("platform", ()))
        values.update(permissions.machine_permissions.get(ProductFamily.PLATFORM.value, ()))
        return sorted(values)

    def _client_manager(self, tenant: OneSourceTenant, route: Any) -> dict[str, Any]:
        requires_runtime = bool(
            tenant.client_manager_enabled
            and route.client_manager_support is not ClientManagerSupport.UNSUPPORTED
            and route.discovery_mode is not DiscoveryMode.NATIVE
        )
        if not requires_runtime:
            return {"state": "ready", "mode": DiscoveryMode.NATIVE.value, "items": [], "blocker": None}
        provider = self.client_manager_directory
        if provider is None:
            return {
                "state": "blocked_client_manager_readiness",
                "mode": None,
                "items": [],
                "blocker": "client_manager_readiness_provider_required",
            }
        try:
            snapshot = dict(provider.snapshot(tenant=tenant, product=ProductFamily.PLATFORM))
        except PlatformEntitiesAdapterError as error:
            error_code = str(error)
            blocker = (
                error_code
                if _SAFE_CLIENT_MANAGER_DIRECTORY_HTTP_BLOCKER.fullmatch(error_code)
                else "client_manager_readiness_unavailable"
            )
            return {
                "state": "blocked_client_manager_readiness",
                "mode": None,
                "items": [],
                "blocker": blocker,
            }
        except Exception:
            return {
                "state": "blocked_client_manager_readiness",
                "mode": None,
                "items": [],
                "blocker": "client_manager_readiness_unavailable",
            }
        detected = snapshot.get("detected")
        mode = client_manager_route(tenant, route, runtime_detected=detected if isinstance(detected, bool) else None)
        if mode == DiscoveryMode.NATIVE.value:
            return {"state": "ready", "mode": mode, "items": [], "blocker": None}
        raw_items = snapshot.get("items")
        if detected is not True or not isinstance(raw_items, list):
            return {
                "state": "blocked_client_manager_readiness",
                "mode": None,
                "items": [],
                "blocker": "client_manager_live_validation_required",
            }
        items = []
        for raw in raw_items[:200]:
            if not isinstance(raw, Mapping):
                continue
            item_id = str(raw.get("id") or "").strip()
            number = str(raw.get("number") or "").strip()
            if not item_id or len(item_id) > 128 or not number:
                continue
            items.append({"id": item_id, "number": number[:128], "label": str(raw.get("label") or number)[:256]})
        if not items:
            return {
                "state": "blocked_client_manager_readiness",
                "mode": None,
                "items": [],
                "blocker": "no_existing_client_context_available",
            }
        return {"state": "ready", "mode": mode, "items": items, "blocker": None}

    @staticmethod
    def _resolution(state: str, blocker: str | None, permissions: PermissionSnapshot) -> dict[str, Any]:
        machine = PlatformEntitiesVerticalSlice._platform_machine_permissions(permissions)
        return {
            "actionId": PLATFORM_ENTITIES_ACTION_ID,
            "state": state,
            "blocker": blocker,
            "permissionEvidence": {
                "human": PLATFORM_MACHINE_PERMISSION in permissions.human_permissions,
                "machine": PLATFORM_MACHINE_PERMISSION in machine,
                "separate": True,
            },
            "personaOrCommanderAuthorityUsed": False,
        }


@dataclass(frozen=True)
class PlatformEntitiesDeployment:
    """Composition result for the focused adapter and its controlled runner."""

    adapter: OneSourcePlatformEntitiesAdapter
    runner: ControlledToolRunner
    vertical_slice: PlatformEntitiesVerticalSlice

    def administration_dependencies(self, *, activity_sink: Any = None):
        """Build Prompt 5 dependencies without creating a second configuration API."""
        from .administration import AdministrationDependencies

        return AdministrationDependencies(
            activity_sink=activity_sink,
            tool_catalogue=self.runner,
            platform_vertical_slice=self.vertical_slice,
        )


def build_platform_entities_deployment(
    settings: SettingsService,
    authorizer: HostAuthorizer,
    secrets: SecretStore,
    *,
    token_provider: PlatformAccessTokenProvider,
    transport: PlatformEntitiesHttpTransport | None = None,
    client_manager_directory: ClientManagerDirectory | None = None,
    activity_sink: Any = None,
    repository_root: Path | None = None,
    live_execution_evidenced: bool = False,
    live_validated: bool = False,
) -> PlatformEntitiesDeployment:
    """Wire the exact adapter into Administration and the Prompt 4 runner."""
    root = repository_root or Path(__file__).resolve().parents[2]
    public_registry = json.loads(
        (root / "specs" / "tr-public-portal" / "capability-registry" / "registry.json").read_text(encoding="utf-8")
    )
    reconciliation = reconcile_platform_actions(public_registry)
    row = next(item for item in reconciliation["actions"] if item["actionId"] == PLATFORM_ENTITIES_ACTION_ID)
    if not row["executionReady"] or row.get("execute", {}).get("capabilityId") != COMMON_ENTITIES_CAPABILITY_ID:
        raise PlatformEntitiesAdapterError("platform_entities_reconciliation_not_ready")
    adapter = OneSourcePlatformEntitiesAdapter(
        settings,
        secrets,
        token_provider=token_provider,
        transport=transport or UrllibPlatformEntitiesHttpTransport(),
    )
    runner = ControlledToolRunner(
        reconciliation=reconciliation,
        public_registry=public_registry,
        adapters={PLATFORM_ENTITIES_ACTION_ID: adapter},
        verifiers={PLATFORM_ENTITIES_ACTION_ID: verify_platform_entities_read},
        context_configuration_checks={
            PLATFORM_ENTITIES_ACTION_ID: adapter.configured_for_context,
        },
        activity_sink=activity_sink,
        live_execution_action_ids=(PLATFORM_ENTITIES_ACTION_ID,) if live_execution_evidenced else (),
        live_validated_action_ids=(PLATFORM_ENTITIES_ACTION_ID,) if live_validated else (),
    )
    vertical = PlatformEntitiesVerticalSlice(
        settings,
        authorizer,
        runner,
        adapter,
        client_manager_directory=client_manager_directory,
    )
    return PlatformEntitiesDeployment(adapter, runner, vertical)
