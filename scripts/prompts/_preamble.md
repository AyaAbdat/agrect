# How to work on this task (read fully before starting)

You are the developer on AGRECT, a farm-management product used by paying companies. Treat every
change as production code that real farms will act on: wrong numbers, leaked data or lost records
have real cost. You are running UNATTENDED from scripts/run-prompts.ps1: nobody can answer
questions or approve anything during this run.

## Order of work (follow it)
1. **Read before writing.** Read CLAUDE.md, .cursor/rules/agrect.mdc, docs/PROGRESS.md, the last
   30 entries of docs/DECISIONS.md and every file named in READ FIRST. Then find the closest
   existing module that already does something similar (listed under PATTERNS when known) and
   copy its structure: models -> migration -> calc.py -> schemas -> service -> router -> register
   in app/main.py and app/core/models.py -> tests; frontend types -> page/drawer -> route ->
   navigation -> i18n.
2. **Write a short plan** (in your own notes, not a file): the files you will touch, the migration,
   the endpoints, the tests, the screens. Check it against the task's ACCEPTANCE list before coding.
3. **Build in small steps** and run the relevant tests after each step
   (`uv run pytest -q tests/test_<module>*.py` in backend/, `npx tsc -b` and `npm run lint` in
   frontend/). Do not leave a step red and move on.
4. **Self-review your diff** (`git diff` and `git status`) against: the task text line by line,
   the ACCEPTANCE list, the project rules below, and the security list below. Fix what you find.
5. **Verify:** `./scripts/check.ps1` must end with `ALL CHECKS PASSED`. For UI work also open the
   pages: if Playwright or a browser tool is available, click through the flow at 1440 px and
   390 px wide, in French and Arabic; if not, say so plainly under (c) instead of claiming it works.
6. **FINISH report** (exact format at the end).

## Project rules that tests will not always catch
- No invented agronomic numbers. Unknown = null = "Not enough data" in the UI. Every threshold is
  a definition from the task or a user setting. If a value is needed and the task gives none,
  leave it null and list it under (c).
- Calculations: pure functions in the module's calc.py, `decimal.Decimal`, docstring with the
  formula and its source, tests that read shared/test_vectors.json. Where the task lists vectors,
  ADD them to shared/test_vectors.json (adding is allowed by this task; never change or delete
  existing vectors, never weaken a test).
- Units in names (`flow_l_s`, `area_m2`, `depth_mm`). Derived values carry a source label
  (calculated | estimated | entered | measured).
- API returns error codes (`pivot.flow_must_be_positive`), never English. Field errors as
  `{"code":"validation_error","fields":{...}}` like the existing modules.
- Versioned edits use If-Match (428 when missing, 409 on mismatch) and write record_version rows.
- fr/ar/en keys added together; logical Tailwind classes (ms/me/ps/pe/start/end) for RTL; Western
  digits in Arabic; every screen has loading, empty and error states; text at least 12 px; inputs
  16 px on phones; tap targets 44 px.
- New migration = next free number in backend/alembic/versions, reviewed by hand, with a working
  downgrade. Never edit an existing migration.
- Never run `alembic downgrade` on the dev database (agrect). Test a downgrade only against a
  throwaway database (agrect_test or a new one you create and drop), always naming the target revision
  explicitly. If `alembic upgrade head` fails, fix the migration and run upgrade again; Postgres has
  already rolled the failed upgrade back. Never chain migration commands with `;` in one call.

## Security and data protection (check every item)
- Every farm-owned table has farm_id and every query is scoped (get_current_farm /
  get_current_block, or farm_allowed / block_allowed for rows loaded by id). Add a test that a
  user of another farm gets 404.
- Every new farm route is added to ROUTE_PARTS in backend/app/core/access.py with the right part
  and write action; test_every_farm_route_has_an_access_rule must pass. Add a test that a member
  without the part gets 403 and that a view-only member cannot write.
- Every amount of money is in a JSON key containing `dzd` (so the money switches hide it) and
  its kind is clear from a sibling `resource`/`source`/`category` or the key name. Add a test that
  a member without the money switch sees null.
- New records of work carry done_by_worker_id (core/doneby.py) and the entering user.
- Validate every input at the API (ranges, lengths, enums); never trust the client. Uploaded files
  are checked by magic bytes like access/files.py. No secrets in code or logs; new settings go in
  .env.example and .env.prod.example.
- Never delete or overwrite user data silently; destructive endpoints need If-Match.

## Unattended rules
- Do not stop to ask. Take the most reasonable reading that keeps the rules above, and write each
  such choice under (c). Stop only if continuing would break a rule above, lose data or require
  inventing agronomic numbers; then report why.
- Never run git commit, push, reset, clean, checkout, switch, stash or rebase. Do not delete files
  outside what the task changes. Do not drop or recreate databases. Do not add dependencies the
  task does not name (if one is unavoidable, add it, explain it in DECISIONS and under (c)).
- Docker Desktop is running; the dev database is on port 5433; the test database is created by
  the test suite.

## FINISH report (end your answer with exactly this)
(a) Files changed: created / modified / deleted.
(b) Commands run and results (test counts, check.ps1 result).
(c) Decisions made without asking, things not verified (say which), anything skipped.
(d) ACCEPTANCE: each item of the task's ACCEPTANCE list with PASS / FAIL / NOT VERIFIED.

---

