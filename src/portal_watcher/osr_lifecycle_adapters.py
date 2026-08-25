"""Canonical OSR recurring-lifecycle diagnostics and trial-balance import."""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .configuration import AppConfig, OneSourceTenant, ProductFamily
from .firm_onesource_adapters import OAUTH_CLIENT_SCOPE_PREFIX, ScopedTokenProvider
from .product_setup_adapters import OSR_SCOPE


OSR_REPORTING_ENTITIES_PATH = "/statutory-reporting/v1/reporting-entities"

OSR_LIFECYCLE_DIAGNOSTIC_CAPABILITY = "osr.lifecycle.diagnose"
OSR_ENTITY_GET_CAPABILITY = "osr.reporting_entities.get"
OSR_ACCOUNTS_LIST_CAPABILITY = "osr.period.accounts.list"
OSR_CATEGORIES_LIST_CAPABILITY = "osr.period.categories.list"
OSR_ASSIGNMENTS_LIST_CAPABILITY = "osr.period.assignments.list"
OSR_CURRENCIES_LIST_CAPABILITY = "osr.period.currencies.list"
OSR_CURRENCY_LINKS_LIST_CAPABILITY = "osr.period.currency_links.list"
OSR_ENTITY_STRUCTURE_LIST_CAPABILITY = "osr.period.entity_structure.list"
OSR_REGIONAL_SETTINGS_GET_CAPABILITY = "osr.period.regional_settings.get"
OSR_CONTROL_PATHS_LIST_CAPABILITY = "osr.period.control_paths.list"
OSR_JOURNAL_CLASSIFICATIONS_LIST_CAPABILITY = (
    "osr.period.journal_classifications.list"
)
OSR_JOURNALS_LIST_CAPABILITY = "osr.period.journals.list"
OSR_JOURNALS_CREATE_CAPABILITY = "osr.period.journals.create"
OSR_REPORT_ATTRIBUTES_LIST_CAPABILITY = "osr.period.report_attributes.list"
OSR_COMPARATIVE_PERIODS_LIST_CAPABILITY = "osr.period.comparative_periods.list"
OSR_REPORT_STATUS_GET_CAPABILITY = "osr.reports.status.get"
OSR_REPORT_DOCUMENT_GET_CAPABILITY = "osr.reports.document.get"

OSR_TRIAL_BALANCE_READ_CAPABILITIES = frozenset(
    {
        OSR_ENTITY_GET_CAPABILITY,
        OSR_ACCOUNTS_LIST_CAPABILITY,
        OSR_CATEGORIES_LIST_CAPABILITY,
        OSR_CURRENCIES_LIST_CAPABILITY,
        OSR_CURRENCY_LINKS_LIST_CAPABILITY,
        OSR_ENTITY_STRUCTURE_LIST_CAPABILITY,
        OSR_REGIONAL_SETTINGS_GET_CAPABILITY,
        OSR_CONTROL_PATHS_LIST_CAPABILITY,
        OSR_JOURNAL_CLASSIFICATIONS_LIST_CAPABILITY,
        OSR_JOURNALS_LIST_CAPABILITY,
        OSR_REPORT_ATTRIBUTES_LIST_CAPABILITY,
    }
)
OSR_LIFECYCLE_READ_CAPABILITIES = frozenset(
    {
        *OSR_TRIAL_BALANCE_READ_CAPABILITIES,
        OSR_ASSIGNMENTS_LIST_CAPABILITY,
        OSR_COMPARATIVE_PERIODS_LIST_CAPABILITY,
        OSR_REPORT_STATUS_GET_CAPABILITY,
    }
)
OSR_TRIAL_BALANCE_CAPABILITIES = frozenset(
    {*OSR_TRIAL_BALANCE_READ_CAPABILITIES, OSR_JOURNALS_CREATE_CAPABILITY}
)

MAX_RESPONSE_BYTES = 4_194_304
REQUEST_TIMEOUT_SECONDS = 30.0
_UUID = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-5][0-9a-fA-F]{3}-"
    r"[89aAbB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}"
)
_TEXT = re.compile(r"[^\x00-\x1f\x7f]{1,256}")
_ALLOWED_HOSTS = frozenset(
    {
        "api.onesourcetax.com",
        "api-emea.onesourcetax.com",
        "api-apac.onesourcetax.com",
        "api-uat.onesourcetax.com",
    }
)


class OsrLifecycleAdapterError(RuntimeError):
    """Secret-safe failure at the fixed OSR lifecycle adapter boundary."""


