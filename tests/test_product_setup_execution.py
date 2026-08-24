from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from portal_watcher.configuration import (
    AppConfig,
    ClientManagerSupport,
    ConnectionTestRecord,
    DiscoveryMode,
    FeatureReadinessStatus,
    OneSourceTenant,
    ProductFamily,
    ProductRoute,
    Region,
)
from portal_watcher.product_setup_execution import (
    OCT_DATASET_PERMISSION,
    OSR_FINANCIAL_PERIOD_PERMISSION,
    PRODUCT_SETUP_ACTION_ID,
    GovernedOneSourceProductSetup,
    ProductReadinessEvidence,
    ProductSetupApproval,
    ProductSetupError,
)
from portal_watcher.website_security import (
    AuthenticatedPrincipal,
    HostAuthorizer,
    PermissionSnapshot,
)


NOW = datetime(2026, 8, 24, 12, 0, tzinfo=UTC)
WORKSPACE = "workspace:firm"
SUBJECT = "firm-admin"
OSR_ENTITY = "osr-entity-1"
OCT_ENTITY = "oct-entity-1"
PLATFORM_ENTITY = "platform-entity-1"
REQUIRED = (OSR_FINANCIAL_PERIOD_PERMISSION, OCT_DATASET_PERMISSION)


def _config():
    tenant = OneSourceTenant("gxj", "GXJ", "GXJ", Region.EMEA)
    routes = {
        product: ProductRoute(
            product,
            "gxj",
            client_manager_support=ClientManagerSupport.SUPPORTED,
            discovery_mode=DiscoveryMode.NATIVE,
            platform_entities_enabled=True,
            feature_readiness_status=FeatureReadinessStatus.RUNTIME_VALIDATION_REQUIRED,
        )
        for product in (
            ProductFamily.STATUTORY_REPORTING,
            ProductFamily.CORPORATE_TAX,
        )
    }
    connection = ConnectionTestRecord(
        "onesource_tenant", "gxj", "2026-08-24T11:00:00Z", "connected", True
    )
    return AppConfig(
        tenants={"gxj": tenant},
        product_routes=routes,
        connection_tests={connection.key: connection},
    )


class Permissions:
    def __init__(self, *, human=REQUIRED, machine=REQUIRED):
        self.human = human
        self.machine = machine

    def permissions_for(self, principal):
        return PermissionSnapshot(
            human_permissions=frozenset(self.human),
            machine_permissions={"onesource": frozenset(self.machine)},
        )


class Readiness:
    def __init__(self, *, feature="confirmed_ready"):
        self.feature = feature
        self.calls = []

    def snapshot(self, **kwargs):
        self.calls.append(dict(kwargs))
        return {
            "status": "succeeded",
            "live": True,
            "tenant_id": kwargs["tenant_id"],
            "product": kwargs["product"].value,
            "entitlement": "confirmed_available",
            "confirmed_scopes": list(kwargs["required_scopes"]),
            "feature_readiness": self.feature,
            "observed_at": "2026-08-24T11:30:00Z",
            "evidence_id": f"live:{kwargs['product'].value}",
            "credentials_or_tokens_returned": False,
        }


class OsrCapability:
    def __init__(self, *, ready=True, completion=True):
        self.ready = ready
        self.completion = completion
        self.calls = []

    def readiness(self, **kwargs):
        return {
            "ready": self.ready,
            "blocker": None if self.ready else "osr_period_setup_disabled",
            "capability_id": "osr.financial_periods.create",
        }

    def read_application_readiness(self, **kwargs):
        self.calls.append("read_application_readiness")
        return {
            "platform_entity_id": PLATFORM_ENTITY,
            "product_entity_id": kwargs["reporting_entity_id"],
            "application_ready": True,
            "credentials_or_tokens_returned": False,
        }

    def create_financial_period(self, **kwargs):
        self.calls.append("create_financial_period")
        return {
            "operation_id": "osr-operation-1",
            "reporting_entity_id": kwargs["period_spec"]["reporting_entity_id"],
        }

    def read_financial_period_completion(self, **kwargs):
        self.calls.append("read_financial_period_completion")
        spec = kwargs["period_spec"]
        return {
            "operation_id": kwargs["create_result"]["operation_id"],
            "financial_period_id": "osr-period-1",
            "reporting_entity_id": spec["reporting_entity_id"],
            "operation_status": "Success" if self.completion else "Fail",
            "approved_start_date": spec["start_date"],
            "verified_end_date": spec["end_date"],
            "root_category_count": 8,
            "currency_count": 1,
            "reporting_setup_readback_passed": True,
            "reporting_setup_capability_ids": [
                "osr.period.categories.list",
                "osr.period.currencies.list",
            ],
            "capability_id": "osr.operations.get",
            "credentials_or_tokens_returned": False,
        }


