from copy import deepcopy

import pytest

from portal_watcher.configuration import (
    AppConfig,
    OneSourceTenant,
    ProductFamily,
    ProductRoute,
    Region,
)
from portal_watcher.firm_onesource_adapters import OAUTH_CLIENT_SCOPE_PREFIX
from portal_watcher.osr_lifecycle_adapters import (
    OSR_JOURNALS_CREATE_CAPABILITY,
    OSR_LIFECYCLE_DIAGNOSTIC_CAPABILITY,
    OSR_TRIAL_BALANCE_CAPABILITIES,
    OneSourceOsrLifecycleCapability,
    OsrLifecycleAdapterError,
    OsrLifecycleDeploymentPolicy,
    OsrLifecycleHttpResponse,
    UrllibOsrLifecycleHttpTransport,
)
from portal_watcher.product_setup_adapters import OSR_SCOPE


WORKSPACE = "workspace:osr-lifecycle-test"
TENANT = "gxj"
CLIENT = "client-1"
ENTITY = "11111111-1111-4111-8111-111111111111"
PERIOD = "22222222-2222-4222-8222-222222222222"
STRUCTURE = "33333333-3333-4333-8333-333333333333"
ACCOUNT = "44444444-4444-4444-8444-444444444444"
JOURNAL = "55555555-5555-4555-8555-555555555555"


def _config():
    tenant = OneSourceTenant(TENANT, "GXJ", "GXJ", Region.EMEA)
    return AppConfig(
        tenants={TENANT: tenant},
        product_routes={
            ProductFamily.STATUTORY_REPORTING: ProductRoute(
                ProductFamily.STATUTORY_REPORTING, TENANT
            )
        },
    )


def _policy():
    return OsrLifecycleDeploymentPolicy(
        writes_enabled=True,
        designation="test",
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        capability_ids=OSR_TRIAL_BALANCE_CAPABILITIES,
    )


class Tokens:
    def __init__(self):
        self.calls = []

    def configured(self, *, tenant):
        return tenant.id == TENANT

    def access_token(self, *, tenant, scopes):
        self.calls.append((tenant.id, tuple(scopes)))
        return "server-held-token"


