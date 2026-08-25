from datetime import UTC, datetime

import pytest

from portal_watcher.configuration import (
    AppConfig,
    OneSourceTenant,
    ProductFamily,
    ProductRoute,
    Region,
)
from portal_watcher.firm_onesource_adapters import OCT_SCOPE, OAUTH_CLIENT_SCOPE_PREFIX
from portal_watcher.product_setup_adapters import (
    OCT_DATASET_CREATE_CAPABILITY,
    OSR_FINANCIAL_PERIOD_CREATE_CAPABILITY,
    OSR_REPORTING_ENTITY_RESOLVE_CAPABILITY,
    OSR_SCOPE,
    PRODUCT_SETUP_CAPABILITIES,
    OneSourceOctDatasetCapability,
    OneSourceOsrFinancialPeriodCapability,
    OneSourceOsrReportingEntityResolver,
    OneSourceOsrReportingSetupCapability,
    ProductSetupAdapterError,
    ProductSetupDeploymentPolicy,
    ProductSetupHttpResponse,
    UrllibProductSetupHttpTransport,
)


WORKSPACE = "workspace:product-setup-test"
TENANT = "gxj"
CLIENT = "client-1"
PLATFORM_ENTITY = "platform-entity-1"
OSR_ENTITY = "11111111-1111-4111-8111-111111111111"
OSR_OPERATION = "22222222-2222-4222-8222-222222222222"
OSR_PERIOD = "33333333-3333-4333-8333-333333333333"
OCT_ENTITY = "44444444-4444-4444-8444-444444444444"
OCT_DATASET = "55555555-5555-4555-8555-555555555555"
OCT_TEMPLATE = "66666666-6666-4666-8666-666666666666"


def _config():
    tenant = OneSourceTenant(TENANT, "GXJ", "GXJ", Region.EMEA)
    return AppConfig(
        tenants={TENANT: tenant},
        product_routes={
            ProductFamily.STATUTORY_REPORTING: ProductRoute(
                ProductFamily.STATUTORY_REPORTING, TENANT
            ),
            ProductFamily.CORPORATE_TAX: ProductRoute(
                ProductFamily.CORPORATE_TAX, TENANT
            ),
        },
    )


def _policy():
    return ProductSetupDeploymentPolicy(
        writes_enabled=True,
        designation="test",
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        capability_ids=PRODUCT_SETUP_CAPABILITIES,
    )


class Tokens:
    def __init__(self):
        self.calls = []

    def configured(self, *, tenant):
        return tenant.id == TENANT

    def access_token(self, *, tenant, scopes):
        self.calls.append((tenant.id, tuple(scopes)))
        return "server-held-access-token"


