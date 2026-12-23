# Rust: testing and audits

## Tests enshrine bugs

**Applies:** general · **Recorded cases:** 2

A test asserts what the author *believed*, and once green it actively
defends that belief. A wrong assertion is worse than no test, because every
run reconfirms the bug and reviewers read green as correct. When touching
behavior with an external spec or reference implementation, derive expected
values from the spec, and treat "this change breaks an existing test" as a
question ("was the test right?"), not automatically as a regression.

## Tolerances narrower than the behavior band

**Applies:** general · **Recorded cases:** 1

An assertion's tolerance must be tighter than the behavior it guards. If
your sync logic corrects drift in a 1.5–5s band, a `±5s` position assertion
can pass while the mechanism is completely broken, and the whole test suite
becomes drift-blind. Audit tolerances against the constants they're supposed
to police, and add at least one steady-state test that measures the actual
quantity (drift over time), not just "position roughly right once".

## Pin test preconditions

**Applies:** general · **Recorded cases:** 3

When a feature becomes opt-in (default flips off), every test that exercised
it silently stops testing anything: it fails (and gets ignored) or passes
vacuously. Tests must set the config they depend on *explicitly*, never rely
on defaults, and a suite that starts failing must be triaged when it
happens, not months later. The same for what the machine must have (a mount,
a tool, a device): assert it, never `return` when it is missing.

## State keyed by an instance's ids lives in that instance

**Applies:** general · **Recorded cases:** 2

A table of per-item state keyed by ids that one object hands out (job ids from
a registry, handles from a pool) belongs inside that object, never in a
`static`: the ids are unique only per instance. Production has one instance
and hides it; the test suite builds one per test, runs them in parallel
threads, and two tests' "job 1" meet in the static table, where one test's
cleanup removes the other's entry or its lookup finds the other's row. Put the
table in the instance (an `Arc` field is cheap to clone into a guard), and let
a guard that must clean up on drop carry the instance with the id. The same
holds for a test that asserts what a `static` counter hands out first: in a
parallel suite another test may already have taken that value, so assert the
shape of the value, never which one it is.

```rust
// BAD: ids restart at 1 in every registry; parallel tests share this table
static WAITING: Mutex<Vec<(u64, String)>> = Mutex::new(Vec::new());
```

```rust
use std::sync::{Arc, Mutex};

#[derive(Default, Clone)]
pub struct Registry {
    next: Arc<Mutex<u64>>,
    waiting: Arc<Mutex<Vec<(u64, String)>>>,
}

/// Leaves the queue on drop; it holds its registry, so the id is never looked up elsewhere.
pub struct Slot(Registry, u64);

impl Drop for Slot {
    fn drop(&mut self) {
        let id = self.1;
        self.0.waiting.lock().unwrap_or_else(|p| p.into_inner()).retain(|(i, _)| *i != id);
    }
}

impl Registry {
    pub fn enqueue(&self, what: &str) -> Slot {
        let id = {
            let mut n = self.next.lock().unwrap_or_else(|p| p.into_inner());
            *n += 1;
            *n
        };
        self.waiting.lock().unwrap_or_else(|p| p.into_inner()).push((id, what.to_owned()));
        Slot(self.clone(), id)
    }

    pub fn waiting(&self) -> usize {
        self.waiting.lock().unwrap_or_else(|p| p.into_inner()).len()
    }
}

#[test]
fn two_registries_never_share_a_queue() {
    let (a, b) = (Registry::default(), Registry::default());
    let held = a.enqueue("copy");
    drop(b.enqueue("copy")); // also id 1, in another registry
    assert_eq!(a.waiting(), 1);
    drop(held);
    assert_eq!(a.waiting(), 0);
}
```

## A `cargo update` is a code change: test what you get through each dependency

**Applies:** general · **Recorded cases:** 3

Semver-compatible does not mean behaviour-compatible: a patch release can
take away a capability your program uses. Every capability you get through a
dependency (decode a format, seek in it, read a file kind) needs a test that
exercises it end to end on a generated fixture, so the update's test run
fails instead of a user. Tests of your own logic do not cover it, and neither
does the dependency's own suite. When an update breaks one, pin the last good
version (`cargo update -p <crate> --precise <version>`), keep the test, and
do the real fix later.

```bash
# 1 s of silence, then a 440 Hz tone, 2 s in all: a seek to 0.5 s must read
# silence, a seek to 1.5 s the tone.
E="0.5*sin(2*PI*440*t)*gte(t,1)"
ffmpeg -f lavfi -i "aevalsrc='$E':s=8000:d=2" -map_metadata -1 -c:a flac seek.flac
```

## Simulate degraded peers

**Applies:** general · **Recorded cases:** 2

Happy-path integration tests where every client keeps up prove almost
nothing about a synchronization/consensus mechanism, whose entire job is the
degraded case. For each "slow/stalled/lossy peer" behavior you claim, write
the test that fakes that peer: report positions N seconds behind, freeze a
report, drop acks, reconnect mid-operation. These are usually short (a raw
socket + scripted messages), and they are the only tests that would have
caught the real field bugs. An injected fault takes the branch a real one of
its kind takes: pick the error for the branch the test means, and give a test
that can reach a wait-for-the-user path its own deadline (Rust's test harness
has none).

## Audit method: find, then try to refute

**Applies:** general · **Recorded cases:** 4

Plausible-but-wrong findings are the dominant failure mode of code audits
(human or agent). The structure that worked: several *independent* finders
per dimension, then for every finding an adversarial verifier whose explicit
job is to **refute** it by reading the actual code and tracing the scenario
end-to-end, defaulting to not-real when inconclusive. Then read the code
yourself before fixing anything: a verified-sounding claim with wrong line
numbers or an overstated trigger still wastes a fix. Convergence is signal:
the bug every independent finder hits is likely the worst one.
The same goes for a bug report: when the symptom can be run, reproduce it
before reading for a mechanism. A run refutes a plausible theory in minutes;
more reading only makes it more plausible. And check the instrument: a
symptom read off the program's own display is only as true as that display.
A counter means what its firing condition tests, not what the comment at the
call site says; two counters that cannot both be true are that check.

## Compat: read the peer's source

**Applies:** general · **Recorded cases:** 12