class OctCapability:
    def __init__(self, *, ready=True, matching=True):
        self.ready = ready
        self.matching = matching
        self.calls = []

    def readiness(self, **kwargs):
        return {
            "ready": self.ready,
            "blocker": None if self.ready else "oct_dataset_setup_disabled",
            "capability_id": "oct.datasets.create",
        }

    def read_application_readiness(self, **kwargs):
        self.calls.append("read_application_readiness")
        return {
            "platform_entity_id": PLATFORM_ENTITY,
            "product_entity_id": kwargs["oct_entity_id"],
            "application_ready": True,
            "credentials_or_tokens_returned": False,
        }

    def create_dataset(self, **kwargs):
        self.calls.append("create_dataset")
        return {"dataset_id": "oct-dataset-1", "discovery_verified": True}

    def read_dataset(self, **kwargs):
        self.calls.append("read_dataset")
        spec = kwargs["dataset_spec"]
        returns = [
            {
                "entity_id": item["entity_id"],
                "template_id": item["template_id"],
                "template_family_name": item["template_family_name"],
            }
            for item in spec["returns"]
        ]
        return {
            "dataset_id": "oct-dataset-1",
            "name": spec["name"] if self.matching else "wrong",
            "year": spec["year"],
            "start_date": spec["period"]["start_date"],
            "end_date": spec["period"]["end_date"],
            "purpose": spec["purpose"],
            "returns": returns,
            "capability_id": "oct.datasets.get",
            "credentials_or_tokens_returned": False,
        }


class Activity:
    def __init__(self):
        self.events = []

    def append(self, event):
        self.events.append(dict(event))


def _evidence(product):
    return ProductReadinessEvidence(
        evidence_id=f"readiness:{product.value}",
        source_action_id=(
            "osr.reporting_entity.readback"
            if product == ProductFamily.STATUTORY_REPORTING
            else "oct.master_data.entities.get"
        ),
        workspace_id=WORKSPACE,
        tenant_id="gxj",
        client_id="client-1",
        product=product,
        platform_entity_id=PLATFORM_ENTITY,
        product_entity_id=(
            OSR_ENTITY
            if product == ProductFamily.STATUTORY_REPORTING
            else OCT_ENTITY
        ),
        observed_at=NOW - timedelta(minutes=5),
        application_ready=True,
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
                "template_id": "template-1",
                "template_family_name": "UK Standard",
            }
        ],
    }


def _service(*, config=None, permissions=None, readiness=None, osr=None, oct=None):
    activity = Activity()
    service = GovernedOneSourceProductSetup(
        config_for_workspace=lambda workspace_id: config or _config(),
        authorizer=HostAuthorizer(permissions or Permissions()),
        readiness=readiness or Readiness(),
        osr=osr or OsrCapability(),
        oct=oct or OctCapability(),
        activity_sink=activity,
        clock=lambda: NOW,
    )
    return service, activity


def _plan(service, **overrides):
    arguments = {
        "workspace_id": WORKSPACE,
        "workspace_kind": "firm_engagement",
        "readiness_evidence": [
            _evidence(ProductFamily.STATUTORY_REPORTING),
            _evidence(ProductFamily.CORPORATE_TAX),
        ],
        "osr_spec": _osr_spec(),
        "oct_spec": _oct_spec(),
    }
    arguments.update(overrides)
    return service.plan(AuthenticatedPrincipal(SUBJECT), **arguments)


def _approval(plan):
    return ProductSetupApproval(
        "approval-1",
        plan["scope"]["digest"],
        SUBJECT,
        NOW + timedelta(minutes=5),
    )


