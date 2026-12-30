# AGRECT progress

## Current state

Other updates of 30 Dec: all four builds done (D-141, D-142)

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
- Access phase 1: per-person access (8 parts, blocks, view/add, actions), money switches, invites, admin console, done by on records
- P1-finish: done by on harvest entries and completed tasks (set when a task is marked done, cleared when reopened); add buttons hidden without add access (IfCanAdd)
- P2a farm border: points by map tap, device location or typed coordinates; area and perimeter from PostGIS; dashed on Blocks map and Maps page
- P2b center pivots (backend): circle blocks (center + edge, PostGIS radius and buffer), pivot settings, speed calibration with the estimate rule, pluviometry, manual hour meter, settings history with old/new values (record_version.diff)
- P2d pivot logs: irrigation and fertigation runs (hours or circles, the other calculated), hour meter counted up with history, fertigation stock moves and Records › fertiliser, g/L and nutrients per ha (block net area only; litre products through the label density, migration 0044) with live preview, genset upkeep log (refuel, oil change, parts, repair), genset problem capture → alert for pivots and gensets; P2d-fix: logs keep the density, analysis and net area used at save time (migration 0045), start time in the farm's time zone
- P3a cost settings: dated wage and machine rates, count labour / count equipment switches (applied to every period), powered machines and implements, finished tasks with hours, tractor and implement that move the hour meter and post costs, Inventories › Cost settings tab (migration 0046); finished tasks keep the job and rates used when marked done (migration 0047, D-130); journal operations keep the jobs and rates used when saved (migration 0048, D-131)
- P3b pivot costs: season or date range, totals by source, per ha, per mm of water (running costs only), diesel L/h, missing prices; Compare pivots table; pivot logs keep their genset and its rate (migration 0049, D-132); shared genset diesel and running cost split by run hours, time together counted once; farm and block costs include pivot logs and gensets; partial label when prices are missing (D-133)
- P4 planting fields by crop group: cereal, trees and vines, forage, vegetables, industrial crops (migration 0050, D-134); plant density from spacing; season or exact planting date; training step only for trees and vines; cuts log for perennial forage; sprinkler settings instead of drip on pivot block setup
- P6b farm logo: Settings › Farm logo (preview, upload, replace, remove; farm settings + add), logo or initials with the farm name on the phone Today screen and in the farm menu
- P5b location on captures: "Add my location" with accuracy (or placed on the map on a computer), block found from the point, pin and Directions in the journal, kept by the offline queue (migration 0051, D-135)
- P5a daily attendance: one row per person with status, times and note, "Mark everyone present", workday hours and Late after in Settings, reminder on Today, filled/edited by, monthly totals per person (migration 0052, D-136)
- P7 product catalogue: 299 products from the three source files, search and filters, Add to my stock, own products, My stock with tap-to-change quantity, Pick from catalog on the stock screens (migration 0053, D-137)
- P6a exports: costs per pivot, irrigation and fertigation log, attendance and input stock in Excel, Word or PDF (print page); period, block and staff filters; fr/ar/en; share, download, email, 24-hour link (migrations 0054 and 0055, D-138)
- P8 design polish: 12 px minimum text, one secondary text colour, 44 px tap areas, 16 px fields on phones, notch paddings, screen and sheet motion with reduced-motion support (D-139)
- Fixes after the 28 Dec run: export links end after 24 h, owner log and revoke, amounts only when ticked; Profert doses only from its own documents; darker grey text; going back slides the left screen out; drip overview hides sections without access; week review costs include pivot logs and gensets; genset cost labelled estimated without start times; liquid products count in nutrients with their density
- Urgent fixes of 30 Dec: no scores in open field (plain plan-vs-actual rows), photos and voice notes allowed by the CSP, journal and alerts refresh without reload, new login subtitle, Sunday–Saturday weeks with Friday–Saturday shaded in AGRECT's own calendar, Journal by operation with Period and Operation filters, phone layout checked from links (D-140)
- Other updates, builds 3 and 4: Today Blocks card first with List / Satellite (alert, notification and capture markers), Weather card below with Edit (up to 5 values), top bar strip that never overlaps (+N chip, Météo · N chip below 1152 px) with its own Edit; minimum desktop width 1024 px (migration 0056, D-141)
- Other updates, builds 1 and 2: seasons named by harvest year with the span, each crop's start day set by the farmer in Settings › Seasons (default 1 September), season pickers everywhere, farm timeline September–August, crop-plan weeks on Sunday, Plan & season page per block with done vs planned timeline, today line, what's next and crop plan (migration 0057, D-142)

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