When implementing compatibility with an existing system, its documentation
describes intent; its *source* defines the protocol. Crash-or-wedge
requirements are almost never documented; they're `KeyError`s and unbound
variables in the peer's message handlers. Keep a checked-out copy of the
peer's source in-repo or nearby, cite file:line in comments, and re-diff it
when the peer releases. A library that reimplements a tool is such a
peer: libgit2 is not git, and a setting the tool honours can be silently
ignored by the library. Check the library's source for each one you rely on;
and when you mimic how the tool parses something (git's URL forms), copy the
rule from its source, not from a guess at it. A port that must reproduce the
peer's output byte for byte copies more than its formulas: the order of every
float sum and map iteration, whether each printed number is an int or a
float, and whether the peer's build rounds `a * b + c` once (a fused
multiply-add: SIMD code a library dispatches at run time can). Name which
runtime made the reference: two runtimes of one language can sum differently.
A library helper the peer calls is part of its source too, and a minor version
can swap its implementation: follow the call from the method the peer uses
into the version its lockfile pins, not the first function of that name you
find, and when the input domain is small (every 24-bit colour) compare all of
it against the helper itself. A fake of the peer that the tests run against is a second
copy of its protocol: take each property value it serves from a capture of the
real peer (its CLI's `info` output, a recorded reply), never from the docs or
a guess, and mark a value nobody captured as unverified in the fake. Look
first in the test data of the clients you keep cloned beside the project:
another client's recorded replies are captures too.

## Fix the cause before building compensating machinery; delete the machinery once the cause is fixed

**Applies:** general · **Recorded cases:** 1

A field symptom ("peer X drifts and never catches up") invites a mechanism that
compensates for it at the system level (slow everyone else down, anchor the
shared state to the laggard). Before building one, find out why the peer cannot
correct itself: the cause is often a bug on your side of the protocol that
disables the peer's own correction, and fixing it costs a few lines where the
mechanism costs a subsystem, config keys, tests and an operator's mental model.
When the cause fix and the mechanism ship together, the mechanism's value is
never measured; default it off in the next release and remove it in the one
after unless a field report needs it.

## `pub` hides dead code: test a ruled feature through its caller

**Applies:** rust · **Recorded cases:** 3

rustc's `dead_code` lint never fires on an item a library crate exports: a
`pub fn` reachable from the crate root is API, used or not. In a workspace
whose library has one consumer, your own binary, that switches off the check
you rely on everywhere else: a function can be written, unit-tested, green
and never called. `unreachable_pub` does not help once the module is `pub`.
A decision is implemented when a test that enters where the user does (the
CLI, the import flow) fails with the function stubbed: replace its body with
a constant and watch that test go red. When closing a design decision, grep
for the function's callers, not for its definition. Two more switches turn
the same check off: a module-wide `#[allow(dead_code)]`, often left from
scaffolding, covers every item in the module for good; and the test build
constructs what the tests construct, so `--all-targets` and `cargo test`
stay quiet about an enum variant only tests send. For a message enum, grep
each variant's senders outside `#[cfg(test)]`. A branch is dead the same way
when the function is called but the field its condition reads is never filled
by the reader upstream: unit tests that build the struct by hand set the field
and pass, so the flow test has to start from the file or message the user
supplies.

## Flaky under load: oversubscribe to reproduce, wait for your own listener

**Applies:** general · **Recorded cases:** 18

A test that failed once and passes on every rerun is not a fluke: rerun it
oversubscribed (more copies at once than the machine has threads) until it
fails, and read every failure, since one rare flake can be several races.
Integration tests against a spawned server lose three ways under load: a
fixture with a wall-clock length (a 0.1 s song) runs out between two
requests; the test waits for one listener (a Unix socket) and then uses
another the server has not bound yet; and a port from `bind(":0")` is free
only at the moment it is asked, so another process can take it before the
child binds it. When the child can bind port 0 itself and say which port it
got (WebDriver servers print it), start it on 0 and read the port from its
output: no one else can hold that port. Otherwise wait for the exact endpoint
the test uses, and check it reached *its own* server (a marker only that
server knows), retrying with a fresh port; size fixtures to the slowest
machine, not to the test's speed. A test that needs a refused connection takes a
port no process can be handed, port 1 on Linux (below
`ip_unprivileged_port_start`, outside `ip_local_port_range`), never one it bound
and closed: the freed port is the next one another test's server gets. The
same race sits inside one process: a signal or reply that announces a change
can arrive before its effect lands on another thread, and a drained input
queue says the input was read, not handled. An event subscription opened
before the act is no proof either: its first event can be an earlier change's
(MPD's `idle` keeps a connection's events from its start). Wait for the effect
the test then measures, read again after each event, or for a later event the
same thread sends after it.

```rust
// BAD: free when asked, not when the child binds; waits for a different listener
let port = TcpListener::bind("127.0.0.1:0")?.local_addr()?.port();
let server = spawn_server(&unix_socket, port);
wait_until_connectable(&unix_socket);          // TCP may not be bound yet
let conn = TcpStream::connect(("127.0.0.1", port))?;   // or: another test's server
```

```rust
use std::net::{TcpListener, TcpStream};
use std::time::{Duration, Instant};

/// A port that is free now, and only now: another process may take it before a child binds it.
pub fn free_port() -> std::io::Result<u16> {
    Ok(TcpListener::bind("127.0.0.1:0")?.local_addr()?.port())
}

/// True once *this test's* server answers on `port`. `ours` asks something only that server
/// knows (a marker the test gave it), so a port another process took reads as "not ours".
pub fn listens_as(port: u16, deadline: Duration, ours: impl Fn(&mut TcpStream) -> bool) -> bool {
    let end = Instant::now() + deadline;
    while Instant::now() < end {
        if let Ok(mut stream) = TcpStream::connect(("127.0.0.1", port)) {
            return ours(&mut stream);
        }
        std::thread::sleep(Duration::from_millis(25));
    }
    false
}

/// Start a server on a fresh port until one is verifiably ours; dropping a failed server stops it.
pub fn start_on_free_port<S>(
    mut start: impl FnMut(u16) -> S,
    ours: impl Fn(&mut TcpStream) -> bool,
) -> Option<(S, u16)> {
    for _ in 0..3 {
        let port = free_port().ok()?;
        let server = start(port);
        if listens_as(port, Duration::from_secs(2), &ours) {
            return Some((server, port));
        }
    }
    None
}
```

## Run the tests the way the package build runs them

**Applies:** general · **Recorded cases:** 8

The package build runs the suite somewhere the session's gate never does:
makepkg's `check()` runs `cargo test` on the user's terminal, in whichever
profile the PKGBUILD picks (`--release` in some). A suite that only ever ran
as a piped debug `cargo test` proves nothing about that run, and a broken
`check()` fails nothing else. Run both profiles in the project's own check,
so `cargo test --release` must build: an item behind
`#[cfg(debug_assertions)]` may be called only from equally gated code, never
from a test, and two cfg blocks meant as alternatives take exact opposite
conditions (`any(debug_assertions, test)` against `not(any(debug_assertions,
test))`), or the release test build compiles both. A test must not assume the tty state of its fds: run the suite
on a pty as well, and gate a tty-dependent test on `std::io::IsTerminal`.
A test whose subject is a side effect the code never reads back (an allocation, a write
nothing loads) passes the value through `std::hint::black_box`: the optimized profile
removes what nothing uses, and the test then measures an effect that never happened.
A test that reads a file of the repo (a doc page, a fixture) reads only what the package's source tarball
carries: a tarball built from a list of paths must name it, or the test fails in `check()` alone.
The build folder is also deeper: `dist/src/<name>-<version>/target/tmp/<test>/` leaves no room for a unix socket,
whose path holds 107 bytes, and pushes the words a terminal test looks for over the edge of a narrow screen. Sockets go into
a short folder of their own (a random name below `std::env::temp_dir()`, made with mode 0700), and the gate builds the
package once per packaging change.

```rust
// BAD: release + test turns on both blocks
let log_file;
#[cfg(not(debug_assertions))]
{ log_file = open_log(); }
#[cfg(any(debug_assertions, test))]
{ log_file = None; }
```

```sh
# The project's check target: both profiles, then once on a pty
# (as makepkg on a terminal runs them).
cargo test
cargo test --release
script -qec 'cargo test' /dev/null
```

## A test that starts a heavy child multiplies its memory by the test threads: bound them from a measured child peak

**Applies:** general · **Recorded cases:** 1

cargo runs one test per core. A test that starts the app as a child process (a contract test,
a CLI test) holds one child per running test, so the suite needs the child's peak times the
thread count. That figure grows with the machine's core count and with every new test of that
kind, never with anything a diff shows. Measure one child's peak (`/usr/bin/time -f '%M KB'`),
set `--test-threads` so peak times threads stays under the suite's memory cap with headroom,
and run the suite inside that cap (`systemd-run --user --scope -p MemoryMax=<cap> -p
MemorySwapMax=0`). A later test that starts more children then fails loudly instead of taking
the desktop down.

```make
# One contract-test child peaks at about 1 GB; 6 of them fit the 8G suite cap.
TEST_THREADS := 6
test:
	cargo test --release -- --test-threads=$(TEST_THREADS)
	script -qec 'cargo test -- --test-threads=$(TEST_THREADS)' /dev/null </dev/null
```

## Compare serialized output as text, not by parsing it back

**Applies:** rust · **Caught by:** none (a person reading the written file) · **Recorded cases:** 1

A test that writes with a library and checks the result by parsing it back with the same
library proves only that the library agrees with itself. Serde-based formats carry private
encodings for types serde's data model lacks, and their own parser accepts them: `toml` 0.8
writes a bare `toml::Value::Datetime` through `Display` as
`{ "$__toml_private_datetime" = "2026-10-20" }` and reads that inline table straight back as a
date. Such a file passes a parsed comparison and a typed `Deserialize` (even with
`deny_unknown_fields`), and is still wrong for every person and every other tool that opens it.
For output a person or another program reads, assert on the text, and render a datetime with
`Datetime`'s own `Display` (or edit through `toml_edit`), never through `Value`'s.

```rust
// BAD
let line = format!("expires = {}", value); // value: toml::Value::Datetime
```

```rust
use toml::Value;

/// A value as TOML text; a bare datetime through `Value`'s `Display` would
/// come out as serde's private table.
pub fn toml_text(v: &Value) -> String {
    match v {
        Value::Datetime(dt) => dt.to_string(),
        Value::Array(a) => format!("[{}]", a.iter().map(toml_text).collect::<Vec<_>>().join(", ")),
        other => other.to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_date_is_written_as_a_date() {
        let date = Value::Datetime("2026-10-20".parse().unwrap());
        assert_eq!(toml_text(&date), "2026-10-20");
        // The trap: Display writes the private table, and the parser takes it back.
        let raw = format!("expires = {date}");
        assert!(raw.contains("$__toml_private_datetime"), "{raw}");
        let back: toml::Table = toml::from_str(&raw).unwrap();
        assert!(back["expires"].is_datetime());
    }
}
```

## Assert a user-facing message by the phrase the user reads

**Applies:** general · **Recorded cases:** 2

A test that checks an error message with `contains("--flag")` passes on a
message that is broken everywhere else. Assert the phrase a person reads,
across the places where the source splits the literal (`\` continuations,
`concat!`, `format!` pieces), so a damaged join fails the test.

```rust
// BAD: passes whatever surrounds the keyword
// assert!(err.contains("--new-category"));
```

```rust
// GOOD: the phrase spans the join in the source literal
fn refusal(name: &str) -> String {
    format!(
        "new category '{name}' - re-run with --new-category to \
         create it"
    )
}

fn main() {
    let err = refusal("bough_product");
    assert!(err.contains("--new-category to create it"), "{err}");
}
```

## A test that writes through the app's temp folder leaves the folder: register the app's exit sweep in the test build

**Applies:** general · **Caught by:** a listing of the folder's parent before and after a test run · **Recorded cases:** 1

An app that keeps a private folder under `$XDG_RUNTIME_DIR` or `/tmp` and sweeps it at exit
gets no sweep in its tests: the harness never runs the app's `main`. Each test removes its
own file, but the folder stays, one per test process, in the user's real
runtime directory. A `remove_dir` at the end of each test races the other tests of the same
process. Register the app's sweep with `atexit` once, in the test build only, inside the
function that makes the folder: it runs after the harness's last test.

```rust
use std::hash::{BuildHasher, RandomState};
use std::os::unix::fs::DirBuilderExt;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

static TEMP_ROOT: OnceLock<PathBuf> = OnceLock::new();

/// The app's private temp folder, made at the first call; `main` sweeps it at exit. A random
/// name, open to this user only: `create` fails on a name that exists, so a folder another user
/// made first is never taken.
pub fn temp_root() -> &'static Path {
    TEMP_ROOT.get_or_init(|| {
        #[cfg(test)]
        sweep_at_exit();
        let root = std::env::temp_dir().join(format!("app-{:x}", RandomState::new().hash_one(0)));
        std::fs::DirBuilder::new().mode(0o700).create(&root).unwrap();
        root
    })
}

pub fn sweep_temp_root() {
    let Some(root) = TEMP_ROOT.get() else {
        return; // never made
    };
    match std::fs::remove_dir_all(root) {
        Err(e) if e.kind() != std::io::ErrorKind::NotFound => eprintln!("temp sweep: {e}"),
        _ => {}
    }
}

/// The test binary sweeps the folder when it exits, as `main` does.
#[cfg(test)]
fn sweep_at_exit() {
    extern "C" fn sweep() {
        sweep_temp_root();
    }
    // SAFETY: registers a plain `extern "C" fn` that captures nothing.
    unsafe { libc::atexit(sweep) };
}

fn main() {
    std::fs::write(temp_root().join("x"), b"x").unwrap();
    sweep_temp_root();
}

#[cfg(test)]
mod tests {
    #[test]
    fn a_test_writes_a_temp_file() {
        use std::os::unix::fs::PermissionsExt;
        let root = super::temp_root();
        assert_eq!(root.metadata().unwrap().permissions().mode() & 0o777, 0o700);
        let f = root.join("x");
        std::fs::write(&f, b"x").unwrap();
        std::fs::remove_file(&f).unwrap();
        // The folder goes when the test binary exits.
    }
}
```

## Measure a cost at the rate it will run: a loop answers from the driver's cache

**Applies:** general · **Caught by:** a second run at the production rate before the decision · **Recorded cases:** 1

A cost measured back to back is the cost of the warm path: a driver that keeps its values for
a while, a page cache, a CPU cache, a connection pool all answer a tight loop from what the
previous call left behind. A sampler that will read once a second pays the cold path every
time. Time each source the way the program will call it, at its period, for long enough to
see the cold reads (seconds to a minute at 1 Hz), and take CPU time
(`CLOCK_PROCESS_CPUTIME_ID`) next to wall time: a read that sleeps on hardware and one that
burns a core look alike on a wall clock. Use the loop only to find the obviously slow
sources first.

```rust
use std::time::{Duration, Instant};

/// The worst cost of `read` called the way a sampler calls it: once per
/// `period`, not in a loop that a driver's cache answers.
fn worst_cost_at_rate(mut read: impl FnMut(), period: Duration, samples: u32) -> Duration {
    let mut worst = Duration::ZERO;
    let mut next = Instant::now();
    for _ in 0..samples {
        std::thread::sleep(next.saturating_duration_since(Instant::now()));
        let start = Instant::now();
        read();
        worst = worst.max(start.elapsed());
        next += period;
    }
    worst
}
```

## A library's one-call convenience can be its slow path: time it on the shape you will feed it

**Applies:** general · **Caught by:** a smoke run on a realistic input before the full measurement · **Recorded cases:** 1

A crate's headline call (`extract`, `test`, `read_all`) is written for the common case and may
loop over a per-item call that repeats shared work, so its cost grows with the square of the
input. A unit test on a few items never shows it. Before choosing the call, run it once on
input shaped like yours (here: thousands of files in one compressed stream) next to the
reference tool, and read the call's source when it is far behind: the crate's lower-level API
(a streaming iterator, a reader you drive) is often linear. Record which call you measured.

## A sort's comparator reads the items, never a lookup: sort small pairs collected once

**Applies:** general · **Recorded cases:** 2

`keys.sort_by(|a, b| map[a].size.cmp(&map[b].size))` looks both items up on every
comparison: n log n lookups, each a walk of a tree that no longer fits the CPU caches at
half a million entries. Collect `(key, &value)` pairs once and sort those, with a tiebreak
that makes the order total so the unstable sort is safe; compare borrowed bytes, never a
`String` built per comparison. Sorting whole entries moves each of them log n times:
sort `(key, index)` pairs and move each entry once.

```rust
// BAD: two map lookups per comparison
keys.sort_by(|a, b| map[a].size.cmp(&map[b].size));
```

```rust
use std::collections::BTreeMap;

pub struct Entry {
    pub size: u64,
}

/// Names in size order, ties by name: the comparator reads the pairs, never the map.
pub fn by_size(map: &BTreeMap<String, Entry>) -> Vec<&str> {
    let mut pairs: Vec<(&String, &Entry)> = map.iter().collect();
    pairs.sort_unstable_by(|a, b| a.1.size.cmp(&b.1.size).then_with(|| a.0.cmp(b.0)));
    pairs.into_iter().map(|(name, _)| name.as_str()).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn size_then_name() {
        let mut m = BTreeMap::new();
        m.insert("b".to_owned(), Entry { size: 1 });
        m.insert("a".to_owned(), Entry { size: 2 });
        m.insert("c".to_owned(), Entry { size: 1 });
        assert_eq!(by_size(&m), ["b", "c", "a"]);
    }
}
```

## A speed claim is an A/B: alternate the two, repeat, count the pairs each wins

**Applies:** general · **Recorded cases:** 1

One launch of each variant on a shared machine says which ran faster that once, not which is
faster: the other load, the page cache and the CPU's clock all moved between them. Before a
"faster" goes into a report or a decision, run the two alternately (ABAB, then BABA, so
neither always goes first), on the same input, after any other job on the box has ended, at
least five pairs; report the median of each, the ratio, and how many pairs each won. A ratio
that holds in every pair on a busy box still needs the quiet box for its size, not for its
direction.

## A cargo-fuzz run passes `-use_value_profile=1`: a multi-byte check gives plain coverage nothing to climb

**Applies:** rust · **Recorded cases:** 1

libFuzzer keeps an input only when it reaches new code. A check of several input bytes at once (a magic number, a
tag, `data[0] == b'P' && data[1] == b'L' && data[2] == b'T'` that the compiler may merge into one compare) reaches no
new code until every byte is right, so the fuzzer has nothing to follow. `-use_value_profile=1` turns how close each
comparison came into a feature, and the check is climbed byte by byte. Pass it after cargo-fuzz's `--`; it costs
inputs a second, so measure that on your own target. Before trusting a fuzz budget, plant a crash behind such a check
at each target's entry and see that the run finds it.

```sh
cargo fuzz run push_status -- -max_total_time=60 -timeout=30 -use_value_profile=1 -print_final_stats=1
```

## A fuzz target for one format feeds that format: a decoder chosen by magic bytes ignores the extension, and the corpus drifts

**Applies:** rust · **Caught by:** none (a planted crash the run missed) · **Recorded cases:** 1

A program that picks its decoder by the input's first bytes (a sniff, `with_guessed_format`)
makes a target's "this is a PNG" argument a no-op: libFuzzer learns the other formats' magic
from the comparisons and wanders into every decoder behind the dispatch. A target meant for one
format then spreads its time over all of them, its corpus grows to thousands of inputs, and the
slowest decoder it found sets the pace. Give each target's input its format's magic when it
lacks one (a seed that has it stays as it is), skip an input the dispatch would hand to another
decoder, and set any per-target limit inside the target, not in your own runner, so every
runner of the crate gets it. Then check the budget with a planted crash, per target.

```rust
use std::borrow::Cow;

/// The input as a file of one format: `sig` in front unless it already starts with it.
pub fn with_magic<'a>(sig: &[u8], data: &'a [u8]) -> Cow<'a, [u8]> {
    if data.starts_with(sig) {
        Cow::Borrowed(data)
    } else {
        Cow::Owned([sig, data].concat())
    }
}

