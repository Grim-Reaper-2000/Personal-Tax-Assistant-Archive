"""Deterministic plan-only Josh boundary for the authenticated website.

This deliberately exposes the existing runtime planner without pretending that planning
is execution. It loads only committed clean-room registries and never performs live API
calls.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from .planner import build_runtime_plan


class WebsiteJoshError(ValueError):
    """Raised when the website cannot build a safe deterministic plan."""


class PlanOnlyJosh:
    """Cache committed planner evidence and build serializable, non-executing plans."""

    def __init__(self, repository_root: Path | None = None) -> None:
        root = (repository_root or Path(__file__).resolve().parents[2]).resolve()
        specs = root / "specs" / "tr-public-portal"
        self.planner_registry = self._read(specs / "runtime-planner" / "registry.json")
        self.workflow_registry = self._read(specs / "business-workflows" / "registry.json")
        self.semantic_review = self._read(specs / "semantic-review" / "review.json")

    def plan(
        self,
        request: str,
        *,
        known_context: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        text = str(request or "").strip()
        if not text:
            raise WebsiteJoshError("request is required")
        if len(text) > 12_000:
            raise WebsiteJoshError("request exceeds the website limit")
        context = dict(known_context or {})
        result = build_runtime_plan(
            text,
            planner_registry=self.planner_registry,
            workflow_registry=self.workflow_registry,
            semantic_review=self.semantic_review,
            known_context=context,
            approval_grants={},
        )
        return {
            "contract": "agent_josh_plan_only_v1",
            "request": text,
            "plan": result,
            "safety": {
                "liveExecutionEnabled": False,
                "noLiveApiCallsPerformed": True,
                "approvalGrantsAcceptedFromBrowser": False,
                "plannerIsEvidenceDerived": True,
            },
        }

    @staticmethod
    def _read(path: Path) -> dict[str, Any]:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise WebsiteJoshError(f"planner evidence unavailable: {path.name}") from exc
        if not isinstance(value, dict):
            raise WebsiteJoshError(f"planner evidence is not an object: {path.name}")
        return value
