# Rust: async tokio

## Prove loop termination — a comment is not a proof

**Applies:** rust · **Recorded cases:** 2

A synchronous loop with no `.await` inside an async fn pins a tokio worker
thread at 100% for as long as it runs; if it never terminates, that worker is
gone and N occurrences stall the whole runtime. Every loop over
externally-influenced state needs a termination argument you can state
(bounded iterations, pigeonhole, strictly-decreasing measure) and a test at
the boundary that the argument covers.

```rust
use std::collections::HashSet;

// GOOD: termination provable, stated in the comment; length limit kept
/// `taken` holds the lowercased names already in the room.
/// Requires `max_len` > the longest suffix (`_` + digits of `taken.len() + 1`).
fn dedup_name(wanted: &str, taken: &HashSet<String>, max_len: usize) -> String {
    let fit = |suffix: &str| {
        let keep = wanted.floor_char_boundary(max_len.saturating_sub(suffix.len()));
        format!("{}{suffix}", wanted.split_at(keep).0)
    };
    let base = fit("");
    if !taken.contains(&base.to_lowercase()) {
        return base;
    }
    // Termination: only taken.len() names are taken, and the candidates below are
    // pairwise distinct (each ends in a different `_<n>`), so one of the first
    // taken.len() + 1 must be free.
    for n in 1..=taken.len() + 1 {
        let candidate = fit(&format!("_{n}"));
        if !taken.contains(&candidate.to_lowercase()) {
            return candidate;
        }
    }
    unreachable!("pigeonhole: {} taken, {} candidates", taken.len(), taken.len() + 1)
}
```

## `std::sync::Mutex` never crosses `.await`

**Applies:** rust · **Caught by:** `clippy::await_holding_lock` · **Recorded cases:** 1

A `std::sync::MutexGuard` is `!Send`, so holding one across `.await` inside
`tokio::spawn` is a compile error ("future cannot be sent between threads").
Where the future doesn't need `Send` (`current_thread` runtime, `LocalSet`,
`block_on`), it compiles and can deadlock: the task parks holding the lock
and the next task on that thread blocks the thread trying to take it. The fix
is the same either way: take the lock, copy what you need, drop the guard,
then await, and *document* the ownership assumption that makes the copy safe.

```rust
use std::sync::{Arc, Mutex};

struct Session {
    unpause_blocked_once: bool,
}

async fn ready_gate_allows_unpause(blocked_once: &mut bool) -> bool {
    let allowed = !*blocked_once;
    *blocked_once = true;
    allowed
}

async fn on_unpause(state: Arc<Mutex<Session>>) -> bool {
    // Copied out: the guard must not live across the await. This task is the
    // only writer of the flag, so the write-back cannot lose an update.
    let mut blocked_once = state.lock().unwrap().unpause_blocked_once;
    let allowed = ready_gate_allows_unpause(&mut blocked_once).await;
    state.lock().unwrap().unpause_blocked_once = blocked_once;
    allowed
}
```

## Silent drops on bounded channels are a policy

**Applies:** general · **Caught by:** `clippy::let_underscore_must_use` (for `let _ = tx.try_send(..)`) · **Recorded cases:** 2

`try_send` on a bounded mpsc drops on full. That's the right call for a
slow-client fan-out, but it is a *policy decision about which messages may
be lost*, and it interacts with disconnect logic. Write down: what drops,
what must never drop, and what eventually kills a client that stopped
draining (a write timeout, not the channel).

## Teardown symmetry: dead writer must stop the reader

**Applies:** rust · **Caught by:** `clippy::let_underscore_must_use` (swallowed send errors) · **Recorded cases:** 1

Split connections (`SplitSink`/`SplitStream`, or separate reader/writer
tasks) do not tear down together. Dropping the write half does **not** close
the read half; `try_send` to a closed channel is just an `Err` you may be
swallowing. If the writer dies (write timeout, socket error) and the reader
keeps accepting input, you get a zombie: a member that looks alive, resets
idle timeouts by talking, and can never be told anything. The writer must
cancel a shared token on *every* exit path (a drop guard), and the reader
`select!`s on it. A plain `AtomicBool` does not work: a reader parked in
`.recv().await` never re-checks it. Audit every task pair for "what happens
when only one dies?"

