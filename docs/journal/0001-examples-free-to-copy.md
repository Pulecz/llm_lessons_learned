# 0001 - The examples are free to copy

- **Date:** 2026-12-23
- **Commits:** this commit
- **Tier:** 1
- **Decisions:** D-008
- **Done when:** README, `LICENSE-examples` and DESIGN say the same about the code blocks.

> Plain English: the lessons are full of code that is there to be copied. Under the GPL alone, a careful reader would not dare.

## What + why
The code blocks in the lesson files are 0BSD now, a licence with no condition: no credit, no notice, any program. The text and
the scripts stay GPL-3.0-or-later. Before the change the 914 code blocks were searched for words that mark a quote (upstream,
copied, taken from, a licence, a link); 49 had one, all were read, and none is code of another project.

## Assumptions + risks
- **Assumed:** no block holds another project's code without saying so. **Would break if:** one does; the search finds only a
  block that says it. `LICENSE-examples` therefore leaves a block that names its origin under that origin's licence, and an
  issue about any other is welcome. **DESIGN bet:** D-008.

## How to verify
`make check`; read README "Licence" and `LICENSE-examples`.
