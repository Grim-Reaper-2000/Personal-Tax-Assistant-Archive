from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _read(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


def test_landing_has_accessible_entry_and_video_fallback_contract():
    html = _read("index.html")
    css = _read("landing.css")
    script = _read("landing.js")

    assert '<html lang="en-GB">' in html
    assert '<h1 class="sr-only">Agent Josh</h1>' in html
    assert 'id="enter-experience"' in html
    assert 'aria-label="Agent Josh"' in html
    assert 'data-video-src="assets/thames-fog.mp4"' in html
    assert 'class="scene-photo"' in html
    assert 'class="title-reflection"' in html
    assert 'class="fog-streams"' in html
    assert 'id="sound-toggle"' in html
    assert 'aria-pressed="true"' in html
    assert 'id="commander-name-form"' in html
    assert 'id="commander-name"' in html
    assert 'id="commander-welcome"' in html
    assert 'src="assets/thomson-reuters-primary-logo-white.svg"' in html
    assert (WEB / "assets" / "thomson-reuters-primary-logo-white.svg").exists()
    assert 'class="tr-signal"' not in html
    assert 'url("assets/maritime-fog-hero.png")' in css
    assert "color: var(--tr-orange);" in css
    assert "@keyframes fog-crossing" in css
    assert "@keyframes tide-heave" in css
    assert "@keyframes surface-shimmer" in css
    assert "window.AudioContext || window.webkitAudioContext" in script
    assert "createBrownNoiseBuffer" in script
    assert "fadeOceanOut" in script
    assert "startOceanSound().catch" in script
    assert 'localStorage.setItem("agent-josh-commander-name", name)' in script
    assert 'commanderWelcome.textContent = `Welcome, Commander ${name}.`' in script
    assert "const welcomeDelay = reduceMotion.matches ? 2000 : 2600" in script
    assert 'document.body.classList.add("is-name-ready")' in script
    assert 'document.body.classList.add("is-text-fading")' in script
    assert 'document.body.classList.add("is-scene-fading")' in script
    assert "@view-transition" in css
    enter_hover = css.split(".portal:hover .portal-action,", 1)[1].split("}", 1)[0]
    assert "background: transparent" in enter_hover
    assert "color: var(--tr-orange)" in enter_hover
    assert "prefers-reduced-motion: reduce" in css
    assert ":focus-visible" in css
    assert "document.body.classList.add(\"has-video\")" in script


def test_responsive_web_app_uses_shared_chat_contract():
    html = _read("app.html")
    css = _read("app.css")
    script = _read("app.js")

    assert '<h1 id="welcome-title">' in html
    assert 'aria-live="polite"' in html
    assert 'id="message-input"' in html
    assert 'aria-controls="context-panel" aria-expanded="false"' in html
    assert "@media (max-width: 760px)" in css
    assert "prefers-reduced-motion: reduce" in css
    assert 'fetch(`${backendUrl}/chat`' in script
    assert 'page_context: { platform: "web"' in script
    assert 'source: "chat"' in script
    assert 'localStorage.getItem("agent-josh-commander-name")' in script
    assert 'meta.textContent = role === "assistant" ? "Agent Josh" : commanderLabel' in script
    assert 'avatar.textContent = role === "assistant" ? "AJ" : commanderInitials' in script
    assert 'page.classList.remove("is-arriving")' in script
    assert "@view-transition" in css
    assert 'fetch(`${backendUrl}/chat`' in script


def test_web_app_has_first_run_mission_and_safe_settings_contract():
    html = _read("app.html")
    css = _read("app.css")
    script = _read("app.js")

    assert 'id="setup-shell"' in html
    assert 'aria-labelledby="setup-title"' in html
    assert 'data-setup-panel="profile"' in html
    assert 'data-setup-panel="ai"' in html
    assert 'data-setup-panel="onesource"' in html
    assert 'data-setup-panel="routing"' in html
    assert 'data-setup-panel="highq"' in html
    assert 'data-setup-panel="review"' in html
    assert 'id="setup-status-chip"' in html
    assert 'id="product-routing-list"' in html
    assert "Solution routing" in html
    assert "Test the tenant connection before saving" in html
    assert 'id="onesource-test-status"' in html
    assert 'id="save-onesource" type="button" disabled' in html
    assert "Products enabled for this credential" not in html
    assert "product-checks" not in html
    assert "Route solutions to environments" in html
    assert "no separate regional default is required" in html
    assert "First mission" in html
    assert "Credentials are sent directly" in html
    assert "© 2026 Thomson Reuters" in html
    assert "Active intelligence provider" in html
    assert "Refresh status" in html
    assert 'id="backend-url"' not in html
    assert "Using another provider?" not in html
    assert 'data-provider="open_arena"' in html
    assert 'data-provider="openai"' in html
    assert 'data-provider="anthropic"' in html
    assert 'data-provider="openai_compatible"' in html
    assert 'id="provider-api-base"' in html
    assert 'id="provider-workflow-id"' in html
    assert "Open Arena bearer token" in html
    assert "Other API" in html
    assert "OpenAI Platform API key" in script
    assert "ChatGPT subscription or sign-in token will not work" in script
    assert "@media (max-width: 1080px)" in css
    assert ".setup-shell.is-open" in css
    assert 'const setupStorageKey = "agent-josh-setup-dismissed-v1"' in script
    assert 'apiRequest("/tenants")' in script
    assert 'apiRequest("/tenants/test"' in script
    assert '"/tenants/onesource"' in script
    assert 'apiRequest("/tenants/highq"' in script
    assert "`/tenants/products/${product.id}/region`" in script
    assert "`/tenants/products/${product.id}/additional" in script
    assert "product_additional_instances" in script
    assert 'id="add-onesource"' in html
    assert "editOnesourceEnvironment" in script
    assert 'method: wasEditing ? "PUT" : "POST"' in script
    assert 'apiRequest("/inference/settings"' in script
    assert 'apiRequest("/inference/test"' in script
    assert 'providerApiKey.value = ""' in script
    assert 'aiCredentialEntry.hidden = false' in script
    assert "Credential saved — enter a new value only to replace it" in script
    assert "providerEditor.scrollIntoView" in script
    assert "workflow_id" in script
    assert "api_base" in script
    assert 'clearCredentialFields("onesource")' in script
    assert 'clearCredentialFields("highq")' in script
    assert "renderOnesourceConnectionTest" in script
    assert "hasCurrentOnesourceTest" in script
    assert "Tenant connection confirmed" in script
    assert "return productDefinitions" in script
    assert "Workspace default" in script
    assert "product_capabilities: {}" in script
    assert "localStorage.setItem(setupStorageKey" in script
    assert "localStorage.setItem(\"agent-josh-commander-name\"" in script
    assert "localStorage.setItem(\"os-client-secret\"" not in script
    assert "localStorage.setItem(\"hq-api-key\"" not in script
    assert "localStorage.setItem(\"provider-api-key\"" not in script
    assert "localStorage.setItem(\"OPENAI_API_KEY\"" not in script