```rust
// GOOD: either half dying tears down both (tokio + tokio-util)
use tokio::sync::mpsc;
use tokio_util::sync::CancellationToken;

async fn write_loop(mut rx: mpsc::Receiver<String>, dead: CancellationToken) {
    // Dropping the guard cancels the token on every exit path: timeout, error, panic.
    let _dead_on_exit = dead.drop_guard();
    while let Some(_msg) = rx.recv().await {
        // write with a timeout; `return` on timeout or socket error
    }
}

async fn read_loop(mut inbound: mpsc::Receiver<String>, dead: CancellationToken) {
    loop {
        tokio::select! {
            () = dead.cancelled() => break, // writer died: stop reading too
            msg = inbound.recv() => match msg {
                Some(_m) => { /* handle */ }
                None => break,
            },
        }
    }
    // unregister the session here, so both halves and the membership die together
}

async fn session(out_rx: mpsc::Receiver<String>, in_rx: mpsc::Receiver<String>) {
    let dead = CancellationToken::new();
    let writer = tokio::spawn(write_loop(out_rx, dead.clone()));
    read_loop(in_rx, dead.clone()).await;
    dead.cancel();
    writer.abort(); // reader ended first (client hung up): stop the writer too
}
```

## Time every handshake phase

**Applies:** general · **Recorded cases:** 1

Idle/protocol timeouts usually start *after* the handshake. Everything
before (TCP accept, TLS, WebSocket upgrade, first message) needs its own
timeout, or a peer that connects and goes silent holds an fd and a spawned
task forever (slowloris). Connection-count limits enforced after
authentication don't bound pre-auth connections at all. Wrap each phase:
`tokio::time::timeout(HANDSHAKE_TIMEOUT, tls.accept(stream))`.

## Monotonic vs wall clock — and never client clocks

**Applies:** general · **Recorded cases:** 1

Three different time domains; mixing any two is a bug:
- **`Instant` (monotonic)** for extrapolation and intervals. An NTP step
  must not jump your playback position or timers.
- **Wall clock (`SystemTime`)** only for values that cross machines or
  restarts, and only as *labels*, not for arithmetic against local state.
- **Client-supplied timestamps: never.** Clock skew between machines makes
  `now - their_timestamp` meaningless. Stamp events with *your* arrival
  time; if you need network-delay compensation, use a measured RTT/2 from
  your own ping loop (this assumes a symmetric path; say so where it matters).

## A job reaches its end state before any cleanup that can hang

**Applies:** rust · **Caught by:** a fault rig whose target stops answering (a FUSE server that never replies) · **Recorded cases:** 1

A cancelled or failed job has a state the rest of the program waits on: the
UI closes its dialog on it, quit waits for every job to reach one. Cleanup
that touches the filesystem (remove the temp file, the empty folders made so
far) is a syscall on the very target that may be the reason for the cancel:
on a hung network share or a FUSE server that stopped answering, `rmdir`
sleeps in the kernel and never returns, and no timeout or cancel reaches it.
Set the end state first, then hand the cleanup to a plain thread that nothing
joins. A `spawn_blocking` nobody awaits holds the quit all the same: dropping
the runtime, as the end of `#[tokio::main]` does, waits without a limit for one
that has started; only `shutdown_timeout` or `shutdown_background` leaves it
behind. A timeout around the cleanup is no fix: the job is still pinned until
it fires, and no length is right for a dead mount.

