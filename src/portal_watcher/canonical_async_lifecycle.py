"""Fail-closed canonical asynchronous lifecycle binding analysis.

The canonical capability registry may prove that an operation starts an
asynchronous job. It does not, by itself, prove which operation polls that job,
how a job identifier is transferred, which states are terminal, or which fresh
read independently verifies a mutation. This module accepts only explicit
bindings and never infers lifecycle relationships from names, paths, or API
neighbourhoods.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from typing import Any, Iterable, Mapping


ASYNC_LIFECYCLE_SCHEMA_VERSION = 1
ASYNC_LIFECYCLE_CONTRACT = "agent_josh_canonical_async_lifecycle_v1"
_SAFE_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class AsyncLifecycleValidationError(ValueError):
    """Raised when the canonical registry or an explicit binding is unsafe."""


def compile_async_lifecycle_registry(
    capability_registry: Mapping[str, Any],
    bindings: Iterable[Mapping[str, Any]] = (),
    *,
    product: str | None = None,
) -> dict[str, Any]:
    """Compile explicit async lifecycle bindings without creating execution authority.

    A complete binding proves only the lifecycle relationship. A deployment must
    still install a governed executor, resolve the live route and permissions,
    obtain any required exact-scope approval, and independently verify success.
    """

    raw_operations = list(capability_registry.get("operations") or ())
    if any(not isinstance(item, Mapping) for item in raw_operations):
        raise AsyncLifecycleValidationError(
            "canonical registry operations must be objects"
        )
    operations = [dict(item) for item in raw_operations]
    by_id = _operation_map(operations)
    raw_bindings = list(bindings)
    if any(not isinstance(item, Mapping) for item in raw_bindings):
        raise AsyncLifecycleValidationError(
            "async lifecycle binding must be an object"
        )
    binding_rows = [dict(item) for item in raw_bindings]
    validated = _validated_bindings(binding_rows, by_id)

    seeds = [
        operation
        for operation in operations
        if _async(operation)
        and (
            product is None
            or product in {str(value) for value in operation.get("products") or ()}
        )
    ]
    items = [
        _lifecycle_item(
            operation,
            validated.get(str(operation.get("capabilityId"))),
            by_id,
        )
        for operation in seeds
    ]
    items.sort(
        key=lambda item: (
            str((item.get("submit") or {}).get("catalogue") or ""),
            str((item.get("submit") or {}).get("api") or ""),
            str((item.get("submit") or {}).get("path") or ""),
            str(item.get("submitOperationId") or ""),
        )
    )

    complete = sum(
        bool((item.get("bindingPosture") or {}).get("complete"))
        for item in items
    )
    explicit = sum(
        bool((item.get("binding") or {}).get("explicit"))
        for item in items
    )
    source_digest = hashlib.sha256(
        _canonical_json(capability_registry).encode("utf-8")
    ).hexdigest()
    binding_digest = hashlib.sha256(
        _canonical_json(binding_rows).encode("utf-8")
    ).hexdigest()
    return {
        "schemaVersion": ASYNC_LIFECYCLE_SCHEMA_VERSION,
        "contract": ASYNC_LIFECYCLE_CONTRACT,
        "authority": (
            "committed_canonical_capability_registry_plus_explicit_binding_overlay"
        ),
        "relationshipsInferred": False,
        "liveExecutionAuthorityCreated": False,
        "productFilter": product,
        "derivation": {
            "sourceCapabilityRegistryCanonicalSha256": source_digest,
            "bindingOverlayCanonicalSha256": binding_digest,
        },
        "summary": {
            "asyncSubmitOperationCount": len(items),
            "explicitBindingCount": explicit,
            "completeBindingCount": complete,
            "blockedBindingCount": len(items) - complete,
            "unboundAsyncSubmitOperationCount": len(items) - explicit,
        },
        "items": items,
    }


def _operation_map(
    operations: Iterable[Mapping[str, Any]],
) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for operation in operations:
        capability_id = str(operation.get("capabilityId") or "")
        if not capability_id:
            raise AsyncLifecycleValidationError(
                "canonical operation is missing a capability ID"
            )
        if capability_id in result:
            raise AsyncLifecycleValidationError(
                f"canonical registry contains duplicate capability ID: {capability_id}"
            )
        result[capability_id] = operation
    return result


def _validated_bindings(
    rows: Iterable[Mapping[str, Any]],
    by_id: Mapping[str, Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for raw in rows:
        row = dict(raw)
        submit_id = str(row.get("submitOperationId") or "")
        if not submit_id or submit_id not in by_id:
            raise AsyncLifecycleValidationError(
                f"async binding references unknown submit operation: {submit_id}"
            )
        if submit_id in result:
            raise AsyncLifecycleValidationError(
                f"duplicate async lifecycle binding: {submit_id}"
            )
        submit = by_id[submit_id]
        if not _async(submit):
            raise AsyncLifecycleValidationError(
                f"submit operation is not canonically asynchronous: {submit_id}"
            )

        for field in (
            "statusOperationId",
            "resultOperationId",
            "readbackOperationId",
        ):
            target_id = str(row.get(field) or "")
            if not target_id:
                continue
            target = by_id.get(target_id)
            if target is None:
                raise AsyncLifecycleValidationError(
                    f"{field} references unknown canonical operation: {target_id}"
                )
            _validate_safe_read_role(
                submit=submit,
                target=target,
                target_id=target_id,
                field=field,
            )

        status_id = str(row.get("statusOperationId") or "")
        result_id = str(row.get("resultOperationId") or "")
        readback_id = str(row.get("readbackOperationId") or "")
        if (
            _access(submit) != "read"
            and readback_id
            and readback_id in {status_id, result_id}
        ):
            raise AsyncLifecycleValidationError(
                "readbackOperationId must be independent of async status/result "
                f"operations: {submit_id}"
            )
        if row.get("jobId") is not None:
            if not isinstance(row.get("jobId"), Mapping):
                raise AsyncLifecycleValidationError(
                    f"jobId binding must be an object: {submit_id}"
                )
            _validate_job_id_binding(
                submit_id=submit_id,
                value=row["jobId"],
                status=by_id.get(status_id),
            )
        if row.get("terminalStates") is not None:
            if not isinstance(row.get("terminalStates"), Mapping):
                raise AsyncLifecycleValidationError(
                    f"terminalStates binding must be an object: {submit_id}"
                )
            _validate_terminal_states(submit_id, row["terminalStates"])
        for field in ("evidence", "notes"):
            if row.get(field) is None:
                continue
            values = row.get(field)
            if (
                not isinstance(values, list)
                or any(
                    not isinstance(item, str) or not item.strip()
                    for item in values
                )
            ):
                raise AsyncLifecycleValidationError(
                    f"binding {field} must be a list of non-empty strings: "
                    f"{submit_id}"
                )
        result[submit_id] = row
    return result


def _validate_safe_read_role(
    *,
    submit: Mapping[str, Any],
    target: Mapping[str, Any],
    target_id: str,
    field: str,
) -> None:
    if (
        str(target.get("method") or "").upper() not in _SAFE_READ_METHODS
        or _access(target) != "read"
        or _destructive(target)
    ):
        raise AsyncLifecycleValidationError(
            f"{field} must reference a non-destructive canonical read: {target_id}"
        )
    submit_products = {str(value) for value in submit.get("products") or ()}
    target_products = {str(value) for value in target.get("products") or ()}
    if (
        not submit_products
        or not target_products
        or not submit_products.intersection(target_products)
    ):
        raise AsyncLifecycleValidationError(
            f"{field} does not share a canonical product with submit operation: {target_id}"
        )


def _validate_job_id_binding(
    *,
    submit_id: str,
    value: Mapping[str, Any],
    status: Mapping[str, Any] | None,
) -> None:
    source = value.get("source")
    target = value.get("target")
    if not isinstance(source, Mapping) or not isinstance(target, Mapping):
        raise AsyncLifecycleValidationError(
            f"jobId binding requires source and target objects: {submit_id}"
        )
    _validate_response_selector(
        submit_id=submit_id,
        label="jobId source",
        value=source,
    )
    location = str(target.get("location") or "")
    name = str(target.get("name") or "")
    if location not in {"path", "query", "header"} or not name:
        raise AsyncLifecycleValidationError(
            f"jobId target must name a path, query, or header parameter: {submit_id}"
        )
    if status is None:
        return
    parameters = [
        item
        for item in status.get("parameters") or ()
        if isinstance(item, Mapping)
    ]
    if not any(
        str(item.get("in") or "").casefold() == location.casefold()
        and str(item.get("name") or "").casefold() == name.casefold()
        for item in parameters
    ):
        raise AsyncLifecycleValidationError(
            f"jobId target is not documented by the status operation: {submit_id}"
        )


def _validate_terminal_states(
    submit_id: str,
    value: Mapping[str, Any],
) -> None:
    source = value.get("source")
    if not isinstance(source, Mapping):
        raise AsyncLifecycleValidationError(
            f"terminalStates requires a response source object: {submit_id}"
        )
    _validate_response_selector(
        submit_id=submit_id,
        label="terminal state source",
        value=source,
    )
    success = value.get("success")
    failure = value.get("failure")
    if not _non_empty_string_list(success) or not _non_empty_string_list(failure):
        raise AsyncLifecycleValidationError(
            f"terminalStates requires non-empty success and failure lists: {submit_id}"
        )
    overlap = {item.casefold() for item in success}.intersection(
        item.casefold() for item in failure
    )
    if overlap:
        raise AsyncLifecycleValidationError(
            f"terminal success and failure states overlap: {submit_id}"
        )


def _validate_response_selector(
    *,
    submit_id: str,
    label: str,
    value: Mapping[str, Any],
) -> None:
    location = str(value.get("location") or "")
    if location == "response_body":
        pointer = str(value.get("pointer") or "")
        if not pointer.startswith("/"):
            raise AsyncLifecycleValidationError(
                f"{label} body selector requires a JSON pointer: {submit_id}"
            )
        return
    if location == "response_header":
        if not str(value.get("name") or ""):
            raise AsyncLifecycleValidationError(
                f"{label} header selector requires a name: {submit_id}"
            )
        return
    raise AsyncLifecycleValidationError(
        f"{label} must select response_body or response_header: {submit_id}"
    )


def _non_empty_string_list(value: Any) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) and item.strip() for item in value)
    )


def _lifecycle_item(
    submit: Mapping[str, Any],
    binding: Mapping[str, Any] | None,
    by_id: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    submit_id = str(submit.get("capabilityId") or "")
    value = dict(binding or {})
    status_id = str(value.get("statusOperationId") or "")
    result_id = str(value.get("resultOperationId") or "")
    readback_id = str(value.get("readbackOperationId") or "")
    blockers = []
    if not status_id:
        blockers.append("async_status_operation_binding_missing")
    if not value.get("jobId"):
        blockers.append("async_job_id_binding_missing")
    if not value.get("terminalStates"):
        blockers.append("async_terminal_state_contract_missing")
    if _access(submit) != "read" and not readback_id:
        blockers.append("async_independent_readback_operation_binding_missing")
    if not value.get("evidence"):
        blockers.append("async_binding_evidence_missing")

    explicit = binding is not None
    complete = not blockers
    return {
        "submitOperationId": submit_id,
        "submit": _operation_reference(submit),
        "binding": {
            "explicit": explicit,
            "statusOperationId": status_id or None,
            "statusOperation": (
                _operation_reference(by_id[status_id]) if status_id else None
            ),
            "resultOperationId": result_id or None,
            "resultOperation": (
                _operation_reference(by_id[result_id]) if result_id else None
            ),
            "readbackOperationId": readback_id or None,
            "readbackOperation": (
                _operation_reference(by_id[readback_id]) if readback_id else None
            ),
            "jobId": deepcopy(value.get("jobId")),
            "terminalStates": deepcopy(value.get("terminalStates")),
            "evidence": list(value.get("evidence") or ()),
            "notes": list(value.get("notes") or ()),
        },
        "bindingPosture": {
            "status": "binding_complete" if complete else "blocked",
            "complete": complete,
            "runnable": False,
            "blockers": blockers,
            "relationshipsInferred": False,
            "liveExecutionAuthorityCreated": False,
            "nextRuntimeGate": (
                "registered_governed_async_executor_required"
                if complete
                else "explicit_canonical_lifecycle_binding_required"
            ),
        },
    }


def _operation_reference(operation: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "capabilityId": operation.get("capabilityId"),
        "products": list(operation.get("products") or ()),
        "catalogue": (operation.get("catalogue") or {}).get("title"),
        "api": (operation.get("api") or {}).get("title"),
        "apiVersion": (operation.get("api") or {}).get("version"),
        "method": operation.get("method"),
        "path": operation.get("path"),
        "operationId": operation.get("operationId"),
        "summary": operation.get("summary"),
        "access": _access(operation),
        "destructive": _destructive(operation),
        "asyncInferred": _async(operation),
    }


def _async(operation: Mapping[str, Any]) -> bool:
    indicator = (operation.get("indicators") or {}).get("asyncOrJob") or {}
    return bool(indicator.get("inferred"))


def _access(operation: Mapping[str, Any]) -> str:
    return str((operation.get("classification") or {}).get("readWrite") or "unknown")


def _destructive(operation: Mapping[str, Any]) -> bool:
    return bool((operation.get("classification") or {}).get("destructive"))


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
