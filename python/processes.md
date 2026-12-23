# Python: processes

## A subprocess that writes files gets an explicit `cwd=`

**Applies:** python · **Caught by:** a test that runs the call from another directory and checks where the files land · **Recorded cases:** 5

`subprocess.run` without `cwd=` runs the child in the caller's working
directory, which is wherever the user started the program. A child that writes
relative paths (`git clone`, a downloader, a build tool) then writes into that
directory: the project's repo, the home directory, a mount. Pass `cwd=` to
every child that writes files, create that directory first, and do not rely on
a tool reading its own destination variable: some do not. A relative path the
user gave, handed on to a child that starts in another directory, is the same
trap from the other side: resolve it where the argument is read, and check that
a file the child was to write is there before reporting it.

```python
# BAD
subprocess.run(["aur", "fetch", *packages], check=True)   # clones into wherever the user started us
```

```python
import os
import pathlib
import subprocess
import sys
import tempfile


def fetch(names, dest):
    """Run the child in dest, wherever this program was started."""
    dest.mkdir(parents=True, exist_ok=True)
    for name in names:
        subprocess.run([sys.executable, "-c", f"open({name!r}, 'w').close()"], cwd=dest, check=True)


with tempfile.TemporaryDirectory() as started_in, tempfile.TemporaryDirectory() as cache:
    os.chdir(started_in)
    fetch(["pkg-a"], pathlib.Path(cache) / "sync")
    assert (pathlib.Path(cache) / "sync" / "pkg-a").exists()
    assert not (pathlib.Path(started_in) / "pkg-a").exists()
    os.chdir("/")
```

## Never let an error look like an empty result

**Applies:** python · **Caught by:** a test that makes the result builder (or the helper process) raise and expects an error, not an empty list · **Recorded cases:** 8

"Nothing found" is a normal answer, so code that turns failures into it hides
bugs as data. A made-up value does the same. Five ways to do it:
- `except Exception: pass` around building results turns any bug in that code,
  an `AttributeError` included, into a missing result.
- Reading exit status 1 of a helper as "no results": an uncaught Python
  exception exits 1 too.
- Replacing a `None` that crashed the output with a placeholder (an epoch date,
  an empty string) makes the crash go away and leaves the code that wrote the
  `None` in place.
- A loop that stops at its iteration cap and returns what it has, in the same
  shape as a finished run.
- A fallback list whose servers do not all hold the same data: a regional mirror
  answers a question about elsewhere with status 200 and an empty list, which is
  true of its data and false of the world.

Catch only the exception you expect, by name, and count what you skip. A
helper you own reports "nothing found" with a status of its own (0 and no
output, or a dedicated code), never 1. When a `None` turns up where a value
belongs, find what wrote it. A capped loop says why it stopped, and its caller
raises on a stall rather than filtering it out.

```python
# BAD
try:
    hits.append(to_result(doc))
except Exception:
    pass                                   # an AttributeError here empties every search
```

```python
import subprocess
import sys

NO_RESULTS = 3   # the helper's own "nothing found"; 1 is what a traceback exits with


def run_helper(code):
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)


def results(proc):
    if proc.returncode == NO_RESULTS:
        return []
    if proc.returncode != 0:
        raise RuntimeError(f"helper exited {proc.returncode}: {proc.stderr[-300:]}")
    return proc.stdout.splitlines()


crash = run_helper("raise TypeError('version mismatch')")
assert crash.returncode == 1
assert results(run_helper(f"raise SystemExit({NO_RESULTS})")) == []
try:
    results(crash)
except RuntimeError:
    pass
else:
    raise AssertionError("a crash read as an empty result")
```

```python
data = {}
current_minute = None                  # set by the first message, one line too late
data.setdefault(current_minute, {})    # a None key, accepted without a word
current_minute = "20:15"
data.setdefault(current_minute, {})["you"] = "hello"
assert None in data                    # the dump then fails on None.strftime; find this line
```

## A batch run caps its own memory

**Applies:** general · **Caught by:** a run over twice the input that compares peak RSS, and a smoke run with a tiny per-worker cap · **Recorded cases:** 6

A tool that works through a large input, or fans out workers, enforces a memory
budget itself:
- it streams the input instead of loading all of it;
- each worker checks its own RSS and exits to be replaced when it is over
  budget;
- the whole run starts inside a cgroup limit (`systemd-run --user --scope -p
  MemoryMax=...`);
- a session's own probes and one-off runs count too: capped from the first run,
  peak RSS measured on a small n before the run scales (`/usr/bin/time -f %M`),
  spill written to a real disk (a tmpfs `/tmp` is RAM), and a run that ends
  without output looked up in `journalctl -k` before it runs again;
- a test repeated in a loop, or several test runs at once, is a batch run
  too, however small the test: one copy measured first, then two at once,
  inside the limit, with `--basetemp` on a real disk, and never more copies
  while `/proc/pressure/memory` shows `full` above a few percent. Copies x
  processes per copy x memory per process has to fit into what is free with
  swap counted as zero; a test that opens a process pool multiplies.

A runbook line saying "watch the memory" is not a cap. Without one, a leak or a
full load meets the kernel's OOM killer, and on a desktop that can take the
whole session with it.

```sh
# the whole run inside a memory limit, outside the desktop session's cgroup
systemd-run --user --scope --quiet -p MemoryMax=32G -p MemorySwapMax=0 -p OOMPolicy=continue \
    python -c 'print("the batch runs here")'
```

```python
import resource
import sys

EX_TEMPFAIL = 75   # "over budget, start me again": the driver resends what is left


def over_budget(max_rss_gib):
    peak_kib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss   # KiB on Linux
    return peak_kib > max_rss_gib * 1024 * 1024


def worker(documents, handle, max_rss_gib):
    """Handle documents until the budget is spent; every finished one is already written."""
    for document in documents:
        handle(document)
        if over_budget(max_rss_gib):
            sys.exit(EX_TEMPFAIL)


done = []
worker(["a", "b"], done.append, max_rss_gib=64)
assert done == ["a", "b"]
try:
    worker(["c", "d"], done.append, max_rss_gib=0.000001)   # a tiny cap: recycle after one
except SystemExit as stop:
    assert stop.code == EX_TEMPFAIL and done == ["a", "b", "c"]
else:
    raise AssertionError("the worker ran past its budget")
```

## A long batch is timed on one unit first, carries its own deadline, and flushes its progress

**Applies:** general · **Caught by:** one unit of the real, largest input timed before the batch starts, and a look at the progress file during the run · **Recorded cases:** 4

Before a job that will outlast a coffee break:
- time one unit (a file, a seed, a snapshot) on the real and largest input,
  then multiply; an estimate scaled from a smaller input misses every term that
  grows faster than the input. The unit is the whole unit, run by the code the
  job runs: one part of it timed and multiplied by a count (one search times
  the origins) misses every other part of the unit;
- before running units in parallel, read one worker's resident memory on the
  largest unit, then multiply by the workers; a pool of N runs N copies of
  whatever a unit caches;
- time the unit as the pool will run it, among the other workers: N workers on
  N cores share caches and memory bandwidth, so a unit can take twice as long as
  alone;
- keep each finished unit on disk as it ends (write a temporary file, then
  `os.replace` it), keyed by a hash of the inputs and the code, and let a rerun
  skip the units already kept; a job that writes only at the end loses all of
  it to any stop, crash or deadline;
- put the stop on the job itself (`timeout 2h ...`); a deadline told to someone
  is not a stop, least of all from a session that may not be running then;
- print one progress line per unit with `flush=True` (or run `python -u`):
  Python's stdout to a file or a pipe is block-buffered, so a job that prints
  per unit shows nothing until it ends, and a slow job looks hung.

```sh
# the deadline on the job, unbuffered output: the log shows each unit as it ends
timeout 2h python -u -m tool.batch > batch.log 2>&1
```

```python
import io
import time


def run(units, handle, log):
    """Handle each unit, one flushed progress line after each."""
    start = time.monotonic()
    for k, unit in enumerate(units, 1):
        handle(unit)
        print(f"{k}/{len(units)} done, {time.monotonic() - start:.0f} s", file=log, flush=True)


log = io.StringIO()
done = []
run(["a", "b"], done.append, log)
assert done == ["a", "b"] and log.getvalue().splitlines()[-1].startswith("2/2 done")
```

```python
import hashlib
import json
import os
import tempfile
from pathlib import Path


def run_units(units, work, out: Path, key: str) -> dict:
    """Each finished unit is kept in out/<unit>.json; a rerun with the same key skips it.
    A unit with a slash in its name is refused: it would be written elsewhere."""
    out.mkdir(parents=True, exist_ok=True)
    done = {}
    for unit in units:
        if "/" in str(unit):
            raise ValueError(f"a unit's name is a file name here: {unit!r}")
        path = out / f"{unit}.json"
        if path.is_file():
            part = json.loads(path.read_text())
            if part["key"] == key:
                done[unit] = part["result"]
                continue
        result = work(unit)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"key": key, "result": result}))
        os.replace(tmp, path)  # whole or absent, even if the job is stopped here
        done[unit] = result
    return done


out = Path(tempfile.mkdtemp())
key = hashlib.sha256(b"the inputs and the code").hexdigest()
calls = []
assert run_units(range(3), lambda u: calls.append(u) or u * u, out, key) == {0: 0, 1: 1, 2: 4}
(out / "2.json").unlink()  # a stop before unit 2 was kept
assert run_units(range(3), lambda u: calls.append(u) or u * u, out, key) == {0: 0, 1: 1, 2: 4}
assert calls == [0, 1, 2, 2]
try:
    run_units(["../escaped"], len, out, key)
except ValueError:
    pass
else:
    raise AssertionError("a unit was kept outside the folder")
```

## Give a child process `stdin=subprocess.DEVNULL` unless it reads input

