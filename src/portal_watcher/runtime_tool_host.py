"""Runtime-aware binding between the canonical tool library and WebsiteHost."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from .canonical_tool_executor import (
    CanonicalToolExecutionError,
    CanonicalToolExecutor,
)


RUNTIME_TOOL_LIBRARY_CONTRACT = "agent_josh_runtime_tool_library_v1"


def attach_canonical_tool_executor(host: Any, executor: CanonicalToolExecutor) -> Any:
    """Attach one executor and replace static catalogue posture with live readiness.

    The base host still owns authentication, CSRF, context collection, audit
    recording, and the ``/api/tools/run`` endpoint. This adapter changes only
    the final runtime readiness decision for a primitive and enriches the
    product-library projection with truthful executor state.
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
                "state": str(
                    readiness.get("status")
                    or ("read_only" if runnable else "blocked")
                ),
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
    _attach_runtime_library_projection(host, executor)
    return host


def _attach_runtime_library_projection(host: Any, executor: CanonicalToolExecutor) -> None:
    library = getattr(host, "product_library", None)
    base_projection = getattr(library, "projection", None)
    if library is None or not callable(base_projection):
        return

    def projection(*args: Any, **kwargs: Any) -> dict[str, Any]:
        value = base_projection(*args, **kwargs)
        if not isinstance(value, Mapping):
            return value
        return runtime_library_projection(value, executor)

    library.projection = projection


def runtime_library_projection(
    projection: Mapping[str, Any], executor: CanonicalToolExecutor
) -> dict[str, Any]:
    """Overlay environment readiness without altering canonical provenance.

    ``runnableCount`` means executable immediately without a further business
    choice. A registered adapter that still needs client/entity/body context is
    counted separately as ``needsContextCount``.
    """

    result = deepcopy(dict(projection))
    tools = result.get("tools")
    if not isinstance(tools, Mapping):
        return result
    items = [item for item in tools.get("items") or () if isinstance(item, Mapping)]
    cache: dict[tuple[Any, ...], dict[str, Any]] = {}
    per_product: dict[str, dict[str, int]] = {}

    for raw in items:
        item = raw
        required = [
            str(value.get("name"))
            for value in item.get("requiredContext") or ()
            if isinstance(value, Mapping) and value.get("name")
        ]
        signature = _runtime_signature(item)
        if signature not in cache:
            cache[signature] = _evaluate_readiness(executor, item)
        readiness = deepcopy(cache[signature])
        state = _runtime_state(readiness, required)
        blockers = [str(value) for value in readiness.get("blockers") or () if value]
        if state == "needs_context":
            blockers = list(dict.fromkeys([*blockers, "required_context_missing"]))
        runnable = state == "runnable"
        item["catalogueExecutionPosture"] = deepcopy(
            item.get("executionPosture") or {}
        )
        item["runtimeExecution"] = {
            **readiness,
            "contract": RUNTIME_TOOL_LIBRARY_CONTRACT,
            "state": state,
            "runnable": runnable,
            "requiredContext": required,
            "blockers": blockers,
            "truthBasis": "registered_executor_runtime_readiness",
        }
        item["runnable"] = runnable
        item["status"] = state
        item["blockers"] = blockers

        product = str(item.get("product") or item.get("application") or "Unclassified")
        row = per_product.setdefault(
            product,
            {
                "runnable": 0,
                "needs_context": 0,
                "needs_setup": 0,
                "blocked": 0,
                "catalogued": 0,
                "adapter": 0,
            },
        )
        row[state] = row.get(state, 0) + 1
        if readiness.get("provider"):
            row["adapter"] += 1

    products = [
        item for item in tools.get("products") or () if isinstance(item, Mapping)
    ]
    for item in products:
        product = str(item.get("product") or "Unclassified")
        counts = per_product.get(product) or {
            "runnable": 0,
            "needs_context": 0,
            "needs_setup": 0,
            "blocked": 0,
            "catalogued": 0,
            "adapter": 0,
        }
        item["catalogueRunnableCount"] = item.get("runnableCount", 0)
        item["runnableCount"] = counts["runnable"]
        item["needsContextCount"] = counts["needs_context"]
        item["needsSetupCount"] = counts["needs_setup"]
        item["runtimeBlockedCount"] = counts["blocked"]
        item["cataloguedOnlyCount"] = counts["catalogued"]
        item["liveAdapterCount"] = counts["adapter"]
        item["runtimeEvaluated"] = True

    summary = tools.get("summary")
    if isinstance(summary, Mapping):
        summary["catalogueRunnableCount"] = summary.get("runnableCount", 0)
        summary["runnableCount"] = sum(row["runnable"] for row in per_product.values())
        summary["needsContextCount"] = sum(
            row["needs_context"] for row in per_product.values()
        )
        summary["needsSetupCount"] = sum(
            row["needs_setup"] for row in per_product.values()
        )
        summary["runtimeBlockedCount"] = sum(
            row["blocked"] for row in per_product.values()
        )
        summary["cataloguedOnlyCount"] = sum(
            row["catalogued"] for row in per_product.values()
        )
        summary["liveAdapterCount"] = sum(
            row["adapter"] for row in per_product.values()
        )
        summary["runtimeContract"] = RUNTIME_TOOL_LIBRARY_CONTRACT

    return result


