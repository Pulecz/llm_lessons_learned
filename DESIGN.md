# llm_lessons_learned - Design

What this is, why it is that way, and what is still open. Status words: DECIDED (D-nnn, date), OPEN (Q-n).

## 1. Why this exists, honestly
A coding agent starts every session without the mistakes of the last one, and makes many of them again. The owner's projects
write each one down in private notes, one set per language or kind of screen, and the owner's agents grep them before they
write code. This repo is the part of those notes a stranger can use.

Searches: web, 2026-12-22: "lessons learned rules for AI coding agents, common mistakes per language", "awesome-cursorrules
collection of rules files", "curated agent skills Rust Python Go good and bad code examples", "lessons learned repository AI
coding agents mistakes knowledge base real incidents".

| tool | what it does | against this repo |
|---|---|---|
| dimitritholen/gotcha, FridayKoi/lessons-md, mikaeladityan/lessons-learned (READMEs read 2026-12-22) | record the pitfalls your own agent hits | they start empty; this one holds what was recorded already, and records nothing |
| joeblackwaslike/lessons-learned (README read 2026-12-22) | the closest: captures mistakes from session logs, shows a lesson before a tool call, names 137 active lessons, measures the effect | about tool calls and commands more than about how a language or a library behaves; this repo has no way to put a lesson in front of the agent |
| hadiux0295/claude-code-mistake-guards (README read 2026-12-22) | hooks that refuse a known mistake | a hook stops what a rule only asks for; it covers seven mistakes |
| PatrickJS/awesome-cursorrules, sanjeed5/awesome-cursor-rules-mdc (READMEs read 2026-12-22) | rules per framework, sent in or generated from a web search | cover far more frameworks; do not say what went wrong or how often |
| apollographql/skills, rust-best-practices (SKILL.md read 2026-12-22) | a handbook of good Rust | teaches the whole; this repo has only what agents got wrong |

## 2. Place in the ecosystem, non-goals
For anyone who has an agent write code in one of the eight. It is text in folders: no program, no plugin, no service. It never
becomes a course or a style guide, and it does not record a reader's own mistakes.

## 3. Owner constraints
- The private notes are the source. A lesson is written there first, with its evidence, and this repo is a copy.
- Nothing private goes out: no project that is not public, no person, no machine, no path, no place.
- The owner publishes; a session never pushes.

## 4. Design principles
1. A lesson is a rule, its reason and its code. Without the reason an agent cannot tell when the rule does not hold.
2. What cannot be said without a private name is not said. The count of held-back lessons is public, their text is not.
3. A reader never needs more than one list and the lessons it leads to; nothing here is meant to be read whole.

## 5. What a lesson carries
A heading that is the rule. A line of facts: Applies, Seen on, Caught by, Recorded cases. The reason in prose. Code, the wrong
one marked `BAD`. A link to another lesson becomes plain text when that lesson is held back.

## 6. Architecture
| block | location | tag | notes |
|---|---|---|---|
| lessons | `python/`, `rust/`, `go/`, `shell/`, `web/`, `tui/`, `gui/`, `godot/` | KEEP | written by a script (D-003) |
| lists | `<language>/README.md`, `INDEX.md` | KEEP | written by the same script |
| documents | the root, `docs/`, `.github/` | KEEP | written by hand |

## Open questions ledger (LIVING)
- Q-1 (ruled 2026-12-23): may the examples be copied into any program? Yes: D-008.

