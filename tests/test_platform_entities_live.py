from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from portal_watcher.configuration import (
    AppConfig,
    ClientManagerSupport,
    ConnectionTestRecord,
    DiscoveryMode,
    JsonConfigStore,
    OneSourceTenant,
    PlatformOAuthMode,
    ProductFamily,
    ProductRoute,
    Region,
    SecretReference,
)
from portal_watcher import platform_entities_live as live


def _args(tmp_path: Path, tenant_id: str = "gfn"):
    return argparse.Namespace(
        config=tmp_path / "settings.json",
        tenant_id=tenant_id,
        principal_subject="deployment-validator",
        human_permission_evidenced=True,
        machine_permission_evidenced=True,
        evidence_output=tmp_path / "evidence.json",
    )


def _config(*, secret_ref=None, assertion_ref=None, mode=None):
    gxj = OneSourceTenant(
        id="gxj",
        label="GXJ",
        code="GXJ",
        region=Region.EMEA,
        client_id="consumer-key",
        client_secret_ref=secret_ref,
        client_assertion_ref=assertion_ref,
        platform_oauth_mode=mode,
        client_manager_enabled=True,
    )
    gfn = OneSourceTenant(
        id="gfn",
        label="GFN",
        code="GFN",
        region=Region.EMEA,
        client_id="gfn-consumer-key",
        client_secret_ref=secret_ref,
        client_assertion_ref=assertion_ref,
        platform_oauth_mode=mode,
        client_manager_enabled=False,
    )
    route = ProductRoute(
        product=ProductFamily.PLATFORM,
        tenant_id="gxj",
        fallback_tenant_ids=("gfn",),
        client_manager_support=ClientManagerSupport.SUPPORTED,
        discovery_mode=DiscoveryMode.CLIENT_MANAGER,
    )
    gxj_test = ConnectionTestRecord("onesource_tenant", "gxj", "2026-08-20T12:00:00Z", "connected", True)
    gfn_test = ConnectionTestRecord("onesource_tenant", "gfn", "2026-08-20T12:00:00Z", "connected", True)
    return AppConfig(
        tenants={"gxj": gxj, "gfn": gfn},
        product_routes={ProductFamily.PLATFORM: route},
        connection_tests={gxj_test.key: gxj_test, gfn_test.key: gfn_test},
    )


def test_missing_credential_reference_leaves_truthful_live_validation_required():
    with tempfile.TemporaryDirectory() as directory:
        args = _args(Path(directory))
        JsonConfigStore(args.config).save(_config())
        code, evidence = live.run_live_validation(args)
        assert code == 2
        assert evidence["state"] == "live_validation_required"
        assert evidence["blocker"] == "oauth_credential_reference_required"
        assert evidence["success"] is False
        assert evidence["liveValidated"] is False
        assert evidence["promotedActionIds"] == ["platform.entities.list"]
        assert evidence["containsSecretValues"] is False
        assert evidence["containsTokenValues"] is False


def test_success_records_only_bounded_evidence_for_exact_action():
    secret_ref = SecretReference("env", "PTA_PLATFORM_CLIENT_SECRET")
    token_calls = []

    class TokenProvider:
        def __init__(self, **kwargs):
            self.calls = []

        def configured(self, *, tenant):
            return True

        def configuration_blocker(self, *, tenant):
            return None

        def auth_mode(self, *, tenant):
            return tenant.platform_oauth_mode.value

        def access_token(self, *, tenant, scopes):
            self.calls.append((tenant.id, tuple(scopes)))
            token_calls.append((tenant.id, tuple(scopes)))
            return "server-access-token"

    class Vertical:
        def resolve_context(self, principal, **kwargs):
            assert kwargs == {"tenant_id": "gfn", "auto_select_client": True}
            return {
                "state": "ready",
                "context": {"tenant_id": "gfn", "client_manager_mode": "native"},
            }

        def plan(self, principal, **kwargs):
            assert kwargs["client_id"] is None
            assert kwargs["auto_select_client"] is True
            return {
                "state": "ready_to_authorize",
                "planId": "plan-1",
                "scope": {"digest": "scope-digest"},
            }

        def authorize(self, principal, plan_id):
            return {"state": "authorized", "ticketId": "ticket-1"}

        def execute(self, principal, ticket_id):
            activity.append({
                "actionId": "platform.entities.list",
                "containsCredentials": False,
                "containsResultValues": False,
            })
            return {
                "state": "succeeded",
                "success": True,
                "result": {"items": [{"id": "must-not-be-recorded"}], "transport": {"httpStatus": 200}},
                "verification": {"required": True, "attempted": True, "passed": True},
            }

    class Deployment:
        vertical_slice = Vertical()

    activity = None

    def build(*args, **kwargs):
        nonlocal activity
        activity = kwargs["activity_sink"]
        return Deployment()

    with tempfile.TemporaryDirectory() as directory:
        args = _args(Path(directory))
        JsonConfigStore(args.config).save(
            _config(secret_ref=secret_ref, mode=PlatformOAuthMode.CLIENT_SECRET)
        )
        with (
            patch.dict(os.environ, {"PTA_PLATFORM_CLIENT_SECRET": "synthetic-client-secret"}),
            patch.object(live, "OneSourceScopedTokenProvider", TokenProvider),
            patch.object(live, "build_platform_entities_deployment", build),
        ):
            code, evidence = live.run_live_validation(args)
        assert code == 0
        assert evidence["state"] == "live_validated"
        assert evidence["success"] is True
        assert evidence["liveValidated"] is True
        assert evidence["returnedItemCount"] == 1
        encoded = json.dumps(evidence)
        assert "must-not-be-recorded" not in encoded
        assert "server-access-token" not in encoded
        assert "synthetic-client-secret" not in encoded
        assert evidence["oauthAuthMode"] == "client_secret"
        assert evidence["clientManagerContext"] == {
            "routingMode": "native",
            "resolved": False,
            "clientIdAndNumberDistinct": False,
        }
        assert token_calls == [("gfn", ("urn:tr:onesource:auth:api:administration.entities",))]
        assert evidence["activity"]["containsCredentials"] is False


