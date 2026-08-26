from __future__ import annotations

import pytest

from portal_watcher.schema_tool_runtime import (
    SCHEMA_TOOL_RUNTIME_CONTRACT,
    SchemaToolRuntime,
    SchemaToolRuntimeError,
)


class Library:
    def __init__(self, tools):
        self.tools = tools

    def projection(self):
        return {"tools": {"items": list(self.tools)}}


class Executor:
    def __init__(self):
        self.calls = []

    def resolve_readiness(self, **kwargs):
        return {
            "provider": "controlled.read.v1",
            "status": "read_only",
            "runnable": True,
            "blockers": [],
            "connection": {"configured": True},
            "runtimeEvidence": {"adapterInstalled": True},
            "liveValidated": True,
        }

    def execute(self, **kwargs):
        tool = kwargs["tool"]
        context = kwargs["context"]
        self.calls.append((tool["id"], dict(context)))
        if tool["id"] == "admin:clients:list":
            return {
                "result": {
                    "data": {
                        "items": [
                            {"id": "101", "name": "Acme Limited", "number": "ACME"},
                            {"id": "202", "name": "Beta Limited", "number": "BETA"},
                        ]
                    }
                }
            }
        return {
            "result": {
                "data": {
                    "id": context.get("id"),
                    "name": "Acme Limited",
                }
            }
        }


def tool(
    identifier,
    *,
    application="ONESOURCE Administration",
    method="GET",
    path="/clients",
    parameters=(),
    body_required=False,
):
    return {
        "id": identifier,
        "label": identifier.replace(":", " ").title(),
        "description": "Canonical operation used by the product form.",
        "application": application,
        "product": application,
        "method": method,
        "path": path,
        "readWrite": "read",
        "destructive": False,
        "classification": {"access": "read", "destructive": False},
        "canonicalOperation": {
            "method": method,
            "path": path,
            "apiTitle": application,
            "apiVersion": "1.0",
        },
        "requestSchema": {
            "parameters": list(parameters),
            "required": body_required,
            "present": body_required,
            "contentTypes": ["application/json"] if body_required else [],
            "schemaReferences": ["#/components/schemas/Search"] if body_required else [],
        },
        "responseSchema": {"binaryOrFile": False},
        "requiredContext": [],
    }


def runtime():
    clients = tool("admin:clients:list", path="/clients")
    detail = tool(
        "admin:clients:get",
        path="/clients/{id}",
        parameters=(
            {
                "name": "id",
                "in": "path",
                "required": True,
                "description": "Client identifier",
                "schema": {"type": "string"},
            },
        ),
    )
    return SchemaToolRuntime(
        executor=Executor(),
        product_library=Library([clients, detail]),
    ), clients, detail


def test_describe_turns_canonical_path_identifier_into_a_real_form_field():
    current, _, detail = runtime()

    result = current.describe(
        principal_subject="operator@example.test",
        workspace={"context": {"client": "Acme Limited"}},
        tool=detail,
        context={},
    )

    assert result["contract"] == SCHEMA_TOOL_RUNTIME_CONTRACT
    assert result["state"] == "needs_context"
    assert result["missingContext"] == ["id"]
    field = result["fields"][0]
    assert field["label"] == "Identifier"
    assert field["location"] == "path"
    assert field["optionKind"] == "client"
    assert field["optionSource"]["application"] == "ONESOURCE Administration"
    assert field["suggestedQuery"] == "Acme Limited"
    assert result["contextResolution"]["valuesInvented"] is False


def test_live_option_resolution_uses_another_canonical_read_operation():
    current, _, detail = runtime()

    result = current.options(
        principal_subject="operator@example.test",
        workspace={"context": {"client": "Acme Limited"}},
        tool=detail,
        field_name="id",
        context={},
        query="Acme",
    )

    assert result["state"] == "options_loaded"
    assert result["sourceCapabilityId"] == "admin:clients:list"
    assert result["writesAttempted"] == 0
    assert result["items"] == [
        {
            "value": "101",
            "label": "Acme Limited",
            "display": "Acme Limited · 101",
            "sourceApplication": "ONESOURCE Administration",
            "sourceLabel": "ONESOURCE clients",
            "provenance": "canonical_live_read",
        },
        {
            "value": "202",
            "label": "Beta Limited",
            "display": "Beta Limited · 202",
            "sourceApplication": "ONESOURCE Administration",
            "sourceLabel": "ONESOURCE clients",
            "provenance": "canonical_live_read",
        },
    ]
    assert current.executor.calls[0][0] == "admin:clients:list"


def test_run_uses_the_same_registered_executor_and_returns_the_result():
    current, _, detail = runtime()

    result = current.run(
        principal_subject="operator@example.test",
        workspace={"context": {}},
        tool=detail,
        context={"id": "101"},
    )

    assert result["state"] == "completed"
    assert result["success"] is True
    assert result["readOnly"] is True
    assert result["writesAttempted"] == 0
    assert result["result"]["result"]["data"]["id"] == "101"
    assert current.executor.calls[-1] == ("admin:clients:get", {"id": "101"})


def test_read_only_post_exposes_a_json_body_instead_of_hiding_the_payload():
    search = tool(
        "highq:search",
        application="HighQ",
        method="POST",
        path="/{version}/sites/{siteid}/search",
        body_required=True,
    )
    current = SchemaToolRuntime(
        executor=Executor(),
        product_library=Library([search]),
    )

    result = current.describe(
        principal_subject="operator@example.test",
        workspace={"context": {}},
        tool=search,
        context={},
    )

    assert result["state"] == "needs_context"
    body = next(field for field in result["fields"] if field["name"] == "request_body")
    assert body["required"] is True
    assert body["valueType"] == "json"
    assert body["schemaReferences"] == ["#/components/schemas/Search"]


def test_caller_cannot_supply_tokens_or_promote_a_write_to_the_schema_runner():
    current, _, detail = runtime()
    with pytest.raises(
        SchemaToolRuntimeError,
        match="caller_supplied_credentials_forbidden",
    ):
        current.describe(
            principal_subject="operator@example.test",
            workspace={"context": {}},
            tool=detail,
            context={"access_token": "never"},
        )

    write = dict(detail)
    write["method"] = "PATCH"
    write["canonicalOperation"] = {
        **detail["canonicalOperation"],
        "method": "PATCH",
    }
    write["readWrite"] = "write"
    write["classification"] = {"access": "write", "destructive": False}
    with pytest.raises(
        SchemaToolRuntimeError,
        match="schema_tool_operation_not_supported",
    ):
        current.describe(
            principal_subject="operator@example.test",
            workspace={"context": {}},
            tool=write,
            context={},
        )
