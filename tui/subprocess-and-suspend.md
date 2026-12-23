# Terminal user interfaces: subprocess and suspend

## A child that may prompt never runs on pipes

**Applies:** terminal · **Recorded cases:** 2

A subprocess started with piped stdout and stderr has no terminal to ask on. Find every
step that can prompt (sudo inside makepkg, a gpg pinentry, an ssh passphrase), do those
steps at one point with the TUI suspended and stdio inherited, and run everything after
it without privilege, on pipes. Pipes do not take sudo's ticket away: it belongs to the
terminal and the session, so a build script started there can become root with `sudo -n`.
End the ticket with `sudo -k` before anything you do not trust starts. If a later step
needs it, start every such child in a session of its own (`setsid`,
`start_new_session=True`) and write its teardown: there it has no terminal and the ticket
does not match, unless sudoers sets `timestamp_type=global`. Only then keep the ticket
alive in the background, with `sudo -n -v`, and stop on the first refresh that fails.
Check it from inside the child: `sudo -n true` must fail. Neither way is a sandbox; the
child still runs as the user.

## Isolation needs its teardown in the same change

**Applies:** general · **Caught by:** a test that quits while a registered child runs and asserts it was killed; a pty test that runs two children in a row and presses the key in the second · **Recorded cases:** 2

A child in its own session or process group no longer dies with the TUI, and a daemon
thread is cut off when the main thread returns, or runs its cleanup after the next one
has started. Whenever one of these is introduced, write and test the other half at once:
quit signals the groups, the worker is joined so its failure path can clean up (a thread
that changes the terminal is joined before the next one reads the mode), the exit status
says the run was cut short. If quitting
is meant to leave children running, say so on screen and in the record.

## A child that only draws progress on a terminal runs on a pty

**Applies:** terminal · **Caught by:** a test with a captured real run of the tool (golden bytes) · **Recorded cases:** 1

Some tools show progress only when their output is a tty. Give such a child a
pseudo-terminal for that stream and parse its redraws. Set the pty's width on purpose:
for a bar made of fill characters the width is its resolution. Read with an incremental
decoder (a multi-byte glyph can be cut by a read), wait with a deadline, treat `EIO`
from the master as end of file, and pass ticks on at a throttled rate.

## A probe of a shell's output waits for its first prompt

**Applies:** terminal · **Caught by:** a pty drive that types at once after the first frame · **Recorded cases:** 2

