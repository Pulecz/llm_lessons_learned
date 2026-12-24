# 0004 - A ninth folder, `security/`, after the first push

- **Date:** 2026-12-24
- **Commits:** this commit
- **Tier:** 1
- **Decisions:** D-001 and D-003 stand; the ninth set gets a row of its own when the folder comes
- **Done when:** T-007 is filed, and this entry holds what its work needs.

> Plain English: the private notes have a ninth set since today, about security. It becomes a folder here, but only after the first
> push. This entry keeps what has to be done then, since the letter that asked for it is removed once it is filed.

## What + why
The new set has 17 lessons about files, programs, names, logins, limits and servers. Each comes from a fault that a project had and
fixed. The other eight sets are sorted by language or kind of screen, this one by what the code does.

The request is accepted as T-007 and waits on two things:
- **The first push (T-002).** auditer's stamp holds for one commit, and new lessons before it would need another review.
- **The script.** It writes the lesson folders (D-003) and does not know the ninth set yet. That part is asked of the standard's repo.

## What to do then
1. Run the script, read every added line, commit. The same run brings two Rust lessons that were held back until now (private data and
   the umask, temporary files), and one more case each in a Go and a Python lesson.
2. `README.md`: the number of kinds, in the first sentence, and this row in the table:

   ```markdown
   | Security: files, programs, names, logins, limits, servers | [security/](security/README.md) |
   ```
3. `README.md` "Use it": a second line in the text to paste. The other lists are looked up by language, so without it nobody who writes
   Python looks into `security/`. The proposal:

   ```markdown
   - Security lessons: `/path/to/llm_lessons_learned/security/README.md`, one page, for any language. Read it before writing code
     that opens or writes a file, starts another program, prints text from outside, holds a login or private data, reads what a
     stranger made, talks to a server or is one, or decides what may pass.
   ```
4. `README.md` "What it is not": not a security manual, no checklist and no replacement for a review.
5. `LICENSE-examples`: `security/` joins the folders it names. The request did not list this file. Without it the examples of the new
   folder would be under the GPL and not free to copy, against D-008.
6. `CLAUDE.md`, `CONTRIBUTING.md` and `DESIGN.md` section 6: `security/` joins the folders the script writes; `CLAUDE.md` "Project" says
   eight as well.
7. `DESIGN.md` sections 1 and 2, `AGENTS.md`: sets per language, per kind of screen, and one by what the code does.
8. `DESIGN.md`, the decisions ledger: a row for the ninth set. D-001 stays as it is.

**What has to stay true for these lessons:** only a fault that is fixed, never an open one; how safe code looks and why, never how the
fault is used. A line that breaks this is corrected in the notes, and the script holds the lesson back until then.

## Assumptions + risks
- **Assumed:** the first push comes before the ninth folder. **Would break if:** the push waits so long that the folder is wanted
  first; then it goes in before auditer's next look, not after it. **DESIGN bet:** D-003.
- **Assumed:** the list above is complete. **Would break if:** a file written by hand names the folders by then and is not in it;
  `git grep -n godot` outside the lesson folders finds them. **DESIGN bet:** D-001.

## How to verify
T-007 in `TASKS.md` names this entry and both things it waits on.