class Transport:
    def __init__(self):
        self.calls = []
        self.accounts = [
            {
                "id": "77777777-7777-4777-8777-777777777777",
                "code": "ROUNDING",
                "name": "Rounding differences",
                "roundIndependently": False,
            }
        ]
        self.osr_operation = {
            "id": OSR_OPERATION,
            "status": "Success",
            "financialPeriodId": OSR_PERIOD,
            "reportingEntityId": OSR_ENTITY,
        }
        self.osr_search_results = [
            {
                "id": OSR_ENTITY,
                "code": "UK001",
                "name": "Northstar UK",
                "isTemplateEntity": False,
            }
        ]
        self.oct_entity = {
            "id": OCT_ENTITY,
            "name": "Northstar UK",
            "shortName": "UK001",
            "jurisdiction": {"id": "gb"},
            "legalEntityType": "Company",
        }
        self.purposes = {
            "items": [{"id": "purpose-1", "name": "Compliance", "isActive": "true"}]
        }
        self.families = {
            "items": [{"id": 17, "name": "UK Standard", "taxType": "CorporationTax"}]
        }
        self.templates = {
            "items": [{"id": OCT_TEMPLATE, "name": "UK 2025", "year": 2025}]
        }

    def search_osr_reporting_entities(self, **kwargs):
        self.calls.append(("search_osr_reporting_entities", kwargs))
        return ProductSetupHttpResponse(
            200, "application/json", list(self.osr_search_results)
        )

    def get_osr_reporting_entity(self, **kwargs):
        self.calls.append(("get_osr_reporting_entity", kwargs))
        return ProductSetupHttpResponse(
            200,
            "application/json",
            {
                "id": OSR_ENTITY,
                "code": "UK001",
                "name": "Northstar UK",
                "isTemplateEntity": False,
                "latestFinancialPeriodEndDate": "2025-12-31T00:00:00",
            },
        )

    def create_osr_financial_period(self, **kwargs):
        self.calls.append(("create_osr_financial_period", kwargs))
        return ProductSetupHttpResponse(
            202,
            "application/json",
            {
                "financialPeriodResponseType": "NewFinancialPeriod",
                "operationId": OSR_OPERATION,
                "status": "Pending",
            },
        )

    def get_osr_operation(self, **kwargs):
        self.calls.append(("get_osr_operation", kwargs))
        return ProductSetupHttpResponse(200, "application/json", self.osr_operation)

    def get_osr_period_categories(self, **kwargs):
        self.calls.append(("get_osr_period_categories", kwargs))
        return ProductSetupHttpResponse(
            200,
            "application/json",
            {"items": [{"id": OSR_PERIOD, "name": "Balance", "code": "Balance"}]},
        )

    def get_osr_period_currencies(self, **kwargs):
        self.calls.append(("get_osr_period_currencies", kwargs))
        return ProductSetupHttpResponse(
            200,
            "application/json",
            [{"currencyId": OSR_PERIOD, "currencyName": "Pound sterling"}],
        )

    def get_osr_period_accounts(self, **kwargs):
        self.calls.append(("get_osr_period_accounts", kwargs))
        return ProductSetupHttpResponse(200, "application/json", list(self.accounts))

    def create_osr_period_accounts(self, **kwargs):
        self.calls.append(("create_osr_period_accounts", kwargs))
        created = []
        for index, item in enumerate(kwargs["body"], start=8):
            account = {
                "id": f"{index}" * 8
                + "-8888-4888-8888-"
                + f"{index}" * 12,
                **item,
            }
            self.accounts.append(account)
            created.append(account)
        return ProductSetupHttpResponse(201, "application/json", created)

    def get_oct_entity(self, **kwargs):
        self.calls.append(("get_oct_entity", kwargs))
        return ProductSetupHttpResponse(200, "application/json", self.oct_entity)

    def list_oct_dataset_purposes(self, **kwargs):
        self.calls.append(("list_oct_dataset_purposes", kwargs))
        return ProductSetupHttpResponse(200, "application/json", self.purposes)

    def list_oct_template_families(self, **kwargs):
        self.calls.append(("list_oct_template_families", kwargs))
        return ProductSetupHttpResponse(200, "application/json", self.families)

    def list_oct_templates(self, **kwargs):
        self.calls.append(("list_oct_templates", kwargs))
        return ProductSetupHttpResponse(200, "application/json", self.templates)

    def create_oct_dataset(self, **kwargs):
        self.calls.append(("create_oct_dataset", kwargs))
        return ProductSetupHttpResponse(
            201, "application/json", {"id": OCT_DATASET, "status": "Created", "errors": []}
        )

    def get_oct_dataset(self, **kwargs):
        self.calls.append(("get_oct_dataset", kwargs))
        return ProductSetupHttpResponse(
            200,
            "application/json",
            {
                "id": OCT_DATASET,
                "name": "Northstar UK - CT 2025",
                "year": 2025,
                "startDate": "2025-01-01T00:00:00",
                "endDate": "2025-12-31T00:00:00",
                "purpose": "Compliance",
                "returns": [
                    {
                        "entity": {"id": OCT_ENTITY},
                        "template": {"id": OCT_TEMPLATE, "family": "UK Standard"},
                    }
                ],
            },
        )


def _osr_spec():
    return {
        "reporting_entity_id": OSR_ENTITY,
        "start_date": "2025-01-01",
        "end_date": "2025-12-31",
        "template_name": "UK IFRS",
        "template_version": 3,
    }