#[test]
fn a_seed_keeps_its_magic_and_noise_gets_it() {
    let png = b"\x89PNG\r\n\x1a\n";
    assert!(matches!(with_magic(png, b"\x89PNG\r\n\x1a\nIHDR"), Cow::Borrowed(_)));
    assert_eq!(&*with_magic(png, b"xy"), b"\x89PNG\r\n\x1a\nxy");
}
```

## A fuzz crate outside the workspace rots after a rename: the normal lint runs `cargo check` on it

**Applies:** rust · **Caught by:** `cargo check --manifest-path fuzz/Cargo.toml --bins --locked` · **Recorded cases:** 1

`cargo fuzz init` makes a crate that is not a member of the workspace, so `cargo test
--workspace`, `cargo clippy --workspace` and the release build never compile it. A function its
targets call is renamed, everything stays green, and the targets are dead until somebody fuzzes
again, which is before a release or after a report: the worst moment to find out. Put the check
above into the recipe that lints every commit. It needs no nightly and no sanitizer, and takes
seconds, because the dependencies are built once.

## A boundary test that scans paths misses a glob import: count `use super::*` as reaching everything

**Applies:** rust · **Caught by:** the boundary test's own gate run, after a split had passed it · **Recorded cases:** 1

A test that keeps a layer apart by reading the source (no file on the data side names
`render::` or `crate::ui::`) sees only the paths written out. A file that starts `use super::*;`
reaches every item of its parent by bare name (`active_pane(...)`, `Side`), and no path scan sees
those reaches: the rule passes while the file depends on the layer it must not. Treat a glob import
of a module that holds both sides as a reach of everything there (the file counts as that side
until its imports are named), and give the scan a unit case for each way it can miss.

```rust
// BAD: the scan looks for written paths only
fn reaches_ui(src: &str) -> bool {
    src.contains("crate::app::render::") // misses `use super::*;` then `render::draw(..)` or `draw(..)`
}
```

## A value answered in place of a backend's is answered on every read path: test it where the two disagree

**Applies:** general · **Caught by:** an end-to-end test of a new feature, which first made the two values differ · **Recorded cases:** 1

A proxy that answers one property itself (the position of a group of players, not one player's)
has as many read paths as its protocol: a get, a get-as-string, a subscription. When the override
is added on one path and the others still forward to the backend, every test passes as long as
the backend's value and the override coincide, and in most states they do. Route every read path
of an overridden name through one function, and test each path in a state where the override and
the backend's own value differ.

```rust
// BAD: the override sits on one read path only
fn get(&self, name: &str) -> Value {
    self.backend.get(name) // the subscription path asks self.position() for "time-pos"
}
```

## A pty expect that takes any of several words consumes up to the last match: count every match it returns

**Applies:** rust · **Recorded cases:** 1

expectrl's `Regex` needle returns every match in what has been read (`captures_iter`), and its
default (greedy) `expect` consumes the buffer up to the rightmost of them. A test that waits for
several words in any order (`a|b|c` in a loop until each is seen) and records only `get(0)` drops
every other match of that read. Alone the program's frames come one per read and the test passes;
under load two frames arrive in one read, a word is consumed unrecorded, and the loop waits for a
match that already went by. Record them all (`seen.extend(m.matches().map(<[u8]>::to_vec))`), or
expect the words one at a time in the order the screen draws them. A `get(0)` that wants the
first match only (one header, its capture groups) is right as it is. To find such a flake,
oversubscribe (see "Flaky under load" above) and log the stream (`expectrl::session::log`): the
words in the log of a failed run show the program was right.

## A test ends every program it started in a `Drop` guard, or its failure never returns

**Applies:** general · **Recorded cases:** 1

A `Child` that goes out of scope is not killed. A test that starts a helper and panics before its `wait()` leaves the
helper running, and the helper has inherited the stdout of the tests: `cargo test | tail`, a CI step or a script that captures
the output waits for the end of that pipe, which never comes. A green run cannot show it. Wrap the child at once:

```rust
/// Ends a program of the test when that ends, also when it fails.
pub struct Ends(pub std::process::Child);

