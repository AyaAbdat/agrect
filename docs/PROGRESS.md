# AGRECT progress

## Current state

Phone version and offline entry done (T78–T79)

## Done

- T01a repo skeleton, dev PostGIS 5433, /v1/health, Alembic + PostGIS, test vectors, check.ps1
- T01b frontend shell
- T03a backend auth, farm scoping, demo seed
- T03b frontend login, auth guard, logout, JWT secret check
- T04 (22 varieties)
- T05
- T06a
- T06b
- T07a
- T07b
- T07c
- T08a
- T08b
- T18-lite
- demo
- T12a
- T13
- T14a
- T14b
- T02a live at https://app.agrect.com
- T19
- T15
- T16a
- T16b
- T17
- T21
- 20 Nov deploy, commit 1f18e25
- T22
- T23a
- T23b
- T24
- T25
- T26
- T27
- T28
- T29
- T30
- T31a
- T32
- T31b
- T33a
- T34
- T33b
- T35
- T36–T53 (jobs, compare, timeline, alerts, week review, dashboards, capture, alert rules, profile, units, review fixes), pushed in add8c78
- T54 crop plan and maintenance plan backend
- T55 plans screens
- T56–T57 records (spray, fertiliser, irrigation, products) with audit-ready checks
- T58–T59 people with qualifications, training warning on spray records
- T60–T61 team tasks board
- T62–T63 block maps (layout, weeds with patches, soil water, growth stage)
- T64–T65 compliance registers (documents, lab analyses, equipment checks)
- T66–T67 season review (target yield, marketable %, water, treatments) and protocols with sign-offs
- T68–T69 alerts and tasks page, weather parameter detail with hourly series
- T70–T71 pests: traps, daily counts, thresholds, trap alert, trap page
- T72 IPM plan per block with steps, beneficials, allowed products and stock, deviations
- T73 scores: plan vs actual per block (water, crop, soil), 8-week trend
- T74–T77 compliance water permits, farm map features, audit pack (print to PDF + attachments zip), certificate files on qualifications
- T78–T79 phone version (bottom tabs, menu, stacked pages, block chips) and offline entry with sync

## Next

Team: several users per farm, roles, tasks

## Known issues

- Starlette TestClient httpx deprecation warning (harmless)
- T02 deploy deferred (D-023)
- complete check does not require per_tree emitter fields

## Acceptance checklist (MUST)

- [x] weather service with location only
- [x] GDD base/upper/method per crop with block override
- [x] irrigation logged by run time shows depth and volume matching the registry flow
- [x] water balance matches vectors and recomputes after a backdated entry
- [x] optional soil fields never block saving
- [x] observed stages as facts and the rest predicted with ranges
- [x] confirming a stage moves later predictions
- [x] every test vector passes
- [x] a block completes with only required fields
- [x] a harvest entered as crates, bins, tonnes or per valve, rows or trees gives the same kg/ha as the test vectors
- [x] a harvest inside a product's pre-harvest interval shows a warning
