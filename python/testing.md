# Python: testing

## Assert an instance: a function that returns the class passes a test that compares with the class

**Applies:** python · **Seen on:** mypy 2.3.1 reports it, ruff 0.17.0 does not · **Caught by:** a type checker on the annotated return (`mypy`: "Incompatible return value type (got "type[Config]", expected "Config")"); a test that asserts `isinstance` · **Recorded cases:** 1

Leaving off the `()` returns the class itself. When every field has a default,
the class reads like an instance, because a dataclass's defaults are class
attributes: `Config.page_size` is 50 either way. Only `==` against an instance
and `isinstance` tell them apart. A test that compares with the bare class
passes. Assert `isinstance(result, Config)`, or compare with `Config()`, never
with `Config`.

```python
# BAD
def test_malformed_toml_is_defaults():
    assert parse("not = = toml") == RepoConfig
```

```python
import dataclasses


@dataclasses.dataclass(frozen=True)
class Config:
    page_size: int = 50


def parse_bad(text):
    return Config                       # the missing ()


def parse(text):
    return Config()


bad = parse_bad("not = = toml")
assert bad.page_size == 50              # reads like an instance
assert bad == Config                    # the test that passed
assert bad != Config() and not isinstance(bad, Config)
good = parse("not = = toml")
assert isinstance(good, Config) and good == Config()
```

## Read a check's exit status and its whole output; a pipe into `tail` or `head` hides both

**Applies:** general · **Caught by:** `set -o pipefail` in the shell that runs checks; a commit hook that runs the check itself · **Recorded cases:** 1

The exit status of `check | tail -1` is `tail`'s, and `tail` succeeds, so a
failing check reads as a pass. The slice also hides how much failed: three
lines of 285. Run the check on its own, or with `pipefail` on. Keep its exit
status, keep the whole output in a file, and count or grep it before reporting
a number.

```sh
check() { printf 'warning: page %s\n' 1 2 3 4 5 6; return 2; }   # stands in for make check

check | tail -1
echo "piped, pipefail off: $?"                    # 0: the status is tail's

(set -o pipefail; check | tail -1 >/dev/null; echo "piped, pipefail on: $?")   # 2

log=$(mktemp)
check > "$log" 2>&1
code=$?                                           # not "status": read-only in zsh
echo "exit $code, $(grep -c warning "$log") warnings"   # exit 2, 6 warnings
rm -f "$log"
```

## Watch a check fail before trusting it: restore the broken form, or feed the guard what it exists to catch

**Applies:** general · **Caught by:** a mutation step in review: put the old code back and name the test that goes red · **Recorded cases:** 11

A test that passes against the broken code proves nothing, and a guard that
has only passing tests looks exactly like no guard. For a fix, put the broken
form back and watch the new test fail. For a guard, write the test that makes
it fire, with inputs the guard exists to refuse. Check also that the test's own
numbers reach the case. A test can miss the branch it was written for and pass
against every broken form. Before mutating the code a test isolates itself
with (a path resolver, an env lookup, a fixture), isolate one layer below it
too: with the resolver broken, the suite runs with no isolation at all and
writes wherever the real code would. Give each mutation run an empty
bytecode cache of its own (`PYTHONPYCACHEPREFIX`): two same-size edits in one second reuse the
first one's `.pyc`, the file put back included, so the next ordinary run can execute the mutant;
`-B` stops only the writing, not the reading. A mutant that survives a whole
end-to-end run may only be rare there: give the piece a small test with a scripted input
that reaches the case every time. Run the tests on the unchanged copy first, and stop when one
fails: on a suite that is red anyway, every mutant looks caught.

```python
# BAD
assert replay_ok({"tuning_hash": tuning_hash(None)}, None)   # agrees with itself; cannot fail
```

```python
CEILING, RISE = 55.0, 5.0


def veto(before, after):
    """A lurch fails at any level; over the ceiling fails only when it got worse."""
    return after > before + RISE or (after > CEILING and after > before)


def veto_max_form(before, after):            # shipped first
    return after > max(CEILING, before + RISE)


def veto_chain_form(before, after):          # shipped second
    return after > CEILING or after > before + RISE


def test_lurch(v):
    return v(33.7, 44.4)                      # must veto


def test_improvement(v):
    return not v(70.0, 62.0)                  # must pass: still over the ceiling, but better


def test_improvement_weak(v):
    return not v(70.0, 50.0)                  # drops under the ceiling: misses the branch


assert test_lurch(veto) and test_improvement(veto)
assert not test_lurch(veto_max_form)          # each broken form, restored, fails a named test
assert not test_improvement(veto_chain_form)
assert test_improvement_weak(veto_chain_form) and test_improvement_weak(veto_max_form)   # green on broken code
```

```python
import gc
import warnings


def leak():
    open("/dev/null")                        # dropped unclosed: its finalizer warns


with warnings.catch_warnings():
    warnings.simplefilter("error", ResourceWarning)
    leak()                                   # printed as "Exception ignored ...", never raised
    gc.collect()

with warnings.catch_warnings(record=True) as seen:
    warnings.simplefilter("always", ResourceWarning)
    leak()
    gc.collect()
assert any(issubclass(w.category, ResourceWarning) for w in seen)   # recorded: a test can see it
```

```python
import importlib
import os
import sys
import tempfile
from pathlib import Path

d = Path(tempfile.mkdtemp())
sys.path.insert(0, str(d))
src = d / "mut.py"
src.write_text("FORM = 1\n")
st = src.stat()
sys.dont_write_bytecode = False
import mut                                         # compiles, writes __pycache__/mut.*.pyc
assert mut.FORM == 1

src.write_text("FORM = 2\n")                       # the next mutation: same size ...
os.utime(src, ns=(st.st_atime_ns, st.st_mtime_ns)) # ... and the same second
sys.dont_write_bytecode = True                     # what -B sets: stops writing, not reading
importlib.reload(mut)
assert mut.FORM == 1                               # the stale bytecode ran

sys.pycache_prefix = str(d / "fresh-cache")        # PYTHONPYCACHEPREFIX: a cache with no entry
importlib.reload(mut)
assert mut.FORM == 2                               # recompiled from the source
```

