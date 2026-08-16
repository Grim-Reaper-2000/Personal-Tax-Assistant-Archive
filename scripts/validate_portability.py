r"""Deterministic, credential-free Agent Josh portability validation.

Run this from any working directory with the repository virtual environment:

    backend\venv\Scripts\python scripts\validate_portability.py

The full run mirrors CI while forcing all child processes to use an empty
temporary application store. It never reads or reports the normal per-user
runtime configuration.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_PATHS = (
    "AGENTS.md",
    ".gitignore",
    "README.md",
    "backend/.env.example",
    "backend/main.py",
    "backend/inference.py",
    "backend/requirements.txt",
    "backend/requirements-dev.txt",
    "backend/start.bat",
    "backend/tenant_config.py",
    "backend/tenants.json.example",
    "docs/BOOTSTRAP.md",
    "docs/CURRENT-STATUS.md",
    "docs/architecture.md",
    "docs/MULTI-SURFACE-ARCHITECTURE.md",
    "docs/TENANT-PRODUCT-CONTEXT.md",
    "docs/environment-facts/gxj.json",
    "evals/run_local.py",
    "extension/background.js",
    "extension/content.js",
    "extension/panel.js",
)
FORBIDDEN_TRACKED_RUNTIME_FILES = {"backend/.env", "backend/tenants.json"}
SECRET_ENV_NAMES = (
    "OPEN_ARENA_TOKEN",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "ONESOURCE_OCT_CLIENT_ID",
    "ONESOURCE_OCT_CLIENT_SECRET",
    "ONESOURCE_SR_CLIENT_ID",
    "ONESOURCE_SR_CLIENT_SECRET",
    "ONESOURCE_OTP_CLIENT_ID",
    "ONESOURCE_OTP_CLIENT_SECRET",
    "HIGHQ_API_KEY",
)
EXPECTED_ENV_EXAMPLE_NAMES = {
    "AGENT_JOSH_CONFIG_DIR",
    "LLM_PROVIDER",
    "LLM_MODEL",
    "LLM_API_BASE",
    "LLM_CREDENTIAL_ENV",
    "LLM_TIMEOUT_SECONDS",
    "OPEN_ARENA_TOKEN",
    "OPEN_ARENA_WORKFLOW_ID",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "ONESOURCE_BASE_URL",
    "ONESOURCE_OCT_CLIENT_ID",
    "ONESOURCE_OCT_CLIENT_SECRET",
    "ONESOURCE_OCT_SCOPE",
    "ONESOURCE_SR_CLIENT_ID",
    "ONESOURCE_SR_CLIENT_SECRET",
    "ONESOURCE_SR_SCOPE",
    "ONESOURCE_OTP_CLIENT_ID",
    "ONESOURCE_OTP_CLIENT_SECRET",
    "ONESOURCE_OTP_SCOPE",
    "HIGHQ_BASE_URL",
    "HIGHQ_API_KEY",
    "PORT",
}


class PortabilityError(RuntimeError):
    """A deterministic portability invariant failed."""


def _run(
    arguments: list[str],
    *,
    env: dict[str, str],
    label: str,
    capture: bool = False,
) -> None:
    print(f"[portability] {label}", flush=True)
    try:
        subprocess.run(
            arguments,
            cwd=REPO_ROOT,
            env=env,
            check=True,
            capture_output=capture,
            text=capture,
        )
    except subprocess.CalledProcessError as exc:
        if capture:
            if exc.stdout:
                print(exc.stdout, file=sys.stderr)
            if exc.stderr:
                print(exc.stderr, file=sys.stderr)
        raise


def _tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
    )
    return [item for item in result.stdout.decode("utf-8").split("\0") if item]


def _check_required_paths() -> None:
    missing = [path for path in REQUIRED_PATHS if not (REPO_ROOT / path).is_file()]
    if missing:
        raise PortabilityError(f"Required bootstrap paths are missing: {missing}")


def _check_tracked_runtime_files(tracked: list[str]) -> None:
    forbidden = sorted(FORBIDDEN_TRACKED_RUNTIME_FILES.intersection(tracked))
    if forbidden:
        raise PortabilityError(f"Runtime configuration must not be tracked: {forbidden}")


def _check_ignore_contract() -> None:
    entries = {
        line.strip().replace("\\", "/")
        for line in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    required = {"backend/.env", "backend/tenants.json"}
    missing = sorted(required - entries)
    if missing:
        raise PortabilityError(f"Runtime configuration ignore rules are missing: {missing}")


def _check_json(tracked: list[str]) -> None:
    invalid: list[str] = []
    for relative in tracked:
        if not relative.lower().endswith(".json"):
            continue
        try:
            json.loads((REPO_ROOT / relative).read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            invalid.append(relative)
    if invalid:
        raise PortabilityError(f"Tracked JSON files are invalid: {invalid}")


def _check_local_markdown_links() -> None:
    invalid: list[str] = []
    pattern = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    for relative in ("README.md", "docs/BOOTSTRAP.md", "docs/CURRENT-STATUS.md"):
        document = REPO_ROOT / relative
        for target in pattern.findall(document.read_text(encoding="utf-8")):
            target = target.strip().strip("<>").split("#", 1)[0]
            if not target or re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):
                continue
            resolved = (document.parent / target).resolve()
            if not resolved.exists():
                invalid.append(f"{relative} -> {target}")
    if invalid:
        raise PortabilityError(f"Local documentation links do not resolve: {invalid}")


def _check_environment_example() -> None:
    text = (REPO_ROOT / "backend/.env.example").read_text(encoding="utf-8")
    names = set(re.findall(r"^#?\s*([A-Z][A-Z0-9_]*)=", text, re.MULTILINE))
    missing = sorted(EXPECTED_ENV_EXAMPLE_NAMES - names)
    if missing:
        raise PortabilityError(f"Environment example is missing names: {missing}")
    stale = sorted({"ONESOURCE_CLIENT_ID", "ONESOURCE_CLIENT_SECRET"}.intersection(names))
    if stale:
        raise PortabilityError(f"Environment example contains unsupported names: {stale}")


def _check_no_secret_literal_defaults() -> None:
    """Reject non-empty credential-like defaults in production config source.

    This AST check reports field names and locations only, never literal values.
    Environment lookups and empty strings are allowed.
    """

    source_path = REPO_ROOT / "backend/tenant_config.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"), filename=str(source_path))
    guarded_keys = {"api_key", "token", "client_secret", "teams_webhook", "workflow_id"}
    violations: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        for key_node, value_node in zip(node.keys, node.values):
            if not isinstance(key_node, ast.Constant) or key_node.value not in guarded_keys:
                continue
            if isinstance(value_node, ast.Constant) and isinstance(value_node.value, str) and value_node.value:
                violations.append(f"{key_node.value} at line {value_node.lineno}")
    if violations:
        raise PortabilityError(f"Credential-like literal defaults found: {violations}")


def run_static_checks() -> None:
    tracked = _tracked_files()
    _check_required_paths()
    _check_tracked_runtime_files(tracked)
    _check_ignore_contract()
    _check_json(tracked)
    _check_local_markdown_links()
    _check_environment_example()
    _check_no_secret_literal_defaults()
    print("[portability] static bootstrap checks passed", flush=True)


def _isolated_environment(config_dir: Path, pycache_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    for name in SECRET_ENV_NAMES:
        env.pop(name, None)
    env["AGENT_JOSH_CONFIG_DIR"] = str(config_dir)
    env["PYTHONPYCACHEPREFIX"] = str(pycache_dir)
    return env


def _write_empty_runtime_store(config_dir: Path) -> None:
    config_dir.mkdir(parents=True, exist_ok=True)
    data = {
        "onesource_tenants": [],
        "highq_tenants": [],
        "active_onesource": "",
        "active_highq": "",
        "active_by_region": {},
        "product_region_overrides": {},
        "product_additional_instances": {},
        "open_arena": {"token": "", "workflow_id": ""},
        "companies_house": {"api_key": ""},
        "teams_webhook": "",
    }
    (config_dir / "tenants.json").write_text(json.dumps(data), encoding="utf-8")


def run_full_checks() -> None:
    node = shutil.which("node")
    if not node:
        raise PortabilityError("Node.js is required for the full extension syntax validation.")

    with tempfile.TemporaryDirectory(prefix="agent-josh-portability-") as temporary:
        temporary_path = Path(temporary)
        config_dir = temporary_path / "config"
        _write_empty_runtime_store(config_dir)
        env = _isolated_environment(config_dir, temporary_path / "pycache")
        python = sys.executable

        backend_python = [
            relative
            for relative in _tracked_files()
            if relative.startswith("backend/") and relative.endswith(".py")
        ]
        _run(
            [python, "-m", "py_compile", *backend_python],
            env=env,
            label="compile tracked backend Python",
        )
        _run(
            [python, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
            env=env,
            label="run offline tests",
        )
        eval_output = temporary_path / "eval-results.json"
        _run(
            [python, "evals/run_local.py", "--output", str(eval_output)],
            env=env,
            label="run deterministic behavioural evaluations",
            capture=True,
        )
        eval_report = json.loads(eval_output.read_text(encoding="utf-8"))["report"]
        print(
            f"[portability] behavioural evaluations: "
            f"{eval_report['passed']}/{eval_report['case_count']} passed",
            flush=True,
        )
        registry_output = temporary_path / "tool-registry.json"
        _run(
            [python, "backend/export_tool_registry.py", "--output", str(registry_output)],
            env=env,
            label="export tool registry",
            capture=True,
        )
        registry_summary = json.loads(registry_output.read_text(encoding="utf-8"))["summary"]
        print(
            f"[portability] tool registry: {registry_summary['unique_tool_names']} unique tools; "
            f"{registry_summary['unclassified_tools']} unclassified",
            flush=True,
        )
        for relative in ("extension/panel.js", "extension/content.js", "extension/background.js"):
            _run([node, "--check", relative], env=env, label=f"check {relative}")
        _run(["git", "diff", "--check"], env=env, label="check Git whitespace")

    print("[portability] full credential-free validation passed", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--static-only",
        action="store_true",
        help="Validate paths, JSON, docs, examples, and secret-default invariants only.",
    )
    args = parser.parse_args()
    try:
        run_static_checks()
        if not args.static_only:
            run_full_checks()
    except (PortabilityError, subprocess.CalledProcessError) as exc:
        print(f"[portability] FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