impl Drop for Ends {
    fn drop(&mut self) {
        drop(self.0.kill());
        drop(self.0.wait());
    }
}
```

Break the code once and see that the test fails and returns. In the same pass look at files a test writes one after the other
and the program sorts by time: within one tick of the kernel's clock (`CONFIG_HZ`, 1 ms at 1000) both times are equal, a tie-break hides a wrong order,
and the test fails only on a loaded machine. Write them in the order the test expects.

## Undo a mutation with a fresh mtime: cargo keeps the build of a file that looks older than it

**Applies:** rust · **Caught by:** a mutation script that checks the test is green again after each restore · **Recorded cases:** 9

Cargo decides whether a crate needs rebuilding by comparing each source file's modification time
with that of its last build output; it does not hash the contents. A mutation test that saves a
source file, mutates it, builds and runs the test, then puts the saved copy back with its
metadata (`shutil.copy2`, `cp -p`, `rsync -t`, `git stash` is fine: it writes the file anew)
restores the old mtime, which is older than the mutant's build. The next `cargo test` takes the
crate as fresh and runs the mutant's binary: a gate after the run tests code that is no longer
on disk, red or green. Restore with a plain write (`shutil.copy`, `write_text`), or `touch` the
file after the copy, and end the script with one run that must be green on the restored tree.
The same holds for any tree whose files carry old times, such as a `git archive` of an earlier tag
built into a target dir another tree already built into: a member whose name, version and
dependencies did not change looks fresh, and its other tree's build is linked. Give each such tree
a target dir of its own, or copy it with fresh mtimes (`shutil.copy`, `cp` without `-p`) and run a
no-change control first and last, each of which must pass.
The mutant's own build is the other half: a build that did not run (a wrapper refused it, a
command filtered its output) leaves the last binary in place, and the test then passes the mutant.
Check the build's exit status before running the test on a mutant.

## A mutant caught by a flaky rig proves nothing: loop the rig green first

**Applies:** general · **Recorded cases:** 3

A mutant counts as caught when its test fails at the check of what the mutant broke. A
rig that fails some runs on its own fails under every mutant too, so a "caught" from it
says nothing. Loop the rig until it passes every run (ten in a row) before its mutants
run, and have the runner print the line each mutant failed at: a catch at the wrong
check, or by the harness's own timeout, then shows as one. A miss is a finding, not noise:
read why the rig passed before strengthening it. A verdict holds only for the tests as they
ran: run the mutants again after any change to a test they lean on (a shorter wait, smaller
data), and score a mutant that does not build as broken, never as caught.

## A test that parks a worker on a question answers before it asserts

**Applies:** general · **Caught by:** a mutant (the test hung instead of failing) · **Recorded cases:** 2

A test that drives a worker to a blocking question (a pause the worker waits on
until someone answers, a prompt a job thread asks) must send the answer before it
checks the question. An assert that fails first unwinds the test with the worker
still parked; when the question is a `Mutex` and `Condvar` (or anything that does
not notice the asker is gone) nothing ever answers it, and an async test then
waits forever for the runtime to shut down, which waits for that thread. The test
hangs instead of failing, and the suite's time limit is the only report. Take a
copy of the question, answer, join, then assert on the copy. A worker that can
ask at all needs more: a failed assert anywhere in the test drops the test's temp
folder while the job still runs, and the job may then ask a question the test
never planned for. Hold a guard that cancels the job when the test ends, passed
or failed, declared after the temp folder so it drops first.

```rust
// BAD: an assert before the answer; on failure the worker waits forever
let w = pause.current().unwrap();
assert!(w.offers.room_only, "{w:?}");
assert!(pause.answer(answer));
```

```rust
use std::sync::mpsc;