class Transport:
    def __init__(self):
        self.calls = []
        self.journals = []

    @staticmethod
    def _response(body, status=200):
        return OsrLifecycleHttpResponse(status, "application/json", deepcopy(body))

    def get_reporting_entity(self, **kwargs):
        self.calls.append(("get_reporting_entity", kwargs))
        return self._response(
            {
                "id": ENTITY,
                "code": "UK001",
                "name": "Northstar UK",
                "isTemplateEntity": False,
                "latestFinancialPeriodStatus": "Ready",
                "latestFinancialPeriodEndDate": "2025-12-31T00:00:00",
            }
        )

    def list_accounts(self, **kwargs):
        self.calls.append(("list_accounts", kwargs))
        return self._response(
            [
                {
                    "id": ACCOUNT,
                    "code": "4000",
                    "name": "Revenue",
                    "roundIndependently": False,
                },
                {
                    "id": "66666666-6666-4666-8666-666666666666",
                    "code": "9999",
                    "name": "Suspense",
                    "roundIndependently": False,
                },
            ]
        )

    def list_categories(self, **kwargs):
        self.calls.append(("list_categories", kwargs))
        return self._response({"items": [{"id": ACCOUNT, "name": "Balance"}]})

    def list_assignments(self, **kwargs):
        self.calls.append(("list_assignments", kwargs))
        return self._response(
            {
                "items": [
                    {
                        "categoryCode": "Balance",
                        "accounts": [{"code": "4000"}, {"code": "9999"}],
                    }
                ],
                "count": 1,
            }
        )

    def list_currencies(self, **kwargs):
        self.calls.append(("list_currencies", kwargs))
        return self._response([{"currencyId": ACCOUNT, "currencyName": "GBP"}])

    def list_currency_links(self, **kwargs):
        self.calls.append(("list_currency_links", kwargs))
        return self._response([])

    def list_entity_structure(self, **kwargs):
        self.calls.append(("list_entity_structure", kwargs))
        return self._response(
            [{"id": STRUCTURE, "code": "ROOT", "name": "Northstar UK"}]
        )

    def get_regional_settings(self, **kwargs):
        self.calls.append(("get_regional_settings", kwargs))
        return self._response({"id": ACCOUNT, "currencySymbol": "£"})

    def list_control_paths(self, **kwargs):
        self.calls.append(("list_control_paths", kwargs))
        return self._response(
            [
                {
                    "url": "/templates/t/elements/e",
                    "path": ["Revenue"],
                    "value": "sensitive-value-not-returned",
                }
            ]
        )

    def list_journal_classifications(self, **kwargs):
        self.calls.append(("list_journal_classifications", kwargs))
        return self._response(
            [{"id": ACCOUNT, "name": "Original Trial Balance"}]
        )

    def list_journals(self, **kwargs):
        self.calls.append(("list_journals", kwargs))
        return self._response(self.journals)

    def create_journal(self, **kwargs):
        self.calls.append(("create_journal", kwargs))
        created = {
            "id": JOURNAL,
            **deepcopy(kwargs["body"]),
            "source": "Integration",
        }
        self.journals.append(created)
        return self._response(created, 201)

    def list_report_attributes(self, **kwargs):
        self.calls.append(("list_report_attributes", kwargs))
        return self._response([{"reportId": ACCOUNT, "name": "Blank Report"}])

    def get_comparative_periods(self, **kwargs):
        self.calls.append(("get_comparative_periods", kwargs))
        return self._response(
            {
                "command": "osr-get-comparative-periods",
                "result": [
                    {
                        "commandParams": [
                            {
                                "reportingEntityId": kwargs["reporting_entity_id"],
                                "financialPeriodId": kwargs["financial_period_id"],
                            }
                        ],
                        "status": "Success",
                        "commandResponse": {
                            "comparativePeriods": [
                                {
                                    "id": "77777777-7777-4777-8777-777777777777",
                                    "financialPeriodId": kwargs["financial_period_id"],
                                }
                            ]
                        },
                    }
                ],
            }
        )

    def get_report_status(self, **kwargs):
        self.calls.append(("get_report_status", kwargs))
        return self._response(
            {
                "reportingEntityId": ENTITY,
                "status": "SUCCESS",
                "message": "sensitive-status-message-not-returned",
                "reportType": "pdf",
            }
        )


def _journal():
    return {
        "classification": "Original Trial Balance",
        "entity": {"id": STRUCTURE, "code": "ROOT"},
        "entries": [
            {"code": "4000", "amount": 1000},
            {"code": "9999", "amount": -1000},
        ],
        "referenceId": "TB-2025-001",
        "shortDescription": "FY2025 original trial balance",
        "endingDate": "2025-12-31T00:00:00",
    }


def _capability(*, policy=None, transport=None, tokens=None):
    return OneSourceOsrLifecycleCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=tokens or Tokens(),
        policy=policy,
        transport=transport or Transport(),
    )