def _evaluate_readiness(
    executor: CanonicalToolExecutor, item: Mapping[str, Any]
) -> dict[str, Any]:
    try:
        result = dict(
            executor.resolve_readiness(
                principal_subject="runtime-library",
                workspace=None,
                tool=item,
                context={},
            )
        )
        return {
            "provider": result.get("provider"),
            "readinessStatus": result.get("status"),
            "connectionReady": bool(result.get("runnable")),
            "blockers": list(result.get("blockers") or ()),
            "connection": deepcopy(result.get("connection") or {}),
            "runtimeEvidence": deepcopy(result.get("runtimeEvidence") or {}),
            "liveValidated": bool(result.get("liveValidated", False)),
        }
    except CanonicalToolExecutionError as error:
        return {
            "provider": None,
            "readinessStatus": "blocked",
            "connectionReady": False,
            "blockers": [error.code],
            "connection": {},
            "runtimeEvidence": {},
            "liveValidated": False,
        }


def _runtime_signature(item: Mapping[str, Any]) -> tuple[Any, ...]:
    """Return a cache key that preserves operation-specific provider support.

    Providers may intentionally support only selected operations within the same
    product/method/scope family. Omitting the operation identity lets an
    unsupported first operation incorrectly poison every sibling's readiness.
    """

    operation = item.get("canonicalOperation") or {}
    schema = item.get("requestSchema") or {}
    response = item.get("responseSchema") or {}
    return (
        item.get("id") or item.get("canonicalOperationId"),
        operation.get("path") or item.get("path"),
        item.get("application") or item.get("product"),
        operation.get("method") or item.get("method"),
        bool((item.get("classification") or {}).get("destructive")),
        (item.get("classification") or {}).get("access") or item.get("readWrite"),
        bool(schema.get("required")),
        tuple(sorted(str(value) for value in schema.get("contentTypes") or ())),
        bool(response.get("binaryOrFile")),
        tuple(sorted(str(value) for value in (item.get("oauth") or {}).get("scopes") or ())),
    )


def _runtime_state(readiness: Mapping[str, Any], required: list[str]) -> str:
    provider = readiness.get("provider")
    blockers = [str(value) for value in readiness.get("blockers") or () if value]
    if provider and (
        "required_context_missing" in blockers
        or (bool(readiness.get("connectionReady")) and bool(required))
    ):
        return "needs_context"
    if provider and bool(readiness.get("connectionReady")) and not blockers:
        return "runnable"
    if provider and blockers and all(_setup_blocker(value) for value in blockers):
        return "needs_setup"
    if provider:
        return "blocked"
    return "catalogued"


def _setup_blocker(value: str) -> bool:
    tokens = (
        "configuration_missing",
        "credentials_not_available",
        "credential_source",
        "oauth_token_not_available",
        "oauth_connection_not_ready",
        "oauth_authentication_failed",
        "region_invalid",
        "manifest_missing",
        "registry_missing",
        "scope_unresolved",
        "spec_resolution_failed",
        "route_not_verified",
        "entitlement_not_verified",
        "feature_not_verified",
        "permission_not_verified",
    )
    return any(token in value for token in tokens)
