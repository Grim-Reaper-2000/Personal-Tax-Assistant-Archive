from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _read(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


def test_administration_surface_is_server_projected_and_permission_gated():
    html = _read("administration.html")
    script = _read("product.js")
    assert 'data-surface="administration"' in html
    assert 'id="admin-stage-grid"' in html
    assert 'id="tenant-list"' in html
    assert 'id="provider-list"' in html
    assert 'id="route-list"' in html
    assert 'id="platform-domains"' in html
    assert 'id="human-permissions"' in html
    assert 'id="machine-permissions"' in html
    assert 'jsonFetch("/api/administration")' in script
    assert 'jsonFetch("/api/settings/contract")' in script
    assert "session.canAdminister" in script
    for operation in (
        "tenants.upsert",
        "providers.upsert",
        "highq.upsert",
        "product_routes.set",
        "profile.update",
        "dependency_impact",
    ):
        assert operation in script
    assert "item.testOperation" in script
    assert 'data-admin-action="test"' in script
    assert 'data-admin-action="edit-route"' in script
    assert "boundedTestAvailable" in script
    assert "configuredRoute" in script
    assert "Run bounded live test" in script
    assert "Run rehearsal check" in script


def test_administration_keeps_secrets_write_only_and_browser_ephemeral():
    html = _read("administration.html")
    script = _read("product.js")
    assert 'type="password"' in script
    assert "autocomplete=\"new-password\"" in script
    assert "localStorage" not in script
    assert "sessionStorage" not in script
    assert "indexedDB" not in script
    assert "client_secret_ref" not in script
    assert "secret_ref" not in script
    assert "auth_ref" not in script
    assert "raw credentials" not in html.lower()


def test_administration_readiness_and_mobile_layout_are_explicit():
    script = _read("product.js")
    css = _read("product.css")
    for state in (
        "onboardingComplete",
        "connectionReady",
        "routeReady",
        "contractBound",
        "authorised",
        "executionReady",
        "liveValidated",
        "operationallyAvailable",
    ):
        assert state in script
    assert ".administration-layout" in css
    assert ".stage-grid" in css
    assert re.search(r"@media\s*\(max-width:\s*760px\)", css)
    assert "grid-template-columns: 1fr" in css
    assert "env(safe-area-inset-bottom)" in css
    assert "--tr-orange: #D64000" in css
    assert "--tr-green: #123015" in css