## A read-back right after a write reads the page cache: evict each file before hashing it, and compare the run time with the device's speed

**Applies:** general · **Caught by:** none; the run time, set against the device's measured read speed · **Recorded cases:** 1

A verify that re-reads what was just written or read gets the bytes from RAM,
not from the disk, card or network share it exists to check: Linux keeps them
in the page cache, and such a verify cannot fail on a device that lost them.
Before hashing each file, drop its pages with `os.posix_fadvise(fd, 0, 0,
os.POSIX_FADV_DONTNEED)` (no root; that file only, not the whole cache). Then set
the run time against bytes / the device's measured read speed: a verify faster
than the device did not read the device. DONTNEED drops clean pages only, so
sync or fsync the writes first.

```python
# BAD
with open(path, "rb") as f:          # minutes after the write: served from RAM
    digest = hashlib.file_digest(f, "sha256").hexdigest()
```

```python
import hashlib
import os
import tempfile


def device_sha256(path: str) -> str:
    """Hash what the device holds: drop the file's cached pages first."""
    with open(path, "rb") as f:
        os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        return hashlib.file_digest(f, "sha256").hexdigest()


def check_speed(nbytes: int, seconds: float, device_bytes_per_s: float) -> None:
    """A verify faster than the device can read did not read the device."""
    floor = nbytes / device_bytes_per_s
    if seconds < 0.8 * floor:
        raise RuntimeError(f"{seconds:.1f} s for a read that needs {floor:.1f} s: it read RAM")


with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "card_file")
    data = os.urandom(1 << 20)
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())                     # DONTNEED drops clean pages only
    assert device_sha256(path) == hashlib.sha256(data).hexdigest()

try:
    check_speed(8_979_018_360, 32.13, 92e6)      # the card's 9 GB in the first verify
except RuntimeError as err:
    print("refused:", err)
else:
    raise AssertionError("a 32 s read of 9 GB at 92 MB/s must be refused")
check_speed(8_979_018_360, 143.80, 92e6)         # the fixed verify passes
```

## Match the family a service emits, not the one value a sample showed

**Applies:** general · **Caught by:** a later, larger sample of the same service's output · **Recorded cases:** 1

A marker value that an outside service writes (a placeholder version, a
status string, an error code) is learned from the sample at hand. If the
sample showed one form, the code compares against that literal, and the
test fixture copies the same literal, so both pass. The service may write a
family of forms; the ones the sample did not hold pass the check silently.
Before writing the literal, look for the service's own description of the
marker, or for more than one sample. Match the family with `re.fullmatch`
(not `match`, which accepts a longer string), and give the test one fixture
per form seen.

```python
# BAD: the one form the first sample showed
def removed(versions):
    return list(versions) == ["0.0.1-security"]
```

```python
import re

PLACEHOLDER = re.compile(r"0\.0\.1-security(\.\d+)?")


def removed(versions):
    """npm's malware takedown leaves one placeholder version, with or without a numeric suffix."""
    return all(PLACEHOLDER.fullmatch(v) for v in versions)


assert removed({"0.0.1-security": {}})
assert removed({"0.0.1-security.2": {}})
assert removed({})                                    # zero versions: removed too
assert not removed({"1.0.0": {}, "0.0.1-security.1": {}})
assert not PLACEHOLDER.fullmatch("0.0.1-security-evil")
```

## Test a word match with a phrase the day the input can hold one: `term in title.split()` is never true for two words

**Applies:** general · **Recorded cases:** 2

A check written when every input was one word often asks whether the input
is one of the text's words. When the input grows to a phrase, that test can
never pass, and it fails quietly: the check runs, finds nothing and reports
"free". The day a phrase becomes possible, match the input's own words as a
contiguous run of the text's words, split both sides with the same rule, and
give the test a phrase that must match, a lone word that must match, and the
same words out of order that must not. A space-padded substring (`' -b 128 '
in line`) is the same word test done by hand, and it misses the run at either
end of the text: give the test the run first and last in the line too.

```python
# BAD: a two-word term is never one word of the title
def holds(title: str, term: str) -> bool:
    return term.lower() in WORD.findall(title.lower())
```

```python
import re

WORD = re.compile(r"[a-z0-9]+")


def holds_run(title: str, term: str) -> bool:
    """True iff the term's words appear in the title next to each other, in order."""
    words, title_words = WORD.findall(term.lower()), WORD.findall(title.lower())
    n = len(words)
    return n > 0 and any(title_words[i : i + n] == words for i in range(len(title_words) - n + 1))


TITLE = "Starfinder Society Scenario #2-17: Cost of Living"
assert holds_run(TITLE, "Cost of Living")     # the phrase
assert holds_run(TITLE, "living")             # one word still works
assert not holds_run(TITLE, "cost living")    # words present, but not as a run
assert not holds_run(TITLE, "")               # an empty slice equals an empty list everywhere
```

## Make a report refuse to be written when its counts do not add up

**Applies:** general · **Caught by:** the identity itself, checked before every report is written (it costs microseconds) · **Recorded cases:** 1

A rate is only as honest as its denominator. When the outcomes of a run are
counted in several counters, they must sum to the number of things counted:
replies, decisions, rows. Counting events into a counter and then dividing by
replies publishes a number that looks plausible and is wrong. State that sum as
an identity and check it before writing the report, with every legitimate
outcome in it, errors included. Otherwise the check itself aborts a finished
run on its first timeout.

```python
# BAD
stats.fenced += 1                # an event, counted before the parse is tried
rate = (stats.fenced + stats.salvaged) / stats.replies
```

```python
from collections import Counter

OUTCOMES = ("clean", "rescued", "retried", "errored")      # errors are an outcome too


def report(outcomes, decisions):
    counts = Counter(outcomes)
    unknown = set(counts) - set(OUTCOMES)
    if unknown or sum(counts.values()) != decisions:
        raise ValueError(f"counts do not close: {dict(counts)} for {decisions} decisions")
    return {name: counts[name] / decisions for name in OUTCOMES}


assert report(["clean", "rescued", "errored", "clean"], 4)["clean"] == 0.5
try:
    report(["clean", "rescued", "rescued"], 2)                # an event counted twice
except ValueError:
    pass
else:
    raise AssertionError("a report whose counts do not close was written")
```

