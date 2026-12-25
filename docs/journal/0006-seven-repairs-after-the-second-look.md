# 0006 - Seven repairs after auditer's second look, and only those

- **Date:** 2026-12-25
- **Commits:** this commit
- **Tier:** 2
- **Decisions:** D-010 (new), D-003
- **Done when:** each finding in a lesson is repaired in the private notes, and the script brings over those lessons and no other.

> Plain English: auditer read the 67 corrections of entry 0003 and says that all of them hold. It also read the 20 lessons that were
> new then, and named seven places in all. They are repaired. Nothing else that the notes gained since comes along.

## What + why
| Finding | Lesson | What it says or does now |
|---|---|---|
| 4a527737 | `python/source.md`, a path from the command line | `os.path.abspath` takes `..` out, and a path without a name is refused. The old answer, `.absolute()`, was right for `.` only |
| e6a5fedc | `python/markup.md`, the pandoc recipe | a YAML block in a stranger's page no longer sets the template's variables |
| f4271deb | `rust/os-services.md`, the branch without git | the read runs on a thread that the window does not wait for, since a dead mount can hold it |
| 1c3d5275 | `rust/strings-and-input.md`, the name of a download | the fallback name goes through the same check, after the decoding |
| f537eb52 | `shell/exit-status.md`, `smart_report` | takes a block or character device, no longer any path that begins with `/dev/` |
| 56c522a2 | `shell/jq.md`, `json-bool.sh` | jq opens the file itself: a redirection in bash can open a network connection |
| no id | `gui/testing.md`, the private bus | the recipe ends when `mktemp` fails |

**Only those (D-010).** The notes have 108 lessons more than this repo by now. A plain run of the script would have brought them all,
unreviewed, right before the last look. So it ran on copies of the notes that stand where the last run read them, with the seven
repairs on top. Before the repairs it had nothing to write there, which shows that the copies were the right ones.

## Assumptions + risks
- **Assumed:** a repair fits the old state of the notes. **Would break if:** the lesson had changed in between. One of the seven met a new
  neighbour; its text was compared with the one in the notes and is the same. **DESIGN bet:** D-010.
- **Assumed:** a sentence is enough where a lesson has no block that could show the fault (`rust/strings-and-input.md`), or where only a
  dead mount shows it (`rust/os-services.md`). **Would break if:** an agent copies the block and skips the text; the second one says it
  in the block's comment too. **DESIGN bet:** D-002.

## How to verify
`git show --stat` of this commit names seven lesson files and not `INDEX.md`. Four blocks hold their case themselves (`python/source.md`,
`python/markup.md` and the two in `shell/`): with the old code in them they fail, as they stand they pass. The recipe in
`gui/testing.md` was run with an `mktemp` that fails. The Rust blocks compile, 105 tests pass.

## Next
T-006: the next kit goes in, then auditer gets one answer for this commit and the kit together, as it asked.

## Standard feedback
- Helped: rule 24, the letter gave the input that shows each fault, so each test was written in minutes.
- Helped: rule 19, the dry run while planning showed the 108 lessons before anything was written.
