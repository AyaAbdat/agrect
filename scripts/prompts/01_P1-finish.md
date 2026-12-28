TASK P1-finish: finish phase 1 (people and access)
READ FIRST: .cursor/rules/agrect.mdc, docs/DECISIONS.md (D-123, D-124, D-125), backend/app/core/access.py, backend/app/core/doneby.py, backend/app/modules/tasks/{router,service}.py, frontend/src/lib/access.ts, frontend/src/features/team/DoneByField.tsx, frontend/src/features/harvest/RegisterHarvestDrawer.tsx, frontend/src/features/team/TasksTab.tsx
GOAL: "Done by" can be set on harvest entries and completed tasks; people without add access do not see add buttons.

SPEC
1) Backend tasks: PATCH /v1/farms/{farm_id}/tasks/{id} takes the current user. When status changes to "done" and the body has no done_by_worker_id, set done_by_worker_id = doneby.resolve(db, farm.id, user, None); when status leaves "done", clear it. Test: a member marks a task done -> done_by.name is their person; owner picks Omar -> differs true.
2) Frontend:
   - RegisterHarvestDrawer: <DoneByField> at the top of the form, value sent as done_by_worker_id, pre-filled from entry.done_by.worker_id when editing. Add done_by to the HarvestEntry type.
   - TasksTab: Task type gets done_by; the task drawer shows <DoneByField> when the task is done and sends done_by_worker_id; done cards show "Done by: <doneByText>".
   - New component frontend/src/components/IfCanAdd.tsx: `<IfCanAdd part action>` renders children only when canAdd(access, part, action). Wrap the primary add buttons: SoilWater and IrrigationLog "Log irrigation" (irrigation_fertigation, add_logs); Harvest "Register harvest" (growth_harvest, add_logs); Pests add trap (pests_spraying, add_logs); Station "Add pump" (irrigation_fertigation); Products "Add product" (pests_spraying); Stock "Move stock" (pests_spraying, add_logs); Machines "Add machine" (pivots_gensets); Stages confirm (growth_harvest, add_logs); Maintenance add (pivots_gensets, add_logs); IPM add (pests_spraying); Protocols add and Records new (records_compliance).
3) Docs: PROGRESS updated.
PATTERNS: backend/app/modules/harvest/service.py (done_by already stored), frontend/src/features/soilwater/LogIrrigationDrawer.tsx (DoneByField already used), frontend/src/features/blocks/BlocksPage.tsx (AddBlockLink hides by access).
ACCEPTANCE
- [ ] PATCH task to done by a member without done_by -> done_by.worker_id = that member's person; back to todo -> done_by null.
- [ ] Harvest create/edit sends done_by_worker_id; list shows "Name · entered by X" when they differ.
- [ ] A member with view only sees none of the wrapped add buttons; the owner sees all of them.
- [ ] check.ps1 ALL CHECKS PASSED.
DO NOT: change access rules or migrations; add dependencies; commit.
VERIFY: ./scripts/check.ps1 -> "ALL CHECKS PASSED". In the browser: invite a person with view only on Blocks; signed in as them, no "Add block" button.
FINISH: the report format from the preamble, (a) to (d). Do not commit.
