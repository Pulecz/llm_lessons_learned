# Shell scripts: jq

## Read a JSON boolean with tostring or has(), never with //

**Applies:** general · **Seen on:** jq 1.8.2 · **Recorded cases:** 1

jq's alternative operator `a // b` gives `b` when `a` is `false` as well as when it is `null` or missing. A
default written with `//` therefore turns every `false` into the default, and a boolean read that way can never
show `false`. To read a boolean, print it with `tostring`, which keeps `true`, `false` and `null` apart. To tell a
missing key from a `null` one, test `has("key")` first. `//` stays right for strings and numbers, where `false`
cannot occur.

```bash
# BAD: false and missing both print "unset"
jq -r '.updates.auto // "unset"' config.json
```

```bash
#!/bin/bash
# Print a JSON boolean as true, false, null or unset, never mixing false with a missing key.
# Usage: json-bool.sh <file> <key path, dot-separated, such as updates.auto>
# Example: json-bool.sh --help updates.auto prints false for a file named --help with {"updates":{"auto":false}}
set -euo pipefail
file=$1 path=$2
# The path goes in as data (--arg), never into the program text. The file gets a folder in front, because jq
# takes a name that starts with - as an option. It is jq that opens it, not `< "$file"`: bash makes a network
# connection of a redirection from /dev/tcp/HOST/PORT, also when the name comes out of a variable.
case $file in /*) ;; *) file=./$file ;; esac
jq -r --arg path "$path" '
  ($path | split(".")) as $keys
  | getpath($keys[:-1]) as $parent
  | if ($parent | type) == "object" and ($parent | has($keys[-1]))
    then $parent[$keys[-1]] | tostring
    else "unset" end' "$file"
```

```bash
# the case, SCRIPT: the file above. No connection is tried, so none is refused.
if LC_ALL=C bash "$SCRIPT" /dev/tcp/127.0.0.1/1 updates.auto 2>&1 | grep -q 'Connection refused'; then
    echo "FAIL: the file's name was dialled" >&2
fi
```