**Applies:** python · **Seen on:** the `claude` CLI as a child of a Python loop · **Caught by:** a test that spawns the child with an open, never-closed stdin and a short timeout · **Recorded cases:** 4

`subprocess.run` and `Popen` hand the child the parent's stdin unless told
otherwise. A CLI that reads stdin when it is not a terminal, or that waits for
a prompt, then blocks on input that never comes: under a terminal, under a
pipe nobody closes, under a service manager. From outside it looks like a slow
child. Pass `stdin=subprocess.DEVNULL` to every child that takes its input from
arguments.

```python
# BAD
subprocess.run(["claude", "-p", prompt], capture_output=True, text=True, timeout=240)
```

```python
import subprocess
import sys

child = [sys.executable, "-c", "import sys; sys.stdin.read(); print('done')"]

held = subprocess.Popen(child, stdin=subprocess.PIPE)   # an open stdin nobody closes
try:
    held.wait(timeout=1)
    raise AssertionError("the child should be waiting on stdin")
except subprocess.TimeoutExpired:
    held.kill()                                          # the pid we started, nothing else
    held.wait()

done = subprocess.run(child, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5)
assert done.stdout == "done\n"
```

The reverse also bites: a command that does read stdin must not get `/dev/null`. `python -` reads its program from
stdin, so in `python - <<'EOF' ... EOF </dev/null` the later redirection replaces the heredoc: Python runs an empty
program and exits 0, with no output and no error. And a heredoc ends at the first line equal to its delimiter, also
one inside the script's own text: the shell then runs the rest of the script as commands. Pick a delimiter the
content cannot hold, or write the script to a file first.

```sh
# BAD: the later redirection wins; python runs an empty program and exits 0
python - <<'EOF' </dev/null
print("never printed")
EOF
```

```sh
# GOOD: the heredoc already is python's stdin; a child the script starts gets DEVNULL in the code
python - <<'PYEOF'
print("printed")
PYEOF
```

A child that asks for a password goes around stdin: it opens `/dev/tty`, the controlling terminal, so
`stdin=subprocess.DEVNULL` does not stop its prompt. A child that does read its password from stdin still prints
the prompt before it fails on `/dev/null`, and what the user types next lands on the shell's command line once
the parent exits. Switch the prompt off with the child's own option (for a read, a fixed dummy password that is
no secret), and test it on a pty, the one place the prompt shows. Before pointing a user at a child's own prompt,
check on a pty that it hides what is typed: some never turn echo off.

## A wait for a server to come up also watches the server

**Applies:** general · **Seen on:** a bench hook starting a web server on a box (bench_kit, 2026-10-16) · **Caught by:** a test whose server is refused at start (a held lock) and that times the wait; a prompt driver run against a text the program does not print · **Recorded cases:** 3

A loop that waits for a freshly started server's port, with only a time limit,
turns a server that died at start into a full timeout, every time. Check the
child on each turn and stop as soon as it is gone. With a `Popen`, `poll()`
does it and reaps the child. With only a pid (the child of another shell),
`os.kill(pid, 0)` is not enough: an exited child its parent has not reaped yet
is a zombie and still answers it; read the state in `/proc/<pid>/stat` instead.

A wait on the server's log keys on the line printed after it listens, read in the
server's source, never on one that only sounds ready: uvicorn logs "Application
startup complete" from the app's lifespan before it creates the socket, and
"Uvicorn running on" after. A socket the test bound, listened on and handed down
hides the gap (connections queue in its backlog); a server that binds its own port
refuses them. Read the line in the mode the test runs: uvicorn logs "Uvicorn running
on" only for a socket it binds itself, and nothing after `create_server` for sockets
handed to `Server.run(sockets=...)`. There the child prints its own line after
`await super().startup()` in a `uvicorn.Server` subclass, and the test waits for that.

The same holds for a script that answers another program's prompts on a pty: it
waits for a prompt text, and a text that never appears costs the outer time limit
while the program sits at its prompt, saying nothing. Take the text from the
program's own output (a dry run's log) or from the string its code builds with the
variables resolved, never from what the prompt is about. Stop as soon as the output
has been quiet for a few seconds with an answer still pending, and print the last
output.

```python
# BAD
while time.monotonic() < end:          # a server that died at start costs the whole limit
    try:
        socket.create_connection((host, port), timeout=1).close()
        break
    except OSError:
        time.sleep(0.05)
```

```python
import os
import socket
import subprocess
import sys
import time


def wait_for_port(port, proc, limit=10.0):
    """True once the port accepts; False as soon as the server exits (poll() reaps it), or at the limit."""
    end = time.monotonic() + limit
    while time.monotonic() < end:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return True
        except OSError:
            pass
        if proc.poll() is not None:
            return False
        time.sleep(0.05)
    return False


# a server refused at start, as a second one on a locked data directory is
refused = subprocess.Popen([sys.executable, "-c", "import sys; sys.exit('lock held')"],
                           stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.5)
os.kill(refused.pid, 0)   # no error: an exited, unreaped child is a zombie and still answers
t0 = time.monotonic()
assert wait_for_port(19397, refused) is False
assert time.monotonic() - t0 < 1.0
```

```python
import os
import select
import sys
import time


def answer_prompts(cmd, answers, quiet=5.0):
    """Answer (prompt text, reply) pairs in order on a pty; return the exit code.

    Raises TimeoutError as soon as the output has been quiet for `quiet` seconds
    while an answer is still pending: the program sits at a prompt the text missed.
    """
    pid, fd = os.forkpty()
    if pid == 0:
        os.execvp(cmd[0], cmd)
    seen, last = "", time.monotonic()
    while True:
        ready, _, _ = select.select([fd], [], [], 0.2)
        if ready:
            try:
                data = os.read(fd, 4096)
            except OSError:  # EIO: the child closed its side of the pty
                break
            if not data:
                break
            seen = (seen + data.decode(errors="replace"))[-2000:]
            last = time.monotonic()
            if answers and answers[0][0] in seen:
                os.write(fd, answers.pop(0)[1].encode() + b"\r")
                seen = ""
        elif answers and time.monotonic() - last > quiet:
            os.kill(pid, 9)  # the pid this function started, never a name
            os.waitpid(pid, 0)
            raise TimeoutError(f"quiet {quiet} s, waiting for {answers[0][0]!r}; last output {seen[-80:]!r}")
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status)


# the program builds its prompt from a variable, as f"Select {noun}s" did
child = [sys.executable, "-c", 'noun = "track"; print("got", input(f"Select {noun}s: "))']

assert answer_prompts(child, [("Select tracks", "all")]) == 0   # the text it prints

t0 = time.monotonic()
try:
    answer_prompts(child, [("Select subtitle", "all")], quiet=1.0)  # a guessed text
    raise AssertionError("a missed prompt must not pass")
except TimeoutError as e:
    print("stopped:", e)
assert time.monotonic() - t0 < 3.0
```

## A check on a new child's /proc entry waits for its exec: `Popen` returns before the new arguments show

**Applies:** general · **Seen on:** Python 3.14.10 on Linux 7.3 (Arch), a timing probe starting a web server · **Caught by:** the probe's own check that the pid was its server, then a repro of 200 starts · **Recorded cases:** 1

A child's `/proc/<pid>/cmdline` names the new program only once its exec has put
the new arguments in place, and `subprocess.Popen` can return before that: read
at once, the file is usually empty (CPython starts the child with `vfork` where it
can, and the parent resumes when the child's exec drops the old memory, before the
new arguments are set up). A check that the pid is the program it
started then fails for a child that is fine. Worse, a check that sits before the
code that stops the child leaves the child running when it fails. Wait for the
arguments, bounded and watching the child, and put the stop-on-failure right
after `Popen`, around everything that can raise.

```python
# BAD
proc = subprocess.Popen([BIN, "30"], start_new_session=True)
with open(f"/proc/{proc.pid}/cmdline", "rb") as f:      # usually empty this soon: the exec is not done
    assert f.read().split(b"\0")[0].decode() == BIN     # fails, and nothing stops the child
```

```python
import os
import signal
import subprocess
import time

BIN = "/usr/bin/sleep"


def argv0(pid):
    with open(f"/proc/{pid}/cmdline", "rb") as f:
        return f.read().split(b"\0")[0].decode()


def wait_exec(proc, program, limit=10.0):
    """True once the child's arguments name program; False if it exits first, or at the limit."""
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if argv0(proc.pid) == program:
            return True
        if proc.poll() is not None:
            return False
        time.sleep(0.01)
    return False


def start(argv):
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, start_new_session=True)
    try:  # from here on, any failure stops the child
        if not wait_exec(proc, argv[0]):
            raise RuntimeError("the started pid did not become the program")
        return proc
    except BaseException:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait()
        raise


procs = [start([BIN, "30"]) for _ in range(50)]
assert all(argv0(p.pid) == BIN for p in procs)
for p in procs:
    os.killpg(p.pid, signal.SIGTERM)   # each its own session and group: start_new_session=True
    p.wait()
```

## Write a measurement to disk before formatting it, and test the formatting with fabricated rows

**Applies:** general · **Caught by:** a test that renders the report from fabricated rows, and one that drops a display-only key and checks the file is still written · **Recorded cases:** 1

A run that takes minutes or a booked resource produces its result once. If
the code that prints a table sits between the result and the only write, a
`KeyError` in a column name throws the result away with the traceback. Write
the raw result first, then format it in a separate function that a test can
feed with made-up rows in half a second.

```python
# BAD
rows = run_benchmark()                                  # 30 minutes
print(table(rows, columns=["model", "fenced", "clean"]))
Path("bench.json").write_text(json.dumps(rows))         # never reached on a KeyError above
```

