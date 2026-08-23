from pathlib import Path
import re

from portal_watcher.website_josh import PlanOnlyJosh


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _read(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


def test_onboarding_surface_is_backend_driven_and_secret_safe():
    html = _read("onboarding.html")
    script = _read("product.js")
    assert 'data-surface="onboarding"' in html
    assert 'id="stage-list"' in html
    assert 'id="stage-body"' in html
    assert 'jsonFetch("/api/session/bootstrap")' in script
    assert 'jsonFetch("/api/website")' in script
    assert 'settings("schema")' in script
    assert 'website.onboarding.nextRequiredOperation' in script
    assert 'settings("profile.update"' in script
    assert '"X-Agent-Josh-Contract-Version": String(session.contractVersion)' in script
    assert 'settings("providers.upsert"' in script
    assert 'settings("providers.test"' in script
    assert 'settings("tenants.upsert"' in script
    assert 'settings("product_routes.set"' in script
    assert "localStorage" not in script
    assert "sessionStorage" not in script
    assert "indexedDB" not in script
    assert 'type="password"' in script
    assert "secret_ref" not in script
    assert "style=" not in script


def test_product_surface_has_first_class_mobile_and_reduced_motion_rules():
    css = _read("product.css")
    assert re.search(r"@media\s*\(max-width:\s*760px\)", css)
    assert "env(safe-area-inset-top)" in css
    assert "env(safe-area-inset-bottom)" in css
    assert re.search(r"@media\s*\(prefers-reduced-motion:\s*reduce\)", css)
    assert re.search(r"--tr-orange:\s*#D64000", css)
    assert re.search(r"--tr-green:\s*#123015", css)
    assert re.search(r"--tr-navy:\s*#011B35", css)
    assert ".work-context-panel" in css
    assert "background: var(--tr-white)" in css
    assert "background-size: 4rem 4rem" in css
    assert ":focus-visible" in css


def test_josh_surface_calls_plan_only_backend_and_does_not_claim_execution():
    html = _read("josh.html")
    script = _read("product.js")
    assert 'data-surface="josh"' in html
    assert 'id="message-input"' in html
    assert 'id="working-context"' in html
    assert "work-context-panel" in html
    assert 'id="commander-display"' in html
    assert "commanderName" in script
    assert "commanderLabel" in script
    assert 'jsonFetch("/api/josh/plan"' in script
    assert "I have not executed any live action" in script
    assert "No live execution was attempted" in script
    assert "approval" not in script.split('body: JSON.stringify({ request: text })')[1].split("});", 1)[0]


def test_josh_surface_presents_controlled_acme_onboarding_cockpit():
    html = _read("josh.html")
    script = _read("product.js")
    css = _read("product.css")
    for identifier in (
        "start-onboarding-run",
        "rehearsal-bar",
        "rehearsal-steps",
        "restart-rehearsal",
        "runtime-run-id",
        "runtime-state",
        "runtime-context-id",
        "runtime-artifact-count",
        "cockpit-metrics",
        "environment-grid",
        "control-grid",
        "identity-content",
        "entity-list",
        "service-grid",
        "provisioning-list",
        "prepare-highq-action",
        "approve-highq-action",
        "approval-scope-confirm",
        "evidence-summary",
        "evidence-sources",
        "evidence-download",
    ):
        assert f'id="{identifier}"' in html
    assert 'jsonFetch("/api/onboarding/cockpit")' in script
    assert 'cockpitMutation("/api/onboarding/start", {})' in script
    assert 'cockpitMutation("/api/onboarding/rehearsal/reset", {})' in script
    assert "client.onboarding@1.0.0" in html
    assert '"/api/onboarding/highq/prepare"' in script
    assert '"/api/onboarding/highq/approve"' in script
    assert 'decision: "approved"' in script
    approve_handler = script.split(
        'document.querySelector("#approve-highq-action").addEventListener', 1
    )[1].split("  }\n\n  async function startJosh", 1)[0]
    assert "window.confirm" not in approve_handler
    assert "scopeFingerprint" in script
    assert "ONESOURCE will not be changed" in html
    assert "Client confirmed" in script
    assert "Services in scope" in script
    assert "Companies House" in script
    assert "Approval required" in html
    assert ".cockpit-grid" in css
    assert ".environment-grid" in css
    assert ".entities-panel" in css
    assert ".approval-panel" in css
    assert ".evidence-panel" in css
    assert ".rehearsal-bar" in css
    assert ".approval-confirm" in css
    assert "--tr-orange: #D64000" in css
    assert "--tr-green: #123015" in css


def test_real_committed_planner_can_answer_without_live_api_calls():
    josh = PlanOnlyJosh(ROOT)
    result = josh.plan("Which endpoint should I use for this API operation?")
    assert result["contract"] == "agent_josh_plan_only_v1"
    assert result["safety"]["liveExecutionEnabled"] is False
    assert result["safety"]["noLiveApiCallsPerformed"] is True
    assert result["plan"]["live_execution_enabled"] is False
