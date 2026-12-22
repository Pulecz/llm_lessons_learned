#!/usr/bin/python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Every relative link in the tracked markdown leads to a file, and its #part to a heading of that file.

Usage: python -I scripts/links.py. Prints `file:line: target` for each link that leads nowhere; exit 1 on any.
Fenced code blocks are skipped. docs/rules.md and docs/journal/TEMPLATE.md are the standard's, not this repo's.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\[(?:[^\[\]]|\[[^\]]*\])*\]\(([^)\s]+)\)")
CODE = re.compile(r"(`+)(?:(?!\1).)*\1")
FENCE = re.compile(r"\s*(```+|~~~+)")
SKIP = {"docs/rules.md", "docs/journal/TEMPLATE.md"}


def prose(text: str) -> list[tuple[int, str]]:
    """The numbered lines outside fenced code blocks."""
    out, fence = [], ""
    for n, line in enumerate(text.splitlines(), 1):
        mark = FENCE.match(line)
        if fence:
            if mark and mark.group(1).startswith(fence) and line.strip() == mark.group(1):
                fence = ""
        elif mark:
            fence = mark.group(1)
        else:
            out.append((n, line))
    return out


def anchors(text: str) -> set[str]:
    """The anchor of each heading, as a forge builds it; a repeated one gets -1, -2."""
    seen: dict[str, int] = {}
    out = set()
    for _, line in prose(text):
        if m := re.match(r"#{1,6} +(.*?) *#*$", line):
            title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m.group(1))
            slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
            n = seen.get(slug, 0)
            seen[slug] = n + 1
            out.add(f"{slug}-{n}" if n else slug)
    return out


def main() -> int:
    names = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "*.md"], capture_output=True, text=True, check=True)
    files = [n for n in names.stdout.split("\0") if n]
    texts = {n: (ROOT / n).read_text(encoding="utf-8") for n in files}
    parts = {n: anchors(t) for n, t in texts.items()}
    links = bad = 0
    for name, text in texts.items():
        if name in SKIP:
            continue
        for n, line in prose(text):
            # A link quoted as code is no link; code inside a link text stays.
            shown = CODE.sub(lambda m: "" if "](" in m.group(0) else m.group(0), line)
            for target in LINK.findall(shown):
                if re.match(r"[a-z]+:", target):
                    continue
                links += 1
                path, _, part = target.partition("#")
                found = (ROOT / name).parent.joinpath(path).resolve() if path else ROOT / name
                key = str(found.relative_to(ROOT)) if found.is_relative_to(ROOT) else ""
                if not found.exists() or (part and part not in parts.get(key, set())):
                    print(f"{name}:{n}: {target}")
                    bad += 1
    print(f"links: {links} in {len(files)} files, {bad} lead nowhere")
    return 1 if bad or not links else 0


if __name__ == "__main__":
    sys.exit(main())
