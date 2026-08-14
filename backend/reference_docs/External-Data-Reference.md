# External Data Sources — Companies House, HMRC Manuals, UK Legislation

**Last updated:** 2026-08-07

---

## 1. Companies House

Public UK company registry API — no ONESOURCE tenant credentials needed, just a free Companies House API key (Basic auth, key as username, blank password).

```
ch_search(company_name, items_per_page?)        - search by name, returns company_number for each match
ch_lookup(registration_number)                  - full company profile: name, address, incorporation date,
                                                   SIC codes, active director count, accounts reference date
ch_get_officers(registration_number)            - current directors/officers
ch_get_filed_accounts(registration_number, max_results?)  - recent filing history + document_metadata URLs
```

**Typical flow when given a name, not a number:** `ch_search(name)` → pick the right match → `ch_lookup(number)` for full profile, `ch_get_officers`/`ch_get_filed_accounts` as needed.

**Free and effectively unlimited** for normal use — no meaningful rate-limit concerns.

---

## 2. HMRC Manuals

Search and retrieve full text from HMRC's internal guidance manuals, sourced from GOV.UK's content API. No auth required (public content).

```
search_hmrc_manual(query, manual?)     - manual: CTM, BIM, CA, INTM, CFM, CG. Returns matching section
                                          titles + IDs. query is REQUIRED - always call this before
                                          get_hmrc_section, never guess a section ID.
get_hmrc_section(manual_slug, section_id)  - full text of a specific section, e.g.
                                          manual_slug='corporate-tax-manual', section_id='CTM01005'
```

**Manual coverage:** CTM (Corporate Tax), BIM (Business Income), CA (Capital Allowances), INTM (International), CFM (Corporate Finance), CG (Capital Gains).

**Always cite the section ID** when giving an answer sourced from a manual — never state HMRC guidance from memory without a live lookup, since manual content and section numbering can change.

---

## 3. UK Legislation (legislation.gov.uk)

```
search_legislation(query, leg_type?, year?)     - leg_type defaults to 'ukpga' (UK Public General Acts)
get_legislation_section(leg_type, year, number, section)  - exact text of a provision, e.g.
                                                  get_legislation_section('ukpga', 2009, 4, 1) = s1 CTA 2009
```

**Coverage:** CTA 2009, CTA 2010, TCGA 1992, TIOPA 2010, and other UK tax acts available via legislation.gov.uk's public API.

**Not currently covered:** EUR-Lex (EU directives — Pillar Two/ATAD/DAC6 source material) and OECD Model Rules. If a question needs EU-level source text rather than UK domestic legislation, say so explicitly rather than answering from general knowledge.

---

## 4. Combining Sources

The strongest answers to "is X deductible/relievable" style questions combine all three: HMRC manual guidance (practical interpretation) + the underlying statutory provision (legal authority) + Companies House data where the question is entity-specific (e.g. incorporation date affecting which rules apply). Always show which source backed which part of the answer — don't blend them into one uncited claim.