Keys sent to a pane shell before its first prompt are echoed twice: once by the tty
while the shell is still starting (canonical mode, echo on), and again when the line
editor (zsh's ZLE) takes the terminal and redraws the pending input after the prompt. A
"did this command print anything?" probe that finds the echo and then reads the lines
after it takes the second copy for output. Give a verdict only for a command sent after
the shell's first prompt mark (OSC 133;A); one sent earlier gets none. The same window
holds the startup files' own programs: a line submitted while one of them has the
terminal is not a busy shell's to refuse and not that program's to read. Hold it in the
host and write it at the first prompt mark, with a deadline that falls back to the
refusal while the program still runs.

## A pane shell gets PWD with its working directory

**Applies:** general · **Caught by:** a test that spawns the shell in a linked folder and reads its first cwd report · **Recorded cases:** 1

A shell started in a folder through the child's working directory alone still inherits
the parent's `PWD`, which names the folder the TUI was started in. bash and zsh keep an
inherited `PWD` only when it names their real working directory; otherwise they work it
out from the disk, links resolved, and their cwd report (OSC 7) names the link's target.
A TUI that keeps paths as typed then takes the report for a `cd`. Set `PWD` to the spawn
folder in the child's own environment; a shell drops one that does not match, so it
costs nothing.

## A hidden shell that reads the user's rc is set up again after the rc

**Applies:** general · **Caught by:** a test that asks the same kept shell twice, and one that kills it while a completion's child runs · **Recorded cases:** 1

A TUI that keeps a hidden interactive shell to answer completions with the user's rc
files (their plugins, their `compdef`s) gets the rc's settings too, and some break a
machine reader or outlive the kill: hooks that print or record, a prompt, history,
spelling questions, a global zshrc's `NO_HUP` (a completion's background child keeps
running after the shell's hangup). Source the rc first, then set what the reader needs
again, after it: no prompt, no history, the hook arrays emptied, `HUP` on. Re-arm what
the shell itself resets: zsh empties `compprefuncs` and `comppostfuncs` after each
completion, so the markers a reader waits for are set again per question, inside the
widget that completes. Test two questions to one process, not one.

## A shell kept in the pane's folder changes folder from its own prompt hook

**Applies:** general · **Caught by:** a pty drive per shell (bash, zsh, fish): a command in one folder, the pane to another, then Up shows that command, on one prompt row · **Recorded cases:** 2

A TUI that keeps a pane's shell in the pane's folder does not type `cd` into it. A
leading space keeps the line out of history only where the shell is told to drop such
lines (bash `HISTCONTROL`, zsh `HIST_IGNORE_SPACE`), and even then zsh and fish keep the
last one for Up until the next command. Write the folder with a sequence number to a file
only the TUI and the shell can read, send an empty line, and let the prompt hook `cd`
when the number is new and report the cd's own status; no shell keeps an empty line.
When the TUI hides that turn from the shell's replayed output, it puts back what the
hidden bytes did to the cursor: they held the newline, so clear the row (`\r\e[K`) where
the cut was, or the next prompt follows the old one on its row. zsh redraws from column
0 (`PROMPT_CR`) and hides that, so run each shell.

## A two-way folder sync lets a report it has not mirrored win

**Applies:** general · **Caught by:** the pty drive repeated 30 times per release and under CPU load (a busy loop per core), counting misses · **Recorded cases:** 1

When the pane follows the shell (the shell reports its folder, OSC 7) and the shell follows
the pane (the TUI sends it a cd), both rules read the same value, and a reader thread
updates that value between them. Run in one loop pass, the rule that runs first decides:
if "shell follows pane" runs first and the shell's report of a `cd` the user typed came
in since the last pass, the TUI sees shell and pane apart and sends the shell back. Keep
the last report the pane has followed; a report that differs from it is the user's own
cd and wins: push nothing, let the pane follow on the same pass. A cd made in the panel
records the shell's current report first, so the shell still follows it. A test types
the cd into a real shell and waits for its report before calling the sync, which puts
the bad order on purpose instead of hoping a busy machine produces it.

## A command's output for the pager goes down a pipe

**Applies:** terminal · **Caught by:** a review of the release's build details, then a pager that counts temp files while it runs · **Recorded cases:** 2

When the app shows a command's output in the user's pager, connect the two with a pipe
(`cmd | pager`), never by writing the output to a file and opening the pager on it. The
file holds the whole output before the first page shows, and the temp dir is often a
tmpfs (`/tmp` and `$XDG_RUNTIME_DIR` on Arch), so a big output fills RAM. Through a pipe
the pager shows the first page at once and the command writes only as far as the user
scrolls; quitting the pager stops it with `SIGPIPE`. Pass the file name and the pager's
words as arguments after a fixed script, never pasted into it:

```bash
sh -c 'f=$1; shift; od -c -- "$f" | "$@"' sh /etc/os-release head -n 3
```

Where a file cannot be avoided (several outputs paged as one list), it outlives the app
whenever the app dies while the pager runs: its terminal closed sends `SIGHUP`, the
default action ends the process, and no `Drop` or exit handler runs. Sweep such folders
at the next start, not only at exit, and only those of a dead run. Each run makes its
folder with `mkdtemp` and holds a `flock` on the open folder, on a descriptor the pager
inherits. The sweep removes a folder only when it is one (`O_DIRECTORY | O_NOFOLLOW`), its
owner is the user, and a non-blocking `flock` on it succeeds; the name proves nothing, not
even with a pid in it, since pids come round again. A sweep can come between the making
and the lock, so a run that then finds its folder gone makes another.

To test it, make the pager a script that counts the app's temp files while it runs and
writes the count where the test reads it; run the test on the old code first. A big
fixture has to produce big output: `hexdump -C` folds a run of identical lines into one
`*`, so a sparse (all-zero) file's dump is a few lines either way.

## A respawn guard fires only on a death the user did not cause

**Applies:** general · **Caught by:** a test of the guard's rule that ends the child with user input inside the window and expects a respawn, and kills it with none and expects the guard · **Recorded cases:** 1

A guard that stops respawning a child which dies at once (a broken shell, a missing
binary, a bad config) keeps a crash from looping forever. Time since start alone cannot
tell that death from one the user asked for: an `exit` or `Ctrl+d` typed inside the
window looks the same, and the user is left without the child for the rest of the
session. Record whether the user gave the child any input: every write that carries the
user's keys marks it (forwarded keys, a submitted line, a paste, a menu command), the
app's own writes (a hidden `cd`, replies to the child's queries) do not. The guard fires
only on a quick death with no user input.

