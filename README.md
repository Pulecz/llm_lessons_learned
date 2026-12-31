# llm_lessons_learned

![An elephant with a knot in its trunk](docs/logo.svg)

**More than 800 mistakes AI agents made while coding, each with the rule that avoids it.**

Rules: [llm_slop_rules](https://github.com/Pulecz/llm_slop_rules) | Security:
[fuguhiki](https://github.com/Pulecz/fuguhiki) |
Known mistakes: **llm_lessons_learned** | Measuring: [bench_kit](https://github.com/Pulecz/bench_kit)

Made with them: [blik](https://github.com/Pulecz/blik), a viewer for pictures and videos |
[vodlore](https://github.com/Pulecz/vodlore), a website from a streamer's videos |
[stream_ride](https://github.com/Pulecz/stream_ride), a small game

Mirror: [git.pulec.foo](https://git.pulec.foo/llm_lessons_learned)

It was vibecoded: pulec had it written by Claude Opus 5.5, Claude Opus 5.6, Claude Fable 5.1 and Claude Fable 5.2 (a few
lessons by Fable 5, Opus 5, Opus 4.8 and Haiku 5.5), following llm_slop_rules. No human wrote it line by line. Treat it
as potentially wrong, with hallucinated content possible, and check a lesson before you rely on it.

## What it does
An agent does not remember yesterday's mistake, so it makes it again in the next project. This is a list of such
mistakes from real projects, for Python, Rust, Go, shell scripts, web pages, terminal programs, desktop programs and
Godot. Each entry has the rule and the reason, and most show the wrong code and the right code.

There is nothing to install. You paste a few lines into your project's CLAUDE.md or AGENTS.md, and your agent searches
the list before it writes code of that kind.

One of them, from [shell/awk.md](shell/awk.md), shortened:

> **In awk's print and printf, a comparison goes in parentheses**
>
> In the argument list of `print` or `printf`, awk reads an unparenthesised `>` as output redirection, not as a comparison.
> `print x, y > z` prints nothing and writes `x y` into a file named after `z`'s value.
>
> ```awk
> # BAD: ">" is redirection here; with the ternary it is a syntax error, without it a file is written
> printf "%d / %d%s\n", el, tot, el > tot ? " (finishing)" : ""
> ```
> ```awk
> printf "%d / %d%s\n", el, tot, (el > tot ? " (finishing)" : "")
> ```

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

Or read it yourself: [Python](python/README.md) | [Rust](rust/README.md) | [Go](go/README.md) | [shell
scripts](shell/README.md) |
[web pages](web/README.md) | [terminal programs](tui/README.md) | [desktop programs](gui/README.md) |
[Godot](godot/README.md)

## What it does not do
- **It does not teach a language.** It holds what went wrong, so what agents get right is missing.
- **It does not know your system.** The projects behind it run on Arch Linux with current versions. Each lesson names
  the version it was seen on; a newer one may have fixed it.
- **It is not tested as a whole.** Only for Rust, Go and Godot does a script compile or run the examples again.
- **It does not tell the stories.** What happened in which project stays in private notes (`DESIGN.md` D-002, D-003).

## Why not a memory plugin, or a collection of rules
Each of these was read on 2026-12-22. None replaces another: a tool that records your own agent's mistakes goes well
with this list.

| | llm_lessons_learned | the others |
|---|---|---|
| what you get on the first day | the lessons in this repo ([the list](INDEX.md)) | [gotcha](https://github.com/dimitritholen/gotcha) "starts empty"; [LESSONS.md](https://github.com/FridayKoi/lessons-md) and [lessons-learned](https://github.com/mikaeladityan/lessons-learned) fill as your agent fails |
| records your own agent's mistakes | no | yes: the three above, and [the lessons-learned plugin](https://github.com/joeblackwaslike/lessons-learned) from session logs |
| puts the lesson in front of the agent | no: the agent has to look it up | the plugin does, [before a tool call](https://github.com/joeblackwaslike/lessons-learned#how-it-works) |
| stops the mistake | no | [claude-code-mistake-guards](https://github.com/hadiux0295/claude-code-mistake-guards) refuses some commands |
| where a rule comes from | a mistake in a real project, counted (DESIGN D-002) | [awesome-cursorrules](https://github.com/PatrickJS/awesome-cursorrules) collects rules people sent; [awesome-cursor-rules-mdc](https://github.com/sanjeed5/awesome-cursor-rules-mdc) has a model write them from a web search |
| how to write good Rust in general | no | [Apollo's Rust skill](https://github.com/apollographql/skills/tree/main/skills/rust-best-practices) |
| frameworks such as React, Next.js, Angular | no | [awesome-cursorrules](https://github.com/PatrickJS/awesome-cursorrules) |

## More
- [INDEX.md](INDEX.md): how many lessons there are of each kind. The line under a lesson's title says what it applies
  to, what found it (often a test worth copying), the versions it was seen on, and how often it was written down.
- `DESIGN.md` has the decisions behind the list, `JOURNAL.md` what changed.

## Feedback
A lesson that is wrong, or out of date with a new version, is the most useful report:
https://github.com/Pulecz/llm_lessons_learned/issues. Read `CONTRIBUTING.md` first; no response time is promised. A
lesson whose advice is unsafe goes there too, privately, as `SECURITY.md` says.

## Licence
**The code blocks in the lessons are free to copy, with no condition and no credit needed: 0BSD (`LICENSE-examples`).**
A block that names another origin keeps that origin's licence. The text and the scripts are GPL-3.0-or-later
(`LICENSE`), without any warranty. Copyright (C) 2026 pulec. The logo was drawn by Recraft, a program that makes
pictures, on a paid plan that leaves the rights with its user.