```rust
// GOOD: the end state never waits on a syscall that may not return (tokio)
use std::path::PathBuf;
use std::sync::{Arc, Mutex};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum JobState {
    Running,
    Cancelled,
}

pub fn finish_cancelled(state: &Arc<Mutex<JobState>>, made_dirs: Vec<PathBuf>) {
    // 1. the state the UI and the quit path wait for, set first
    if let Ok(mut s) = state.lock() {
        *s = JobState::Cancelled;
    }
    // 2. the cleanup, detached: on a dead share each rmdir may block for good
    detached(move || {
        for dir in made_dirs.iter().rev() {
            // only an empty folder goes; one that fails is left where it is
            if std::fs::remove_dir(dir).is_err() {
                continue;
            }
        }
    });
}

/// Runs `work` on a thread that neither the runtime's end nor `main`'s waits for (a started
/// `spawn_blocking` would hold the first). A quit right after may cut the work short.
fn detached(work: impl FnOnce() + Send + 'static) {
    if let Err(e) = std::thread::Builder::new().spawn(work) {
        eprintln!("no thread for the cleanup, it is left undone: {e}");
    }
}

#[test]
fn the_runtime_ends_while_the_cleanup_hangs() {
    use std::sync::mpsc::channel;
    let (release, hung) = channel::<()>();
    let (tx, ended) = channel();
    std::thread::spawn(move || {
        let runtime = tokio::runtime::Runtime::new().unwrap();
        let (tell, started) = channel();
        runtime.block_on(async {
            detached(move || {
                tell.send(()).unwrap();
                assert!(hung.recv().is_err()); // a syscall that does not return
            });
        });
        started.recv().unwrap();
        drop(runtime); // as the end of `#[tokio::main]` does
        tx.send(()).unwrap();
    });
    let quit = ended.recv_timeout(std::time::Duration::from_secs(5));
    drop(release);
    assert!(quit.is_ok(), "the runtime's end waits for the cleanup");
}
```

## A `select!` branch precondition is read once: a state change after it waits for another branch

**Applies:** rust · **Caught by:** a live drive that ends a job between frames · **Recorded cases:** 1

`tokio::select! { _ = tick.tick(), if cond => ... }` evaluates `cond` once, when the
`select!` starts waiting; a branch disabled then stays disabled until some other branch
fires and the loop comes round again. A redraw ticker armed only while work is running stays
off if the last job ends between the draw and the `select!` entry, and the screen keeps
showing it as running until a key or another event wakes the loop. Make the guard also hold
while the state you drew is stale: bump a counter on every change the screen must show,
sample it before the draw, and keep the ticker armed while the counter differs.

```rust
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

/// Bumped by every job end; the loop compares it with the value it last drew.
static JOB_ENDS: AtomicU64 = AtomicU64::new(0);

async fn run_loop(mut keys: tokio::sync::mpsc::Receiver<char>, any_running: impl Fn() -> bool) {
    let mut tick = tokio::time::interval(Duration::from_millis(100));
    loop {
        let drawn_ends = JOB_ENDS.load(Ordering::Acquire);
        // draw the frame here
        // The guard is read once, now: armed while work runs, and also while
        // a job ended after the sample above, so that end gets its frame.
        let armed = any_running() || JOB_ENDS.load(Ordering::Acquire) != drawn_ends;
        tokio::select! {
            _ = tick.tick(), if armed => {}
            key = keys.recv() => {
                if key.is_none() {
                    return;
                }
            }
        }
    }
}
```

## A channel whose close means "the producer is gone" takes no strong `Sender` clone: keep a `WeakSender`

**Applies:** rust · **Caught by:** a test that drops the producer and expects `recv()` to return `None` · **Recorded cases:** 1

When a consumer reads the channel's close as a liveness signal (the input thread ends on a
dead terminal, the run loop quits on `None`), every strong `Sender` is a vote that the
producer still lives. A second component that only injects now and then (typeahead replayed
from a detach, a synthetic event) and keeps its own `Sender` clone holds the channel open
forever: the producer dies, `recv()` never returns `None`, and the loop waits on a terminal
that is gone. Keep `Sender::downgrade()` and `upgrade()` per use, so the injector sends while
the producer lives and the close still happens when it ends.

```rust
use tokio::sync::mpsc;

/// Injects into a channel whose close means "the reader is gone"; it holds
/// only a weak sender, so it never keeps that channel open.
struct Injector {
    tx: mpsc::WeakSender<char>,
}

impl Injector {
    fn new(tx: &mpsc::Sender<char>) -> Self {
        Self { tx: tx.downgrade() }
    }

    /// Queues `c` while the reader runs; false once the channel closed.
    fn inject(&self, c: char) -> bool {
        self.tx.upgrade().is_some_and(|tx| tx.try_send(c).is_ok())
    }
}