## Decisions ledger (LIVING, append only)
| id | date | decision (one line) | section | from |
|----|------|---------------------|---------|------|
| D-001 | 2026-12-22 | One public repo for all eight sets of notes, not one each: a reader clones once. Against: who needs Go alone gets the rest too | 1, 6 | owner 2026-12-22 |
| D-002 | 2026-12-22 | A lesson goes out as rule, reason, code and the number of recorded cases. The stories stay private. Against: a story is what makes a rule believable, and a number stands in its place | 4, 5 | owner 2026-12-22 |
| D-003 | 2026-12-22 | The lesson folders and `INDEX.md` are written by a script in the owner's private standard repo and never edited here; a change is proposed in an issue or a pull request and made in the notes first. A lesson that still names something private after its story is gone is held back whole: 93 of 862 on the first day. Every new text is read before its commit. Against: a pull request here cannot be merged as it is | 3, 5 | owner 2026-12-22 |
| D-004 | 2026-12-22 | GPL-3.0-or-later, as every public repo of the owner. The code blocks in the lessons: D-008 | - | owner 2026-12-22 |
| D-005 | 2026-12-22 | Home is https://git.pulec.foo, GitHub holds a mirror | - | owner 2026-12-22 |
| D-006 | 2026-12-22 | Lesson text keeps its characters: the separator between the facts, box drawing and accents in examples about width and encoding. The documents of the root stay ASCII | 5 | the script's output |
| D-007 | 2026-12-22 | No AUR package: documents, cloned beside the projects that use them | 2 | owner 2026-12-22, ruled for the standard's public repo |
| D-008 | 2026-12-23 | The fenced code blocks in the lesson files are 0BSD (`LICENSE-examples`), free to copy with no condition; the text and the scripts stay GPL-3.0-or-later (narrows D-004). A block that names another origin keeps that origin's licence. Against: a closed program may take every example and give nothing back, and what is given away once cannot be taken back | - | owner 2026-12-23 |
| D-009 | 2026-12-25 | Every report has one place, GitHub: issues and pull requests in the open, a lesson whose advice is unsafe as a private report there. The code still goes to https://git.pulec.foo first, then to GitHub (narrows D-005). Against: without a GitHub account nobody can report. Not taken: both places with one copied into the other by hand, since nobody keeps two lists equal; the form on zabagit for unsafe lessons alone, a second place to look after | - | owner 2026-12-25 |
| D-010 | 2026-12-25 | Between auditer's review and the push only corrections of lessons come in: the script reads the notes as its last run read them, plus the corrections. What the notes gained since goes into the next version (narrows D-003). Against: the public copy starts 108 lessons behind the notes. Not taken: a plain run, since 108 unreviewed lessons cost another review and its findings | - | owner 2026-12-25, by approving the plan |
| D-011 | 2026-12-30 | Every link and every clone command leads to GitHub; no text sends a reader to the owner's own server (replaces D-005; the code still goes to both). Against: who takes the GitHub login can replace the code there, and no second address shows it; the signed tags do | - | owner 2026-12-30 |
| D-012 | 2026-12-30 | The first tag is `v0.1.0`: a ninth folder and more than a hundred lessons come soon after the push (T-007, D-010), and headings, which are the links, still change. Against: it reads like a draft, though the lessons were reviewed twice. Not taken: `v1.0.0`, which promises links that the next version may break | - | owner 2026-12-30 |
| D-013 | 2026-12-30 | The README has the order that all of the owner's public projects share, with a whole lesson on the first screen and one table of the related projects at the end; a project stands there once it can be opened. Against: the lesson shown is a copy, and nothing notices when the original changes | - | owner |
| D-014 | 2026-12-30 | Only corrections of lessons come in until auditer's stamp and the first tag, not only until the push (extends D-010, whose end was the push; that came first). Against: the public copy is 363 lessons behind the notes on this day, 108 five days before, and the number grows while the tag waits. Not taken: all of them now, since each line has to be read here first and the review would get much larger | - | owner 2026-12-30, by approving the plan |
| D-015 | 2026-12-31 | (amends D-011) One line at the top of the page, below the linked projects, names a second address where the same code lies: `Mirror: [git.pulec.foo](...)`. Every other link, each clone command, the issues and the private reports lead to GitHub as before. Against: it sends readers to a small machine, which is slow or away when too many come; the code stays reachable on GitHub then, and the line can go again | - | owner 2026-12-31 |

## Conventions
Commits carry a reason and a tier; decisions cite D-nnn; bare `make` prints help.
