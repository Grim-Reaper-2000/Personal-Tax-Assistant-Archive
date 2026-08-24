from datetime import UTC, datetime

from portal_watcher.configuration import (
    FeatureReadinessStatus,
    OneSourceTenant,
    ProductFamily,
    ProductRoute,
    Region,
    product_capability_validation,
)
from portal_watcher.onesource_readiness import BoundedOneSourceReadinessDiscovery


class Probe:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def probe(self, **kwargs):
        self.calls.append(dict(kwargs))
        return self.result


def test_live_probe_confirms_independent_entitlement_scope_and_feature_gates_and_is_cached():
    scope = "urn:tr:onesource:auth:api:corporatetax"
    probe = Probe({
        "succeeded": True,
        "capability_id": "tr-public:oct-readiness-read",
        "entitlement": "confirmed_available",
        "confirmed_scopes": [scope],
        "feature_readiness": "confirmed_ready",
        "read_only": True,
        "credentials_or_tokens_returned": False,
    })
    discovery = BoundedOneSourceReadinessDiscovery(
        {ProductFamily.CORPORATE_TAX: probe},
        clock=lambda: datetime(2026, 8, 24, 9, 30, tzinfo=UTC),
    )
    evidence = discovery.snapshot(
        workspace_id="workspace:firm",
        tenant_id="gxj",
        product=ProductFamily.CORPORATE_TAX,
        required_scopes=(scope,),
    )
    again = discovery.snapshot(
        workspace_id="workspace:firm",
        tenant_id="gxj",
        product=ProductFamily.CORPORATE_TAX,
        required_scopes=(scope,),
    )
    assert evidence == again
    assert len(probe.calls) == 1
    refreshed = discovery.snapshot(
        workspace_id="workspace:firm",
        tenant_id="gxj",
        product=ProductFamily.CORPORATE_TAX,
        required_scopes=(scope,),
        refresh=True,
    )
    assert refreshed == evidence
    assert len(probe.calls) == 2
    assert evidence["status"] == "succeeded"
    assert evidence["live"] is True
    assert evidence["credentials_or_tokens_returned"] is False
    assert evidence["evidence_id"].startswith("onesource-readiness:")

    validation = product_capability_validation(
        OneSourceTenant("gxj", "GXJ", "GXJ", Region.EMEA),
        ProductRoute(
            ProductFamily.CORPORATE_TAX,
            "gxj",
            feature_readiness_status=FeatureReadinessStatus.RUNTIME_VALIDATION_REQUIRED,
        ),
        explicit_workspace_route=True,
        live_discovery=evidence,
    )
    assert validation["prerequisites_ready"] is True
    assert validation["tenant_availability"]["source"] == "live_capability_probe"
    assert validation["oauth_scopes"]["status"] == "confirmed_by_live_probe"
    assert validation["feature_readiness"]["source"] == "live_capability_probe"
    assert validation["live_discovery"]["valid"] is True


def test_probe_cannot_return_credentials_extra_scopes_or_cross_product_evidence():
    required = "urn:tr:onesource:auth:api:corporatetax"
    probe = Probe({
        "succeeded": True,
        "capability_id": "tr-public:unsafe",
        "entitlement": "confirmed_available",
        "confirmed_scopes": ["urn:tr:onesource:auth:api:statutory-reporting"],
        "feature_readiness": "confirmed_ready",
        "read_only": True,
        "credentials_or_tokens_returned": True,
    })
    evidence = BoundedOneSourceReadinessDiscovery(
        {ProductFamily.CORPORATE_TAX: probe}
    ).snapshot(
        workspace_id="workspace:firm",
        tenant_id="gxj",
        product=ProductFamily.CORPORATE_TAX,
        required_scopes=(required,),
    )
    assert evidence["status"] == "failed"
    assert evidence["live"] is False
    assert evidence["evidence_id"] is None
    assert evidence["credentials_or_tokens_returned"] is False


def test_unsupported_product_remains_unknown_and_never_borrows_another_probe():
    evidence = BoundedOneSourceReadinessDiscovery({}).snapshot(
        workspace_id="workspace:firm",
        tenant_id="gxj",
        product=ProductFamily.CORPORATE_TAX,
        required_scopes=("urn:tr:onesource:auth:api:corporatetax",),
    )
    assert evidence["status"] == "not_supported"
    assert evidence["blocker"] == "product_probe_not_supported"
    assert evidence["entitlement"] == "unknown"
    assert evidence["feature_readiness"] == "unknown"
