"""Canonical GXJ adapters for the governed firm provisioning sequence.

The public portal registry already proves the Common Entities create/readback
operations.  The adjacent canonical ONESOURCE specification library supplies
the previously unresolved Client Manager and OCT Master Data operations.  This
module binds those exact methods and paths; callers can never choose an origin,
method, path, OAuth scope, or capability at runtime.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any, Callable, Mapping, Protocol, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .configuration import AppConfig, OneSourceTenant, ProductFamily


PLATFORM_CLIENTS_PATH = "/administration/organizations/clients"
PLATFORM_ENTITIES_PATH = "/administration/v1/entities"
OCT_MASTER_DATA_ENTITIES_PATH = "/corporate-tax/v1/master-data/entities"

PLATFORM_CLIENT_CREATE_CAPABILITY = "platform.clients.create"
PLATFORM_CLIENT_LIST_CAPABILITY = "platform.clients.list"
PLATFORM_CLIENT_GET_CAPABILITY = "platform.clients.get"
PLATFORM_ENTITY_CREATE_CAPABILITY = "platform.entities.create"
PLATFORM_ENTITY_GET_CAPABILITY = "platform.entities.get"
OCT_ENTITY_GET_CAPABILITY = "oct.master_data.entities.get"
OCT_ENTITY_UPDATE_CAPABILITY = "oct.master_data.entities.update"

FIRM_PROVISIONING_CAPABILITIES = frozenset(
    {
        PLATFORM_CLIENT_CREATE_CAPABILITY,
        PLATFORM_CLIENT_LIST_CAPABILITY,
        PLATFORM_CLIENT_GET_CAPABILITY,
        PLATFORM_ENTITY_CREATE_CAPABILITY,
        PLATFORM_ENTITY_GET_CAPABILITY,
        OCT_ENTITY_GET_CAPABILITY,
        OCT_ENTITY_UPDATE_CAPABILITY,
    }
)

PLATFORM_ORGANIZATIONS_SCOPE = "urn:tr:onesource:auth:api:administration.organizations"
PLATFORM_ENTITIES_SCOPE = "urn:tr:onesource:auth:api:administration.entities"
OCT_SCOPE = "urn:tr:onesource:auth:api:corporatetax"
OAUTH_CLIENT_SCOPE_PREFIX = "urn:tr:onesourcetax:auth:client:"

MAX_RESPONSE_BYTES = 1_048_576
REQUEST_TIMEOUT_SECONDS = 15.0
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
_CLIENT_NUMBER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,127}")
_SAFE_PLATFORM_ENTITY_FIELDS = frozenset(
    {
        "code",
        "name",
        "short_name",
        "country",
        "country_of_incorporation",
        "effective_date",
        "entity_type",
        "business_activity",
        "industry",
        "status",
        "related_apps",
    }
)
_SAFE_OCT_FIELDS = frozenset(
    {
        "city",
        "team",
        "type",
        "tax_id",
        "service",
        "geography",
        "manager_login",
        "partner_login",
        "director_login",
        "jurisdiction_id",
        "business_segment",
        "legal_entity_type",
        "reporting_company_name",
        "vat_gst_registration_number",
    }
)


class FirmOneSourceAdapterError(RuntimeError):
    """Secret-safe fixed-capability adapter failure."""


@dataclass(frozen=True)
class FirmProvisioningDeploymentPolicy:
    """Single-workspace deployment switch; the global default is always off."""

    writes_enabled: bool = False
    designation: str | None = None
    workspace_id: str | None = None
    tenant_id: str | None = None
    capability_ids: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not self.writes_enabled:
            if any((self.designation, self.workspace_id, self.tenant_id, self.capability_ids)):
                raise ValueError("disabled firm provisioning policy cannot retain an allowlist")
            return
        if self.designation not in {"demo", "test"}:
            raise ValueError("firm provisioning writes require a demo or test designation")
        if not self.workspace_id or not self.tenant_id:
            raise ValueError("firm provisioning writes require one exact workspace and tenant")
        if self.capability_ids != FIRM_PROVISIONING_CAPABILITIES:
            raise ValueError("firm provisioning capability allowlist must be exact")

    def blocker(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        required_capabilities: frozenset[str],
    ) -> str | None:
        if not self.writes_enabled:
            return "firm_onesource_writes_globally_disabled"
        if workspace_id != self.workspace_id:
            return "workspace_not_allowlisted_for_firm_onesource_writes"
        if tenant_id != self.tenant_id:
            return "tenant_not_allowlisted_for_firm_onesource_writes"
        if required_capabilities - self.capability_ids:
            return "firm_onesource_capability_not_allowlisted"
        return None


class ScopedTokenProvider(Protocol):
    def configured(self, *, tenant: OneSourceTenant) -> bool: ...

    def access_token(self, *, tenant: OneSourceTenant, scopes: Sequence[str]) -> str: ...


@dataclass(frozen=True)
class FirmOneSourceHttpResponse:
    status: int
    content_type: str
    body: Any


class FirmOneSourceHttpTransport(Protocol):
    def create_client(self, *, url: str, token: str, body: Mapping[str, Any]) -> FirmOneSourceHttpResponse: ...

    def list_clients(self, *, url: str, token: str, query: Mapping[str, Any]) -> FirmOneSourceHttpResponse: ...

    def get_client(self, *, url: str, token: str) -> FirmOneSourceHttpResponse: ...

    def create_platform_entities(
        self,
        *,
        url: str,
        token: str,
        body: Sequence[Mapping[str, Any]],
        client_id: str,
        client_number: str,
    ) -> FirmOneSourceHttpResponse: ...

    def get_platform_entity(
        self,
        *,
        url: str,
        token: str,
        client_id: str,
        client_number: str,
    ) -> FirmOneSourceHttpResponse: ...

    def get_oct_entity(self, *, url: str, token: str) -> FirmOneSourceHttpResponse: ...

    def update_oct_entity(
        self, *, url: str, token: str, body: Mapping[str, Any]
    ) -> FirmOneSourceHttpResponse: ...


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


class UrllibFirmOneSourceHttpTransport:
    """Production transport restricted to the seven canonical operations."""

    def __init__(self) -> None:
        self._opener = build_opener(_RejectRedirects())

    def create_client(self, *, url: str, token: str, body: Mapping[str, Any]) -> FirmOneSourceHttpResponse:
        self._exact_collection_url(url, PLATFORM_CLIENTS_PATH)
        return self._request("POST", url, token, body=body)

    def list_clients(self, *, url: str, token: str, query: Mapping[str, Any]) -> FirmOneSourceHttpResponse:
        self._exact_collection_url(url, PLATFORM_CLIENTS_PATH)
        return self._request("GET", url + "?" + urlencode(query), token)

    def get_client(self, *, url: str, token: str) -> FirmOneSourceHttpResponse:
        self._item_url(url, PLATFORM_CLIENTS_PATH)
        return self._request("GET", url, token)

    def create_platform_entities(
        self,
        *,
        url: str,
        token: str,
        body: Sequence[Mapping[str, Any]],
        client_id: str,
        client_number: str,
    ) -> FirmOneSourceHttpResponse:
        self._exact_collection_url(url, PLATFORM_ENTITIES_PATH)
        return self._request(
            "POST",
            url,
            token,
            body=list(body),
            extra_headers=self._client_headers(client_id, client_number),
        )

    def get_platform_entity(
        self,
        *,
        url: str,
        token: str,
        client_id: str,
        client_number: str,
    ) -> FirmOneSourceHttpResponse:
        self._item_url(url, PLATFORM_ENTITIES_PATH)
        return self._request(
            "GET",
            url,
            token,
            extra_headers=self._client_headers(client_id, client_number),
        )

    def get_oct_entity(self, *, url: str, token: str) -> FirmOneSourceHttpResponse:
        self._item_url(url, OCT_MASTER_DATA_ENTITIES_PATH)
        return self._request("GET", url, token)

    def update_oct_entity(
        self, *, url: str, token: str, body: Mapping[str, Any]
    ) -> FirmOneSourceHttpResponse:
        self._item_url(url, OCT_MASTER_DATA_ENTITIES_PATH)
        return self._request("PUT", url, token, body=body)

    @staticmethod
    def _client_headers(client_id: str, client_number: str) -> dict[str, str]:
        return {
            "X-ONESOURCE-Client-Id": client_id,
            "X-ONESOURCE-Client-Number": client_number,
        }

    @staticmethod
    def _exact_collection_url(url: str, path: str) -> None:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.query or parsed.fragment or parsed.path != path:
            raise FirmOneSourceAdapterError("unsupported_firm_onesource_collection_url")

    @staticmethod
    def _item_url(url: str, collection_path: str) -> None:
        parsed = urlsplit(url)
        item_id = parsed.path.removeprefix(collection_path + "/")
        if (
            parsed.scheme != "https"
            or parsed.query
            or parsed.fragment
            or not parsed.path.startswith(collection_path + "/")
            or "/" in item_id
            or not _ID.fullmatch(item_id)
        ):
            raise FirmOneSourceAdapterError("unsupported_firm_onesource_item_url")

    def _request(
        self,
        method: str,
        url: str,
        token: str,
        *,
        body: Any = None,
        extra_headers: Mapping[str, str] | None = None,
    ) -> FirmOneSourceHttpResponse:
        headers = {
            "Accept": "application/json",
            "Authorization": "Bearer " + token,
            "User-Agent": "Agent-Josh governed-firm-provisioning/1",
            **dict(extra_headers or {}),
        }
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        request = Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                payload = response.read(MAX_RESPONSE_BYTES + 1)
                if len(payload) > MAX_RESPONSE_BYTES:
                    raise FirmOneSourceAdapterError("firm_onesource_response_too_large")
                content_type = str(response.headers.get("Content-Type") or "")
                parsed = json.loads(payload.decode("utf-8")) if payload else None
                return FirmOneSourceHttpResponse(int(response.status), content_type, parsed)
        except HTTPError as error:
            headers = error.headers or {}
            return FirmOneSourceHttpResponse(int(error.code), str(headers.get("Content-Type") or ""), None)
        except (URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError) as error:
            raise FirmOneSourceAdapterError("firm_onesource_transport_failed") from error


class OneSourceFirmPlatformCapability:
    """Client Manager client plus Common Entity create/readback capability."""

    _CAPABILITIES = frozenset(
        {
            PLATFORM_CLIENT_CREATE_CAPABILITY,
            PLATFORM_CLIENT_LIST_CAPABILITY,
            PLATFORM_CLIENT_GET_CAPABILITY,
            PLATFORM_ENTITY_CREATE_CAPABILITY,
            PLATFORM_ENTITY_GET_CAPABILITY,
        }
    )

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        token_provider: ScopedTokenProvider,
        policy: FirmProvisioningDeploymentPolicy | None = None,
        transport: FirmOneSourceHttpTransport | None = None,
    ) -> None:
        self._config_for_workspace = config_for_workspace
        self._token_provider = token_provider
        self._policy = policy or FirmProvisioningDeploymentPolicy()
        self._transport = transport or UrllibFirmOneSourceHttpTransport()

    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]:
        blocker = self._policy.blocker(
            workspace_id=workspace_id,
            tenant_id=tenant_id,
            required_capabilities=self._CAPABILITIES,
        )
        if blocker is None:
            try:
                tenant = self._tenant(workspace_id, tenant_id)
                if self._token_provider.configured(tenant=tenant) is not True:
                    blocker = "firm_onesource_oauth_not_configured"
            except Exception:
                blocker = "firm_onesource_platform_configuration_unavailable"
        return {
            "ready": blocker is None,
            "blocker": blocker,
            "capability_id": "onesource.firm.platform_client_entity",
            "capability_ids": sorted(self._CAPABILITIES),
            "writes_enabled_globally": False,
            "workspace_allowlisted": blocker is None,
        }

    def create_client(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_spec: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(workspace_id, tenant_id)
        body = self._client_spec(client_spec)
        token = self._token(tenant, (PLATFORM_ORGANIZATIONS_SCOPE,))
        url = tenant.api_base_url.rstrip("/") + PLATFORM_CLIENTS_PATH
        created = self._transport.create_client(url=url, token=token, body=body)
        if created.status != 201:
            raise FirmOneSourceAdapterError(f"platform_client_create_http_{created.status}")

        located = self._transport.list_clients(
            url=url,
            token=token,
            query={"number": body["number"], "offset": 0, "limit": 2},
        )
        self._require_json(located, {200}, "platform_client_list")
        items = self._items(located.body)
        exact = [item for item in items if str(item.get("number") or "") == body["number"]]
        if len(exact) != 1:
            raise FirmOneSourceAdapterError("platform_client_create_result_not_unique")
        result = self._client(exact[0])
        if result["name"] != body["name"]:
            raise FirmOneSourceAdapterError("platform_client_create_result_mismatch")
        return {
            **result,
            "capability_id": PLATFORM_CLIENT_CREATE_CAPABILITY,
            "discovery_capability_id": PLATFORM_CLIENT_LIST_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    def find_client(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_number: str,
    ) -> Mapping[str, Any] | None:
        """Read the canonical client collection for one exact client number."""

        tenant = self._authorized_tenant(workspace_id, tenant_id)
        number = self._client_number(client_number)
        response = self._transport.list_clients(
            url=tenant.api_base_url.rstrip("/") + PLATFORM_CLIENTS_PATH,
            token=self._token(tenant, (PLATFORM_ORGANIZATIONS_SCOPE,)),
            query={"number": number, "offset": 0, "limit": 2},
        )
        self._require_json(response, {200}, "platform_client_list")
        exact = [
            item
            for item in self._items(response.body)
            if str(item.get("number") or "") == number
        ]
        if len(exact) > 1:
            raise FirmOneSourceAdapterError("platform_client_match_not_unique")
        if not exact:
            return None
        return {
            **self._client(exact[0]),
            "capability_id": PLATFORM_CLIENT_LIST_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    def read_client(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        create_result: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(workspace_id, tenant_id)
        client_id = self._identifier(create_result.get("id"), "platform_client_id_required")
        response = self._transport.get_client(
            url=tenant.api_base_url.rstrip("/") + PLATFORM_CLIENTS_PATH + "/" + quote(client_id, safe="._:-"),
            token=self._token(tenant, (PLATFORM_ORGANIZATIONS_SCOPE,)),
        )
        self._require_json(response, {200}, "platform_client_get")
        return {
            **self._client(response.body),
            "capability_id": PLATFORM_CLIENT_GET_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    def create_entity(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        platform_client: Mapping[str, Any],
        entity_spec: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(workspace_id, tenant_id)
        client_id, client_number = self._client_context(platform_client)
        response = self._transport.create_platform_entities(
            url=tenant.api_base_url.rstrip("/") + PLATFORM_ENTITIES_PATH,
            token=self._token(tenant, (PLATFORM_ENTITIES_SCOPE,)),
            body=(self._platform_entity_spec(entity_spec),),
            client_id=client_id,
            client_number=client_number,
        )
        self._require_json(response, {200, 201}, "platform_entity_create")
        items = self._items(response.body)
        if len(items) != 1:
            raise FirmOneSourceAdapterError("platform_entity_create_result_not_unique")
        return {
            **self._platform_entity(items[0]),
            "capability_id": PLATFORM_ENTITY_CREATE_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    def read_entity(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        platform_client: Mapping[str, Any],
        create_result: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(workspace_id, tenant_id)
        client_id, client_number = self._client_context(platform_client)
        entity_id = self._identifier(create_result.get("id"), "platform_entity_id_required")
        response = self._transport.get_platform_entity(
            url=tenant.api_base_url.rstrip("/") + PLATFORM_ENTITIES_PATH + "/" + quote(entity_id, safe="._:-"),
            token=self._token(tenant, (PLATFORM_ENTITIES_SCOPE,)),
            client_id=client_id,
            client_number=client_number,
        )
        self._require_json(response, {200}, "platform_entity_get")
        items = self._items(response.body, allow_single=True)
        if len(items) != 1:
            raise FirmOneSourceAdapterError("platform_entity_readback_not_unique")
        return {
            **self._platform_entity(items[0]),
            "capability_id": PLATFORM_ENTITY_GET_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    def _authorized_tenant(self, workspace_id: str, tenant_id: str) -> OneSourceTenant:
        blocker = self._policy.blocker(
            workspace_id=workspace_id,
            tenant_id=tenant_id,
            required_capabilities=self._CAPABILITIES,
        )
        if blocker:
            raise FirmOneSourceAdapterError(blocker)
        return self._tenant(workspace_id, tenant_id)

    def _tenant(self, workspace_id: str, tenant_id: str) -> OneSourceTenant:
        config = self._config_for_workspace(workspace_id)
        platform_route = config.product_routes.get(ProductFamily.PLATFORM)
        oct_route = config.product_routes.get(ProductFamily.CORPORATE_TAX)
        if (
            platform_route is None
            or oct_route is None
            or platform_route.tenant_id != tenant_id
            or oct_route.tenant_id != tenant_id
            or tenant_id not in config.tenants
        ):
            raise FirmOneSourceAdapterError("firm_onesource_tenant_route_mismatch")
        return config.tenants[tenant_id]

    def _token(self, tenant: OneSourceTenant, scopes: Sequence[str]) -> str:
        token = str(self._token_provider.access_token(tenant=tenant, scopes=scopes)).strip()
        if not token or len(token) > 16_384:
            raise FirmOneSourceAdapterError("firm_onesource_access_token_unavailable")
        return token

    @staticmethod
    def _client_spec(value: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(value, Mapping) or set(value) - {"name", "number", "active"}:
            raise FirmOneSourceAdapterError("unsupported_platform_client_spec")
        name = str(value.get("name") or "").strip()
        number = str(value.get("number") or "").strip()
        active = value.get("active", True)
        if not name or len(name) > 256 or not _CLIENT_NUMBER.fullmatch(number) or not isinstance(active, bool):
            raise FirmOneSourceAdapterError("invalid_platform_client_spec")
        return {"name": name, "number": number, "active": active}

    @staticmethod
    def _platform_entity_spec(value: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(value, Mapping) or set(value) - _SAFE_PLATFORM_ENTITY_FIELDS:
            raise FirmOneSourceAdapterError("unsupported_platform_entity_spec")
        result: dict[str, Any] = {}
        for key, raw in value.items():
            if key == "related_apps":
                if not isinstance(raw, list) or not raw or len(raw) > 10:
                    raise FirmOneSourceAdapterError("invalid_platform_entity_related_apps")
                result[key] = [str(item).strip() for item in raw]
                if any(not item or len(item) > 128 for item in result[key]):
                    raise FirmOneSourceAdapterError("invalid_platform_entity_related_apps")
            else:
                text = str(raw or "").strip()
                if not text or len(text) > 256:
                    raise FirmOneSourceAdapterError("invalid_platform_entity_field")
                result[key] = text
        if not result.get("name") or not result.get("code"):
            raise FirmOneSourceAdapterError("platform_entity_name_and_code_required")
        return result

    @staticmethod
    def _client_context(value: Mapping[str, Any]) -> tuple[str, str]:
        return (
            OneSourceFirmPlatformCapability._identifier(value.get("id"), "platform_client_id_required"),
            OneSourceFirmPlatformCapability._client_number(value.get("number")),
        )

    @staticmethod
    def _client_number(value: Any) -> str:
        number = str(value or "").strip()
        if not _CLIENT_NUMBER.fullmatch(number):
            raise FirmOneSourceAdapterError("platform_client_number_required")
        return number

    @staticmethod
    def _client(value: Any) -> dict[str, Any]:
        if not isinstance(value, Mapping):
            raise FirmOneSourceAdapterError("platform_client_contract_mismatch")
        client_id = OneSourceFirmPlatformCapability._identifier(value.get("id"), "platform_client_id_required")
        name = str(value.get("name") or "").strip()
        number = OneSourceFirmPlatformCapability._client_number(value.get("number"))
        if not name or len(name) > 256 or value.get("isSysClient") is True:
            raise FirmOneSourceAdapterError("platform_client_contract_mismatch")
        return {"id": client_id, "name": name, "number": number}

    @staticmethod
    def _platform_entity(value: Any) -> dict[str, Any]:
        if not isinstance(value, Mapping):
            raise FirmOneSourceAdapterError("platform_entity_contract_mismatch")
        entity_id = OneSourceFirmPlatformCapability._identifier(value.get("id"), "platform_entity_id_required")
        result = {"id": entity_id}
        for key in ("name", "code"):
            text = str(value.get(key) or "").strip()
            if not text or len(text) > 256:
                raise FirmOneSourceAdapterError("platform_entity_contract_mismatch")
            result[key] = text
        for key in (
            "unit_guid",
            "short_name",
            "country",
            "country_of_incorporation",
            "entity_type",
            "business_activity",
            "industry",
        ):
            raw = value.get(key)
            if raw is not None:
                text = str(raw).strip()
                if not text or len(text) > 256:
                    raise FirmOneSourceAdapterError("platform_entity_contract_mismatch")
                result[key] = text
        related_apps = value.get("related_apps")
        if related_apps is not None:
            if (
                not isinstance(related_apps, list)
                or any(not isinstance(item, str) or not item.strip() for item in related_apps)
            ):
                raise FirmOneSourceAdapterError("platform_entity_contract_mismatch")
            result["related_apps"] = [item.strip() for item in related_apps]
        return result

    @staticmethod
    def _identifier(value: Any, error: str) -> str:
        identifier = str(value or "").strip()
        if not _ID.fullmatch(identifier):
            raise FirmOneSourceAdapterError(error)
        return identifier

    @staticmethod
    def _items(body: Any, *, allow_single: bool = False) -> list[Mapping[str, Any]]:
        if isinstance(body, Mapping) and isinstance(body.get("items"), list):
            items = body["items"]
        elif allow_single and isinstance(body, Mapping):
            items = [body]
        else:
            raise FirmOneSourceAdapterError("firm_onesource_collection_contract_mismatch")
        if any(not isinstance(item, Mapping) for item in items):
            raise FirmOneSourceAdapterError("firm_onesource_collection_contract_mismatch")
        return list(items)

    @staticmethod
    def _require_json(response: FirmOneSourceHttpResponse, statuses: set[int], operation: str) -> None:
        if response.status not in statuses:
            raise FirmOneSourceAdapterError(f"{operation}_http_{response.status}")
        if "json" not in response.content_type.lower() or not isinstance(response.body, Mapping):
            raise FirmOneSourceAdapterError(f"{operation}_contract_mismatch")


class OneSourceOctEditEntitiesCapability:
    """Hydrate an existing Platform-associated OCT entity through Edit Entities."""

    REQUIRED_FIELDS = ("name", "shortName", "jurisdictionId", "legalEntityType")
    _CAPABILITIES = frozenset({OCT_ENTITY_UPDATE_CAPABILITY, OCT_ENTITY_GET_CAPABILITY})

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        token_provider: ScopedTokenProvider,
        policy: FirmProvisioningDeploymentPolicy | None = None,
        transport: FirmOneSourceHttpTransport | None = None,
    ) -> None:
        self._config_for_workspace = config_for_workspace
        self._token_provider = token_provider
        self._policy = policy or FirmProvisioningDeploymentPolicy()
        self._transport = transport or UrllibFirmOneSourceHttpTransport()

    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]:
        blocker = self._policy.blocker(
            workspace_id=workspace_id,
            tenant_id=tenant_id,
            required_capabilities=self._CAPABILITIES,
        )
        if blocker is None:
            try:
                tenant = self._tenant(workspace_id, tenant_id)
                if self._token_provider.configured(tenant=tenant) is not True:
                    blocker = "firm_onesource_oauth_not_configured"
            except Exception:
                blocker = "firm_onesource_oct_configuration_unavailable"
        return {
            "ready": blocker is None,
            "blocker": blocker,
            "capability_id": OCT_ENTITY_UPDATE_CAPABILITY,
            "capability_ids": sorted(self._CAPABILITIES),
            "writes_enabled_globally": False,
            "workspace_allowlisted": blocker is None,
        }

    def read_entity_readiness(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        platform_client: Mapping[str, Any],
        platform_entity: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(workspace_id, tenant_id)
        client_id = OneSourceFirmPlatformCapability._identifier(
            platform_client.get("id"), "platform_client_id_required"
        )
        platform_entity_id = OneSourceFirmPlatformCapability._identifier(
            platform_entity.get("id"), "platform_entity_id_required"
        )
        oct_entity_id = self._shared_entity_identifier(platform_entity)
        response = self._transport.get_oct_entity(
            url=self._entity_url(tenant, oct_entity_id),
            token=self._token(tenant, client_id),
        )
        OneSourceFirmPlatformCapability._require_json(
            response, {200}, "oct_entity_pre_edit_get"
        )
        current = self._oct_entity(response.body)
        if current["id"] != oct_entity_id:
            raise FirmOneSourceAdapterError("oct_entity_platform_association_mismatch")
        missing = [field for field in self.REQUIRED_FIELDS if not current.get(field)]
        return {
            "id": oct_entity_id,
            "platform_entity_id": platform_entity_id,
            "oct_entity_id": oct_entity_id,
            "platform_ready": True,
            "application_ready": not missing,
            "complete": not missing,
            "missing_required_fields": missing,
            "current": current,
            "capability_id": OCT_ENTITY_GET_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    def hydrate_entity(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        platform_client: Mapping[str, Any],
        platform_entity: Mapping[str, Any],
        oct_spec: Mapping[str, Any],
        readiness: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(workspace_id, tenant_id)
        client_id = OneSourceFirmPlatformCapability._identifier(
            platform_client.get("id"), "platform_client_id_required"
        )
        platform_entity_id = OneSourceFirmPlatformCapability._identifier(
            platform_entity.get("id"), "platform_entity_id_required"
        )
        oct_entity_id = self._shared_entity_identifier(platform_entity)
        if (
            readiness.get("platform_entity_id") != platform_entity_id
            or readiness.get("oct_entity_id") != oct_entity_id
        ):
            raise FirmOneSourceAdapterError("oct_entity_readiness_context_mismatch")
        current = readiness.get("current")
        expected, mappings, unresolved = self._oct_entity_spec(
            platform_entity,
            oct_spec,
            current if isinstance(current, Mapping) else {},
        )
        if unresolved:
            raise FirmOneSourceAdapterError(
                "oct_entity_unresolved_required_fields:" + ",".join(unresolved)
            )
        response = self._transport.update_oct_entity(
            url=self._entity_url(tenant, oct_entity_id),
            token=self._token(tenant, client_id),
            body=expected,
        )
        if response.status != 204:
            raise FirmOneSourceAdapterError(f"oct_entity_update_http_{response.status}")
        return {
            "platform_entity_id": platform_entity_id,
            "oct_entity_id": oct_entity_id,
            "expected": expected,
            "field_mappings": mappings,
            "unresolved_fields": [],
            "pre_edit_readback_passed": True,
            "capability_id": OCT_ENTITY_UPDATE_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    def complete_entity(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        platform_client: Mapping[str, Any],
        platform_entity: Mapping[str, Any],
        oct_spec: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        """Run the documented pre-read then fixed OCT Edit Entities update."""

        readiness = self.read_entity_readiness(
            workspace_id=workspace_id,
            tenant_id=tenant_id,
            platform_client=platform_client,
            platform_entity=platform_entity,
        )
        return self.hydrate_entity(
            workspace_id=workspace_id,
            tenant_id=tenant_id,
            platform_client=platform_client,
            platform_entity=platform_entity,
            oct_spec=oct_spec,
            readiness=readiness,
        )

    def read_entity_completion(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        platform_client: Mapping[str, Any],
        platform_entity: Mapping[str, Any],
        completion_result: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(workspace_id, tenant_id)
        client_id = OneSourceFirmPlatformCapability._identifier(
            platform_client.get("id"), "platform_client_id_required"
        )
        platform_entity_id = OneSourceFirmPlatformCapability._identifier(
            platform_entity.get("id"), "platform_entity_id_required"
        )
        oct_entity_id = self._shared_entity_identifier(platform_entity)
        if completion_result.get("oct_entity_id") != oct_entity_id:
            raise FirmOneSourceAdapterError("oct_entity_completion_context_mismatch")
        response = self._transport.get_oct_entity(
            url=self._entity_url(tenant, oct_entity_id),
            token=self._token(tenant, client_id),
        )
        OneSourceFirmPlatformCapability._require_json(response, {200}, "oct_entity_get")
        actual = self._oct_entity(response.body)
        expected = completion_result.get("expected")
        complete = (
            isinstance(expected, Mapping)
            and all(actual.get(key) == value for key, value in expected.items())
            and all(actual.get(field) for field in self.REQUIRED_FIELDS)
        )
        return {
            "id": oct_entity_id,
            "platform_entity_id": platform_entity_id,
            "oct_entity_id": oct_entity_id,
            "platform_ready": True,
            "application_ready": complete,
            "complete": complete,
            "missing_required_fields": [
                field for field in self.REQUIRED_FIELDS if not actual.get(field)
            ],
            "capability_id": OCT_ENTITY_GET_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    @staticmethod
    def _shared_entity_identifier(platform_entity: Mapping[str, Any]) -> str:
        return OneSourceFirmPlatformCapability._identifier(
            platform_entity.get("unit_guid"),
            "oct_entity_shared_identifier_unresolved",
        )

    @staticmethod
    def _entity_url(tenant: OneSourceTenant, oct_entity_id: str) -> str:
        return (
            tenant.api_base_url.rstrip("/")
            + OCT_MASTER_DATA_ENTITIES_PATH
            + "/"
            + quote(oct_entity_id, safe="._:-")
        )

    def _authorized_tenant(self, workspace_id: str, tenant_id: str) -> OneSourceTenant:
        blocker = self._policy.blocker(
            workspace_id=workspace_id,
            tenant_id=tenant_id,
            required_capabilities=self._CAPABILITIES,
        )
        if blocker:
            raise FirmOneSourceAdapterError(blocker)
        return self._tenant(workspace_id, tenant_id)

    def _tenant(self, workspace_id: str, tenant_id: str) -> OneSourceTenant:
        config = self._config_for_workspace(workspace_id)
        route = config.product_routes.get(ProductFamily.CORPORATE_TAX)
        if route is None or route.tenant_id != tenant_id or tenant_id not in config.tenants:
            raise FirmOneSourceAdapterError("firm_onesource_oct_tenant_route_mismatch")
        return config.tenants[tenant_id]

    def _token(self, tenant: OneSourceTenant, client_id: str) -> str:
        token = str(
            self._token_provider.access_token(
                tenant=tenant,
                scopes=(OCT_SCOPE, OAUTH_CLIENT_SCOPE_PREFIX + client_id),
            )
        ).strip()
        if not token or len(token) > 16_384:
            raise FirmOneSourceAdapterError("firm_onesource_access_token_unavailable")
        return token

    @classmethod
    def _oct_entity_spec(
        cls,
        platform_entity: Mapping[str, Any],
        oct_spec: Mapping[str, Any],
        current: Mapping[str, Any],
    ) -> tuple[dict[str, Any], list[dict[str, str]], list[str]]:
        if not isinstance(oct_spec, Mapping) or set(oct_spec) - _SAFE_OCT_FIELDS:
            raise FirmOneSourceAdapterError("unsupported_oct_entity_spec")
        values = {
            "name": current.get("name") or platform_entity.get("name"),
            "shortName": current.get("shortName") or platform_entity.get("short_name"),
            "jurisdictionId": current.get("jurisdictionId") or oct_spec.get("jurisdiction_id"),
            "legalEntityType": current.get("legalEntityType") or oct_spec.get("legal_entity_type"),
        }
        sources = {
            "name": "oct_readback.name" if current.get("name") else "platform_entity.name",
            "shortName": "oct_readback.shortName" if current.get("shortName") else "platform_entity.short_name",
            "jurisdictionId": "oct_readback.jurisdictionId" if current.get("jurisdictionId") else "verified_oct_context.jurisdiction_id",
            "legalEntityType": "oct_readback.legalEntityType" if current.get("legalEntityType") else "verified_oct_context.legal_entity_type",
        }
        result: dict[str, Any] = {}
        mapping_sources: dict[str, str] = {}
        unresolved: list[str] = []
        for target in cls.REQUIRED_FIELDS:
            text = str(values.get(target) or "").strip()
            if not text or len(text) > 256:
                unresolved.append(target)
                continue
            result[target] = text
            mapping_sources[target] = sources[target]
        for target in (
            "city",
            "team",
            "type",
            "taxId",
            "service",
            "geography",
            "identifier",
            "managerLogin",
            "partnerLogin",
            "directorLogin",
            "businessSegment",
            "reportingCompanyName",
            "vatGstRegistrationNumber",
        ):
            text = str(current.get(target) or "").strip()
            if text:
                result[target] = text[:256]
                mapping_sources[target] = f"oct_readback.{target}"
        aliases = {
            "tax_id": "taxId",
            "manager_login": "managerLogin",
            "partner_login": "partnerLogin",
            "director_login": "directorLogin",
            "business_segment": "businessSegment",
            "reporting_company_name": "reportingCompanyName",
            "vat_gst_registration_number": "vatGstRegistrationNumber",
        }
        for key, raw in oct_spec.items():
            if key in {"jurisdiction_id", "legal_entity_type"}:
                continue
            text = str(raw or "").strip()
            if not text or len(text) > 256:
                raise FirmOneSourceAdapterError("invalid_oct_entity_field")
            target = aliases.get(key, key)
            result[target] = text
            mapping_sources[target] = f"verified_oct_context.{key}"
        return (
            result,
            [
                {"target": target, "source": source}
                for target, source in mapping_sources.items()
            ],
            unresolved,
        )

    @staticmethod
    def _oct_entity(value: Any) -> dict[str, Any]:
        if not isinstance(value, Mapping):
            raise FirmOneSourceAdapterError("oct_entity_contract_mismatch")
        result = {
            "id": OneSourceFirmPlatformCapability._identifier(
                value.get("id"), "oct_entity_id_required"
            )
        }
        jurisdiction = value.get("jurisdiction")
        jurisdiction_id = (
            jurisdiction.get("id") if isinstance(jurisdiction, Mapping) else value.get("jurisdictionId")
        )
        for source, target in (
            ("city", "city"),
            ("name", "name"),
            ("team", "team"),
            ("type", "type"),
            ("taxId", "taxId"),
            ("service", "service"),
            ("geography", "geography"),
            ("shortName", "shortName"),
            ("identifier", "identifier"),
            ("managerLogin", "managerLogin"),
            ("partnerLogin", "partnerLogin"),
            ("directorLogin", "directorLogin"),
            ("legalEntityType", "legalEntityType"),
            ("businessSegment", "businessSegment"),
            ("reportingCompanyName", "reportingCompanyName"),
            ("vatGstRegistrationNumber", "vatGstRegistrationNumber"),
        ):
            raw = value.get(source)
            result[target] = None if raw is None else str(raw)[:256]
        result["jurisdictionId"] = None if jurisdiction_id is None else str(jurisdiction_id)[:256]
        return result
