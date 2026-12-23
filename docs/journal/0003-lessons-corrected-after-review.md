# 0003 - 67 faults corrected after auditer's review

- **Date:** 2026-12-24
- **Commits:** this commit
- **Tier:** 2
- **Decisions:** D-003 (a lesson is corrected in the private notes first)
- **Done when:** each of the 67 findings in a lesson is fixed there or declined with a reason, and the lessons are synced once.

> Plain English: auditer read all 849 lessons and looked for one thing, code that does harm when an agent copies it as it
> stands. It found 67 places in 63 lessons. All are corrected, each in the private notes, and they came here through the script.

## What + why
An agent copies a block, not the thought behind it. A block that is not marked `BAD` therefore has to hold for a file name, a link
or a folder that somebody else chose. Most of the 67 were of that kind:
- **A name that is more than a name:** an option for the tool (`-exec=...`), a path that leaves the folder (`../x`), a line
  break or an escape sequence on the screen.
- **A place another user reaches first:** a folder under `/tmp` whose name can be guessed. The Rust tests made 16 of them; all
  have a random name and mode 0700 now.
- **A limit that did not hold:** a size that overflowed to 0, a clock that did not run for `ftp:`, a cap on each wait and none on
  how many wait.
- **A promise in the text that the block did not keep:** "nothing is written over", "every connection is checked".

Each correction has its case in the block's own test or example, and that case fails on the old block. In four places the
review's own cure was too weak or wrong, and the lesson says what holds instead: `deno` drops the names after a `--`
(`web/tooling.md`); two more pandoc switches are needed against TeX in a page (`python/markup.md`); `filepath.Clean` opens another
file for `link/../x` (`go/modules.md`); a build copy below `target/` is claimed by an unstaged `[workspace]`
(`rust/config-and-ops.md`).

Correcting them turned up more of the same, corrected as well: a mutation check that took a test nobody has for a survivor
(`go/measure.md`), a branch name with control characters and a panic that left its caller waiting (`rust/`), a gate that
missed an error behind a NUL byte or after unfinished output (`godot/testing.md`), a unit's name that left its folder (`python/processes.md`).

## What else changed
The notes had grown since entry 0002, and the script reads them as they are, so new lessons come along that auditer has not
read. `INDEX.md` has the counts. One lesson went away: its text names something private now, so the script holds it back.

## Assumptions + risks
- **Assumed:** a test that fails on the old block and passes on the new one shows that the fault is gone. **Would break if:** the
  test holds the one input and the fault has another. **DESIGN bet:** D-002.
- **Assumed:** the new lessons are no worse than the ones that were read. **Would break if:** auditer's next look finds the same
  kind of fault in them; it reads all that changed. **DESIGN bet:** D-003.
- **Assumed:** a heading may change when the old one gives the wrong advice. **Would break if:** somebody links to it; nobody can
  yet, the repo is not public. **DESIGN bet:** D-003.

## How to verify
`make check`. For one lesson, take its block at the commit before this one and at this one, and run the test of the new one
against both, for example "A library's default limit is a decision you did not make" in `rust/config-and-ops.md`.

## Standard feedback
- Helped: rule 24, the finding list came as one file with the input that did it, so each fix could be shown red and green.
- Helped: rule 26, the estimate per step: the owner could see how long the unattended part would take.
- Hurt: rule 45, a yes to a repository does not count for its hook, only a question that quotes the whole command does. The owner
  had allowed the sessions and was asked again for each one, the last time while going to sleep. This session's questions did
  not quote the commands, which would have spared it; a standing yes per repository is asked for in the standard.
- Never applied: rule 35, no run here was large.
