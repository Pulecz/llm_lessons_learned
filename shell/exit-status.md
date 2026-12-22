# Shell scripts: exit status

## Read a bit-mask exit status bit by bit: fail only on the bits that mean the command failed

**Applies:** shell · **Seen on:** smartctl 7.5 · **Recorded cases:** 1

When a tool's man page defines its exit status as a bit mask (smartctl(8) "EXIT STATUS"), copy the bit list into
a comment next to the call and decide per bit: which bits mean the tool produced nothing (fail), and which come with
a full output (record them, do not fail). Mask with the failure bits only, write the whole status into the output,
and test every bit class with a fake tool on `PATH`.

```sh
# BAD: bit 2 comes with a full report, and this calls it a failure
smartctl -x "$1"
[ $(($? & 7)) -eq 0 ]
```

```sh
#!/bin/sh
# smart_report DEVICE: smartctl -x, its exit status as the last line. smartctl(8) EXIT STATUS is a bit
# mask: bit 0, the command line did not parse; bit 1, the device did not open. Only those mean there is
# no report. Bit 2 (a command to the disk failed, such as an optional log the disk lacks) and bits 3-7
# (findings about the disk) come with a full report: they are data, read from the last line.
smart_report() {
    smartctl -x "$1"
    smart_status=$?
    echo "# smartctl exit status $smart_status"
    [ $((smart_status & 3)) -eq 0 ]
}

# The test: a fake smartctl on PATH exits with each status; only bits 0-1 fail.
bin=$(mktemp -d) || exit 1
# The fake expands $FAKE_EXIT when it runs, not here.
# shellcheck disable=SC2016
printf '#!/bin/sh\necho report\nexit "$FAKE_EXIT"\n' > "$bin/smartctl"
chmod +x "$bin/smartctl"
for case in 0:0 4:0 64:0 68:0 1:1 2:1 6:1; do
    if (PATH=$bin:$PATH FAKE_EXIT=${case%:*} && export PATH FAKE_EXIT && smart_report /dev/null > /dev/null); then
        got=0
    else
        got=1
    fi
    [ "$got" -eq "${case#*:}" ] || { echo "exit ${case%:*}: fails=$got, want ${case#*:}" >&2; exit 1; }
done
echo "ok: 0, 4, 64, 68 pass; 1, 2, 6 fail"
```
