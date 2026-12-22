# Shell scripts: testing

## A test runs its fake by path, never through PATH

**Applies:** general · **Caught by:** a test suite that never ended · **Recorded cases:** 1

A test that stands in a fake for a real tool (fio, dd, a package manager) hands the script under test the fake's
full path, through a variable the script reads (`"${WRITE_TEST_FIO:-fio}"`). It never puts the fake's directory first
on `PATH`. A fake found through `PATH` that setup has lost (a reset that empties the test's temp dir, a typo in the
dir name, a fake that is not executable) is skipped without a word, and the real tool runs: real writes, real
network, real time. A fake named by its path that is missing fails the run with "No such file or directory", which
the test reports.

```bash
# BAD: when setup has lost the fake, the real fio runs
PATH="$T/bin:$PATH" ./write-test.sh live "$T/media/CARD" 15
```

```bash
#!/bin/bash
# A script under test calls its tool through a variable; the test sets it to the fake's full path.
# Shows both outcomes: the fake runs, and a fake that setup lost fails the run instead of the real tool running.
set -euo pipefail
run_tool() { "${MEASURE_FIO:-fio}" --name=seq --rw=write; } # the script under test's call

t=$(mktemp -d)
trap 'rm -rf -- "$t"' EXIT
printf '%s\n' '#!/bin/bash' 'echo "fake fio: $*"' >"$t/fio"
chmod +x "$t/fio"
MEASURE_FIO=$t/fio run_tool # prints: fake fio: --name=seq --rw=write
mv "$t/fio" "$t/fio.lost"   # setup lost the fake
if MEASURE_FIO=$t/fio run_tool 2>/dev/null; then
    echo "BUG: something ran in the fake's place" >&2
    exit 1
fi
echo "a lost fake fails the run"
```