def test_osr_and_oct_execute_only_after_exact_approval_and_fresh_readiness_readback():
    osr = OsrCapability()
    oct_capability = OctCapability()
    service, activity = _service(osr=osr, oct=oct_capability)
    plan = _plan(service)

    assert plan["state"] == "awaiting_exact_scope_approval"
    assert plan["products"] == ["statutory_reporting", "corporate_tax"]
    assert plan["externalWritesPerformed"] == 0
    assert osr.calls == [] and oct_capability.calls == []

    ticket = service.authorize(
        AuthenticatedPrincipal(SUBJECT), plan["planId"], _approval(plan)
    )
    outcome = service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])

    assert outcome["state"] == "succeeded"
    assert outcome["externalWritesAttempted"] == 2
    assert outcome["allReadbacksPassed"] is True
    assert [item["actionId"] for item in outcome["stages"]] == [
        "osr.period.configure",
        "oct.dataset.create",
    ]
    assert osr.calls == [
        "read_application_readiness",
        "create_financial_period",
        "read_financial_period_completion",
    ]
    assert oct_capability.calls == [
        "read_application_readiness",
        "create_dataset",
        "read_dataset",
    ]
    assert activity.events[0]["containsResultValues"] is False
    assert activity.events[0]["containsCredentials"] is False


def test_each_product_can_be_planned_independently_without_cross_product_readiness():
    service, _ = _service()
    osr = _plan(
        service,
        readiness_evidence=[_evidence(ProductFamily.STATUTORY_REPORTING)],
        oct_spec=None,
    )
    assert osr["state"] == "awaiting_exact_scope_approval"
    assert osr["products"] == ["statutory_reporting"]

    service, _ = _service()
    oct_plan = _plan(
        service,
        readiness_evidence=[_evidence(ProductFamily.CORPORATE_TAX)],
        osr_spec=None,
    )
    assert oct_plan["state"] == "awaiting_exact_scope_approval"
    assert oct_plan["products"] == ["corporate_tax"]


def test_missing_stale_or_wrong_entity_readiness_blocks_before_approval():
    service, _ = _service()
    missing = _plan(service, readiness_evidence=[])
    assert missing["state"] == "blocked"
    assert "osr_positive_application_readiness_required" in missing["gates"]["blockers"]
    assert "oct_positive_application_readiness_required" in missing["gates"]["blockers"]

    stale = replace(
        _evidence(ProductFamily.CORPORATE_TAX),
        observed_at=NOW - timedelta(hours=2),
    )
    service, _ = _service()
    blocked = _plan(
        service,
        osr_spec=None,
        readiness_evidence=[stale],
    )
    assert "oct_readiness_evidence_stale" in blocked["gates"]["blockers"]

    wrong = replace(
        _evidence(ProductFamily.CORPORATE_TAX), product_entity_id="different-entity"
    )
    service, _ = _service()
    blocked = _plan(
        service,
        osr_spec=None,
        readiness_evidence=[wrong],
    )
    assert "oct_readiness_entity_mismatch" in blocked["gates"]["blockers"]


def test_route_scope_feature_permissions_and_adapter_readiness_fail_closed():
    service, _ = _service(
        permissions=Permissions(machine=()), readiness=Readiness(feature="not_ready")
    )
    blocked = _plan(service)
    assert blocked["state"] == "blocked"
    assert any("machine_permission_missing" in item for item in blocked["gates"]["blockers"])
    assert "statutory_reporting_feature_readiness_not_ready" in blocked["gates"]["blockers"]
    assert "corporate_tax_feature_readiness_not_ready" in blocked["gates"]["blockers"]

    config = _config()
    routes = dict(config.product_routes)
    routes.pop(ProductFamily.STATUTORY_REPORTING)
    service, _ = _service(config=replace(config, product_routes=routes))
    blocked = _plan(
        service,
        oct_spec=None,
        readiness_evidence=[_evidence(ProductFamily.STATUTORY_REPORTING)],
    )
    assert "statutory_reporting_explicit_route_required" in blocked["gates"]["blockers"]

    service, _ = _service(osr=OsrCapability(ready=False))
    blocked = _plan(service)
    assert "osr_period_setup_disabled" in blocked["gates"]["blockers"]


