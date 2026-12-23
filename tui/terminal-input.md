# Terminal user interfaces: terminal input

## One stdin reader at a time

**Applies:** terminal · **Caught by:** a pty test that starts a real editor from the TUI and types into it · **Recorded cases:** 3

Two processes or threads reading one terminal each get some of the bytes: keys go
missing and terminal replies land in the wrong program. Before the terminal is handed to
a child (editor, pager, shell, `sudo`), stop your own reader, wait until it is surely
parked, and take what it had queued. Whose those keys are depends on the child: before an
editor or a pager they belong to the screen being left, so throw them away; before a
child the user types into at once (an attached shell), keys typed behind the handover
key are the child's, so hand them over as the bytes the terminal sent. When the child
returns, drain once more before reading again. Keys the child had not read when it ended
are the next reader's, as a plain terminal hands them to the next program: a pty keeps
them only while some fd still holds its slave, so keep one open for the child's life and
read them back raw once it is reaped. Both ways, first drop what has the shape of a
terminal's answer (the block below): a colour or a window title that a program asked for
and did not read is no key, and a shell takes its text as typed. That covers what was
queued; an answer that comes later is passed on only while the child's own question is open.

```python
import re

# What a terminal sends that is no key: reports with a private mark (device, mode, kitty
# flags, the mouse), cursor position, status and sizes, and OSC, DCS and APC strings; also
# one cut off by the end of the read. The price: Shift+F3 as ESC[1;2R looks like a position,
# and Alt+], Alt+P or Alt+_ like the start of a string, which takes the keys behind it along.
ANSWER = re.compile(
    rb"\x1b\[[<-?][0-?]*[ -/]*[@-~]?"
    rb"|\x1b\[[0-9;]+(?:[Rnt]|\$y|\Z)"
    rb"|\x1b[\]P_][^\x07\x1b]*(?:\x07|\x1b\\)?"
)


def keys_only(queued: bytes) -> bytes:
    """All that was queued, in one piece: an answer split over two calls is not seen."""
    return ANSWER.sub(b"", queued)


queued = b"\x1b[24;80R\x1b]11;rgb:1818/1818/1818\x1b\\ls\x1b[1;5D\x1b[A\x1b[?62;22c\r\x1b]11;rg"
assert keys_only(queued) == b"ls\x1b[1;5D\x1b[A\r"
```

## The wait and the parser look at the same buffer

**Applies:** ratatui · **Seen on:** crossterm 0.29.0 · **Caught by:** a pty test that sends a burst of keys and counts them · **Recorded cases:** 1

If you wait with `poll(2)` on fd 0, nothing between that fd and your reads may buffer:
a `BufReader` (or `StdinLock`) drains the kernel queue and `poll` then reports nothing
while keys sit in user space. crossterm has such a buffer of its own: after every
wakeup, call `event::poll(Duration::ZERO)` / `event::read()` until it reports empty.

## Every child gets /dev/null on stdin

**Applies:** terminal · **Caught by:** a test that a child's fd 0 resolves to `/dev/null` · **Recorded cases:** 3

A child started without `stdin=` inherits the TUI's terminal. Many tools read it when
they can (ffmpeg takes key commands), which costs the TUI keystrokes and terminal
replies and can change the tty's mode under it. Pass `stdin=subprocess.DEVNULL`
(`Stdio::null()`) in the one function that starts children. A child that must prompt is
a different case: `subprocess-and-suspend.md`.

```python
# BAD: the encoder shares the TUI's keyboard
proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
```

## One startup probe, every query optional

**Applies:** terminal · **Caught by:** the sized-pty smoke run, where nothing answers · **Recorded cases:** 4

Ask the terminal everything you need once, right after taking the screen and before the
first key is read; end the batch with a query every terminal answers (DA1) so its reply
marks the end. Treat each answer as optional: a timeout means "no", never an error.
Give harnesses a switch that skips the probe. Do not let a library (an image picker, a
keyboard-enhancement check) run a query of its own later: build its state from your
answers. Fall back (half-blocks, plain keys) when an answer is missing.

## Flush pending input before a child takes the terminal

**Applies:** terminal · **Recorded cases:** 1

Whatever sits unread in the terminal's input queue when a child starts is the child's
first input: keys typed too early and replies to queries you sent. Call
`tcflush(fd, TCIFLUSH)` after stopping your reader and before starting a child that
owns the real terminal. If you relay input to a child yourself (a pty pane), forward a
reply-shaped sequence only when a query is outstanding.

## Die with the terminal

**Applies:** ratatui · **Seen on:** crossterm 0.29.0; ratatui-core 0.1.2, crossterm 0.29.0; ratatui-core 0.1.2, crossterm 0.29.0 · **Caught by:** after a pty test suite, no process of the TUI may survive (`pgrep` count zero) · **Recorded cases:** 3

