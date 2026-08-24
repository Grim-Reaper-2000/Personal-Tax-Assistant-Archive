"""Fixed DataFlow app adapters for governed request creation.

Only the public DataFlow app operations required for discovery, idempotency,
creation and positive readback are exposed.  Callers cannot supply origins,
paths, methods, OAuth scopes, or arbitrary OData expressions.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .configuration import AppConfig, OneSourceTenant, ProductFamily
from .firm_onesource_adapters import OAUTH_CLIENT_SCOPE_PREFIX, ScopedTokenProvider


DATAFLOW_SCOPE = "urn:tr:onesource:auth:api:nextgendataflow"
DATAFLOW_CLIENTS_LIST = "dataflow.clients.list"
DATAFLOW_ENTITIES_LIST = "dataflow.entities.list"
DATAFLOW_PERIODS_LIST = "dataflow.periods.list"
DATAFLOW_YEARS_LIST = "dataflow.years.list"
DATAFLOW_CODES_LIST = "dataflow.codes.list"
DATAFLOW_PROVIDERS_LIST = "dataflow.dataproviders.list"
DATAFLOW_TEMPLATES_LIST = "dataflow.templates.list"
DATAFLOW_REQUESTS_LIST = "dataflow.requests.list"
DATAFLOW_REQUEST_CREATE = "dataflow.requests.create"
DATAFLOW_REQUEST_GET = "dataflow.requests.get"
DATAFLOW_REQUEST_HISTORY = "dataflow.requests.history.list"
DATAFLOW_CAPABILITIES = frozenset(
    {
        DATAFLOW_CLIENTS_LIST,
        DATAFLOW_ENTITIES_LIST,
        DATAFLOW_PERIODS_LIST,
        DATAFLOW_YEARS_LIST,
        DATAFLOW_CODES_LIST,
        DATAFLOW_PROVIDERS_LIST,
        DATAFLOW_TEMPLATES_LIST,
        DATAFLOW_REQUESTS_LIST,
        DATAFLOW_REQUEST_CREATE,
        DATAFLOW_REQUEST_GET,
        DATAFLOW_REQUEST_HISTORY,
    }
)

MAX_RESPONSE_BYTES = 1_048_576
REQUEST_TIMEOUT_SECONDS = 15.0
PAGE_SIZE = 100
MAX_ITEMS = 10_000
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@+-]{0,255}")
_ALLOWED_HOSTS = frozenset(
    {
        "api.onesourcetax.com",
        "api-emea.onesourcetax.com",
        "api-apac.onesourcetax.com",
        "api-uat.onesourcetax.com",
    }
)
_PATHS = {
    "clients": "/clients",
    "entities": "/entities",
    "periods": "/periods",
    "years": "/years",
    "codes": "/codes",
    "providers": "/dataproviders",
    "templates": "/templates",
    "requests": "/requests",
}


class DataFlowAdapterError(RuntimeError):
    """Secret-safe fixed DataFlow adapter failure."""


@dataclass(frozen=True)
class DataFlowDeploymentPolicy:
    """Exact demo/test allowlist; the global write default remains disabled."""

    writes_enabled: bool = False
    designation: str | None = None
    workspace_id: str | None = None
    tenant_id: str | None = None
    capability_ids: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not self.writes_enabled:
            if any((self.designation, self.workspace_id, self.tenant_id, self.capability_ids)):
                raise ValueError("disabled DataFlow policy cannot retain an allowlist")
            return
        if self.designation not in {"demo", "test"}:
            raise ValueError("DataFlow writes require a demo or test designation")
        if not self.workspace_id or not self.tenant_id:
            raise ValueError("DataFlow writes require one exact workspace and tenant")
        if self.capability_ids != DATAFLOW_CAPABILITIES:
            raise ValueError("DataFlow capability allowlist must be exact")

    def blocker(self, *, workspace_id: str, tenant_id: str) -> str | None:
        if not self.writes_enabled:
            return "dataflow_request_writes_globally_disabled"
        if workspace_id != self.workspace_id:
            return "workspace_not_allowlisted_for_dataflow_requests"
        if tenant_id != self.tenant_id:
            return "tenant_not_allowlisted_for_dataflow_requests"
        return None


@dataclass(frozen=True)
class DataFlowHttpResponse:
    status: int
    content_type: str
    body: Any


class DataFlowHttpTransport(Protocol):
    def list_clients(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse: ...
    def list_entities(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse: ...
    def list_periods(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse: ...
    def list_years(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse: ...
    def list_codes(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse: ...
    def list_providers(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse: ...
    def list_templates(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse: ...
    def list_requests(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse: ...
    def create_request(self, *, url: str, token: str, body: Mapping[str, Any]) -> DataFlowHttpResponse: ...
    def get_request(self, *, url: str, token: str) -> DataFlowHttpResponse: ...
    def get_request_history(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse: ...


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


class UrllibDataFlowHttpTransport:
    """Production HTTP transport restricted to the canonical DataFlow surface."""

    def __init__(self) -> None:
        self._opener = build_opener(_RejectRedirects())

    def list_clients(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse:
        return self._get_collection(url, token, query, _PATHS["clients"], {"$filter", "$skip", "$top"})

    def list_entities(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse:
        return self._get_collection(url, token, query, _PATHS["entities"], {"$filter", "$skip", "$top", "cmId"})

    def list_periods(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse:
        return self._get_collection(url, token, query, _PATHS["periods"], {"$filter", "$skip", "$top"})

    def list_years(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse:
        return self._get_collection(url, token, query, _PATHS["years"], {"$filter", "$skip", "$top"})

    def list_codes(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse:
        return self._get_collection(url, token, query, _PATHS["codes"], {"$filter", "$skip", "$top"})

    def list_providers(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse:
        return self._get_collection(url, token, query, _PATHS["providers"], {"$filter", "$skip", "$top"})

    def list_templates(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse:
        return self._get_collection(url, token, query, _PATHS["templates"], {"$filter", "$skip", "$top"})

    def list_requests(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse:
        return self._get_collection(url, token, query, _PATHS["requests"], {"$filter", "$skip", "$top"})

    def create_request(self, *, url: str, token: str, body: Mapping[str, Any]) -> DataFlowHttpResponse:
        self._url(url, _PATHS["requests"])
        return self._request("POST", url, token, body=body)

    def get_request(self, *, url: str, token: str) -> DataFlowHttpResponse:
        self._item_url(url, _PATHS["requests"])
        return self._request("GET", url, token)

    def get_request_history(self, *, url: str, token: str, query: Mapping[str, Any]) -> DataFlowHttpResponse:
        parsed = urlsplit(url)
        prefix = _PATHS["requests"] + "/"
        request_id = parsed.path.removeprefix(prefix).removesuffix("/history")
        if not parsed.path.startswith(prefix) or not parsed.path.endswith("/history") or "/" in request_id or not _ID.fullmatch(request_id):
            raise DataFlowAdapterError("unsupported_dataflow_history_url")
        self._base_url(parsed)
        self._query(query, {"$skip", "$top"})
        return self._request("GET", url + "?" + urlencode(query), token)

    def _get_collection(self, url: str, token: str, query: Mapping[str, Any], path: str, allowed: set[str]) -> DataFlowHttpResponse:
        self._url(url, path)
        self._query(query, allowed)
        return self._request("GET", url + "?" + urlencode(query), token)

    @staticmethod
    def _query(query: Mapping[str, Any], allowed: set[str]) -> None:
        if not isinstance(query, Mapping) or set(query) - allowed:
            raise DataFlowAdapterError("unsupported_dataflow_query")
        for key, value in query.items():
            if key in {"$skip", "$top"}:
                if not isinstance(value, int) or isinstance(value, bool) or value < 0 or value > MAX_ITEMS:
                    raise DataFlowAdapterError("unsupported_dataflow_query")
            elif not isinstance(value, str) or not value or len(value) > 2_048 or any(ord(ch) < 32 for ch in value):
                raise DataFlowAdapterError("unsupported_dataflow_query")

    @staticmethod
    def _base_url(parsed: Any) -> None:
        if parsed.scheme != "https" or parsed.hostname not in _ALLOWED_HOSTS or parsed.query or parsed.fragment:
            raise DataFlowAdapterError("unsupported_dataflow_url")

    @classmethod
    def _url(cls, url: str, path: str) -> None:
        parsed = urlsplit(url)
        cls._base_url(parsed)
        if parsed.path != path:
            raise DataFlowAdapterError("unsupported_dataflow_url")

    @classmethod
    def _item_url(cls, url: str, collection: str) -> None:
        parsed = urlsplit(url)
        cls._base_url(parsed)
        item = parsed.path.removeprefix(collection + "/")
        if not parsed.path.startswith(collection + "/") or "/" in item or not _ID.fullmatch(item):
            raise DataFlowAdapterError("unsupported_dataflow_item_url")

    def _request(self, method: str, url: str, token: str, *, body: Mapping[str, Any] | None = None) -> DataFlowHttpResponse:
        headers = {
            "Accept": "application/json",
            "Authorization": "Bearer " + token,
            "User-Agent": "Agent-Josh governed-dataflow/1",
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
                    raise DataFlowAdapterError("dataflow_response_too_large")
                content_type = str(response.headers.get("Content-Type") or "")
                parsed = json.loads(payload.decode("utf-8")) if payload else None
                return DataFlowHttpResponse(int(response.status), content_type, parsed)
        except HTTPError as error:
            return DataFlowHttpResponse(int(error.code), str((error.headers or {}).get("Content-Type") or ""), None)
        except (URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError) as error:
            raise DataFlowAdapterError("dataflow_transport_failed") from error


class OneSourceDataFlowRequestCapability:
    """Discover, de-duplicate, create and verify one DataFlow app request."""

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        token_provider: ScopedTokenProvider,
        policy: DataFlowDeploymentPolicy | None = None,
        transport: DataFlowHttpTransport | None = None,
    ) -> None:
        self._config_for_workspace = config_for_workspace
        self._token_provider = token_provider
        self._policy = policy or DataFlowDeploymentPolicy()
        self._transport = transport or UrllibDataFlowHttpTransport()

    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]:
        blocker = self._policy.blocker(workspace_id=workspace_id, tenant_id=tenant_id)
        if blocker is None:
            try:
                tenant = self._tenant(workspace_id, tenant_id)
                if self._token_provider.configured(tenant=tenant) is not True:
                    blocker = "dataflow_oauth_not_configured"
            except Exception:
                blocker = "dataflow_configuration_unavailable"
        return {
            "ready": blocker is None,
            "blocker": blocker,
            "capability_id": DATAFLOW_REQUEST_CREATE,
            "capability_ids": sorted(DATAFLOW_CAPABILITIES),
            "writes_enabled_globally": False,
            "workspace_allowlisted": blocker is None,
        }

    def prepare_request(self, *, workspace_id: str, tenant_id: str, client_id: str, requirement: Mapping[str, Any]) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(workspace_id, tenant_id)
        token = self._token(tenant, client_id)
        spec = self._requirement(requirement)
        base = tenant.api_base_url.rstrip("/")

        client = self._unique(
            self._all(self._transport.list_clients, base + _PATHS["clients"], token, {"$filter": self._eq("clientNumber", spec["client_number"])}),
            lambda item: item.get("clientNumber") == spec["client_number"] and item.get("clientName") == spec["client_name"],
            "dataflow_client_not_uniquely_discovered",
        )
        client_guid = self._identifier(client.get("clientId"), "dataflow_client_id_required")
        entity = self._unique(
            self._all(self._transport.list_entities, base + _PATHS["entities"], token, {"$filter": self._eq("entityShortName", spec["entity_short_name"]), "cmId": client_guid}),
            lambda item: item.get("entityShortName") == spec["entity_short_name"] and item.get("entityName") == spec["entity_name"],
            "dataflow_entity_not_uniquely_discovered",
        )
        entity_id = self._identifier(entity.get("entityGUID") or entity.get("id"), "dataflow_entity_id_required")
        template = self._unique(
            self._all(self._transport.list_templates, base + _PATHS["templates"], token, {"$filter": self._eq("templateName", spec["template_name"])}),
            lambda item: item.get("templateName") == spec["template_name"] and item.get("isArchive") is not True and item.get("notAvailable") is not True,
            "dataflow_template_not_uniquely_discovered",
        )
        template_id = self._identifier(template.get("templateId"), "dataflow_template_id_required")
        provider = self._unique(
            self._all(self._transport.list_providers, base + _PATHS["providers"], token, {"$filter": self._eq("name", spec["assigned_to"])}),
            lambda item: item.get("name") == spec["assigned_to"] and str(item.get("active") or "true").casefold() not in {"false", "inactive"},
            "dataflow_owner_not_uniquely_discovered",
        )
        owner_login = self._identifier(provider.get("login"), "dataflow_owner_login_required")
        owner_name = self._text(provider.get("name"), "dataflow_owner_name_required")

        periods = self._all(self._transport.list_periods, base + _PATHS["periods"], token, {"$filter": self._eq("clientNumber", spec["client_number"])})
        period = self._unique_value(periods, spec["period"], "dataflow_period_not_uniquely_discovered")
        codes = self._all(self._transport.list_codes, base + _PATHS["codes"], token, {})
        tax_type = self._unique_value(codes, spec["tax_type"], "dataflow_tax_type_not_uniquely_discovered")
        years = self._all(self._transport.list_years, base + _PATHS["years"], token, {})
        if sum(1 for item in years if str(item.get("year")) == str(spec["year"])) != 1:
            raise DataFlowAdapterError("dataflow_year_not_uniquely_discovered")

        body: dict[str, Any] = {
            "entityId": entity_id,
            "entityName": spec["entity_name"],
            "entityShortName": spec["entity_short_name"],
            "templateId": template_id,
            "templateName": spec["template_name"],
            "period": period,
            "taxType": tax_type,
            "year": str(spec["year"]),
            "clientName": spec["client_name"],
            "clientNumber": spec["client_number"],
            "scenario": spec["request_name"],
            "requestSource": "Agent Josh client.onboarding",
            "assignedTo": [{"loginName": owner_login, "user": owner_name, "isGroup": False, "notify": False}],
        }
        if spec.get("due_date"):
            body["dueDate"] = spec["due_date"]
        if template.get("templateVersion") is not None:
            body["templateVersion"] = str(template["templateVersion"])

        request_filter = " and ".join(
            (
                self._eq("clientNumber", body["clientNumber"]),
                self._eq("entityId", body["entityId"]),
                self._eq("templateId", body["templateId"]),
                "year eq " + str(spec["year"]),
                self._eq("period", body["period"]),
                self._eq("taxType", body["taxType"]),
                self._eq("scenario", body["scenario"]),
            )
        )
        candidates = self._all(self._transport.list_requests, base + _PATHS["requests"], token, {"$filter": request_filter})
        exact = [item for item in candidates if self._matches(item, body, owner_login)]
        if len(exact) > 1:
            raise DataFlowAdapterError("dataflow_idempotency_match_ambiguous")
        if candidates and len(exact) != len(candidates):
            raise DataFlowAdapterError("dataflow_idempotency_conflict")
        existing_id = None
        if exact:
            existing_id = self._identifier(exact[0].get("requestId"), "dataflow_existing_request_id_required")
        return {
            "request_body": body,
            "existing_request_id": existing_id,
            "client_id": client_guid,
            "entity_id": entity_id,
            "template_id": template_id,
            "owner_login": owner_login,
            "discovery_capability_ids": [
                DATAFLOW_CLIENTS_LIST, DATAFLOW_ENTITIES_LIST, DATAFLOW_PERIODS_LIST,
                DATAFLOW_YEARS_LIST, DATAFLOW_CODES_LIST, DATAFLOW_PROVIDERS_LIST,
                DATAFLOW_TEMPLATES_LIST, DATAFLOW_REQUESTS_LIST,
            ],
            "credentials_or_tokens_returned": False,
        }

    def create_request(self, *, workspace_id: str, tenant_id: str, client_id: str, prepared: Mapping[str, Any]) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(workspace_id, tenant_id)
        token = self._token(tenant, client_id)
        body = prepared.get("request_body")
        if not isinstance(body, Mapping) or prepared.get("existing_request_id") is not None:
            raise DataFlowAdapterError("dataflow_prepared_request_invalid")
        response = self._transport.create_request(url=tenant.api_base_url.rstrip("/") + _PATHS["requests"], token=token, body=body)
        payload = self._json(response, {201}, "dataflow_request_create")
        nested = payload.get("response")
        if not isinstance(nested, Mapping):
            raise DataFlowAdapterError("dataflow_request_create_contract_mismatch")
        request_id = self._identifier(nested.get("id"), "dataflow_request_id_required")
        if payload.get("status") is not None and str(payload["status"]).casefold() not in {"success", "succeeded", "created"}:
            raise DataFlowAdapterError("dataflow_request_create_not_successful")
        return {"request_id": request_id, "capability_id": DATAFLOW_REQUEST_CREATE, "credentials_or_tokens_returned": False}

    def read_request(self, *, workspace_id: str, tenant_id: str, client_id: str, prepared: Mapping[str, Any], request_id: str) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(workspace_id, tenant_id)
        token = self._token(tenant, client_id)
        identifier = self._identifier(request_id, "dataflow_request_id_required")
        body = prepared.get("request_body")
        if not isinstance(body, Mapping):
            raise DataFlowAdapterError("dataflow_prepared_request_invalid")
        base = tenant.api_base_url.rstrip("/") + _PATHS["requests"] + "/" + quote(identifier, safe="")
        details = self._json(self._transport.get_request(url=base, token=token), {200}, "dataflow_request_get")
        items = self._items(details, "dataflow_request_get")
        if len(items) != 1 or items[0].get("requestId") != identifier:
            raise DataFlowAdapterError("dataflow_request_readback_contract_mismatch")
        owner_login = self._identifier(prepared.get("owner_login"), "dataflow_owner_login_required")
        if not self._matches(items[0], body, owner_login):
            raise DataFlowAdapterError("dataflow_request_readback_mismatch")
        history = self._all(
            self._transport.get_request_history, base + "/history", token, {}
        )
        creation = [item for item in history if item.get("updateObjectId") == identifier and str(item.get("actionName") or "").casefold().startswith("creat")]
        if not creation:
            raise DataFlowAdapterError("dataflow_request_creation_history_not_verified")
        return {
            "request_id": identifier,
            "entity_id": body["entityId"],
            "template_id": body["templateId"],
            "period": body["period"],
            "tax_type": body["taxType"],
            "year": body["year"],
            "scenario": body["scenario"],
            "owner_login": owner_login,
            "ownership_confirmed": True,
            "history_confirmed": True,
            "capability_id": DATAFLOW_REQUEST_GET,
            "history_capability_id": DATAFLOW_REQUEST_HISTORY,
            "credentials_or_tokens_returned": False,
        }

    def _tenant(self, workspace_id: str, tenant_id: str) -> OneSourceTenant:
        config = self._config_for_workspace(workspace_id)
        route = config.product_routes.get(ProductFamily.DATAFLOW)
        if route is None or route.tenant_id != tenant_id or tenant_id not in config.tenants:
            raise DataFlowAdapterError("dataflow_tenant_route_mismatch")
        return config.tenants[tenant_id]

    def _authorized_tenant(self, workspace_id: str, tenant_id: str) -> OneSourceTenant:
        blocker = self._policy.blocker(workspace_id=workspace_id, tenant_id=tenant_id)
        if blocker:
            raise DataFlowAdapterError(blocker)
        return self._tenant(workspace_id, tenant_id)

    def _token(self, tenant: OneSourceTenant, client_id: str) -> str:
        client = self._identifier(client_id, "dataflow_oauth_client_id_required")
        token = str(self._token_provider.access_token(tenant=tenant, scopes=(DATAFLOW_SCOPE, OAUTH_CLIENT_SCOPE_PREFIX + client))).strip()
        if not token or len(token) > 16_384:
            raise DataFlowAdapterError("dataflow_access_token_unavailable")
        return token

    def _all(self, operation: Callable[..., DataFlowHttpResponse], url: str, token: str, query: Mapping[str, Any]) -> list[Mapping[str, Any]]:
        result: list[Mapping[str, Any]] = []
        skip = 0
        while True:
            response = operation(url=url, token=token, query={**query, "$skip": skip, "$top": PAGE_SIZE})
            body = self._json(response, {200}, "dataflow_discovery")
            items = self._items(body, "dataflow_discovery")
            result.extend(items)
            if len(result) > MAX_ITEMS:
                raise DataFlowAdapterError("dataflow_discovery_result_too_large")
            meta = body.get("_meta")
            total = meta.get("totalCount") if isinstance(meta, Mapping) else None
            if isinstance(total, int) and not isinstance(total, bool):
                if total > MAX_ITEMS:
                    raise DataFlowAdapterError("dataflow_discovery_result_too_large")
                if len(result) >= total:
                    break
            elif len(items) < PAGE_SIZE:
                break
            if not items:
                break
            skip += len(items)
        return result

    @staticmethod
    def _json(response: DataFlowHttpResponse, statuses: set[int], operation: str) -> Mapping[str, Any]:
        if response.status not in statuses:
            raise DataFlowAdapterError(f"{operation}_http_{response.status}")
        if "json" not in response.content_type.casefold() or not isinstance(response.body, Mapping):
            raise DataFlowAdapterError(f"{operation}_contract_mismatch")
        return response.body

    @staticmethod
    def _items(body: Mapping[str, Any], operation: str) -> list[Mapping[str, Any]]:
        items = body.get("items")
        if not isinstance(items, list) or any(not isinstance(item, Mapping) for item in items):
            raise DataFlowAdapterError(f"{operation}_contract_mismatch")
        return list(items)

    @staticmethod
    def _eq(field: str, value: Any) -> str:
        if field not in {"clientNumber", "entityShortName", "templateName", "name", "entityId", "templateId", "period", "taxType", "scenario"}:
            raise DataFlowAdapterError("unsupported_dataflow_filter_field")
        text = str(value or "").strip()
        if not text or len(text) > 256 or any(ord(ch) < 32 for ch in text):
            raise DataFlowAdapterError("invalid_dataflow_filter_value")
        return field + " eq '" + text.replace("'", "''") + "'"

    @staticmethod
    def _unique(items: list[Mapping[str, Any]], predicate: Callable[[Mapping[str, Any]], bool], error: str) -> Mapping[str, Any]:
        matches = [item for item in items if predicate(item)]
        if len(matches) != 1:
            raise DataFlowAdapterError(error)
        return matches[0]

    @classmethod
    def _unique_value(cls, items: list[Mapping[str, Any]], expected: str, error: str) -> str:
        values = []
        for item in items:
            object_id = item.get("objectId")
            candidates = [item.get("id"), item.get("listName")]
            if isinstance(object_id, Mapping):
                candidates.append(object_id.get("value"))
            if any(value is not None and str(value) == expected for value in candidates):
                values.append(expected)
        if len(values) != 1:
            raise DataFlowAdapterError(error)
        return values[0]

    @staticmethod
    def _matches(item: Mapping[str, Any], body: Mapping[str, Any], owner_login: str) -> bool:
        if any(
            str(item.get(read_key) if item.get(read_key) is not None else "") != str(body[write_key])
            for read_key, write_key in (
                ("entityId", "entityId"), ("entityName", "entityName"),
                ("entityShortName", "entityShortName"), ("templateId", "templateId"),
                ("templateName", "templateName"), ("period", "period"),
                ("taxType", "taxType"), ("year", "year"),
                ("clientName", "clientName"), ("clientNumber", "clientNumber"),
                ("scenario", "scenario"),
            )
        ):
            return False
        if body.get("dueDate") is not None and item.get("dueDate") != body["dueDate"]:
            return False
        if body.get("templateVersion") is not None and str(item.get("templateVersion")) != str(body["templateVersion"]):
            return False
        assigned = item.get("assignedToList")
        return isinstance(assigned, list) and any(isinstance(user, Mapping) and user.get("loginName") == owner_login for user in assigned)

    @classmethod
    def _requirement(cls, value: Mapping[str, Any]) -> dict[str, Any]:
        required = {"client_name", "client_number", "entity_name", "entity_short_name", "template_name", "period", "tax_type", "year", "request_name", "assigned_to", "source_evidence_ids"}
        allowed = required | {"due_date", "source_rule_id"}
        if not isinstance(value, Mapping) or set(value) - allowed or not required.issubset(value):
            raise DataFlowAdapterError("invalid_dataflow_requirement")
        result = dict(value)
        for key in required - {"source_evidence_ids", "year"}:
            result[key] = cls._text(result[key], "invalid_dataflow_requirement")
        if not isinstance(result["year"], int) or isinstance(result["year"], bool) or not 1900 <= result["year"] <= 2200:
            raise DataFlowAdapterError("invalid_dataflow_requirement")
        evidence = result["source_evidence_ids"]
        if not isinstance(evidence, list) or not evidence or any(not _ID.fullmatch(str(item or "")) for item in evidence):
            raise DataFlowAdapterError("invalid_dataflow_requirement")
        if result.get("due_date") is not None:
            due = cls._text(result["due_date"], "invalid_dataflow_requirement")
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", due):
                raise DataFlowAdapterError("invalid_dataflow_requirement")
            result["due_date"] = due
        if result.get("source_rule_id") is not None:
            result["source_rule_id"] = cls._identifier(
                result["source_rule_id"], "invalid_dataflow_requirement"
            )
        return result

    @staticmethod
    def _identifier(value: Any, error: str) -> str:
        text = str(value or "").strip()
        if not _ID.fullmatch(text):
            raise DataFlowAdapterError(error)
        return text

    @staticmethod
    def _text(value: Any, error: str) -> str:
        text = str(value or "").strip()
        if not text or len(text) > 256 or any(ord(ch) < 32 for ch in text):
            raise DataFlowAdapterError(error)
        return text