def _oct_spec():
    return {
        "oct_entity_id": OCT_ENTITY,
        "name": "Northstar UK - CT 2025",
        "type": "CorporationTax",
        "year": 2025,
        "period": {
            "type": "Annual",
            "start_date": "2025-01-01",
            "end_date": "2025-12-31",
        },
        "purpose": "Compliance",
        "returns": [
            {
                "entity_id": OCT_ENTITY,
                "return_name": "Northstar UK CT600",
                "template_id": OCT_TEMPLATE,
                "template_family_name": "UK Standard",
            }
        ],
    }


def test_policy_is_globally_disabled_and_exact_allowlist_only():
    disabled = ProductSetupDeploymentPolicy()
    assert (
        disabled.blocker(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            required_capabilities=frozenset({OSR_FINANCIAL_PERIOD_CREATE_CAPABILITY}),
        )
        == "onesource_product_setup_writes_globally_disabled"
    )
    with pytest.raises(ValueError, match="capability allowlist must be exact"):
        ProductSetupDeploymentPolicy(
            writes_enabled=True,
            designation="test",
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            capability_ids=frozenset({OCT_DATASET_CREATE_CAPABILITY}),
        )


def test_osr_read_only_resolver_searches_exact_identity_and_stops_at_association_seam():
    tokens = Tokens()
    transport = Transport()
    resolver = OneSourceOsrReportingEntityResolver(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=tokens,
        transport=transport,
        clock=lambda: datetime(2026, 8, 25, 10, 30, tzinfo=UTC),
    )

    readiness = resolver.readiness(workspace_id=WORKSPACE, tenant_id=TENANT)
    result = resolver.resolve(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        platform_entity_id=PLATFORM_ENTITY,
        expected_code="UK001",
        expected_name="Northstar UK",
    )

    assert readiness == {
        "ready": True,
        "blocker": None,
        "capability_id": OSR_REPORTING_ENTITY_RESOLVE_CAPABILITY,
        "capability_ids": [
            "osr.reporting_entities.search",
            "osr.reporting_entities.get",
        ],
        "read_only": True,
        "writes_enabled": False,
        "execution_authority_issued": False,
    }
    assert result["status"] == "resolved_read_only"
    assert result["reporting_entity_id"] == OSR_ENTITY
    assert result["detail_readback_confirmed"] is True
    assert result["non_template_entity_confirmed"] is True
    assert result["platform_association_verified"] is False
    assert result["application_ready"] is False
    assert result["financial_period_setup_ready"] is False
    assert result["write_performed"] is False
    assert result["blockers"] == [
        "osr_platform_common_entity_association_not_provable_from_canonical_contract"
    ]
    assert result["observed_at"] == "2026-08-25T10:30:00+00:00"
    assert [item[0] for item in transport.calls] == [
        "search_osr_reporting_entities",
        "get_osr_reporting_entity",
    ]
    assert "page=0&pagesize=10&search=UK001" in transport.calls[0][1]["url"]
    assert tokens.calls == [
        (TENANT, (OSR_SCOPE, OAUTH_CLIENT_SCOPE_PREFIX + CLIENT))
    ]
    assert "server-held-access-token" not in str(result)


def test_osr_platform_association_diagnostic_shows_both_positive_sides_without_link_proof():
    resolver = OneSourceOsrReportingEntityResolver(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=Tokens(),
        transport=Transport(),
    )
    resolution = resolver.resolve(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        platform_entity_id=PLATFORM_ENTITY,
        expected_code="UK001",
        expected_name="Northstar UK",
    )
    diagnostic = resolver.diagnose_platform_association(
        platform_entity_readback={
            "id": PLATFORM_ENTITY,
            "unit_guid": "platform-unit-guid-1",
            "code": "UK001",
            "name": "Northstar UK",
            "related_apps": ["OCT", "OSR"],
            "linked_version_guids": ["platform-version-guid-1"],
            "credentials_or_tokens_returned": False,
        },
        osr_resolution=resolution,
    )

    assert diagnostic["platform_osr_related_app_association_verified"] is True
    assert diagnostic["exact_non_template_osr_reporting_entity_resolved"] is True
    assert diagnostic["code_and_name_candidate_alignment"] is True
    assert diagnostic["candidate_alignment_is_association_proof"] is False
    assert diagnostic["canonical_shared_identifier_field"] is None
    assert diagnostic["platform_association_verified"] is False
    assert diagnostic["application_ready"] is False
    assert diagnostic["blockers"] == [
        "platform_to_osr_reporting_entity_shared_identifier_not_exposed"
    ]