def test_gxj_live_route_uses_product_scope_and_keeps_client_context_for_headers():
    secret_ref = SecretReference("env", "PTA_PLATFORM_CLIENT_SECRET")
    token_calls = []

    class TokenProvider:
        def __init__(self, **kwargs):
            pass

        def configured(self, *, tenant):
            return True

        def configuration_blocker(self, *, tenant):
            return None

        def auth_mode(self, *, tenant):
            return tenant.platform_oauth_mode.value

        def access_token(self, *, tenant, scopes):
            token_calls.append((tenant.id, tuple(scopes)))
            return "server-access-token"

    class Vertical:
        def resolve_context(self, principal, **kwargs):
            assert kwargs == {"tenant_id": "gxj", "auto_select_client": True}
            return {
                "state": "ready",
                "context": {
                    "tenant_id": "gxj",
                    "client_manager_mode": "client_manager",
                    "client_id": "114",
                    "client_number": "GXJ-DEMO",
                },
            }

        def plan(self, principal, **kwargs):
            assert kwargs["client_id"] == "114"
            assert kwargs["auto_select_client"] is True
            return {
                "state": "ready_to_authorize",
                "planId": "plan-1",
                "scope": {"digest": "scope-digest"},
            }

        def authorize(self, principal, plan_id):
            return {"state": "authorized", "ticketId": "ticket-1"}

        def execute(self, principal, ticket_id):
            return {
                "state": "succeeded",
                "success": True,
                "result": {"items": [], "transport": {"httpStatus": 200}},
                "verification": {"required": True, "attempted": True, "passed": True},
            }

    class Deployment:
        vertical_slice = Vertical()

    with tempfile.TemporaryDirectory() as directory:
        args = _args(Path(directory), tenant_id="gxj")
        JsonConfigStore(args.config).save(
            _config(secret_ref=secret_ref, mode=PlatformOAuthMode.CLIENT_SECRET)
        )
        with (
            patch.dict(os.environ, {"PTA_PLATFORM_CLIENT_SECRET": "synthetic-client-secret"}),
            patch.object(live, "OneSourceScopedTokenProvider", TokenProvider),
            patch.object(live, "build_platform_entities_deployment", lambda *args, **kwargs: Deployment()),
        ):
            code, evidence = live.run_live_validation(args)

    assert code == 0
    assert token_calls == [(
        "gxj",
        ("urn:tr:onesource:auth:api:administration.entities",),
    )]
    assert evidence["clientManagerContext"] == {
        "routingMode": "client_manager",
        "resolved": True,
        "clientIdAndNumberDistinct": True,
    }


