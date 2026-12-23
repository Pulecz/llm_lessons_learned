# 0002 - The lessons are synced before the review

- **Date:** 2026-12-23
- **Commits:** this commit
- **Tier:** 2
- **Decisions:** D-003 (how a lesson gets here)
- **Done when:** a dry run of the script has nothing left to write from the private notes as they were read, and every added
  line was read.

> Plain English: auditer reviews this repo once before it goes public, and its stamp holds for one commit. The private notes had
> grown since the first version, so what they gained comes in now and not after the review.

## What + why
849 lessons, 80 more than the first version: Python 10, Rust 29, Go 6, web pages 9, terminal 16, desktop 10; shell and Godot
none. `web/delivery.md` is new. No lesson went away. 93 of the 942 in the notes stay held back, as many as before.

The other changed lines are mostly the "Recorded cases" counts of older lessons, where a mistake was seen again.

## Three lessons were corrected first
Reading them as a stranger's agent would follow them found three that were wrong for a reader. They were changed in the private
notes and came back through the script (D-003):
- `python/databases.md`, the tantivy lock: the lesson said mode 0666, with which every local user can hold the lock and stop
  the searches. It says 0660 and a shared group now, tried with tantivy and three users. auditer pointed at it.
- `python/processes.md`, the build that removes what left its set: the example deleted every other file of whatever folder it
  was given. It refuses a folder it did not make now.
- `python/testing.md`, the Bus error: a sentence was true for one PC only.

## Assumptions + risks
- **Assumed:** the examples run. This sync ran none of them; the notes ask for it before a lesson is written, and the three
  blocks above were run. **Would break if:** a lesson was written without that. **DESIGN bet:** D-003.
- **Assumed:** a lesson that deletes, opens a lock or changes a mode is safe to follow to the letter. **Would break if:** one
  more like the three was read over; auditer's review looks for the same thing. **DESIGN bet:** D-002.
- **Assumed:** being behind the notes again within a day does no harm. **Would break if:** a lesson here turns out to be wrong
  and is corrected only there. **DESIGN bet:** D-003.

## How to verify
`make check`. The number in `INDEX.md` is the sum of its rows. In a clone: `grep -i 'flock\|try_lock' rust/README.md`, and
open the lesson it leads to.

## Standard feedback
- Helped: rule 24, the sha256 before each read: the upgrade itself changed the handoff, and the new sum was the one to use.
- Helped: rule 19, checking the handoff's own command before running it: its step 1 names a kit that refuses this repo
  (known there already).
- Hurt: nothing in this upgrade.
- Never applied: rule 35, no run here was large enough.
