# Review pass (you are a senior reviewer, unattended)

Another developer just implemented the task below in this working tree. The changes are NOT
committed: see them with `git status` and `git diff` (and read new untracked files in full).

Review them as if this were going to production for paying farm companies, then FIX what you
find (you are allowed to edit), keeping strictly to the task's scope:
1. Task fit: every SPEC and ACCEPTANCE item of the task is implemented; nothing outside the task
   was added or changed.
2. Correctness: formulas match the task exactly, Decimal used, edge cases (zero, null, negative,
   missing data -> "not_enough_data"), time zones (farm-local days), If-Match/versioning.
3. Security: farm scoping on every query and route; ROUTE_PARTS entries with the right part and
   write action; 404 for other farms, 403 for missing part, view-only cannot write; money only in
   `dzd` keys; inputs validated; no secrets; files checked by magic bytes.
4. Tests: each rule above has a test; vectors added (never changed) in shared/test_vectors.json;
   no weakened or skipped tests.
5. Frontend: no hard-coded text (fr/ar/en keys all present), RTL-safe classes, loading/empty/error
   states, numbers from the API with source labels, nothing computed in the browser, 44 px taps,
   12 px minimum text.
6. Docs: DECISIONS entry and PROGRESS updated as the task asks.

Then run `./scripts/check.ps1` until it ends with `ALL CHECKS PASSED`.
Never run git commit, push, reset, clean, checkout, switch, stash or rebase.

End with:
REVIEW REPORT
- Problems found (severity high / medium / low) and what you changed for each.
- Problems found but NOT fixed, and why.
- ACCEPTANCE items: PASS / FAIL / NOT VERIFIED.
- check.ps1 result.

---

The task that was implemented:

