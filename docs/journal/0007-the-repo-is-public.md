# 0007 - The repo is public, and the stamp and the first tag are still to come

- **Date:** 2026-12-30
- **Commits:** this commit
- **Tier:** 2
- **Decisions:** D-014 (new), D-010, D-011, D-012
- **Done when:** the documents say what is out and what is not, and what is still to come has a row of its own.

> Plain English: the owner pushed this repo on 2026-12-30, to the owner's git site and to GitHub. That was before the last review by
> auditer, and without a tag. So anybody can read and copy the lessons now, and no version has a name or a signature yet.

## What + why
**What is out.** `main`, the same commit in both places. Looked at without a login: the repo is public, its issues are on, and private
reports are on, which `SECURITY.md` needs (entry 0005 assumed it). With that the first push (T-002) and its kit (T-006) are done.

**What is not.** auditer's stamp and the signed tag `v0.1.0`. Both stood in T-002; they are T-009 now, since a row that is half done says
nothing to its reader. Another version of the kit comes in before auditer reads.

**The lessons stay as they are until the tag (D-014).** D-010 let only corrections in "between auditer's review and the push". The push
came first, so the rule would have ended a step too early: the review still has to happen, and it was planned for the lessons that are
here. The price is known: the private notes have 363 lessons more that could go out, and the number grows while the tag waits.

**A published commit is never rewritten.** Up to now a wrong message could have been changed. From now on strangers may have the commit, so
a mistake in it is corrected in an entry like this one. The first: the message of `5949e57` (the kit 2.43.1) says "the hooks are
renewed". They were not. Both git hooks of the owner's checkout are written by hand, and an upgrade leaves such hooks as they are. They
start the kit's scripts from the working tree, so the new scripts were in use from that commit on.

## Assumptions + risks
- **Assumed:** a lesson that auditer still finds wrong does little harm until its repair, because the README says in its first lines to
  check a lesson before relying on it. **Would break if:** the finding is an example that is unsafe to copy; then its repair does not wait
  for the tag. **DESIGN bet:** D-014.
- **Assumed:** the tag comes within weeks. **Would break if:** the kit takes much longer; then D-014 is asked again, since old lessons are a
  fault too. **DESIGN bet:** D-014.

## How to verify
`git ls-remote https://github.com/Pulecz/llm_lessons_learned.git` names the commit of `main`, and no tag until T-009 is done.
`make release-check` has one FAIL, auditer's stamp.

## Standard feedback
- Helped: rule 24, the letter was read again from disk and was a new one under the old name.
- Hurt: rule 30, a row that names the push, the stamp and the tag together could be neither done nor waiting; it was cut in two late.