def test_period_diagnostic_reads_the_recurring_surface_without_values():
    transport = Transport()
    tokens = Tokens()
    result = _capability(transport=transport, tokens=tokens).diagnose_period(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        reporting_entity_id=ENTITY,
        financial_period_id=PERIOD,
    )

    assert result["capability_id"] == OSR_LIFECYCLE_DIAGNOSTIC_CAPABILITY
    assert result["period_foundation_ready"] is True
    assert result["counts"] == {
        "root_categories": 1,
        "assignment_groups": 1,
        "assigned_accounts": 2,
        "currencies": 1,
        "accounts": 2,
        "currency_links": 0,
        "entity_structure_nodes": 1,
        "control_paths": 1,
        "journal_classifications": 1,
        "journals": 0,
        "report_attributes": 1,
        "comparative_periods": 1,
    }
    assert result["validation_diagnostic"] == {
        "posture": "structural_readiness_only",
        "foundation_present": True,
        "report_catalogue_present": True,
        "canonical_validation_operation_available": False,
        "validation_report_download_available": False,
    }
    assert result["roll_forward_diagnostic"]["create_edit_delete_authorized"] is False
    assert result["financial_values_returned"] is False
    assert "sensitive-value-not-returned" not in repr(result)
    assert tokens.calls == [
        (TENANT, (OSR_SCOPE, OAUTH_CLIENT_SCOPE_PREFIX + CLIENT))
    ]


def test_known_report_request_status_is_read_only_and_identity_bound():
    transport = Transport()
    result = _capability(transport=transport).diagnose_report_request(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        reporting_entity_id=ENTITY,
        report_request_id=JOURNAL,
    )

    assert result == {
        "capability_id": "osr.reports.status.get",
        "reporting_entity_id": ENTITY,
        "report_request_id": JOURNAL,
        "status": "SUCCESS",
        "report_type": "pdf",
        "document_ready": True,
        "document_capability_id": "osr.reports.document.get",
        "report_generation_authorized": False,
        "document_download_performed": False,
        "read_only": True,
        "financial_values_returned": False,
        "credentials_or_tokens_returned": False,
    }
    assert "sensitive-status-message-not-returned" not in repr(result)


def test_comparative_period_and_report_status_contracts_fail_closed():
    transport = Transport()
    transport.get_comparative_periods = lambda **kwargs: OsrLifecycleHttpResponse(
        200,
        "application/json",
        {"command": "osr-create-comparative-periods", "result": []},
    )
    with pytest.raises(OsrLifecycleAdapterError, match="contract_mismatch"):
        _capability(transport=transport).diagnose_period(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            reporting_entity_id=ENTITY,
            financial_period_id=PERIOD,
        )

    transport = Transport()
    transport.get_report_status = lambda **kwargs: OsrLifecycleHttpResponse(
        200,
        "application/json",
        {"reportingEntityId": PERIOD, "status": "SUCCESS", "reportType": "pdf"},
    )
    with pytest.raises(OsrLifecycleAdapterError, match="contract_mismatch"):
        _capability(transport=transport).diagnose_report_request(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            reporting_entity_id=ENTITY,
            report_request_id=JOURNAL,
        )


def test_assignment_count_must_match_returned_items():
    transport = Transport()
    transport.list_assignments = lambda **kwargs: OsrLifecycleHttpResponse(
        200,
        "application/json",
        {"items": [], "count": 1},
    )
    with pytest.raises(OsrLifecycleAdapterError, match="contract_mismatch"):
        _capability(transport=transport).diagnose_period(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            reporting_entity_id=ENTITY,
            financial_period_id=PERIOD,
        )


def test_trial_balance_create_is_exactly_scoped_idempotent_and_read_back():
    transport = Transport()
    capability = _capability(policy=_policy(), transport=transport)

    created = capability.ensure_trial_balance_journal(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        reporting_entity_id=ENTITY,
        financial_period_id=PERIOD,
        journal=_journal(),
    )
    replay = capability.ensure_trial_balance_journal(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        reporting_entity_id=ENTITY,
        financial_period_id=PERIOD,
        journal=_journal(),
    )

    assert created["journal_id"] == JOURNAL
    assert created["write_performed"] is True
    assert created["write_capability_id"] == OSR_JOURNALS_CREATE_CAPABILITY
    assert created["financial_values_returned"] is False
    assert replay["journal_id"] == JOURNAL
    assert replay["write_performed"] is False
    assert replay["write_capability_id"] is None
    assert [name for name, _ in transport.calls].count("create_journal") == 1


