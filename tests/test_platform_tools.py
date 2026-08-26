from __future__ import annotations

import json

from src.portal_watcher.capability_reconciliation import reconcile_platform_actions
from src.portal_watcher.platform_tools import build_tool_catalogue


def _op(capability_id, method, path, operation_id, *, api_title, summary):
    return {
        "capabilityId": capability_id,
        "products": ["ONESOURCE Administration"],
        "catalogue": {"title": api_title},
        "api": {"title": api_title, "version": "1"},
        "provenance": {"specKey": "synthetic", "sha256": "abc", "referenceId": "ref"},
        "operationId": operation_id,
        "method": method,
        "path": path,
        "summary": summary,
        "description": summary,
        "classification": {
            "readWrite": "read" if method == "GET" else "write",
            "destructive": False,
        },
        "review": {"needed": False},
        "deprecated": False,
    }


def _source(*ops):
    return {"schemaVersion": 1, "operations": list(ops)}


def _catalogue(source, **kwargs):
    return build_tool_catalogue(reconcile_platform_actions(source), source, **kwargs)


def _tool(catalogue, action_id):
    return next(item for item in catalogue["tools"] if item["actionId"] == action_id)


def test_server_catalogue_exposes_all_business_fields_without_raw_routes():
    source = _source(
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity",
            api_title="Entities API", summary="Get entity")
    )
    catalogue = _catalogue(source)
    assert catalogue["owner"] == "server"
    assert catalogue["canonicalActionCount"] == 65
    assert catalogue["rawEndpointsExposed"] is False
    tool = _tool(catalogue, "platform.entities.get")
    assert {
        "actionId", "businessLabel", "purpose", "domain", "owner", "context",
        "permissions", "effect", "approval", "readback", "provenance", "maturity",
        "availability", "nextStep",
    }.issubset(tool)
    serialized = json.dumps(catalogue, sort_keys=True)
    assert "/entities/{entityId}" not in serialized
    assert '"method"' not in serialized
    assert tool["provenance"]["reconciliation"]["capabilityId"] == "entity-get"


def test_maturity_stages_remain_distinct_and_unconfigured_is_not_runnable():
    source = _source(
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity",
            api_title="Entities API", summary="Get entity")
    )
    catalogue = _catalogue(
        source,
        known_context={"tenant_id": "t", "entity_id": "e"},
        human_permissions=("platform.entities.read",),
    )
    tool = _tool(catalogue, "platform.entities.get")
    assert tool["maturity"] == {
        "declared": True,
        "implemented": True,
        "configured": False,
        "authorised": True,
        "contractExecutionReady": True,
        "executionReady": False,
        "liveValidated": False,
    }
    assert tool["nextStep"]["code"] == "configure_supported_adapter"


def test_human_and_machine_permission_requirements_cannot_substitute_for_each_other():
    source = _source()
    human_action = _tool(
        _catalogue(
            source,
            machine_permissions=("platform.entities.read",),
        ),
        "platform.entities.get",
    )
    assert human_action["permissions"]["human"]["complete"] is False
    assert human_action["permissions"]["machineApi"]["complete"] is True

    machine_action = _tool(
        _catalogue(
            source,
            human_permissions=("platform.api_permissions.read",),
        ),
        "platform.api_permissions.get_client",
    )
    assert machine_action["permissions"]["human"]["complete"] is True
    assert machine_action["permissions"]["machineApi"]["complete"] is False
    assert machine_action["maturity"]["authorised"] is False


def test_missing_discoverable_context_enters_resolver_flow():
    source = _source(
        _op("entity-get", "GET", "/entities/{entityId}", "getEntity",
            api_title="Entities API", summary="Get entity")
    )
    tool = _tool(
        _catalogue(
            source,
            known_context={"tenant_id": "t"},
            human_permissions=("platform.entities.read",),
            configured_action_ids=("platform.entities.get",),
        ),
        "platform.entities.get",
    )
    assert tool["nextStep"]["code"] == "resolve_or_select_existing_context"
    entity_context = next(item for item in tool["context"] if item["key"] == "entity_id")
    assert entity_context["discoverable"] is True
    assert entity_context["resolved"] is False


def test_mutation_without_independent_readback_stays_unavailable():
    source = _source(
        _op("entity-update", "PATCH", "/entities/{entityId}", "updateEntity",
            api_title="Entities API", summary="Update entity")
    )
    tool = _tool(
        _catalogue(
            source,
            known_context={"tenant_id": "t", "entity_id": "e", "entity_patch": {"name": "x"}},
            human_permissions=("platform.entities.manage",),
            configured_action_ids=("platform.entities.update",),
        ),
        "platform.entities.update",
    )
    assert tool["maturity"]["contractExecutionReady"] is False
    assert tool["maturity"]["executionReady"] is False
    assert tool["readback"]["reconciled"] is False
    assert tool["nextStep"]["code"] == "reconcile_capability"