/// A worker that asks one question and waits for its answer.
fn ask(questions: mpsc::Sender<String>, answers: mpsc::Receiver<bool>) -> bool {
    questions.send("The rest will not fit".to_owned()).unwrap();
    answers.recv().unwrap_or(false)
}

#[test]
fn the_question_names_the_shortfall() {
    let (qtx, qrx) = mpsc::channel();
    let (atx, arx) = mpsc::channel();
    let worker = std::thread::spawn(move || ask(qtx, arx));
    let question = qrx.recv().unwrap();
    // Answer first: a failed assert below must not leave the worker parked.
    atx.send(false).unwrap();
    assert!(!worker.join().unwrap());
    assert!(question.contains("will not fit"), "{question}");
}
```

## A test of a guard against blocking bounds its own wait: run the call on a thread, receive with a timeout

**Applies:** general · **Caught by:** a mutant (the suite hung instead of failing) · **Recorded cases:** 1

Code that must not block (open a file `O_NONBLOCK` so a FIFO a list names fails at once, read with a
deadline, try a lock) has a guard whose absence turns into a wait, not a wrong value. A test that calls
it directly cannot fail when the guard goes: it waits with the code. In a file manager's checksum
verifier the open of each listed file took `O_NONBLOCK` and the file was refused unless regular; the
test listed a FIFO. Its mutant, the flag removed, hung the whole test binary, and only the `timeout`
around `cargo test` ended it: the mutant counted as caught by something outside the test, with no
message saying what. Run the guarded call on a thread, send its result over a channel and
`recv_timeout` it: the same mutant fails in seconds with the reason. The bound is a ceiling on the event
the test waits for, never a sleep standing in for it; a blocked thread left behind does not keep the
test binary from exiting.

```rust
// BAD: if the guard goes, this waits for a writer forever and the suite hangs
let r = check_list(&list_naming_a_fifo).unwrap();
```

```rust
use std::sync::mpsc;
use std::time::Duration;

/// Runs `f` on a thread; panics with `what` when it has not returned
/// within `limit` (the guard against blocking is gone).
fn returns_within<T: Send + 'static>(limit: Duration, what: &str, f: impl FnOnce() -> T + Send + 'static) -> T {
    let (tx, rx) = mpsc::channel();
    std::thread::spawn(move || {
        // An error here means the test already gave up waiting.
        if tx.send(f()).is_err() {}
    });
    rx.recv_timeout(limit).unwrap_or_else(|_| panic!("{what}"))
}

#[test]
fn a_quick_call_returns_its_value() {
    let n = returns_within(Duration::from_secs(20), "the check blocked", || 2 + 2);
    assert_eq!(n, 4);
}
```

## A test that reads an env var other tests set takes their lock

**Applies:** general · **Recorded cases:** 2

Unit tests run as threads of one process, and `std::env` belongs to the process. Tests
that set a variable serialize on a lock; a test that reads the same variable, directly or
through code that starts a child with the environment, takes that lock across all of its
reads, or it reads whichever test's value is in at that moment. A test that compares two
reads of a variable is the clearest case: each read can see a different test's value.
Better still, no test sets the variable: when the code under test can take the value as an
argument (a spawn that takes the program path), each test passes its own and the variable
never changes. A lock helps only the readers that remember to take it; a test written later
does not.

## A test writes a program it then runs through a child process, never from its own

**Applies:** general · **Recorded cases:** 3

Unit tests are threads of one process. A test that writes a script with `std::fs::write`
and then executes it races every sibling test that forks: a fork between our `open` and
`close` copies the write fd into the child (close-on-exec only closes it at the child's
exec), and while that child waits to exec, the file is open for writing, so our `execve`
of the script fails with `ETXTBSY` ("Text file busy"). The window is a few microseconds,
so it shows only on a loaded box: a package build's check, a CI runner. Write the file
from a child process instead; its fd never reaches a sibling, and it is closed when
`status()` returns.

```rust
use std::path::Path;
use std::process::Command;

/// Writes an executable script without this process ever holding its
/// write fd, so no sibling test's fork can keep it busy.
fn fake_bin(path: &Path, script: &str) {
    let status = Command::new("sh")
        .args(["-c", "printf '%s' \"$1\" > \"$2\" && chmod 755 \"$2\"", "sh", script])
        .arg(path)
        .status()
        .expect("sh");
    assert!(status.success(), "writing {} failed", path.display());
}

#[test]
fn runs_a_fake_tool() {
    use std::hash::{BuildHasher, RandomState};
    use std::os::unix::fs::DirBuilderExt;
    let dir = std::env::temp_dir().join(format!("fake-bin-{:x}", RandomState::new().hash_one(0)));
    std::fs::DirBuilder::new().mode(0o700).create(&dir).unwrap();
    let tool = dir.join("tool");
    fake_bin(&tool, "#!/bin/sh\necho hi\n");
    let out = Command::new(&tool).output().unwrap();
    assert_eq!(out.stdout, b"hi\n");
    std::fs::remove_dir_all(&dir).unwrap();
}
```

Keep one such helper per crate, where every test can reach it: a private copy per module
is a rule a later test does not find.

## A test's `--nocapture` output starts mid-line: libtest prints `test NAME ... ` first

**Applies:** general · **Recorded cases:** 2

With `--nocapture`, libtest prints `test NAME ... ` and then runs the test, so the first
line the test writes to stdout or stderr continues that line; `ok` follows on its own line.
A script that reads a result line out of a test run and anchors it at the line start
(`grep '^RESULT '`) never matches, even though the test passed and printed the line. Match
it unanchored (`grep -F 'RESULT '`), or check the pattern on a captured run's real output
before a script gates on it. The same holds for a test that runs its own binary as a child
(`--ignored --exact NAME --nocapture`) and reads a marker from the child's stdout: find the
marker anywhere in the line, and read on a thread with a deadline, so a child that never
prints fails the test instead of hanging it.

## A writer that promises to change one thing proves the rest survived: read the file back

**Applies:** general · **Caught by:** a read-back of every written copy, compared with a read before the write · **Recorded cases:** 1

A narrow writer ("set only the gain keys, leave every other tag as it is") rarely writes
only what it set. The library it calls parses the whole file and serializes all of it, and
the serializer brings its own rules: a newer format version, renamed or merged fields. A
test that checks the keys you set passes, while a field you never touched changes meaning.
Read the file before the write and after it, with your own reader, and compare what the
user cares about: every field present before is present after unless your write reported
removing it. Run that comparison on every fixture, not only the ones the feature targets.

```rust
use std::collections::BTreeMap;