def test_existing_reference_conflict_and_ambiguous_reference_fail_closed():
    transport = Transport()
    existing = {"id": JOURNAL, **_journal(), "source": "Integration"}
    existing["shortDescription"] = "Different scope"
    transport.journals = [existing]
    capability = _capability(policy=_policy(), transport=transport)
    with pytest.raises(OsrLifecycleAdapterError, match="readback_mismatch"):
        capability.ensure_trial_balance_journal(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            reporting_entity_id=ENTITY,
            financial_period_id=PERIOD,
            journal=_journal(),
        )

    transport.journals = [
        {"id": JOURNAL, **_journal(), "source": "Integration"},
        {
            "id": "77777777-7777-4777-8777-777777777777",
            **_journal(),
            "source": "Integration",
        },
    ]
    with pytest.raises(OsrLifecycleAdapterError, match="reference_ambiguous"):
        capability.ensure_trial_balance_journal(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            reporting_entity_id=ENTITY,
            financial_period_id=PERIOD,
            journal=_journal(),
        )


def test_journal_prerequisites_and_global_write_default_fail_closed():
    capability = _capability()
    assert capability.readiness(workspace_id=WORKSPACE, tenant_id=TENANT) == {
        "ready": False,
        "blocker": "osr_lifecycle_writes_globally_disabled",
        "capability_id": OSR_JOURNALS_CREATE_CAPABILITY,
        "capability_ids": sorted(OSR_TRIAL_BALANCE_CAPABILITIES),
        "global_default": "disabled",
    }
    with pytest.raises(OsrLifecycleAdapterError, match="globally_disabled"):
        capability.ensure_trial_balance_journal(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            reporting_entity_id=ENTITY,
            financial_period_id=PERIOD,
            journal=_journal(),
        )

    transport = Transport()
    transport.list_journal_classifications = lambda **kwargs: OsrLifecycleHttpResponse(
        200, "application/json", []
    )
    with pytest.raises(OsrLifecycleAdapterError, match="classification_not_unique"):
        _capability(policy=_policy(), transport=transport).ensure_trial_balance_journal(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            reporting_entity_id=ENTITY,
            financial_period_id=PERIOD,
            journal=_journal(),
        )


def test_transport_rejects_noncanonical_routes_before_network_io():
    transport = UrllibOsrLifecycleHttpTransport()
    with pytest.raises(OsrLifecycleAdapterError, match="unsupported"):
        transport.list_journals(
            url="https://evil.example/statutory-reporting/v1/reporting-entities/"
            + ENTITY
            + "/financial-periods/"
            + PERIOD
            + "/journals",
            token="secret",
        )
    with pytest.raises(OsrLifecycleAdapterError, match="unsupported"):
        transport.list_assignments(
            url="https://api-emea.onesourcetax.com/statutory-reporting/v1/"
            "reporting-entities/"
            + ENTITY
            + "/financial-periods/"
            + PERIOD
            + "/categories/not-a-guid/assignments",
            token="secret",
        )
    with pytest.raises(OsrLifecycleAdapterError, match="unsupported"):
        transport.get_comparative_periods(
            url="https://api-emea.onesourcetax.com/statutory-reporting/v1/"
            "reporting-entities/bulk/entities",
            token="secret",
            reporting_entity_id=ENTITY,
            financial_period_id=PERIOD,
        )
    with pytest.raises(OsrLifecycleAdapterError, match="unsupported"):
        transport.get_report_status(
            url="https://api-emea.onesourcetax.com/statutory-reporting/v1/"
            "reporting-entities/"
            + ENTITY
            + "/reports/not-a-guid/status",
            token="secret",
        )
    with pytest.raises(OsrLifecycleAdapterError, match="unsupported"):
        transport.list_journals(
            url="https://api-emea.onesourcetax.com/statutory-reporting/v1/"
            "reporting-entities/not-a-guid/financial-periods/"
            + PERIOD
            + "/journals",
            token="secret",
        )
