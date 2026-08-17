import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_list_jobs_uses_canonical_discovery_controls(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_list_jobs(
        filter="status eq 'COMPLETED'", sort="created_at desc", offset=50, limit=25
    )

    assert result == {"items": []}
    assert calls == [(
        "data-hub/v1/jobs",
        {"offset": 50, "limit": 25, "filter": "status eq 'COMPLETED'", "sort": "created_at desc"},
    )]


@pytest.mark.anyio
async def test_create_job_uses_only_canonical_fields(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": "job-1"}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)

    result = await dh_module.dh_create_job(
        template_id="t" * 24,
        ingestion_id="i" * 24,
        name="FY25 TB job",
        year=2025,
        period=12,
    )

    assert result == {"id": "job-1"}
    assert calls == [(
        "data-hub/v1/jobs",
        {
            "name": "FY25 TB job",
            "status": "STARTED",
            "template_id": "t" * 24,
            "ingest_id": "i" * 24,
            "year": 2025,
            "period": 12,
        },
    )]


@pytest.mark.anyio
async def test_update_job_emits_only_supplied_canonical_fields(monkeypatch):
    captured = {}

    class FakeResponse:
        is_success = True
        status_code = 200
        text = ""
        def json(self):
            return {"ok": True}

    class FakeClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def patch(self, url, headers, json, timeout):
            captured.update({"url": url, "json": json})
            return FakeResponse()

    async def fake_token():
        return "token"

    monkeypatch.setattr(dh_module, "_get_dh_token", fake_token)
    monkeypatch.setattr(dh_module, "_dh_base", lambda: "https://example.test")
    monkeypatch.setattr(dh_module.httpx, "AsyncClient", lambda *args, **kwargs: FakeClient())

    result = await dh_module.dh_update_job(
        "job-1",
        name="Renamed",
        status="STARTED",
        ingestion_id="i" * 24,
    )

    assert result == {"ok": True}
    assert captured == {
        "url": "https://example.test/data-hub/v1/jobs/job-1",
        "json": {"name": "Renamed", "status": "STARTED", "ingest_id": "i" * 24},
    }


@pytest.mark.anyio
async def test_update_job_without_fields_fails_before_http(monkeypatch):
    called = False

    class ShouldNotCreateClient:
        def __init__(self, *args, **kwargs):
            nonlocal called
            called = True

    monkeypatch.setattr(dh_module.httpx, "AsyncClient", ShouldNotCreateClient)

    result = await dh_module.dh_update_job("job-1")

    assert result["error"] == "no_job_fields"
    assert called is False


def test_job_tool_schemas_remove_free_form_params_and_use_status_enum():
    list_tool = _tool("dh_list_jobs")
    list_props = list_tool["input_schema"]["properties"]
    assert set(list_props) == {"filter", "sort", "offset", "limit"}
    assert list_props["offset"]["minimum"] == 0
    assert list_props["limit"]["minimum"] == 1
    assert list_tool.get("authorization", {}).get("risk") != "externally_consequential"

    create_tool = _tool("dh_create_job")
    create_props = create_tool["input_schema"]["properties"]
    assert set(create_props) == {
        "template_id", "ingestion_id", "name", "year", "period", "status"
    }
    assert "params" not in create_props
    assert create_props["status"]["enum"] == [
        "STAGED", "STARTED", "PROCESSING", "COMPLETED", "FAILED"
    ]
    assert create_props["status"]["default"] == "STARTED"

    update_tool = _tool("dh_update_job")
    update_props = update_tool["input_schema"]["properties"]
    assert set(update_props) == {
        "job_id", "name", "status", "year", "period", "template_id", "ingestion_id"
    }
    assert "params" not in update_props
    assert "staged" in update_tool["description"].lower()

    assert "dh_list_jobs" in ALL_HANDLERS
    assert "dh_create_job" in ALL_HANDLERS
    assert "dh_update_job" in ALL_HANDLERS
