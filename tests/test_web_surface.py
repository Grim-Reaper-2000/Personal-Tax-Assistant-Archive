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
    assert 'id="agent-name-form"' in html
    assert 'id="agent-name"' in html
    assert 'id="agent-welcome"' in html
    assert 'url("assets/maritime-fog-hero.png")' in css
    assert "color: var(--tr-orange);" in css
    assert "@keyframes fog-crossing" in css
    assert "@keyframes tide-heave" in css
    assert "@keyframes surface-shimmer" in css
    assert "window.AudioContext || window.webkitAudioContext" in script
    assert "createBrownNoiseBuffer" in script
    assert "fadeOceanOut" in script
    assert "startOceanSound().catch" in script
    assert 'localStorage.setItem("agent-josh-agent-name", name)' in script
    assert 'agentWelcome.textContent = `Welcome, Agent ${name}.`' in script
    assert "const welcomeDelay = reduceMotion.matches ? 2000 : 2600" in script
    assert 'document.body.classList.add("is-name-ready")' in script
    assert 'document.body.classList.add("is-text-fading")' in script
    assert 'document.body.classList.add("is-scene-fading")' in script
    assert 'window.location.assign("/app/josh")' in script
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
    assert 'href="/app.css"' in html
    assert 'src="/app.js"' in html
    assert 'aria-live="polite"' in html
    assert 'id="message-input"' in html
    assert 'aria-controls="context-panel" aria-expanded="false"' in html
    assert "@media (max-width: 760px)" in css
    assert "prefers-reduced-motion: reduce" in css
    assert 'fetch(`${backendUrl}/chat`' in script
    assert 'page_context: { platform: "web"' in script
    assert 'source: "chat"' in script
    assert 'localStorage.getItem("agent-josh-agent-name")' in script
    assert 'meta.textContent = role === "assistant" ? "Agent Josh" : userAgentLabel' in script
    assert 'avatar.textContent = role === "assistant" ? "AJ" : userAgentInitials' in script
    assert 'page.classList.remove("is-arriving")' in script
    assert "@view-transition" in css
    assert "openai" not in script.lower()
