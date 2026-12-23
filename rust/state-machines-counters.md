# Rust: state machines counters

## Every counter needs a proven drain path

**Applies:** general · **Recorded cases:** 3

For every counter you increment, you must be able to point at the code path
that decrements it *and prove that path actually runs* under the real event
ordering. Counters whose drain depends on "the peer will echo this as a
change" rot silently when another code path updates the comparison baseline
first. Prefer deriving decisions from last-known-state comparison over
keeping a parallel counter at all: state that is *derived* can't leak.

## Ack every outcome, not just success

**Applies:** general · **Caught by:** none; a dropped error result: rustc `let_underscore_drop` (lints.md) · **Recorded cases:** 5

If a peer sets a flag/counter it expects you to acknowledge, you must ack on
**every** outcome: success, permission-denied, gated/blocked, no-op ("already
in that state"), and the race where your response pipeline hadn't caught up
yet. Auditing only the happy path is how "works in the demo, wedges in
production" ships. The robust shape is an ack carried on your *periodic*
outbound message (so recovery is bounded by the tick), not on the
command-response only.

```rust
// GOOD: ack rides the periodic message; any outcome recovers next tick
struct SessionState {
    /// Latest inbound ignoringOnTheFly counter not yet echoed. None = nothing to ack.
    otf_client_pending: Option<u32>,
}

fn on_inbound(st: &mut SessionState, counter: u32) {
    st.otf_client_pending = Some(counter); // every outcome, before any accept/deny logic
}

/// Called when building every periodic outbound State: acks at most one tick late.
fn outbound_ack(st: &mut SessionState) -> Option<u32> {
    st.otf_client_pending.take()
}
```

Use `Option` rather than a `0` sentinel: "nothing pending" and "the peer sent
0" are different statements (see
[never `unwrap_or(default)` on wire input](strings-and-input.md#never-unwrap_ordefault-on-wire-input)).

## Sticky attribution disables peer self-correction

**Applies:** general · **Recorded cases:** 1

If your protocol attributes state to an actor (`setBy`, `changedBy`,
`lastEditor`) and peers use that attribution to *suppress their own
reactions* ("don't correct against my own action"), then never letting the
attribution go stale is a correctness requirement. A sticky last-actor field
can permanently disable one specific peer's self-correction: an invisible,
per-user failure.

## Pace a sampler to deadlines, not `sleep(interval)`; tick its data source at a fraction of the window

**Applies:** general · **Caught by:** the median gap between stored sample timestamps against the interval asked for; each window's bytes against the process's own counters · **Recorded cases:** 2

`loop { work(); sleep(interval) }` has a period of the interval plus the work, so every cost the
sampler pays (a big process tree, a slow disk) stretches its windows and they drift against any
other clock. Sleep to fixed deadlines one interval apart instead, and when a pass overruns, start
the schedule over from now rather than firing a burst. A second periodic source the sampler drains
(a probe, a stats thread) is a second clock: at the same period and an unset phase each window gets
0, 1 or 2 of its ticks as the two jitter around each other. Run it at a fraction of the window
(a tenth here), so a window holds several ticks and is off by one at most.

```rust
use std::thread;
use std::time::{Duration, Instant};

/// Sleeps to deadlines one interval apart; a pass longer than the interval starts the schedule
/// over from now.
pub struct Pacer {
    interval: Duration,
    next: Instant,
}

impl Pacer {
    pub fn new(interval: Duration) -> Self {
        Self { interval, next: Instant::now() + interval }
    }

    pub fn wait(&mut self) {
        let now = Instant::now();
        if self.next > now {
            thread::sleep(self.next - now);
        } else {
            self.next = now;
        }
        self.next += self.interval;
    }
}

#[test]
fn a_pass_of_60_percent_keeps_the_period() {
    let interval = Duration::from_millis(20);
    let mut pacer = Pacer::new(interval);
    let t0 = Instant::now();
    for _ in 0..10 {
        thread::sleep(interval * 6 / 10);
        pacer.wait();
    }
    let took = t0.elapsed().as_secs_f64();
    assert!((took - 0.2).abs() < 0.03, "10 windows took {took:.3} s");
}
```

## A before/after check: an "after" that cannot be read is a difference, not "unchecked"

**Applies:** general · **Recorded cases:** 1

A check that compares a thing before and after an operation (a hash of the audio, a
checksum, a row count) has three answers, not two. If the "before" cannot be read, the
check has nothing to stand on: "unchecked" is honest. If the "before" was read and the
"after" cannot be, the operation destroyed what the check reads: that is a difference, the
loudest one. A `match` that folds both errors into one arm (`(Err(e), _) | (_, Err(e))`)
turns the destroyed case into "unchecked", and a gate that lets "unchecked" through then
passes exactly the output it exists to stop. Split the arms, and test the verdict as a pure
function with an `Err` on the "after" side, since the real failure may be gone by the time
the test is written.

```rust
#[derive(Debug, PartialEq)]
pub enum Verdict {
    Same,
    Differs,
    Unchecked(String),
}

/// `before` and `after` are hashes of the same content around an operation.
pub fn verdict(before: Result<String, String>, after: Result<String, String>) -> Verdict {
    match (before, after) {
        (Ok(a), Ok(b)) if a == b => Verdict::Same,
        (Ok(_), Ok(_)) => Verdict::Differs,
        // Readable before, unreadable after: the operation destroyed it.
        (Ok(_), Err(_)) => Verdict::Differs,
        (Err(why), _) => Verdict::Unchecked(why),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_after_that_cannot_be_read_differs() {
        let ok = |s: &str| Ok::<String, String>(s.to_string());
        let gone = || Err::<String, String>("no audio stream".to_string());
        assert_eq!(verdict(ok("a"), gone()), Verdict::Differs);
        assert_eq!(verdict(ok("a"), ok("a")), Verdict::Same);
        assert!(matches!(verdict(gone(), ok("a")), Verdict::Unchecked(_)));
    }
}
```

## A wait for what a worker pool brings ends when no worker is busy and none can start it: then do the work yourself

**Applies:** general · **Caught by:** a mutant that withheld the workers' resource · **Recorded cases:** 1

A consumer that waits on a condition variable for item N, which a pool of workers prepares
ahead of it, assumes some worker will get to N. That holds only while a worker is running
or can start N: the workers may all have exited (stopped, panicked), or every one may be
idle because what N needs (a spare buffer, a free slot in the window) never comes back.
Then the wait never ends. The waiting loop checks, under the same lock as the result, that
some worker is busy or one could start N, and otherwise returns "not coming" so the consumer
does N itself. A test that withholds the resource proves it ends.

```rust
use std::collections::HashMap;
use std::sync::{Condvar, Mutex};

struct State {
    done: HashMap<usize, Vec<u8>>,
    live: usize,
    idle: usize,
    spare_buffers: usize,
}

struct Pool {
    state: Mutex<State>,
    cv: Condvar,
}

impl Pool {
    /// Item `n` once a worker brought it; None when none ever will (no
    /// worker alive, or all idle and none able to start `n`).
    fn take(&self, n: usize) -> Option<Vec<u8>> {
        let mut g = self.state.lock().unwrap_or_else(|p| p.into_inner());
        loop {
            if let Some(v) = g.done.remove(&n) {
                return Some(v);
            }
            let can_start = g.spare_buffers > 0;
            if g.live == 0 || (g.idle == g.live && !can_start) {
                return None;
            }
            g = self.cv.wait(g).unwrap_or_else(|p| p.into_inner());
        }
    }
}

fn main() {
    let p = Pool {
        state: Mutex::new(State { done: HashMap::new(), live: 2, idle: 2, spare_buffers: 0 }),
        cv: Condvar::new(),
    };
    assert_eq!(p.take(0), None, "idle workers without buffers bring nothing");
}
```

## A wait-for set taken at enqueue time skips the jobs that are themselves waiting: a reorder makes a cycle

**Applies:** general · **Caught by:** an end-to-end test that reordered the queue · **Recorded cases:** 1

A queue where a new job waits for "everything running when it was queued" snapshots a
set of job ids at enqueue time. If "running" is read as "alive" (a job's state from its
start), the snapshot also holds jobs that are still waiting in the same queue. That is
harmless while the order never changes: the earlier job runs first and leaves the set.
Once the user can reorder (to the top, to the end), the later job can stand ahead of one
it waits for, while that one waits for the first in line: each waits for the other and
neither starts, with no error and no timeout. When checking the set, skip every member
that is waiting in the queue itself: a waiting job runs nothing, and the queue's own order
already decides which of the two goes first. Test the reorder against a job that waits
behind a running one, not only against an idle queue.

## A result of work that an event can make stale is stored under the lock the event takes: look and write are one step

**Applies:** general · **Recorded cases:** 1

A slow worker (a walk, a scan, a fetch) computes a number about something that can change
while it works, and an event source (a watcher, another job) marks stored numbers stale.
Two holes open. The event arrives while the worker is inside: nothing is stored yet to mark,
and the worker's number, taken before the change, is then stored as fresh. And the worker
checks "was there a change" and stores in two steps: the event fits between them. So every
running worker is told of the event (a flag per worker, set by the event), and the store
of its result reads that flag and writes the value under the same lock the event takes to
mark values stale. Then each event is either before the write (the flag is seen, the value
is stored already stale) or after it (the value is there to be marked).

## Two guards of one Mutex in one statement deadlock: a temporary guard lives to the statement's end

**Applies:** rust · **Caught by:** the test binary hanging with no output (`has been running for over 60 seconds`); reading the one statement that locks twice · **Recorded cases:** 2

A guard returned by a call and never bound to a name is a temporary, and a temporary lives
until the end of the statement it is in, not the end of the sub-expression. Two calls of an
accessor that locks, in one tuple, one `assert_eq!` or one `&&` chain, take the lock twice on
one thread: the second waits for the first, which is dropped only after the second returns.
`std::sync::Mutex` is not reentrant, so the thread waits for ever, silently: no panic, no
message, and in a test only the harness's "running for over 60 seconds". An accessor that
hides the `lock()` (`store.queue()`) makes the line look like two field reads. Lock once into
a named guard (or copy the values out in one statement) and compare after.

```rust
// BAD: both guards live to the `;`: the second lock() waits for the first for ever
assert_eq!((store.queue().busy.contains(&a), store.queue().busy.contains(&b)), (false, true));
```

```rust
use std::collections::HashSet;
use std::sync::{Mutex, MutexGuard, PoisonError};

struct Store {
    busy: Mutex<HashSet<u64>>,
}

impl Store {
    fn queue(&self) -> MutexGuard<'_, HashSet<u64>> {
        self.busy.lock().unwrap_or_else(PoisonError::into_inner)
    }

    /// One guard for both reads, dropped when this returns.
    fn both(&self, a: u64, b: u64) -> (bool, bool) {
        let queue = self.queue();
        (queue.contains(&a), queue.contains(&b))
    }
}

#[test]
fn one_guard_reads_both() {
    let store = Store { busy: Mutex::new(HashSet::from([2])) };
    assert_eq!(store.both(1, 2), (false, true));
}
```

## A worker between two locks is in no count: free workers are those started minus those with work in hand

**Applies:** general · **Caught by:** a test that asserts how many workers a load starts, looped under load · **Recorded cases:** 1

A pool that starts a worker "when work waits and nobody is free" needs the number of free
workers. Counted as a number of its own (`idle`, raised when a worker goes to sleep, lowered
when it wakes), it misses every worker that has finished its item and not yet come back to the
queue's lock: that one is neither idle nor busy, so the pool sees nobody free and starts one
worker too many. Keep one pair under the queue's lock, workers started and workers with an item
in hand, and take "free" as their difference; a worker gives its item back in the same locked
step that puts its results on the queue. The end of the work is then the same two facts: the
queue is empty and nobody has an item in hand.

## A flag stored at each step of one buffer shows its in-between values: keep the buffer's last word and store it once

**Applies:** rust · **Caught by:** an end-to-end run, once, on a busy machine; a test with a thread that reads the flag without a pause · **Recorded cases:** 1

An atomic can be read at any moment, and each store is visible the moment it is made. A
thread that walks a buffer and stores `true` at one sequence and `false` at a later one in
the same buffer publishes a state that held only inside its own loop: between two reads of
the input, the answer was never `true`. A thread that samples the flag just then acts on it,
and if nothing undoes that action, a window of microseconds becomes a state that stays.
Work out the buffer's outcome in a local (`Option<bool>`: nothing said, or the last word) and
store once, after everything the other thread must find with it is in place. It is the
sibling of the handshake in two atomics above: one atomic written twice in one step has a
state between its stores too. Test it with a source that sends many set-and-clear pairs in
one write, each round waited for by an event so that no buffer ends inside a pair, while a
thread spins on the flag: it must never read `true`. The old code fails that test every run;
no number of reruns of the whole program shows the fault twice.

```rust
use std::sync::atomic::{AtomicBool, Ordering};

/// What one chunk of input says about the flag: its last word wins, and a
/// chunk that says nothing leaves the flag alone. Stored once, so a pair
/// that opens and closes inside the chunk never shows.
pub fn publish(chunk: &[u8], wanted: &AtomicBool) {
    let mut last: Option<bool> = None;
    for &b in chunk {
        match b {
            b'<' => last = Some(true),
            b'>' => last = Some(false),
            _ => {}
        }
    }
    if let Some(v) = last {
        wanted.store(v, Ordering::Release);
    }
}

#[test]
fn a_pair_inside_one_chunk_never_shows() {
    let wanted = AtomicBool::new(false);
    publish(b"a<b>c", &wanted);
    assert!(!wanted.load(Ordering::Acquire));
    publish(b"a<b", &wanted);
    assert!(wanted.load(Ordering::Acquire));
    publish(b"plain", &wanted);
    assert!(wanted.load(Ordering::Acquire));
}
```

## Every path that can leave a worker pool idle wakes its watcher: a skip at the end is the idle edge too

**Applies:** general · **Caught by:** a suite's time budget, then a unit test that waits for the wake · **Recorded cases:** 1

A pool that wakes its watcher (a window, a waiting thread) after each finished item looks
complete, but a worker also ends work by skipping: an item already done, cancelled, or
stale. When the watcher reads "is the pool idle" while a skip still holds its item in flight,
it sees "busy"; the skip then leaves the pool idle and wakes nobody, and the watcher's next
look waits for some unrelated event. Wake on the idle edge itself (nothing queued, nothing in
flight) in every path that removes work, not only in the one that produces a result. A test
refills the queue with items already done and waits, with a timeout, for the wake.

```rust
use std::collections::{HashSet, VecDeque};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Mutex;

struct Want {
    queue: VecDeque<u32>,
    in_flight: HashSet<u32>,
}

/// One worker step. An item already done is skipped; the skip that leaves nothing queued and
/// nothing in flight wakes the watcher, as a finished item does.
fn step(want: &Mutex<Want>, done: &Mutex<HashSet<u32>>, wake: &dyn Fn()) -> bool {
    let mut w = want.lock().unwrap_or_else(|p| p.into_inner());
    let Some(id) = w.queue.pop_front() else {
        return false;
    };
    w.in_flight.insert(id);
    drop(w);
    let skip = done.lock().unwrap_or_else(|p| p.into_inner()).contains(&id);
    if !skip {
        done.lock().unwrap_or_else(|p| p.into_inner()).insert(id); // the work itself
    }
    let mut w = want.lock().unwrap_or_else(|p| p.into_inner());
    w.in_flight.remove(&id);
    let edge = w.in_flight.is_empty() && w.queue.is_empty();
    drop(w);
    if !skip || edge {
        wake();
    }
    true
}

fn main() {
    let wakes = AtomicUsize::new(0);
    let wake = || {
        wakes.fetch_add(1, Ordering::SeqCst);
    };
    let done = Mutex::new(HashSet::from([1, 2]));
    let want = Mutex::new(Want { queue: VecDeque::from([1, 2]), in_flight: HashSet::new() });
    while step(&want, &done, &wake) {}
    assert_eq!(wakes.load(Ordering::SeqCst), 1, "two skips, one wake at the idle edge");
}
```

## A batch of change events that waited is applied against the state now, not in event order: a leave and a return in one batch otherwise lose the item

**Applies:** general · **Caught by:** a release suite that undid a move at once · **Recorded cases:** 1

A watcher (inotify, a change feed, a queue of diffs) whose batches are held back while the
program's own work runs collects events from both sides of that work. One batch can then hold
an item's leaving and its coming back: a file moved out and moved back, renamed and renamed
again. Applied in event order against a model that the program's own work already updated,
the leave removes the item, and the return is skipped as "already there". The model ends
without an item that exists. Before a held batch goes into the model, settle it against the
source as it is now. Drop a "gone" whose item exists again, and an "appeared" whose item is
gone again; a rename whose new name is gone again is dropped, or becomes a "gone" when the old
name is gone too. A unit test puts both events into one batch.

```rust
use std::collections::HashSet;

#[derive(Default)]
struct Batch {
    vanished: Vec<String>,
    appeared: Vec<String>,
}

impl Batch {
    /// The batch against the source as it is now: the model ends as the source is.
    fn settle(&mut self, exists: impl Fn(&str) -> bool) {
        self.vanished.retain(|p| !exists(p));
        self.appeared.retain(|p| exists(p));
    }
}

fn apply(list: &mut Vec<String>, b: &Batch) {
    list.retain(|p| !b.vanished.contains(p));
    for p in &b.appeared {
        if !list.contains(p) {
            list.push(p.clone());
        }
    }
}

fn main() {
    let on_disk: HashSet<&str> = ["a", "c"].into();
    // the program's own undo already put "c" back into the list
    let mut list = vec!["a".to_string(), "c".to_string()];
    let mut b = Batch { vanished: vec!["c".into()], appeared: vec!["c".into()] };
    b.settle(|p| on_disk.contains(p));
    apply(&mut list, &b);
    assert_eq!(list, ["a", "c"], "c is on disk, so it stays listed");
}
```

## "Arrived since the item left" needs each item's own first sighting: a set from the last look forgets an arrival one look later

**Applies:** general · **Recorded cases:** 1

A rule of the form "X may take Y's place only if X is new" ("new" meaning it was not there when Y left) cannot
be answered from the previous look's set alone. That set answers "new since the last look". After one more look,
everything that arrived with the departure is in it, and a decision still pending is decided wrong. Keep, per
item, when it was first and last seen, and compare those: X qualifies when its first sighting is later than Y's
last. Without a sighting of both the answer is no: an unknown X counted as "seen now" would qualify as soon as Y
has left.

```rust
use std::collections::HashMap;

/// When the passes first and last saw a path (any increasing clock).
#[derive(Clone, Copy)]
struct Seen {
    first: u64,
    last: u64,
}

/// `target` may take `item`'s values only if it was first seen after `item` was last seen. A path
/// without a sighting never qualifies, on either side: write the present look into `seen` first.
fn arrived_after(seen: &HashMap<&str, Seen>, item: &str, target: &str) -> bool {
    match (seen.get(item), seen.get(target)) {
        (Some(item), Some(target)) => target.first > item.last,
        _ => false,
    }
}

#[test]
fn an_arrival_stays_an_arrival_at_later_passes() {
    let mut seen = HashMap::new();
    seen.insert("old/b", Seen { first: 1, last: 5 }); // left after the pass at 5
    seen.insert("new/b", Seen { first: 7, last: 12 }); // arrived at 7, still there at 12
    seen.insert("copy/b", Seen { first: 1, last: 12 }); // there all along
    assert!(arrived_after(&seen, "old/b", "new/b"), "still new relative to b's departure");
    assert!(!arrived_after(&seen, "old/b", "copy/b"), "the old copy never qualifies");
    assert!(!arrived_after(&seen, "never/seen", "new/b"), "an unknown item: no follow");
    assert!(!arrived_after(&seen, "old/b", "never/seen"), "an unknown target: no follow");
}
```

## A user's action is read from the event the source sends for it, never from a jump in a value the source also moves

**Applies:** general · **Recorded cases:** 1

A watcher that infers what a person did from a jump in a watched value (a player's position, a
file's size, a counter) misreads every jump the source makes on its own as the person's. Read
the action from the event the source sends for it, keep a window open from that event to the
one that ends it, and count a jump as the person's only inside the window. A jump outside it
is the source's own: log it, never act on it. Probe which events come, and in which order,
before relying on them.

```rust
// BAD: any jump past the tolerance with no seek of ours pending is taken as the user's
if (pos - old_pos).abs() > SEEK_ECHO_TOLERANCE && pending_seek.is_none() {
    send(Message::Seek { position: pos }); // a file whose clock restarts seeks the whole room
}
```

```rust
/// Where the player is in a seek, moved only by the player's own events.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum SeekWindow {
    Idle,
    Seeking { saw_pos: bool },
    /// The seek ended before its new position arrived: the next position still belongs to it.
    AfterRestart,
}

impl SeekWindow {
    fn on_seek(&mut self) {
        *self = SeekWindow::Seeking { saw_pos: false };
    }

    fn on_restart(&mut self) {
        *self = match *self {
            SeekWindow::Seeking { saw_pos: false } => SeekWindow::AfterRestart,
            _ => SeekWindow::Idle,
        };
    }

    /// True when this position change belongs to a seek the player announced.
    fn on_position(&mut self) -> bool {
        match *self {
            SeekWindow::Idle => false,
            SeekWindow::Seeking { .. } => {
                *self = SeekWindow::Seeking { saw_pos: true };
                true
            }
            SeekWindow::AfterRestart => {
                *self = SeekWindow::Idle;
                true
            }
        }
    }
}

#[derive(Debug, PartialEq, Eq)]
enum Jump {
    Progress,
    UserSeek,
    /// The source moved by itself: logged, never sent.
    SourceReset,
}

fn classify(old: f64, new: f64, in_seek: bool) -> Jump {
    if (new - old).abs() <= 1.0 {
        Jump::Progress
    } else if in_seek {
        Jump::UserSeek
    } else {
        Jump::SourceReset
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_jump_with_no_seek_event_is_the_source_s_own() {
        let mut w = SeekWindow::Idle;
        let in_seek = w.on_position();
        assert_eq!(classify(5.7, 1.06, in_seek), Jump::SourceReset);
    }

    #[test]
    fn a_jump_inside_the_window_is_the_user_s() {
        let mut w = SeekWindow::Idle;
        w.on_seek();
        let in_seek = w.on_position();
        assert_eq!(classify(10.0, 60.0, in_seek), Jump::UserSeek);
        w.on_restart();
        assert_eq!(w, SeekWindow::Idle);
    }

    #[test]
    fn a_position_after_an_empty_seek_still_belongs_to_it() {
        let mut w = SeekWindow::Idle;
        w.on_seek();
        w.on_restart();
        assert!(w.on_position());
        assert!(!w.on_position());
    }
}
```

## When an event log and a live process both tell a state, correct every way they can disagree

**Applies:** general · **Recorded cases:** 1

A record written from events says what was last heard; a live process (a lock
holder, a waiting helper, a pid) says what is true now. Code that reads both
needs a verdict for every pair, not only for the mismatch that came up first.
Write it as one `match` over (recorded, live) and test each pair. Then send
every event of the table into every state in a test: an event arriving in a
state it was not written for is how the second mismatch is made.

```rust
// BAD: one mismatch corrected, the other one blocks the queue for ever
if state == State::Held && !helper_live {
    state = State::Working;
}
```

```rust
// GOOD: a verdict for each pair, and a test that lists them
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    Held,
    Working,
    Waiting,
    Done,
}

/// `recorded` is the last event's word, `helper_live` the process's own.
pub fn settle(recorded: State, helper_live: bool) -> State {
    match (recorded, helper_live) {
        (State::Held, false) => State::Working,
        (State::Working, true) => State::Held,
        (state @ (State::Held | State::Working | State::Waiting | State::Done), _) => state,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_pair_has_its_verdict() {
        for (recorded, live, want) in [
            (State::Held, true, State::Held),
            (State::Held, false, State::Working),
            (State::Working, true, State::Held),
            (State::Working, false, State::Working),
            (State::Waiting, true, State::Waiting),
            (State::Waiting, false, State::Waiting),
            (State::Done, true, State::Done),
            (State::Done, false, State::Done),
        ] {
            assert_eq!(settle(recorded, live), want, "{recorded:?}, live {live}");
        }
    }
}
```

## An event that can come for several reasons is read with its reason

**Applies:** general · **Recorded cases:** 1

An event name says what happened, its reason field says why, and one name often
covers opposite cases: a session that starts, and a running session that only
refreshed its context. Before mapping an event to a state, list every value its
reason field can take from the source's documentation, and give each its own
arm. A reason that changes nothing keeps the state as it was; it does not set
the usual one. Then test the event in the middle of work, not only where it
normally comes.

```rust
// BAD: the name alone decides
"SessionStart" => state = State::Done,
```

```rust
// GOOD: every reason has its arm, and one of them changes nothing
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    Working,
    Done,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Source {
    Startup,
    Resume,
    Compact,
}

pub fn on_session_start(before: State, source: Source) -> State {
    match source {
        Source::Startup | Source::Resume => State::Done,
        Source::Compact => before,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_compaction_changes_nothing_and_a_start_ends_the_old_state() {
        for before in [State::Working, State::Done] {
            assert_eq!(on_session_start(before, Source::Compact), before);
            assert_eq!(on_session_start(before, Source::Startup), State::Done);
            assert_eq!(on_session_start(before, Source::Resume), State::Done);
        }
    }
}
```

## Assert what must hold where the state is made, not where it is read: a broken one lives for years and stops the program somewhere else

**Applies:** general · **Recorded cases:** 1

A structure with a rule about its members ("one per place", "no two overlap") gets that rule as an `assert!` in the one
function that adds a member. An assert at a reader far away names a symptom, and only for the input that happens to reach it.
And the script that starts many runs keeps each run's exit code: a wrapper that reports its own 0 hides the one that died.

```rust
// BAD: trusts the caller; the reader panics decades later
self.grounds.push(new);
```

```rust
pub struct Ground {
    pub place: usize,
    pub storey: i32,
}

pub fn lay(grounds: &mut Vec<Ground>, new: Ground) {
    assert!(
        grounds.iter().all(|g| (g.place, g.storey) != (new.place, new.storey)),
        "two grounds in one place: {} at storey {}",
        new.place,
        new.storey
    );
    grounds.push(new);
}
```

## An answer that starts the next job closes the old job's channel, not the new one's: compare the handle polled with the one in place

**Applies:** general · **Recorded cases:** 1

A screen holds one background job (`Option<Job>`) and polls its channel. The answer's handler may start the next job
in the same field. The poll loop then goes on with what it read from the first channel: the first worker has ended,
its channel says "disconnected", and the loop takes that for the end of the job now in the field, which it drops. Keep
a handle to the job that was polled (an `Arc` it owns) and act on its end only while the field still holds that same
job, by `Arc::ptr_eq`. Test it with the order fixed: the first channel closed before its answer is handled.

```rust
// BAD: `self.job` may be another job by now
match job.answers.try_recv() {
    Ok(answer) => self.take(answer), // starts the next job
    Err(TryRecvError::Disconnected) => self.job = None,
    Err(TryRecvError::Empty) => {}
}
```

```rust
use std::sync::Arc;
use std::sync::atomic::AtomicBool;

pub struct Job {
    pub stop: Arc<AtomicBool>,
}

/// The job whose channel closed has ended; the one in place stays when it is another.
pub fn ended(place: &mut Option<Job>, polled: &Arc<AtomicBool>) {
    if place.as_ref().is_some_and(|job| Arc::ptr_eq(&job.stop, polled)) {
        *place = None;
    }
}

#[test]
fn the_next_job_outlives_the_end_of_the_one_before() {
    let job = || Job { stop: Arc::new(AtomicBool::new(false)) };
    let first = job();
    let polled = Arc::clone(&first.stop);
    let mut place = Some(first);
    place = place.map(|_| job());
    ended(&mut place, &polled);
    assert!(place.is_some());
    let polled = place.as_ref().map(|job| Arc::clone(&job.stop));
    ended(&mut place, &polled.expect("a job"));
    assert!(place.is_none());
}
```

## A plan of several steps checks each one against the world the earlier steps leave

**Applies:** general · **Caught by:** a unit test that undoes and redoes the same job twice · **Recorded cases:** 1

A job renames `b` to `c` and gives it a mode. Its undo runs backwards: the mode at `c`, then the name. The plan may
look at the disk for both. Its redo runs forwards, and the check for the mode looks at `c` before the rename has put
anything there: "not there any more", for a job that would have worked. Keep a map of what earlier steps bring to a
path (and from where), and look there.

The dangerous half is at the run. When the rename fails, the path `c` may belong to another file, and the next step
gives that one the mode. "Is it still what the plan saw?" does not catch it: two photos have the same mode. So the
runner remembers each target that was not given out, and leaves every later step at or below it alone, with a line in
the report. Test plans both ways and twice (do, undo, redo, undo), and once with a name taken in between.

## "No progress" is measured against the best so far, never against the last look: jitter restarts the count for ever

**Applies:** general · **Recorded cases:** 2

A watchdog counts looks without progress and acts at a limit. If progress means "better than at the last look", any
value that goes back and forth is progress on every second look: the count starts again each time and the limit is
never reached. A thing that is shoved about, a queue that drains by one and fills by one, a download that stalls and
retries all look alive. Keep the best value so far, and count a look as progress only when it beats that by a step that
matters. Choose the step from the slowest honest progress there is, and test that this slowest case never trips it.
Slow progress adds up, because the best value moves only when a whole step has been made.

The best belongs to one goal. A new goal starts a new best, set back in the same place that stores the goal; else the
new way is judged by how near the thing once came to the old end, and a longer way reads as stuck from its first tick.
Whatever says "still the same goal" has to cover all of it, a counter raised at each change or a hash over everything;
length, first and last element are equal for two different routes sooner or later.

```rust
/// Distance still to go, looked at once per tick.
pub struct Watchdog {
    best: Option<i64>,
    idle_looks: u32,
}

impl Watchdog {
    const LIMIT: u32 = 30;
    /// A third of what the slowest honest walker covers in LIMIT looks.
    const STEP: i64 = 32;

    pub const fn new() -> Self {
        Self { best: None, idle_looks: 0 }
    }

    /// True when nothing real has happened for LIMIT looks.
    pub fn look(&mut self, left: i64) -> bool {
        // BAD would be `left < self.last`, with `self.last = left` on every look.
        if self.best.is_none_or(|best| left + Self::STEP <= best) {
            self.best = Some(left);
            self.idle_looks = 0;
        } else {
            self.idle_looks += 1;
        }
        self.idle_looks >= Self::LIMIT
    }
}

impl Default for Watchdog {
    fn default() -> Self {
        Self::new()
    }
}

#[test]
fn jitter_is_not_progress_and_slow_progress_is() {
    let mut shoved = Watchdog::new();
    assert!((0..100).any(|k| shoved.look(1000 + if k % 2 == 0 { 5 } else { -5 })));

    let mut slow = Watchdog::new();
    assert!((0..300).all(|k| !slow.look(1000 - 3 * k)));
}
```
