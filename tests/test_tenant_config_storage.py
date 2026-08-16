from copy import deepcopy
import json
from pathlib import Path

import pytest

import tenant_config


FAKE_SECRET = "fake-secret-for-offline-tests"


def _config(tenant_id: str = "gxj", *, route: str = "emea") -> dict:
    return {
        "onesource_tenants": [
            {
                "id": tenant_id,
                "label": f"Tenant {tenant_id.upper()}",
                "region": route,
                "oct_client_id": "fake-client-id",
                "oct_client_secret": FAKE_SECRET,
                "product_credentials": {"osr": {"client_secret": FAKE_SECRET}},
            }
        ],
        "highq_tenants": [],
        "active_onesource": tenant_id,
        "active_highq": "",
        "active_by_region": {route: tenant_id},
        "product_region_overrides": {"oct": route, "osr": route},
        "product_additional_instances": {"oct": [tenant_id]},
        "open_arena": {"token": FAKE_SECRET},
        "teams_webhook": "https://example.invalid/fake-test-webhook",
    }


@pytest.fixture(autouse=True)
def restore_tenant_config_state():
    original = (
        deepcopy(tenant_config._data),
        tenant_config._config_file,
        tenant_config._config_source,
    )
    yield
    tenant_config._data, tenant_config._config_file, tenant_config._config_source = original


def _load_with(monkeypatch, stable_dir: Path, legacy_paths: list[Path]) -> None:
    monkeypatch.setenv(tenant_config.CONFIG_DIR_ENV, str(stable_dir))
    monkeypatch.setattr(tenant_config, "_legacy_config_candidates", lambda: legacy_paths)
    tenant_config.load()


def test_two_repository_roots_resolve_the_same_stable_path(monkeypatch, tmp_path):
    stable_dir = tmp_path / "per-user"
    root_a = tmp_path / "clone-a" / "backend"
    root_b = tmp_path / "clone-b" / "backend"
    root_a.mkdir(parents=True)
    root_b.mkdir(parents=True)

    monkeypatch.setenv(tenant_config.CONFIG_DIR_ENV, str(stable_dir))
    first = tenant_config.get_config_path()
    monkeypatch.setattr(tenant_config, "__file__", str(root_b / "tenant_config.py"))
    second = tenant_config.get_config_path()

    assert first == second == stable_dir / "tenants.json"


def test_safe_legacy_migration_preserves_product_routing(monkeypatch, tmp_path):
    legacy = tmp_path / "clone" / "backend" / "tenants.json"
    legacy.parent.mkdir(parents=True)
    expected = _config()
    legacy.write_text(json.dumps(expected), encoding="utf-8")

    stable_dir = tmp_path / "stable"
    _load_with(monkeypatch, stable_dir, [legacy])

    assert json.loads((stable_dir / "tenants.json").read_text(encoding="utf-8")) == expected
    assert tenant_config.get_product_tenant("oct")["id"] == "gxj"
    diagnostics = tenant_config.get_config_diagnostics()
    assert diagnostics["source"] == "migrated_legacy_config"
    assert diagnostics["product_region_overrides"] == {"oct": "emea", "osr": "emea"}
    assert diagnostics["product_additional_instances"] == {"oct": ["gxj"]}


def test_populated_stable_config_is_never_overwritten(monkeypatch, tmp_path):
    stable_dir = tmp_path / "stable"
    stable_dir.mkdir()
    stable = _config("stable")
    stable_path = stable_dir / "tenants.json"
    stable_path.write_text(json.dumps(stable), encoding="utf-8")
    legacy = tmp_path / "clone" / "backend" / "tenants.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text(json.dumps(_config("legacy")), encoding="utf-8")

    before = stable_path.read_bytes()
    _load_with(monkeypatch, stable_dir, [legacy])

    assert stable_path.read_bytes() == before
    assert tenant_config.get_onesource()["id"] == "stable"
    assert tenant_config.get_config_diagnostics()["source"] == "stable_config"


