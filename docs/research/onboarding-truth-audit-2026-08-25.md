# Client onboarding implementation truth audit — 2026-08-25

This note distinguishes implemented code, retained live evidence and current
boundaries for the flagship firm onboarding path.

## 1. OCT common-entity hydration

**Status: implemented API orchestration and positive-readback logic; contract and
in-memory transport tested; no retained live tenant execution of the Edit Entities
write was found.**

The coordinator first creates and positively reads the Platform entity. It passes
that readback to `OneSourceOctEditEntitiesCapability`, which uses the Platform
`unit_guid` as the shared OCT entity identifier. The fixed sequence is:

1. read Platform entity and verify the requested product associations;
2. GET the existing OCT entity and inspect `name`, `shortName`, `jurisdictionId`
   and `legalEntityType`;
3. if incomplete, update the existing OCT entity through the canonical Edit
   Entities operation, requiring HTTP 204;
4. GET the OCT entity again and compare every sent value plus all four required
   fields before declaring application readiness.

The execution evidence action IDs are `platform.entity.create_associate`,
`oct.entity.readiness.initial` and `oct.edit_entities.hydrate`. Name and short name
may be sourced from the exact Platform fields. Jurisdiction ID and legal entity
type must come from verified OCT-specific context. The adapter deliberately does
not translate similar-looking Platform country, type, industry or business fields
into OCT vocabularies.

## 2. DataFlow EMEA and OAuth scope

**Status: the removed AMERS-only denial was based on catalogue geography metadata,
not a runtime failure.**

The public catalogue still records AMERS-only availability. However, the retained
GXJ live-validation ledger is configured as EMEA and contains 22 successful
DataFlow App reads, including clients, requests, codes, providers, templates and
periods. Those calls used
`urn:tr:onesource:auth:api:nextgendataflow`.

That is positive evidence that EMEA routing and the documented scope work for the
observed read operations. It is not evidence that request creation is entitled or
permitted. Write permission, feature readiness, exact workspace/tenant allowlist,
approval, idempotency checks and positive request-detail readback remain separate
gates. The adapter now routes any tenant with those live gates rather than denying
all non-AMERS tenants from catalogue metadata alone.

## 3. Calendar onboarding

**Status: useful obligation basis implemented as server-derived plan-only output;
external scheduling is not implemented or authorized.**

The plan now derives Calendar work from approved HighQ service scope, the
positively read Platform jurisdiction and the existing OSR/OCT period. It records
mapped HighQ deadlines as evidence only. Calendar Global Content remains the
authority for the exact obligation and calculated dates.

The canonical operation path is:

- `GET /calendar/obligations/v1`;
- `POST /calendar/obligations/v1/{id}/calculated-due-dates`;
- future controlled scheduling with `POST /calendar/due-dates/v1`;
- positive readback with `GET /calendar/due-dates/v1`.

The current Site 248 mapping and Acme fixture contain Corporation Tax Return and
Statutory Accounts scope. They do not contain Income Tax scope or an Income Tax
deadline, so the plan explicitly reports that gap. It does not infer Income Tax
from another service or ask for a manually supplied Calendar obligation ID.

GXJ configuration contains candidate operation-specific `calendar.content` and
`calendar.duedates` scopes, but the retained Calendar reads were attempted with
the broad `nextgencalendar` scope and returned `AUTH_SCOPE_BLOCKED`. The two
specific scopes have no retained positive live validation. Until they are tested,
one exact Calendar content match is proven and a create/readback adapter exists,
the plan correctly stops before any external write.
