"""Fixed canonical adapters for governed OSR period and OCT dataset setup."""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Callable, Mapping, Protocol, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .configuration import AppConfig, OneSourceTenant, ProductFamily
from .firm_onesource_adapters import (
    OCT_SCOPE,
    OAUTH_CLIENT_SCOPE_PREFIX,
    ScopedTokenProvider,
)


OSR_SCOPE = "urn:tr:onesource:auth:api:statutory-reporting"
OSR_REPORTING_ENTITIES_PATH = "/statutory-reporting/v1/reporting-entities"
OCT_MASTER_DATA_PATH = "/corporate-tax/v1/master-data"
OCT_DATASETS_PATH = "/corporate-tax/v1/datasets"

OSR_REPORTING_ENTITY_GET_CAPABILITY = "osr.reporting_entities.get"
OSR_REPORTING_ENTITY_SEARCH_CAPABILITY = "osr.reporting_entities.search"
OSR_REPORTING_ENTITY_RESOLVE_CAPABILITY = "osr.reporting_entity.resolve"
OSR_FINANCIAL_PERIOD_CREATE_CAPABILITY = "osr.financial_periods.create"
OSR_OPERATION_GET_CAPABILITY = "osr.operations.get"
OSR_PERIOD_CATEGORIES_GET_CAPABILITY = "osr.period.categories.list"
OSR_PERIOD_CURRENCIES_GET_CAPABILITY = "osr.period.currencies.list"
OSR_PERIOD_ACCOUNTS_GET_CAPABILITY = "osr.period.accounts.list"
OSR_PERIOD_ACCOUNTS_CREATE_CAPABILITY = "osr.period.accounts.create"
OCT_ENTITY_READINESS_CAPABILITY = "oct.master_data.entities.get"
OCT_DATASET_PURPOSES_CAPABILITY = "oct.master_data.dataset_purposes.list"
OCT_TEMPLATE_FAMILIES_CAPABILITY = "oct.master_data.template_families.list"
OCT_TEMPLATES_CAPABILITY = "oct.master_data.templates.list"
OCT_DATASET_CREATE_CAPABILITY = "oct.datasets.create"
OCT_DATASET_GET_CAPABILITY = "oct.datasets.get"

PRODUCT_SETUP_CAPABILITIES = frozenset(
    {
        OSR_REPORTING_ENTITY_GET_CAPABILITY,
        OSR_FINANCIAL_PERIOD_CREATE_CAPABILITY,
        OSR_OPERATION_GET_CAPABILITY,
        OSR_PERIOD_CATEGORIES_GET_CAPABILITY,
        OSR_PERIOD_CURRENCIES_GET_CAPABILITY,
        OSR_PERIOD_ACCOUNTS_GET_CAPABILITY,
        OSR_PERIOD_ACCOUNTS_CREATE_CAPABILITY,
        OCT_ENTITY_READINESS_CAPABILITY,
        OCT_DATASET_PURPOSES_CAPABILITY,
        OCT_TEMPLATE_FAMILIES_CAPABILITY,
        OCT_TEMPLATES_CAPABILITY,
        OCT_DATASET_CREATE_CAPABILITY,
        OCT_DATASET_GET_CAPABILITY,
    }
)
OSR_PRODUCT_SETUP_CAPABILITIES = frozenset(
    {
        OSR_REPORTING_ENTITY_GET_CAPABILITY,
        OSR_FINANCIAL_PERIOD_CREATE_CAPABILITY,
        OSR_OPERATION_GET_CAPABILITY,
        OSR_PERIOD_CATEGORIES_GET_CAPABILITY,
        OSR_PERIOD_CURRENCIES_GET_CAPABILITY,
    }
)
OSR_REPORTING_SETUP_CAPABILITIES = frozenset(
    {
        OSR_REPORTING_ENTITY_GET_CAPABILITY,
        OSR_PERIOD_CATEGORIES_GET_CAPABILITY,
        OSR_PERIOD_CURRENCIES_GET_CAPABILITY,
        OSR_PERIOD_ACCOUNTS_GET_CAPABILITY,
        OSR_PERIOD_ACCOUNTS_CREATE_CAPABILITY,
    }
)
OCT_PRODUCT_SETUP_CAPABILITIES = PRODUCT_SETUP_CAPABILITIES - OSR_PRODUCT_SETUP_CAPABILITIES

MAX_RESPONSE_BYTES = 1_048_576
REQUEST_TIMEOUT_SECONDS = 15.0
_UUID = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-5][0-9a-fA-F]{3}-"
    r"[89aAbB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}"
)
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
_ALLOWED_HOSTS = frozenset(
    {
        "api.onesourcetax.com",
        "api-emea.onesourcetax.com",
        "api-apac.onesourcetax.com",
        "api-uat.onesourcetax.com",
    }
)


class ProductSetupAdapterError(RuntimeError):
    """Secret-safe fixed product setup adapter failure."""


@dataclass(frozen=True)
class ProductSetupDeploymentPolicy:
    """Exact demo/test allowlist; the global default remains disabled."""

    writes_enabled: bool = False
    designation: str | None = None
    workspace_id: str | None = None
    tenant_id: str | None = None
    capability_ids: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not self.writes_enabled:
            if any((self.designation, self.workspace_id, self.tenant_id, self.capability_ids)):
                raise ValueError("disabled product setup policy cannot retain an allowlist")
            return
        if self.designation not in {"demo", "test"}:
            raise ValueError("product setup writes require a demo or test designation")
        if not self.workspace_id or not self.tenant_id:
            raise ValueError("product setup writes require one exact workspace and tenant")
        if self.capability_ids != PRODUCT_SETUP_CAPABILITIES:
            raise ValueError("product setup capability allowlist must be exact")

    def blocker(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        required_capabilities: frozenset[str],
    ) -> str | None:
        if not self.writes_enabled:
            return "onesource_product_setup_writes_globally_disabled"
        if workspace_id != self.workspace_id:
            return "workspace_not_allowlisted_for_onesource_product_setup"
        if tenant_id != self.tenant_id:
            return "tenant_not_allowlisted_for_onesource_product_setup"
        if required_capabilities - self.capability_ids:
            return "onesource_product_setup_capability_not_allowlisted"
        return None


@dataclass(frozen=True)
class ProductSetupHttpResponse:
    status: int
    content_type: str
    body: Any


