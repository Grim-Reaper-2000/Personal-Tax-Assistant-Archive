"""Command-line interface for public portal ingestion and watching."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .client import DEFAULT_PRODUCTS, PublicPortalClient
from .mcp import generate_mcp_registry
from .planner import build_runtime_plan, generate_planner_registry
from .registry import generate_registry
from .semantic import build_signature, semantic_diff
from .semantic_review import generate_semantic_review
from .tool_library import generate_tool_library
from .watcher import ingest_extraction, run_watch, write_csv_summary
from .workflow import generate_workflow_registry


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tr-portal-watch",
        description="Watch public ONESOURCE and HighQ Developer Portal contracts.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    ingest = subparsers.add_parser(
        "ingest",
        help="verify a completed extraction and build a raw-free semantic baseline",
    )
    ingest.add_argument("--source", type=Path, required=True)
    ingest.add_argument("--baseline-dir", type=Path, required=True)
    ingest.add_argument("--zip", type=Path)

    watch = subparsers.add_parser("watch", help="run one live public portal watch")
    watch.add_argument("--baseline-dir", type=Path, required=True)
    watch.add_argument("--state-dir", type=Path, required=True)
    watch.add_argument("--report-dir", type=Path, required=True)
    watch.add_argument("--product", action="append", dest="products")
    watch.add_argument("--timeout", type=float, default=30.0)
    watch.add_argument("--retries", type=int, default=3)
    watch.add_argument("--request-delay", type=float, default=0.1)
    watch.add_argument("--github-output", type=Path)
    watch.add_argument(
        "--workflow-registry",
        type=Path,
        help="optional committed workflow registry used to flag impacted workflows",
    )
    watch.add_argument(
        "--planner-registry",
        type=Path,
        help="optional runtime-planner registry used to flag impacted intents and evaluations",
    )

    diff = subparsers.add_parser("semantic-diff", help="diff two local OpenAPI JSON files")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)

    registry = subparsers.add_parser(
        "registry",
        help="generate the canonical capability registry from ignored public-spec state",
    )
    registry.add_argument("--manifest", type=Path, required=True)
    registry.add_argument("--spec-root", type=Path, required=True)
    registry.add_argument("--output-json", type=Path, required=True)
    registry.add_argument("--output-report", type=Path, required=True)

    tool_library = subparsers.add_parser(
        "tool-library",
        help="compile every canonical operation into a governed user-facing tool record",
    )
    tool_library.add_argument("--capability-registry", type=Path, required=True)
    tool_library.add_argument("--semantic-review", type=Path, required=True)
    tool_library.add_argument("--overlays", type=Path, required=True)
    tool_library.add_argument("--output-json", type=Path, required=True)
    tool_library.add_argument("--output-report", type=Path, required=True)

    mcp_registry = subparsers.add_parser(
        "mcp-registry",
        help="generate the normalized HighQ MCP registry and REST reconciliation",
    )
    mcp_registry.add_argument("--source-facts", type=Path, required=True)
    mcp_registry.add_argument("--rest-registry", type=Path, required=True)
    mcp_registry.add_argument("--output-json", type=Path, required=True)
    mcp_registry.add_argument("--output-report", type=Path, required=True)

    semantic_review = subparsers.add_parser(
        "semantic-review",
        help="review flagged registry operations using public contract semantics",
    )
    semantic_review.add_argument("--registry", type=Path, required=True)
    semantic_review.add_argument("--output-json", type=Path, required=True)
    semantic_review.add_argument("--output-report", type=Path, required=True)
    semantic_review.add_argument("--output-reconciliation", type=Path, required=True)

    workflow_registry = subparsers.add_parser(
        "workflow-registry",
        help="generate canonical business workflows from public capabilities and semantic review",
    )
    workflow_registry.add_argument("--capability-registry", type=Path, required=True)
    workflow_registry.add_argument("--semantic-review", type=Path, required=True)
    workflow_registry.add_argument("--mcp-registry", type=Path)
    workflow_registry.add_argument("--output-json", type=Path, required=True)
    workflow_registry.add_argument("--output-report", type=Path, required=True)

    planner_registry = subparsers.add_parser(
        "runtime-planner",
        help="generate deterministic intent profiles, runtime policy, and evaluations",
    )
    planner_registry.add_argument("--workflow-registry", type=Path, required=True)
    planner_registry.add_argument("--semantic-review", type=Path, required=True)
    planner_registry.add_argument("--output-json", type=Path, required=True)
    planner_registry.add_argument("--output-report", type=Path, required=True)

    plan = subparsers.add_parser(
        "plan",
        help="build one deterministic plan-only runtime plan from business intent",
    )
    plan.add_argument("request")
    plan.add_argument("--workflow-registry", type=Path, required=True)
    plan.add_argument("--semantic-review", type=Path, required=True)
    plan.add_argument("--planner-registry", type=Path, required=True)
    plan.add_argument("--known-context", type=Path)
    plan.add_argument("--approval-grants", type=Path)
    plan.add_argument("--output-json", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "ingest":
        provenance = ingest_extraction(args.source, args.baseline_dir, zip_path=args.zip)
        print(json.dumps(provenance, indent=2))
        return 0
    if args.command == "semantic-diff":
        before = json.loads(args.before.read_text(encoding="utf-8-sig"))
        after = json.loads(args.after.read_text(encoding="utf-8-sig"))
        print(json.dumps(semantic_diff(build_signature(before), build_signature(after)), indent=2))
        return 0
    if args.command == "registry":
        registry = generate_registry(
            manifest_path=args.manifest,
            spec_root=args.spec_root,
            output_json=args.output_json,
            output_report=args.output_report,
        )
        print(json.dumps(registry["summary"], indent=2))
        return 0
    if args.command == "tool-library":
        library = generate_tool_library(
            capability_registry_path=args.capability_registry,
            semantic_review_path=args.semantic_review,
            overlay_path=args.overlays,
            output_json=args.output_json,
            output_report=args.output_report,
        )
        print(json.dumps(library["coverage"], indent=2))
        return 0
    if args.command == "semantic-review":
        review = generate_semantic_review(
            registry_path=args.registry,
            output_json=args.output_json,
            output_report=args.output_report,
            output_reconciliation=args.output_reconciliation,
        )
        print(json.dumps(review["summary"], indent=2))
        return 0
    if args.command == "mcp-registry":
        registry = generate_mcp_registry(
            source_facts_path=args.source_facts,
            rest_registry_path=args.rest_registry,
            output_json=args.output_json,
            output_report=args.output_report,
        )
        print(json.dumps(registry["summary"], indent=2))
        return 0
    if args.command == "workflow-registry":
        workflow_registry = generate_workflow_registry(
            capability_registry_path=args.capability_registry,
            semantic_review_path=args.semantic_review,
            mcp_registry_path=args.mcp_registry,
            output_json=args.output_json,
            output_report=args.output_report,
        )
        print(json.dumps(workflow_registry["summary"], indent=2))
        return 0
    if args.command == "runtime-planner":
        planner_registry = generate_planner_registry(
            workflow_registry_path=args.workflow_registry,
            semantic_review_path=args.semantic_review,
            output_json=args.output_json,
            output_report=args.output_report,
        )
        print(json.dumps(planner_registry["summary"], indent=2))
        return 0
    if args.command == "plan":
        planner_registry = json.loads(
            args.planner_registry.read_text(encoding="utf-8-sig")
        )
        workflow_registry = json.loads(
            args.workflow_registry.read_text(encoding="utf-8-sig")
        )
        semantic_review = json.loads(
            args.semantic_review.read_text(encoding="utf-8-sig")
        )
        plan = build_runtime_plan(
            args.request,
            planner_registry=planner_registry,
            workflow_registry=workflow_registry,
            semantic_review=semantic_review,
            known_context=(
                json.loads(args.known_context.read_text(encoding="utf-8-sig"))
                if args.known_context
                else None
            ),
            approval_grants=(
                json.loads(args.approval_grants.read_text(encoding="utf-8-sig"))
                if args.approval_grants
                else None
            ),
        )
        rendered = json.dumps(plan, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        if args.output_json:
            args.output_json.parent.mkdir(parents=True, exist_ok=True)
            args.output_json.write_text(rendered, encoding="utf-8", newline="\n")
        else:
            print(rendered, end="")
        return 0
    if args.command == "watch":
        report = run_watch(
            baseline_dir=args.baseline_dir,
            state_dir=args.state_dir,
            report_dir=args.report_dir,
            products=args.products or DEFAULT_PRODUCTS,
            client=PublicPortalClient(
                timeout=args.timeout,
                retries=args.retries,
                delay=args.request_delay,
            ),
            workflow_registry=(
                json.loads(args.workflow_registry.read_text(encoding="utf-8-sig"))
                if args.workflow_registry
                else None
            ),
            planner_registry=(
                json.loads(args.planner_registry.read_text(encoding="utf-8-sig"))
                if args.planner_registry
                else None
            ),
        )
        write_csv_summary(report, args.report_dir / "report.csv")
        if args.github_output:
            with args.github_output.open("a", encoding="utf-8") as handle:
                handle.write(
                    f"meaningful_changes={str(report['meaningfulChanges']).lower()}\n"
                    f"change_fingerprint={report['changeFingerprint']}\n"
                )
        print(json.dumps(report["summary"], indent=2))
        return 0
    raise AssertionError(f"unhandled command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
