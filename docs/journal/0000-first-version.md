# 0000 - The first version: 769 lessons for eight kinds of code

- **Date:** 2026-12-22
- **Commits:** this one
- **Tier:** 2
- **Decisions:** D-001 to D-007
- **Done when:** `make check` passes, every link resolves, and a clone can be used the way the README says.

> Plain English: the owner's coding agents keep notes on what they got wrong, and read them before they write code. This repo
> is the part of those notes that can be shown to strangers.

## What + why
The notes are eight private sets: Python, Rust, Go, shell, web pages, terminal interfaces, desktop interfaces and Godot. The
owner ruled on 2026-12-22 to publish them as one repo (D-001), with the rule, the reason and the code of each lesson and
without its stories (D-002). A script takes a lesson apart, leaves out what is private and writes the folders here (D-003).

## What is in it, and what is not
- 769 of 862 lessons: Python 140, Rust 186, Go 66, shell 7, web pages 119, terminal 140, desktop 79, Godot 32.
- 93 are held back. Most of them speak of the owner's own words or of a project that is not public in the middle of the reason,
  where cutting it out would leave no sense.
- All of the text was read before this commit, about 20,000 lines. The reading changed some examples: names, places and
  numbers from real data were replaced by made-up ones.

## Assumptions + risks
- **Assumed:** a lesson without its story still convinces an agent. **Would break if:** agents read the rule and do not follow
  it; the reason and the code are kept for that. **DESIGN bet:** D-002.
- **Assumed:** a reader finds a lesson by grepping titles. **Would break if:** a title does not hold the word a stranger would
  look for. **DESIGN bet:** D-001.
- **Assumed:** a replaced word did not break an example. **Would break if:** the word was part of a name used twice and only one
  was changed; the script replaces every one in a lesson. **DESIGN bet:** D-003.

## How to verify
`make check`. Then in a clone: `grep -i savepoint python/README.md`, and open the lesson it leads to.
