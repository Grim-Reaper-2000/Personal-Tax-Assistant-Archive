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
    assert "Tax work, in context" in html
    assert "Move work. Act with evidence. Operationalise across your ecosystem." in html
    assert "Open Agent Josh" in html
    assert "HighQ context" in html
    assert "Verified entities" in html
    assert "Governed actions" in html
    assert 'data-video-src="/assets/thames-fog.mp4"' in html
    assert 'class="scene-photo"' in html
    assert 'class="title-reflection"' in html
    assert 'class="fog-streams"' in html
    assert 'id="sound-toggle"' in html
    assert 'aria-pressed="true"' in html
    assert 'url("assets/maritime-fog-hero.png")' in css
    assert "color: var(--tr-orange);" in css
    assert "@keyframes fog-crossing" in css
    assert "@keyframes tide-heave" in css
    assert "@keyframes surface-shimmer" in css
    assert "window.AudioContext || window.webkitAudioContext" in script
    assert "createBrownNoiseBuffer" in script
    assert "fadeOceanOut" in script
    assert "startOceanSound().catch" in script
    assert "Enter your commander name" in html
    assert 'id="commander-name-form"' in html
    assert 'jsonFetch("/api/session/bootstrap")' in script
    assert 'jsonFetch("/api/website")' in script
    assert 'jsonFetch("/api/settings/profile.update"' in script
    assert '"X-Agent-Josh-Contract-Version": String(session.contractVersion)' in script
    assert 'body: JSON.stringify({ commander_name: name })' in script
    assert 'showCommanderWelcome(confirmedName, "/app/onboarding?first_run=1")' in script
    assert "revealWorkspaceChooser(existingName)" in script
    assert 'jsonFetch("/api/workspaces")' in script
    assert 'jsonFetch("/api/workspaces/select"' in script
    assert 'window.location.assign(destination)' in script
    assert "formExitDelay = formWasVisible && !reduceMotion.matches ? 550 : 20" in script
    assert "welcomeRevealAndHoldDelay = reduceMotion.matches ? 2000 : 2850" in script
    assert 'document.body.classList.add("is-welcome-ready")' in script
    assert '.is-welcome-ready .agent-welcome' in css
    assert "localStorage" not in script
    assert "sessionStorage" not in script
    assert 'document.body.classList.add("is-text-fading")' in script
    assert 'document.body.classList.add("is-scene-fading")' in script
    naming_transition = css.split(".is-naming .portal-title,", 1)[1].split("{", 1)[0]
    assert ".is-naming .portal-promise" in naming_transition
    assert ".is-naming .portal-flow" in naming_transition
    enter_hover = css.split(".portal:hover .portal-action,", 1)[1].split("}", 1)[0]
    assert "background: transparent" in enter_hover
    assert "color: var(--tr-orange)" in enter_hover
    assert "prefers-reduced-motion: reduce" in css
    assert "@media (max-width: 700px)" in css
    assert "@media (pointer: coarse)" in css
    assert ":focus-visible" in css
    assert "document.body.classList.add(\"has-video\")" in script


def test_landing_does_not_reintroduce_a_parallel_application_or_identity_store():
    assert not (WEB / "app.html").exists()
    assert not (WEB / "app.css").exists()
    assert not (WEB / "app.js").exists()
    script = _read("landing.js")
    html = _read("index.html")
    assert "/chat" not in script
    assert "backend-url" not in html
    assert "localStorage" not in script
    assert "sessionStorage" not in script
    assert 'href="/app"' in html
    assert 'window.location.assign("/app/onboarding")' not in script
    assert '"/app/onboarding?first_run=1"' in script
    assert "presentation name only" in html
    assert "Permissions remain server-owned" in html
