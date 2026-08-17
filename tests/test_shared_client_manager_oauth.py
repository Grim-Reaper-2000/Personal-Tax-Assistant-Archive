import pytest

import request_context
from tools.onesource_oauth_contract import (
    compose_scopes,
    product_scopes,
    resolved_client_manager_context,
    resolved_client_manager_id,
)


def _ctx(product: str, mode: str, client_id: str | None = None) -> dict:
    return {
        "product": product,
        "client_manager": {
            "mode": mode,
            "client": {"id": client_id} if client_id else None,
        },
    }


@pytest.fixture(autouse=True)
def _clear_context():
    # set_structured_context resets both structured and resolved product contexts.
    request_context.set_structured_context({})
    yield
    request_context.set_structured_context({})


def test_client_manager_scope_contract_is_comma_separated():
    assert compose_scopes("urn:tr:onesource:auth:api:datahub", "1234") == (
        "urn:tr:onesource:auth:api:datahub,"
        "urn:tr:onesourcetax:auth:client:1234"
    )


@pytest.mark.parametrize("product", ["dataflow", "datahub", "calendar", "glm"])
def test_client_manager_products_add_resolved_client_scope(product):
    request_context.set_resolved_product_context(product, _ctx(product, "required", "client-17"))
    scopes, client_id = product_scopes(product, f"scope:{product}")
    assert client_id == "client-17"
    assert scopes == f"scope:{product},urn:tr:onesourcetax:auth:client:client-17"


@pytest.mark.parametrize("product", ["otp", "osr"])
def test_not_used_products_do_not_add_client_scope(product):
    request_context.set_resolved_product_context(product, _ctx(product, "not_used"))
    scopes, client_id = product_scopes(product, f"scope:{product}")
    assert client_id == ""
    assert scopes == f"scope:{product}"


def test_required_client_manager_context_fails_closed_without_client():
    request_context.set_resolved_product_context("dataflow", _ctx("dataflow", "required"))
    with pytest.raises(RuntimeError, match="requires Client Manager context"):
        resolved_client_manager_id("dataflow")


def test_explicit_surface_client_is_used_when_present():
    request_context.set_structured_context({
        "client_manager": {"client_id": "surface-client"},
    })
    assert resolved_client_manager_id("calendar") == "surface-client"


def test_resolved_client_manager_context_preserves_business_client_number():
    request_context.set_resolved_product_context("oct", {
        "client_manager": {
            "mode": "required",
            "client": {"id": 17, "number": "NORTHSTAR"},
        }
    })

    assert resolved_client_manager_context("oct") == ("17", "NORTHSTAR")