```python
import json
import pathlib
import tempfile


def report(rows, columns):
    return "\n".join(" ".join(str(row[c]) for c in columns) for row in rows)


def finish(rows, path, columns):
    path.write_text(json.dumps(rows))       # the result is safe before any formatting
    return report(rows, columns)


with tempfile.TemporaryDirectory() as tmp:
    path = pathlib.Path(tmp, "bench.json")
    rows = [{"model": "m1", "fenced_events": 3}]          # fabricated: no GPU needed
    try:
        finish(rows, path, ["model", "fenced"])            # the stale column name
    except KeyError:
        pass
    assert json.loads(path.read_text()) == rows            # the measurement survived
    assert finish(rows, path, ["model", "fenced_events"]) == "m1 3"
```

## A thread that reports changes starts from what was last reported

**Applies:** general · **Caught by:** a test that makes the change before the reporting thread starts and times the report · **Recorded cases:** 1

A watcher thread that polls a state and reports when it changes (a pause flag, a
connection state, a config reload) compares each poll with the value it reported
last. If it takes its first "last value" from the state when the thread starts, a
change that landed before the thread did looks like no change, and the report waits
for whatever comes next: a periodic tick, the next real change, or never. Start from
the value the consumer last heard (often the initial one the program announced), not
from a fresh read of the state.

```python
# BAD
def tick():
    was_paused = controller.paused   # a pause that came first is "no change"
    while not finished.wait(0.2):
        if controller.paused != was_paused:
            ...
```

```python
import threading
import time


class Flag:
    on = False


def ticker(flag, finished, report):
    last = False  # what the consumer last heard: the run starts "off"
    while not finished.wait(0.05):
        if flag.on != last:
            last = flag.on
            report(last)


flag, finished, seen = Flag(), threading.Event(), []
flag.on = True  # the change lands before the thread starts
t = threading.Thread(target=ticker, args=(flag, finished, seen.append))
t.start()
time.sleep(0.2)
finished.set()
t.join()
assert seen == [True], seen
```

## A thread that stamps arrival times shares the GIL: other threads hold it only briefly, then block

**Applies:** python · **Caught by:** the stamp checked against one the sender took on the same clock · **Recorded cases:** 1

A reader thread that blocks in `select` or `os.read` and stamps what arrives
(`time.monotonic_ns()` right after the read) holds no GIL while it waits, but it
must take the GIL back before it can run the line that stamps. If another thread of
the same process is in a long pure-Python loop at that moment (a scan of a whole
screen, a parse, a match over every row), the stamp waits until that loop ends or
until the interpreter forces a hand-over (`sys.getswitchinterval()`, 5 ms). The
reading is then late by up to that much, and nothing in the program says so. Keep
every other thread's GIL-holding work short (work on what changed, not on
everything) and let it block between pieces (`Condition.wait`, `Event.wait`, a
queue); `time.sleep(0)` does not hand the GIL over, since the spinning thread takes
it straight back. A stamp that must be exact is taken in another process.

```python
# BAD
while not pred(screen):           # pred scans every cell: 2-3 ms with the GIL held
    changed.wait(timeout)         # the reader that stamps chunks waits behind each scan
```

```python
import os
import threading
import time


def stamp_delay(check):
    """A child writes its own write time; a reader thread stamps the read while the main thread
    runs `check`. Returns the stamp minus the write, in ns."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:  # the child: another process, so its write never waits for our GIL
        os.close(r)
        time.sleep(0.01)
        os.write(w, str(time.monotonic_ns()).encode())
        os._exit(0)
    os.close(w)
    got = []

    def reader():
        data = os.read(r, 64)  # blocks without the GIL
        got.append(time.monotonic_ns() - int(data))

    t = threading.Thread(target=reader)
    t.start()
    check(0.03)  # the main thread's work while the write lands
    t.join()
    os.waitpid(pid, 0)
    os.close(r)
    return got[0]


def whole_screen_check(seconds):
    # BAD shape: one long pure-Python loop (a scan of every cell) holds the GIL; the reader
    # gets it only at the interpreter's forced hand-over (sys.getswitchinterval(), 5 ms).
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        pass


def short_checks(seconds):
    # GOOD shape: a short check (the changed rows only), then a blocking wait, as a waiter
    # does between chunks. A blocked thread holds no GIL, so a woken reader runs at once.
    # (`time.sleep(0)` is no substitute: the spinning thread takes the GIL straight back.)
    more = threading.Event()
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        piece = time.perf_counter() + 0.0001
        while time.perf_counter() < piece:
            pass
        more.wait(0.001)


bad = stamp_delay(whole_screen_check)
good = stamp_delay(short_checks)
print(f"stamp late by {bad / 1e6:.2f} ms behind one long loop, {good / 1e6:.2f} ms behind short ones")
assert bad > 1_000_000, bad
assert good < bad, (good, bad)
```

## In Playwright's sync API, poll with `page.wait_for_timeout`, never `time.sleep`

**Applies:** python · **Seen on:** playwright 1.63.0 (uv script env) driving the system Chromium 154, Python 3.14 · **Recorded cases:** 1

The sync API runs Playwright's event loop only while your code is inside one of
its calls. `time.sleep` is not one: no event is dispatched while it runs, so
cached properties such as `page.url` keep their old value. A loop that sleeps
and reads `page.url` never sees a client-side route change (a hash change, a
`pushState`), however long it waits. `page.wait_for_timeout(ms)` waits the same
time and dispatches events while it does. A loop that also calls something like
`page.query_selector` each turn hides the bug, because that call pumps events.

```python
# BAD
while not re.search(until_url, page.url):  # page.url is never refreshed
    time.sleep(2)
```

```python
import re


def wait_for_url(page, pattern, timeout_s=900.0, poll_s=2.0):
    """True once page.url matches pattern; waits through Playwright so its events (navigations) are dispatched."""
    waited = 0.0
    while waited < timeout_s:
        if re.search(pattern, page.url):
            return True
        page.wait_for_timeout(poll_s * 1000)
        waited += poll_s
    return False
```

## Never `source` a dotenv file; let the settings reader read it, selected by a variable

**Applies:** general · **Caught by:** a test that loads a file holding `$`, `;` and an unquoted space and compares the values · **Recorded cases:** 1

A `.env` file is dotenv syntax, not shell: `KEY=rest of the line`. `set -a; .
./.env.prod` hands it to the shell, which ends a value at a space, expands
`$name` (to nothing when unset) and runs whatever follows a `;` as a command.
`uv run --env-file` expands `$` too and rejects unquoted spaces. Let the
program's own settings reader (pydantic-settings, python-dotenv) read the file,
and select the production file with one variable the reader honours
(`APP_ENV_FILE=.env.prod`); a named file that does not exist is an error, never
a fall back to the dev defaults. python-dotenv still expands `${NAME}`, quoted or
not: no value may contain that form.

```sh
# BAD
set -a; . ./.env.prod; set +a   # a `$` in the password vanishes; text after a `;` runs
```

```python
import os
import pathlib
import tempfile

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_prefix": "APP_"}
    database_url: str = "postgresql://app@localhost/app"
    user_agent: str = "app"


def env_files():
    """The dev file by default; APP_ENV_FILE names another, which must exist."""
    chosen = os.environ.get("APP_ENV_FILE")
    if chosen is None:
        return (".env",)
    if not pathlib.Path(chosen).is_file():
        raise RuntimeError(f"APP_ENV_FILE={chosen} is not a file")
    return (chosen,)


with tempfile.TemporaryDirectory() as d:
    prod = pathlib.Path(d) / ".env.prod"
    prod.write_text(
        "APP_DATABASE_URL=postgresql://app:pa$s!w;rd@db.example/app\n"
        "APP_USER_AGENT=App/1.0 (https://example.org) httpx\n"
    )
    os.environ["APP_ENV_FILE"] = str(prod)
    settings = Settings(_env_file=env_files())
    assert settings.database_url == "postgresql://app:pa$s!w;rd@db.example/app"
    assert settings.user_agent == "App/1.0 (https://example.org) httpx"
    del os.environ["APP_ENV_FILE"]
```

## A unix socket's path is at most 107 bytes: a server's sockets go in a short directory

**Applies:** general · **Seen on:** a private PipeWire 1.6.10 started from a Python driver, system Python 3.14 · **Caught by:** the server's own log, "File name too long" · **Recorded cases:** 1

`sun_path` in `struct sockaddr_un` is 108 bytes on Linux, the terminating NUL
one of them, so a socket path of 108 bytes or more cannot be bound or
connected. A driver that gives each run a directory named after its stamp,
deep in a project tree, and starts a server with its runtime dir there, builds
paths that pass one day and fail when a longer socket name or a deeper run dir
is added. Python's own `bind` raises `OSError: AF_UNIX path too long`; a server
started as a child prints its own error to its log and exits, which the driver
sees only as "no socket". Measure the longest socket path the server will make
before starting it, and put the runtime dir in a short directory of its own
when it does not fit; keep the logs and configs in the run dir. Let
`tempfile.mkdtemp` make that directory: under `/tmp` another user can guess a
name with a pid in it, and `mkdir(exist_ok=True)` takes the one they made first.

```python
# BAD
run = run_dir / "pw" / "run"                     # deep: grows with the stamp and the socket's name
env["XDG_RUNTIME_DIR"] = str(run)
```

```python
import os
import socket
import tempfile
from pathlib import Path

SUN_PATH_MAX = 107  # sizeof(sun_path) is 108 on Linux, one byte for the NUL


def socket_dir(deep, short_root, longest_name):
    """Where a server's sockets go: under `deep` when its longest socket fits, else a new
    directory under `short_root`, 0700, which the caller removes at the end."""
    if len(os.fsencode(deep / longest_name)) <= SUN_PATH_MAX:
        return deep
    return Path(tempfile.mkdtemp(prefix="run-", dir=short_root))


root = Path(tempfile.mkdtemp())
deep = root / ("stamp-" * 16)
deep.mkdir()
s = socket.socket(socket.AF_UNIX)
try:
    s.bind(str(deep / "pipewire-0-manager"))
    raise SystemExit("a path this long was expected to fail")
except OSError:
    pass
planted = root / f"run-{os.getpid()}"  # another user made the name they guessed
planted.mkdir()
d = socket_dir(deep, root, "pipewire-0-manager")
assert d not in (deep, planted) and d.stat().st_mode & 0o777 == 0o700
s.bind(str(d / "pipewire-0-manager"))
s.close()
```

