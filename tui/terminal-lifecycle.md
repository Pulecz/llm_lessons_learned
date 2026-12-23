# Terminal user interfaces: terminal lifecycle

## No any-motion mouse reports

**Applies:** ratatui · **Seen on:** crossterm 0.29.0 · **Caught by:** a diagnostic line counting draws while the pointer moves · **Recorded cases:** 2

crossterm's `EnableMouseCapture` turns on button, drag and any-motion tracking together.
If the TUI only needs clicks and the wheel, either write the modes yourself (`?1000h` for
buttons, `?1006h` for SGR coordinates, after switching every mouse mode off, since a
child may have left one on) or make sure a motion event never marks the screen dirty.

## Panic and exit reset every mode

**Applies:** ratatui · **Seen on:** ratatui 0.30.0, crossterm 0.29.0 · **Caught by:** a forced-panic test that reads what the guard wrote · **Recorded cases:** 1

`ratatui::restore()` and its panic hook undo raw mode and the alternate screen. They
know nothing about what else you or a child switched on: mouse reporting, bracketed
paste, keyboard protocol flags, focus reports, cursor shape, synchronized output. Keep
one reset sequence that switches all of them off, and write it on every exit path, the
panic hook included, with a raw `write(2)` to fd 1.

## After a child returns, repaint everything

**Applies:** ratatui · **Seen on:** ratatui 0.30.0, ratatui-core 0.1.0; probe on the same pair · **Caught by:** counting the bytes of the first draw after the resume · **Recorded cases:** 2

ratatui sends only cells that differ from the last frame it sent. Leaving and
re-entering the alternate screen (or any program painting over yours) changes the real
screen behind its back. After a child returns, either create a new `Terminal`
(`ratatui::init()` again) or clear its buffers (`terminal.clear()`), then draw. Keep a
"repaint everything" key as well.

## The panic hook ships with raw mode

**Applies:** ratatui · **Seen on:** ratatui 0.30.0 · **Caught by:** a forced-panic test · **Recorded cases:** 1

Whoever calls `enable_raw_mode` installs, in the same change, a panic hook that restores
the terminal before the message is printed. `ratatui::init()` does both; setup written
by hand does neither.

## The alternate screen takes its answers along

**Applies:** terminal · **Caught by:** a pty run that reads the output after the restore sequences · **Recorded cases:** 2

Everything drawn on the alternate screen disappears when the program leaves it. If the
run produced answers the user needs afterwards and nothing else records them, print
them to the normal screen after the UI has closed. And decide the mode before starting:
no screen when stdout is not a terminal, or under `--plain`, `--json`, `--dry-run`.

## Error output is plain off a terminal

**Applies:** terminal · **Caught by:** an integration test that runs the binary with piped stderr · **Recorded cases:** 1

Colour is for terminals. Enable it only when the stream is a tty and `NO_COLOR` is unset
or empty. Libraries that format errors (color-eyre, Rich) do not check for you. A tool
that another tool starts must be tested the way it is started: through pipes.

## Keep stderr off the screen while the TUI holds it

**Applies:** terminal · **Caught by:** a screenshot or pty snapshot after an action the backend refuses (a seek while stopped), compared with one before · **Recorded cases:** 2

Anything the process writes to a stderr that is the terminal lands where the cursor was
left, usually the bottom row, and its newline scrolls the whole screen. A diff renderer
still believes its old picture: it repaints only the cells that change, at the old places,
so the layout stays shifted, moving parts leave stairs, and mouse clicks land a row off.
While the TUI holds the terminal, point fd 2 at a log file (`dup`, `dup2`) when it is a
tty, and give it back first in the restore path that quit, a hand-over to a child and the
panic hook share. Leave a redirected stderr (`2>file`) alone. Show the messages the user
needs as notices.

The log is for the user alone: what lands on stderr can name files, addresses and tokens.
Keep it in the user's state folder (`$XDG_STATE_HOME/<app>`, else `~/.local/state/<app>`),
never under a fixed name in `/tmp`, where another user can put a file or a link first. Open
it with mode 0600 and `fchmod` it to 0600 too: the mode of `open` counts only for a file it
creates, so an older 0644 log stays readable.

Bound the log within the run, not only when it is opened: a library can print in a loop
(an audio backend that logs one error per poll), and fd 2 pointed straight at a file grows
it as fast as the disk takes it. Point fd 2 at a pipe instead; a reader thread writes the
first part of the run to the log and only counts the rest, and never stops reading, since
the writer it would block can be the audio thread. Read the log back bounded too: a
program that prints its log on exit and reads it whole loads whatever the flood left.

## Prompt only on a terminal

**Applies:** terminal · **Caught by:** a test that runs the command with stdin closed · **Recorded cases:** 1

An interactive question needs someone to answer it. Ask only when stdin is a terminal
and there is more than one possible answer. With no terminal, take the safe default
(keep everything) and say so. A bad answer asks again; it does not end the run.
