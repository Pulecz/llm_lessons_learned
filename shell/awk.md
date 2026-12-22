# Shell scripts: awk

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
