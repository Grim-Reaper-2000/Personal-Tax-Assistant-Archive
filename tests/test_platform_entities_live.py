from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from portal_watcher.configuration import (
    AppConfig,
    ConnectionTestRecord,
    JsonConfigStore,
    OneSourceTenant,
    PlatformOAuthMode,
    ProductFamily,
    ProductRoute,
    Region,
    SecretReference,
)
from portal_watcher import platform_entities_live as live


def _args(tmp_path: Path):
    return argparse.Namespace(
        config=tmp_path / "settings.json",
        tenant_id="gxj",
        principal_subject="deployment-validator",
        human_permission_evidenced=True,
        machine_permission_evidenced=True,
        client_id=None,
        client_number=None,
        evidence_output=tmp_path / "evidence.json",
    )


def _config(*, secret_ref=None, assertion_ref=None, mode=None):
    tenant = OneSourceTenant(
        id="gxj",
        label="GXJ",
        code="GXJ",
        region=Region.EMEA,
        client_id="consumer-key",
        client_secret_ref=secret_ref,
        client_assertion_ref=assertion_ref,
        platform_oauth_mode=mode,
    )
    route = ProductRoute(product=ProductFamily.PLATFORM, tenant_id="gxj")
    test = ConnectionTestRecord("onesource_tenant", "gxj", "2026-08-20T12:00:00Z", "connected", True)
    return AppConfig(
        tenants={"gxj": tenant},
        product_routes={ProductFamily.PLATFORM: route},
        connection_tests={test.key: test},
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


def test_client_context_must_be_supplied_as_an_explicit_pair():
    with tempfile.TemporaryDirectory() as directory:
        args = _args(Path(directory))
        args.client_id = 42
        JsonConfigStore(args.config).save(_config())
        code, evidence = live.run_live_validation(args)
        assert code == 2
        assert evidence["blocker"] == "client_context_pair_required"


def test_native_route_rejects_extraneous_client_manager_context():
    with tempfile.TemporaryDirectory() as directory:
        args = _args(Path(directory))
        args.client_id = 42
        args.client_number = "NORTHSTAR"
        JsonConfigStore(args.config).save(_config())
        code, evidence = live.run_live_validation(args)
        assert code == 2
        assert evidence["blocker"] == "client_context_not_allowed_for_native_route"


def test_success_records_only_bounded_evidence_for_exact_action():
    secret_ref = SecretReference("env", "PTA_PLATFORM_CLIENT_SECRET")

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
            return "server-access-token"

    class Vertical:
        def plan(self, principal, **kwargs):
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
        assert evidence["activity"]["containsCredentials"] is False