def test_osr_platform_association_diagnostic_requires_platform_osr_readback():
    resolution = {
        "platform_entity_id": PLATFORM_ENTITY,
        "status": "resolved_read_only",
        "reporting_entity_id": OSR_ENTITY,
        "expected_code": "UK001",
        "expected_name": "Northstar UK",
        "detail_readback_confirmed": True,
        "non_template_entity_confirmed": True,
    }
    diagnostic = OneSourceOsrReportingEntityResolver.diagnose_platform_association(
        platform_entity_readback={
            "id": PLATFORM_ENTITY,
            "unit_guid": "platform-unit-guid-1",
            "code": "UK001",
            "name": "Northstar UK",
            "related_apps": ["OCT"],
            "credentials_or_tokens_returned": False,
        },
        osr_resolution=resolution,
    )
    assert diagnostic["platform_osr_related_app_association_verified"] is False
    assert diagnostic["platform_association_verified"] is False
    assert diagnostic["blockers"] == [
        "platform_osr_related_app_association_not_verified",
        "platform_to_osr_reporting_entity_shared_identifier_not_exposed",
    ]


@pytest.mark.parametrize(
    ("search_results", "expected_status", "expected_blocker"),
    [
        (
            [],
            "not_found",
            "osr_reporting_entity_activation_and_platform_association_unresolved",
        ),
        (
            [
                {
                    "id": OSR_ENTITY,
                    "code": "UK001",
                    "name": "Northstar UK",
                    "isTemplateEntity": False,
                },
                {
                    "id": "99999999-9999-4999-8999-999999999999",
                    "code": "UK001",
                    "name": "Northstar UK",
                    "isTemplateEntity": False,
                },
            ],
            "ambiguous",
            "osr_reporting_entity_exact_identity_ambiguous",
        ),
    ],
)
def test_osr_read_only_resolver_fails_closed_for_absent_or_ambiguous_identity(
    search_results, expected_status, expected_blocker
):
    transport = Transport()
    transport.osr_search_results = search_results
    resolver = OneSourceOsrReportingEntityResolver(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=Tokens(),
        transport=transport,
    )

    result = resolver.resolve(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        platform_entity_id=PLATFORM_ENTITY,
        expected_code="UK001",
        expected_name="Northstar UK",
    )

    assert result["status"] == expected_status
    assert result["blockers"] == [expected_blocker]
    assert result["reporting_entity_id"] is None
    assert result["application_ready"] is False
    assert result["write_performed"] is False
    assert not any(call[0] == "get_osr_reporting_entity" for call in transport.calls)


def test_osr_read_only_resolver_rejects_template_and_detail_identity_drift():
    transport = Transport()
    original_get = transport.get_osr_reporting_entity

    def template_detail(**kwargs):
        response = original_get(**kwargs)
        return ProductSetupHttpResponse(
            response.status,
            response.content_type,
            {**response.body, "isTemplateEntity": True},
        )

    transport.get_osr_reporting_entity = template_detail
    resolver = OneSourceOsrReportingEntityResolver(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=Tokens(),
        transport=transport,
    )
    result = resolver.resolve(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        platform_entity_id=PLATFORM_ENTITY,
        expected_code="UK001",
        expected_name="Northstar UK",
    )
    assert result["status"] == "template_entity_rejected"
    assert result["blockers"] == ["osr_non_template_reporting_entity_required"]

    def drifted_detail(**kwargs):
        original_get(**kwargs)
        return ProductSetupHttpResponse(
            200,
            "application/json",
            {
                "id": OSR_ENTITY,
                "code": "OTHER",
                "name": "Northstar UK",
                "isTemplateEntity": False,
            },
        )

    transport.get_osr_reporting_entity = drifted_detail
    with pytest.raises(ProductSetupAdapterError, match="detail_mismatch"):
        resolver.resolve(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            platform_entity_id=PLATFORM_ENTITY,
            expected_code="UK001",
            expected_name="Northstar UK",
        )


