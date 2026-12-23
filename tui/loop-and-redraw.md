# Terminal user interfaces: loop and redraw

## Draw on change

**Applies:** terminal · **Caught by:** a draw counter while idle · **Recorded cases:** 4

Keep a dirty flag. Set it after every input event that can change the screen, and at a
frame rate only while something moves by itself (playback, an animation, a pending
operation). Draw once more when the motion stops, so the last state is on screen. With
nothing dirty the loop blocks until the next event. A diff renderer makes an unchanged
frame cheap to send, not cheap to build.

## A scrolling tile rewrites every cell

**Applies:** terminal · **Caught by:** bytes written to the terminal per tile, per draw (a pty, the tile alone against an empty layout; a tile that keeps the pty full shows the reader's rate a second, whatever a draw costs) · **Recorded cases:** 4

A tile whose picture shifts by a cell each frame (a waterfall, a scrolling graph) changes
every cell every frame: a diff renderer sends all of it, and with truecolor that is a
foreground and a background escape per cell. Terminals without horizontal scrolling (foot
has no DECLRMM / SL) cannot shift the cells for you. Move such a tile at a fixed speed in
pixels or columns per second, not once per frame, and draw it only when a column lands;
fewer colour levels do not help much.

## Drawing only draws

**Applies:** general · **Recorded cases:** 2

A render function reads state and produces cells. It does not change state, does not
start work, and does no I/O. Anything a key or a dialog decides is applied when it is
decided, before the next draw.

## Tick to a deadline

**Applies:** terminal · **Caught by:** a diagnostic line: draws per second against the target · **Recorded cases:** 1

Keep the instant the next frame is due and wait only until then. After a tick, move the
deadline on by exactly one period, so a late wake does not push every later frame. When
a tick is missed entirely, start over one period from now. A draw caused by input moves
the next tick to one period after it, so input adds no frames on top of the rate.

## Coalesce redraws and close every synchronized frame

**Applies:** terminal · **Caught by:** a draw counter while a child floods output · **Recorded cases:** 2

A source that can fire thousands of times a second (a child's output, file events) must
not cause a draw per event. Let its notification arm a short timer (about one frame);
the timer draws once. Keys still draw at once. Wrap each frame in synchronized output
(`ESC[?2026h` ... `ESC[?2026l`) so the terminal paints it whole, and send the closing
half again after relaying bytes you did not produce.

## Subscribe before you sample

**Applies:** general · **Caught by:** a pty test that changes state from outside and expects a redraw with zero keypresses · **Recorded cases:** 2

If the loop decides what to do from state another thread writes, it must be listening
for that state's wake signal before it reads the state; otherwise a change in between is
lost until something else wakes it. Prefer level-triggered state (re-compared on every
pass) over consumed edges. In a `biased` select a branch that is always ready starves
every branch below it: the order is part of the logic.

## Compute status at render time

**Applies:** general · **Caught by:** a test that pauses and reads the drawn status · **Recorded cases:** 1

Text that describes the current state (running, paused, elapsed, remaining) is worked
out from that state at the moment of drawing. Do not have the data loop push it: the
data loop is the thing that stops when the state changes.

## Step a held key from the last value sent

**Applies:** general · **Caught by:** a test that injects a run of repeats and then a different key, timing the second · **Recorded cases:** 2

When an action goes through a slower party (a server, a worker), a repeating key must
build on what it last asked for, kept for a short time, not on the last confirmed state.
The receiving side takes everything queued when it wakes and keeps only the last of
each run of the same setter. Show the requested value immediately and let the confirmed
one replace it.

## Long work never runs on the screen's thread

**Applies:** general · **Caught by:** a pty test that presses a key during the work and expects the screen to react · **Recorded cases:** 6

Whatever can take longer than a frame (a child process, a network call, a copy, a large
rebuild) runs off the thread that draws. One worker that takes jobs in order is enough
for most tools and keeps two jobs from fighting over the same files; the screen shows
what the worker reports. The one worker is per resource (a disk, a filesystem, a server),
not per program: a single line for everything makes work on a free, fast device wait
behind a slow one, and the user sees a waiting mark beside an idle disk. A lookup of
what the user types (does this path exist, which mount is it on) is long work too when
the path can be on a share. And work moved to a helper is still on the screen's thread
while the loop awaits its answer: a time limit on that wait bounds the freeze and repeats
it at every event. The answer comes back as a message the loop takes when it arrives.

## A stop key reaches the work in hand

**Applies:** general · **Caught by:** a test that sets the stop while a blocking step is in hand (a server that accepts and never answers) and expects the stopped outcome within a second · **Recorded cases:** 1

A stop key promises a time. A worker that reads its stop flag only between items stops
after the item in hand, and an item can block for a long time: a network call with a 30 s
timeout and retries, a child process, a loop over the files of a large album. Give every
blocking step under the key the flag: a network attempt on its own thread, waited for in
short slices; a backoff slept in the same slices; a loop over files that checks it per
file. Then say on screen which stop it was: stopped at once, or finishing a write that
must not be cut, and what a second press does.

## Memoize per-row calls that leave the process

**Applies:** general · **Caught by:** a timed scan of a large fixture · **Recorded cases:** 2

A loop over rows may make a system call per row; it must not make a call that leaves
the process per row. Name lookups (users, groups, hosts), bus calls and the like cost a
fraction of a millisecond each and a listing has tens of thousands of rows with a
handful of distinct values. Cache by key for the session. A call that differs per row
and leaves the machine (a stat on a network mount is a round trip to its server) cannot
be cached: time the serial calls, and past a small budget run the rest on a bounded pool,
the answers stored by row so the result is the serial one.

## A frame's work grows with the screen, not the data

**Applies:** general · **Recorded cases:** 2

A total a draw works out over the whole data set (the marked rows' count and size) is
worked out again every frame. Keep it beside the data with change stamps: whatever owns
the data bumps a stamp on every change, and the total is recounted only when a stamp
moved. Make the stamp impossible to skip: the data changes only through methods that
bump it. "Compute status at render time" still holds: the total is read when drawing;
only its recount is cached.
The same holds for a read: a file the draw shows is read once per (path, size, mtime), off
the drawing thread, and the draw takes its window from that copy.

## Budget a watcher's full re-reads by their own cost

**Applies:** general · **Caught by:** CPU and memory watched through a long job on a big folder · **Recorded cases:** 1

A view that re-reads its whole folder whenever the folder changed does it back to back
while a job writes there: a re-read that costs a second of CPU and a second copy of the
list starts again as soon as the last one ends. After each full re-read, hold the next
for a multiple of what this one took (9 times keeps re-reads to a tenth of the wall
time); a change seen during the hold arms a timer, so it is shown when the hold ends; a
re-read the user asks for (coming back to the program, the rescan key) is never held. A
small folder holds for milliseconds and looks as fast as before.

## A folder's own change time misses a file's mode: send attribute events to a per-name re-stat

**Applies:** general · **Caught by:** a test that changes a listed file's mode from outside and waits for the new mode on screen, with no rescan key · **Recorded cases:** 2

A file manager that keeps a listing fresh by checking the folder itself (its mtime and size against the last read)
sees names come and go, since those rewrite the directory, but never a chmod, chown or touch of a file in it:
those change the file's inode, not the folder's. inotify reports them as `IN_ATTRIB` on the folder watch, with
the file's name; sent to the folder check, they change nothing on screen, and the user learns to press the rescan
key after every `chmod *`. Send attribute events where content writes go: a re-stat of the named entries, patched
in place. A mount with no watcher (a network share, FUSE) gets no event at all; after a command the program ran
itself, re-read such a pane when its last read was cheap, and leave a big one to the rescan key, so the fix never
costs a slow share a full listing per command. What the program made itself (a folder, a copied file) it tells
the pane by name, as an entry to add: a poke to "look again" runs the same folder check and is as blind.

## A thread worker opens its own connection

**Applies:** general · **Caught by:** a test that the connection is created on the worker's thread · **Recorded cases:** 1

Moving work into a thread worker moves every resource with thread affinity with it.
Create database connections (and anything similar) inside the worker, and close them
there on error.

## A frame that sees a change stamp and must wait takes nothing: the stamp is used when the work runs

**Applies:** general · **Caught by:** a unit test that draws a frame between the worker's last write and the end of its running mark · **Recorded cases:** 1

A draw-side reaction of the form "the data's stamp moved, so redo X" often has a second condition: not while
the worker still runs, since X would then be redone per change (a list re-sorted under the cursor at every
number). The worker's end is two steps seen from the draw: its last write bumps the stamp, then its running
mark goes. A frame can fall between them. If that frame stores the stamp as seen and skips X because the worker
still runs, the next frame finds the stamp unchanged and the worker gone, and X never runs: the list keeps its
old order until something unrelated touches it. Store what X was last done with (the stamp, or the input
itself) only when X runs; while waiting, store nothing. And test exactly that interleaving: write, frame, end
of mark, frame.

## A scripted chain of the program's own actions waits for the pane and for its own jobs, not for the call to return

**Applies:** general · **Caught by:** pty tests of a chain that copies and then looks at the target · **Recorded cases:** 1

`mark *.jpg`, `copy`, `go back` as one key looks like calling three actions in a row. Each returns at once: the copy
has only been queued, the folder change has only been asked of the pane's reader. The third step then acts on the
state before the first.

What worked: run a step through the same arm that takes a key, so every outcome of an action is handled as always.
Then ask three things on each turn of the loop. No box is open. No job started since the step (ids from the counter's
next value, taken before the step) still runs. And the pane is up to date: send its reader a numbered marker behind
everything it has queued, and wait until the marker comes back. A sleep or "the listing changed" does not say that; a
folder without a change never sends one.

A chain stops on failure, so it needs to know one. Actions that say "not a folder" in the same grey line as "3 files
marked" look like a success. Give failures their own channel and make a step that should have started a job but did
not a failure too. Say why the chain stopped only after the failed job's own box is closed: the key that closes it
clears messages.

## A search over a list that still grows runs in slices of a few milliseconds on the loop, never in a thread of its own

**Applies:** general · **Caught by:** designing a filter over a tree that a thread is still reading · **Recorded cases:** 1

A search thread needs the rows too: a second copy, or a lock it holds while the screen wants to draw. On the loop the
search takes the lock for one slice, notes the index it reached and gives the loop back. Every key is answered within
a slice, whatever the size of the tree, rows the reader adds later are searched when their turn comes, and a changed
text starts over at the first row, which costs one index and the list of hits.