/// Field -> values, as the application's own reader returns them.
pub type Record = BTreeMap<String, Vec<String>>;

/// Every field the file held before the write is still there, unless one of the write's
/// own report lines names it.
pub fn survived(before: &Record, after: &Record, reported: &[String]) -> Result<(), String> {
    for (name, values) in before {
        let named = reported.iter().any(|line| line.split_whitespace().any(|w| w == name));
        if values.iter().all(String::is_empty) || named {
            continue;
        }
        if !after.get(name).is_some_and(|v| v.iter().any(|s| !s.is_empty())) {
            return Err(format!("{name} was in the file and is gone"));
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_field_the_write_never_mentioned_must_survive() {
        let before = Record::from([("PERFORMER".to_string(), vec!["G. (guitar)".to_string()])]);
        let after = Record::new();
        assert!(survived(&before, &after, &[]).is_err());
        assert!(survived(&before, &after, &["removed PERFORMER".to_string()]).is_ok());
    }
}
```

## A manual run after `cargo test` runs the old binary: build it first

**Applies:** general · **Recorded cases:** 2

`cargo test` builds the test harnesses, not the binary target itself (unless
an integration test under `tests/` needs it). After a green `cargo test
--release`, `target/release/<bin>` is still the last `cargo build`'s, so a
rehearsal or demo run with that path exercises the code from before the
change. A stale run that fails looks like the new code failing; one that
passes proves nothing. Before running the binary by hand, `cargo build
--release` (or `cargo run --release --`), and read the output against what
the change should print, not only against "it worked".

## A test that mounts a FUSE filesystem mounts it with auto_unmount and returns after INIT: Drop never runs in a killed test

**Applies:** general · **Recorded cases:** 1

A test that serves a FUSE filesystem from its own process (`fusermount3` mounts it and
passes `/dev/fuse` back over `_FUSE_COMMFD`) and unmounts it in `Drop` leaves the mount
behind whenever the process dies first: a deadline's SIGKILL, an abort, a CI job that times
out. Each leak is a dead mount, `Transport endpoint is not connected`, that stays in the
mount table until someone runs `fusermount3 -u`. Mount with `-o auto_unmount`: fusermount3
then does not exit, it stays as a watchdog on its end of the socket and unmounts when the
test's end closes, which the kernel does on any death. So spawn it and keep its `Child`
(`status()` would wait forever), keep the socket, and in `Drop` unmount, close the socket,
then wait the child. Two traps. The watchdog unmounts only a mount that answers ENOTCONN or
ECONNABORTED (fusermount3 3.18.3), and a process killed before its server answered the
kernel's INIT leaves a mount that answers ECONNREFUSED, which the watchdog keeps: return
from the mount call only after the server sent its INIT reply. And the watchdog keeps a
mount whose server is still alive, so a busy unmount in `Drop` falls back to `-uz`.

```rust
use std::os::unix::net::UnixStream;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};

/// A test's FUSE mount: `fusermount3 -o auto_unmount` waits as `watchdog`
/// until `watch` closes, which a killed test process does too.
pub struct TestMount {
    pub mnt: PathBuf,
    pub watch: Option<UnixStream>,
    pub watchdog: Option<Child>,
}

impl Drop for TestMount {
    fn drop(&mut self) {
        let unmount = |flag: &str| {
            let r = Command::new("fusermount3").arg(flag).arg(&self.mnt).stdin(Stdio::null()).status();
            r.is_ok_and(|s| s.success())
        };
        // Busy: lazily. The watchdog leaves a mount whose server lives.
        if !unmount("-u") && !unmount("-uz") {
            eprintln!("{} is still mounted", self.mnt.display());
        }
        drop(self.watch.take());
        if let Some(mut c) = self.watchdog.take()
            && let Err(e) = c.wait()
        {
            eprintln!("fusermount3 watchdog: {e}");
        }
    }
}
```

Prove it with a test that kills: run the binary's own child test that mounts and then
blocks, SIGKILL it, and wait on the mount table's change event (POLLPRI on
`/proc/self/mountinfo`) until the mount is gone; without `auto_unmount` it must fail.

## A surviving mutant may sit on a condition that decides nothing: delete the condition, do not write a test around it

**Applies:** general · **Caught by:** a mutation run whose survivors are each read before a test is added · **Recorded cases:** 1

A mutant that survives means a missing test or a condition that cannot change the outcome,
because another condition beside it already decides every case. The second kind reads like a
safeguard and costs every later reader a proof that it matters. Before writing a test for a
survivor, ask which input makes the mutated condition the deciding one. If there is none,
remove it and run the mutants again; if you can only reach it by breaking an invariant the
code keeps elsewhere, say so in a comment or drop it. A test added "to kill the mutant"
without such an input only pins the redundancy.

## A rule a later rule can repeat is tested where the later rule does nothing

**Applies:** general · **Caught by:** a mutation run: the first rule's mutant survives a test that looks as if it covers it · **Recorded cases:** 1

When code applies rule A and then rule B to the same items, and on the test's fixture B does
what A would have done, the test passes with A deleted. "Remove every item past its age, then
remove the oldest down to the limit" is the shape: on a set far over its limit the second
step removes the old ones whether or not the first ran. An assertion that names A ("none past
its age is left") reads as coverage and is none. Give A a fixture of its own in which B has
nothing to do (a set already under its limit), and assert what A alone leaves and what it
alone takes. This is the other kind of survivor from the lesson above: there the condition
decides nothing on any input and goes; here an input exists on which it decides, and the
test never fed it.

## `cargo test -p <crate>` builds one member: a change of a shared type is gated with `--workspace`

**Applies:** rust · **Caught by:** `cargo test --workspace` (or `cargo check --workspace --all-targets`) before the commit · **Recorded cases:** 1

In a workspace, `cargo test -p core-crate` compiles that crate and what it depends on, never
the crates that depend on it. A field added to one of its public structs, a changed signature
or a new enum variant is then "green" while a struct literal or a `match` in the binary crate
no longer builds. Use `-p` to iterate; the run that decides is the workspace's, with every
target, since the literal may sit in a bench or a test helper.

```sh
cargo test -p app-core           # fast, while editing: one member
cargo test --workspace           # the gate: every member that uses what changed
```

## A test that sets the value the code should produce tests only the reader: drive it through the writer

**Applies:** general · **Caught by:** a test that starts from the input the writer reads (a status, a message) and asserts on the output the user sees · **Recorded cases:** 1

A derived field has a writer (the code that fills it from somewhere) and readers (the code
that shows it). A unit test of a reader that sets the field by hand passes whether or not
any writer exists, and a doc comment saying "stamped from the status" reads like proof that
one does. Test the path: build the input the writer reads, run the writer, and assert on
what the reader shows. When the writer lives in a loop that is hard to call (an actor, an
event handler), lift the one step into a function and test that, so the loop's only job
is to call it.

```rust
// BAD: the reader's test supplies the writer's output, so a missing writer passes
// let mut t = Track::default();
// t.bitrate = Some(987);
// assert_eq!(bitrate_text(&t), "987 kbps");
```

```rust
#[derive(Clone, Default)]
pub struct Track {
    pub bitrate: Option<u32>,
}

pub struct Status {
    pub bitrate: Option<u32>,
}

/// The writer: what the playing track carries from the live status (0 = unknown).
pub fn stamp_live(mut t: Track, status: &Status) -> Track {
    t.bitrate = status.bitrate.filter(|&b| b > 0);
    t
}

/// A reader: the text a display format shows.
pub fn bitrate_text(t: &Track) -> String {
    t.bitrate.map(|b| format!("{b} kbps")).unwrap_or_default()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_status_reaches_the_text_through_the_writer() {
        let t = stamp_live(Track::default(), &Status { bitrate: Some(987) });
        assert_eq!(bitrate_text(&t), "987 kbps");
        let t = stamp_live(t, &Status { bitrate: Some(0) });
        assert_eq!(bitrate_text(&t), "");
    }
}
```

## A fixture held in a `static` is never dropped: a temp dir it makes is left behind by every run

**Applies:** rust · **Caught by:** none (`ls` of the temp root after a few runs) · **Recorded cases:** 1

Rust runs no destructor for a `static` (`OnceLock`, `LazyLock`) when the process exits, so a
fixture built once per test process and kept there is never cleaned. A per-process name
(the pid, as parallel test binaries need) makes it worse: each run leaves one more copy.
Make the fixture inside the test's own directory, the one its `Drop` removes. If the
fixture is slow to make, start its parts at once and wait for all, instead of sharing it.

```rust
// BAD: made once per process, removed never
fn samples() -> &'static Path {
    static DIR: OnceLock<PathBuf> = OnceLock::new();
    DIR.get_or_init(|| {
        let dir = Path::new(env!("CARGO_TARGET_TMPDIR"))
            .join(format!("samples-{}", std::process::id()));
        make_samples(&dir);
        dir
    })
}
```

```rust
use std::fs;
use std::hash::{BuildHasher, RandomState};
use std::os::unix::fs::DirBuilderExt;
use std::path::PathBuf;
use std::process::{Child, Command};

