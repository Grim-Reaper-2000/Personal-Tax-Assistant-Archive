"""Calendar contract corrections derived from the canonical API specification.

The published Calendar Due Dates Management API defines:
- GET /calendar/due-dates/v1 for searching/listing due dates;
- PATCH /calendar/due-dates/v1/{id} for updating one due date;
- no GET-by-id operation; and
- no DELETE due-date operation.

Keep Agent Josh on that supported surface: derive the convenience get-by-id action by
paging the documented collection endpoint, and remove the unsupported delete action from
the runtime catalogue.
"""

from __future__ import annotations

from typing import Any


async def get_due_date_via_collection(platform_module: Any, due_date_id: str) -> dict:
    """Find one due date by ID using the documented collection GET.

    The API does not expose GET /due-dates/v1/{id}.  We therefore page the documented
    GET /due-dates/v1 operation until the requested ID is found or the result set is
    exhausted.  The existing collection tool already preserves pagination metadata and
    normalises each row.
    """
    wanted = str(due_date_id or "").strip()
    if not wanted:
        return {"error": "due_date_id is required"}

    offset = 0
    limit = 100
    scanned = 0
    seen_offsets: set[int] = set()

    while offset not in seen_offsets:
        seen_offsets.add(offset)
        page = await platform_module.onesource_get_due_dates(limit=limit, offset=offset)
        if not isinstance(page, dict):
            return {"error": "calendar_due_date_lookup_failed", "detail": page}
        if page.get("error"):
            return page

        rows = page.get("due_dates") or []
        if not isinstance(rows, list):
            return {
                "error": "calendar_due_date_lookup_failed",
                "message": "Calendar collection response did not contain a due_dates list.",
            }

        scanned += len(rows)
        match = next(
            (row for row in rows if isinstance(row, dict) and str(row.get("id", "")) == wanted),
            None,
        )
        if match is not None:
            return match

        if not page.get("has_more") or not rows:
            break

        next_offset = page.get("next_offset", offset + limit)
        try:
            next_offset = int(next_offset)
        except (TypeError, ValueError):
            next_offset = offset + limit
        if next_offset <= offset:
            break
        offset = next_offset

    return {
        "error": "due_date_not_found",
        "due_date_id": wanted,
        "scanned": scanned,
        "message": "No due date with that ID was found in the documented Calendar collection endpoint.",
    }


def install_calendar_contract(platform_module: Any) -> None:
    """Mutate the legacy Platform module to match the canonical Calendar contract."""
    # DELETE /calendar/due-dates/v1/{id} is not in the canonical API. Do not expose a
    # destructive action that the documented product surface does not support.
    platform_module.TOOLS[:] = [
        tool for tool in platform_module.TOOLS
        if tool.get("name") != "onesource_delete_due_date"
    ]
    platform_module.HANDLERS.pop("onesource_delete_due_date", None)

    # Preserve the useful get-by-id UX, but implement it as a derived helper over the
    # documented collection GET instead of calling an invented GET-by-id route.
    for tool in platform_module.TOOLS:
        if tool.get("name") == "onesource_get_due_date":
            tool["description"] = (
                "Find a single ONESOURCE Calendar due date by ID by paging the documented "
                "due-date collection endpoint."
            )
            break

    platform_module.HANDLERS["onesource_get_due_date"] = (
        lambda args: get_due_date_via_collection(platform_module, **args)
    )