def test_failed_osr_readback_stops_oct_and_records_partial_write():
    osr = OsrCapability(completion=False)
    oct_capability = OctCapability()
    service, _ = _service(osr=osr, oct=oct_capability)
    plan = _plan(service)
    ticket = service.authorize(
        AuthenticatedPrincipal(SUBJECT), plan["planId"], _approval(plan)
    )

    outcome = service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])

    assert outcome["state"] == "verification_failed"
    assert outcome["externalWritesAttempted"] == 1
    assert outcome["stages"] == []
    assert oct_capability.calls == []
    with pytest.raises(ProductSetupError, match="unknown or consumed"):
        service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])


def test_execution_blocks_when_product_route_moves_away_from_readiness_tenant():
    original = _config()
    moved_tenant = OneSourceTenant("moved", "Moved", "Moved", Region.EMEA)
    moved_route = ProductRoute(
        ProductFamily.STATUTORY_REPORTING,
        "moved",
        client_manager_support=ClientManagerSupport.SUPPORTED,
        discovery_mode=DiscoveryMode.NATIVE,
        platform_entities_enabled=True,
        feature_readiness_status=FeatureReadinessStatus.RUNTIME_VALIDATION_REQUIRED,
    )
    moved_connection = ConnectionTestRecord(
        "onesource_tenant", "moved", "2026-08-24T11:45:00Z", "connected", True
    )
    holder = {"config": original}
    osr = OsrCapability()
    service = GovernedOneSourceProductSetup(
        config_for_workspace=lambda workspace_id: holder["config"],
        authorizer=HostAuthorizer(Permissions()),
        readiness=Readiness(),
        osr=osr,
        oct=OctCapability(),
        clock=lambda: NOW,
    )
    plan = _plan(
        service,
        oct_spec=None,
        readiness_evidence=[_evidence(ProductFamily.STATUTORY_REPORTING)],
    )
    ticket = service.authorize(
        AuthenticatedPrincipal(SUBJECT), plan["planId"], _approval(plan)
    )
    holder["config"] = replace(
        original,
        tenants={**original.tenants, "moved": moved_tenant},
        product_routes={
            **original.product_routes,
            ProductFamily.STATUTORY_REPORTING: moved_route,
        },
        connection_tests={
            **original.connection_tests,
            moved_connection.key: moved_connection,
        },
    )

    outcome = service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])

    assert outcome["state"] == "blocked_at_execution"
    assert "osr_readiness_tenant_mismatch" in outcome["blockers"]
    assert outcome["externalWritesAttempted"] == 0
    assert osr.calls == []


def test_failed_oct_readback_is_never_reported_as_success():
    oct_capability = OctCapability(matching=False)
    service, _ = _service(oct=oct_capability)
    plan = _plan(
        service,
        osr_spec=None,
        readiness_evidence=[_evidence(ProductFamily.CORPORATE_TAX)],
    )
    ticket = service.authorize(
        AuthenticatedPrincipal(SUBJECT), plan["planId"], _approval(plan)
    )

    outcome = service.execute(AuthenticatedPrincipal(SUBJECT), ticket["ticketId"])

    assert outcome["state"] == "verification_failed"
    assert outcome["externalWritesAttempted"] == 1
    assert outcome["allReadbacksPassed"] is False


def test_scope_approval_and_specs_are_fail_closed_and_secret_safe():
    service, _ = _service()
    plan = _plan(service)
    with pytest.raises(ProductSetupError, match="scope mismatch"):
        service.authorize(
            AuthenticatedPrincipal(SUBJECT),
            plan["planId"],
            replace(_approval(plan), scope_digest="0" * 64),
        )

    service, _ = _service()
    unsafe = {**_osr_spec(), "access_token": "unsafe"}
    with pytest.raises(ProductSetupError, match="invalid OSR setup specification"):
        _plan(service, osr_spec=unsafe, oct_spec=None)

    service, _ = _service()
    wrong_oct = _oct_spec()
    wrong_oct["returns"] = [
        {**wrong_oct["returns"][0], "entity_id": "another-entity"}
    ]
    with pytest.raises(ProductSetupError, match="ready entity is absent"):
        _plan(service, osr_spec=None, oct_spec=wrong_oct)


def test_product_setup_action_identity_is_stable():
    assert PRODUCT_SETUP_ACTION_ID == "onesource.firm.product_setup.provision"
