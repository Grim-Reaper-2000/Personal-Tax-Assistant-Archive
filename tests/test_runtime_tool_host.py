from __future__ import annotations

from copy import deepcopy

from portal_watcher.canonical_tool_executor import CanonicalToolExecutionError
from portal_watcher.runtime_tool_host import (
    RUNTIME_TOOL_LIBRARY_CONTRACT,
    attach_canonical_tool_executor,
    runtime_library_projection,
)


class FakeHost:
    canonical_tool_executor = None

    @staticmethod
    def _resolve_tool(workspace, operation, browser_context):
        missing = ["userId"] if not browser_context.get("userId") else []
        return {
            "state": "read_only",
            "outcome": "context_incomplete" if missing else "execution_blocked",
            "canExecute": False,
            "blocker": "direct_canonical_operation_adapter_not_installed",
            "resolvedContext": dict(browser_context),
            "missingContext": missing,
            "canonicalApiCall": {"runnable": False},
            "message": "base",
        }


class FakeExecutor:
    def resolve_readiness(self, **kwargs):
        return {
            "provider": "fake.read.v1",
            "status": "read_only",
            "runnable": True,
            "blockers": [],
            "connection": {"configured": True},
            "runtimeEvidence": {"adapterInstalled": True},
        }


class FakeLibrary:
    def __init__(self, value):
        self.value = value

    def projection(self, *args, **kwargs):
        return deepcopy(self.value)


class HostWithLibrary(FakeHost):
    def __init__(self, value):
        self.product_library = FakeLibrary(value)


def _tool(
    identifier,
    *,
    product="ONESOURCE Administration",
    method="GET",
    path="/users",
    required=(),
):
    return {
        "id": identifier,
        "product": product,
        "application": product,
        "method": method,
        "readWrite": "read",
        "classification": {"access": "read", "destructive": False},
        "canonicalOperation": {"method": method, "path": path},
        "requiredContext": [{"name": value} for value in required],
        "requestSchema": {
            "required": "request_body" in required,
            "contentTypes": ["application/json"] if method == "POST" else [],
        },
        "responseSchema": {"binaryOrFile": False},
        "oauth": {"scopes": ["scope"]},
        "executionPosture": {"status": "read_only", "runnable": False},
        "runnable": False,
        "status": "read_only",
        "blockers": ["direct_canonical_operation_adapter_not_installed"],
    }


def _projection(items):
    products = sorted({item["product"] for item in items})
    return {
        "tools": {
            "summary": {"runnableCount": 0},
            "items": items,
            "products": [
                {
                    "product": product,
                    "runnableCount": 0,
                    "operationCount": sum(item["product"] == product for item in items),
                }
                for product in products
            ],
        }
    }


def test_runtime_binding_preserves_missing_context_before_connection_resolution():
    host = attach_canonical_tool_executor(FakeHost(), FakeExecutor())

    result = host._resolve_tool({}, {}, {})

    assert result["missingContext"] == ["userId"]
    assert result["canExecute"] is False


def test_runtime_binding_promotes_only_registered_live_readiness():
    host = attach_canonical_tool_executor(FakeHost(), FakeExecutor())

    result = host._resolve_tool({}, {}, {"userId": "7"})

    assert result["state"] == "read_only"
    assert result["canExecute"] is True
    assert result["blocker"] is None
    assert result["canonicalApiCall"]["provider"] == "fake.read.v1"


def test_runtime_projection_distinguishes_immediate_execution_from_context():
    value = _projection(
        [
            _tool("tool:list"),
            _tool("tool:detail", required=("userId",)),
            _tool("tool:search", method="POST", required=("request_body",)),
        ]
    )

    result = runtime_library_projection(value, FakeExecutor())
    items = {item["id"]: item for item in result["tools"]["items"]}
    product = result["tools"]["products"][0]

    assert items["tool:list"]["status"] == "runnable"
    assert items["tool:list"]["runnable"] is True
    assert items["tool:detail"]["status"] == "needs_context"
    assert items["tool:detail"]["runnable"] is False
    assert items["tool:search"]["status"] == "needs_context"
    assert product["runnableCount"] == 1
    assert product["needsContextCount"] == 2
    assert product["liveAdapterCount"] == 3
    assert result["tools"]["summary"]["runtimeContract"] == RUNTIME_TOOL_LIBRARY_CONTRACT


class SelectiveExecutor:
    def resolve_readiness(self, **kwargs):
        tool = kwargs["tool"]
        if tool["product"] == "ONESOURCE Corporate Tax":
            raise CanonicalToolExecutionError("canonical_read_provider_not_registered")
        if tool["id"] == "tool:setup":
            return {
                "provider": "admin.read",
                "status": "blocked",
                "runnable": False,
                "blockers": ["onesource_client_credentials_not_available"],
            }
        if tool["id"] == "tool:binary":
            return {
                "provider": "admin.read",
                "status": "blocked",
                "runnable": False,
                "blockers": ["binary_download_adapter_required"],
            }
        return {
            "provider": "admin.read",
            "status": "read_only",
            "runnable": True,
            "blockers": [],
        }


def test_runtime_projection_keeps_setup_blockers_and_catalogued_tools_truthful():
    setup = _tool("tool:setup")
    binary = _tool("tool:binary")
    binary["responseSchema"]["binaryOrFile"] = True
    oct_tool = _tool("tool:oct", product="ONESOURCE Corporate Tax")
    value = _projection([setup, binary, oct_tool])

    result = runtime_library_projection(value, SelectiveExecutor())
    items = {item["id"]: item for item in result["tools"]["items"]}

    assert items["tool:setup"]["status"] == "needs_setup"
    assert items["tool:binary"]["status"] == "blocked"
    assert items["tool:oct"]["status"] == "catalogued"
    assert items["tool:oct"]["runtimeExecution"]["provider"] is None


class PathSelectiveExecutor:
    def resolve_readiness(self, **kwargs):
        path = kwargs["tool"]["canonicalOperation"]["path"]
        if path != "/clients/{id}":
            raise CanonicalToolExecutionError("canonical_read_provider_not_registered")
        return {
            "provider": "admin.client-detail.read",
            "status": "read_only",
            "runnable": True,
            "blockers": [],
        }


def test_runtime_projection_does_not_cache_one_operations_provider_for_siblings():
    value = _projection(
        [
            _tool("tool:clients", path="/clients"),
            _tool(
                "tool:client-detail",
                path="/clients/{id}",
                required=("id",),
            ),
        ]
    )

    result = runtime_library_projection(value, PathSelectiveExecutor())
    items = {item["id"]: item for item in result["tools"]["items"]}

    assert items["tool:clients"]["status"] == "catalogued"
    assert items["tool:clients"]["runtimeExecution"]["provider"] is None
    assert items["tool:client-detail"]["status"] == "needs_context"
    assert (
        items["tool:client-detail"]["runtimeExecution"]["provider"]
        == "admin.client-detail.read"
    )


def test_attach_enriches_product_library_projection_without_mutating_source():
    value = _projection([_tool("tool:list")])
    host = attach_canonical_tool_executor(HostWithLibrary(value), FakeExecutor())

    first = host.product_library.projection()
    second = host.product_library.projection()

    assert first["tools"]["products"][0]["runnableCount"] == 1
    assert second == first
    assert value["tools"]["products"][0]["runnableCount"] == 0