#[cfg(test)]
mod tests {
    #[tokio::test]
    async fn the_channel_still_closes_when_the_reader_ends() {
        let (reader_tx, mut rx) = tokio::sync::mpsc::channel(4);
        let injector = super::Injector::new(&reader_tx);
        assert!(injector.inject('a'));
        drop(reader_tx); // the reader thread ends
        assert_eq!(rx.recv().await, Some('a'));
        assert_eq!(rx.recv().await, None);
        assert!(!injector.inject('b'));
    }
}
```

## Prove a wait did not return by polling it once, not by sleeping and checking

**Applies:** rust · **Caught by:** none (a review against "no fixed sleeps in tests") · **Recorded cases:** 1

A test that an event is ignored (an equal value republished on a watch, a message the loop
must skip) has no event to wait on. So it often spawns the wait, sleeps a few milliseconds and
asserts `!handle.is_finished()`. On a loaded machine the spawned task may not have run at all
in that time, and a broken wait that would return still passes. Poll the wait exactly once
instead: `tokio::time::timeout(Duration::ZERO, fut)` polls `fut` before it looks at the
deadline, so `Err(Elapsed)` means the future took everything already queued and stayed
pending. Then send the real reason and let the same wait return it, so "pending" cannot be a
wait that never returns at all. Tokio's cooperative budget can make a ready future report
pending after many ready awaits in one task poll: do the single poll near the test's start or
after a yield.

```rust
// BAD: passes on a loaded box even when the wait returns on the equal value
let waiting = tokio::spawn(async move { next_change(&mut rx, 7).await });
tx.send_replace(7);
tokio::time::sleep(Duration::from_millis(50)).await;
assert!(!waiting.is_finished());
```

```rust
use tokio::sync::watch;

/// Waits for a value other than `seen` (an equal one is republished on reconnects).
pub async fn next_change(rx: &mut watch::Receiver<i64>, seen: i64) -> Option<i64> {
    loop {
        rx.changed().await.ok()?;
        let v = *rx.borrow_and_update();
        if v != seen {
            return Some(v);
        }
    }
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    #[tokio::test]
    async fn an_equal_value_is_skipped_without_a_sleep() {
        let (tx, mut rx) = tokio::sync::watch::channel(0i64);
        tx.send_replace(7); // republished: no reason to return
        let once = tokio::time::timeout(Duration::ZERO, super::next_change(&mut rx, 7)).await;
        assert!(once.is_err(), "returned on an equal value");
        assert!(!rx.has_changed().unwrap(), "the equal value was taken, not left pending");
        tx.send_replace(8); // the real reason: the same wait returns it
        assert_eq!(super::next_change(&mut rx, 7).await, Some(8));
    }
}
```

## Build a tokio timer inside the future you hand to `block_on`, never as its argument

**Applies:** rust · **Caught by:** a unit test of the bound (no lint) · **Recorded cases:** 1

Code outside the runtime (a quit path, a `Drop`, a frontend's own thread) waits with
`rt.block_on(...)`. Written as `rt.block_on(tokio::time::timeout(bound, fut))`, the argument is
evaluated first: `timeout` creates its sleep at once, on a thread that is not inside any runtime,
and panics with "there is no reactor running, must be called from the context of a Tokio 1.x
runtime". It compiles, and it works where the caller happens to be inside a runtime, so only a
test from a plain thread shows it. Put the timer inside an `async` block,
`rt.block_on(async { timeout(bound, fut).await })`: the block is polled after `block_on` has
entered the runtime, and the sleep is built there. The same holds for `sleep`, `interval` and
anything else that registers with the timer or the IO driver when it is created.

```rust
// BAD: `timeout(..)` is built before `block_on` enters the runtime: "there is no reactor running"
rt.block_on(tokio::time::timeout(bound, rx.wait_for(|&v| v >= n)))
```

```rust
use std::time::Duration;

use tokio::runtime::Runtime;
use tokio::sync::watch;

/// Wait on `rt`, from a thread outside it, for the watched value to reach `n`; `bound` at most.
pub fn wait_until(rt: &Runtime, rx: &mut watch::Receiver<u64>, n: u64, bound: Duration) -> bool {
    // Inside the async block, the timeout is built once `block_on` has entered the runtime.
    rt.block_on(async {
        tokio::time::timeout(bound, rx.wait_for(|&v| v >= n))
            .await
            .is_ok_and(|r| r.is_ok())
    })
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    #[test]
    fn the_wait_ends_at_its_bound_from_a_plain_thread() {
        let rt = tokio::runtime::Builder::new_current_thread()
            .enable_all()
            .build()
            .unwrap();
        let (tx, mut rx) = tokio::sync::watch::channel(0u64);
        assert!(!super::wait_until(&rt, &mut rx, 1, Duration::from_millis(10)));
        tx.send_replace(1);
        assert!(super::wait_until(&rt, &mut rx, 1, Duration::from_secs(5)));
    }
}
```

## A helper's answer the event loop awaits still holds the loop: take it on a channel

**Applies:** rust · **Caught by:** a drive that sends a key at the event that starts the helper and times the screen · **Recorded cases:** 2

`spawn_blocking` moves a call that can hang (a stat on a network mount) off the runtime's
workers. Awaiting its handle inside an arm of the loop's `select!` keeps the loop in that arm
until the answer comes: no key is read, no frame drawn. A `tokio::time::timeout` around the
wait bounds the stall and repeats it at every event. Do not await the handle: the helper sends
its answer on a channel the loop selects on. Keep at most one request a subject in the air (a
hung mount would otherwise take a pool thread an event), ask once more after an answer when the
event came again meanwhile, and drop an answer for a subject that has moved on. The first answer
comes on the channel too: a call made before the loop holds it before the first key. A helper
that may never return runs on a plain thread, since dropping the runtime at quit waits for a
`spawn_blocking` that has started.

```rust
// BAD: off the thread, still on the loop; the limit is the length of each freeze
Some(()) = mounts_changed.recv() => {
    let probe = tokio::task::spawn_blocking(move || device_of(&path));
    let Ok(Ok(dev)) = tokio::time::timeout(Duration::from_millis(500), probe).await else { continue };
    // ...
}
```

```rust
use std::path::{Path, PathBuf};
use tokio::sync::mpsc;

