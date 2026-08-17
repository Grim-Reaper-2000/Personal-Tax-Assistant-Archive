import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from tools.calendar_contract import get_due_date_via_collection


def test_get_due_date_pages_documented_collection_until_match():
    calls = []

    async def get_due_dates(*, limit, offset):
        calls.append((limit, offset))
        if offset == 0:
            return {
                "due_dates": [{"id": "a"}, {"id": "b"}],
                "has_more": True,
                "next_offset": 2,
                "total": 3,
            }
        return {
            "due_dates": [{"id": "target", "status": "Open"}],
            "has_more": False,
            "total": 3,
        }

    module = SimpleNamespace(onesource_get_due_dates=get_due_dates)
    result = asyncio.run(get_due_date_via_collection(module, "target"))

    assert result == {"id": "target", "status": "Open"}
    assert calls == [(100, 0), (100, 2)]


def test_get_due_date_reports_not_found_after_collection_exhausted():
    async def get_due_dates(*, limit, offset):
        return {"due_dates": [{"id": "other"}], "has_more": False, "total": 1}

    module = SimpleNamespace(onesource_get_due_dates=get_due_dates)
    result = asyncio.run(get_due_date_via_collection(module, "missing"))

    assert result["error"] == "due_date_not_found"
    assert result["scanned"] == 1
