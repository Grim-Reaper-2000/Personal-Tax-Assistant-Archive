# Governed Calendar onboarding

The current Calendar slice derives an obligation basis without asking the user to
re-enter scope, jurisdiction, accounting period, or known HighQ deadline evidence.
It is deliberately plan-only: there is no Calendar create adapter and no external
write authority.

## Derived inputs

For each entity, the server combines:

- approved service scope from the HighQ entity-scoping record;
- jurisdiction from the positively read Platform entity;
- the same verified period already used by OSR or OCT; and
- mapped HighQ deadline values as supporting evidence, never as Calendar's
  calculation authority.

The current Site 248 mapping supports Corporation Tax Return and Statutory
Accounts. It does not currently contain an Income Tax scope or deadline field, so
the plan records that mapping gap rather than inventing scope.

## Canonical path

The registered path is `GET /calendar/obligations/v1`, followed by
`POST /calendar/obligations/v1/{id}/calculated-due-dates`. A future controlled
adapter may then use `POST /calendar/due-dates/v1` and verify through
`GET /calendar/due-dates/v1`.

The caller may not supply an obligation identifier. Calendar Global Content must
return one exact match for the verified jurisdiction, service and period context.
The calculated result remains authoritative even when HighQ already contains a
deadline.

## Current boundary

GXJ configuration contains the operation-specific `calendar.content` and
`calendar.duedates` scopes, but retained live tests used the broad
`nextgencalendar` scope and were scope-blocked. Until the specific scopes are
positively exercised, the exact obligation taxonomy is bound, and create/readback
is implemented, scheduling remains blocked. The derived basis itself needs no
approval because it performs no external write.
