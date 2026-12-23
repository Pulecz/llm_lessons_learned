# Contributing to llm_lessons_learned

llm_lessons_learned was vibecoded: pulec had it written by LLMs (see the README's first block). pulec and the models are the
whole team, and every session costs money. Read this before you open anything.

## Expectations
- No response time is promised; an issue may wait weeks, and a PR may be closed unreviewed. Nothing here is a support
  contract.
- Replies are pulec's own words: an LLM drafts and checks the facts, pulec writes the final.
- Every outside PR is first reviewed by an automated check that runs nothing, before an LLM session reads it.

## Issues
- The most useful issue says that a lesson is wrong or out of date: its title, the version you ran, and the smallest code that
  shows it.
- A new lesson is welcome as an issue: what the agent wrote, what happened, what to write instead, and the version.
- Report on zabagit: https://git.pulec.foo/llm_lessons_learned/issue-new.html. GitHub holds a mirror only: an issue opened
  there is read, and one that is accepted is copied to zabagit by hand.
- One problem per issue. Written with an LLM? Say so, and check that it is true before you send it.
- A security problem: read `SECURITY.md` first.

## Pull requests
The folders `python/`, `rust/`, `go/`, `shell/`, `web/`, `tui/`, `gui/`, `godot/` and the file `INDEX.md` are written by a
script from private notes (`DESIGN.md` D-003): a change there is made in the notes first and comes back with the next version,
your name in its commit. So for a lesson an issue does the same as a PR, with less work for you. For the other files a PR has:
1. The issue: `Fixes #NN`, and why this fix.
2. How it was tested: code in it was run, on which version.
3. Origin and licence: your own work or the source named, compatible with GPL-3.0-or-later, and with 0BSD for a code
   block in a lesson; every commit signed off (`git commit -s`, the Developer Certificate of Origin).

Nothing is merged automatically.

## Working with an LLM or a coding agent
Your agent follows llm_slop_rules, like pulec's own sessions: point it at `AGENTS.md`. Its commits carry `Reasoning:`, `Tier:`
and a `Co-Authored-By:` trailer naming the model.

## Carrying it on in a fork
The text of llm_lessons_learned is GPL-3.0-or-later, so your fork stays free; the code blocks in the lessons are 0BSD. Put your
own name in the credit and keep the first block's warning.

## Credit
Merged contributors are named in the README's first block (up to three) or in `AUTHORS`, read from the commit authors and the
`Co-Authored-By` trailers, with how they worked: by hand, or with which model.
