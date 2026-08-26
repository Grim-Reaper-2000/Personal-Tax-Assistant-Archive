from __future__ import annotations

from portal_watcher.runtime_tool_host import attach_canonical_tool_executor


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