## When the state gains a layer, every sum over the old range drops it: give the grid one range of all its cells

**Applies:** general · **Caught by:** a fixture with one item in each layer, asserted in every aggregate · **Recorded cases:** 1

A model that grows a new part of its state (a second layer of cells, a new
account kind, a new region) keeps every reporter written before it: a `sum`
over `range(n)` still runs, still prints a plausible number, and silently
leaves the new part out. Nothing fails, because the new part is small at
first and the tests' fixtures predate it. Give the state one iterator of all
its cells and make every aggregate use it, so a new layer joins every sum by
construction; and give each aggregate a fixture with one item in every layer.

```python
# BAD
jobs = sum(jobs_of(i) for i in range(n))      # written when the grid had one layer
```

```python
class Grid:
    def __init__(self, n, layers):
        self.n, self.layers = n, layers

    def cells(self):
        """Every cell of every layer: a new layer joins every sum that uses this."""
        return range(self.n * self.layers)


def total_jobs(grid, jobs_of):
    return sum(jobs_of(i) for i in grid.cells())


g = Grid(4, 2)
jobs = {1: 10, 5: 7}                           # one firm on the surface, one below
assert total_jobs(g, lambda i: jobs.get(i, 0)) == 17
```

## Patch every side path a request flag turns on, and assert the patch ran

**Applies:** python · **Seen on:** pytest 9.0.2, `unittest.mock` on Python 3.14 · **Caught by:** values in the response that the canned data never held; an `await_count` assert on the stand-in · **Recorded cases:** 1

A test that patches the one connector it means to fake still runs everything
else the request does. A flag in the request body can switch on a second path,
an enrichment step that searches other sources, and that path is not patched:
the test reaches the live service, and the response mixes canned data with real
data. Patch each path the flag turns on, and assert the stand-in ran, so the
test also fails when the flag stops doing anything.

```python
# BAD: the flag turns on a second path nobody patched; it reaches the live service
with patch("app.fetch.get_connector", return_value=connector):
    client.post("/ingest", json={"id": "78", "auto_fetch": True})
```

```python
import asyncio
from unittest.mock import AsyncMock


async def ingest(fetch, enrich, auto_fetch: bool) -> dict:
    work = await fetch()
    if auto_fetch:
        await enrich(work)  # in production: a title search across live sources
    return work


async def test_ingest_with_auto_fetch() -> None:
    fetch = AsyncMock(return_value={"title": "Blade Runner", "year": 1982})
    enrich = AsyncMock()
    work = await ingest(fetch, enrich, auto_fetch=True)
    assert work["year"] == 1982
    assert enrich.await_count == 1  # the side path ran, against the stand-in


asyncio.run(test_ingest_with_auto_fetch())
```

## Count the tests after adding some: a method that lands outside its class is never collected, and the suite stays green

**Applies:** python · **Caught by:** the `Ran N tests` line, compared with the count before the edit plus the tests added · **Recorded cases:** 1

A test file can hold `if __name__ == "__main__": unittest.main()` in the middle,
with more classes after it. An edit that inserts new methods just above the next
class puts them inside the guard's body, indented like methods. Under the test
runner that body never runs, so the methods never exist: no error, no warning, and
the suite stays green. After adding tests, check that the count grew by exactly
the number added; anchor an insertion on the class it belongs to, never on the
one after it.

```python
import types
import unittest

SOURCE = '''
import unittest

class Safety(unittest.TestCase):
    def test_old(self):
        pass

if __name__ == "__main__":
    unittest.main()

    def test_new(self):     # appended by an edit anchored on the next class
        pass

class Wrapper(unittest.TestCase):
    def test_other(self):
        pass
'''

module = types.ModuleType("test_demo")
exec(SOURCE, module.__dict__)
count = unittest.defaultTestLoader.loadTestsFromModule(module).countTestCases()
assert count == 2, count                          # test_new does not exist: the guard's body runs only as a script
assert not hasattr(module.Safety, "test_new")
print("collected", count, "of the 3 written")
```

## A best-of search returns a candidate when every candidate scores zero: refuse a plan that gains nothing

**Applies:** general · **Caught by:** a test whose every candidate scores zero, asserting no plan · **Recorded cases:** 1

`max(candidates, key=gain)` and its loop form ("keep the best so far") always
return something: when every candidate gains nothing, the tie rule picks one
and the caller acts on it. A planner written as "build along the direction
with the most" then builds where nothing is gained, every time its trigger
fires, and the trigger keeps firing because the plan changed nothing. Return
"no plan" when the best gain is zero (or below a stated floor), and give the
planner a test where every candidate scores zero.

```python
# BAD
best = max(directions, key=gain)          # all zero: still a direction
build(best)
```

```python
best = max(directions, key=gain, default=None)
if best is None or gain(best) == 0:       # nothing gained: no plan
    return []
return line_along(best)
```

## Code that paces its requests sleeps in its tests too: pass it the clock and the sleep, and find hidden sleeps with cProfile

**Applies:** general · **Seen on:** Python 3.14, httpx 0.29.0, limnoria 2026.10.18 · **Caught by:** the suite's time measured whole, then `cProfile` with `print_callers("time.sleep")` · **Recorded cases:** 1

A client that keeps a service's rate limit (Nominatim's one request a second, an API's
minimum interval) sleeps between two requests to one host, and it does so under test as
well, where a mock transport answers at once. Every test that sends a second request to
the same host waits out the spacing; the per-test view shows a slow test, never why. Give
the pacing code its clock and its sleep as parameters (defaulting to `time.monotonic` and
`time.sleep`) and hand the tests a fake clock that a sleep moves on at once and that keeps
every wait asked for; one test then checks the spacing itself from those waits. To find
such sleeps in a suite, profile one whole run and print the callers of `time.sleep`: they
name the function, and the slow tests are the ones that build it without the fake clock.

```python
# BAD: the spacing is real in every test that asks twice
client = Paced(1.0)
```