class ProductSetupHttpTransport(Protocol):
    def search_osr_reporting_entities(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse: ...

    def get_osr_reporting_entity(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse: ...

    def create_osr_financial_period(
        self, *, url: str, token: str, body: Mapping[str, Any]
    ) -> ProductSetupHttpResponse: ...

    def get_osr_operation(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse: ...

    def get_osr_period_categories(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse: ...

    def get_osr_period_currencies(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse: ...

    def get_osr_period_accounts(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse: ...

    def create_osr_period_accounts(
        self, *, url: str, token: str, body: Sequence[Mapping[str, Any]]
    ) -> ProductSetupHttpResponse: ...

    def get_oct_entity(self, *, url: str, token: str) -> ProductSetupHttpResponse: ...

    def list_oct_dataset_purposes(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse: ...

    def list_oct_template_families(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse: ...

    def list_oct_templates(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse: ...

    def create_oct_dataset(
        self, *, url: str, token: str, body: Mapping[str, Any]
    ) -> ProductSetupHttpResponse: ...

    def get_oct_dataset(self, *, url: str, token: str) -> ProductSetupHttpResponse: ...


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


class UrllibProductSetupHttpTransport:
    """Production transport restricted to fixed canonical operations."""

    def __init__(self) -> None:
        self._opener = build_opener(_RejectRedirects())

    def search_osr_reporting_entities(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse:
        parsed = urlsplit(url)
        query = parse_qs(parsed.query, keep_blank_values=True)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in _ALLOWED_HOSTS
            or parsed.path != OSR_REPORTING_ENTITIES_PATH
            or parsed.fragment
            or set(query) != {"page", "pagesize", "search"}
            or any(len(values) != 1 for values in query.values())
            or not query["page"][0].isdigit()
            or query["pagesize"] != ["10"]
            or not query["search"][0]
        ):
            raise ProductSetupAdapterError("unsupported_osr_reporting_entity_search_url")
        return self._request("GET", url, token)

    def get_osr_reporting_entity(self, *, url: str, token: str) -> ProductSetupHttpResponse:
        self._uuid_item(url, OSR_REPORTING_ENTITIES_PATH)
        return self._request("GET", url, token)

    def create_osr_financial_period(
        self, *, url: str, token: str, body: Mapping[str, Any]
    ) -> ProductSetupHttpResponse:
        parsed = urlsplit(url)
        prefix = OSR_REPORTING_ENTITIES_PATH + "/"
        suffix = "/financial-periods"
        entity_id = parsed.path.removeprefix(prefix).removesuffix(suffix)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in _ALLOWED_HOSTS
            or parsed.query
            or parsed.fragment
            or not parsed.path.startswith(prefix)
            or not parsed.path.endswith(suffix)
            or "/" in entity_id
            or not _UUID.fullmatch(entity_id)
        ):
            raise ProductSetupAdapterError("unsupported_osr_financial_period_url")
        return self._request("POST", url, token, body=body)

    def get_osr_operation(self, *, url: str, token: str) -> ProductSetupHttpResponse:
        self._uuid_item(url, OSR_REPORTING_ENTITIES_PATH + "/operations")
        return self._request("GET", url, token)

    def get_osr_period_categories(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse:
        self._osr_period_child(url, "categories")
        return self._request("GET", url, token)

    def get_osr_period_currencies(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse:
        self._osr_period_child(url, "currencies")
        return self._request("GET", url, token)

    def get_osr_period_accounts(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse:
        self._osr_period_accounts(url)
        return self._request("GET", url, token)

    def create_osr_period_accounts(
        self, *, url: str, token: str, body: Sequence[Mapping[str, Any]]
    ) -> ProductSetupHttpResponse:
        self._osr_period_accounts(url)
        return self._request("POST", url, token, body=list(body))

    def get_oct_entity(self, *, url: str, token: str) -> ProductSetupHttpResponse:
        self._uuid_item(url, OCT_MASTER_DATA_PATH + "/entities")
        return self._request("GET", url, token)

    def list_oct_dataset_purposes(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse:
        self._collection(url, OCT_MASTER_DATA_PATH + "/dataset-purposes")
        return self._request("GET", url, token)

    def list_oct_template_families(
        self, *, url: str, token: str
    ) -> ProductSetupHttpResponse:
        self._collection(url, OCT_MASTER_DATA_PATH + "/template-families")
        return self._request("GET", url, token)

    def list_oct_templates(self, *, url: str, token: str) -> ProductSetupHttpResponse:
        parsed = urlsplit(url)
        prefix = OCT_MASTER_DATA_PATH + "/template-families/"
        suffix = "/templates"
        family_id = parsed.path.removeprefix(prefix).removesuffix(suffix)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in _ALLOWED_HOSTS
            or parsed.query
            or parsed.fragment
            or not parsed.path.startswith(prefix)
            or not parsed.path.endswith(suffix)
            or not family_id.isdigit()
        ):
            raise ProductSetupAdapterError("unsupported_oct_templates_url")
        return self._request("GET", url, token)

    def create_oct_dataset(
        self, *, url: str, token: str, body: Mapping[str, Any]
    ) -> ProductSetupHttpResponse:
        self._collection(url, OCT_DATASETS_PATH)
        return self._request("POST", url, token, body=body)

    def get_oct_dataset(self, *, url: str, token: str) -> ProductSetupHttpResponse:
        self._uuid_item(url, OCT_DATASETS_PATH)
        return self._request("GET", url, token)

    @staticmethod
    def _collection(url: str, path: str) -> None:
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in _ALLOWED_HOSTS
            or parsed.query
            or parsed.fragment
            or parsed.path != path
        ):
            raise ProductSetupAdapterError("unsupported_product_setup_collection_url")

    @staticmethod
    def _osr_period_child(url: str, child: str) -> None:
        parsed = urlsplit(url)
        prefix = OSR_REPORTING_ENTITIES_PATH + "/"
        parts = parsed.path.removeprefix(prefix).split("/")
        if (
            parsed.scheme != "https"
            or parsed.hostname not in _ALLOWED_HOSTS
            or parsed.query
            or parsed.fragment
            or not parsed.path.startswith(prefix)
            or len(parts) != 4
            or parts[1] != "financial-periods"
            or parts[3] != child
            or not _UUID.fullmatch(parts[0])
            or not _UUID.fullmatch(parts[2])
        ):
            raise ProductSetupAdapterError("unsupported_osr_period_readback_url")

    @staticmethod
    def _osr_period_accounts(url: str) -> None:
        parsed = urlsplit(url)
        prefix = OSR_REPORTING_ENTITIES_PATH + "/"
        parts = parsed.path.removeprefix(prefix).split("/")
        if (
            parsed.scheme != "https"
            or parsed.hostname not in _ALLOWED_HOSTS
            or parsed.query
            or parsed.fragment
            or not parsed.path.startswith(prefix)
            or len(parts) != 5
            or parts[1] != "financial-periods"
            or parts[3:] != ["bulk", "accounts"]
            or not _UUID.fullmatch(parts[0])
            or not _UUID.fullmatch(parts[2])
        ):
            raise ProductSetupAdapterError("unsupported_osr_period_accounts_url")

    @staticmethod
    def _uuid_item(url: str, collection: str) -> None:
        parsed = urlsplit(url)
        item = parsed.path.removeprefix(collection + "/")
        if (
            parsed.scheme != "https"
            or parsed.hostname not in _ALLOWED_HOSTS
            or parsed.query
            or parsed.fragment
            or not parsed.path.startswith(collection + "/")
            or "/" in item
            or not _UUID.fullmatch(item)
        ):
            raise ProductSetupAdapterError("unsupported_product_setup_item_url")

    def _request(
        self,
        method: str,
        url: str,
        token: str,
        *,
        body: Any = None,
    ) -> ProductSetupHttpResponse:
        headers = {
            "Accept": "application/json",
            "Authorization": "Bearer " + token,
            "User-Agent": "Agent-Josh governed-product-setup/1",
        }
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode(
                "utf-8"
            )
        request = Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                payload = response.read(MAX_RESPONSE_BYTES + 1)
                if len(payload) > MAX_RESPONSE_BYTES:
                    raise ProductSetupAdapterError("product_setup_response_too_large")
                content_type = str(response.headers.get("Content-Type") or "")
                parsed = json.loads(payload.decode("utf-8")) if payload else None
                return ProductSetupHttpResponse(int(response.status), content_type, parsed)
        except HTTPError as error:
            headers = error.headers or {}
            return ProductSetupHttpResponse(
                int(error.code), str(headers.get("Content-Type") or ""), None
            )
        except (URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError) as error:
            raise ProductSetupAdapterError("product_setup_transport_failed") from error


class _ProductSetupBase:
    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        token_provider: ScopedTokenProvider,
        policy: ProductSetupDeploymentPolicy | None,
        transport: ProductSetupHttpTransport | None,
    ) -> None:
        self._config_for_workspace = config_for_workspace
        self._token_provider = token_provider
        self._policy = policy or ProductSetupDeploymentPolicy()
        self._transport = transport or UrllibProductSetupHttpTransport()

    def _tenant(
        self, workspace_id: str, tenant_id: str, product: ProductFamily
    ) -> OneSourceTenant:
        config = self._config_for_workspace(workspace_id)
        route = config.product_routes.get(product)
        if route is None or route.tenant_id != tenant_id or tenant_id not in config.tenants:
            raise ProductSetupAdapterError("product_setup_tenant_route_mismatch")
        return config.tenants[tenant_id]

    def _authorized_tenant(
        self,
        workspace_id: str,
        tenant_id: str,
        product: ProductFamily,
        capabilities: frozenset[str],
    ) -> OneSourceTenant:
        blocker = self._policy.blocker(
            workspace_id=workspace_id,
            tenant_id=tenant_id,
            required_capabilities=capabilities,
        )
        if blocker:
            raise ProductSetupAdapterError(blocker)
        return self._tenant(workspace_id, tenant_id, product)

    def _readiness(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        product: ProductFamily,
        capabilities: frozenset[str],
        capability_id: str,
    ) -> Mapping[str, Any]:
        blocker = self._policy.blocker(
            workspace_id=workspace_id,
            tenant_id=tenant_id,
            required_capabilities=capabilities,
        )
        if blocker is None:
            try:
                tenant = self._tenant(workspace_id, tenant_id, product)
                if self._token_provider.configured(tenant=tenant) is not True:
                    blocker = "onesource_product_setup_oauth_not_configured"
            except Exception:
                blocker = "onesource_product_setup_configuration_unavailable"
        return {
            "ready": blocker is None,
            "blocker": blocker,
            "capability_id": capability_id,
            "capability_ids": sorted(capabilities),
            "writes_enabled_globally": False,
            "workspace_allowlisted": blocker is None,
        }

    def _token(
        self, tenant: OneSourceTenant, product_scope: str, client_id: str
    ) -> str:
        client = self._identifier(client_id, "product_setup_client_id_required")
        token = str(
            self._token_provider.access_token(
                tenant=tenant,
                scopes=(product_scope, OAUTH_CLIENT_SCOPE_PREFIX + client),
            )
        ).strip()
        if not token or len(token) > 16_384:
            raise ProductSetupAdapterError("onesource_product_setup_access_token_unavailable")
        return token

    @staticmethod
    def _identifier(value: Any, error: str) -> str:
        identifier = str(value or "").strip()
        if not _ID.fullmatch(identifier):
            raise ProductSetupAdapterError(error)
        return identifier

    @staticmethod
    def _uuid(value: Any, error: str) -> str:
        identifier = str(value or "").strip()
        if not _UUID.fullmatch(identifier):
            raise ProductSetupAdapterError(error)
        return identifier

    @staticmethod
    def _json(
        response: ProductSetupHttpResponse, statuses: set[int], operation: str
    ) -> Mapping[str, Any]:
        if response.status not in statuses:
            raise ProductSetupAdapterError(f"{operation}_http_{response.status}")
        if "json" not in response.content_type.lower() or not isinstance(
            response.body, Mapping
        ):
            raise ProductSetupAdapterError(f"{operation}_contract_mismatch")
        return response.body

    @staticmethod
    def _items(body: Mapping[str, Any], operation: str) -> list[Mapping[str, Any]]:
        items = body.get("items")
        if not isinstance(items, list) or any(not isinstance(item, Mapping) for item in items):
            raise ProductSetupAdapterError(f"{operation}_contract_mismatch")
        return list(items)

    @staticmethod
    def _json_list(
        response: ProductSetupHttpResponse, statuses: set[int], operation: str
    ) -> list[Mapping[str, Any]]:
        if response.status not in statuses:
            raise ProductSetupAdapterError(f"{operation}_http_{response.status}")
        if (
            "json" not in response.content_type.lower()
            or not isinstance(response.body, list)
            or any(not isinstance(item, Mapping) for item in response.body)
        ):
            raise ProductSetupAdapterError(f"{operation}_contract_mismatch")
        return list(response.body)


class OneSourceOsrReportingEntityResolver(_ProductSetupBase):
    """Resolve an exact existing OSR entity without claiming Platform association."""

    _PAGE_SIZE = 10
    _MAX_PAGES = 100

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        token_provider: ScopedTokenProvider,
        transport: ProductSetupHttpTransport | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        super().__init__(
            config_for_workspace=config_for_workspace,
            token_provider=token_provider,
            policy=None,
            transport=transport,
        )
        self._clock = clock or (lambda: datetime.now(UTC))

    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]:
        blocker = None
        try:
            tenant = self._tenant(
                workspace_id, tenant_id, ProductFamily.STATUTORY_REPORTING
            )
            if self._token_provider.configured(tenant=tenant) is not True:
                blocker = "osr_reporting_entity_resolver_oauth_not_configured"
        except Exception:
            blocker = "osr_reporting_entity_resolver_configuration_unavailable"
        return {
            "ready": blocker is None,
            "blocker": blocker,
            "capability_id": OSR_REPORTING_ENTITY_RESOLVE_CAPABILITY,
            "capability_ids": [
                OSR_REPORTING_ENTITY_SEARCH_CAPABILITY,
                OSR_REPORTING_ENTITY_GET_CAPABILITY,
            ],
            "read_only": True,
            "writes_enabled": False,
            "execution_authority_issued": False,
        }

    def resolve(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        platform_entity_id: str,
        expected_code: str,
        expected_name: str,
    ) -> Mapping[str, Any]:
        """Search by explicit identity, then positively read back one exact match."""

        tenant = self._tenant(
            workspace_id, tenant_id, ProductFamily.STATUTORY_REPORTING
        )
        platform_id = self._identifier(
            platform_entity_id, "platform_entity_id_required"
        )
        code = self._expected_text(expected_code, "osr_expected_code_required")
        name = self._expected_text(expected_name, "osr_expected_name_required")
        token = self._token(tenant, OSR_SCOPE, client_id)
        base = tenant.api_base_url.rstrip("/") + OSR_REPORTING_ENTITIES_PATH
        candidates: list[Mapping[str, Any]] = []
        for page in range(self._MAX_PAGES):
            query = urlencode(
                {"page": page, "pagesize": self._PAGE_SIZE, "search": code}
            )
            batch = self._json_list(
                self._transport.search_osr_reporting_entities(
                    url=base + "?" + query,
                    token=token,
                ),
                {200},
                "osr_reporting_entity_search",
            )
            candidates.extend(batch)
            if len(batch) < self._PAGE_SIZE:
                break
        else:
            raise ProductSetupAdapterError("osr_reporting_entity_search_bound_exceeded")

        exact = [
            item
            for item in candidates
            if item.get("code") == code and item.get("name") == name
        ]
        observed_at = self._clock()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ProductSetupAdapterError("osr_reporting_entity_observed_at_invalid")
        base_result = {
            "capability_id": OSR_REPORTING_ENTITY_RESOLVE_CAPABILITY,
            "source_capability_ids": [
                OSR_REPORTING_ENTITY_SEARCH_CAPABILITY,
                OSR_REPORTING_ENTITY_GET_CAPABILITY,
            ],
            "platform_entity_id": platform_id,
            "expected_code": code,
            "expected_name": name,
            "candidate_count": len(candidates),
            "exact_match_count": len(exact),
            "observed_at": observed_at.astimezone(UTC).isoformat(),
            "read_only": True,
            "write_performed": False,
            "platform_association_verifiable_from_canonical_contract": False,
            "platform_association_verified": False,
            "application_ready": False,
            "financial_period_setup_ready": False,
            "execution_authority_issued": False,
            "credentials_or_tokens_returned": False,
        }
        if not exact:
            return {
                **base_result,
                "status": "not_found",
                "reporting_entity_id": None,
                "detail_readback_confirmed": False,
                "blockers": [
                    "osr_reporting_entity_activation_and_platform_association_unresolved"
                ],
                "next_action": "retain_blocked_activation_seam",
            }
        if len(exact) != 1:
            return {
                **base_result,
                "status": "ambiguous",
                "reporting_entity_id": None,
                "detail_readback_confirmed": False,
                "blockers": ["osr_reporting_entity_exact_identity_ambiguous"],
                "next_action": "operator_must_supply_unique_exact_identity",
            }

        entity_id = self._uuid(
            exact[0].get("id"), "osr_reporting_entity_contract_mismatch"
        )
        detail = self._json(
            self._transport.get_osr_reporting_entity(
                url=base + "/" + quote(entity_id, safe=""), token=token
            ),
            {200},
            "osr_reporting_entity_get",
        )
        if (
            self._uuid(
                detail.get("id"), "osr_reporting_entity_contract_mismatch"
            )
            != entity_id
            or detail.get("code") != code
            or detail.get("name") != name
        ):
            raise ProductSetupAdapterError("osr_reporting_entity_detail_mismatch")
        if detail.get("isTemplateEntity") is not False:
            return {
                **base_result,
                "status": "template_entity_rejected",
                "reporting_entity_id": entity_id,
                "detail_readback_confirmed": True,
                "non_template_entity_confirmed": False,
                "blockers": ["osr_non_template_reporting_entity_required"],
                "next_action": "operator_must_resolve_non_template_reporting_entity",
            }
        return {
            **base_result,
            "status": "resolved_read_only",
            "reporting_entity_id": entity_id,
            "detail_readback_confirmed": True,
            "non_template_entity_confirmed": True,
            "blockers": [
                "osr_platform_common_entity_association_not_provable_from_canonical_contract"
            ],
            "next_action": "obtain_authoritative_platform_association_evidence",
        }

    @classmethod
    def diagnose_platform_association(
        cls,
        *,
        platform_entity_readback: Mapping[str, Any],
        osr_resolution: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        """Compare both canonical readbacks without promoting equality to proof."""

        if not isinstance(platform_entity_readback, Mapping) or not isinstance(
            osr_resolution, Mapping
        ):
            raise ProductSetupAdapterError("osr_association_diagnostic_contract_mismatch")
        if platform_entity_readback.get("credentials_or_tokens_returned") is not False:
            raise ProductSetupAdapterError("osr_association_diagnostic_secret_boundary")
        platform_id = cls._identifier(
            platform_entity_readback.get("id"), "platform_entity_id_required"
        )
        unit_guid = cls._identifier(
            platform_entity_readback.get("unit_guid"), "platform_entity_unit_guid_required"
        )
        if osr_resolution.get("platform_entity_id") != platform_id:
            raise ProductSetupAdapterError("osr_association_diagnostic_entity_mismatch")
        raw_related_apps = platform_entity_readback.get("related_apps")
        if not isinstance(raw_related_apps, list) or any(
            not isinstance(item, str) for item in raw_related_apps
        ):
            raise ProductSetupAdapterError(
                "osr_association_diagnostic_related_apps_contract_mismatch"
            )
        related_apps = {item.strip().upper() for item in raw_related_apps if item.strip()}
        resolved = (
            osr_resolution.get("status") == "resolved_read_only"
            and osr_resolution.get("detail_readback_confirmed") is True
            and osr_resolution.get("non_template_entity_confirmed") is True
            and bool(osr_resolution.get("reporting_entity_id"))
        )
        identity_alignment = (
            platform_entity_readback.get("code") == osr_resolution.get("expected_code")
            and platform_entity_readback.get("name") == osr_resolution.get("expected_name")
        )
        platform_association = "OSR" in related_apps
        blockers = []
        if not platform_association:
            blockers.append("platform_osr_related_app_association_not_verified")
        if not resolved:
            blockers.append("exact_non_template_osr_reporting_entity_not_resolved")
        blockers.append(
            "platform_to_osr_reporting_entity_shared_identifier_not_exposed"
        )
        return {
            "capability_id": "osr.reporting_entity.platform_association.diagnose",
            "read_only": True,
            "platform_entity_id": platform_id,
            "platform_entity_unit_guid": unit_guid,
            "reporting_entity_id": osr_resolution.get("reporting_entity_id"),
            "platform_osr_related_app_association_verified": platform_association,
            "exact_non_template_osr_reporting_entity_resolved": resolved,
            "code_and_name_candidate_alignment": identity_alignment,
            "candidate_alignment_is_association_proof": False,
            "canonical_shared_identifier_field": None,
            "platform_identifier_fields_checked": [
                "id",
                "unit_guid",
                "linked_version_guids",
            ],
            "osr_identifier_fields_checked": ["id", "workflowId"],
            "platform_association_verified": False,
            "application_ready": False,
            "execution_authority_issued": False,
            "blockers": blockers,
            "credentials_or_tokens_returned": False,
        }

    @staticmethod
    def _expected_text(value: Any, error: str) -> str:
        text = str(value or "").strip()
        if not text or len(text) > 256 or any(ord(character) < 32 for character in text):
            raise ProductSetupAdapterError(error)
        return text


class OneSourceOsrFinancialPeriodCapability(_ProductSetupBase):
    """OSR reporting-entity read, financial-period create and async readback."""

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        token_provider: ScopedTokenProvider,
        policy: ProductSetupDeploymentPolicy | None = None,
        transport: ProductSetupHttpTransport | None = None,
        wait: Callable[[float], None] = time.sleep,
        verification_attempts: int = 10,
    ) -> None:
        super().__init__(
            config_for_workspace=config_for_workspace,
            token_provider=token_provider,
            policy=policy,
            transport=transport,
        )
        if verification_attempts < 1 or verification_attempts > 30:
            raise ValueError("OSR verification attempts must be between 1 and 30")
        self._wait = wait
        self._verification_attempts = verification_attempts

    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]:
        return self._readiness(
            workspace_id=workspace_id,
            tenant_id=tenant_id,
            product=ProductFamily.STATUTORY_REPORTING,
            capabilities=OSR_PRODUCT_SETUP_CAPABILITIES,
            capability_id=OSR_FINANCIAL_PERIOD_CREATE_CAPABILITY,
        )

    def read_application_readiness(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        platform_entity_id: str,
        reporting_entity_id: str,
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(
            workspace_id,
            tenant_id,
            ProductFamily.STATUTORY_REPORTING,
            OSR_PRODUCT_SETUP_CAPABILITIES,
        )
        entity_id = self._uuid(reporting_entity_id, "osr_reporting_entity_id_required")
        response = self._transport.get_osr_reporting_entity(
            url=self._base(tenant) + "/" + quote(entity_id, safe=""),
            token=self._token(tenant, OSR_SCOPE, client_id),
        )
        body = self._json(response, {200}, "osr_reporting_entity_get")
        actual_id = self._uuid(body.get("id"), "osr_reporting_entity_contract_mismatch")
        ready = actual_id == entity_id and body.get("isTemplateEntity") is not True
        return {
            "platform_entity_id": self._identifier(
                platform_entity_id, "platform_entity_id_required"
            ),
            "product_entity_id": actual_id,
            "application_ready": ready,
            "capability_id": OSR_REPORTING_ENTITY_GET_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    def create_financial_period(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        period_spec: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(
            workspace_id,
            tenant_id,
            ProductFamily.STATUTORY_REPORTING,
            OSR_PRODUCT_SETUP_CAPABILITIES,
        )
        entity_id = self._uuid(
            period_spec.get("reporting_entity_id"), "osr_reporting_entity_id_required"
        )
        body: dict[str, Any] = {
            "startDate": str(period_spec.get("start_date")),
            "endDate": str(period_spec.get("end_date")),
        }
        if period_spec.get("template_name") is not None:
            body["templateName"] = str(period_spec["template_name"])
        if period_spec.get("template_version") is not None:
            body["templateVersion"] = int(period_spec["template_version"])
        response = self._transport.create_osr_financial_period(
            url=self._base(tenant)
            + "/"
            + quote(entity_id, safe="")
            + "/financial-periods",
            token=self._token(tenant, OSR_SCOPE, client_id),
            body=body,
        )
        result = self._json(response, {202}, "osr_financial_period_create")
        operation_id = self._uuid(
            result.get("operationId"), "osr_financial_period_operation_id_required"
        )
        response_type = result.get("financialPeriodResponseType")
        if response_type not in {"NewFinancialPeriod", "RollForward"}:
            raise ProductSetupAdapterError(
                "osr_financial_period_response_type_contract_mismatch"
            )
        return {
            "operation_id": operation_id,
            "reporting_entity_id": entity_id,
            "initial_status": str(result.get("status") or ""),
            "financial_period_response_type": response_type,
            "roll_forward_observed": response_type == "RollForward",
            "capability_id": OSR_FINANCIAL_PERIOD_CREATE_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    def read_financial_period_completion(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        period_spec: Mapping[str, Any],
        create_result: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(
            workspace_id,
            tenant_id,
            ProductFamily.STATUTORY_REPORTING,
            OSR_PRODUCT_SETUP_CAPABILITIES,
        )
        operation_id = self._uuid(
            create_result.get("operation_id"), "osr_operation_id_required"
        )
        response_type = create_result.get("financial_period_response_type")
        if response_type not in {"NewFinancialPeriod", "RollForward"}:
            raise ProductSetupAdapterError(
                "osr_financial_period_response_type_contract_mismatch"
            )
        token = self._token(tenant, OSR_SCOPE, client_id)
        status_body: Mapping[str, Any] = {}
        for attempt in range(self._verification_attempts):
            response = self._transport.get_osr_operation(
                url=self._base(tenant)
                + "/operations/"
                + quote(operation_id, safe=""),
                token=token,
            )
            status_body = self._json(response, {200}, "osr_operation_get")
            status = str(status_body.get("status") or "").lower()
            if status in {"success", "fail", "failed"}:
                break
            if attempt + 1 < self._verification_attempts:
                self._wait(min(2.0**attempt, 8.0))
        status = str(status_body.get("status") or "")
        if status.lower() != "success":
            raise ProductSetupAdapterError("osr_financial_period_not_verified_success")
        financial_period_id = self._uuid(
            status_body.get("financialPeriodId"),
            "osr_financial_period_id_absent_from_operation_readback",
        )
        reporting_entity_id = self._uuid(
            status_body.get("reportingEntityId"),
            "osr_reporting_entity_id_absent_from_operation_readback",
        )
        if reporting_entity_id != period_spec.get("reporting_entity_id"):
            raise ProductSetupAdapterError("osr_financial_period_entity_mismatch")
        entity_response = self._transport.get_osr_reporting_entity(
            url=self._base(tenant) + "/" + quote(reporting_entity_id, safe=""),
            token=token,
        )
        entity_body = self._json(
            entity_response, {200}, "osr_reporting_entity_post_period_get"
        )
        if self._uuid(
            entity_body.get("id"), "osr_reporting_entity_contract_mismatch"
        ) != reporting_entity_id:
            raise ProductSetupAdapterError("osr_financial_period_entity_mismatch")
        verified_end_date = str(
            entity_body.get("latestFinancialPeriodEndDate") or ""
        )[:10]
        if verified_end_date != period_spec.get("end_date"):
            raise ProductSetupAdapterError("osr_financial_period_end_date_mismatch")
        period_base = (
            self._base(tenant)
            + "/"
            + quote(reporting_entity_id, safe="")
            + "/financial-periods/"
            + quote(financial_period_id, safe="")
        )
        categories = self._json(
            self._transport.get_osr_period_categories(
                url=period_base + "/categories", token=token
            ),
            {200},
            "osr_period_categories_get",
        )
        category_items = self._items(categories, "osr_period_categories_get")
        if not category_items:
            raise ProductSetupAdapterError("osr_reporting_setup_categories_absent")
        currencies_response = self._transport.get_osr_period_currencies(
            url=period_base + "/currencies", token=token
        )
        if currencies_response.status != 200:
            raise ProductSetupAdapterError(
                f"osr_period_currencies_get_http_{currencies_response.status}"
            )
        if "json" not in currencies_response.content_type.lower() or not isinstance(
            currencies_response.body, list
        ) or any(not isinstance(item, Mapping) for item in currencies_response.body):
            raise ProductSetupAdapterError("osr_period_currencies_get_contract_mismatch")
        return {
            "operation_id": operation_id,
            "financial_period_id": financial_period_id,
            "reporting_entity_id": reporting_entity_id,
            "operation_status": status,
            "financial_period_response_type": response_type,
            "roll_forward_observed": response_type == "RollForward",
            "approved_start_date": period_spec["start_date"],
            "verified_end_date": verified_end_date,
            "root_category_count": len(category_items),
            "currency_count": len(currencies_response.body),
            "reporting_setup_readback_passed": True,
            "capability_id": OSR_OPERATION_GET_CAPABILITY,
            "reporting_setup_capability_ids": [
                OSR_PERIOD_CATEGORIES_GET_CAPABILITY,
                OSR_PERIOD_CURRENCIES_GET_CAPABILITY,
            ],
            "credentials_or_tokens_returned": False,
        }

    @staticmethod
    def _base(tenant: OneSourceTenant) -> str:
        return tenant.api_base_url.rstrip("/") + OSR_REPORTING_ENTITIES_PATH


class OneSourceOsrReportingSetupCapability(_ProductSetupBase):
    """Verify a financial period and idempotently create only missing accounts."""

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        token_provider: ScopedTokenProvider,
        policy: ProductSetupDeploymentPolicy | None = None,
        transport: ProductSetupHttpTransport | None = None,
    ) -> None:
        super().__init__(
            config_for_workspace=config_for_workspace,
            token_provider=token_provider,
            policy=policy,
            transport=transport,
        )

    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]:
        return self._readiness(
            workspace_id=workspace_id,
            tenant_id=tenant_id,
            product=ProductFamily.STATUTORY_REPORTING,
            capabilities=OSR_REPORTING_SETUP_CAPABILITIES,
            capability_id=OSR_PERIOD_ACCOUNTS_CREATE_CAPABILITY,
        )

    def read_period_readiness(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        reporting_entity_id: str,
        financial_period_id: str,
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(
            workspace_id,
            tenant_id,
            ProductFamily.STATUTORY_REPORTING,
            OSR_REPORTING_SETUP_CAPABILITIES,
        )
        entity_id = self._uuid(reporting_entity_id, "osr_reporting_entity_id_required")
        period_id = self._uuid(financial_period_id, "osr_financial_period_id_required")
        token = self._token(tenant, OSR_SCOPE, client_id)
        entity = self._json(
            self._transport.get_osr_reporting_entity(
                url=self._base(tenant) + "/" + quote(entity_id, safe=""), token=token
            ),
            {200},
            "osr_reporting_entity_get",
        )
        if (
            self._uuid(entity.get("id"), "osr_reporting_entity_contract_mismatch")
            != entity_id
            or entity.get("isTemplateEntity") is True
        ):
            raise ProductSetupAdapterError("osr_reporting_entity_not_ready")
        period_base = self._period_base(tenant, entity_id, period_id)
        categories = self._items(
            self._json(
                self._transport.get_osr_period_categories(
                    url=period_base + "/categories", token=token
                ),
                {200},
                "osr_period_categories_get",
            ),
            "osr_period_categories_get",
        )
        if not categories:
            raise ProductSetupAdapterError("osr_reporting_setup_categories_absent")
        currencies = self._json_list(
            self._transport.get_osr_period_currencies(
                url=period_base + "/currencies", token=token
            ),
            {200},
            "osr_period_currencies_get",
        )
        accounts = self._accounts(
            self._json_list(
                self._transport.get_osr_period_accounts(
                    url=period_base + "/bulk/accounts", token=token
                ),
                {200},
                "osr_period_accounts_get",
            )
        )
        return {
            "reporting_entity_id": entity_id,
            "financial_period_id": period_id,
            "period_ready": True,
            "root_category_count": len(categories),
            "currency_count": len(currencies),
            "existing_account_count": len(accounts),
            "capability_ids": [
                OSR_REPORTING_ENTITY_GET_CAPABILITY,
                OSR_PERIOD_CATEGORIES_GET_CAPABILITY,
                OSR_PERIOD_CURRENCIES_GET_CAPABILITY,
                OSR_PERIOD_ACCOUNTS_GET_CAPABILITY,
            ],
            "credentials_or_tokens_returned": False,
        }

    def ensure_accounts(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        reporting_entity_id: str,
        financial_period_id: str,
        accounts: Sequence[Mapping[str, Any]],
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(
            workspace_id,
            tenant_id,
            ProductFamily.STATUTORY_REPORTING,
            OSR_REPORTING_SETUP_CAPABILITIES,
        )
        entity_id = self._uuid(reporting_entity_id, "osr_reporting_entity_id_required")
        period_id = self._uuid(financial_period_id, "osr_financial_period_id_required")
        desired = self._desired_accounts(accounts)
        token = self._token(tenant, OSR_SCOPE, client_id)
        url = self._period_base(tenant, entity_id, period_id) + "/bulk/accounts"
        before = self._accounts(
            self._json_list(
                self._transport.get_osr_period_accounts(url=url, token=token),
                {200},
                "osr_period_accounts_get",
            )
        )
        by_code = {item["code"]: item for item in before}
        missing: list[Mapping[str, Any]] = []
        for item in desired:
            current = by_code.get(item["code"])
            if current is None:
                missing.append(item)
            elif (
                current["name"] != item["name"]
                or current["round_independently"] != item["round_independently"]
            ):
                raise ProductSetupAdapterError("osr_account_code_conflict")
        created: list[Mapping[str, Any]] = []
        if missing:
            created = self._accounts(
                self._json_list(
                    self._transport.create_osr_period_accounts(
                        url=url,
                        token=token,
                        body=[
                            {
                                "code": item["code"],
                                "name": item["name"],
                                "roundIndependently": item["round_independently"],
                            }
                            for item in missing
                        ],
                    ),
                    {201},
                    "osr_period_accounts_create",
                )
            )
            if {item["code"] for item in created} != {
                item["code"] for item in missing
            }:
                raise ProductSetupAdapterError("osr_account_create_contract_mismatch")
        after = self._accounts(
            self._json_list(
                self._transport.get_osr_period_accounts(url=url, token=token),
                {200},
                "osr_period_accounts_post_create_get",
            )
        )
        final_by_code = {item["code"]: item for item in after}
        verified: list[Mapping[str, Any]] = []
        for expected in desired:
            actual = final_by_code.get(expected["code"])
            if (
                actual is None
                or actual["name"] != expected["name"]
                or actual["round_independently"]
                != expected["round_independently"]
            ):
                raise ProductSetupAdapterError("osr_account_readback_mismatch")
            verified.append(actual)
        return {
            "reporting_entity_id": entity_id,
            "financial_period_id": period_id,
            "accounts": verified,
            "requested_count": len(desired),
            "created_count": len(created),
            "write_performed": bool(missing),
            "capability_id": OSR_PERIOD_ACCOUNTS_GET_CAPABILITY,
            "write_capability_id": (
                OSR_PERIOD_ACCOUNTS_CREATE_CAPABILITY if missing else None
            ),
            "credentials_or_tokens_returned": False,
        }

    def _accounts(
        self, items: Sequence[Mapping[str, Any]]
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in items:
            account_id = self._uuid(item.get("id"), "osr_account_id_required")
            code = str(item.get("code") or "").strip()
            name = str(item.get("name") or "").strip()
            rounding = item.get("roundIndependently")
            if (
                not code
                or len(code) > 256
                or not name
                or len(name) > 256
                or not isinstance(rounding, bool)
                or code in seen
            ):
                raise ProductSetupAdapterError("osr_account_contract_mismatch")
            seen.add(code)
            result.append(
                {
                    "id": account_id,
                    "code": code,
                    "name": name,
                    "round_independently": rounding,
                }
            )
        return result

    @staticmethod
    def _desired_accounts(
        accounts: Sequence[Mapping[str, Any]],
    ) -> list[dict[str, Any]]:
        if not isinstance(accounts, (list, tuple)) or not accounts:
            raise ProductSetupAdapterError("osr_accounts_required")
        result: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in accounts:
            if not isinstance(item, Mapping) or set(item) != {
                "code",
                "name",
                "round_independently",
            }:
                raise ProductSetupAdapterError("osr_account_request_invalid")
            code = str(item.get("code") or "").strip()
            name = str(item.get("name") or "").strip()
            rounding = item.get("round_independently")
            if (
                not code
                or len(code) > 256
                or not name
                or len(name) > 256
                or not isinstance(rounding, bool)
                or code in seen
            ):
                raise ProductSetupAdapterError("osr_account_request_invalid")
            seen.add(code)
            result.append(
                {
                    "code": code,
                    "name": name,
                    "round_independently": rounding,
                }
            )
        return result

    @staticmethod
    def _base(tenant: OneSourceTenant) -> str:
        return tenant.api_base_url.rstrip("/") + OSR_REPORTING_ENTITIES_PATH

    @classmethod
    def _period_base(
        cls, tenant: OneSourceTenant, entity_id: str, period_id: str
    ) -> str:
        return (
            cls._base(tenant)
            + "/"
            + quote(entity_id, safe="")
            + "/financial-periods/"
            + quote(period_id, safe="")
        )


class OneSourceOctDatasetCapability(_ProductSetupBase):
    """OCT entity re-read, governed dataset create and identifier readback."""

    REQUIRED_ENTITY_FIELDS = ("name", "shortName", "jurisdictionId", "legalEntityType")

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        token_provider: ScopedTokenProvider,
        policy: ProductSetupDeploymentPolicy | None = None,
        transport: ProductSetupHttpTransport | None = None,
        wait: Callable[[float], None] = time.sleep,
        verification_attempts: int = 10,
    ) -> None:
        super().__init__(
            config_for_workspace=config_for_workspace,
            token_provider=token_provider,
            policy=policy,
            transport=transport,
        )
        if verification_attempts < 1 or verification_attempts > 30:
            raise ValueError("OCT verification attempts must be between 1 and 30")
        self._wait = wait
        self._verification_attempts = verification_attempts

    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]:
        return self._readiness(
            workspace_id=workspace_id,
            tenant_id=tenant_id,
            product=ProductFamily.CORPORATE_TAX,
            capabilities=OCT_PRODUCT_SETUP_CAPABILITIES,
            capability_id=OCT_DATASET_CREATE_CAPABILITY,
        )

    def read_application_readiness(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        platform_entity_id: str,
        oct_entity_id: str,
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(
            workspace_id,
            tenant_id,
            ProductFamily.CORPORATE_TAX,
            OCT_PRODUCT_SETUP_CAPABILITIES,
        )
        entity_id = self._uuid(oct_entity_id, "oct_entity_id_required")
        response = self._transport.get_oct_entity(
            url=self._master_data(tenant)
            + "/entities/"
            + quote(entity_id, safe=""),
            token=self._token(tenant, OCT_SCOPE, client_id),
        )
        body = self._json(response, {200}, "oct_entity_readiness_get")
        actual_id = self._uuid(body.get("id"), "oct_entity_contract_mismatch")
        jurisdiction = body.get("jurisdiction")
        jurisdiction_id = (
            jurisdiction.get("id")
            if isinstance(jurisdiction, Mapping)
            else body.get("jurisdictionId")
        )
        required = {
            "name": body.get("name"),
            "shortName": body.get("shortName"),
            "jurisdictionId": jurisdiction_id,
            "legalEntityType": body.get("legalEntityType"),
        }
        missing = [key for key, value in required.items() if not str(value or "").strip()]
        return {
            "platform_entity_id": self._identifier(
                platform_entity_id, "platform_entity_id_required"
            ),
            "product_entity_id": actual_id,
            "application_ready": actual_id == entity_id and not missing,
            "missing_required_fields": missing,
            "capability_id": OCT_ENTITY_READINESS_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    def create_dataset(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        dataset_spec: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(
            workspace_id,
            tenant_id,
            ProductFamily.CORPORATE_TAX,
            OCT_PRODUCT_SETUP_CAPABILITIES,
        )
        token = self._token(tenant, OCT_SCOPE, client_id)
        self._verify_discovered_inputs(tenant, token, dataset_spec)
        period = dataset_spec["period"]
        body = {
            "name": dataset_spec["name"],
            "type": dataset_spec["type"],
            "year": dataset_spec["year"],
            "period": {
                "type": period["type"],
                "startDate": period["start_date"],
                "endDate": period["end_date"],
            },
            "purpose": dataset_spec["purpose"],
            "returnDetails": [
                {
                    "entityId": item["entity_id"],
                    "returnName": item["return_name"],
                    "templateId": item["template_id"],
                    "templateFamilyName": item["template_family_name"],
                }
                for item in dataset_spec["returns"]
            ],
        }
        response = self._transport.create_oct_dataset(
            url=tenant.api_base_url.rstrip("/") + OCT_DATASETS_PATH,
            token=token,
            body=body,
        )
        result = self._json(response, {201}, "oct_dataset_create")
        dataset_id = self._uuid(result.get("id"), "oct_dataset_id_required")
        errors = result.get("errors") or []
        if errors:
            raise ProductSetupAdapterError("oct_dataset_create_returned_errors")
        return {
            "dataset_id": dataset_id,
            "initial_status": str(result.get("status") or ""),
            "discovery_verified": True,
            "capability_id": OCT_DATASET_CREATE_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    def read_dataset(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        dataset_spec: Mapping[str, Any],
        create_result: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        tenant = self._authorized_tenant(
            workspace_id,
            tenant_id,
            ProductFamily.CORPORATE_TAX,
            OCT_PRODUCT_SETUP_CAPABILITIES,
        )
        dataset_id = self._uuid(create_result.get("dataset_id"), "oct_dataset_id_required")
        body: Mapping[str, Any] = {}
        for attempt in range(self._verification_attempts):
            response = self._transport.get_oct_dataset(
                url=tenant.api_base_url.rstrip("/")
                + OCT_DATASETS_PATH
                + "/"
                + quote(dataset_id, safe=""),
                token=self._token(tenant, OCT_SCOPE, client_id),
            )
            if response.status == 200:
                body = self._json(response, {200}, "oct_dataset_get")
                break
            if response.status != 404:
                self._json(response, {200}, "oct_dataset_get")
            if attempt + 1 < self._verification_attempts:
                self._wait(min(2.0**attempt, 8.0))
        if not body:
            raise ProductSetupAdapterError("oct_dataset_readback_unavailable")
        actual_id = self._uuid(body.get("id"), "oct_dataset_contract_mismatch")
        returns = []
        for item in body.get("returns") or []:
            if not isinstance(item, Mapping):
                raise ProductSetupAdapterError("oct_dataset_contract_mismatch")
            entity = item.get("entity")
            template = item.get("template")
            if not isinstance(entity, Mapping) or not isinstance(template, Mapping):
                raise ProductSetupAdapterError("oct_dataset_contract_mismatch")
            returns.append(
                {
                    "entity_id": self._uuid(
                        entity.get("id"), "oct_dataset_entity_contract_mismatch"
                    ),
                    "template_id": self._uuid(
                        template.get("id"), "oct_dataset_template_contract_mismatch"
                    ),
                    "template_family_name": str(template.get("family") or "").strip(),
                }
            )
        return {
            "dataset_id": actual_id,
            "name": str(body.get("name") or ""),
            "year": body.get("year"),
            "start_date": str(body.get("startDate") or "")[:10],
            "end_date": str(body.get("endDate") or "")[:10],
            "purpose": str(body.get("purpose") or ""),
            "returns": returns,
            "capability_id": OCT_DATASET_GET_CAPABILITY,
            "credentials_or_tokens_returned": False,
        }

    def _verify_discovered_inputs(
        self,
        tenant: OneSourceTenant,
        token: str,
        dataset_spec: Mapping[str, Any],
    ) -> None:
        purposes = self._items(
            self._json(
                self._transport.list_oct_dataset_purposes(
                    url=self._master_data(tenant) + "/dataset-purposes", token=token
                ),
                {200},
                "oct_dataset_purposes_get",
            ),
            "oct_dataset_purposes_get",
        )
        requested_purpose = str(dataset_spec["purpose"])
        purpose_matches = [
            item
            for item in purposes
            if str(item.get("name") or "") == requested_purpose
            and str(item.get("isActive") or "").lower() in {"true", "1", "yes"}
        ]
        if len(purpose_matches) != 1:
            raise ProductSetupAdapterError("oct_dataset_purpose_not_uniquely_verified")
        families = self._items(
            self._json(
                self._transport.list_oct_template_families(
                    url=self._master_data(tenant) + "/template-families", token=token
                ),
                {200},
                "oct_template_families_get",
            ),
            "oct_template_families_get",
        )
        by_name: dict[str, list[Mapping[str, Any]]] = {}
        for family in families:
            by_name.setdefault(str(family.get("name") or ""), []).append(family)
        templates_by_family: dict[str, set[str]] = {}
        for requested in dataset_spec["returns"]:
            family_name = str(requested["template_family_name"])
            family_matches = by_name.get(family_name, [])
            if len(family_matches) != 1:
                raise ProductSetupAdapterError("oct_template_family_not_uniquely_verified")
            if family_name not in templates_by_family:
                family_id = family_matches[0].get("id")
                if not isinstance(family_id, int) or isinstance(family_id, bool):
                    raise ProductSetupAdapterError("oct_template_family_contract_mismatch")
                templates = self._items(
                    self._json(
                        self._transport.list_oct_templates(
                            url=self._master_data(tenant)
                            + "/template-families/"
                            + str(family_id)
                            + "/templates",
                            token=token,
                        ),
                        {200},
                        "oct_templates_get",
                    ),
                    "oct_templates_get",
                )
                templates_by_family[family_name] = {
                    self._uuid(item.get("id"), "oct_template_contract_mismatch")
                    for item in templates
                    if item.get("year") == dataset_spec["year"]
                }
            if requested["template_id"] not in templates_by_family[family_name]:
                raise ProductSetupAdapterError("oct_template_not_verified_for_year")

    @staticmethod
    def _master_data(tenant: OneSourceTenant) -> str:
        return tenant.api_base_url.rstrip("/") + OCT_MASTER_DATA_PATH
