# Terminal user interfaces: testing

## A UI test reads the drawn screen

**Applies:** general · **Recorded cases:** 4

What a widget holds and what the terminal shows are two things: a column crops, markup
eats brackets, a container pushes a line off screen. A test that claims something is
visible renders a frame at a fixed size and looks for the text in it. Name the one
helper that does this in the project's rules, so "rendered" cannot be read as "the
value".

## Keep a pty tier with a real shell

**Applies:** terminal · **Recorded cases:** 4

Unit tests cover engines. Buffer snapshots cover what one frame contains. Neither sees
whether the loop wakes, whether a branch starves, or what happens when the terminal is
handed to another program and back. Keep a small tier that drives the real binary
through a pty with the real `$SHELL` and a real full-screen child, asserts on the byte
stream and on side effects, checks for surviving processes and CPU spin, and gates a
release. Keep it in the repository. The same holds for the system around the binary: a
stand-in for a system service (a namespace mount for the desktop's mounter) or for a
child program (`PAGER=cat` for less) shows only what the stand-in does; drive the real
service or program once before a release note says it works.

## A pty driver answers every startup query

**Applies:** terminal · **Caught by:** checking that the first key's effect shows on screen; a driver that loses keys shows nothing · **Recorded cases:** 1

A program may probe the terminal at start and read stdin until the last answer comes.
ratatui-image's `Picker::from_query_stdio()` writes a kitty graphics query, `ESC[c`,
`ESC[16t` and, last, `ESC[5n` as a sentinel every terminal answers (read in ratatui-image
11.0.7, `src/picker/cap_parser.rs:105` and `:134`). A pty driver that plays
the terminal answers every query it sees, the sentinel included (`ESC[0n` to `ESC[5n`, a
cell size such as `ESC[6;20;10t` to `ESC[16t`), or the probe reads the driver's first keys
as answers and eats them. The app side of the same exchange is
[One startup probe, every query optional](terminal-input.md#one-startup-probe-every-query-optional).

## Expect one contiguous run from a diff renderer

**Applies:** ratatui · **Seen on:** ratatui-core 0.1.0, crossterm 0.29.0; ratatui-core 0.1.2, crossterm 0.29.0 · **Recorded cases:** 14

ratatui writes only changed cells, with cursor moves between them. In the byte stream a
changed line arrives as one run per space-separated word, and a word is one run only
where each of its cells differs from the cell it overwrites: a letter equal to the one
below it is skipped and splits the word. A pty test must expect a single word (or a unique
run), then the next, never a phrase, and a fixture's names are picked so no cell matches
the row they replace. A colour is no exception:
crossterm writes a cell's foreground and background in one SGR (`ESC[38;5;23;49m`), so a
test that looks for a colour expects the sequence's start up to its separator
(`[38;5;23;`), never a closed `38;5;23m`. Two words that change in the same frame arrive
in the order the frame writes them, top row first, and an expect consumes the stream up to
its match: expect them in screen order, or the earlier one is already gone. For
whole-screen checks feed the stream to a terminal emulator or use a buffer test.

## A new test is proved by breaking what it guards

**Applies:** general · **Caught by:** the mutation run before the commit · **Recorded cases:** 5

A new UI test that passes shows only that its expects matched, not that they matched
because of the feature. The word it waits for can be drawn by something else (the text
being typed into a field, a note from an earlier step), or fail to arrive whole for a
reason that has nothing to do with the feature, so the test passes or fails for the wrong
reason. Before a new test lands, break the code it guards (take the change out, force the
other branch, set the setting to its other value) and run it: it must fail, at the expect
named for that outcome. A pass, or a failure at another expect, means the test is not yet
a proof: pick an event only the outcome draws. Then run the passing test ten times.

## A test reaches a menu entry through one named helper

**Applies:** general · **Caught by:** the full pty suite, run after the menu grew · **Recorded cases:** 3

A test that walks a menu by position (`End`, five Downs) writes down the menu's layout of
that day. An entry added before the target, or after it when the walk counts from the end,
moves the walk onto another entry, and the test fails for a reason unrelated to its own
feature, or acts on the wrong entry and passes. Reach an entry through one helper named
after it, so a menu change is one edit and a grep finds every caller; pick the entry by its
name where the menu takes typed text. After a menu gains entries run the whole pty suite,
not only the new feature's tests.

## Text drawn on every screen is matched by no test wait

**Applies:** general · **Caught by:** a guard test that reads the test source against every text the row can show · **Recorded cases:** 1

A row a program draws on every screen with text that changes (a hint bar's tip picked at start, a clock, a
rotating message) is in every capture a test reads. A pty expect for a word that row can hold matches it before
the text it waits for: the test passes early, or fails at random when the row's text differs run to run, and a
wait for a word to leave the screen never ends while the row shows it. Make each wait miss every text the row can
show (a word none holds, a whole word, a phrase of several words), and add a test that reads the test source and
fails on a wait one of those texts can match, so a new tip cannot bring one back; a site that cannot meet it says
why in a comment the guard reads. A driver that reads whole screens blanks the row's text but keeps a box an
overlay draws over it. A recording compared run to run pins whatever picks the text (a pid namespace for a pick
seeded by the pid).

## A screen check matches across a row break

**Applies:** general · **Caught by:** a full run of the rig after the render change · **Recorded cases:** 3

A rig that reads the emulated screen (`tmux capture-pane`, a pyte buffer) and looks for a
message in one row holds only while the message fits there. A render change that wraps a
long message onto the row above or below (a narrower pane, a longer path, a new note
joined to it) breaks every such check at once, and the check fails as if the feature had.
Match a message's words across one row break, never one row's text, and match the text
as it is drawn (a padded key chip puts two spaces between key and label). Run every
screen-reading rig in full after a change to how the screen lays text out, not only the
rig of the feature at hand. A rig run against two builds writes each one's screen to its
own file: a failure read from the other build's file is a false alarm.

## A hang-up test closes every copy of the pty master

**Applies:** general · **Caught by:** the hang-up test proved by breaking the program's hang-up handling: it must fail at its exit wait · **Recorded cases:** 1

A pty only hangs up when the last descriptor of its master closes. Open both ends
close-on-exec (`O_CLOEXEC`; `posix_openpt` has no such flag, rustix's `openpt` on Linux
takes `OpenptFlags::CLOEXEC`), or every child the test process starts inherits a copy:
the program under test itself, and in a parallel test runner the children of other tests.
A reader thread that blocks in `read` on a duplicate of the master is a copy too: give it
a stop signal it polls beside the master (a socket pair), stop and join it, then close
the master. And a test of the program's own hang-up path makes sure no other path can end
the program first: SIGHUP ignored in the child (`sh -c "trap '' HUP; exec \"$0\"" prog`,
an ignored signal stays ignored across `exec`), and nothing left to draw (wait for the
last expected frame), since a draw onto the dead terminal ends a careful program too.

## A flaky test is a bug report

**Applies:** general · **Recorded cases:** 1

When a test fails now and then on a state the code says cannot be observed, believe the
test. Find every consumer of that state, including those no human triggers, fix the
atomicity, and keep the test in its racy shape as the guard.

## UI state must be constructible without devices

**Applies:** general · **Caught by:** the first render test you try to write · **Recorded cases:** 1

Whatever the widgets read must be buildable in a test: no sound card, no network, no
real terminal. Keep handles to devices outside the state the UI draws from, or behind a
trait with an inert implementation.

## Name the one check that counts

**Applies:** general · **Recorded cases:** 1

A rule written for sessions is followed to the letter by the cheapest reading. When a
rule lists alternatives ("cells or screen", "tests or a manual run"), the cheap one is
what will be done. Write the rule with one named check and put that check in the repo,
so the right way is also the easy way.

## A recall test restarts the program

**Applies:** general · **Recorded cases:** 2

A test that a field remembers earlier input (a history, a saved filter, a last path)
proves nothing while the dialog keeps its state on reopen: the old text is there whether
the memory works or not. Quit and start the program again between the write and the
read, on the same state directory, check that the field opens empty, and only then press
the recall key.

## A driver's key outwaits the program's key gate

**Applies:** general · **Caught by:** the drive's read of the key's effect · **Recorded cases:** 5

A dialog that opens under the user's fingers often drops keys for its first moments, so a
key typed for the thing behind it cannot answer the dialog. A driver that sends a key the
instant the dialog is drawn hits that gate: the key is dropped, nothing fails, and the
drive goes on reading a screen the key never changed. Know the gates of the program
under test, wait past them before a key meant for the dialog, and read the key's effect
on screen (a `paused` word, the dialog gone) before the next step.
The same holds at the other end: a box that closes by itself when its job ends often
takes any key that lands before that close, and spends it on closing. A driver that sends
its next key the moment the job's effect is on disk loses it there; wait for the box to go,
or run the test with a progress display that has no box when the box is not its subject.
Count the gate from the read of the screen that showed the dialog, not from a guess added
to the key before it. Sending the key again until it takes is right only where a second
copy is harmless: not where the key toggles, nor where the next box closes on any key.

## A driver that waits for the end answers every question

**Applies:** general · **Caught by:** the driver's own timeout, far too late · **Recorded cases:** 2

A driver that starts a long job and waits for its end state also watches the screen for
every question the program can ask on the way (a key row with Retry and Abort, a y/n
prompt) and answers it at once, or fails at once, saving the screen. A wait that knows
only the end state and a timeout sits on the question for the whole timeout, and the
job keeps whatever it held meanwhile: a full disk stays full, a lock stays taken. A
driver reused from a run that never asked is the usual case. The end state it waits for
is text seen in a capture of the same version and command, never one carried over from
an older driver: a first run waits for the screen to go quiet and saves it, and only
then names its text. The driver's deadline sits well below the limit of whatever runs it,
so a stall ends in a saved screen within a minute or two, not at the runner's limit.
Before a big write into a scratch on a shared filesystem, know its real limit: a tmpfs
mounted `usrquota` has room in `df` that the user cannot have.

## A lone Esc gets a pause before the next key

**Applies:** terminal · **Caught by:** a pty test that timed out on its next expect, once in three full runs · **Recorded cases:** 4

A terminal sends Esc as one `ESC` byte, and most other keys (F-keys, arrows, Alt+x) as
sequences that start with `ESC`. A reader that gets `ESC` alone cannot tell Esc from the
start of a sequence; crossterm decides by whether more bytes sit in the same read. When the
next key's bytes arrive in that read, crossterm 0.29 parses `ESC ESC` as one Esc and drops
both bytes (read in crossterm 0.29.0, `src/event/sys/unix/parse.rs:77`), so the second
key's `ESC` is lost and its tail (`[21~` for F10) arrives as typed text. A pty driver that
sends Esc and another key back to back hits this only when the box is busy enough to
batch the writes. Send Esc, wait past the reader's Esc window (150 ms holds for crossterm;
mc waits about a second), then the next key; and a sync expect
before Esc must name something drawn only after the dialog closes, or it matches early.

## A test waits on its event, never on a fixed pause

**Applies:** general · **Caught by:** counting the pauses while writing a new pty test that waits on files · **Recorded cases:** 7

A fixed pause stands in for an event the test could watch: text on the screen, a file, a
line in a log or a journal. On a fast box it costs its whole length on every run; on a
loaded one it is too short and the test flakes; and the suite's time grows with each test
that copies it. Wait on the event itself, with a deadline: poll the screen or the file
every 20 to 50 ms until it holds or the deadline passes, and fail with what was seen. Keep
a pause only where no event exists, such as the gap after a lone Esc (above), and say so
in a comment. The event is a text the screen before it cannot show: a wait that the old
state also satisfies passes at once. Every part of the condition goes into the wait's own
test: a screen arrives in chunks, so a check made after the wait returns can see a later
frame than the one the wait matched. When the suite's time is measured, count its pauses and their sum too.
A wait on a file or a log while the program draws into a pty keeps reading the pty: a terminal always reads, a
test that stops reading lets the kernel's pty buffer fill, and the program then blocks on its next write, so the
file it was about to write never comes. The more the program drew before the wait, the sooner it stops.

## A notification check moves the focus off the terminal first

**Applies:** terminal · **Caught by:** a pty read of the sequence; the hand check by design · **Recorded cases:** 1

A terminal shows a desktop notification it is sent (OSC 777, OSC 99) on its own terms:
foot, by default, shows none while its window has keyboard focus
(`[desktop-notifications] inhibit-when-focused=yes`). A check that sends one and watches
the focused terminal fails while the program works. Prove the bytes in a pty (the
sequence is in the stream), and write the hand check so the focus leaves the terminal
before the event fires: a job or a command long enough to switch windows.

## A scripted recording waits on the screen after each key and compares only the frames a wait settled

**Applies:** terminal · **Caught by:** two replays of the same tape, compared frame by frame · **Recorded cases:** 2

A tape-driven recorder (VHS) saves a text frame after every command, taken as the command
returns. A frame saved right after a key races the program's redraw: one replay catches the
screen before the key's effect, the next after it, so a replay-to-replay compare fails on
timing alone. Follow each key with a wait on what the key brings (`Wait+Screen /re/`), let
pauses only pace the picture, and compare only the frames at rest, those saved after a
pause, with the figures that follow the machine masked (sizes in flight, rates, free space).
A wait's own frame is saved the instant its pattern matches, and a terminal paints a screen
top down in pieces: it can hold a box with half its lines. So a wait names the lowest line
its key changes, and is anchored when the same text is on screen before the key (a pane
title that the other pane also shows). Hold "every key has a wait before the next pause"
with a test over the tapes, so a pause never stands in for a wait. A wait
pattern on a list row must allow the cells a file manager draws before the name (an icon
glyph, a mark), or it never matches a row that is plainly there. Replay the tapes in a gate:
a recording nobody replays stops playing at the first reworded label and nobody learns of it.

## Drive a new screen in the built binary at every width it was designed at, moving its cursor

**Applies:** general · **Caught by:** a tmux drive of the release binary at the design's widths, each screen compared with its board as text · **Recorded cases:** 1

A render test is written at the size the author had in mind, with the state the author had in mind. Two faults
live outside it. A width that is a constant looks right at the width it was picked for and wastes or overflows
every other one. And a part placed under content of varying height (a rule under "the chosen item, whole") moves
when the choice moves: no single frame is wrong, the screen jumps between frames. Before a screen is called done,
drive the built binary in a real terminal (tmux on a private socket) at each width the design has a board for,
walk the cursor over items of different lengths, and compare each capture with the board row for row. What the
drive finds becomes a render test at that width and a test that a landmark's row is the same after a move.

## A picture written is not a picture shown: a check waits for its pixels on screen

**Applies:** terminal · **Caught by:** a shot kept at the step the program called shown, looked at · **Recorded cases:** 1

A TUI that draws pictures (sixel, kitty) can log that it wrote a frame with the picture, and a
check can wait on that line. The terminal still has to parse the picture and draw it after the
write: a few hundred kilobytes of sixel took foot up to 71 ms. A check that judges the picture by
the program's line, or shoots the window on it, can pass with the old cells on screen. Grab a
small patch where the picture must land until its pixels show (a test pattern's saturated
colours are easy to count), fail when they never do, and report the time as a span: from the
start of the last grab without the picture to the end of the first with it. A whole-window grab
is slow (111-144 ms at 2560x1600 through grim), so the patch keeps the span short.

## A temp folder shown on screen has digits in its name, not letters

**Applies:** ratatui · **Caught by:** a gate red once in about eight runs, the awaited word on the screen · **Recorded cases:** 1

ratatui sends only the cells that changed. When the pane's title holds a random folder name (`/tmp/.tmpKx3fQa`) and
the next frame puts text over it, a cell where both have the same letter is not sent, and the word the test waits for
arrives as `Bo_kmarks`. The name is new each run, so the failure is rare and never repeats. Name such folders with
digits only (`tempfile::Builder::new().prefix("t").rand_bytes(0)` and a counter, or digits picked by the test), and
wait for words without digits.

## After a full redraw the blanks are not sent: a pty test expects one word, never two

**Applies:** ratatui · **Caught by:** a new pty test that timed out with the awaited text on the screen · **Recorded cases:** 1

ratatui compares a frame with the one before and sends the cells that differ. After `Terminal::clear` the frame before
is all blanks, so every space of the new one is equal and skipped: `1 renamed, 1 moved` arrives as `1`, a cursor move,
`renamed,`, a cursor move and so on, and an expect for the whole text never matches, however long it waits. While a
dialog opens over a full screen the spaces are sent, because they overwrite something, so the same expect works in one
test and not in the next. Expect one word without spaces, one that no earlier frame drew, or feed the bytes to a
terminal emulator and look at its screen.

## A pty wait that times out saves the bytes drawn since the last match, escape sequences replaced by a bar

**Applies:** terminal · **Caught by:** three guesses at redraws, each wrong · **Recorded cases:** 1

The error of an expect says only that a word did not come. The cause is one of three: the word was split by the
renderer, another screen is up, or the keys before it did something else. The bytes tell them apart in one look, a
second run does not. Read everything that is waiting (`(?s).+`), drop colours, turn every other sequence into `|`, and
print the last 2000 characters.

## A refactor that must change nothing is checked by driving the old and the new build in lockstep, colours included

**Applies:** any TUI · **Caught by:** planning a move of 3,600 lines · **Recorded cases:** 1

Unit tests moved along with the code say that the parts still work. Whether the program is the same is a question for
two binaries. Start each in its own tmux with its own home folder of the same shape, send a key to both, wait for the
step's expected word on both, and compare the screens. Keep the colours (`capture-pane -e`): a cursor or a mark that
moved is often only a colour.

First run the old build against itself. What differs there is the script's to mask: clocks, dates, speeds, free space,
inode numbers, a tip that turns with the pid, the names of the two root folders. A mask that uses `\b` misses text
right behind a colour code, which ends in the letter `m`. A key that changes nothing on either side is worth a line in
the output: the step tests nothing.