@dataclass(frozen=True)
class OsrLifecycleDeploymentPolicy:
    """Exact demo/test allowlist; recurring OSR writes are disabled by default."""

    writes_enabled: bool = False
    designation: str | None = None
    workspace_id: str | None = None
    tenant_id: str | None = None
    capability_ids: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not self.writes_enabled:
            if any(
                (
                    self.designation,
                    self.workspace_id,
                    self.tenant_id,
                    self.capability_ids,
                )
            ):
                raise ValueError("disabled OSR lifecycle policy cannot retain an allowlist")
            return
        if self.designation not in {"demo", "test"}:
            raise ValueError("OSR lifecycle writes require a demo or test designation")
        if not self.workspace_id or not self.tenant_id:
            raise ValueError("OSR lifecycle writes require one exact workspace and tenant")
        if self.capability_ids != OSR_TRIAL_BALANCE_CAPABILITIES:
            raise ValueError("OSR lifecycle capability allowlist must be exact")

    def blocker(self, *, workspace_id: str, tenant_id: str) -> str | None:
        if not self.writes_enabled:
            return "osr_lifecycle_writes_globally_disabled"
        if workspace_id != self.workspace_id:
            return "workspace_not_allowlisted_for_osr_lifecycle"
        if tenant_id != self.tenant_id:
            return "tenant_not_allowlisted_for_osr_lifecycle"
        return None


@dataclass(frozen=True)
class OsrLifecycleHttpResponse:
    status: int
    content_type: str
    body: Any