```python
import cProfile
import io
import pstats
import time


class Paced:
    """Keeps requests at least `interval` seconds apart."""

    def __init__(self, interval, clock=time.monotonic, sleep=time.sleep):
        self.interval, self.clock, self.sleep = interval, clock, sleep
        self.last = None

    def send(self, request):
        if self.last is not None:
            wait = self.last + self.interval - self.clock()
            if wait > 0:
                self.sleep(wait)
        self.last = self.clock()
        return f"answer to {request}"


class FakeClock:
    """A clock that a sleep moves on at once; `waits` keeps every sleep asked for."""

    def __init__(self):
        self.now, self.waits = 1000.0, []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.now += seconds


fake = FakeClock()
client = Paced(1.0, clock=fake.clock, sleep=fake.sleep)
started = time.monotonic()
for place in ("oslo", "rome", "lima"):
    client.send(place)
assert fake.waits == [1.0, 1.0]  # the spacing is tested...
assert time.monotonic() - started < 0.5  # ...without sleeping it


def suite_with_a_forgotten_fake():
    real = Paced(0.05)
    for place in ("oslo", "rome"):
        real.send(place)


profile = cProfile.Profile()
profile.runcall(suite_with_a_forgotten_fake)
callers = io.StringIO()
pstats.Stats(profile, stream=callers).print_callers("time.sleep")
assert "(send)" in callers.getvalue()  # the caller of the hidden sleep, by name
print("ok")
```

## An override is proven by its effect in the reader: find when the reader loads the file, not only that the override wins

**Applies:** general · **Recorded cases:** 1

