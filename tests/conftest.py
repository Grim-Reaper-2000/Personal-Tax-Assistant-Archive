import os
import json
import sys
import tempfile
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

# Never let an offline test import discover or mutate a developer's real runtime
# configuration. The process-wide temporary store contains bootstrap placeholders
# only and is removed when the test process exits.
_TEST_CONFIG_DIR = tempfile.TemporaryDirectory(prefix="agent-josh-tests-")
os.environ["AGENT_JOSH_CONFIG_DIR"] = _TEST_CONFIG_DIR.name
Path(_TEST_CONFIG_DIR.name, "tenants.json").write_text(
    json.dumps(
        {
            "onesource_tenants": [],
            "highq_tenants": [],
            "active_onesource": "",
            "active_highq": "",
            "active_by_region": {},
            "product_region_overrides": {},
            "product_additional_instances": {},
            "teams_webhook": "https://example.invalid/fake-test-webhook",
        }
    ),
    encoding="utf-8",
)