class OsrLifecycleHttpTransport(Protocol):
    def get_reporting_entity(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...

    def list_accounts(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...

    def list_categories(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...

    def list_assignments(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...

    def list_currencies(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...

    def list_currency_links(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...

    def list_entity_structure(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...

    def get_regional_settings(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...

    def list_control_paths(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...

    def list_journal_classifications(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...

    def list_journals(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...

    def create_journal(
        self, *, url: str, token: str, body: Mapping[str, Any]
    ) -> OsrLifecycleHttpResponse: ...

    def list_report_attributes(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...

    def get_comparative_periods(
        self,
        *,
        url: str,
        token: str,
        reporting_entity_id: str,
        financial_period_id: str,
    ) -> OsrLifecycleHttpResponse: ...

    def get_report_status(self, *, url: str, token: str) -> OsrLifecycleHttpResponse: ...


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


class UrllibOsrLifecycleHttpTransport:
    """Production transport restricted to fixed canonical OSR routes."""

    _PERIOD_CHILDREN = frozenset(
        {
            "bulk/accounts",
            "categories",
            "currencies",
            "currency-links",
            "bulk/entities",
            "regional-settings",
            "bulk/data",
            "journal-classifications",
            "journals",
            "report-attributes",
        }
    )

    def __init__(self) -> None:
        self._opener = build_opener(_RejectRedirects())

    def get_reporting_entity(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        parsed = self._base(url)
        suffix = parsed.path.removeprefix(OSR_REPORTING_ENTITIES_PATH + "/")
        if "/" in suffix or not _UUID.fullmatch(suffix):
            raise OsrLifecycleAdapterError("unsupported_osr_reporting_entity_url")
        return self._request("GET", url, token)

    def list_accounts(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        self._period_child(url, "bulk/accounts")
        return self._request("GET", url, token)

    def list_categories(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        self._period_child(url, "categories")
        return self._request("GET", url, token)

    def list_assignments(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        self._category_assignments(url)
        return self._request("GET", url, token)

    def list_currencies(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        self._period_child(url, "currencies")
        return self._request("GET", url, token)

    def list_currency_links(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        self._period_child(url, "currency-links")
        return self._request("GET", url, token)

    def list_entity_structure(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        self._period_child(url, "bulk/entities")
        return self._request("GET", url, token)

    def get_regional_settings(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        self._period_child(url, "regional-settings")
        return self._request("GET", url, token)

    def list_control_paths(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        self._period_child(url, "bulk/data")
        return self._request("GET", url, token)

    def list_journal_classifications(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        self._period_child(url, "journal-classifications")
        return self._request("GET", url, token)

    def list_journals(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        self._period_child(url, "journals")
        return self._request("GET", url, token)

    def create_journal(
        self, *, url: str, token: str, body: Mapping[str, Any]
    ) -> OsrLifecycleHttpResponse:
        self._period_child(url, "journals")
        return self._request("POST", url, token, body=body)

    def list_report_attributes(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        self._period_child(url, "report-attributes")
        return self._request("GET", url, token)

    def get_comparative_periods(
        self,
        *,
        url: str,
        token: str,
        reporting_entity_id: str,
        financial_period_id: str,
    ) -> OsrLifecycleHttpResponse:
        parsed = self._base(url)
        if parsed.path != OSR_REPORTING_ENTITIES_PATH + "/bulk/operations":
            raise OsrLifecycleAdapterError("unsupported_osr_operations_url")
        entity_id = OneSourceOsrLifecycleCapability._uuid(
            reporting_entity_id, "osr_reporting_entity_id_required"
        )
        period_id = OneSourceOsrLifecycleCapability._uuid(
            financial_period_id, "osr_financial_period_id_required"
        )
        return self._request(
            "POST",
            url,
            token,
            body={
                "command": "osr-get-comparative-periods",
                "parameters": {
                    "list": [
                        {
                            "reportingEntityId": entity_id,
                            "financialPeriodId": period_id,
                        }
                    ]
                },
            },
        )

    def get_report_status(self, *, url: str, token: str) -> OsrLifecycleHttpResponse:
        parsed = self._base(url)
        suffix = parsed.path.removeprefix(OSR_REPORTING_ENTITIES_PATH + "/")
        parts = suffix.split("/")
        if (
            len(parts) != 4
            or parts[1] != "reports"
            or parts[3] != "status"
            or not _UUID.fullmatch(parts[0])
            or not _UUID.fullmatch(parts[2])
        ):
            raise OsrLifecycleAdapterError("unsupported_osr_report_status_url")
        return self._request("GET", url, token)

    @staticmethod
    def _base(url: str):
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in _ALLOWED_HOSTS
            or parsed.query
            or parsed.fragment
            or not parsed.path.startswith(OSR_REPORTING_ENTITIES_PATH + "/")
        ):
            raise OsrLifecycleAdapterError("unsupported_osr_lifecycle_url")
        return parsed

    def _period_child(self, url: str, child: str) -> None:
        if child not in self._PERIOD_CHILDREN:
            raise OsrLifecycleAdapterError("unsupported_osr_period_child")
        parsed = self._base(url)
        suffix = parsed.path.removeprefix(OSR_REPORTING_ENTITIES_PATH + "/")
        parts = suffix.split("/")
        if len(parts) < 3:
            raise OsrLifecycleAdapterError("unsupported_osr_period_url")
        expected = [parts[0], "financial-periods", parts[2], *child.split("/")]
        if (
            len(parts) != len(expected)
            or parts != expected
            or not _UUID.fullmatch(parts[0])
            or not _UUID.fullmatch(parts[2])
        ):
            raise OsrLifecycleAdapterError("unsupported_osr_period_url")

    def _category_assignments(self, url: str) -> None:
        parsed = self._base(url)
        suffix = parsed.path.removeprefix(OSR_REPORTING_ENTITIES_PATH + "/")
        parts = suffix.split("/")
        if (
            len(parts) != 6
            or parts[1] != "financial-periods"
            or parts[3] != "categories"
            or parts[5] != "assignments"
            or not _UUID.fullmatch(parts[0])
            or not _UUID.fullmatch(parts[2])
            or not _UUID.fullmatch(parts[4])
        ):
            raise OsrLifecycleAdapterError("unsupported_osr_assignments_url")

    def _request(
        self,
        method: str,
        url: str,
        token: str,
        *,
        body: Mapping[str, Any] | None = None,
    ) -> OsrLifecycleHttpResponse:
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, allow_nan=False, separators=(",", ":")).encode()
        request = Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                return self._response(response.status, response.headers, response.read)
        except HTTPError as error:
            return self._response(error.code, error.headers, error.read)
        except (OSError, URLError) as error:
            raise OsrLifecycleAdapterError("osr_lifecycle_transport_failed") from error

    @staticmethod
    def _response(status: int, headers: Any, reader: Callable[[int], bytes]) -> OsrLifecycleHttpResponse:
        raw = reader(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise OsrLifecycleAdapterError("osr_lifecycle_response_too_large")
        content_type = str(headers.get("Content-Type") or "")
        body: Any = raw
        if "json" in content_type.lower() and raw:
            try:
                body = json.loads(raw)
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise OsrLifecycleAdapterError("osr_lifecycle_invalid_json") from error
        return OsrLifecycleHttpResponse(status, content_type, body)


class OneSourceOsrLifecycleCapability:
    """Read lifecycle state and idempotently import one approved journal."""

    def __init__(
        self,
        *,
        config_for_workspace: Callable[[str], AppConfig],
        token_provider: ScopedTokenProvider,
        policy: OsrLifecycleDeploymentPolicy | None = None,
        transport: OsrLifecycleHttpTransport | None = None,
    ) -> None:
        self._config_for_workspace = config_for_workspace
        self._token_provider = token_provider
        self._policy = policy or OsrLifecycleDeploymentPolicy()
        self._transport = transport or UrllibOsrLifecycleHttpTransport()

    def readiness(self, *, workspace_id: str, tenant_id: str) -> Mapping[str, Any]:
        blocker: str | None = None
        try:
            tenant = self._tenant(workspace_id, tenant_id)
            blocker = self._policy.blocker(
                workspace_id=workspace_id, tenant_id=tenant_id
            )
            if blocker is None and self._token_provider.configured(tenant=tenant) is not True:
                blocker = "osr_lifecycle_oauth_not_configured"
        except Exception:
            blocker = "osr_lifecycle_configuration_unavailable"
        return {
            "ready": blocker is None,
            "blocker": blocker,
            "capability_id": OSR_JOURNALS_CREATE_CAPABILITY,
            "capability_ids": sorted(OSR_TRIAL_BALANCE_CAPABILITIES),
            "global_default": "disabled",
        }

    def diagnose_period(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        reporting_entity_id: str,
        financial_period_id: str,
    ) -> Mapping[str, Any]:
        """Read recurring-lifecycle surfaces without returning financial values."""

        tenant = self._tenant(workspace_id, tenant_id)
        entity_id = self._uuid(reporting_entity_id, "osr_reporting_entity_id_required")
        period_id = self._uuid(financial_period_id, "osr_financial_period_id_required")
        token = self._token(tenant, client_id)
        base = self._base(tenant)
        period = self._period(base, entity_id, period_id)
        entity = self._json_object(
            self._transport.get_reporting_entity(
                url=base + "/" + quote(entity_id, safe=""), token=token
            ),
            {200},
            "osr_reporting_entity_get",
        )
        if (
            self._uuid(entity.get("id"), "osr_reporting_entity_contract_mismatch")
            != entity_id
            or entity.get("isTemplateEntity") is not False
        ):
            raise OsrLifecycleAdapterError("osr_non_template_reporting_entity_required")

        categories_body = self._json_object(
            self._transport.list_categories(url=period + "/categories", token=token),
            {200},
            "osr_categories_list",
        )
        categories = self._items(categories_body, "osr_categories_list")
        if len(categories) > 500:
            raise OsrLifecycleAdapterError("osr_category_diagnostic_limit_exceeded")
        assignment_groups = 0
        assigned_accounts = 0
        for category in categories:
            category_id = self._uuid(
                category.get("id"), "osr_category_id_contract_mismatch"
            )
            assignments_body = self._json_object(
                self._transport.list_assignments(
                    url=(
                        period
                        + "/categories/"
                        + quote(category_id, safe="")
                        + "/assignments"
                    ),
                    token=token,
                ),
                {200},
                "osr_assignments_list",
            )
            assignments = self._assignment_items(assignments_body)
            assignment_groups += len(assignments)
            for assignment in assignments:
                assigned = assignment.get("accounts")
                if assigned is None:
                    continue
                if not isinstance(assigned, list) or any(
                    not isinstance(item, Mapping) for item in assigned
                ):
                    raise OsrLifecycleAdapterError(
                        "osr_assignments_list_contract_mismatch"
                    )
                assigned_accounts += len(assigned)
        accounts = self._json_list(
            self._transport.list_accounts(url=period + "/bulk/accounts", token=token),
            {200},
            "osr_accounts_list",
        )
        currencies = self._json_list(
            self._transport.list_currencies(url=period + "/currencies", token=token),
            {200},
            "osr_currencies_list",
        )
        currency_links = self._json_list(
            self._transport.list_currency_links(
                url=period + "/currency-links", token=token
            ),
            {200},
            "osr_currency_links_list",
        )
        entity_structure = self._json_list(
            self._transport.list_entity_structure(
                url=period + "/bulk/entities", token=token
            ),
            {200},
            "osr_entity_structure_list",
        )
        regional_settings = self._json_object(
            self._transport.get_regional_settings(
                url=period + "/regional-settings", token=token
            ),
            {200},
            "osr_regional_settings_get",
        )
        control_paths = self._json_list(
            self._transport.list_control_paths(url=period + "/bulk/data", token=token),
            {200},
            "osr_control_paths_list",
        )
        classifications = self._json_list(
            self._transport.list_journal_classifications(
                url=period + "/journal-classifications", token=token
            ),
            {200},
            "osr_journal_classifications_list",
        )
        journals = self._json_list(
            self._transport.list_journals(url=period + "/journals", token=token),
            {200},
            "osr_journals_list",
        )
        report_attributes = self._json_list(
            self._transport.list_report_attributes(
                url=period + "/report-attributes", token=token
            ),
            {200},
            "osr_report_attributes_list",
        )
        comparative_periods = self._comparative_periods(
            self._json_object(
                self._transport.get_comparative_periods(
                    url=base + "/bulk/operations",
                    token=token,
                    reporting_entity_id=entity_id,
                    financial_period_id=period_id,
                ),
                {200},
                "osr_comparative_periods_list",
            ),
            reporting_entity_id=entity_id,
            financial_period_id=period_id,
        )
        if not categories or not entity_structure:
            raise OsrLifecycleAdapterError("osr_period_foundation_readback_incomplete")
        if not isinstance(regional_settings, Mapping):
            raise OsrLifecycleAdapterError("osr_regional_settings_contract_mismatch")
        return {
            "capability_id": OSR_LIFECYCLE_DIAGNOSTIC_CAPABILITY,
            "source_capability_ids": sorted(OSR_LIFECYCLE_READ_CAPABILITIES),
            "reporting_entity_id": entity_id,
            "financial_period_id": period_id,
            "latest_financial_period_status": entity.get("latestFinancialPeriodStatus"),
            "latest_financial_period_end_date": entity.get("latestFinancialPeriodEndDate"),
            "counts": {
                "root_categories": len(categories),
                "assignment_groups": assignment_groups,
                "assigned_accounts": assigned_accounts,
                "currencies": len(currencies),
                "accounts": len(accounts),
                "currency_links": len(currency_links),
                "entity_structure_nodes": len(entity_structure),
                "control_paths": len(control_paths),
                "journal_classifications": len(classifications),
                "journals": len(journals),
                "report_attributes": len(report_attributes),
                "comparative_periods": len(comparative_periods),
            },
            "regional_settings_present": bool(regional_settings),
            "period_foundation_ready": True,
            "validation_diagnostic": {
                "posture": "structural_readiness_only",
                "foundation_present": True,
                "report_catalogue_present": bool(report_attributes),
                "canonical_validation_operation_available": False,
                "validation_report_download_available": False,
            },
            "roll_forward_diagnostic": {
                "posture": "read_only_comparative_periods",
                "comparative_period_count": len(comparative_periods),
                "create_edit_delete_authorized": False,
            },
            "blocked_seams": [
                "osr_validation_operation_absent",
                "osr_validation_report_download_operation_absent",
                "osr_roll_forward_write_not_governed",
                "osr_report_generation_not_retry_safe",
            ],
            "read_only": True,
            "financial_values_returned": False,
            "credentials_or_tokens_returned": False,
        }

    def diagnose_report_request(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        reporting_entity_id: str,
        report_request_id: str,
    ) -> Mapping[str, Any]:
        """Inspect one known report request without generating or downloading it."""

        tenant = self._tenant(workspace_id, tenant_id)
        entity_id = self._uuid(reporting_entity_id, "osr_reporting_entity_id_required")
        request_id = self._uuid(report_request_id, "osr_report_request_id_required")
        token = self._token(tenant, client_id)
        base = self._base(tenant)
        entity = self._json_object(
            self._transport.get_reporting_entity(
                url=base + "/" + quote(entity_id, safe=""), token=token
            ),
            {200},
            "osr_reporting_entity_get",
        )
        if entity.get("id") != entity_id or entity.get("isTemplateEntity") is not False:
            raise OsrLifecycleAdapterError("osr_non_template_reporting_entity_required")
        status = self._json_object(
            self._transport.get_report_status(
                url=(
                    base
                    + "/"
                    + quote(entity_id, safe="")
                    + "/reports/"
                    + quote(request_id, safe="")
                    + "/status"
                ),
                token=token,
            ),
            {200},
            "osr_report_status_get",
        )
        observed_entity = self._uuid(
            status.get("reportingEntityId"), "osr_report_status_contract_mismatch"
        )
        observed_status = status.get("status")
        report_type = status.get("reportType")
        if (
            observed_entity != entity_id
            or observed_status not in {"PENDING", "IN_PROGRESS", "SUCCESS", "FAILED"}
            or report_type not in {"pdf", "ixbrl", "xbrl", "xml"}
        ):
            raise OsrLifecycleAdapterError("osr_report_status_contract_mismatch")
        return {
            "capability_id": OSR_REPORT_STATUS_GET_CAPABILITY,
            "reporting_entity_id": entity_id,
            "report_request_id": request_id,
            "status": observed_status,
            "report_type": report_type,
            "document_ready": observed_status == "SUCCESS",
            "document_capability_id": (
                OSR_REPORT_DOCUMENT_GET_CAPABILITY
                if observed_status == "SUCCESS"
                else None
            ),
            "report_generation_authorized": False,
            "document_download_performed": False,
            "read_only": True,
            "financial_values_returned": False,
            "credentials_or_tokens_returned": False,
        }

    def ensure_trial_balance_journal(
        self,
        *,
        workspace_id: str,
        tenant_id: str,
        client_id: str,
        reporting_entity_id: str,
        financial_period_id: str,
        journal: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        """Create one missing exact-reference journal and prove it by collection readback."""

        tenant = self._authorized_tenant(workspace_id, tenant_id)
        entity_id = self._uuid(reporting_entity_id, "osr_reporting_entity_id_required")
        period_id = self._uuid(financial_period_id, "osr_financial_period_id_required")
        spec = self._journal_spec(journal)
        token = self._token(tenant, client_id)
        base = self._base(tenant)
        entity = self._json_object(
            self._transport.get_reporting_entity(
                url=base + "/" + quote(entity_id, safe=""), token=token
            ),
            {200},
            "osr_reporting_entity_get",
        )
        if entity.get("id") != entity_id or entity.get("isTemplateEntity") is not False:
            raise OsrLifecycleAdapterError("osr_non_template_reporting_entity_required")
        period = self._period(base, entity_id, period_id)
        structure = self._json_list(
            self._transport.list_entity_structure(
                url=period + "/bulk/entities", token=token
            ),
            {200},
            "osr_entity_structure_list",
        )
        if not any(
            item.get("id") == spec["entity"]["id"]
            and item.get("code") == spec["entity"]["code"]
            for item in structure
        ):
            raise OsrLifecycleAdapterError("osr_journal_entity_structure_not_found")
        accounts = self._json_list(
            self._transport.list_accounts(url=period + "/bulk/accounts", token=token),
            {200},
            "osr_accounts_list",
        )
        account_codes = {item.get("code") for item in accounts}
        if any(item["code"] not in account_codes for item in spec["entries"]):
            raise OsrLifecycleAdapterError("osr_journal_account_code_not_found")
        classifications = self._json_list(
            self._transport.list_journal_classifications(
                url=period + "/journal-classifications", token=token
            ),
            {200},
            "osr_journal_classifications_list",
        )
        if sum(item.get("name") == spec["classification"] for item in classifications) != 1:
            raise OsrLifecycleAdapterError("osr_journal_classification_not_unique")

        url = period + "/journals"
        before = self._json_list(
            self._transport.list_journals(url=url, token=token),
            {200},
            "osr_journals_list",
        )
        matches = [item for item in before if item.get("referenceId") == spec["referenceId"]]
        if len(matches) > 1:
            raise OsrLifecycleAdapterError("osr_journal_reference_ambiguous")
        if matches:
            verified = self._verify_journal(spec, matches[0])
            return self._journal_result(entity_id, period_id, verified, False)

        created = self._json_object(
            self._transport.create_journal(url=url, token=token, body=spec),
            {201},
            "osr_journal_create",
        )
        created_id = self._uuid(created.get("id"), "osr_journal_create_contract_mismatch")
        self._verify_journal(spec, created, expected_id=created_id)
        after = self._json_list(
            self._transport.list_journals(url=url, token=token),
            {200},
            "osr_journals_post_create_list",
        )
        matches = [item for item in after if item.get("referenceId") == spec["referenceId"]]
        if len(matches) != 1:
            raise OsrLifecycleAdapterError("osr_journal_readback_not_unique")
        verified = self._verify_journal(spec, matches[0], expected_id=created_id)
        return self._journal_result(entity_id, period_id, verified, True)

    def _authorized_tenant(self, workspace_id: str, tenant_id: str) -> OneSourceTenant:
        tenant = self._tenant(workspace_id, tenant_id)
        blocker = self._policy.blocker(workspace_id=workspace_id, tenant_id=tenant_id)
        if blocker:
            raise OsrLifecycleAdapterError(blocker)
        return tenant

    def _tenant(self, workspace_id: str, tenant_id: str) -> OneSourceTenant:
        config = self._config_for_workspace(workspace_id)
        route = config.product_routes.get(ProductFamily.STATUTORY_REPORTING)
        tenant = config.tenants.get(tenant_id)
        if route is None or route.tenant_id != tenant_id or tenant is None:
            raise OsrLifecycleAdapterError("osr_explicit_workspace_route_required")
        return tenant

    def _token(self, tenant: OneSourceTenant, client_id: str) -> str:
        client = self._text(client_id, "osr_client_id_required")
        token = self._token_provider.access_token(
            tenant=tenant, scopes=(OSR_SCOPE, OAUTH_CLIENT_SCOPE_PREFIX + client)
        )
        if not isinstance(token, str) or not token:
            raise OsrLifecycleAdapterError("osr_lifecycle_access_token_unavailable")
        return token

    @staticmethod
    def _base(tenant: OneSourceTenant) -> str:
        return tenant.api_base_url.rstrip("/") + OSR_REPORTING_ENTITIES_PATH

    @staticmethod
    def _period(base: str, entity_id: str, period_id: str) -> str:
        return (
            base
            + "/"
            + quote(entity_id, safe="")
            + "/financial-periods/"
            + quote(period_id, safe="")
        )

    @staticmethod
    def _uuid(value: Any, error: str) -> str:
        text = str(value or "").strip()
        if not _UUID.fullmatch(text):
            raise OsrLifecycleAdapterError(error)
        return text

    @staticmethod
    def _text(value: Any, error: str, *, maximum: int = 256) -> str:
        text = str(value or "").strip()
        if not text or len(text) > maximum or not _TEXT.fullmatch(text):
            raise OsrLifecycleAdapterError(error)
        return text

    @classmethod
    def _journal_spec(cls, value: Mapping[str, Any]) -> dict[str, Any]:
        allowed = {
            "classification",
            "entity",
            "entries",
            "referenceId",
            "shortDescription",
            "endingDate",
        }
        if not isinstance(value, Mapping) or set(value) != allowed:
            raise OsrLifecycleAdapterError("invalid_osr_journal_specification")
        raw_entity = value.get("entity")
        if not isinstance(raw_entity, Mapping) or set(raw_entity) != {"id", "code"}:
            raise OsrLifecycleAdapterError("invalid_osr_journal_entity")
        raw_entries = value.get("entries")
        if not isinstance(raw_entries, list) or not raw_entries or len(raw_entries) > 50_000:
            raise OsrLifecycleAdapterError("invalid_osr_journal_entries")
        entries: list[dict[str, Any]] = []
        codes: set[str] = set()
        for item in raw_entries:
            if not isinstance(item, Mapping) or set(item) != {"code", "amount"}:
                raise OsrLifecycleAdapterError("invalid_osr_journal_entry")
            code = cls._text(item.get("code"), "invalid_osr_journal_account_code", maximum=100)
            amount = item.get("amount")
            if isinstance(amount, bool) or not isinstance(amount, (int, float)):
                raise OsrLifecycleAdapterError("invalid_osr_journal_amount")
            numeric = float(amount)
            if not math.isfinite(numeric) or not -1_000_000_000_000 <= numeric <= 1_000_000_000_000:
                raise OsrLifecycleAdapterError("invalid_osr_journal_amount")
            if code in codes:
                raise OsrLifecycleAdapterError("duplicate_osr_journal_account_code")
            codes.add(code)
            entries.append({"code": code, "amount": amount})
        ending = cls._text(value.get("endingDate"), "invalid_osr_journal_ending_date")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?", ending):
            raise OsrLifecycleAdapterError("invalid_osr_journal_ending_date")
        return {
            "classification": cls._text(
                value.get("classification"), "invalid_osr_journal_classification"
            ),
            "entity": {
                "id": cls._uuid(raw_entity.get("id"), "invalid_osr_journal_entity_id"),
                "code": cls._text(
                    raw_entity.get("code"), "invalid_osr_journal_entity_code", maximum=100
                ),
            },
            "entries": entries,
            "referenceId": cls._text(
                value.get("referenceId"), "invalid_osr_journal_reference"
            ),
            "shortDescription": cls._text(
                value.get("shortDescription"), "invalid_osr_journal_description"
            ),
            "endingDate": ending,
        }

    @classmethod
    def _verify_journal(
        cls,
        expected: Mapping[str, Any],
        actual: Mapping[str, Any],
        *,
        expected_id: str | None = None,
    ) -> Mapping[str, Any]:
        journal_id = cls._uuid(actual.get("id"), "osr_journal_readback_contract_mismatch")
        if expected_id is not None and journal_id != expected_id:
            raise OsrLifecycleAdapterError("osr_journal_readback_identity_mismatch")
        actual_entity = actual.get("entity")
        actual_entries = actual.get("entries")
        if not isinstance(actual_entity, Mapping) or not isinstance(actual_entries, list):
            raise OsrLifecycleAdapterError("osr_journal_readback_contract_mismatch")
        expected_entries = {
            item["code"]: float(item["amount"]) for item in expected["entries"]
        }
        observed_entries: dict[str, float] = {}
        for item in actual_entries:
            if not isinstance(item, Mapping) or isinstance(item.get("amount"), bool):
                raise OsrLifecycleAdapterError("osr_journal_readback_contract_mismatch")
            try:
                amount = float(item.get("amount"))
            except (TypeError, ValueError) as error:
                raise OsrLifecycleAdapterError(
                    "osr_journal_readback_contract_mismatch"
                ) from error
            code = str(item.get("code") or "")
            if code in observed_entries:
                raise OsrLifecycleAdapterError("osr_journal_readback_entry_ambiguous")
            observed_entries[code] = amount
        if (
            actual.get("classification") != expected["classification"]
            or actual_entity.get("id") != expected["entity"]["id"]
            or actual_entity.get("code") != expected["entity"]["code"]
            or actual.get("referenceId") != expected["referenceId"]
            or actual.get("shortDescription") != expected["shortDescription"]
            or actual.get("endingDate") != expected["endingDate"]
            or actual.get("source") != "Integration"
            or observed_entries != expected_entries
        ):
            raise OsrLifecycleAdapterError("osr_journal_readback_mismatch")
        return actual

    @staticmethod
    def _journal_result(
        entity_id: str,
        period_id: str,
        journal: Mapping[str, Any],
        write_performed: bool,
    ) -> Mapping[str, Any]:
        return {
            "reporting_entity_id": entity_id,
            "financial_period_id": period_id,
            "journal_id": journal.get("id"),
            "reference_id": journal.get("referenceId"),
            "entry_count": len(journal.get("entries") or []),
            "source": "Integration",
            "write_performed": write_performed,
            "idempotency_key": "referenceId",
            "capability_id": OSR_JOURNALS_LIST_CAPABILITY,
            "write_capability_id": (
                OSR_JOURNALS_CREATE_CAPABILITY if write_performed else None
            ),
            "financial_values_returned": False,
            "credentials_or_tokens_returned": False,
        }

    @staticmethod
    def _json_object(
        response: OsrLifecycleHttpResponse, statuses: set[int], operation: str
    ) -> Mapping[str, Any]:
        if response.status not in statuses:
            raise OsrLifecycleAdapterError(f"{operation}_http_{response.status}")
        if "json" not in response.content_type.lower() or not isinstance(response.body, Mapping):
            raise OsrLifecycleAdapterError(f"{operation}_contract_mismatch")
        return response.body

    @staticmethod
    def _json_list(
        response: OsrLifecycleHttpResponse, statuses: set[int], operation: str
    ) -> list[Mapping[str, Any]]:
        if response.status not in statuses:
            raise OsrLifecycleAdapterError(f"{operation}_http_{response.status}")
        if (
            "json" not in response.content_type.lower()
            or not isinstance(response.body, list)
            or any(not isinstance(item, Mapping) for item in response.body)
        ):
            raise OsrLifecycleAdapterError(f"{operation}_contract_mismatch")
        return list(response.body)

    @staticmethod
    def _items(body: Mapping[str, Any], operation: str) -> list[Mapping[str, Any]]:
        items = body.get("items")
        if not isinstance(items, list) or any(not isinstance(item, Mapping) for item in items):
            raise OsrLifecycleAdapterError(f"{operation}_contract_mismatch")
        return list(items)

    @staticmethod
    def _assignment_items(body: Mapping[str, Any]) -> list[Mapping[str, Any]]:
        items = body.get("items")
        count = body.get("count")
        if items is None and count in {None, 0}:
            return []
        if (
            not isinstance(items, list)
            or any(not isinstance(item, Mapping) for item in items)
            or isinstance(count, bool)
            or not isinstance(count, int)
            or count != len(items)
        ):
            raise OsrLifecycleAdapterError("osr_assignments_list_contract_mismatch")
        return list(items)

    @classmethod
    def _comparative_periods(
        cls,
        body: Mapping[str, Any],
        *,
        reporting_entity_id: str,
        financial_period_id: str,
    ) -> list[Mapping[str, Any]]:
        if body.get("command") != "osr-get-comparative-periods":
            raise OsrLifecycleAdapterError("osr_comparative_periods_list_contract_mismatch")
        results = body.get("result")
        if not isinstance(results, list) or len(results) != 1:
            raise OsrLifecycleAdapterError("osr_comparative_periods_list_contract_mismatch")
        result = results[0]
        if not isinstance(result, Mapping) or result.get("status") != "Success":
            raise OsrLifecycleAdapterError("osr_comparative_periods_list_failed")
        parameters = result.get("commandParams")
        response = result.get("commandResponse")
        if (
            not isinstance(parameters, list)
            or len(parameters) != 1
            or not isinstance(parameters[0], Mapping)
            or parameters[0].get("reportingEntityId") != reporting_entity_id
            or parameters[0].get("financialPeriodId") != financial_period_id
            or not isinstance(response, Mapping)
        ):
            raise OsrLifecycleAdapterError("osr_comparative_periods_list_contract_mismatch")
        periods = response.get("comparativePeriods")
        if not isinstance(periods, list) or any(
            not isinstance(item, Mapping) for item in periods
        ):
            raise OsrLifecycleAdapterError("osr_comparative_periods_list_contract_mismatch")
        for period in periods:
            cls._uuid(
                period.get("id"), "osr_comparative_periods_list_contract_mismatch"
            )
            if period.get("financialPeriodId") != financial_period_id:
                raise OsrLifecycleAdapterError(
                    "osr_comparative_periods_list_contract_mismatch"
                )
        return list(periods)
