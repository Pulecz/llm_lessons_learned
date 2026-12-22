# Shell scripts: variables

## A sourced sh library prefixes every variable it sets

**Applies:** shell · **Recorded cases:** 1

POSIX sh has no `local`: every variable a function sets is global, the caller's and every other function's too.
A library that `#!/bin/sh` scripts source gives every variable it sets one prefix of its own (`collect_`, `lib_`),
and no caller and no function the library runs may use that prefix. In a `#!/bin/bash` library, `local` does the
job. Do not reach for `local` in sh because it runs: on Arch Linux `/bin/sh` is bash, which accepts it, while
shellcheck flags it as undefined in POSIX sh (SC3043).

```sh
# BAD: f and start are shared with every caller and every function run here
run() {
    f=$1
    shift
    start=$(date +%s)
    "$@" > "$OUT/$f"
    printf '%s\t%s\n' "$f" "$(($(date +%s) - start))" >> "$OUT/status.tsv"
}
```

```sh
#!/bin/sh
# A sourced library: every variable it sets carries the lib_ prefix, and no caller uses that prefix.
lib_run() {
    lib_name=$1
    shift
    lib_out=$("$@")
    lib_code=$?
    printf '%s\texit %s\t%s lines\n' "$lib_name" "$lib_code" "$(printf '%s\n' "$lib_out" | wc -l)"
}

# A collector of the caller's own; its loop variable is f, as any caller's may be.
list_args() {
    for f in "$@"; do
        printf '%s\n' "$f"
    done
}

start=100 # the caller's own timer; lib_run never sets it
lib_run args.txt list_args one two three # the row is named args.txt, not three
echo "the caller's start is still: $start"
```