SIGHUP is not guaranteed: under any `setsid`'d spawn (a sandbox, an orphaned session)
the closing pty delivers none, stdin stays readable forever and returns EOF. crossterm's
blocking `event::poll` / `event::read` then loop inside the library. Own the wait
yourself: `poll(2)` on fd 0 with a timeout; `POLLHUP | POLLERR | POLLNVAL` ends the
reader and the program; on `POLLIN` give crossterm zero-timeout calls only, or read and
parse stdin yourself. Then also subscribe to SIGWINCH (the lesson below): this reader no
longer sees resizes, and crossterm's own reader strands a key that lands with one. The rule
holds for the calls a library makes for you too: a widget or terminal method that asks the
terminal something (a cursor position, a capability) reads stdin through crossterm's
blocking path, and a terminal that hangs up inside that wait spins it the same way.

## A terminal input error ends the program

**Applies:** terminal · **Seen on:** ratatui 0.30.2, crossterm 0.29.0; ratatui-core 0.1.2, crossterm 0.29.0 · **Caught by:** a pty test that closes the pty while a child holds the terminal (the shell, the pager), or with SIGHUP ignored and nothing left to draw, and expects the TUI's normal exit status · **Recorded cases:** 3

An error from the event stream means the terminal is gone or broken. Return it and
exit; do not disable the input branch and keep the loop alive. The same holds when the
TUI takes the terminal back after a child: a failed re-entry (raw mode, the alternate
screen) found the terminal gone, so the program quits through its normal end (state
saved, exit 0), never through a panic; and nothing on the way out may write to the dead
terminal in a way that can fail again. `eprintln!` is such a write: on a hung-up
terminal stderr is that terminal, and the macro panics when the write fails. ratatui's
own `Terminal` does it from its drop (a failed `show_cursor`), so give ratatui a writer
that turns EIO and ENXIO into a silent success and a flag the loop reads.

## Subscribe to SIGWINCH in the loop

**Applies:** terminal · **Caught by:** a pty test that resizes the pty while idle and reads the next frame · **Recorded cases:** 3

A resize arrives as a signal, not as input. If your reader waits on stdin by itself,
add a SIGWINCH arm to the main loop (tokio `signal`, `signal-hook`) that redraws and
passes the new size to any child ptys. A resize is always an event that draws.

crossterm's event reader keeps a SIGWINCH watch of its own in an edge-triggered epoll.
When the signal and a key are ready in one wakeup it returns the Resize and leaves the
key bytes unread; the edge is spent, so crossterm reports nothing until the next byte,
while a level `poll(2)` on stdin reports them on every pass. A loop that owns the wait
then spins at a full core and the key, often `q`, is lost. Either never start crossterm's
reader (read fd 0 yourself, one `read(2)` per wakeup, and parse the keys you bind), or
drain crossterm before a key can land behind the signal and back off when a readable
stdin yields nothing.

## Bracketed paste while the app owns the terminal

**Applies:** terminal · **Recorded cases:** 1

Without mode 2004 a paste is indistinguishable from typing. Enable bracketed paste when
the TUI takes the terminal and disable it at every handover and at exit. Treat a paste
as text: insert one line at the cursor, ask before doing anything with several lines,
never let a pasted newline submit a field. Text fields must then handle the paste event
(crossterm reports it instead of keys).

## Parse key combos once and give protocol-dependent keys an alias

**Applies:** terminal · **Caught by:** unit tests of the combo parser · **Recorded cases:** 8

What a terminal sends for a modified key varies: a shifted letter arrives as its
upper-case char with or without a SHIFT flag; `Shift+Tab` arrives as `BackTab`; `?` is
always shifted; `Shift+Enter` and `Ctrl+Enter` equal `Enter` unless the kitty keyboard
protocol is active. Put the rules in one parser that returns a frontend-neutral key
name, treat an upper-case char as shifted, and give every binding that depends on the
protocol a second, plain key. The same goes for a key whose bytes the input library
takes for something else: in xterm-style terminals Shift+F3 is `ESC[1;2R`, the shape of
a cursor position report. And for a key with no byte of its own: Ctrl+\ ] ^ _ arrive as
the legacy bytes 0x1c to 0x1f, which crossterm reads as Ctrl+4 to Ctrl+7, so the parser
maps those back or a `ctrl-\` binding never fires. List the plain key first: menus,
help and palettes name a binding by its first key, so an alias listed second still shows
the dead one.

## Read the cell size from the window size after a zoom

**Applies:** terminal · **Recorded cases:** 1

A font zoom changes how many pixels a cell has, and a pixel-sized image (sixel) must be
re-encoded for it. The terminal cannot be asked again while keys are being read: the
reply arrives on stdin. Read `TIOCGWINSZ` instead; terminals such as foot fill in the
pixel fields. Handle it on the resize wakeup your loop actually gets (the lesson
above).

## A key promised for a line reaches it only where no outer context binds it first

**Applies:** general · **Caught by:** a drive of each key the spec names, on each surface · **Recorded cases:** 1

A program with layered key maps (a file list around a command line, a dialog around its
fields) reads a key in the outer context first, and the inner line sees only the keys the
outer one leaves. A spec that says "End takes it" for every line holds for the fields and
fails on a line under a list that already uses End, and unit tests that drive the edit
operation instead of the key never see the difference. Before a spec or a doc names a key
for a surface, look the key up in every context that surface sits in, drive each named key
there, and where an outer context holds the key, name the line's own binding for the same
operation instead of taking the outer meaning away.