def test_osr_adapter_uses_exact_scope_payload_and_async_readback():
    tokens = Tokens()
    transport = Transport()
    adapter = OneSourceOsrFinancialPeriodCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=tokens,
        policy=_policy(),
        transport=transport,
        wait=lambda seconds: None,
    )

    readiness = adapter.read_application_readiness(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        platform_entity_id=PLATFORM_ENTITY,
        reporting_entity_id=OSR_ENTITY,
    )
    created = adapter.create_financial_period(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        period_spec=_osr_spec(),
    )
    completion = adapter.read_financial_period_completion(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        period_spec=_osr_spec(),
        create_result=created,
    )

    assert readiness["application_ready"] is True
    assert created["operation_id"] == OSR_OPERATION
    assert created["financial_period_response_type"] == "NewFinancialPeriod"
    assert created["roll_forward_observed"] is False
    assert completion["financial_period_id"] == OSR_PERIOD
    assert completion["financial_period_response_type"] == "NewFinancialPeriod"
    assert completion["roll_forward_observed"] is False
    assert completion["reporting_setup_readback_passed"] is True
    assert completion["root_category_count"] == 1
    assert completion["currency_count"] == 1
    assert [item[0] for item in transport.calls][-3:] == [
        "get_osr_reporting_entity",
        "get_osr_period_categories",
        "get_osr_period_currencies",
    ]
    create_call = [item for item in transport.calls if item[0] == "create_osr_financial_period"][0]
    assert create_call[1]["body"] == {
        "startDate": "2025-01-01",
        "endDate": "2025-12-31",
        "templateName": "UK IFRS",
        "templateVersion": 3,
    }
    assert set(scopes for tenant, scopes in tokens.calls) == {
        (OSR_SCOPE, OAUTH_CLIENT_SCOPE_PREFIX + CLIENT)
    }
    assert all("server-held-access-token" not in str(value) for value in (readiness, created, completion))


def test_osr_adapter_stops_at_exact_operation_contract_seam_when_period_id_absent():
    transport = Transport()
    transport.osr_operation = {"id": OSR_OPERATION, "status": "Success"}
    adapter = OneSourceOsrFinancialPeriodCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=Tokens(),
        policy=_policy(),
        transport=transport,
        wait=lambda seconds: None,
    )
    with pytest.raises(
        ProductSetupAdapterError,
        match="osr_financial_period_id_absent_from_operation_readback",
    ):
        adapter.read_financial_period_completion(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            period_spec=_osr_spec(),
            create_result={
                "operation_id": OSR_OPERATION,
                "financial_period_response_type": "NewFinancialPeriod",
            },
        )


def test_osr_period_creation_surfaces_roll_forward_and_rejects_unknown_response_type():
    transport = Transport()
    original_create = transport.create_osr_financial_period

    def roll_forward(**kwargs):
        response = original_create(**kwargs)
        return ProductSetupHttpResponse(
            response.status,
            response.content_type,
            {
                **response.body,
                "financialPeriodResponseType": "RollForward",
            },
        )

    transport.create_osr_financial_period = roll_forward
    adapter = OneSourceOsrFinancialPeriodCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=Tokens(),
        policy=_policy(),
        transport=transport,
        wait=lambda seconds: None,
    )
    created = adapter.create_financial_period(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        period_spec=_osr_spec(),
    )
    assert created["financial_period_response_type"] == "RollForward"
    assert created["roll_forward_observed"] is True

    transport.create_osr_financial_period = lambda **kwargs: ProductSetupHttpResponse(
        202,
        "application/json",
        {
            "financialPeriodResponseType": "Unknown",
            "operationId": OSR_OPERATION,
            "status": "Pending",
        },
    )
    with pytest.raises(ProductSetupAdapterError, match="response_type_contract_mismatch"):
        adapter.create_financial_period(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            period_spec=_osr_spec(),
        )