/// The stat that is not answered yet, and whether to ask again after it. Only the folder asked
/// last is known here: where the user can go back and forth between two dead mounts, keep the set
/// of all that are out, or each turn takes one more thread.
#[derive(Default)]
struct Probes {
    out: Option<PathBuf>,
    again: bool,
}

impl Probes {
    /// Whether a stat of `path` is to be started now. One already out is not
    /// doubled; it may have run before this event, so it is followed by another.
    fn ask(&mut self, path: &Path) -> bool {
        if self.out.as_deref() == Some(path) {
            self.again = true;
            return false;
        }
        self.out = Some(path.to_path_buf());
        self.again = false;
        true
    }

    /// The stat of `path` answered: (act on it, ask again). An answer for a
    /// folder that is not the one asked last is dropped.
    fn answered(&mut self, path: &Path) -> (bool, bool) {
        if self.out.as_deref() != Some(path) {
            return (false, false);
        }
        self.out = None;
        (true, std::mem::take(&mut self.again))
    }
}

fn device_of(path: &Path) -> Option<u64> {
    use std::os::unix::fs::MetadataExt;
    std::fs::metadata(path).ok().map(|m| m.dev())
}

type Answer = (PathBuf, Option<u64>);
/// `device_of`, or a test's stand-in for a dead mount.
type Stat = fn(&Path) -> Option<u64>;

fn start(probes: &mut Probes, path: &Path, stat: Stat, tx: &mpsc::UnboundedSender<Answer>) {
    if !probes.ask(path) {
        return;
    }
    let (tx, path) = (tx.clone(), path.to_path_buf());
    // Not awaited: the answer is a message the loop takes when it comes. Not `spawn_blocking`:
    // the runtime's end would wait for it.
    let helper = std::thread::Builder::new().spawn(move || {
        let dev = stat(&path);
        // The loop is gone when this fails; nobody is left to tell.
        drop(tx.send((path, dev)));
    });
    if helper.is_err() {
        probes.out = None; // no thread to be had: the next event asks again
    }
}

