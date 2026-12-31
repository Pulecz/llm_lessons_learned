# llm_lessons_learned

**What coding agents got wrong, as rules: more than 800 lessons for eight kinds of code, each with its reason and most with
code that is wrong and code that is right.** It was vibecoded: pulec had it written by Claude Opus 5.5, Claude Opus 5.6,
Claude Fable 5.1 and Claude Fable 5.2 (a few lessons by Fable 5, Opus 5, Opus 4.8 and Haiku 5.5), following
[llm_slop_rules](https://github.com/Pulecz/llm_slop_rules). No human wrote it line by line. Treat it as potentially wrong, with
hallucinated content possible, and check a lesson before you rely on it.

## What you get
Lessons like this one, from [shell/awk.md](shell/awk.md), here as a whole:

````markdown
## In awk's print and printf, a comparison goes in parentheses

**Applies:** shell · **Caught by:** a run on a pseudo-terminal · **Seen on:** GNU Awk 5.4.1 · **Recorded cases:** 1

In the argument list of `print` or `printf`, awk reads an unparenthesised `>` as output redirection, not as a
comparison. Two outcomes, both wrong:
- A conditional after it is a syntax error: `printf "%s", el > tot ? "a" : "b"` stops awk on every call.
- A plain operand after it becomes a file name, silently: `print x, y > z` prints nothing and writes `x y` into a
  file named after `z`'s value, in the current directory.

Any comparison inside `print` or `printf` arguments goes in parentheses: `(el > tot ? "a" : "b")`, `(y > z)`.

```awk
# BAD: ">" is redirection here; with the ternary it is a syntax error, without it a file is written
printf "%d / %d%s\n", el, tot, el > tot ? " (finishing)" : ""
```

```bash
#!/bin/bash
# A progress line built in awk: the comparison sits in parentheses, so awk does not read ">" as redirection.
# Usage: progress-line.sh <elapsed seconds> <total seconds>
set -euo pipefail
awk -v el="$1" -v tot="$2" 'BEGIN {
    printf "%d / %d%s\n", el, tot, (el > tot ? " (finishing)" : "")
}'
```
````

A title that is the rule, then the reason, then code. A block that starts with `BAD` is the code an agent wrote; the block
after it is what to write instead. The line under the title says:
- **Applies:** the language or library it holds for, or `general`.
- **Seen on:** the versions it was seen on. A newer version may have fixed it.
- **Caught by:** what found it, often a test worth copying.
- **Recorded cases:** how many times it is written down in the owner's projects.

## Start
```sh
git clone https://github.com/Pulecz/llm_lessons_learned.git
```
Then paste this into the `CLAUDE.md` or `AGENTS.md` of your project, with the path of your clone:

```markdown
- Lessons: `/path/to/llm_lessons_learned/<python|rust|go|shell|web|tui|gui|godot>/README.md` lists what coding agents got
  wrong, one title per lesson. Before writing code of one of these kinds, grep that list for what you are about to write, open
  the lessons that match, and follow the rule, its reason and its code. Never read a folder whole.
```

A lesson is about 1.6 kB of text, a list between 1 and 46 kB, the whole repo 1.8 MB: grep it, never load it.

## What it is not
- Not a style guide or a course. It holds what went wrong, so what agents get right is missing.
- Not neutral. The projects behind it run on Arch Linux with current versions, and most are small programs for one person.
- Not tested as a whole. The private notes ask that an example is compiled or run before it is written down; only for Rust, Go
  and Godot does a script repeat that. In some examples a private word was replaced on the way here.
- Not the stories. What happened in which project stays in private notes, and a lesson that cannot be told without them is
  held back (`DESIGN.md` D-002, D-003).

## The lessons
| for | lessons |
|---|---|
| Python | [python/](python/README.md) |
| Rust | [rust/](rust/README.md) |
| Go | [go/](go/README.md) |
| Shell scripts | [shell/](shell/README.md) |
| Web pages: HTML, CSS, JavaScript | [web/](web/README.md) |
| Terminal interfaces: Textual, Rich, curses, ratatui | [tui/](tui/README.md) |
| Desktop interfaces: Qt, GTK, egui, iced | [gui/](gui/README.md) |
| Godot | [godot/](godot/README.md) |

## Why not a memory plugin, or a collection of rules
Each of these was read on 2026-12-22. None is a replacement for another: a tool that records your own agent's mistakes goes
well with this list.

| | llm_lessons_learned | the others |
|---|---|---|
| what you get on the first day | the lessons in this repo ([the list](INDEX.md)) | [gotcha](https://github.com/dimitritholen/gotcha) "starts empty"; [LESSONS.md](https://github.com/FridayKoi/lessons-md) and [lessons-learned](https://github.com/mikaeladityan/lessons-learned) fill as your agent fails |
| records your own agent's mistakes | no | yes: the three above, and [the lessons-learned plugin](https://github.com/joeblackwaslike/lessons-learned) from session logs |
| puts the lesson in front of the agent | no: the agent has to look it up | the plugin does, [before a tool call](https://github.com/joeblackwaslike/lessons-learned#how-it-works) |
| stops the mistake | no | [claude-code-mistake-guards](https://github.com/hadiux0295/claude-code-mistake-guards) refuses some commands |
| where a rule comes from | a mistake in a real project, counted (DESIGN D-002) | [awesome-cursorrules](https://github.com/PatrickJS/awesome-cursorrules) collects rules people sent; [awesome-cursor-rules-mdc](https://github.com/sanjeed5/awesome-cursor-rules-mdc) has a model write them from a web search |
| how to write good Rust in general | no | [Apollo's Rust skill](https://github.com/apollographql/skills/tree/main/skills/rust-best-practices) |
| frameworks such as React, Next.js, Angular | no | [awesome-cursorrules](https://github.com/PatrickJS/awesome-cursorrules) |

## Related projects
| project | what it is for |
|---|---|
| [llm_slop_rules](https://github.com/Pulecz/llm_slop_rules) | rules and checks for building software with a coding agent |
| [fuguhiki](https://github.com/Pulecz/fuguhiki) | a security second look at code that agents wrote |
| [bench_kit](https://github.com/Pulecz/bench_kit) | benchmarks of Linux desktop programs, from the outside |
| [vodlore](https://github.com/Pulecz/vodlore) | a searchable website made from a streamer's YouTube archive |
| [blik](https://github.com/Pulecz/blik) | a fast viewer and sorter for pictures and videos, driven by the keyboard |
| [stream_ride](https://github.com/Pulecz/stream_ride) | a small browser game: ride a bicycle and film it, both at once |

All of them follow llm_slop_rules. These lessons say what goes wrong in the code; those rules say how a project is run,
so that the next session knows what was decided.

## Feedback
A lesson that is wrong, or out of date with a new version, is the most useful report:
https://github.com/Pulecz/llm_lessons_learned/issues. Read `CONTRIBUTING.md` first; no response time is promised. A lesson
whose advice is unsafe goes there too, privately, as `SECURITY.md` says.

## Licence
**The code blocks in the lessons are free to copy, with no condition and no credit needed: 0BSD (`LICENSE-examples`).** A block
that names another origin keeps that origin's licence.

The text and the scripts are GPL-3.0-or-later (`LICENSE`). Copyright (C) 2026 pulec. This program is free software: you can
redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation,
either version 3 of the License, or (at your option) any later version. It is distributed WITHOUT ANY WARRANTY.