def test_osr_adapter_requires_reporting_setup_readback_after_period_creation():
    transport = Transport()

    def no_categories(**kwargs):
        transport.calls.append(("get_osr_period_categories", kwargs))
        return ProductSetupHttpResponse(200, "application/json", {"items": []})

    transport.get_osr_period_categories = no_categories
    adapter = OneSourceOsrFinancialPeriodCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=Tokens(),
        policy=_policy(),
        transport=transport,
        wait=lambda seconds: None,
    )
    with pytest.raises(
        ProductSetupAdapterError, match="osr_reporting_setup_categories_absent"
    ):
        adapter.read_financial_period_completion(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            period_spec=_osr_spec(),
            create_result={
                "operation_id": OSR_OPERATION,
                "financial_period_response_type": "NewFinancialPeriod",
            },
        )


def test_osr_reporting_setup_verifies_period_creates_only_missing_and_reads_back():
    tokens = Tokens()
    transport = Transport()
    adapter = OneSourceOsrReportingSetupCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=tokens,
        policy=_policy(),
        transport=transport,
    )
    desired = [
        {
            "code": "ROUNDING",
            "name": "Rounding differences",
            "round_independently": False,
        },
        {"code": "4000", "name": "Revenue", "round_independently": True},
    ]

    readiness = adapter.read_period_readiness(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        reporting_entity_id=OSR_ENTITY,
        financial_period_id=OSR_PERIOD,
    )
    result = adapter.ensure_accounts(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        reporting_entity_id=OSR_ENTITY,
        financial_period_id=OSR_PERIOD,
        accounts=desired,
    )

    assert readiness["period_ready"] is True
    assert readiness["existing_account_count"] == 1
    assert result["created_count"] == 1
    assert result["requested_count"] == 2
    assert result["write_performed"] is True
    create = [item for item in transport.calls if item[0] == "create_osr_period_accounts"]
    assert create[0][1]["body"] == [
        {"code": "4000", "name": "Revenue", "roundIndependently": True}
    ]
    assert [item[0] for item in transport.calls][-3:] == [
        "get_osr_period_accounts",
        "create_osr_period_accounts",
        "get_osr_period_accounts",
    ]
    assert all("server-held-access-token" not in str(value) for value in (readiness, result))


def test_osr_reporting_setup_is_idempotent_and_fails_closed_on_code_conflict():
    transport = Transport()
    adapter = OneSourceOsrReportingSetupCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=Tokens(),
        policy=_policy(),
        transport=transport,
    )
    exact = [
        {
            "code": "ROUNDING",
            "name": "Rounding differences",
            "round_independently": False,
        }
    ]
    result = adapter.ensure_accounts(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        reporting_entity_id=OSR_ENTITY,
        financial_period_id=OSR_PERIOD,
        accounts=exact,
    )
    assert result["created_count"] == 0
    assert result["write_performed"] is False
    assert not any(item[0] == "create_osr_period_accounts" for item in transport.calls)

    with pytest.raises(ProductSetupAdapterError, match="osr_account_code_conflict"):
        adapter.ensure_accounts(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            reporting_entity_id=OSR_ENTITY,
            financial_period_id=OSR_PERIOD,
            accounts=[
                {
                    "code": "ROUNDING",
                    "name": "Different name",
                    "round_independently": False,
                }
            ],
        )