## A shell's alternate screen entered and left in one write is not a program

**Applies:** terminal · **Caught by:** an end-to-end run with fish as the pane's shell, once on a busy machine · **Recorded cases:** 1

A host that shows a pane shell's full-screen programs by itself watches the shell's output
for the alternate screen's entry (`ESC[?1049h`). The entry alone is not a program. fish 4
sends its startup questions to the terminal (XTGETTCAP among them) inside an alternate
screen that it enters and leaves in the same write, so that a terminal with no answer shows
nothing of them. A detector that raises its flag at the entry and lowers it at the exit,
byte by byte, has the flag up for the microseconds between, and a loop that reads it just
then switches to a shell view that no exit ends. Decide once per read: go through all the
bytes that came together, keep their last word (an entry, an exit, a prompt mark), and
publish it after the bytes and their marks are where a replay reads them. An entry whose
exit comes in a later read is a program and shows, as before. Neither a pause before
showing nor "nothing shows before the first prompt" is the fix: the first puts a time
where an order suffices, the second hides the full-screen program a startup file runs.
The host must also answer or drop those questions itself while it owns the screen; a test
that sends such pairs with a real query between them gets the answers typed into its shell.

## A line that says where the next command runs is drawn from the pane, not from the shell's last report

**Applies:** general · **Recorded cases:** 1

A file manager with a shell behind each pane keeps the two in step lazily: the shell is sent
to the pane's folder only before a command runs or its view is shown, because every new
prompt runs the user's prompt code. Whatever is drawn between two such syncs must come from
the side that is ahead. The command line's `[folder]$` tells the user where the next
command goes, and that is the pane's folder (the cd goes first); the shell's last reported
folder is where the previous command ran. Draw the pane's folder while the shell waits at
its prompt, the shell's own only while a command runs there. Where the line shows the
shell's own prompt text, the lazy sync cannot hold: that text names the folder the shell is
in, so there the shell follows at each step. The tests of the sync all pass with the wrong
line, since commands do run in the right folder: a test must walk the panes and read the
line with no command in between, then run `pwd` to see that the line told the truth.

## A key sent to a pane shell is answered when the shell reads it, which can be after the wait gave up

**Applies:** general · **Recorded cases:** 1

A file manager with a shell behind each pane talks to it through keys bound to hooks: on
leaving the shell view it sends a key whose hook reports the typed line on a side channel,
and waits a bounded time so the screen never hangs. The key sits in the terminal's input
queue until the line editor reads it, and a shell still busy (a prompt hook changing into a
folder on a slow network mount, a disk waking up) reads it long after the wait gave up. So
whatever the hook needs when it runs (an open side channel, a state the program still
accepts) must outlive any deadline, and the late answer must be taken, not lost: hold the
channel for the shell's whole life, take a late report at the next chance (give its line
back to the shell when the user returns), and let a late answer turn back on what the
timeout turned off. Tests that start a fresh shell answer within the deadline every time;
make the program give up at once, then require the shell to run the next command.

## A program handed the terminal to ask a question gets a visible cursor and a clean screen

**Applies:** terminal · **Recorded cases:** 1

A TUI that suspends itself for a command (a mount, an unlock, an ssh login) restores the terminal and
lets the command write to it. Two things the restore does not undo make a question invisible. The
frames hide the cursor, and leaving the alternate screen does not show it again: ratatui's
`try_restore` turns raw mode off and leaves the alternate screen, nothing more. And leaving the
alternate screen puts the cursor back where it was saved on entry, which can be the top-left of a
screen still holding old text (a shell view's reset homed it before the app took the alternate
screen again). The command's question then lands over old text at the top, with no cursor, while the
old shell prompt at the bottom looks like a frozen shell. Show the cursor at every handover, start a
program that talks line by line on a cleared screen, and name what runs on its first line. A test of
such a run asks a real question after the screen holds old text, and reads the terminal's cursor
state (tmux `#{cursor_flag}`), not only the question's text: the text was on the screen all along.

