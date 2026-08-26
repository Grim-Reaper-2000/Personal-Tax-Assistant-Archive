from __future__ import annotations

import pytest

from portal_watcher.canonical_async_lifecycle import (
    ASYNC_LIFECYCLE_CONTRACT,
    AsyncLifecycleValidationError,
    compile_async_lifecycle_registry,
)


def _operation(
    capability_id: str,
    *,
    method: str = "GET",
    path: str = "/jobs/{jobId}",
    product: str = "ONESOURCE Administration",
    async_job: bool = False,
    destructive: bool = False,
    parameters: list[dict] | None = None,
) -> dict:
    return {
        "capabilityId": capability_id,
        "products": [product],
        "catalogue": {"title": "Accounts API"},
        "api": {"title": "Common Accounts Service", "version": "1.0"},
        "operationId": capability_id.rsplit(":", 1)[-1],
        "method": method,
        "path": path,
        "summary": capability_id,
        "parameters": parameters or [],
        "classification": {
            "readWrite": "read" if method in {"GET", "HEAD", "OPTIONS"} else "write",
            "destructive": destructive,
        },
        "indicators": {
            "asyncOrJob": {"inferred": async_job},
            "binaryOrFileResponse": {"inferred": False},
        },
    }


def _registry(*operations: dict) -> dict:
    return {"schemaVersion": 1, "operations": list(operations)}


def _complete_binding() -> dict:
    return {
        "submitOperationId": "tr-public:submit",
        "statusOperationId": "tr-public:status",
        "resultOperationId": "tr-public:result",
        "readbackOperationId": "tr-public:readback",
        "jobId": {
            "source": {"location": "response_body", "pointer": "/id"},
            "target": {"location": "path", "name": "jobId"},
        },
        "terminalStates": {
            "source": {"location": "response_body", "pointer": "/status"},
            "success": ["Completed"],
            "failure": ["Failed", "Cancelled"],
        },
        "evidence": [
            "canonical submit response returns the job identifier",
            "canonical status response documents terminal states",
        ],
    }


def test_unbound_async_write_never_guesses_a_status_operation_from_neighbours():
    submit = _operation(
        "tr-public:submit",
        method="POST",
        path="/accounts/predictions/job",
        async_job=True,
    )
    plausible_neighbour = _operation(
        "tr-public:plausible-status",
        path="/jobs/{jobId}",
        parameters=[
            {
                "name": "jobId",
                "in": "path",
                "required": True,
                "type": "string",
            }
        ],
    )

    compiled = compile_async_lifecycle_registry(
        _registry(submit, plausible_neighbour),
        product="ONESOURCE Administration",
    )

    assert compiled["contract"] == ASYNC_LIFECYCLE_CONTRACT
    assert compiled["relationshipsInferred"] is False
    assert compiled["summary"] == {
        "asyncSubmitOperationCount": 1,
        "explicitBindingCount": 0,
        "completeBindingCount": 0,
        "blockedBindingCount": 1,
        "unboundAsyncSubmitOperationCount": 1,
    }
    item = compiled["items"][0]
    assert item["binding"]["statusOperationId"] is None
    assert item["bindingPosture"]["runnable"] is False
    assert item["bindingPosture"]["blockers"] == [
        "async_status_operation_binding_missing",
        "async_job_id_binding_missing",
        "async_terminal_state_contract_missing",
        "async_independent_readback_operation_binding_missing",
        "async_binding_evidence_missing",
    ]


def test_complete_explicit_binding_is_recorded_but_creates_no_live_authority():
    submit = _operation(
        "tr-public:submit",
        method="POST",
        path="/accounts/predictions/job",
        async_job=True,
    )
    status = _operation(
        "tr-public:status",
        path="/jobs/{jobId}",
        parameters=[
            {
                "name": "jobId",
                "in": "path",
                "required": True,
                "type": "string",
            }
        ],
    )
    result = _operation("tr-public:result", path="/jobs/{jobId}/result")
    readback = _operation("tr-public:readback", path="/accounts")

    compiled = compile_async_lifecycle_registry(
        _registry(submit, status, result, readback),
        [_complete_binding()],
        product="ONESOURCE Administration",
    )

    item = compiled["items"][0]
    assert compiled["summary"]["completeBindingCount"] == 1
    assert item["binding"]["explicit"] is True
    assert item["binding"]["statusOperation"]["method"] == "GET"
    assert item["binding"]["resultOperationId"] == "tr-public:result"
    assert item["binding"]["readbackOperationId"] == "tr-public:readback"
    assert item["bindingPosture"] == {
        "status": "binding_complete",
        "complete": True,
        "runnable": False,
        "blockers": [],
        "relationshipsInferred": False,
        "liveExecutionAuthorityCreated": False,
        "nextRuntimeGate": "registered_governed_async_executor_required",
    }
    assert compiled["liveExecutionAuthorityCreated"] is False