async fn run_loop(
    mut mounts_changed: mpsc::Receiver<()>,
    mut keys: mpsc::Receiver<char>,
    folder: PathBuf,
    stat: Stat,
) {
    let (tx, mut rx) = mpsc::unbounded_channel::<Answer>();
    let mut probes = Probes::default();
    let mut shown_dev = None; // until the first answer; keys are read meanwhile
    start(&mut probes, &folder, stat, &tx);
    loop {
        tokio::select! {
            Some(()) = mounts_changed.recv() => start(&mut probes, &folder, stat, &tx),
            Some((path, dev)) = rx.recv() => {
                let (act, again) = probes.answered(&path);
                if act && dev != shown_dev {
                    shown_dev = dev; // the first answer, or another filesystem: watch and read it
                }
                if again {
                    start(&mut probes, &folder, stat, &tx);
                }
            }
            key = keys.recv() => {
                if key.is_none() {
                    return;
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{Probes, run_loop};
    use std::path::Path;
    use tokio::sync::mpsc;

    #[test]
    fn a_dead_mount_holds_neither_the_first_key_nor_the_quit() {
        fn dead(_: &Path) -> Option<u64> {
            loop {
                std::thread::park();
            }
        }
        let (tx, ended) = std::sync::mpsc::channel();
        std::thread::spawn(move || {
            let runtime = tokio::runtime::Runtime::new().unwrap();
            let (_mounts, mounts_changed) = mpsc::channel(1);
            let (press, keys) = mpsc::channel(1);
            press.try_send('q').unwrap();
            drop(press); // the loop returns once it has read the keys to their end
            runtime.block_on(run_loop(mounts_changed, keys, "/dead".into(), dead));
            drop(runtime);
            tx.send(()).unwrap();
        });
        let quit = ended.recv_timeout(std::time::Duration::from_secs(5));
        assert!(quit.is_ok(), "no key was read, or the quit waits");
    }

    #[test]
    fn one_stat_out_and_one_more_after_a_change() {
        let (p, q) = (Path::new("/p"), Path::new("/q"));
        let mut probes = Probes::default();
        assert!(probes.ask(p));
        assert!(!probes.ask(p));
        assert_eq!(probes.answered(p), (true, true));
        assert!(probes.ask(p));
        assert!(probes.ask(q));
        assert_eq!(probes.answered(p), (false, false));
        assert_eq!(probes.answered(q), (true, false));
    }
}
```

## A zbus method that waits holds every other call: make it `async` and await a thread's answer

**Applies:** rust · **Caught by:** a test that makes a second call while the first one waits · **Recorded cases:** 1

zbus's object server spawns each incoming method call as a task on the connection's executor. With
the default `async-io` feature, that executor runs on one thread, `zbus::blocking`'s connections
included. A plain `fn` method that blocks (a channel `recv_timeout` waiting for a helper process)
keeps that thread, so every other call on the connection waits until it returns. Methods that the
owner of the state answers in microseconds hide this; the first method whose answer waits for an
outside process shows it. Make that one method `async fn`, run its wait on a thread of its own and
await the result; the others can stay plain `fn`. Keep the thread's wait bounded as the method's
was, and the number of waits too: every call starts a thread, any program on the bus can call in
a loop, and a limit on each wait is none on how many there are. A panic in the wait goes to the
caller as an error: the thread that was to answer is gone, and the caller would wait for good.

```rust
// BAD: the wait holds the thread every method call of the connection runs on
#[zbus::interface(name = "org.example.Deck1")]
impl Iface {
    fn get_monitor(&self) -> Result<Monitor, Error> {
        let (tx, rx) = std::sync::mpsc::channel();
        self.core.send(Msg::Monitor(tx))?;
        rx.recv_timeout(WAIT)? // a second call waits here too
    }
}
```

```rust
use std::future::Future;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::pin::Pin;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex, PoisonError};
use std::task::{Context, Poll, Waker};

/// As many waits run at once, each on its thread; one more is refused, and its caller told.
const MAX_WAITS: usize = 8;
static WAITS: AtomicUsize = AtomicUsize::new(0);

/// One of the `MAX_WAITS`, given back when it is dropped, by a panic too.
struct Place;

impl Place {
    fn take() -> std::io::Result<Place> {
        let more = |n| (n < MAX_WAITS).then_some(n + 1);
        match WAITS.try_update(Ordering::AcqRel, Ordering::Acquire, more) {
            Ok(_) => Ok(Place),
            Err(_) => Err(std::io::Error::other("too many calls are waiting already")),
        }
    }
}

impl Drop for Place {
    fn drop(&mut self) {
        WAITS.fetch_sub(1, Ordering::AcqRel);
    }
}

/// A value a thread of its own hands to an async method. The guard lives only inside `poll`, so
/// no lock crosses an await.
pub struct Handoff<T>(Arc<Mutex<(Option<T>, Option<Waker>)>>);

impl<T> Future for Handoff<T> {
    type Output = T;

    fn poll(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<T> {
        let mut slot = self.0.lock().unwrap_or_else(PoisonError::into_inner);
        match slot.0.take() {
            Some(value) => Poll::Ready(value),
            None => {
                slot.1 = Some(cx.waker().clone());
                Poll::Pending
            }
        }
    }
}

/// `wait` run on a thread of its own, its result awaited without holding the executor; an error if
/// it panicked. In a zbus interface the waiting method alone becomes async:
/// `async fn get_monitor(&self) -> ... { let rx = self.send(..)?;
/// off_executor(move || rx.recv_timeout(WAIT))?.await? ... }`
pub fn off_executor<T: Send + 'static>(
    wait: impl FnOnce() -> T + Send + 'static,
) -> std::io::Result<Handoff<std::io::Result<T>>> {
    let place = Place::take()?;
    let slot = Arc::new(Mutex::new((None, None::<Waker>)));
    let theirs = Arc::clone(&slot);
    std::thread::Builder::new().spawn(move || {
        let value = catch_unwind(AssertUnwindSafe(wait))
            .map_err(|_| std::io::Error::other("the wait panicked"));
        drop(place);
        let mut slot = theirs.lock().unwrap_or_else(PoisonError::into_inner);
        slot.0 = Some(value);
        if let Some(waker) = slot.1.take() {
            waker.wake();
        }
    })?;
    Ok(Handoff(slot))
}

#[cfg(test)]
mod tests {
    use super::{MAX_WAITS, off_executor};
    use std::sync::mpsc::channel;
    use std::time::Duration;

    #[tokio::test(flavor = "current_thread")]
    async fn a_task_awaiting_the_handoff_leaves_the_one_thread_to_the_others() {
        let (tx, rx) = channel::<u32>();
        let slow = tokio::spawn(async move {
            off_executor(move || rx.recv_timeout(Duration::from_secs(5)))
                .expect("a thread")
                .await
        });
        // One thread runs both tasks: this one is answered while `slow` waits.
        assert_eq!(tokio::spawn(async { 7 }).await.expect("the quick task"), 7);
        tx.send(42).expect("slow still waits");
        assert_eq!(slow.await.expect("the slow task").expect("no panic"), Ok(42));

        // A panic in the wait is an error for the caller, not a wait without end.
        let panics = off_executor::<()>(|| panic!("in the wait")).expect("a thread");
        let answer = tokio::time::timeout(Duration::from_secs(5), panics).await;
        assert!(answer.expect("the caller waits for good").is_err());

        // `MAX_WAITS` calls wait, the next is refused; a wait that ends gives its place back.
        let wait = |_| {
            let (tx, rx) = channel::<()>();
            (tx, off_executor(move || rx.recv().is_ok()))
        };
        let (hold, waits): (Vec<_>, Vec<_>) = (0..MAX_WAITS).map(wait).unzip();
        assert!(waits.iter().all(Result::is_ok));
        assert!(off_executor(|| ()).is_err());
        drop(hold);
        for wait in waits {
            assert!(!wait.expect("a place").await.expect("no panic"));
        }
        assert!(off_executor(|| ()).is_ok());
    }
}
```

## A test's wait for an event has a deadline that fails it: an unbounded one hangs the run and names nothing

**Applies:** rust · **Caught by:** none (a hung `cargo test`) · **Recorded cases:** 3

A test that drives an async task and waits for its output (`rx.changed().await`, `rx.recv().await`)
waits forever when the output never comes: a precondition the test did not meet, a task that died,
a message filtered away. The test does not fail; the whole `cargo test` run stops until something
outside kills it (a CI step's limit, a tool's timeout), and nothing names the wait. Wrap each such
wait in `tokio::time::timeout` with a bound far above its normal time, and fail with a message that
names what did not come. The bound is a failure, not a sleep: the test still waits on the event,
never on the clock. The same holds for a child process: `Command::output()` on a binary that may
not end (a service whose one-shot mode a bug turns into its loop) is the same unbounded wait.

```rust
// BAD: a frame that never comes hangs the whole run
loop {
    rx.changed().await.unwrap();
    if rx.borrow_and_update().at == at {
        break;
    }
}
```

```rust
use std::time::Duration;
use tokio::sync::watch;

/// Waits for the value `want`, at most `bound`; the error names what did not come.
pub async fn wait_for(
    rx: &mut watch::Receiver<u32>,
    want: u32,
    bound: Duration,
) -> Result<(), String> {
    tokio::time::timeout(bound, async {
        loop {
            rx.changed().await.map_err(|_| "the sender is gone".to_string())?;
            if *rx.borrow_and_update() == want {
                return Ok(());
            }
        }
    })
    .await
    .map_err(|_| format!("no {want} in {bound:?}"))?
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn a_value_that_never_comes_fails_in_the_bound() {
        let (tx, mut rx) = watch::channel(0u32);
        tx.send_replace(1);
        assert!(wait_for(&mut rx, 1, Duration::from_secs(5)).await.is_ok());
        let err = wait_for(&mut rx, 2, Duration::from_millis(50)).await.unwrap_err();
        assert_eq!(err, "no 2 in 50ms");
        drop(tx);
    }
}
```

## A future a library spawns cannot report a panic: note the event there, act on it on the main path

**Applies:** rust · **Caught by:** a planted fault (the old line put back) in a test that runs the real binary · **Recorded cases:** 1

Some libraries take a future from you and run it in a task they spawn: axum 0.8's
`with_graceful_shutdown(signal)` does `tokio::spawn(async move { signal.await; drop(rx) })`. A
panic in that future is caught by tokio and goes nowhere, and the unwinding drops the receiver,
which is the very event the library waits for: the server shuts down cleanly and the process
exits 0. Keep such a future to noting what happened (a `OnceLock`, a channel send); do the work
that can fail (a log line, a cleanup) after the library's call returns, on the path whose panic
reaches the exit code. Read the library's source for `spawn` before trusting a future to it.

```rust
// BAD: the panic is swallowed by the library's task; exit 0 hides it
// axum::serve(listener, app).with_graceful_shutdown(async move {
//     let name = signals().await;
//     eprintln!("{name}, stopping"); // panics on a closed terminal, unseen
// })
```

```rust
use std::io::Write;
use std::sync::{Arc, OnceLock};

/// Stands in for a library that spawns the shutdown future, as axum 0.8 does.
async fn serve_until<F>(signal: F)
where
    F: std::future::Future<Output = ()> + Send + 'static,
{
    let (tx, rx) = tokio::sync::oneshot::channel::<()>();
    tokio::spawn(async move {
        signal.await;
        drop(tx);
    });
    // Err either way: the sender went with a finished signal or with a panic.
    let stopped = rx.await;
    debug_assert!(stopped.is_err());
}

async fn run() -> Option<&'static str> {
    let caught = Arc::new(OnceLock::new());
    let note = Arc::clone(&caught);
    // GOOD: the spawned future only notes the event; nothing in it can fail.
    serve_until(async move {
        note.get_or_init(|| "SIGTERM");
    })
    .await;
    caught.get().copied()
}

/// On the main path, where a panic would reach the exit code. After a hangup
/// stderr may be a closed terminal: a failed write is dropped on purpose.
fn report(name: &str) {
    let written = writeln!(std::io::stderr(), "{name}, stopped");
    drop(written);
}

#[tokio::test]
async fn a_panic_in_the_spawned_future_still_stops_cleanly() {
    // The trap itself: this returns as if the signal had come.
    serve_until(async { panic!("lost in the library's task") }).await;
}

#[tokio::test]
async fn the_event_is_acted_on_after_the_call_returns() {
    let name = run().await;
    assert_eq!(name, Some("SIGTERM"));
    if let Some(name) = name {
        report(name);
    }
}
```

## Waiting for an event and handling it are two calls: `select!` may drop the first, never the second

**Applies:** rust, tokio · **Caught by:** a test whose own future wins every second poll · **Recorded cases:** 1

A main loop is one big `select!` whose arms do the work in their bodies: that is safe, a body is never dropped. Moved
into a library as `async fn step(&mut self)`, the whole of it becomes one future in the caller's `select!`, next to
the caller's own keys. A key then drops it at any `.await` inside a handler, with the message already taken off the
channel.

Split it: `wait(&mut self) -> Event` awaits only cancel-safe things (`recv`, `Interval::tick`, `sleep_until` on a kept
deadline) with nothing after them but the return, and `handle(&mut self, event)` is awaited alone.

Test it with a front end that is always busy: a future that is ready at every second poll stands beside `wait()`, and
a job whose results can be counted (a search with 200 hits) runs meanwhile. Every hit arrives once. With a `yield_now`
put behind the `recv` the same test must be red.

## A debug build's big futures need more than the 2 MiB stack of a test or worker thread

**Applies:** rust, tokio · **Caught by:** the first integration test of a core that had only run on the main thread · **Recorded cases:** 1

`std::thread` and tokio's workers get 2 MiB, the main thread what `ulimit -s` says, 8 MiB as a rule. Unoptimised code
gives every local of every arm its own place in the frame, and an `async fn` that awaits another holds that one's
state inside its own. A dispatcher with a hundred arms works on the main thread and dies in `#[test]`, which looks
like endless recursion.

Look first whether the depth grows (it does not, when a bigger stack helps). Then run the test's body on
`std::thread::Builder::new().stack_size(8 << 20)` with a current-thread runtime inside. `Box::pin` around the largest
futures makes the need smaller; a release build needs far less. A program that will run the code on a worker has to
know it.
