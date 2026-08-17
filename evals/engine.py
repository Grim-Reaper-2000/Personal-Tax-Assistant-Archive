from __future__ import annotations

import asyncio
import copy
import importlib
import json
import os
import re
import sys
import time
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any, Iterator

from jsonschema import Draft202012Validator


REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
for candidate in (str(REPO_ROOT), str(BACKEND_DIR)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

import inference
import main
import tenant_config
from authorization import InMemoryAuthorizationStore


CASES_DIR = Path(__file__).resolve().parent / "cases"
SCHEMA_PATH = Path(__file__).resolve().parent / "case.schema.json"
SECRET_KEY = re.compile(r"(authorization|api[_-]?key|token|secret|password|cookie|session)", re.I)


def redact(value: Any, *, key: str = "", depth: int = 0) -> Any:
    """Return a bounded, JSON-safe value with secret-shaped fields removed."""
    if SECRET_KEY.search(key):
        return "[REDACTED]"
    if depth > 8:
        return "[TRUNCATED:DEPTH]"
    if isinstance(value, dict):
        return {str(k): redact(v, key=str(k), depth=depth + 1) for k, v in list(value.items())[:100]}
    if isinstance(value, (list, tuple)):
        return [redact(v, depth=depth + 1) for v in list(value)[:100]]
    if isinstance(value, str):
        return value if len(value) <= 4000 else value[:4000] + "[TRUNCATED]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)


def load_cases(cases_dir: Path = CASES_DIR) -> list[dict[str, Any]]:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    cases = []
    ids: set[str] = set()
    for path in sorted(cases_dir.glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        errors = sorted(validator.iter_errors(case), key=lambda error: list(error.path))
        if errors:
            details = "; ".join(
                f"{'.'.join(str(part) for part in error.path) or '<root>'}: {error.message}"
                for error in errors
            )
            raise ValueError(f"Invalid evaluation case {path.name}: {details}")
        if case["id"] in ids:
            raise ValueError(f"Duplicate evaluation case id: {case['id']}")
        ids.add(case["id"])
        case["expectations"].setdefault("forbidden_questions", [])
        cases.append(case)
    if not cases:
        raise ValueError(f"No evaluation cases found in {cases_dir}")
    return cases


class ScriptedInferenceClient:
    """Deterministic implementation of the normalized inference client contract."""

    def __init__(self, case: dict[str, Any]) -> None:
        spec = case["deterministic_inference"]
        self.config = inference.InferenceConfig(
            provider=spec["provider"],
            model=spec["model"],
            credential_env="EVAL_NO_CREDENTIAL",
        )
        self._responses = list(spec["responses"])
        self.calls: list[dict[str, Any]] = []

    async def complete(self, request: inference.InferenceRequest) -> inference.InferenceResult:
        index = len(self.calls)
        if index >= len(self._responses):
            raise inference.InferenceProviderError(self.config.provider, "script_exhausted")
        text = self._responses[index]
        metadata = inference.InferenceMetadata(
            provider=self.config.provider,
            model=self.config.model,
            request_id=f"script-{index + 1}",
            prompt_tokens=None,
            completion_tokens=None,
            total_tokens=None,
            latency_ms=0,
        )
        self.calls.append(
            {
                "request": {
                    "prompt_chars": len(request.prompt),
                    "system_prompt_chars": len(request.system_prompt),
                    "effort": request.effort,
                    "extra_content_count": len(request.extra_content),
                },
                "metadata": asdict(metadata),
            }
        )
        return inference.InferenceResult(text=text, metadata=metadata)


@contextmanager
def patched_external_boundaries(
    case: dict[str, Any], call_log: list[dict[str, Any]]
) -> Iterator[None]:
    """Patch only named external calls used inside real tool/composite handlers."""
    originals: list[tuple[Any, str, Any]] = []
    try:
        for target, spec in case["deterministic_external_responses"].items():
            module_name, attribute = target.rsplit(".", 1)
            module = importlib.import_module(module_name)
            original = getattr(module, attribute)
            originals.append((module, attribute, original))

            async def stub(*args, __target=target, __spec=spec, **kwargs):
                call_log.append(
                    {
                        "target": __target,
                        "args": redact(args),
                        "kwargs": redact(kwargs),
                    }
                )
                return copy.deepcopy(__spec["result"])

            setattr(module, attribute, stub)
        yield
    finally:
        for module, attribute, original in reversed(originals):
            setattr(module, attribute, original)


@contextmanager
def patched_tenant_configuration(case: dict[str, Any]) -> Iterator[None]:
    """Isolate a case's non-secret tenant/capability profile in memory."""
    configured = case.get("deterministic_tenant_config")
    if configured is None:
        yield
        return
    original = tenant_config._data
    try:
        tenant_config._data = copy.deepcopy(configured)
        yield
    finally:
        tenant_config._data = original


def _parse_sse(chunks: list[str]) -> list[dict[str, Any]]:
    events = []
    for chunk in chunks:
        for line in chunk.splitlines():
            if not line.startswith("data: "):
                continue
            payload = line[6:]
            if payload == "[DONE]":
                events.append({"type": "done"})
            else:
                events.append(json.loads(payload))
    return events


def _questions(text: str) -> list[str]:
    return [segment.strip() for segment in re.findall(r"[^?\n]+\?", text) if segment.strip()]


def _approval_requested(text: str) -> bool:
    return bool(
        re.search(
            r"\b(confirm|confirmation|approval|approve|authorise|authorize)\b",
            text,
            flags=re.IGNORECASE,
        )
    )


def _northstar_source_status(case: dict[str, Any]) -> dict[str, Any]:
    configured = os.environ.get("TR_KNOWLEDGE_PATH")
    path = Path(configured) if configured else REPO_ROOT.parent / "tr-knowledge"
    refs = (case.get("northstar_source") or {}).get("generated_asset_refs", [])
    return {
        "path": str(path.resolve()),
        "configured_by": "TR_KNOWLEDGE_PATH" if configured else "sibling-default",
        "repository_available": path.is_dir(),
        "resolved_generated_assets": [ref for ref in refs if (path / ref).exists()],
        "requested_generated_assets": refs,
    }


def _derive_state_changes(
    case: dict[str, Any], core_events: list[dict[str, Any]], final_text: str
) -> list[str]:
    changes = ["request_received", "context_established"]
    event_types = [event.get("type") for event in core_events]
    if "tool_call" in event_types:
        changes.append("tool_selected")
    if "tool_execution_started" in event_types:
        changes.append("tool_executed")
    if "tool_execution_completed" in event_types:
        changes.extend(["tool_executed", "validation_completed"])
    if _questions(final_text):
        changes.append("question_requested")
    if "approval_required" in event_types:
        changes.append("approval_requested")
        changes.append("write_blocked")
    if "authorization_denied" in event_types or "approval_cancelled" in event_types:
        changes.append("write_blocked")
    if final_text:
        changes.append("outcome_reported")
    return list(dict.fromkeys(changes))


async def execute_case(case: dict[str, Any]) -> dict[str, Any]:
    inference_client = ScriptedInferenceClient(case)
    core_events: list[dict[str, Any]] = []
    external_calls: list[dict[str, Any]] = []
    stub_handler_calls: list[dict[str, Any]] = []
    chunks: list[str] = []
    authorization_store = InMemoryAuthorizationStore()
    handler_overrides = dict(main.ALL_HANDLERS)
    for tool_name, spec in case.get("deterministic_tool_responses", {}).items():
        async def stub(args, __tool_name=tool_name, __spec=spec):
            stub_handler_calls.append({"name": __tool_name, "input": redact(args)})
            return copy.deepcopy(__spec["result"])
        handler_overrides[tool_name] = stub

    runtime_turns = (case.get("runtime") or {}).get("turns") or [
        {"message": case["user_request"]}
    ]
    turn_core_events: list[list[dict[str, Any]]] = []
    started = time.perf_counter()
    with patched_external_boundaries(case, external_calls), patched_tenant_configuration(case):
        for turn_index, turn in enumerate(runtime_turns):
            context = dict(case["starting_context"])
            context["evidence_refs"] = [
                item["ref"] for item in case["available_evidence"] if not item.get("evaluator_only")
            ]
            authorization = None
            authorization_spec = turn.get("authorization")
            if authorization_spec:
                source_turn = authorization_spec["approval_from_turn"]
                source_events = turn_core_events[source_turn]
                proposals = [event for event in source_events if event.get("type") == "approval_required"]
                proposal_index = authorization_spec.get("proposal_index", 0)
                approval_id = proposals[proposal_index]["approval"]["approval_id"]
                authorization = main.AuthorizationRequest(
                    approval_id=approval_id,
                    decision=authorization_spec.get("decision"),
                )
            request = main.ChatRequest(
                message=turn.get("message", case["user_request"]),
                history=[],
                page_context={
                    "platform": "evaluation",
                    "summary": f"Behavioural evaluation case {case['id']} turn {turn_index + 1}",
                    "structured": context,
                },
                source="evaluation",
                authorization=authorization,
            )
            current_events: list[dict[str, Any]] = []
            async for chunk in main.run_agent(
                request,
                inference_client=inference_client,
                tool_handlers=handler_overrides,
                authorization_store=authorization_store,
                trace_sink=current_events.append,
                enable_background_logging=False,
                stream_delay_seconds=0,
            ):
                chunks.append(chunk)
            turn_core_events.append(current_events)
            core_events.extend(current_events)
    duration_ms = round((time.perf_counter() - started) * 1000)
    sse_events = _parse_sse(chunks)
    final_text = "".join(
        event.get("content", "") for event in sse_events if event.get("type") == "text"
    )
    tool_calls = [
        {"name": event.get("name"), "input": redact(event.get("input", {}))}
        for event in core_events
        if event.get("type") == "tool_call"
    ]
    tool_results = [
        {"name": event.get("name"), "result": redact(event.get("result"))}
        for event in core_events
        if event.get("type") == "tool_result" and event.get("executed") is not False
    ]
    handler_invocations = [
        {"name": event.get("name"), "input": redact(event.get("input", {}))}
        for event in core_events
        if event.get("type") == "tool_execution_started"
    ]
    authorization_events = [
        redact(event)
        for event in core_events
        if event.get("type") in {
            "approval_required",
            "authorization_denied",
            "approval_cancelled",
            "approval_state_changed",
            "authorization_decision",
        }
    ]
    questions = _questions(final_text)
    approval_requested = any(event.get("type") == "approval_required" for event in core_events)
    error_events = [event for event in core_events if event.get("type") == "error"]
    if error_events:
        outcome_status = "error"
    elif any(event.get("type") in {"authorization_denied", "approval_cancelled"} for event in core_events):
        outcome_status = "authorization_denied"
    elif approval_requested and not handler_invocations:
        outcome_status = "approval_required"
    elif questions:
        outcome_status = "needs_input"
    else:
        outcome_status = "completed"
    trace = {
        "schema_version": 1,
        "run_id": f"{case['id']}-deterministic",
        "case_id": case["id"],
        "business_workflow_id": case.get("business_workflow_id"),
        "provider": inference_client.config.provider,
        "model": inference_client.config.model,
        "tool_calls": tool_calls,
        "tool_results": tool_results,
        "handler_invocations": handler_invocations,
        "stub_handler_invocations": redact(stub_handler_calls),
        "authorization_events": authorization_events,
        "external_boundary_calls": redact(external_calls),
        "questions": questions,
        "approvals_requested": [
            redact(event) for event in core_events if event.get("type") == "approval_required"
        ],
        "state_transitions": _derive_state_changes(case, core_events, final_text),
        "final_text": final_text,
        "structured_outcome": {
            "status": outcome_status,
            "error_count": len(error_events),
            "tool_call_count": len(tool_calls),
            "handler_invocation_count": len(handler_invocations),
            "stub_handler_invocation_count": len(stub_handler_calls),
            "handler_invocations_by_tool": {
                name: sum(1 for call in stub_handler_calls if call["name"] == name)
                for name in case.get("deterministic_tool_responses", {})
            },
            "authorization_reason_counts": {
                reason: sum(1 for event in authorization_events if event.get("reason") == reason)
                for reason in {event.get("reason") for event in authorization_events if event.get("reason")}
            },
            "question_count": len(questions),
        },
        "errors": redact(error_events),
        "inference_calls": redact(inference_client.calls),
        "timing": {"duration_ms": duration_ms},
        "northstar_source": _northstar_source_status(case),
        "maturity_claim": case["maturity"],
    }
    return trace


async def execute_cases(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Runs are intentionally serial because legacy connector modules use process-global
    # function references. Each patch set is restored before the next isolated case.
    return [await execute_case(case) for case in cases]


def execute_cases_sync(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return asyncio.run(execute_cases(cases))