def test_conflicting_legacy_configs_fail_without_creating_stable_config(monkeypatch, tmp_path):
    legacy_a = tmp_path / "clone-a" / "backend" / "tenants.json"
    legacy_b = tmp_path / "clone-b" / "backend" / "tenants.json"
    for path, value in ((legacy_a, _config("gxj")), (legacy_b, _config("6y9", route="amer"))):
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(value), encoding="utf-8")
    stable_dir = tmp_path / "stable"

    with pytest.raises(tenant_config.ConfigMigrationAmbiguityError) as error:
        _load_with(monkeypatch, stable_dir, [legacy_a, legacy_b])

    assert str(legacy_a) in str(error.value)
    assert str(legacy_b) in str(error.value)
    assert not (stable_dir / "tenants.json").exists()
    assert FAKE_SECRET not in str(error.value)


def test_identical_legacy_configs_are_not_ambiguous(monkeypatch, tmp_path):
    value = _config()
    paths = [tmp_path / name / "backend" / "tenants.json" for name in ("clone-a", "clone-b")]
    for path, indent in zip(paths, (4, None)):
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(value, indent=indent), encoding="utf-8")

    stable_dir = tmp_path / "stable"
    _load_with(monkeypatch, stable_dir, paths)

    assert tenant_config.get_onesource()["id"] == "gxj"
    assert (stable_dir / "tenants.json").exists()


def test_missing_config_bootstraps_safely(monkeypatch, tmp_path):
    stable_dir = tmp_path / "stable"
    monkeypatch.setattr(tenant_config, "_default_data", lambda: _config("default"))
    _load_with(monkeypatch, stable_dir, [])

    assert (stable_dir / "tenants.json").exists()
    assert tenant_config.get_config_diagnostics()["source"] == "environment_bootstrap"
    assert tenant_config.get_onesource()["id"] == "default"


def test_environment_bootstrap_contains_no_embedded_external_credentials(monkeypatch):
    import dotenv

    monkeypatch.setattr(dotenv, "load_dotenv", lambda: False)
    for name in (
        "OPEN_ARENA_TOKEN",
        "OPEN_ARENA_WORKFLOW_ID",
        "ONESOURCE_OCT_CLIENT_ID",
        "ONESOURCE_OCT_CLIENT_SECRET",
        "ONESOURCE_SR_CLIENT_ID",
        "ONESOURCE_SR_CLIENT_SECRET",
        "ONESOURCE_OTP_CLIENT_ID",
        "ONESOURCE_OTP_CLIENT_SECRET",
        "HIGHQ_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    data = tenant_config._default_data()
    secret_values = [
        data["companies_house"]["api_key"],
        data["open_arena"]["token"],
        data["open_arena"]["workflow_id"],
        data["teams_webhook"],
        data["highq_tenants"][0]["api_key"],
    ]
    for product in ("oct", "osr", "otp"):
        secret_values.extend(
            (
                data["onesource_tenants"][0][f"{product}_client_id"],
                data["onesource_tenants"][0][f"{product}_client_secret"],
            )
        )

    assert secret_values and all(value == "" for value in secret_values)


def test_diagnostics_never_expose_secret_material(monkeypatch, tmp_path):
    stable_dir = tmp_path / "stable"
    stable_dir.mkdir()
    (stable_dir / "tenants.json").write_text(json.dumps(_config()), encoding="utf-8")
    _load_with(monkeypatch, stable_dir, [])

    diagnostics_text = json.dumps(tenant_config.get_config_diagnostics())
    forbidden_terms = (
        FAKE_SECRET,
        "client_secret",
        "client_id",
        "api_key",
        "token",
        "fingerprint",
        "has_secret",
    )
    assert all(term not in diagnostics_text for term in forbidden_terms)
    assert "Tenant GXJ" in diagnostics_text
    assert tenant_config.get_config_diagnostics()["config_path"] == str(
        (stable_dir / "tenants.json").resolve()
    )
