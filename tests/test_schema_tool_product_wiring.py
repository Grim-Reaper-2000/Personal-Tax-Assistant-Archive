from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_application_loads_the_schema_tool_runner_after_the_product_shell():
    html = (ROOT / "web/application.html").read_text(encoding="utf-8")
    assert '/product.js?v=command-centre-4' in html
    assert '/schema-tool-runner.js?v=canonical-forms-1' in html
    assert html.index("/product.js") < html.index("/schema-tool-runner.js")


def test_foundation_host_binds_the_schema_runtime_to_the_same_executor():
    source = (ROOT / "src/portal_watcher/foundation_host.py").read_text(
        encoding="utf-8"
    )
    assert "SchemaToolRuntime(" in source
    assert "executor=executor" in source
    assert "SchemaToolHttpMiddleware(" in source
    assert "Generic or destructive" in source


def test_schema_tool_javascript_is_not_a_fake_embedded_catalogue():
    source = (ROOT / "web/schema-tool-runner.js").read_text(encoding="utf-8")
    assert '/api/tools/schema/describe' not in source
    assert '`/api/tools/schema/${action}`' in source
    assert 'post("options"' in source
    assert 'post("run"' in source
    assert "No write executor was used" in source
    assert "fetch(" in source