def test_read_only_async_operation_does_not_require_mutation_readback():
    submit = _operation(
        "tr-public:submit",
        method="GET",
        path="/reports/job",
        async_job=True,
    )
    status = _operation(
        "tr-public:status",
        path="/reports/jobs/{jobId}",
        parameters=[
            {"name": "jobId", "in": "path", "required": True, "type": "string"}
        ],
    )
    binding = _complete_binding()
    binding.pop("readbackOperationId")
    binding.pop("resultOperationId")

    item = compile_async_lifecycle_registry(
        _registry(submit, status),
        [binding],
    )["items"][0]

    assert item["bindingPosture"]["complete"] is True
    assert "async_independent_readback_operation_binding_missing" not in item[
        "bindingPosture"
    ]["blockers"]


@pytest.mark.parametrize(
    "status",
    [
        _operation(
            "tr-public:status",
            method="POST",
            path="/jobs/{jobId}",
            parameters=[
                {"name": "jobId", "in": "path", "required": True, "type": "string"}
            ],
        ),
        _operation(
            "tr-public:status",
            path="/jobs/{jobId}",
            product="ONESOURCE DataFlow",
            parameters=[
                {"name": "jobId", "in": "path", "required": True, "type": "string"}
            ],
        ),
    ],
)
def test_status_binding_must_be_a_safe_read_for_the_same_canonical_product(status):
    submit = _operation(
        "tr-public:submit",
        method="POST",
        path="/accounts/predictions/job",
        async_job=True,
    )
    binding = _complete_binding()
    binding.pop("resultOperationId")
    binding.pop("readbackOperationId")

    with pytest.raises(AsyncLifecycleValidationError):
        compile_async_lifecycle_registry(
            _registry(submit, status),
            [binding],
        )


def test_job_identifier_target_must_be_documented_by_status_operation():
    submit = _operation(
        "tr-public:submit",
        method="POST",
        path="/accounts/predictions/job",
        async_job=True,
    )
    status = _operation(
        "tr-public:status",
        path="/jobs/{differentId}",
        parameters=[
            {
                "name": "differentId",
                "in": "path",
                "required": True,
                "type": "string",
            }
        ],
    )
    binding = _complete_binding()
    binding.pop("resultOperationId")
    binding.pop("readbackOperationId")

    with pytest.raises(
        AsyncLifecycleValidationError,
        match="jobId target is not documented",
    ):
        compile_async_lifecycle_registry(
            _registry(submit, status),
            [binding],
        )


def test_binding_rejects_unknown_or_non_async_submit_operation():
    normal = _operation("tr-public:normal", method="POST", async_job=False)
    unknown = _complete_binding()
    unknown["submitOperationId"] = "tr-public:missing"

    with pytest.raises(
        AsyncLifecycleValidationError,
        match="unknown submit operation",
    ):
        compile_async_lifecycle_registry(_registry(normal), [unknown])

    not_async = _complete_binding()
    not_async["submitOperationId"] = "tr-public:normal"
    with pytest.raises(
        AsyncLifecycleValidationError,
        match="not canonically asynchronous",
    ):
        compile_async_lifecycle_registry(_registry(normal), [not_async])


def test_terminal_state_contract_rejects_overlapping_success_and_failure_states():
    submit = _operation(
        "tr-public:submit",
        method="POST",
        path="/accounts/predictions/job",
        async_job=True,
    )
    status = _operation(
        "tr-public:status",
        path="/jobs/{jobId}",
        parameters=[
            {"name": "jobId", "in": "path", "required": True, "type": "string"}
        ],
    )
    binding = _complete_binding()
    binding.pop("resultOperationId")
    binding.pop("readbackOperationId")
    binding["terminalStates"]["failure"].append("completed")

    with pytest.raises(
        AsyncLifecycleValidationError,
        match="states overlap",
    ):
        compile_async_lifecycle_registry(
            _registry(submit, status),
            [binding],
        )


def test_mutating_submit_requires_readback_independent_of_status_and_result():
    submit = _operation(
        "tr-public:submit",
        method="POST",
        path="/accounts/predictions/job",
        async_job=True,
    )
    status = _operation(
        "tr-public:status",
        path="/jobs/{jobId}",
        parameters=[
            {"name": "jobId", "in": "path", "required": True, "type": "string"}
        ],
    )
    binding = _complete_binding()
    binding.pop("resultOperationId")
    binding["readbackOperationId"] = "tr-public:status"

    with pytest.raises(
        AsyncLifecycleValidationError,
        match="must be independent",
    ):
        compile_async_lifecycle_registry(
            _registry(submit, status),
            [binding],
        )