## Unmount a FUSE mount before closing fusermount3's control socket: `auto_unmount` skips a mount whose server still answers

**Applies:** general · **Seen on:** fuse3 3.18.3 `fusermount3`, Linux 7.2, a stdlib Python FUSE server on the system Python 3.14 · **Caught by:** a probe that read `/proc/self/mountinfo` after the close · **Recorded cases:** 5

A FUSE server mounted through `fusermount3 -o auto_unmount` keeps the helper
alive on a control socket, and when that socket closes the helper unmounts only
a mount whose server is gone. Close the socket while the serving thread still
answers and the mount stays; close the /dev/fuse fd after that and every access
to the mountpoint fails with ECONNABORTED until someone runs `fusermount3 -u
-z` on it. Shut down in this order: `fusermount3 -u MOUNTPOINT` (the kernel
then ends the server's blocked read with ENODEV), join the serving thread,
close the fd, close the control socket, wait for the helper. Keep
`auto_unmount` for the crash path: a killed process closes the fd and the
socket together, and the helper removes the mount, but only when no other
process holds a copy of the fd. `socket.recv_fds` hands it over inheritable:
call `os.set_inheritable(fd, False)` at once, or a child started with
`pty.fork` or `os.fork` + exec keeps the connection alive after the driver.
A server that stalls on purpose (a request it never answers) keeps the mount
busy, so `fusermount3 -u` fails: write `1` to
`/sys/fs/fuse/connections/N/abort` (N = the mount's device minor in
`/proc/self/mountinfo`) before `fusermount3 -u -z`. The same abort ends a
time limit around such a request: once the server has read a request, a
killed client waits for the answer uninterruptibly, so a SIGKILL at the limit
leaves the client, the mount and everything that stats all mounts waiting;
abort first, then kill, and give each timed run its own mount. SIGTERM's
default action skips every `finally`: turn it into `SystemExit` in a driver
that mounts. The mount table is not the whole picture: a lazy unmount (`-u
-z`, or the one `auto_unmount` does) takes a mount out of /proc/mounts while a
process still holds a file on it, and its connection lives on with its
waiting requests. Record each mount's connection number together with the
creation time of its `/sys/fs/fuse/connections/N` folder (the kernel hands
freed numbers out again), check at the end of every run that those are gone,
and abort and report what stays; a sweep for connections without a mount
cannot tell whose they are. A mount just made can be busy for a moment that is
not yours: a desktop's volume monitor (`gvfs-udisks2-volume-monitor`) opens each
new mount to look at it, so an unmount soon after the mount fails with "Device
or resource busy". Ask again while the failure is busy, for a few seconds, and
when it still fails, name the processes whose cwd or open fd is under the mount
before giving up.

```python
# BAD
self.sock.close()     # the helper looks: the server still answers, so it keeps the mount
self.helper.wait(5)
os.close(self.fd)     # now a dead mount: ECONNABORTED until `fusermount3 -u -z`
```

```python
# BAD
_, fds, _, _ = socket.recv_fds(sock, 1, 1)
self.fd = fds[0]      # inheritable: a pty.fork child of this driver keeps the mount alive
```

```python
# BAD
except subprocess.TimeoutExpired:
    os.killpg(p.pid, signal.SIGKILL)
    p.communicate()   # waits for good: the kernel holds the killed client until the server answers
```

```python
import subprocess
import time


def unmount(point, wait_s=10.0):
    """`fusermount3 -u point`, asked again while it fails as busy (a volume
    monitor's look at a new mount), up to `wait_s`; another failure at once."""
    end = time.monotonic() + wait_s
    while True:
        r = subprocess.run(["fusermount3", "-u", str(point)], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, check=False)
        if r.returncode == 0 or "busy" not in r.stderr or time.monotonic() >= end:
            return r
        time.sleep(0.02)
```

```python
# BAD
for mnt, conn in our_mounts():   # from /proc/self/mountinfo: a lazily unmounted mount is gone from it,
    abort_connection(conn)         # its connection (and the process stuck on it) is not
```

## A child process gets `LC_ALL=C.UTF-8`, never `LC_ALL=C`: under C, libarchive refuses every UTF-8 file name

**Applies:** general · **Seen on:** bsdtar 3.8.11 (libarchive), glibc's built-in `C.UTF-8` · **Caught by:** a test that runs every command on an archive holding a non-ASCII name · **Recorded cases:** 2

Setting `LC_ALL=C` for children is a common way to get the same messages and
number formats on every machine. It also sets the character set to ASCII, and
a tool that converts names through the locale then refuses every name outside
it. Use `LC_ALL=C.UTF-8`: the same C messages and formats, with names read as
UTF-8. glibc has it built in, with nothing to generate.

Writers fail worse than readers. A writer that cannot convert a name may warn
once, exit 0 and store a substitute, so read every format back before calling
a warning harmless. A UTF-8 locale does not make a name that is not UTF-8 safe
either: a format that stores Unicode names (zip, 7z) changes it or makes it
unreadable. Refuse such a name before writing those formats; tar keeps the
bytes.

```python
# BAD
env["LC_ALL"] = "C"   # stable messages, and every UTF-8 name "cannot be converted"
```

```python
import os
import subprocess

env = {**os.environ, "LC_ALL": "C.UTF-8"}  # C's messages and formats, names read as UTF-8
print(subprocess.run(["locale", "charmap"], env=env, capture_output=True, text=True).stdout.strip())
```

## A program started inside `uv run` gets uv's venv first on PATH: start another project's script without it

**Applies:** python · **Seen on:** uv 0.13.10 `uv run --script`, Python 3.14.10 · **Caught by:** a test that puts a failing fake venv `python` first on PATH and runs the child through `#!/usr/bin/env python` · **Recorded cases:** 1

`uv run` sets `VIRTUAL_ENV` and puts the venv's `bin/` first on `PATH`, for the
process and for everything it starts. A child whose shebang is
`#!/usr/bin/env python`, as [the shebang rule](interpreter.md#the-interpreter-is-python-never-python3)
asks, then runs on that venv's interpreter: it sees none of pacman's packages
and none of the child's own dependencies. When the child is another project's
program, start it with this process's venv taken out: drop `sys.prefix`'s
`bin/` from `PATH`, and unset `VIRTUAL_ENV` when it names that venv. Leave the
rest of the environment, `PYTHONPATH` included, as the user set it.

```python
# BAD
subprocess.run([converter, "md", page])   # under `uv run`, the child's `env python` is uv's venv
```

```python
import os
import sys


def outside_venv(environ: dict[str, str]) -> dict[str, str]:
    """environ without the venv this process runs in, for another project's program."""
    env = dict(environ)
    if sys.prefix == sys.base_prefix:
        return env
    venv_bin = os.path.normpath(os.path.join(sys.prefix, "bin"))
    env["PATH"] = os.pathsep.join(
        entry for entry in env.get("PATH", "").split(os.pathsep)
        if os.path.normpath(entry) != venv_bin
    )
    if os.path.normpath(env.get("VIRTUAL_ENV", "")) == os.path.normpath(sys.prefix):
        del env["VIRTUAL_ENV"]
    return env


print(outside_venv(dict(os.environ)).get("PATH", "").split(os.pathsep)[0])
```

## A switch that turns off a check turns it off in the wrapped tool too: assert what the built command lacks

**Applies:** general · **Seen on:** yt-dlp-git 2026.08.19, Python 3.14.9 · **Caught by:** a unit test that asserts the flag is absent from the command the wrapper builds · **Recorded cases:** 1

A wrapper often keeps its own copy of a check the tool it runs also makes: a
list of done links beside the tool's own download archive, a cache beside the
tool's cache. A switch that means "skip the check" then has two layers to turn
off. Turning off only the wrapper's layer makes the switch look broken: the
tool still refuses, with its own message. Build the command so the switch
removes the tool's option as well, and test the built argument list for what
must be missing, not only for what the switch adds.

The link comes from outside, and yt-dlp reads its options in any place: a link that starts
with `-` is an option, and `--exec` runs a command. Options first, then `--`, then the link,
and only an http or https one.

```python
# BAD: -f skips the wrapper's list; yt-dlp's own archive still refuses
if not force and link in downloaded:
    return
cmd = ["yt-dlp", link, "--download-archive", "archive.txt"]
```

```python
def ytdlp_cmd(link: str, force: bool) -> list[str]:
    if not link.startswith(("http://", "https://")):
        raise ValueError(f"not an http or https link: {link!r}")
    cmd = ["yt-dlp", "--no-mtime"]
    if not force:
        cmd += ["--download-archive", "archive.txt"]
    return [*cmd, "--", link]  # after "--" nothing is read as an option


assert "--download-archive" in ytdlp_cmd("https://example.com/v", force=False)
assert "--download-archive" not in ytdlp_cmd("https://example.com/v", force=True)  # the assert that was missing
assert ytdlp_cmd("https://example.com/v", force=False)[-2:] == ["--", "https://example.com/v"]
for link in ("--exec=touch owned", "file:///etc/passwd"):
    try:
        ytdlp_cmd(link, force=False)
    except ValueError:
        continue
    raise AssertionError(f"built a command from {link!r}")
```

## A child's `ru_maxrss` starts at its parent's size: take a child's peak memory from GNU time, not from `os.wait4`

**Applies:** general · **Seen on:** Python 3.14.9, kernel 7.2.11 · **Caught by:** a case whose peak is known to be small, such as `true`, measured the same way · **Recorded cases:** 1

`os.wait4` (and `resource.getrusage(RUSAGE_CHILDREN)`) gives a child's peak
resident memory as `ru_maxrss`. For a child that Python spawned, that figure
includes the Python process's own resident size: the child starts as a copy
of the parent, and the high-water mark survives the `exec`. Measured here,
`/usr/bin/true` spawned from a process holding 200 MiB reads 210 MiB with
`preexec_fn` (which forces a `fork`) and 218 MiB without it. A driver that
measures small children from a large process measures itself.

Take the peak from a small parent instead: GNU time (`/usr/bin/time -f %M`,
Arch's `time` package) forks the command itself, so its child starts at
time's own few MiB. The same `true` reads 1.6 MiB.

```python
# BAD
child = subprocess.Popen(argv, stdin=subprocess.DEVNULL)
_, status, usage = os.wait4(child.pid, 0)
peak_kib = usage.ru_maxrss  # at least this Python process's own resident size
```

```python
import subprocess
import tempfile
from pathlib import Path


def peak_kib(argv):
    """The child's peak RSS in KiB, from GNU time's own small fork."""
    with tempfile.TemporaryDirectory() as tmp:
        usage = Path(tmp) / "usage"
        subprocess.run(["/usr/bin/time", "-f", "%M", "-o", str(usage), "--", *argv],
                       stdin=subprocess.DEVNULL, check=True)
        return int(usage.read_text().split()[-1])


big = bytearray(200 << 20)
big[::4096] = b"x" * len(big[::4096])  # this process now holds 200 MiB
print(peak_kib(["true"]))  # a few MiB, not 200
```

## A preflight checks only what the run will use, and a tool it cannot run is a FAIL line

**Applies:** general · **Seen on:** a benchmark driver on a test box, Python 3.14.9 · **Caught by:** the remote bench session reading its step log · **Recorded cases:** 2

A preflight that checks every tool the configuration names, whether or not this run
uses it, refuses runs that would have worked. If it also runs each tool to print its
version, one missing binary becomes an uncaught `FileNotFoundError`: a traceback in
place of the readable FAIL list the preflight exists to give. Derive the checks
from what this run will start, and guard each probe so a tool that cannot run is
reported, not raised. When a chain of runs each checks the same gate at its own start
(a load guard), read that gate once before the first run, with the gate's own measure:
otherwise the last run is refused after the first ones have used up the wait.

```python
# BAD
for tool in configured:                      # every tool the file names
    print(tool, subprocess.run([tool, "--version"], capture_output=True).stdout)
```

```python
import shutil
import subprocess


def version(tool):
    """The tool's version line, or why there is none (never an exception)."""
    if shutil.which(tool) is None:
        return "missing"
    try:
        r = subprocess.run([tool, "--version"], capture_output=True, text=True, timeout=10,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"? ({e.__class__.__name__})"
    return r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else "?"


def preflight(used, configured):
    """FAIL lines for the tools this run starts; versions listed for the rest."""
    fails = [f"FAIL: {t} missing" for t in used if shutil.which(t) is None]
    for t in configured:
        print(f"  {t:12} {version(t)}")
    return fails


print(preflight(used=["sh"], configured=["sh", "no-such-viewer-xyz"]))  # [] and "missing"
```

## Until the imports are done, Ctrl-C ends the process at once

**Applies:** python · **Seen on:** Python 3.14, pydantic 2 · **Caught by:** a loop that starts the program and sends SIGINT after a random delay between 0 and the end of its start, and fails when it does not exit · **Recorded cases:** 1

SIGINT becomes a `KeyboardInterrupt` in whatever code runs at that moment. While libraries load, that can be a C function
that tries something, ignores any exception and goes on; the interrupt is gone and the program runs as if nobody had asked.
Nothing is begun during the imports, so nothing needs cleaning up: install a handler that calls `os._exit(130)`, import, then
put `signal.default_int_handler` back. Whoever sends the signal also waits for the exit and sends it again.

```python
import os
import signal


def main() -> int:
    signal.signal(signal.SIGINT, lambda *_: os._exit(130))   # nothing is begun yet
    import json   # stands for the libraries that take long to load

    signal.signal(signal.SIGINT, signal.default_int_handler)
    print(json.dumps({"ready": True}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

## Two processes that replace one file each write their own temp file

**Applies:** python · **Caught by:** a test with two writer threads and a reader on the same file, asserting no exception and a whole file at the end · **Recorded cases:** 2

The temp-then-`os.replace` pattern makes a replace whole only against a crash. When two processes replace the same
file, a fixed temp name (`path.with_suffix(".tmp")`, `name + ".tmp"`) is shared between them. Both open it with
`O_TRUNC` and write through their own offsets, so the bytes mix. The first `os.replace` moves the mixed file into
place, and the second fails with `FileNotFoundError`. Give each writer its own temp file with `tempfile.mkstemp` in
the target's directory (the same filesystem, so the rename stays atomic), and remove it if the write fails. A file
only one process ever writes can keep a fixed name. Also write only when the content changed: a write that never
happens never races.

```python
# BAD: every writer shares the temp file
tmp = path.with_name(path.name + ".tmp")
```

```python
import os
import pathlib
import tempfile


def replace_file(path, text):
    """Whole-file replace that two processes can run at once: each gets its own temp file."""
    path = pathlib.Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        pathlib.Path(tmp).unlink(missing_ok=True)
        raise


target = pathlib.Path(tempfile.mkdtemp()) / "cache.json"
replace_file(target, "{}\n")
assert target.read_text() == "{}\n"
assert [p.name for p in target.parent.iterdir()] == ["cache.json"]
```

## A backup of private files is made private: `mkdir` and `tarfile` follow the umask, not the source's mode

**Applies:** python · **Caught by:** `ls -la` on the backup after the first real run; a test now asserts 0700 and 0600 · **Recorded cases:** 1

A backup copies data whose privacy lives in its file modes, and the new files do not inherit them. `Path.mkdir()`
makes 0777 minus the umask, so 0755 under the usual 022. `tarfile.open(path, "w")` creates the archive the same way,
0644, whatever modes its members carry. `shutil.copy2` does copy the source's mode bits, so a copy is only as private
as its source. Set `os.umask(0o077)` around the backup, or `chmod` each new directory to 0700 and each file to 0600,
and test the modes.

```python
# BAD: 0755 directory and 0644 archive under umask 022, whatever the members' modes
backup.mkdir(parents=True)
with tarfile.open(backup / "projects.tar", "w") as tf:
    tf.add(project_dir)
```

```python
import os
import pathlib
import tarfile
import tempfile


def private_backup(sources, dest_root):
    """Archive files into a backup only their owner can read."""
    previous = os.umask(0o077)
    try:
        dest = pathlib.Path(dest_root) / "backup"
        dest.mkdir(parents=True, mode=0o700)
        with tarfile.open(dest / "files.tar", "w") as tf:
            for source in sources:
                tf.add(source, arcname=pathlib.Path(source).name)
        return dest
    finally:
        os.umask(previous)


root = pathlib.Path(tempfile.mkdtemp())
secret = root / "transcript.jsonl"
secret.write_text("{}\n")
secret.chmod(0o600)
backup = private_backup([secret], root / "state")
assert backup.stat().st_mode & 0o777 == 0o700
assert (backup / "files.tar").stat().st_mode & 0o777 == 0o600
```

## Edit a file another program owns as text, proved by a parse-compare: `json.dumps` rewrites its floats and separators

**Applies:** python · **Caught by:** comparing the length of `json.dumps(json.loads(text))` with the original before the first write · **Recorded cases:** 1

Loading another program's JSON and dumping it back changes bytes the edit never meant to touch. Python writes the
shortest float repr (`0.00008580000000000001` becomes `8.580000000000001e-05`), its default separators add spaces to
a compact file, and `ensure_ascii` escapes what the other program wrote raw. The file still parses, but every diff
and every byte-level backup check now shows the whole file changed. Do the edit on the text instead, and prove it:
the parsed result of the edited text must equal the same edit done on the parsed data. A mismatch, such as a path the
other program wrote with `\/` escapes, then refuses instead of editing half of it.

```python
# BAD: the data survive, the bytes do not
data = json.loads(path.read_text())
data["projects"][new] = data["projects"].pop(old)
path.write_text(json.dumps(data, indent=2))
```

```python
import json
import re


def rename_path_in_json(text, old, new):
    """Rename a path everywhere in JSON text, leaving every other byte as it was."""
    pattern = re.compile(re.escape(old) + r"(?![A-Za-z0-9_.-])")

    def walk(value):
        if isinstance(value, str):
            return pattern.sub(lambda m: new, value)
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, dict):
            return {walk(k): walk(v) for k, v in value.items()}
        return value

    edited = pattern.sub(lambda m: new, text)
    if json.loads(edited) != walk(json.loads(text)):
        raise ValueError("the text edit differs from the parsed edit (an escaped form?)")
    return edited


source = '{"projects":{"/p/old":{"costUSD":0.00008580000000000001}}}'
assert json.dumps(json.loads(source)) != source
assert rename_path_in_json(source, "/p/old", "/p/new") == source.replace("/p/old", "/p/new")
try:
    rename_path_in_json(source.replace("/p/old", "\\/p\\/old"), "/p/old", "/p/new")
except ValueError:
    pass
else:
    raise AssertionError("an escaped path must refuse")
```

## A size walk stays on one filesystem even when it counts each inode once: overlayfs shows a mount's files with the inodes below it

**Applies:** general · **Caught by:** a check of the walk's total against `du -x` over the same tree · **Recorded cases:** 1

A walk that adds up disk use (`st_blocks * 512`) and counts hard links once by
`(st_dev, st_ino)` still has to skip every directory whose `st_dev` differs from the
top's. An inode set does not protect against a mount inside the tree. overlayfs on
one filesystem reports each file in its `merged/` view with the dev and inode of the
real file in the layer below, so the walk counts the bytes under whichever path it
reaches first. Walk `merged/` before the layers and it takes their bytes; the total
grows by what the mount adds, and the per-directory split is wrong too. Pass the top's
`st_dev` down and prune directories that leave it, as `du -x` does. Print a size that
rounds to zero with enough digits to show what it is (`0.01 GiB`, not `0.0`), before
anyone calls it zero.

```python
# BAD: an inode set, but the walk follows mounts
for root, dirs, files in os.walk(top):
    for name in dirs + files:
        st = os.lstat(os.path.join(root, name))
        if (st.st_dev, st.st_ino) not in seen:
            seen.add((st.st_dev, st.st_ino))
            total += st.st_blocks * 512
```

```python
import os
import tempfile


def tree_bytes(top: str) -> int:
    """Allocated bytes under top on top's filesystem; hard links once; mounts pruned."""
    dev = os.lstat(top).st_dev
    seen: set[int] = set()
    total = 0
    for root, dirs, files in os.walk(top):
        stay = []
        for name in dirs + files:
            st = os.lstat(os.path.join(root, name))
            if st.st_dev != dev:          # a mountpoint: neither counted nor entered
                continue
            if name in dirs:
                stay.append(name)
            if st.st_ino not in seen:
                seen.add(st.st_ino)
                total += st.st_blocks * 512
        dirs[:] = stay
    return total


with tempfile.TemporaryDirectory() as top:
    with open(os.path.join(top, "a"), "wb") as f:
        f.write(b"x" * 1_000_000)
        f.flush()
        os.fsync(f.fileno())
    os.link(os.path.join(top, "a"), os.path.join(top, "b"))
    size = tree_bytes(top)
    assert 1_000_000 <= size < 1_100_000, size   # the hard link is counted once
    print("ok", size)
```

## Make a scratch tree's directories writable before removing it, and never pass `ignore_errors=True`

**Applies:** python · **Seen on:** CPython 3.14, Go 1.27 · **Caught by:** a test that plants a read-only tree and checks the temp dir is empty after the run · **Recorded cases:** 1

A tool run inside a scratch dir can leave entries `shutil.rmtree` cannot unlink: Go makes its module cache
directories 0555, and a 0000 directory cannot even be listed. Make every real directory `u+rwx` top-down (never
following a symlink) and then call `rmtree` with no `ignore_errors`, so a removal that still fails raises.
`tempfile.TemporaryDirectory` already resets permissions on cleanup; a `mkdtemp` dir removed by hand does not.

```python
# BAD: a read-only directory inside survives, and nothing says so
shutil.rmtree(scratch, ignore_errors=True)
```

```python
import os
import shutil
import stat
import tempfile


def remove_tree(path):
    """Remove path, read-only entries included; a symlink's target is never changed; a failure raises."""
    if not os.path.lexists(path):
        return
    if os.path.islink(path) or not os.path.isdir(path):
        os.unlink(path)
        return

    def writable(d):
        mode = stat.S_IMODE(os.lstat(d).st_mode)
        if mode & stat.S_IRWXU != stat.S_IRWXU:
            os.chmod(d, mode | stat.S_IRWXU)

    writable(path)
    for root, dirs, _files in os.walk(path, followlinks=False):
        for name in dirs:
            child = os.path.join(root, name)
            if not os.path.islink(child):
                writable(child)          # before os.walk lists it
    shutil.rmtree(path)                  # no ignore_errors: what is left raises


scratch = tempfile.mkdtemp()
cache = os.path.join(scratch, "home", "go", "pkg", "mod", "x@v1")
os.makedirs(cache)
open(os.path.join(cache, "go.mod"), "w").close()
os.chmod(cache, 0o555)
os.chmod(os.path.dirname(cache), 0o555)
try:
    shutil.rmtree(scratch)
except PermissionError:
    print("plain rmtree fails on it")
remove_tree(scratch)
assert not os.path.lexists(scratch)
print("ok")
```

## Remove only the directory your program owns: never rmtree a directory the caller passed

**Applies:** general · **Seen on:** Python 3.14 shutil · **Caught by:** an audit, read from the code · **Recorded cases:** 1

A program given a scratch location (`--tmp-dir X`) makes one subdirectory of its own name
inside it, works only there, removes that subdirectory at start (so a killed run's leftovers
are never read again) and at the end, and leaves `X` and everything else in it alone; `X`
itself goes only when the run made it and left it empty. Siblings made beside `X`
(`X-sorted`, `X-spill`) and an `rmtree(X)` at cleanup delete the caller's own files the first
time `X` is a directory they use for anything else.

## A background job's `$!` is what `&` forked: a shell function backgrounds a subshell, and a non-interactive shell's `&` job ignores SIGINT

**Applies:** general · **Caught by:** a probe that hung on `wait "$pid"` after `kill -INT "$pid"` · **Recorded cases:** 2

In a script, `myfunc args &` forks a subshell to run the function, and `$!` is that
subshell's pid, not the pid of the program the function starts. A non-interactive shell also
starts every `&` job with SIGINT and SIGQUIT ignored. So `kill -INT "$!"` reaches a subshell
that ignores it, the program never sees it, and `wait "$!"` blocks for as long as the program
runs. Start the program itself in the background (`env VAR=x /usr/bin/prog args &`, or
`exec` inside the function), so `$!` is its pid; record that pid, signal it, and wait with a
bound (`timeout`, or a Python `Popen.wait(timeout=...)`). A Python server that installs its
own SIGINT handler (uvicorn does) still stops on SIGINT even when it was started ignoring it;
plain Python code does not, because Python installs no `KeyboardInterrupt` handler when it
starts with SIGINT ignored. `setsid` keeps the ignored SIGINT; `set -m` before the `&` starts
the job in its own process group with SIGINT at its default, as a terminal's job has it.
`grep SigIgn /proc/<pid>/status` shows it: bit 1 (value 2) set means SIGINT is ignored.

```bash
# wrong: $! is the subshell running the function
app() { PYTHONPATH="$site" /usr/bin/python "$root/usr/bin/app" "$@"; }
app serve --port "$port" > serve.log 2>&1 &
# right: $! is the server
PYTHONPATH="$site" /usr/bin/python "$root/usr/bin/app" serve --port "$port" > serve.log 2>&1 &
pid=$!
kill -INT "$pid"; timeout 15 tail --pid="$pid" -f /dev/null
```

## A stand-in for a systemd `.socket` unit passes the environment with `--setenv` and sets the socket's mode itself

**Applies:** general · **Seen on:** systemd 262.2 · **Caught by:** none; the child dies at its first import, and the socket's mode shows only in `stat` · **Recorded cases:** 1

`systemd-socket-activate -l PATH CMD` binds the socket and execs CMD with `LISTEN_FDS` and
`LISTEN_PID` set, as systemd does for a `.socket` unit, and like systemd it gives the child
no environment but what `-E`/`--setenv` names. A `PYTHONPATH` pointing at a source tree is
gone, and a Python service started from the tree dies with `ModuleNotFoundError`. It also
creates the socket 0644 whatever the umask, and has no option for the unit's `SocketMode=`.
A test or driver that stands in for the unit names every variable the child needs with
`--setenv`, waits for the socket's path, and sets the unit's mode with `chmod` before any
client connects. Write `--setenv=NAME` without the value: the tool takes it from its own
environment. With `NAME=value` it stands on the command line, which other accounts can read.

```python
import os
import subprocess
import tempfile
import time
from pathlib import Path


def start_activated(
    sock: Path, argv: list[str], keep: tuple[str, ...], mode: int = 0o600
) -> subprocess.Popen[bytes]:
    """argv behind a socket as its .socket unit starts it: the environment named in `keep`,
    the unit's SocketMode set here, because the tool makes the socket 0644."""
    setenv = [f"--setenv={name}" for name in keep if name in os.environ]  # never the value
    proc = subprocess.Popen(
        ["systemd-socket-activate", "--now", "-l", str(sock), *setenv, *argv],
        stdin=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 30
    while not sock.exists():
        if proc.poll() is not None or time.monotonic() > deadline:
            raise RuntimeError(f"no socket at {sock} (exit {proc.poll()})")
        time.sleep(0.05)
    sock.chmod(mode)
    return proc


with tempfile.TemporaryDirectory() as d:
    os.environ["DEMO_TOKEN"] = "s3cret"
    sock, seen = Path(d, "s.sock"), Path(d, "seen")
    proc = start_activated(sock, ["/bin/sh", "-c", 'printf %s "$DEMO_TOKEN" > "$0"', str(seen)], keep=("DEMO_TOKEN",))
    assert proc.wait(timeout=30) == 0 and seen.read_text() == "s3cret"
    assert not any("s3cret" in part for part in proc.args)
    assert sock.stat().st_mode & 0o777 == 0o600
```

## A program inside `python -c '...'` loses its single quotes: a program that holds one goes in a file

**Applies:** general · **Caught by:** none: the command runs clean; the damage shows when the edited code runs · **Recorded cases:** 1

The shell ends a single-quoted string at the next `'`, so every `'` inside a program given as
`python -c '...'` closes the string and the next one opens it again: the quote marks vanish and
the words between them stay. An edit script that writes `'key'` into a template writes `key`, and
nothing fails until the template renders. A program with a single quote in it is written to a file
(with the editor, not through the shell) and run as `python -I file.py`; outer double quotes are only
safe for a short program with no `$`, backtick or backslash.

```sh
# BAD: python sees print(repr(key)) and raises NameError
python -c 'print(repr('key'))'
```

```sh
python -c "print(repr('key'))"
```

## A sample's time is taken when its counter is read, not before the search for what to read

**Applies:** general · **Seen on:** Python 3.14 on Linux 7.3 (Arch), a process-tree CPU sampler (bench_kit, 2026-12-22) · **Caught by:** its own known-work test, failing only beside other projects' builds · **Recorded cases:** 1

A rate is a difference of counts over a difference of times, so each time must belong to its counts. A sampler that
takes the clock first and then looks for its processes in all of `/proc` reads the counts as late as that walk is long: 9 ms
on an idle machine, 27 to 40 ms on a loaded one. When both samples are equally late the error cancels. It shows
when the load changes between them. Find the processes first, then read only their counters, with the clock on
both sides of that short read; use the middle, and read again when the scheduler cut it in two.

```python
# BAD
at = time.monotonic()
ticks = {pid: cpu_ticks(pid) for pid in tree_pids(root)}   # the walk of /proc is inside, after the clock
```

```python
import os
import time


def cpu_ticks(pid):
    with open(f"/proc/{pid}/stat") as f:
        rest = f.read().rpartition(")")[2].split()
    return int(rest[11]) + int(rest[12])


def timed(read, good_s=0.001, tries=5):
    """(the middle of the read, what it gave); a read the scheduler cut in two is done again, the shortest stands."""
    best = None
    for _ in range(tries):
        a = time.monotonic()
        got = read()
        b = time.monotonic()
        if best is None or b - a < best[0]:
            best = (b - a, (a + b) / 2, got)
        if best[0] <= good_s:
            break
    return best[1], best[2]


pids = [os.getpid()]                                     # the slow search comes first, outside the clock
at, ticks = timed(lambda: {pid: cpu_ticks(pid) for pid in pids})
assert at <= time.monotonic() and ticks[os.getpid()] >= 0
```

## CPU used between two samples of a process tree: a child that ended brings its whole life into its parent's `cutime`

**Applies:** general · **Seen on:** Python 3.14.10 on Linux 7.3 (Arch), a process-tree CPU sampler (bench_kit, 2026-12-17) · **Caught by:** the sampler against children that log their own `getrusage` · **Recorded cases:** 1

`/proc/<pid>/stat` gives a process's own time (`utime`, `stime`) and the time of the children it has waited for
(`cutime`, `cstime`). When a child is reaped, everything it used since it started is added to the parent's
`cutime`, not only what it used since your last look. So the difference of two samples, summed over the tree,
counts the dead child's earlier time a second time. Take off what each process that is gone had used at the first
sample, at the nearest ancestor that is still there, and never let that go below zero (a child handed to another
parent adds nothing here).

```python
# BAD
used = sum(ticks - a.get(pid, 0) for pid, ticks in b.items())   # ticks = own + reaped; a dead child is only in `a`
```

```python
def used(a, b):
    """Ticks used between two samples {pid: (parent, own, reaped)} of one tree."""
    own = sum(st[1] - (a[pid][1] if pid in a else 0) for pid, st in b.items())
    before = dict.fromkeys(b, 0)            # what each process's dead descendants had used by the first sample
    for pid, (up, mine, reaped) in a.items():
        if pid in b:
            continue
        while up in a and up not in b:
            up = a[up][0]
        if up in b:
            before[up] += mine + reaped
    ended = sum(max(0, st[2] - (a[pid][2] if pid in a else 0) - before[pid]) for pid, st in b.items())
    return own + ended


# 1 waits for 2; 2 had burnt 100 ticks before the first sample, 5 more after it, then ended
assert used({1: (0, 10, 0), 2: (1, 100, 0)}, {1: (0, 12, 105)}) == 2 + 5
```

## Closing a child's pipe or pty after its exit: let the reader thread finish first, or the last output is lost

**Applies:** general · **Seen on:** Python 3.14.10, Linux 6.18 (Arch `linux-lts`), a pty probe with a reader thread (bench_kit, 2026-12-17) · **Caught by:** a test of something else, run on a slower machine · **Recorded cases:** 1

That a child has exited says nothing about whether your reader thread has read what it wrote. The bytes wait in the
kernel's buffer. A `close()` that clears the thread's "keep going" flag, or closes the descriptor, right after the
exit throws them away, and the result looks like a program that printed less. After the exit, tell the reader to stop
only once nothing more is readable, join it with a limit (a grandchild may keep the other end open), and close the
descriptor last.

```python
# BAD
proc.wait()
self.alive = False        # the reader loops `while self.alive:` and has not read the last chunk yet
os.close(self.fd)
```

```python
import os
import select
import subprocess
import threading
import time


class Reader:
    def __init__(self, argv):
        self.fd, w = os.pipe()
        self.proc = subprocess.Popen(argv, stdout=w)
        os.close(w)
        self.alive, self.got = True, b""
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _read(self):
        while True:
            if not select.select([self.fd], [], [], 0.2 if self.alive else 0)[0]:
                if self.alive:
                    continue
                return                      # told to stop, and nothing more is there
            data = os.read(self.fd, 65536)  # a pty raises OSError (EIO) here at its end
            if not data:
                return
            time.sleep(0.1)                 # a slow reader, as on a busy machine
            self.got += data

    def close(self):
        self.proc.wait()
        self.alive = False
        self.thread.join(5)                 # bounded: a grandchild may hold the pipe open
        os.close(self.fd)


r = Reader(["sh", "-c", "echo first; sleep 0.05; echo last"])
r.close()
assert r.got == b"first\nlast\n"
```

## A reader of a pty that also writes to it never waits in the write

**Applies:** general · **Seen on:** Python 3.14, Linux 7.3 (Arch), a pty probe with a reader thread (bench_kit, 2026-12-23) · **Caught by:** a child that asks 20,000 times and reads no answer · **Recorded cases:** 1

A terminal's input has room for a few KB (14 to 21 KB measured on Linux). A program that sends questions (`CSI 6n`, where
is the cursor) and does not read the answers fills it, and then `os.write` on the master waits. If that write stands in
the thread that reads, nobody reads the program's output any more: the program stops as well, and both wait for good.
The same goes for keys sent from another thread while it holds a lock the reader needs. Set the master non-blocking,
keep what did not fit in one queue in the order it was sent, hand it over when `select` says there is room, and give
the queue a limit whose end is an error with words.

```python
# BAD
def reader(fd):
    while chunk := os.read(fd, 65536):
        for question in questions(chunk):      # a program asks where the cursor is, or what the terminal can do
            os.write(fd, answer(question))     # the program does not read: this waits, and nobody reads `fd` any more
        show(chunk)
```

```python
import os
import pty
import select
import subprocess
import sys

ASK, ANSWER, MOST = b"\x1b[6n", b"\x1b[1;1R", 1 << 16
CHILD = 'import os, signal, tty; tty.setraw(0); [os.write(1, b"\\x1b[6n") for _ in range(10000)]; os.write(1, b"done"); signal.pause()'

master, slave = pty.openpty()
child = subprocess.Popen([sys.executable, "-I", "-c", CHILD], stdin=slave, stdout=slave)   # asks 10,000 times, reads nothing
os.close(slave)
os.set_blocking(master, False)                 # a full terminal raises BlockingIOError, the reader goes on
unsent, tail = bytearray(), b""
while not tail.endswith(b"done"):
    readable, writable, _ = select.select([master], [master] if unsent else [], [], 10)
    if not readable and not writable:
        raise TimeoutError("nothing to read for 10 s")
    if readable:
        text = tail + os.read(master, 65536)
        unsent += ANSWER * text.count(ASK)
        tail = text[-3:] if not text.endswith(b"done") else text[-4:]   # 3 bytes: a question cut in two, never a whole one
        if len(unsent) > MOST:
            raise RuntimeError(f"the program does not read its input: {len(unsent)} bytes wait")
    if writable:
        try:
            del unsent[:os.write(master, unsent[:4096])]
        except BlockingIOError:
            pass
child.kill()                                   # it would stay, as a real program does
child.wait(10)
os.close(master)
print("its last text was seen;", len(unsent), "bytes of answers it never read")
```

## Closing a socket another thread reads: `shutdown()` first, then join the reader, then `close()`

**Applies:** general · **Seen on:** Python 3.14, Linux 7.3 · **Recorded cases:** 1

`socket.close()` on Linux does not wake a thread blocked in `recv()` on that socket: the kernel keeps
the socket alive for the call in progress, and the reader goes on waiting. When data arrives later,
`recv()` returns it, and anything the reader then writes (a PONG to a PING, an acknowledgement) goes to
a socket object that is closed: `OSError: [Errno 9] Bad file descriptor` in a thread nobody joins. A
short test never sees it, because nothing arrives within the test's lifetime. Stop the reader before
closing: set a flag, `shutdown(socket.SHUT_RDWR)` (which makes the blocked `recv()` return `b""` at
once), join the thread with a bound, then `close()`; a write that races the flag is dropped, not raised.
Same shape as the pipe case above: the reader finishes before the handle goes.

```python
# BAD: the reader thread stays blocked in recv() and answers later on a closed socket
user.sock.close()
```

```python
import socket
import threading

errors = []
threading.excepthook = lambda args: errors.append(args.exc_type.__name__)


class Client:
    def __init__(self, sock):
        self.sock, self.closed = sock, threading.Event()
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        while not self.closed.is_set():
            data = self.sock.recv(4096)
            if not data or self.closed.is_set():
                return
            if data.startswith(b"PING"):
                try:
                    self.sock.sendall(b"PONG\r\n")
                except OSError:
                    if not self.closed.is_set():
                        raise

    def close(self):
        self.closed.set()
        try:
            self.sock.shutdown(socket.SHUT_RDWR)  # wakes the blocked recv() with b""
        except OSError:
            pass
        self.reader.join(5)
        self.sock.close()


ours, server = socket.socketpair()
client = Client(ours)
client.close()
try:
    server.sendall(b"PING :later\r\n")  # what the idle server does minutes after
except OSError:
    pass  # the shut-down end may refuse it
assert not client.reader.is_alive()
assert errors == [], errors
print("ok")
```

## Who holds a file open, from `/proc/<pid>/fd`: resolve the path first, and read each link on its own

**Applies:** general · **Seen on:** Python 3.14.10, Linux 7.3 (Arch), a scratch check before reading a SQLite file another program may write · **Caught by:** a second check from the shell with `readlink -f` · **Recorded cases:** 1

The links under `/proc/<pid>/fd` name the file by its resolved path: every symlink on the way is followed. A check
that compares them with the path as the user typed it never matches when a folder on that path is a symlink, and it
reports "nobody holds it" while a program has it open. Resolve with `os.path.realpath` before comparing. A second
trap sits in the same loop: a descriptor can close between listing `fd/` and reading its link (listing your own
`fd/` opens one that is gone by then), so one `try` around the whole list skips that process entirely. Read each
link under its own `try`.

```python
# BAD
held = any(os.readlink(fd) == str(typed_path) for fd in pathlib.Path(f"/proc/{pid}/fd").iterdir())
```

```python
import os
import pathlib
import tempfile


def holders(path):
    """Pids that have `path` open. /proc/<pid>/fd links name resolved paths, so resolve first."""
    real = os.path.realpath(path)
    pids = []
    for proc in pathlib.Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            fds = list((proc / "fd").iterdir())
        except OSError:  # gone, or not ours to read
            continue
        for fd in fds:
            try:
                if os.readlink(fd) == real:  # one link at a time: a descriptor can close while we look
                    pids.append(int(proc.name))
                    break
            except OSError:
                continue
    return pids


with tempfile.TemporaryDirectory() as d:
    pathlib.Path(d, "real").mkdir()
    pathlib.Path(d, "real", "data.db").write_bytes(b"")
    pathlib.Path(d, "via").symlink_to(pathlib.Path(d, "real"))  # the folder reached through a symlink
    typed = pathlib.Path(d, "via", "data.db")
    with open(typed, "rb"):
        assert os.getpid() in holders(typed)
        links = []
        for fd in pathlib.Path("/proc/self/fd").iterdir():
            try:
                links.append(os.readlink(fd))
            except OSError:
                continue
        assert str(typed) not in links  # the unresolved compare sees nobody
print("ok")
```

## A build that writes a set of files also removes what left the set

**Applies:** general · **Caught by:** a test that puts a foreign file into the output first · **Recorded cases:** 1

An output folder that is only written to keeps every file it ever held. When the set comes from a source that
changes (the pictures a page shows, one file per record), each build also deletes the files that are no longer in
it. It deletes only in a folder it made itself (or found empty): it puts a marker file there before anything else, and
refuses with an error a folder that is not empty and has no marker. Without that, one call with a wrong path deletes a
person's files (the same rule as
[Remove only the directory your program owns](#remove-only-the-directory-your-program-owns-never-rmtree-a-directory-the-caller-passed)).
An output from before the marker is refused too: a person looks at it and adds the marker, never the build. A clean
build in a fresh directory never shows the leftovers, so test on an output that already holds one. The names come from
the source as well: `../x` or `/x` is written outside the folder, so refuse a name that is not one plain part.

```python
import pathlib
import tempfile

MARKER = ".made-by-publish"  # your build's own name: another tool's marker does not count


def publish(out, files):
    """Make `out`, a folder only this build writes to, hold exactly `files` (plain name -> bytes)."""
    for name in files:  # all of them before the first write
        if name in ("", ".", "..", MARKER) or "/" in name or "\\" in name:
            raise ValueError(f"not a plain file name: {name!r}")
    out.mkdir(parents=True, exist_ok=True)
    if not (out / MARKER).exists():
        if any(out.iterdir()):
            raise FileExistsError(f"{out} is not empty and has no {MARKER}: not made by this build")
        (out / MARKER).touch()
    for name, data in files.items():
        (out / name).write_bytes(data)
    for old in out.iterdir():  # after the writes: a file that stays is never missing
        if old.name not in files and old.name != MARKER:
            old.unlink()


with tempfile.TemporaryDirectory() as d:
    out = pathlib.Path(d, "assets")
    publish(out, {"a.png": b"1", "secret.png": b"2"})
    publish(out, {"a.png": b"1"})
    assert sorted(p.name for p in out.iterdir()) == [MARKER, "a.png"]

    photos = pathlib.Path(d, "photos")  # a person's folder, passed by mistake
    photos.mkdir()
    (photos / "mine.jpg").write_bytes(b"3")
    try:
        publish(photos, {"a.png": b"1"})
    except FileExistsError:
        pass
    else:
        raise AssertionError("published into a folder it did not make")
    assert [p.name for p in photos.iterdir()] == ["mine.jpg"]

    for name in ("../escaped", str(pathlib.Path(d, "escaped")), ".."):
        try:
            publish(out, {"b.png": b"4", name: b"5"})
        except ValueError:
            continue
        raise AssertionError(f"took {name!r}, wrote {sorted(p.name for p in pathlib.Path(d).iterdir())}")
    assert sorted(p.name for p in out.iterdir()) == [MARKER, "a.png"]  # nothing written, nothing removed
print("ok")
```

## To stop a blocking httpx request from another thread, shut its socket down: the `trace` extension hands it over

**Applies:** python · **Caught by:** a real local server that never answers, and a stop asked while the request runs · **Recorded cases:** 1

A "stop" that your code looks at between two requests does nothing for the one that is running. With an LLM behind
the request that is a minute or more of work nobody wants, on a graphics card somebody else asked for. `timeout=` does
not help: it is the same for every request and ends none early. `client.close()` from another thread does not end a
read that is under way either, and on Linux neither does closing the file descriptor for certain.
`socket.shutdown(SHUT_RDWR)` does: it ends the connection itself, so the blocked read returns at once, and httpx
raises `RemoteProtocolError` or `ReadError`.

httpx gives no handle on a request in flight, but a function in `extensions={"trace": ...}` is called at each step,
and the step `connection.connect_tcp.complete` (`connect_unix_socket` for a unix socket) carries the new connection.
A reused connection has no such step: keep none alive on that client. Remember that it was you who cut the line, or
your own stop is logged as a network failure. The other end must act on the hang-up as well: a proxy or a gate in
between has to watch its caller and cancel its own request.

Over TLS the socket is replaced at `connection.start_tls.complete`; take the later one. Not run here.

```python
import http.server
import socket
import threading
import time

import httpx


class Line:
    """The connection of one request, which another thread may cut."""

    def __init__(self):
        self._lock = threading.Lock()
        self._socket = None
        self.was_cut = False

    def trace(self, event, info):
        if event.startswith("connection.connect_") and event.endswith(".complete"):
            with self._lock:
                self._socket = info["return_value"].get_extra_info("socket")
                if self.was_cut:  # stopped before it was connected
                    self._shut()

    def cut(self):
        with self._lock:
            self.was_cut = True
            self._shut()

    def _shut(self):
        if self._socket is not None:
            try:
                self._socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass  # the answer came first


asked, release = threading.Event(), threading.Event()


class NeverAnswers(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        asked.set()
        release.wait(30)

    def log_message(self, *args):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), NeverAnswers)
threading.Thread(target=server.serve_forever, daemon=True).start()
line = Line()


def stop_when_it_runs():
    asked.wait(30)
    line.cut()


threading.Thread(target=stop_when_it_runs, daemon=True).start()
began = time.monotonic()
with httpx.Client(timeout=20, limits=httpx.Limits(max_keepalive_connections=0)) as client:
    try:
        client.get(f"http://127.0.0.1:{server.server_port}/", extensions={"trace": line.trace})
    except httpx.TransportError:
        assert line.was_cut
    else:
        raise AssertionError("the request was answered")
assert time.monotonic() - began < 10
release.set()
server.shutdown()
print("ok")
```

## A Limnoria command that waits freezes the whole bot, `threaded = True` or not: the plugin's lock covers its messages too

**Applies:** python · **Caught by:** a test that feeds the bot a line while a command of the plugin still runs · **Recorded cases:** 1

Limnoria builds every plugin class with a metaclass that wraps the methods named in `__synchronized__` in one lock per
plugin object: `callCommand`, `invalidCommand` and `__call__`. The last one is how the main loop hands the plugin
each message. `threaded = True` moves a command to its own thread, but the thread holds that lock until the command
returns. The next message of any kind, a server's `PONG` included, makes the main loop wait for it: no plugin gets a
line, nobody is answered, and a "stop" command of the same plugin waits for the very thing it should stop.

A command that returns in milliseconds never shows it. One that waits for the network, a model or a child process
does. Two ways out:
- hand the wait to a thread of your own and return at once; you then log and report its errors yourself;
- when all state your threads share has its own locks, put an object that locks nothing in the lock's place before
  Limnoria's `__init__`, which makes the lock only when none is there. A subclass cannot take a name off
  `__synchronized__`, and an overridden `callCommand` is wrapped again.

Handlers such as `doPrivmsg` still run on the main thread only. State they share with a command needs a lock of yours
once this one is gone.

```python
import threading

from supybot.utils.python import MetaSynchronized, Synchronized


class NoLock:
    def acquire(self):
        pass

    def release(self):
        pass


class Stock(Synchronized):
    __synchronized__ = ("callCommand", "__call__")

    def __init__(self):
        self.runs, self.finish = threading.Event(), threading.Event()

    def callCommand(self):  # a command that waits, on its own thread
        self.runs.set()
        self.finish.wait(30)

    def __call__(self):  # a message, on the main loop
        self.heard.set()


class Free(Stock):
    def __init__(self):
        setattr(self, MetaSynchronized.LOCK, NoLock())
        super().__init__()


def hears_while_a_command_runs(plugin):
    plugin.heard = threading.Event()
    command = threading.Thread(target=plugin.callCommand)
    command.start()
    plugin.runs.wait(30)
    loop = threading.Thread(target=plugin)
    loop.start()
    heard = plugin.heard.wait(0.5)
    plugin.finish.set()
    command.join()
    loop.join()
    return heard


assert not hears_while_a_command_runs(Stock())
assert hears_while_a_command_runs(Free())
print("ok")
```
