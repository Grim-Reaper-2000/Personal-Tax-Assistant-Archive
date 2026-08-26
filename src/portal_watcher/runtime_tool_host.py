"""Runtime-aware binding between the canonical tool library and WebsiteHost."""
from __future__ import annotations

from typing import Any, Mapping

from .canonical_tool_executor import (
    CanonicalToolExecutionError,
    CanonicalToolExecutor,
)


def attach_canonical_tool_executor(host: Any, executor: CanonicalToolExecutor) -> Any:
    """Attach one executor and replace static catalogue posture with live readiness.

    The base host still owns authentication, CSRF, context collection, audit
    recording, and the `/api/tools/run` endpoint. This adapter changes only the
    final runtime readiness decision for a read-only primitive.
    """

    host.canonical_tool_executor = executor
    base_resolver = host._resolve_tool

    def resolve_tool(
        workspace: Mapping[str, Any] | None,
        operation: Mapping[str, Any],
        browser_context: Mapping[str, Any],
    ) -> dict[str, Any]:
        result = dict(base_resolver(workspace, operation, browser_context))
        if result.get("missingContext"):
            return result
        try:
            readiness = executor.resolve_readiness(
                principal_subject="runtime-readiness",
                workspace=workspace,
                tool=operation,
                context=result.get("resolvedContext") or {},
            )
        except CanonicalToolExecutionError as error:
            result.update(
                {
                    "state": "blocked",
                    "outcome": "execution_blocked",
                    "canExecute": False,
                    "blocker": error.code,
                    "runtimeReadiness": {
                        "provider": None,
                        "runnable": False,
                        "blockers": [error.code],
                    },
                    "message": (
                        "The canonical operation is catalogued, but no compatible "
                        "live read executor is registered for this tool."
                    ),
                }
            )
            result["canonicalApiCall"] = {
                **dict(result.get("canonicalApiCall") or {}),
                "runnable": False,
            }
            return result

        blockers = list(readiness.get("blockers") or ())
        runnable = bool(readiness.get("runnable")) and not blockers
        result.update(
            {
                "state": str(readiness.get("status") or ("read_only" if runnable else "blocked")),
                "accessMode": "read_only",
                "outcome": "ready_to_execute" if runnable else "execution_blocked",
                "canExecute": runnable,
                "blocker": blockers[0] if blockers else None,
                "runtimeReadiness": readiness,
                "message": (
                    "The registered read-only executor resolved the live connection "
                    "and canonical operation. Running this tool cannot perform a write."
                    if runnable
                    else "The read executor is installed, but the exact connection or "
                    "canonical-runtime prerequisite shown below is not ready."
                ),
            }
        )
        result["canonicalApiCall"] = {
            **dict(result.get("canonicalApiCall") or {}),
            "runnable": runnable,
            "provider": readiness.get("provider"),
        }
        return result

    host._resolve_tool = resolve_tool
    return host
