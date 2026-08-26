from __future__ import annotations

import json

import pytest

from scripts.report_administration_async_candidates import (
    _load_bindings,
    build_async_lifecycle_report,
)


def _seed() -> dict:
    return {
        "capabilityId": "tr-public:seed",
        "products": ["ONESOURCE Administration"],
        "catalogue": {"title": "Accounts API"},
        "api": {"title": "Common Accounts Service", "version": "1.0"},
        "operationId": "triggerFHPredictionsForUnmappedAccounts",
        "method": "POST",
        "path": "/{chart_of_accounts_id}/accounts/predictions/job",
        "summary": "Request financial hierarchy predictions",
        "parameters": [
            {
                "name": "chart_of_accounts_id",
                "in": "path",
                "required": True,
                "type": "string",
            }
        ],
        "classification": {"readWrite": "write", "destructive": False},
        "indicators": {
            "asyncOrJob": {"inferred": True},
            "binaryOrFileResponse": {"inferred": False},
        },
    }


def test_lifecycle_report_keeps_product_tag_and_actual_api_family_distinct():
    report = build_async_lifecycle_report(
        {"schemaVersion": 1, "operations": [_seed()]}
    )

    assert report["mode"] == "async_lifecycle"
    assert report["relationshipsInferred"] is False
    item = report["items"][0]
    assert item["submit"]["products"] == ["ONESOURCE Administration"]
    assert item["submit"]["catalogue"] == "Accounts API"
    assert item["submit"]["api"] == "Common Accounts Service"
    assert item["bindingPosture"]["status"] == "blocked"


def test_empty_committed_overlay_is_a_valid_explicit_no_binding_checkpoint(tmp_path):
    path = tmp_path / "bindings.json"
    path.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "relationshipsInferred": False,
                "bindings": [],
            }
        ),
        encoding="utf-8",
    )

    assert _load_bindings(path) == []


def test_binding_loader_rejects_missing_or_inference_enabled_overlay(tmp_path):
    missing = tmp_path / "missing.json"
    with pytest.raises(FileNotFoundError, match="overlay not found"):
        _load_bindings(missing)

    path = tmp_path / "bindings.json"
    path.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "relationshipsInferred": True,
                "bindings": [],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="disable relationship inference"):
        _load_bindings(path)