A file meant to replace another inside a program (a mod archive, an overlay, a config
drop-in, a loose file read before an archive) changes nothing if the program reads the
original before the override is in place. Proving the mechanism ("the mod is mounted
last and overwrites") and the file's bytes (round trip, real input, identical rebuilds)
does not prove the effect. Read the reader's startup for the exact file the override
replaces, and check the effect where it shows before a person tests it. When several
files ride the same override, an effect seen for one proves nothing for the others.

## Two changes in one clock tick share an mtime: a test that expects a time to move sets the old one back first

**Applies:** general · **Caught by:** none (a self-test that failed one run in a few) · **Recorded cases:** 2

A file's or folder's mtime comes from the kernel's coarse clock, which steps once a timer
tick (1 to 4 ms on Linux), whatever the nanosecond field suggests. A test that makes a
folder, reads its mtime, changes it and expects another mtime does both inside one tick on
a fast disk, reads the same number and fails, or passes by luck of the scheduler. A sleep
between the two is a wait standing in for an event and still a guess. Give the folder a
known old time with `os.utime` before the change: then the change either moves the time or
it does not. The same holds for code under test: "the mtime is unchanged" never proves
"nothing changed" for two writes close together. CPython's own bytecode cache is such a
reader: a `.pyc` is reused while the source's mtime in whole seconds and its size match,
so an edit that keeps the length inside one second runs the old code. A breakage run
(break a line, see the test fail, put it back) gives each run a fresh cache with
`PYTHONPYCACHEPREFIX` set to a new empty directory, or its edit changes the length.

```python
import os
import tempfile
import time
from pathlib import Path


def moved_by(folder: Path, change) -> bool:
    """Whether `change` moves the folder's mtime: the old time is set back first."""
    old = time.time_ns() - 10 * 10**9
    os.utime(folder, ns=(old, old))
    before = folder.stat().st_mtime_ns
    change()
    return folder.stat().st_mtime_ns != before


with tempfile.TemporaryDirectory() as tmp:
    top = Path(tmp)
    grows = top / "log"
    grows.write_bytes(b"x")
    assert moved_by(top, lambda: (top / "new").write_bytes(b"x"))  # an entry added
    assert not moved_by(top, lambda: grows.write_bytes(b"x" * 4096))  # a file that grows
```

## A test driver that no gate runs goes red unseen: one command runs every driver and its self-test within a time budget

**Applies:** general · **Caught by:** a gate recipe that takes its list from the drivers' own tables and fails over its budget · **Recorded cases:** 1

A driver that is run "when a change touches its area" is run by nobody: the change that breaks it
is the one whose author does not think of it, a reworded line of output, a new background task.
Put every end-to-end driver, and each driver's own self-test, into one command that the release
runs. Give each step a limit, so a hung one ends, and the whole a budget that fails the run, so
a slow one is fixed. Take the list from the drivers' own tables: a new recipe then joins by
itself. Run the steps side by side only where they cannot disturb each other, and expect the
first run of the gate to find something.

## A check that times how often a program asks runs alone when the program also reacts to system-wide events

**Applies:** general · **Caught by:** the check printing who asked and whether the watched state changed during it · **Recorded cases:** 3

A program that watches something global (the mount table, the network, a session bus) answers
changes that another test makes. A check of its timing, "it asks the share once every 4 s", is
then true alone and false beside a neighbour that mounts and unmounts. Run such a check with
nothing beside it. Make its failure name the cause: have the test rig record which process
asked (a FUSE server gets the caller's pid with each request), and have the check look at the
same signal the program watches and say when it moved. When the event is what the check is
about (a key typed while a mount comes), the check makes that event itself, once, at a known
moment: a neighbour's events, or a loop of them beside the check, reach the program at a phase
the check does not set, and the same build passes one run and fails the next.

```python
import select

table = open("/proc/self/mounts")
watch = select.poll()
watch.register(table, select.POLLPRI)


def mounts_changed() -> bool:
    """True once for every change of the mount table since the call before (proc(5))."""
    return bool(watch.poll(0))


mounts_changed()                    # the state as it is now is seen
# ... the timed check runs here ...
if mounts_changed():
    print("the mount table changed during the check: its timing says nothing")
```

## A stand-in for a network share is named to the program as one, and the test counts what the program must not do there

**Applies:** general · **Caught by:** a count of the forbidden requests in the rig, with a control run that shows the count can be non-zero · **Recorded cases:** 1

A program that treats network storage differently decides by the mount's type. A test rig, a
FUSE mount with a delay, has a type of its own, so the program takes it for a local disk and
runs its local-disk habits against it: the "NAS test" then tests the wrong half of the code.
Tell the program what the rig stands for, through the same setting a user has for an odd mount,
and assert the difference: count in the rig the requests a network path must not make, and
keep a control run without the setting that shows the count does rise.

## A latency rig that answers one request at a time measures a queue: answer each request late on its own timer

**Applies:** general · **Caught by:** none (a second asker that gains nothing is the sign) · **Recorded cases:** 1

The simple way to make a test filesystem slow is one server thread that sleeps before each
answer. That is a device that serves one request at a time: a second thread asking gains
nothing, and a benchmark of "how many requests at once" reads as "no gain" whatever the code
does. A network share is the other shape, every answer late by the round trip however many are
on the way. Give the rig both and say which a number was taken on: the serial sleep for a slow
device, a timer per request (the handlers still one at a time) for latency.

## A rule of the program that is counted in seconds is waited out by name in its test: a pause that happens to cover it hides it

**Applies:** general · **Caught by:** none (shortening the test's pauses exposes it) · **Recorded cases:** 2

Programs hold time-based rules: "do not read a slow folder again until nine times its last read
has passed", "a change time read within 3 s of the change is not kept". A test step that falls
inside such a window sees the rule, not a bug, and a test whose earlier pauses happen to be
longer than the window never sees it at all. When a check goes red after a test is made
faster, look for a rule like this before calling it a race. Then wait the rule out in the test
with its own line: compute when it ends, wait until then, and write which rule it is.

## An end-to-end driver runs the binary that was just built: the recipe that runs it builds it first

**Applies:** general · **Caught by:** a recipe dependency on the build of the very binary the driver defaults to · **Recorded cases:** 1

A driver that defaults to one build's binary (`target/release/...`) tests whatever was last
built there. A gate that builds another profile, or a run by hand after an edit, then passes or
fails on the old program, and both outcomes mislead: a red run sends you after a bug the new
code does not have, a green one proves nothing. Start drivers through a recipe that depends on
building the binary they run, and when a result surprises, print the binary's version or build
time before reading anything else into it.

## A duration taken at the sight of a polled file is the file's tick: read the time the program recorded

**Applies:** general · **Caught by:** the same duration for every input size · **Recorded cases:** 1

A script that times a program by watching a file the program rewrites on a tick (a state
file every 250 ms, a log flushed each second) measures the tick: every short run "takes"
one tick, a long one is late by up to one. Take the duration from what the program records
itself (its elapsed time in that file, a timestamp in its log) and keep the script's clock
as a cross-check: a run where the two differ by more than a few ticks gives no result, and
says both numbers.

## A run's work dir goes in the commit that records its result: a plan that makes one ends by removing it

**Applies:** general · **Recorded cases:** 1

A benchmark or test run that needs a copy of a source tree, a build, a package or
fetched results makes a work dir for it. Once the run's numbers are in a commit
(a journal entry, a results file), the dir is dead weight, and nothing removes
it: the next session makes a new one with a new name. Make removing it part of
the commit that records the result, and end every plan that makes one with a
step that removes it, by explicit path. Keep only a dir another party was told
to read (a pending handoff naming it), and remove it when they are done. Records
a tool keeps per run (state files, fetch logs) are pruned the same way once the
run is closed.

## A count read from an appended log belongs to the run that wrote it: wait for the new run's own start line first

**Applies:** general · **Caught by:** a wait that passes at once, then a later one that never does · **Recorded cases:** 1

A test that starts a program again and reads its log (a `DIAG` line, a "loaded" line) counts what the
log's last section holds. When the program appends to one file across runs, that section is the previous
run's until the new process writes its first line, and a test that reads in that window takes the old
counts as the new run's. A "ready" wait passes before the program is up, and a baseline taken there is too
high for the event that follows ever to exceed it. Count the program's start lines before launching, then
wait for that count to grow, and only then read the section's other counts.

## A test suite leaves its temp files in /tmp until a check fails on them: pytest keeps three runs, and `--basetemp` is never cleared at the end

**Applies:** python · **Caught by:** a test recipe that gives the suite a temp root of its own and fails on a file left there · **Recorded cases:** 5

pytest keeps the `tmp_path` dirs of its last three runs under `/tmp/pytest-of-$USER`, and a
`tempfile.mkdtemp` made at import in a conftest is never removed. Nothing fails, so the pile goes unseen.
Set `tmp_path_retention_policy = "none"`, have conftest remove what it makes, and let the test recipe
check: give the suite a `TMPDIR` root of its own and fail the run when that root still holds a file. Point
the root with `TMPDIR`, not `--basetemp`: pytest clears a given basetemp at the start of the next run,
never at the end. Set it inside the runner, `uv run env TMPDIR="$root" pytest`: `uv run` writes its own
`uv-<hash>.lock` into `TMPDIR`. A suite that keeps `"failed"` (a failing test's dirs stay to inspect)
still keeps every directory made with `tmp_path_factory.mktemp` after a passing run: put a session
fixture's files in a `tempfile.TemporaryDirectory(dir=tmp_path_factory.getbasetemp())` it cleans up. Related: a session's work dir, [A run's work dir goes in the commit that
records its result](#a-runs-work-dir-goes-in-the-commit-that-records-its-result-a-plan-that-makes-one-ends-by-removing-it).
Code under test that writes to a data dir named by the environment (`XDG_DATA_HOME`, else
`~/.local/share`) leaves its pile in the developer's real dir instead, where no `/tmp` check looks:
the test module points that variable at a temp dir for every test (`setUpModule`, or an autouse
fixture), not only in the tests that remember to, and a probe runs each test module against its own
empty data dir and lists what is left.

```toml
[tool.pytest.ini_options]
tmp_path_retention_policy = "none"   # default "all": the last three runs stay in /tmp
```

```sh
root=$(mktemp -d "${TMPDIR:-/tmp}/suite-XXXXXX")
TMPDIR=$root python -c 'import tempfile; tempfile.mkstemp()'   # stands in for the suite: one file left
n=$(find "$root" -mindepth 1 ! -type d | wc -l)
if [ "$n" -gt 0 ]; then echo "the suite left $n files in $root"; else find "$root" -depth -type d -empty -delete; fi
```

## A wait on another program's state word compares with a word copied from that program's own output

**Applies:** general · **Recorded cases:** 1

A wait that compares a tool's output with a word written from memory (`pause` where `mpc` prints `paused`) never
matches; the wait runs to its time limit on every call and reads as a slow tool, not a wrong test. Copy the word from
the tool's own output in a run, and make every word the wait accepts a named constant beside a one-line check that
the tool prints it.

```python
# BAD
state = wait_for(lambda: mpd_state() in ("stopped", "pause"), limit=160)
```

```python
# The words `mpc status '%state%'` prints (read from a run): playing, paused, stopped.
STOPPED, PAUSED = "stopped", "paused"


def ended(state):
    return state in (STOPPED, PAUSED)


assert ended("paused") and not ended("playing")
```

## Pin COLUMNS for the test suite: Rich and argparse wrap at the run's width, and a package's check() runs at another

**Applies:** python · **Seen on:** rich 15.0.0, Python 3.14 argparse · **Caught by:** the package build's check() failing a test that passed under `make test` · **Recorded cases:** 1

Rich reads `COLUMNS` when a `Console` is made and argparse when it formats help; outside a
terminal both fall back to a width the run's environment sets. A long path wraps mid-word, a
hyphenated word splits, a table cell is truncated with an ellipsis, so an `in` assertion on
captured output passes in one place and fails in another. Set `COLUMNS` in an autouse
fixture, and compare phrases with all whitespace removed on both sides for text (a temp path)
longer than any width.

## A test file imports an optional test tool inside the test: pytest imports every collected file before `-m` deselects it

**Applies:** python · **Caught by:** the package's `check()`, which runs the suite with the distribution's packages and without the tool · **Recorded cases:** 1

A marker such as `-m "not browser"` in `addopts` deselects tests after collection, and
collection imports every test file. A file whose first lines import a tool only the
deselected tests use (playwright, a GPU library, a cloud SDK) fails to import where the tool
is absent, and pytest stops with a collection error before running anything, however well the
marker keeps those tests out. Import such a tool inside the test or the fixture that needs it.
Do not reach for `pytest.importorskip` in a gate whose missing tool must fail it: put the
check for the tool in the gate's own session start instead.

```python
# tests/browser/test_gate.py: collected by every pytest run, deselected by `-m "not browser"`
import pytest

pytestmark = pytest.mark.browser


def test_only_loopback_is_reached(browser, base_url):
    from playwright.sync_api import Error  # here: the package's check() has no playwright
    ...
```

## A threaded Limnoria plugin's tests sleep 0.1 s per command: return from the feed when the command thread ends

**Applies:** python · **Seen on:** limnoria 2026.5.8 on Python 3.14 · **Caught by:** timing each part of the gate and each test (`supybot-test -v` prints one line per finished test; stamp the lines) · **Recorded cases:** 1

`supybot.test.ChannelPluginTestCase._feedMsg` feeds the line, takes a reply at once, and
otherwise loops on `time.sleep(0.1); drivers.run(); takeMsg()` until its timeout. A plugin
with `threaded = True` answers from another thread, so the first look always misses. Every
command in the suite then costs at least one 0.1 s sleep, and a suite of a few hundred
commands spends most of its time asleep. Wait on the event the reply follows instead: wrap
`irc.feedMsg` so it returns only when the command's thread has ended. Limnoria's own
`_feedMsg` stays whole, with its `nick: ` stripping and its timeout. Run the main loop while
waiting (`drivers.run()` between short joins): a command that hands work to the main loop
(a plugin's sqlite connection usable only in that thread) deadlocks a plain `join`.

```python
# BAD: Limnoria's loop (supybot/test.py) after the feed; a threaded reply always misses
response = self.irc.takeMsg()
while response is None and real_time() - fed < timeout:
    time.sleep(0.1)
    drivers.run()
    response = self.irc.takeMsg()
```

```python
import threading
import time

from supybot import drivers


def settle(limit=10.0):
    """Until the command threads a fed line started have ended, the main loop running."""
    deadline = time.monotonic() + limit
    for thread in threading.enumerate():
        if "(for MyPlugin." in thread.name:
            while thread.is_alive():
                if time.monotonic() > deadline:
                    raise AssertionError(f"{thread.name} still running after {limit} s")
                drivers.run()  # a command may wait on the main loop
                thread.join(0.005)


class Setup:  # mixed in before ChannelPluginTestCase
    def _feedMsg(self, query, **kwargs):
        feed = self.irc.feedMsg

        def feed_then_settle(msg, *args, **kw):
            feed(msg, *args, **kw)
            settle()

        self.irc.feedMsg = feed_then_settle
        try:
            return super()._feedMsg(query, **kwargs)  # its first takeMsg finds the reply
        finally:
            del self.irc.feedMsg
```

## Under supybot-test every capability is granted: a test that a command is refused uses a host with `__no_testcap__`

**Applies:** python · **Seen on:** limnoria-git 2026.10.18 on Python 3.14 · **Caught by:** a mutation: drop the plugin's check and the refusal test must fail · **Recorded cases:** 1

While `world.testing` is set, `supybot.ircdb.checkCapability` answers yes for every
capability unless the host part of the hostmask contains `__no_testcap__`
(`supybot/ircdb.py`, in `checkCapability`). Under `ChannelPluginTestCase` a test that a
member or a stranger is refused an owner's command therefore passes whether the plugin
checks anything or not. Give every user whose refusal is tested a host with
`__no_testcap__` in it, register them as usual, and break the check once to watch the test
fail. In the plugin, a capability that must be granted by name is asked with
`ignoreDefaultAllow=True`, so a capability nobody denied is not a yes either.

```python
# BAD: under supybot-test this user holds every capability, so a refusal test proves nothing
MEMBER = "carol!c@carol.example"
```

```python
# a host Limnoria's test mode does not grant everything to
MEMBER = "carol!c@__no_testcap__.example"
OWNER = "boss!b@__no_testcap__.example"
assert "__no_testcap__" in MEMBER.split("@")[1]
```

## A Limnoria plugin's log has no `%d`: Limnoria's own `format` prints the letters and drops the value, so the test reads the whole line

**Applies:** python · **Seen on:** limnoria-git 2026.10.18 on Python 3.14 · **Caught by:** a test that compares the whole logged line, value included · **Recorded cases:** 1

A plugin's `self.log` is a `supybot.log.Logger`, and its `_log` hands the message and its
values to Limnoria's own `supybot.utils.str.format` instead of `%` formatting
(`supybot/log.py`, `Logger._log`). That function knows the letters `s i f b h L p q r n S t T
u v`, not `d`: a `%d` is printed as written and the value meant for it is dropped, with no
error and no warning. Use `%s` (or `%i`, which also prints `str()`), and turn a float into an
`int` first when the line should read `60`, not `60.0`. A test that looks for a word of the
line passes either way; compare the whole line, the values in it included.

```python
# BAD: in a Limnoria plugin this logs "within %d s"; the number is gone
self.log.info("no title for video %s within %d s", video, TITLE_WAIT)
```

```python
# Limnoria formats a plugin's log lines with its own format(), which has no %d
from supybot.utils.str import format

assert format("within %d s", 60.0) == "within %d s"  # printed as written, value dropped
assert format("within %s s", 60.0) == "within 60.0 s"
assert format("within %s s", int(60.0)) == "within 60 s"
```

## A test that needs a migrated SQLite database copies one migrated once per run: every commit of a migration pays an fsync

**Applies:** python · **Seen on:** python-alembic 1.20.1, SQLite 3.54.1, Python 3.14 · **Caught by:** per-test times (`pytest --durations`, or stamped `supybot-test -v` lines) · **Recorded cases:** 1

A migration tool that upgrades a fresh SQLite file commits once per revision, and on a real
disk each commit waits for an fsync. A suite that migrates a new database in every test pays
that in every test, and the cost grows with each revision added. Migrate one template per
run, copy it into each test with `sqlite3.Connection.backup` (a consistent copy, also of a
database in WAL mode), and remove the template when the run ends. The schema test that
compares the models with the revisions still migrates from empty, once.

```python
# BAD: every test migrates its own database, one fsync per revision
def setUp(self):
    upgrade_db(self.db_path)
```

```python
import atexit
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

_template: Path | None = None


def migrated_copy(dest: Path, migrate) -> None:
    """dest becomes a copy of a database `migrate` built once for this run."""
    global _template
    if _template is None:
        folder = Path(tempfile.mkdtemp(prefix="migrated-"))
        atexit.register(shutil.rmtree, folder)
        _template = folder / "template.db"
        migrate(_template)
    with closing(sqlite3.connect(_template)) as source, closing(sqlite3.connect(dest)) as target:
        source.backup(target)


def demo_migrate(path: Path) -> None:
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE optin (account TEXT PRIMARY KEY)")
        db.commit()


with tempfile.TemporaryDirectory() as scratch:
    for name in ("a.db", "b.db"):
        migrated_copy(Path(scratch) / name, demo_migrate)
        with closing(sqlite3.connect(Path(scratch) / name)) as db:
            assert db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall() == [("optin",)]
```

## A device's counter holds its last value while the device is off: test every state the device reports, and check a sum against the device's own total

**Applies:** general · **Caught by:** a sum checked against the device's lifetime counter, months after it shipped · **Recorded cases:** 1

A device page or API shows a running counter next to its state: energy today, jobs done, bytes sent.
The code that stores it is written and tested on readings taken while the device works, so the counter
looks like a fresh number every time. When the device is off or idle, many keep showing the last value
until the next start resets it. A day total taken as the day's maximum then counts yesterday again on
every day that makes less, and the whole of yesterday on a day the device never starts. Nothing fails:
the numbers are plausible. Give the tests a fixture for every state the device reports, the off state with
a non-zero counter included. Check one long sum against a total the device keeps itself, the lifetime
counter, before trusting the per-day logic.

```python
# BAD: the day's largest counter value, whatever the device's state
day_kwh = db.execute("SELECT MAX(day_kwh) FROM samples WHERE day = ?", [day]).fetchone()[0]
```

```python
import sqlite3

OFF = "off"   # the state in which the device keeps showing its last counter


def day_totals(db):
    """{day: kWh}: the counter only from rows taken while the device was on; a day off all day is 0."""
    return dict(db.execute(
        "SELECT day, COALESCE(MAX(CASE WHEN state IS NULL OR state <> ? THEN day_kwh END), 0.0)"
        " FROM samples GROUP BY day", [OFF]))


db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE samples (ts INTEGER, day TEXT, state TEXT, day_kwh REAL)")
db.executemany("INSERT INTO samples VALUES (?, ?, ?, ?)", [
    (1, "d1", "on", 1.0), (2, "d1", "on", 1.79), (3, "d1", OFF, 1.79),   # dusk: the value stays
    (4, "d2", OFF, 1.79), (5, "d2", OFF, 1.79),                          # never started
    (6, "d3", OFF, 1.79), (7, "d3", OFF, 0.0), (8, "d3", "on", 1.52),    # reset at the start
])
assert day_totals(db) == {"d1": 1.79, "d2": 0.0, "d3": 1.52}
db.close()
```

## A synthetic load is measured at two sizes before the test that uses it counts: a driver or compiler drops work whose result nobody reads

**Applies:** general · **Seen on:** Mesa 26.3.2 (radeonsi), an OpenGL ES test client driven from Python (bench_kit, 2026-12-17) · **Recorded cases:** 1

A test that asks "does it still work when the machine is busy?" passes at once when the busy part is empty. Shader compilers, C compilers
and JITs remove a loop whose result is never used, and they do it without a word. Before the test runs, time the load at two
sizes, refuse to go on when the time does not grow with the size, and print the calibration beside the verdict. Give the load a result
that something reads (a buffer, a checksum).

```python
import time


def calibrate(work, target_s, small=1000, factor=10):
    """The rounds that take about target_s. Refused when the work does not take longer with more rounds."""
    def cost(n):
        times = []
        for _ in range(5):
            t = time.perf_counter()
            work(n)
            times.append(time.perf_counter() - t)
        return min(times)

    a, b = cost(small), cost(small * factor)
    if b < a * factor / 2:
        raise RuntimeError(f"the load does not scale: {small} rounds {a * 1e3:.3f} ms, {small * factor} rounds {b * 1e3:.3f} ms")
    return round(small * factor * target_s / b)


def burn(n):
    x = 1
    for i in range(n):
        x = x * 31 + i & 0xFFFFFFFF
    return x


assert calibrate(burn, 0.004) > 1000
try:
    calibrate(lambda n: None, 0.004)   # an optimised-away load
except RuntimeError as e:
    assert "does not scale" in str(e)
else:
    raise AssertionError("an empty load was accepted")
```

## A check run before a commit reads the tree that commit will make, not HEAD: a new file is missing from HEAD until the commit the check was meant to stop

**Applies:** general · **Recorded cases:** 1

A check that asks "may this be committed?" (a package's file list, a filter for a public copy, a licence scan) has to
read what the commit will hold: tracked edits and new files. `git archive HEAD` and `git ls-tree HEAD` read the last
commit, and `git ls-files` the index, which knows a new file only once it is staged. A new file then passes the check
before its commit and fails it after, when the commit is made. In a pre-commit hook the tree is known exactly: `git
write-tree`, with the environment git gave the hook, for `git commit -a` and `git commit FILE` too. Before that, build
the likely one in a copy of the index (`GIT_INDEX_FILE`) and check that tree; HEAD, the real index and the files stay as
they were. Start from the index, not from HEAD, or a file staged with `git add -f` is missing. Read names with `-z`:
without it git puts a name that is not ASCII in quotes, with its bytes as numbers, and a check for `.pem` misses it.

```python
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def git(repo, *args, env=None):
    return subprocess.run(["git", "-C", repo, *args], env=env, check=True, capture_output=True).stdout


def next_commit_tree(repo):
    """The tree of what is staged plus every tracked edit and new file; an ignored file only when it is staged.
    Built in a copy of the index; HEAD, the real index and the files stay as they were."""
    index = os.fsdecode(git(repo, "rev-parse", "--path-format=absolute", "--git-path", "index").removesuffix(b"\n"))
    with tempfile.TemporaryDirectory() as d:
        env = {**os.environ, "GIT_INDEX_FILE": os.path.join(d, "index")}
        shutil.copy2(index, env["GIT_INDEX_FILE"])  # with its time, by which git tells what changed since
        git(repo, "add", "-A", env=env)
        return git(repo, "write-tree", env=env).decode().strip()


def files(repo, rev):
    return [os.fsdecode(name) for name in git(repo, "ls-tree", "-r", "-z", "--name-only", rev).split(b"\0") if name]


with tempfile.TemporaryDirectory() as repo:
    git(repo, "init", "-q")
    Path(repo, ".gitignore").write_text("*.log\n")
    Path(repo, "old.py").write_text("")
    git(repo, "add", ".gitignore", "old.py")
    git(repo, "-c", "user.name=x", "-c", "user.email=x@example.invalid", "commit", "-qm", "one")
    for name in ("new.py", "my key.pem", "cl\u00e9.pem", "forced.log", "ignored.log"):  # the next commit's files
        Path(repo, name).write_text("")
    git(repo, "add", "-f", "forced.log")
    before = git(repo, "status", "--short", "-z")
    assert files(repo, "HEAD") == [".gitignore", "old.py"]  # a check of HEAD sees none of them
    got = files(repo, next_commit_tree(repo))
    assert got == [".gitignore", "cl\u00e9.pem", "forced.log", "my key.pem", "new.py", "old.py"], got
    assert git(repo, "status", "--short", "-z") == before  # the real index is untouched
```

## A Bus error in a test that maps a file means a full disk or quota, often `/tmp`: look at the free space before the code, and reserve a mapped file with `posix_fallocate`

**Applies:** python · **Seen on:** python 3.14.10, python-osmium 4.4.0, libosmium 2.23.1 · **Recorded cases:** 1

`ftruncate` to a larger size and `mmap` both succeed on a full filesystem: the file is sparse and takes no space yet.
The space is taken when a page is first written, and there the kernel has no call to return an error from, so it sends
SIGBUS and the process dies without an exception. pytest prints `Fatal Python error: Bus error` and the test it was in;
a plain script prints nothing and exits with -7. pytest's `tmp_path` is under `/tmp` by default. On many distributions
`/tmp` is a tmpfs; it can carry a quota per user, and every other program of the user shares it. So before reading the
code: `df -h /tmp`, then the suite again with `TMPDIR` on a real disk. In code that maps a file it writes, reserve the
space first with `os.posix_fallocate`: a full disk is then an `OSError` with a text.

```python
import mmap
import os
import signal
import subprocess
import sys
import tempfile

# A write to a mapped page the file cannot back, here because the file was cut short; a full tmpfs ends the same way.
BAD = '''
import mmap, os, sys
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT)
os.ftruncate(fd, 8192)
m = mmap.mmap(fd, 8192)
os.ftruncate(fd, 0)
m[0] = 1
'''


def mapped(path, size):
    """A writable map whose space is reserved: a full disk raises OSError here, not SIGBUS later."""
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)  # without a mode os.open makes it 0777 less the umask
    try:
        os.posix_fallocate(fd, 0, size)
        return mmap.mmap(fd, size)
    finally:
        os.close(fd)


with tempfile.TemporaryDirectory() as d:
    r = subprocess.run([sys.executable, "-c", BAD, os.path.join(d, "bad")], capture_output=True, text=True)
    print("exit", r.returncode, r.returncode == -signal.SIGBUS, "stderr:", repr(r.stderr))  # exit -7 True stderr: ''
    m = mapped(os.path.join(d, "good"), 8192)
    m[0] = 1
    m.close()
    assert os.stat(os.path.join(d, "good")).st_mode & 0o777 == 0o600
```

## A reference read through the reader under test agrees with its bug: read the expected values another way

**Applies:** general · **Caught by:** asking of each check which code produced the expected value · **Recorded cases:** 1

A check compares two values. When both come through the same loader, a fault of
the loader is in both and they agree. Take the expected value from the file by
another route: another library, the bytes, a formula. Agreement between
neighbours is no substitute: two tiles bent by the same curve still meet. A
16-bit greyscale PNG is a trap of its own in Blender: it loads as an sRGB
picture, so numbers stored in it are converted before `Image.pixels` or a
texture sees them. Set `image.colorspace_settings.name = "Non-Color"` first.
