# TASKS - work born from rulings

A row leaves this list only by becoming a journal entry, whose number replaces the status. Nothing here is a commitment;
order is the owner's priority. Columns: id, status (open / next / waits on ... / parked / dropped / done NNNN), size (S under
1 h, M up to half a working day, L up to one), title, source, what.

## First release
| id | status | size | title | source | what |
|----|--------|------|-------|--------|------|
| T-001 | done 0000 | M | The first version | D-001, D-002, D-003 | the lessons, their lists and the documents a stranger needs. done when: `make check` passes and every link resolves |
| T-002 | done 0007 | S | The first push | D-005, D-011 | `main` went to zabagit and to GitHub on 2026-12-30, before auditer's stamp and without a tag, as the owner ruled that day; those two are T-009. done when: a stranger can clone it and the report form opens |
| T-003 | done 0001 | S | Say how the examples may be used | Q-1 | the owner's ruling is in README "Licence", `LICENSE-examples` and D-008. done when: all three say the same |
| T-004 | done 0002 | S | The lessons are synced before the review | D-003, T-002 | the stamp holds for one commit, so what the private notes gained since the first version comes in before it, every added line read. done when: a dry run of the script has nothing left to write from the notes as they were read |
| T-005 | done 0003 | L | The lessons corrected after auditer's review | T-002 | each of the 67 findings in a lesson is fixed in the private notes first (D-003), then synced once. done when: every finding is fixed or declined with a reason, and a dry run of the script has nothing left to write |
| T-006 | done 0007 | S | The next kit goes in before the first push | T-002 | the upgrade as its own commit, the read-through record after it. What auditer says of it is in T-009. done when: `make docs-check` passes with the new kit |
| T-007 | waits on T-009, llm_slop_rules:handoff 2026-12-24 | S | A ninth folder, `security/` | D-001, D-003 | the private notes have a ninth set, sorted by what the code does; journal 0004 lists the work. done when: the script has written the folder, every added line is read, and each file that entry 0004 lists names it |
| T-008 | done 0006 | S | Seven repairs after auditer's second look | T-002 | six findings in lessons and one by hand, repaired in the private notes (D-003). done when: the script has brought over those lessons and no other (D-010) |
| T-009 | waits on auditer:T-157 | S | The stamp and the first tag | T-002, D-012 | the kit 2.44.2 is in since 2027-01-01, with its read-through record; auditer reads next. A stamp is committed alone. A finding in a lesson is repaired in the private notes, and the script brings over that lesson and no other, as in 0006; one in the kit goes to llm_slop_rules; then the read-through record and one letter to auditer. The owner signs and pushes the tag `v0.1.0`. done when: `make release-check` has no FAIL and the tag is in both places |
