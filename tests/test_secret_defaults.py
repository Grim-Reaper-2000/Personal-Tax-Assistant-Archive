import pytest

import tenant_config
from tools import companies_house


def test_companies_house_requires_per_user_api_key(monkeypatch):
    monkeypatch.setattr(tenant_config, "get_ch", lambda: {"api_key": ""})

    with pytest.raises(ValueError, match="Companies House API key is not configured"):
        companies_house._ch_auth()
