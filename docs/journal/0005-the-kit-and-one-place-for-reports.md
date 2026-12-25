# 0005 - The kit 2.41.0, and one place for reports

- **Date:** 2026-12-25
- **Commits:** two: the kit; the texts on reports with this entry's second half
- **Tier:** 1
- **Decisions:** D-009
- **Done when:** T-006: `make docs-check` passes with the new kit, and auditer's stamp names the commit that has it.

> Plain English: the checks and rules this repo copies from llm_slop_rules are the newest again, and a reader is told one place
> for a report instead of two.

## What + why
**The kit.** From 2.38.0 to 2.41.0. The checks no longer run anything that a stranger's branch brings along, and a handoff that git
tracks is taken for outside text. `release.mk` came with it, by hand.

**Reports.** The README and `CONTRIBUTING.md` named the form of this repo's home and called an issue on GitHub a thing to be copied
by hand. `SECURITY.md` asked for a public issue about a lesson that is unsafe to follow, because no private way existed. Both go to
GitHub now, the second as a private report. `repo.toml` tells the git site where the issues are and who wrote this repo.

No lesson changed. What the private notes gained since the review goes into the next version, so that the review stays valid.

## Assumptions + risks
- **Assumed:** private reports are switched on in GitHub's settings on the day of the push. **Would break if:** they are not; the
  address in `SECURITY.md` then shows an error. **DESIGN bet:** D-009.

## How to verify
`make check`; `grep -rn issue-new README.md SECURITY.md CONTRIBUTING.md .github` finds nothing.
