# Shell scripts: globs

## Copy a name the kernel makes from the driver source, and test the glob on a fake tree

**Applies:** general · **Recorded cases:** 1

A directory or file name the kernel makes (debugfs, sysfs, `/dev`) is copied from the driver's source, the
format string that builds it cited in a comment, never typed from memory. The function takes the root (`/sys`,
`/sys/kernel/debug`) as an argument, and a test runs it on a fake tree holding the name the source makes, and on
one without it. In sh a glob that matches nothing stays the literal pattern: guard the loop with `[ -e ]` or
`[ -f ]`, and say loudly which pattern found nothing, so a wrong name does not read like a missing device.

```sh
# BAD: typed from memory; matches nothing, and nothing says so
for f in /sys/kernel/debug/corsair_psu*/*; do
    [ -f "$f" ] || continue
    printf '%s\t%s\n' "$f" "$(cat "$f")"
done
```

```sh
#!/bin/sh
# psu_files [ROOT]: the driver's debugfs files, "directory/file <TAB> value" each. The kernel names the
# directory corsair-psu-<HID device> (drivers/hwmon/corsair-psu.c: scnprintf "%s-%s" of DRIVER_NAME and
# dev_name); the module's name is corsair_psu, so the pattern is copied from the source, not from lsmod.
psu_files() {
    psu_root=${1:-/sys/kernel/debug}
    psu_found=0
    for psu_p in "$psu_root"/corsair-psu-*/*; do
        [ -f "$psu_p" ] || continue # matched nothing: the glob is still the literal pattern
        psu_found=1
        printf '%s\t%s\n' "${psu_p#"$psu_root"/}" "$(cat "$psu_p")"
    done
    if [ "$psu_found" -eq 0 ]; then
        echo "psu_files: nothing matches $psu_root/corsair-psu-*/*" >&2
        return 1
    fi
}

# The test: a fake tree with the name the source makes, and one without it.
t=$(mktemp -d) || exit 1
mkdir -p "$t/debug/corsair-psu-0003:0000:0000.0001" "$t/empty"
echo CORSAIR > "$t/debug/corsair-psu-0003:0000:0000.0001/vendor"
psu_files "$t/debug" || exit 1
if psu_files "$t/empty"; then exit 1; fi
echo "ok: found in the fake tree, a loud failure without it"
```