def test_oct_adapter_rechecks_entity_discovers_inputs_creates_and_reads_back():
    tokens = Tokens()
    transport = Transport()
    adapter = OneSourceOctDatasetCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=tokens,
        policy=_policy(),
        transport=transport,
        wait=lambda seconds: None,
    )

    readiness = adapter.read_application_readiness(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        platform_entity_id=PLATFORM_ENTITY,
        oct_entity_id=OCT_ENTITY,
    )
    created = adapter.create_dataset(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        dataset_spec=_oct_spec(),
    )
    readback = adapter.read_dataset(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        dataset_spec=_oct_spec(),
        create_result=created,
    )

    assert readiness["application_ready"] is True
    assert created["discovery_verified"] is True
    assert readback["dataset_id"] == OCT_DATASET
    create_call = [item for item in transport.calls if item[0] == "create_oct_dataset"][0]
    assert create_call[1]["body"]["returnDetails"] == [
        {
            "entityId": OCT_ENTITY,
            "returnName": "Northstar UK CT600",
            "templateId": OCT_TEMPLATE,
            "templateFamilyName": "UK Standard",
        }
    ]
    assert set(scopes for tenant, scopes in tokens.calls) == {
        (OCT_SCOPE, OAUTH_CLIENT_SCOPE_PREFIX + CLIENT)
    }


def test_oct_adapter_rejects_incomplete_entity_and_undiscovered_template():
    transport = Transport()
    transport.oct_entity["legalEntityType"] = None
    adapter = OneSourceOctDatasetCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=Tokens(),
        policy=_policy(),
        transport=transport,
        wait=lambda seconds: None,
    )
    readiness = adapter.read_application_readiness(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_id=CLIENT,
        platform_entity_id=PLATFORM_ENTITY,
        oct_entity_id=OCT_ENTITY,
    )
    assert readiness["application_ready"] is False
    assert readiness["missing_required_fields"] == ["legalEntityType"]

    transport.templates = {"items": []}
    with pytest.raises(ProductSetupAdapterError, match="oct_template_not_verified_for_year"):
        adapter.create_dataset(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            dataset_spec=_oct_spec(),
        )
    assert not any(item[0] == "create_oct_dataset" for item in transport.calls)


def test_adapter_route_and_policy_are_rechecked_for_every_invocation():
    adapter = OneSourceOctDatasetCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=Tokens(),
        transport=Transport(),
    )
    assert adapter.readiness(workspace_id=WORKSPACE, tenant_id=TENANT)["ready"] is False
    with pytest.raises(ProductSetupAdapterError, match="globally_disabled"):
        adapter.read_application_readiness(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_id=CLIENT,
            platform_entity_id=PLATFORM_ENTITY,
            oct_entity_id=OCT_ENTITY,
        )

    adapter = OneSourceOctDatasetCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=Tokens(),
        policy=_policy(),
        transport=Transport(),
    )
    with pytest.raises(ProductSetupAdapterError, match="tenant_not_allowlisted"):
        adapter.read_application_readiness(
            workspace_id=WORKSPACE,
            tenant_id="other",
            client_id=CLIENT,
            platform_entity_id=PLATFORM_ENTITY,
            oct_entity_id=OCT_ENTITY,
        )


def test_http_transport_rejects_noncanonical_urls_before_network():
    transport = UrllibProductSetupHttpTransport()
    with pytest.raises(ProductSetupAdapterError, match="unsupported_product_setup_item_url"):
        transport.get_oct_dataset(
            url="https://example.test/corporate-tax/v1/datasets/" + OCT_DATASET,
            token="unused",
        )
    with pytest.raises(ProductSetupAdapterError, match="unsupported_osr_financial_period_url"):
        transport.create_osr_financial_period(
            url="https://api-emea.onesourcetax.com/unsafe/" + OSR_ENTITY,
            token="unused",
            body={},
        )
    with pytest.raises(ProductSetupAdapterError, match="unsupported_osr_period_accounts_url"):
        transport.get_osr_period_accounts(
            url=(
                "https://api-emea.onesourcetax.com/statutory-reporting/v1/"
                f"reporting-entities/{OSR_ENTITY}/financial-periods/{OSR_PERIOD}/accounts"
            ),
            token="unused",
        )