def test_execution_failure_records_only_safe_transport_metadata():
    secret_ref = SecretReference("env", "PTA_PLATFORM_CLIENT_SECRET")

    class TokenProvider:
        def __init__(self, **kwargs):
            pass

        def configured(self, *, tenant):
            return True

        def configuration_blocker(self, *, tenant):
            return None

        def auth_mode(self, *, tenant):
            return tenant.platform_oauth_mode.value

        def access_token(self, *, tenant, scopes):
            return "server-access-token"

    class EvidenceTransport:
        def evidence_fields(self):
            return {
                "requestReachedEntitiesApi": True,
                "httpStatus": 403,
                "responseClassification": "permission_or_context_rejected",
                "responseWasJson": True,
                "clientContextRequirementEvidenced": False,
            }

    transport = EvidenceTransport()

    class Vertical:
        def resolve_context(self, principal, **kwargs):
            return {
                "state": "ready",
                "context": {"tenant_id": "gfn", "client_manager_mode": "native"},
            }

        def plan(self, principal, **kwargs):
            return {
                "state": "ready_to_authorize",
                "planId": "plan-1",
                "scope": {"digest": "scope-digest"},
            }

        def authorize(self, principal, plan_id):
            return {"state": "authorized", "ticketId": "ticket-1"}

        def execute(self, principal, ticket_id):
            return {"state": "execution_failed", "success": False}

    class Deployment:
        vertical_slice = Vertical()

    def build(*args, **kwargs):
        assert kwargs["transport"] is transport
        return Deployment()

    with tempfile.TemporaryDirectory() as directory:
        args = _args(Path(directory))
        JsonConfigStore(args.config).save(
            _config(secret_ref=secret_ref, mode=PlatformOAuthMode.CLIENT_SECRET)
        )
        with (
            patch.dict(os.environ, {"PTA_PLATFORM_CLIENT_SECRET": "synthetic-client-secret"}),
            patch.object(live, "OneSourceScopedTokenProvider", TokenProvider),
            patch.object(live, "_LiveEvidencePlatformEntitiesTransport", lambda: transport),
            patch.object(live, "build_platform_entities_deployment", build),
        ):
            code, evidence = live.run_live_validation(args)

    assert code == 1
    assert evidence["state"] == "live_validation_failed"
    assert evidence["httpStatus"] == 403
    assert evidence["responseClassification"] == "permission_or_context_rejected"
    assert evidence["clientContextRequirementEvidenced"] is False
    encoded = json.dumps(evidence)
    assert "server-access-token" not in encoded
    assert "synthetic-client-secret" not in encoded


def test_invalid_scope_records_only_bounded_oauth_diagnostic():
    secret_ref = SecretReference("env", "PTA_PLATFORM_CLIENT_SECRET")

    class TokenProvider:
        def __init__(self, **kwargs):
            pass

        def configuration_blocker(self, *, tenant):
            return None

        def auth_mode(self, *, tenant):
            return tenant.platform_oauth_mode.value

        def access_token(self, *, tenant, scopes):
            raise live.PlatformOAuthError(
                "oauth_request_rejected",
                http_status=400,
                classification="invalid_scope",
            )

    class Vertical:
        def resolve_context(self, principal, **kwargs):
            return {
                "state": "ready",
                "context": {"tenant_id": "gfn", "client_manager_mode": "native"},
            }

        def plan(self, principal, **kwargs):
            return {
                "state": "ready_to_authorize",
                "planId": "plan-1",
                "scope": {"digest": "scope-digest"},
            }

        def authorize(self, principal, plan_id):
            return {"state": "authorized", "ticketId": "ticket-1"}

    class Deployment:
        vertical_slice = Vertical()

    with tempfile.TemporaryDirectory() as directory:
        args = _args(Path(directory))
        JsonConfigStore(args.config).save(
            _config(secret_ref=secret_ref, mode=PlatformOAuthMode.CLIENT_SECRET)
        )
        with (
            patch.dict(os.environ, {"PTA_PLATFORM_CLIENT_SECRET": "synthetic-client-secret"}),
            patch.object(live, "OneSourceScopedTokenProvider", TokenProvider),
            patch.object(live, "build_platform_entities_deployment", lambda *args, **kwargs: Deployment()),
        ):
            code, evidence = live.run_live_validation(args)

    assert code == 1
    assert evidence["blocker"] == "oauth_request_rejected"
    assert evidence["oauthError"] == {
        "httpStatus": 400,
        "classification": "invalid_scope",
        "detail": "One or more scopes provided in the request is invalid.",
    }
    encoded = json.dumps(evidence)
    assert "synthetic-client-secret" not in encoded
    assert "access_token" not in encoded


def test_local_encrypted_config_preserves_native_and_client_manager_routes():
    class CredentialStore:
        def __init__(self, tenant_id):
            self.tenant_id = tenant_id

        def load(self):
            return type(
                "Credentials",
                (),
                {
                    "tenant_id": self.tenant_id,
                    "client_id": "consumer-key",
                    "tenant_code": self.tenant_id.upper(),
                    "region": "EMEA",
                },
            )()

    with patch.object(live, "OneSourceCredentialStore", CredentialStore):
        native = live._local_encrypted_config("gfn", client_manager=False)
        managed = live._local_encrypted_config("gxj", client_manager=True)

    assert native.tenants["gfn"].client_manager_enabled is False
    assert native.product_routes[ProductFamily.PLATFORM].discovery_mode is DiscoveryMode.NATIVE
    assert managed.tenants["gxj"].client_manager_enabled is True
    assert managed.product_routes[ProductFamily.PLATFORM].discovery_mode is DiscoveryMode.CLIENT_MANAGER
    assert managed.tenants["gxj"].client_secret_ref == SecretReference(
        "credential_store", "agent-josh/onesource/gxj"
    )