/// A test's own directory, removed when the test ends; its fixtures are made inside.
struct TestDir(PathBuf);

impl TestDir {
    fn new(name: &str) -> TestDir {
        let path = std::env::temp_dir().join(format!("{name}-{:x}", RandomState::new().hash_one(0)));
        fs::DirBuilder::new().mode(0o700).create(&path).unwrap();
        TestDir(path)
    }

    /// Makes every named sample at once (here with `cp`; ffmpeg in the story), then waits.
    fn samples<const N: usize>(&self, names: [&str; N]) -> [PathBuf; N] {
        let paths = names.map(|name| self.0.join(name));
        let children: Vec<Child> = paths
            .iter()
            .map(|path| Command::new("cp").arg("/etc/hostname").arg(path).spawn().unwrap())
            .collect();
        for mut child in children {
            assert!(child.wait().unwrap().success());
        }
        paths
    }
}

impl Drop for TestDir {
    fn drop(&mut self) {
        if let Err(e) = fs::remove_dir_all(&self.0) {
            eprintln!("could not remove {}: {e}", self.0.display());
        }
    }
}

#[test]
fn the_samples_go_with_their_test() {
    let kept = {
        let dir = TestDir::new("samples");
        let [a, b] = dir.samples(["a.png", "b.png"]);
        assert!(a.is_file() && b.is_file());
        dir.0.clone()
    };
    assert!(!kept.exists());
}
```

## A test folder holding an overlay's work folder needs its own removal: `tempfile` drops the error, and `ls` hides its folders

**Applies:** rust, Linux · **Caught by:** none (`ls -a` of `/tmp`, by chance) · **Recorded cases:** 1

overlayfs leaves `work/work` of mode 000 in the work folder of every overlay it mounts, and a
user's bwrap overlay leaves it owned by that user. `tempfile::TempDir`'s drop cannot enter it,
and drops the error: the folder stays, nothing fails. A leftover count taken with `ls` does not
see it either: `tempfile` names its folders `.tmpXXXXXX`, and `ls` hides dot names. A test whose
folder ever holds an overlay's work folder gets a folder type whose drop makes every folder writable, removes the whole, and
fails the test when the removal still fails (outside a panic, so a failing test reports its
own error). Count leftovers with `ls -A`.

```rust
use std::fs;
use std::hash::{BuildHasher, RandomState};
use std::os::unix::fs::{DirBuilderExt, PermissionsExt};
use std::path::{Path, PathBuf};

/// A test folder whose drop removes it even when a folder inside has mode 000 (an overlay's
/// `work/work`), and fails the test when the removal still fails.
pub struct TestDir(PathBuf);

impl TestDir {
    pub fn new(name: &str) -> TestDir {
        let path = std::env::temp_dir().join(format!(".{name}-{:x}", RandomState::new().hash_one(0)));
        fs::DirBuilder::new().mode(0o700).create(&path).expect("a test folder");
        TestDir(path)
    }

    pub fn path(&self) -> &Path {
        &self.0
    }
}

impl Drop for TestDir {
    fn drop(&mut self) {
        let mut pending = vec![self.0.clone()];
        while let Some(folder) = pending.pop() {
            if let Err(e) = fs::set_permissions(&folder, fs::Permissions::from_mode(0o700)) {
                eprintln!("{}: {e}", folder.display());
            }
            let Ok(listing) = fs::read_dir(&folder) else {
                continue;
            };
            for entry in listing.flatten() {
                // file_type does not follow links: a link to a folder is removed, not entered.
                if entry.file_type().is_ok_and(|t| t.is_dir()) {
                    pending.push(entry.path());
                }
            }
        }
        let removed = fs::remove_dir_all(&self.0);
        if !std::thread::panicking() {
            removed.unwrap_or_else(|e| panic!("removing {}: {e}", self.0.display()));
        }
    }
}

#[test]
fn a_folder_of_mode_000_is_removed() {
    let dir = TestDir::new("lesson-overlay-work");
    let root = dir.path().to_path_buf();
    let locked = root.join("work/work");
    fs::create_dir_all(locked.join("inner")).unwrap();
    fs::set_permissions(&locked, fs::Permissions::from_mode(0o000)).unwrap();
    drop(dir);
    assert!(!root.exists(), "{} is left", root.display());
}
```

## A process a test starts through a launcher is ended from a log it writes itself, by the test's `Drop`

**Applies:** general · **Caught by:** none (`systemctl --user list-units` after the breakage runs) · **Recorded cases:** 3

A test that starts a fake through the code under test (a launcher, `systemd-run`, a terminal
the program opens) learns its pid only when the fake reports it, so it registers the pid with
its reaper after it has seen it. A test that fails first, a breakage run above all (a mutant
that starts one process more than the test expects), never registers it, and the fake lives
on in whatever the launcher put it in. Have the fake append its own pid to a log in the test's
directory as its last act before it blocks, after every file it makes there (a child the fake
started, an `mkfifo`, outlives the killed fake and writes into a directory being removed), and
end every pid in that log from the `Drop` of the type that
owns the directory, before the directory goes, checking each pid's command line still names
the fake (a reused pid is left alone). That `Drop` may run while a failed test unwinds: it
prints errors, never panics. A leaked child that inherited the test's stdout also holds the
pipe a captured run reads (`cargo test` under `subprocess.run(capture_output=True)`), which
then hangs until its timeout instead of reporting the failure: send such output to a file.

```rust
use std::fs;
use std::path::PathBuf;
use std::process::Command;

/// A test's directory. Fakes started inside append "<pid>\n" to `started.log` before they
/// block; dropping the directory ends each one that still runs this directory's fake.
struct World(PathBuf);

impl World {
    fn fake(&self) -> PathBuf {
        self.0.join("fake.sh")
    }
}

impl Drop for World {
    fn drop(&mut self) {
        let fake = self.fake().display().to_string();
        let log = fs::read_to_string(self.0.join("started.log")).unwrap_or_default();
        for pid in log.lines().filter_map(|l| l.trim().parse::<u32>().ok()) {
            let ours = fs::read(format!("/proc/{pid}/cmdline"))
                .is_ok_and(|c| String::from_utf8_lossy(&c).contains(&fake));
            if ours {
                // By the pid the fake logged, never by name.
                let status = Command::new("kill").args(["-KILL", &pid.to_string()]).status();
                if !status.is_ok_and(|s| s.success()) {
                    eprintln!("could not end fake {pid}");
                }
            }
        }
        if let Err(e) = fs::remove_dir_all(&self.0) {
            eprintln!("could not remove {}: {e}", self.0.display());
        }
    }
}