## A line typed into a pane's shell is keys: refuse a control character in it, quotes do not help

**Applies:** general · **Caught by:** an outside review, then a pty test with a file name holding `Ctrl+U` · **Recorded cases:** 1

A TUI that runs a command by writing the line to a shell's pty is typing. The line editor reads each byte as a
key before the shell sees a quote: `^U` in a file name deletes the line so far, the open quote with it, and the rest
of the name is then a command; `^C` drops the line, a tab completes, `^M` submits. A name from an archive or a download
can hold any of them. Quoting is right for `sh -c` and wrong here, and `$'...'` is not read by sh and fish. Check the finished line
(after macros put names into it) for control characters other than a newline, and refuse it with the character named;
do the same for a `cd` the program types by itself, and when that `cd` is refused do not run the command that waited for it,
since it would run in the old folder. Bracketed paste is no cure: not every shell has it on, and a name can hold its end marker.

## Ctrl+C in a program that has the terminal reaches the TUI too: catch it for that time, never ignore it

**Applies:** terminal · **Caught by:** a pty test that presses Ctrl+C at a question of a program started by the TUI · **Recorded cases:** 1

In raw mode Ctrl+C is a byte. The moment a TUI hands its terminal to a child in cooked mode, the terminal driver makes
it SIGINT for every process of the foreground group, and a child started plainly is in the TUI's group. The child
handles it (a pager stops following, ssh gives up the question); the TUI has the default action and dies, and the user
is back at the shell with no word why.

Install a handler that does nothing before the handover (SIGINT and SIGQUIT) and put the old action back after it. Do
not use `SIG_IGN`: `exec` keeps an ignored signal ignored, so the child would no longer react to Ctrl+C at all. A
handler is reset to the default by `exec`. The other way, a process group of its own for the child with `tcsetpgrp`,
works too and costs the job-control code.

## A TUI started with a pipe on stdin gives its children the terminal, not the pipe

**Applies:** terminal · **Caught by:** vim's "Input is not from a terminal" when started from the TUI · **Recorded cases:** 1

A TUI in a pipeline can still work: crossterm falls back to `/dev/tty` for keys, and the drawing can be sent there
too. So it looks fine until it starts a program. An editor, a pager or a shell inherits fd 0 and fd 1, which are the
pipe: vim warns and misbehaves, less shows a file and takes no keys. Open `/dev/tty` once at the start, `dup` the old
stdin or stdout to a number of its own (close-on-exec) when the program needs its data or prints its answer there, and
`dup2` the terminal over 0 and 1. Everything started later is right without knowing about it. A test for it needs a
shell in the pty: `sh -c 'printf ... | app'`.

## A terminal lent to a root command says whose system it changes and keeps a way out: hold the first Ctrl+C back with a word, name the process that ignores the second

**Applies:** terminal · **Caught by:** a pty test with a stand-in for sudo that goes raw and reads Ctrl+C without obeying · **Recorded cases:** 1

A TUI that lends its screen to `sudo something` shows the something's output and nothing of its own. Three things go wrong at once.
The user cannot see which system is worked on: `pacman -Syu` for a build container looks exactly like one for the machine. Ctrl+C is
passed on without a word, into the middle of an upgrade. And the TUI cannot signal a root process, so when that one hangs or
ignores the signal there is no way back.

- Lend the screen only when the command may ask something. If nothing can be asked but the password, keep the TUI's own screen,
  lend it for the password alone, and show the output in a pane under a line that says whose system it is.
- While root works and no question stands there, hold the first Ctrl+C back and say what it may leave; pass the second one on. At a
  question or a password it goes through at once: there it is the way to say no.
- The command shown for a process that does not stop must work: the first process of a pid namespace (`NSpid` in
  `/proc/PID/status` ends in 1) drops every signal it does not handle, SIGTERM too, and needs `kill -9`. Run the printed command in a
  test.
- Say it when nothing moves after ten seconds, with the key that stops it, and name a wait for a lock (the last process is `flock`).
  Two minutes are right for one quiet build among others, not for a single line that stands still.
- Start a clock at the second. Whoever is still there after ten seconds is named with its number and `sudo kill PID`, the TUI takes
  its screen back, and its quit key leaves at once.
- Watch it for idleness as any other child: nothing written, no processor used for the idle time, said on the screen.
