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
    storage_lines = [line for line in script.splitlines() if "localStorage" in line]
    role_storage_lines = [line for line in script.splitlines() if "sessionStorage" in line]
    assert storage_lines
    assert len(storage_lines) == 3
    assert "agent-josh-tool-order" in script
    assert "localStorage.setItem(key, JSON.stringify(order))" in script
    assert role_storage_lines
    assert all("agent-josh-persona" in line or "personaKey" in line for line in role_storage_lines)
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
    assert 'id="onboarding-chain-list"' in html
    assert "From Platform client to DataFlow requests" in html
    assert "readiness, approval, verification and evidence" in html
    assert "cockpit.provisioning?.chain" in script
    assert "Global default" in script
    assert "approval" not in script.split('body: JSON.stringify({ request: text })')[1].split("});", 1)[0]


def test_live_client_onboarding_surface_starts_empty_and_has_no_acme_fixture():
    html = _read("client-onboarding.html")
    script = _read("product.js")
    css = _read("product.css")
    for identifier in (
        "client-intake-form",
        "company-number",
        "client-name",
        "lookup-company",
        "client-intake-result",
        "prepare-highq-action",
        "approve-highq-action",
        "approval-scope-confirm",
        "evidence-summary",
        "evidence-sources",
        "evidence-download",
    ):
        assert f'id="{identifier}"' in html
    assert 'const onboardingApiBase = surface === "josh"' in script
    assert '`${onboardingApiBase}/cockpit`' in script
    assert '`${onboardingApiBase}/company/lookup`' in script
    assert '`${onboardingApiBase}/highq/prepare`' in script
    assert '`${onboardingApiBase}/highq/approve`' in script
    assert 'decision: "approved"' in script
    approve_handler = script.split(
        'document.querySelector("#approve-highq-action").addEventListener', 1
    )[1].split("  }\n\n  async function startJosh", 1)[0]
    assert "window.confirm" not in approve_handler
    assert "scopeFingerprint" in script
    assert "ONESOURCE will not be changed" in html
    assert "Companies House" in script
    assert "Approval required" in html
    assert "Acme" not in html
    assert "client.onboarding@1.1.0" not in html
    assert "client.onboarding@1.2.0" not in html
    assert "Nothing is assumed or preloaded" in html
    assert ".cockpit-grid" in css
    assert ".approval-panel" in css
    assert ".evidence-panel" in css
    assert ".approval-confirm" in css
    assert "--tr-orange: #D64000" in css
    assert "--tr-green: #123015" in css


def test_acme_rehearsal_remains_explicit_and_separate_from_live_intake():
    html = _read("josh.html")
    assert 'id="rehearsal-bar"' in html
    assert 'id="start-onboarding-run"' in html
    assert "Practise the complete Acme story" in html
    assert 'id="client-intake-form"' not in html


def test_workspace_management_is_in_settings_with_a_setup_only_fallback():
    html = _read("administration.html")
    fallback = _read("workspaces.html")
    script = _read("product.js")
    assert 'data-admin-panel="workspace"' in html
    assert "Firm environment" in html
    assert "Corporate in-house environment" in html
    assert "Client organisation" not in html
    assert "Engagement</label>" not in html
    assert 'id="workspace-create-form"' in html
    assert 'data-workspace-kind="corporate_tax_function"' in html
    assert 'id="workspace-list"' in html
    assert 'data-surface="workspaces"' in fallback
    assert 'workspaceMutation("/api/workspaces"' in script
    assert "workspaceSetup" in script
    assert "External business-system writes: disabled" in script
    assert "Continue workspace setup" in script
    assert '["workspaces", "Workspaces"' not in script
    workspace_renderer = script.split("function renderWorkspaceIndex", 1)[1].split("function setWorkspaceKind", 1)[0]
    assert "Open client onboarding" not in workspace_renderer
    assert "workspace-skill-state" not in workspace_renderer


def test_main_product_sections_are_workspace_aware_and_interactive():
    html = _read("application.html")
    script = _read("product.js")
    css = _read("product.css")
    assert 'data-surface="application"' in html
    assert 'id="application-composer"' in html
    assert 'id="application-section-body"' in html
    for surface in ("my_work", "tools", "skills", "workflows", "dashboards", "activity"):
        assert f"{surface}:" in script
    assert "The work, health and controls relevant to you." in script
    assert "Work sources not connected" in script
    assert "Favourite to My Work" in script
    assert "Search tools" in script
    assert "Search skills" in script
    assert "Search workflows" in script
    assert "registered ·" in script
    assert "evidenced candidates" in script
    assert "Candidate process families" in script
    assert "Exact gap" in script
    assert "Execution truth" in script
    assert "Candidates are never presented as runnable" in script
    assert "Model chat is not installed in this demo runtime" in script
    assert "Tools" not in html
    assert "Dashboards" not in html
    assert "1323" in script
    assert "Review run posture" in script
    assert "14" in script
    assert "client.onboarding" in script
    assert "evidenced EMEA reads" in script
    assert "AMERS-only region constraint" not in script
    assert "Calendar Global Content remains authoritative" in script
    assert "Opening work is not the same as approving a change" in html
    assert 'jsonFetch("/api/josh/plan"' in script
    assert 'jsonFetch("/api/chat"' in script
    assert 'jsonFetch("/api/library"' in script
    assert ".application-flow" in css
    assert ".application-tool-grid" in css
    assert "agent-josh-tool-order" in script


def test_real_committed_planner_can_answer_without_live_api_calls():
    josh = PlanOnlyJosh(ROOT)
    result = josh.plan("Which endpoint should I use for this API operation?")
    assert result["contract"] == "agent_josh_plan_only_v1"
    assert result["safety"]["liveExecutionEnabled"] is False
    assert result["safety"]["noLiveApiCallsPerformed"] is True
    assert result["plan"]["live_execution_enabled"] is False