#[test]
fn a_fake_no_reaper_holds_ends_with_its_world() {
    use std::time::{Duration, Instant};
    use std::hash::{BuildHasher, RandomState};
    use std::os::unix::fs::DirBuilderExt;
    let dir = std::env::temp_dir().join(format!("world-{:x}", RandomState::new().hash_one(0)));
    fs::DirBuilder::new().mode(0o700).create(&dir).unwrap();
    let world = World(dir.clone());
    let log = dir.join("started.log");
    fs::write(
        world.fake(),
        format!(
            // The fifo first, the pid last: once the pid is logged, nothing more lands in
            // the directory (an `mkfifo` already running outlives a killed `sh`).
            "mkfifo \"$0.$$\"\necho $$ >> {}\nread x < \"$0.$$\"\n",
            log.display()
        ),
    )
    .unwrap();
    let mut child = Command::new("sh").arg(world.fake()).spawn().unwrap();
    let deadline = Instant::now() + Duration::from_secs(10);
    while !fs::read_to_string(&log).is_ok_and(|t| t.contains(&child.id().to_string())) {
        assert!(Instant::now() < deadline, "the fake never logged itself");
        std::thread::yield_now();
    }
    drop(world);
    // `wait` returns only because the drop ended it.
    assert!(!child.wait().unwrap().success());
    assert!(!dir.exists());
}
```

## A live check logs which binary it ran: an installed copy of the program answers for the new build

**Applies:** general · **Recorded cases:** 3

When the program under test is also installed, a live check that finds it
through `PATH` can run the installed one, and then passes or fails for the old
code. Set `PATH` in the command of each process the check starts, not once for
the launcher, and have the check log `command -v` and `--version` (or the
binary's path from `/proc/<pid>/exe`) from inside the process that calls it.
Read that line before the result.

```sh
# BAD: PATH given to the server only
env -i PATH="$BUILD:$PATH" tmux -L check new-session -d -s t
tmux -L check new-window -t t: -- run-the-thing

# GOOD: PATH in the window's own command, and the binary named in the log
tmux -L check new-window -t t: -- env PATH="$BUILD:$PATH" run-the-thing
command -v the-program >>"$LOG"   # inside the script the window runs
```

## A bounded fetch is not the whole set: ask the tool whether it cut something before writing "all"

**Applies:** general · **Recorded cases:** 1

A date bound, a depth, a page limit or a filter returns a smaller set that looks complete: it has a
first element, and nothing marks what is missing. Before a text or a parser relies on "the whole
history" or "every form", ask the tool itself (`git rev-parse --is-shallow-repository`, a total count
from the server, a next-page mark), or fetch once without the bound and compare the counts. For git:
`--shallow-since` stops at the first commit older than the date on each path, not at the oldest one that
is new enough, so one old commit in the middle of a history cuts off everything behind it.

## A port from a language with unbounded integers widens every product: "it cannot get that large" is an input nobody ran

**Applies:** rust · **Caught by:** none (`overflow-checks = true` in the release profile makes a wrapped one loud) · **Recorded cases:** 1

Python's integers have no size, so the original never shows where a product passes 64 bits. In the port write
`i128::from(a) * i128::from(b)`, or a test with the largest input there is. `checked_mul(..).expect("..")` only moves
the fault to the user's biggest run, and a plain `*` in a release build wraps without a word. Clamping one factor ends the
crash and changes the answer.

```rust
// BAD: right on every map but the largest
let key = score.checked_mul(noise).expect("a score under nine billion");
```

```rust
pub fn key(score: i64, noise: i64) -> i128 {
    i128::from(score) * i128::from(noise)
}
```

## A search by doubling or halving needs a test that stays true: walk the whole range once in a test

**Applies:** general · **Recorded cases:** 1

`partition_point`, `binary_search_by` and a hand-written "double, then halve" all assume that once the test is true it stays
true. The curve behind it may keep that promise only where it was tried. When the range of inputs grows, prove it again: one
test walks every value of the new range and compares. Where the curve turns, search up to the turn and look at each value after it.

```rust
// BAD: right only while `fits` never turns false again
let mut high = 1;
while !fits(high) {
    high *= 2;
}
```

```rust
/// The lowest `x` below `end` that fits; `fits` stays true up to `smooth` and may turn after it.
pub fn lowest(smooth: i32, end: i32, fits: impl Fn(i32) -> bool) -> Option<i32> {
    if !fits(smooth) {
        return (smooth + 1..end).find(|&x| fits(x));
    }
    let (mut short, mut long) = (0, smooth);
    while long - short > 1 {
        let mid = i32::midpoint(short, long);
        if fits(mid) {
            long = mid;
        } else {
            short = mid;
        }
    }
    Some(long)
}

#[test]
fn the_search_agrees_with_trying_every_value() {
    // rises to 70, then a saw
    let floor = |x: i32| if x <= 70 { x } else { 65 + x % 10 };
    for need in 1..=74 {
        let slow = (1..200).find(|&x| floor(x) >= need);
        assert_eq!(lowest(70, 200, |x| floor(x) >= need), slow, "{need}");
    }
}
```

## A rig that writes gigabytes writes them to a disk and runs under a memory cap: /tmp and /dev/shm are RAM

**Applies:** general · **Caught by:** none (the kernel's OOM killer) · **Recorded cases:** 1

A throwaway rig for a copy or an archive picks `/dev/shm` or `/tmp` because it is fast. On most desktops both are
tmpfs: every file left there is memory taken from everyone until it is removed, with no process to blame, and a
rig stopped half-way leaves its files each time. Put the files on a disk (`target/<rig>`), let the rig refuse a tmpfs by
itself (`statfs`, type `0x01021994`), start it under `systemd-run --user --scope -p MemoryMax=8G -p MemorySwapMax=0`
(tmpfs pages it writes count too), and measure what is left after its first run, not after the last.

## A copied source tree builds into its own target folder: cargo gives both trees' crates the same file names

**Applies:** rust · **Recorded cases:** 1

A mutation run copies the sources aside, breaks the copy, and points `CARGO_TARGET_DIR` at the real tree's `target/` to
save the build of the dependencies. The workspace's own crates then have the same file names from both trees, so the
broken library overwrites the good one, and the real tree's next build can link it: right tests fail in code nobody
touched. Give each copy, and each parallel lane, a target folder of its own. The first run pays for the dependencies once;
later runs keep the folder.

## `--message-format=json-render-diagnostics` leaves warnings out of the JSON: a gate that counts them counts none

**Applies:** rust · **Caught by:** the release check, red on a warning that three green gates had passed · **Recorded cases:** 1

A gate script wants both: the test binaries' paths from cargo's JSON, and readable compile errors in its log.
`json-render-diagnostics` gives that, by taking every diagnostic out of the JSON and drawing it on stderr. A counter
of `"reason": "compiler-message"` lines with level `warning` then stays at zero for ever. Count the text: lines that
start with `warning: `, without cargo's own "generated 1 warning" summary. Cargo repeats the warnings of an unchanged
crate, so a cached build shows them too. The other way is `--message-format=json` and printing `message.rendered`
yourself when the build fails.

What let it live was the self-test: it fed the parser a JSON line written by hand, in the shape the author expected. A
parser of another tool's output is tested on that tool's output: a crate with one unused import, compiled with the
gate's own flags, takes a third of a second.

## Work done as root is tested as root of a user namespace: `unshare -r` on the test binary, a folder of mode 0555

**Applies:** Linux · **Caught by:** planning tests for a helper started through sudo · **Recorded cases:** 1

In a user namespace with one mapped user, root has root's rights over the files of that user: it writes into a folder
of mode 0555, and sets setuid bits. Files of other users stay out of reach, so the test shows the way past a missing
permission bit, not past another owner. The outer half of the test makes a tempdir and runs `unshare -r <current_exe>
--exact <test name>` with the folder in a variable; the inner half sees the variable and does the work. Check that the
inner run says "1 passed": a wrong test name passes with nothing run.

The outer half opens the read-only folders again before the tempdir is dropped. A tempdir cannot empty a folder
without the write bit, says nothing, and stays in /tmp.

## Two runs of a rig that sweeps leftovers get a scratch folder each: the sweep takes a mount whose owner is not written down yet

**Applies:** general · **Caught by:** reading the other run's log · **Recorded cases:** 1

A rig that cleans up after killed runs decides by a record: this mount belongs to pid N, N is gone, remove it. Between
the mount and the write of the record there is a moment with a mount and no record. Two runs started together meet in
it.

Worse than the red row is what it says: with A and B started in the same order every time, the same one loses, and "3
of 32 against 0 of 32" reads as a proof against that build. Before believing an A/B count, look for the other run's
hand in it: grep both logs for what the sweep prints. Then give each run its own folder, or write the record before
the thing it guards.
