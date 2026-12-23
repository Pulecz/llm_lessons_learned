# Terminal user interfaces: screens and feedback

## One key saves, on every screen that edits

**Applies:** general · **Recorded cases:** 1

A save is one key, the same on every screen where something can be edited, and each of
those screens names it in its own footer, whatever the item holds. When the save has
cases (with a match, without one, split into pieces), the one key takes the case the item
is in and its screen says which; a step the save needs first, such as choosing the match,
is done or offered by the save, never left to a refusal on the status line. A sub-screen
that edits (a form, a grid, a picker) either saves itself or names, in its own footer,
the key that saves. The screen that saves shows what will be written. A state table
proves every state reaches a write; only a walkthrough by someone who did not write the
keys proves that a user finds it.

```text
BAD   form footer:  Enter edit  k keep  x remove  Tab next field  s search  a apply  Esc back
      status line:  the form's values go with a staged candidate (a), or i applies them as-is
GOOD  every editing screen's footer starts with the same save key, and the album screen
      lists what that save writes before it writes it
```

## A ruling not built is a TASKS row, not a placeholder on screen

**Applies:** general · **Recorded cases:** 2

The screen shows what works. Something decided and not yet built lives in the task
list. A line that says "with retag, v0.3" promises a behaviour to the person looking at
the screen and to the next session reading the code. The same goes for data: a widget
that has nothing to show says "no data"; it never draws plausible sample values.

## A key that cannot act says so

**Applies:** general · **Caught by:** a test per key in a state where it has no target: the status line must change · **Recorded cases:** 3

Showing something with the keyboard (a tab, a panel) also moves the focus there, so its
keys work without a mouse. A key pressed where it has no target, or where it applies to
a different kind of row, puts one line on the status line saying why and what works. A
key whose action fails shows the error. Check each action's result; never `let _ =` or
`_ =` it away.

## Every mouse action has a key

**Applies:** general · **Caught by:** running the key test suite with the mouse disabled · **Recorded cases:** 1

For each thing a click, a wheel turn or a right click can do there is a key path that
does the same, focus changes included. Test with `mouse = false`.

## Mouse off by default where people copy text out

**Applies:** general · **Caught by:** a test that starts on the seeded default config and checks that no mouse mode (`\e[?1000h`, `\e[?1002h`, `\e[?1006h`) is written to the terminal · **Recorded cases:** 1

A TUI whose panes hold text people copy out (logs, diffs, build files, errors) starts with the mouse off: mouse
capture takes the terminal's own selection, and Shift-drag is a trick a new user does not know. Turning it on is
one config line, and the help overlay names that line.

## A failure shows its reason

**Applies:** general · **Caught by:** a test that feeds a real captured failure and reads the screen · **Recorded cases:** 7

When something fails the screen names what and why: the error line that matters, picked
by content (the first line matching the failure, the exception type and message, the
cause chain), with something the user can act on (path, size, the command). Keep the
full output reachable (a log pane). Do not keep "the last N lines": on a long dump the
reason is above them. `str(error)` can be empty; include the type. In a one-line note
the reason comes first: a line that shares its row with other text is cut from the
right, and the subject the user already knows is what may go. When several notes are
joined into one line, the one that asks the user to act leads, whatever order the code
raised them in. A note the user has to act on (a file to fix) is not a border line at
all: it is a dialog that comes back until the thing is done. A reason given once for
several counts must be true of each: sort the counts by cause, one line per reason, and
take the cause from what decides it (the attribute, the user's privilege, the target),
since two transports can report one refusal with two different errnos.

## A count over a total counts like with like

**Applies:** general · **Recorded cases:** 1

"N of M" tells the reader the N are among the M. When the N holds things the M does not
count (folders against a file total, failed entries against a count of top-level
items), name them apart, each kind with its own word: "35 of 45011 files and 7 folders
not copied". A kind with no total of its own stands alone ("7 folders not copied"), and
a count that outgrows its total drops the "of M" instead of printing "50 of 45". Test
every mix: only the counted kind, only the other, both, and more than the total; with
one of a kind the word is singular.

## No blanket exception catch around a UI update

**Applies:** general · **Caught by:** a drawn-screen test after an update · **Recorded cases:** 3

A UI update that fails is a bug to see at once. If one specific failure is expected at
one specific place (the app closing under a worker), catch that exception there by
name. A background helper that cannot start reports it on the status line instead of
quietly not existing.

## The decision screen shows everything the action will change

**Applies:** general · **Caught by:** a test that applies from the screen and from the command and compares the results · **Recorded cases:** 3

A screen that asks for approval shows the whole effect of approving: what is added,
changed, kept and removed, including data the tool considers foreign. Compute that view
with the same functions the action uses, so the screen cannot say one thing while the
action does another.

## Redo follows an undo; a new action ends it

**Applies:** general · **Caught by:** a test that undoes, runs a new action, then asks for redo and expects nothing to redo · **Recorded cases:** 1

A redo steps forward through what undo just stepped back over, as in every editor: walk
the history back from the newest entry over undos and redos only, and let any other
action stop the walk. A redo that searches the whole history for an undo nobody redid yet
offers work the user forgot, under a label that says nothing. When the walk stops, the
note names the action that ended it.

## A key that changes the outcome is drawn as a key

**Applies:** general · **Caught by:** a render test that finds every key the dialog acts on in the key style, not only its text · **Recorded cases:** 1

A dialog's keys that change what its action will do (a toggle, a mode, an option) are
drawn in the same style as the keys that run or cancel it, and click the same way. Dim
text is for what cannot be pressed: a live key drawn dim reads as disabled, and the
user skips the very choice the dialog exists to offer.

## A hint's key reads apart from its word

**Applies:** general · **Caught by:** a render test that finds each hint's key in a bracket or a style its word does not have; one look at the footer with colour off · **Recorded cases:** 1

A key hint is a key and a word, and something other than the space between them tells
which is which: brackets around the key (`[e] tags`), a style only keys have (bold, the
accent colour), or both. Brackets read without colour too (NO_COLOR, a monochrome
terminal, a screen pasted as text). A row of hints in one style, "key word key word",
reads as one sentence: a one-letter key looks like a word, and a key spelled like a word
(`Tab`, `Enter`) hides among the words.

```text
BAD   i as is  t as tracks  s search  f form  e tags  Tab tracks       (one grey style)
GOOD  [i] as is  [t] as tracks  [s] search  [f] form  [e] tags  [Tab] tracks
      (the bracketed key bold, its word plain)
```

## A key that picks a direction points the way the screen draws it

**Applies:** general · **Caught by:** a test that presses each direction key and reads the arrow the row then draws, plus a render test that finds every key the screen acts on in its key row · **Recorded cases:** 4

When a screen draws a direction with a glyph (`->` copies left to right) and a key picks
that direction, the key has the glyph's shape: `>` makes `->`, `<` makes `<-`. A key
named after the side it takes from (`<` for "the left is the source") reads backwards
beside the arrow it produces. Every key the screen acts on is in its key row: writing the
row's labels is where a backwards key shows, and a key left out of the row hides it. A
key the screen matches outside the keymap (a letter or an Alt key read in the screen's own
code) has no binding to draw its hint from: keep those keys in one table that both the key
reader and a render test read, so a key added to the table without its hint fails. A
key row that does not fit wraps onto another row; a row cut at the dialog's edge hides its
last keys at exactly the widths nobody tests.

## An entry that cannot be read is listed and named

**Applies:** general · **Caught by:** a listing test with one unreadable file and one unreadable directory · **Recorded cases:** 3

A list shows every entry it found. One that cannot be loaded stays in the list, marked,
with its reason visible on selection. A directory that cannot be listed is an error
with its name. Neither "skip it" nor "refuse everything" is acceptable. The same holds
for an item in a state the list has no row for: list it with that state, or the error
kept on its row disappears with the row, and the failure is silent.

## A kept view comes back only where it was left

**Applies:** general · **Caught by:** a test that puts the view away in one place, moves to another, runs the action again and expects a fresh one there; and one that comes back to the first place and expects the kept view · **Recorded cases:** 1

A "come back to it" feature (the last search's results, a list's scroll position, a
half-filled form) records where it was put away: the folder, the file, the selection.
The action that brings it back checks that the user is still there; anywhere else it
starts fresh over where the user is now. A kept view brought back elsewhere answers the
old question in the new place, and what the user types into it acts on the old place,
with nothing on screen to say so.

## Opening an item reads it again

**Applies:** general · **Caught by:** a test that changes the file between listing and opening, and one that runs the follow-up job while the view's refresh is still pending · **Recorded cases:** 2

Data loaded to draw a list goes stale. When the user opens an item to edit it, load it
again from its source. When the user applies a change, check first that the source is
still what was read. A job that runs right after a write (a recompare, a verify, a
count) reads the source too: the view's own refresh may still be on its way.

## Unsaved means the content differs from the file

**Applies:** general · **Caught by:** a test that edits, undoes to the original and quits without a prompt · **Recorded cases:** 1

Keep what the file holds (as loaded or last saved) and compare after each edit, undo
and redo. The status line and the quit prompt read that comparison. A flag that edits
set and only a save clears is wrong the first time the user undoes.

## Check every step's inputs before the first bar

**Applies:** general · **Caught by:** a test that passes a missing input for the last step and expects a refusal before any work · **Recorded cases:** 1

Before a long run starts, validate what every step of it will need: files exist, tools
are present, the destination is writable. A run that shows progress to the end and then
fails on something knowable at the start has wasted the wait and lied with its bar.

## A phase after the bar's end gets its own label

**Applies:** general · **Caught by:** a test that slows the last phase (a stalled read-back, a slow flush) and expects its label on screen · **Recorded cases:** 1

When work goes on after the units the bar counts are done (a flush to the device, a
read-back to verify, a sync before sources are removed), the box names that phase and
shows its own progress. A bar parked at 100 % with nothing moving reads as a hang, and
the bigger the file the longer it lies. A phase too short to see still leaves a trace:
the done notice says what it did, so a walk can confirm it.

## Run a slow query once and show stale data first

**Applies:** general · **Caught by:** counting calls to the slow command per user action in a test · **Recorded cases:** 1

Trace one user action through the code and count how often the slow thing runs; make it
once and pass the result along. On start and on refresh, show the last known data
immediately, marked as stale if it is, and replace it when the fresh answer arrives.
Never clear a list in order to refill it.

## Stacked message boxes read in the order they happened

**Applies:** general · **Caught by:** a drawn-screen test that shows a request's note and then its result, and checks the note's row is above the result's · **Recorded cases:** 1

When several message boxes (toasts) are up at once, they read top to bottom in the order
they happened, like a log: the oldest on top, the newest below it. A request's "asking
..." note then sits above the answer that ends it. Newest on top reads backwards: the
answer comes first and the question after it. When more boxes are up than fit, show the
newest ones, still oldest first, and let the oldest time out first.

```rust
// BAD: each box goes to the front, and the overlay draws the queue front to back.
self.toast_queue.push_front(Toast::new(kind, text));
for (toast, &area) in state.toasts.iter().zip(areas.iter()) { /* ... */ }
```

## An untouched prefilled path is the value it was filled from

**Applies:** general · **Caught by:** a copy into a folder whose name ends in a space (`x. `) and one whose name is not UTF-8, each with the target field left as filled, the sandbox binding the folder the wrong file would land in · **Recorded cases:** 1

A dialog that fills a path field from a folder it holds (the other pane's folder in a
copy) keeps that folder: while the text is still what it filled in, the action uses the
held path, not the text parsed back. File names may end in spaces and need not be text;
trimming and display conversion change them, and a target that no longer names a folder
turns a copy into a copy under a new name. Trim typed text only when the untrimmed text
names nothing; a stat error other than "not found" is an error in the field, never "not
a folder".

## A job queued for later opens nothing: one strip row now, its box when it runs or asks

**Applies:** general · **Caught by:** a pty test that queued a second copy behind a running one and looked for the panels · **Recorded cases:** 1

A job the user sends to a queue was a choice not to watch it now. If the queued job takes
the same start path as a job started at once, it opens the same progress box, and the box
covers the panels for a job that has not copied a byte and may not start for an hour; the
user dismisses it to get back to work, the thing the queue was for. Start a queued job
without fronting anything: one folded row in the job strip (`+2 queued: ...`), the wait
reason in the jobs list, and one notice when the whole queue is done. Its box opens only
from the jobs list, or by itself when the job needs an answer.

## A rule that leaves out what a walk meets never leaves out what the user named

**Applies:** general · **Recorded cases:** 1

A key that acts on a set of entries has two kinds of them: the ones the user named (marked,
under the cursor, typed) and the ones the action meets on its way (what a walk finds
inside, every row of a press on `..`). A protective rule, such as "a size walk stays on
one filesystem" or "hidden files are passed over", is for the second kind. Applied to the
first it turns the key into one that silently does less than was asked, and the row's
note (`mount`) reads as an answer to a question nobody put. Carry the named set with the
request and test the rule against it: named entries are acted on, whatever the rule says
about entries of their kind. Marks count as naming exactly as the cursor does. A test of
such a rule marks an entry the rule would skip; tests that mark only ordinary entries, and
reach the special one through the cursor or `..`, pass with the bug in.

## A menu of programs lists the user's choices, the rest behind one row

**Applies:** general · **Recorded cases:** 1

A menu that offers "open with" programs for a file draws from two lists the desktop keeps:
the user's own choices per type (the defaults and added associations in mimeapps.list,
which desktops write when the user picks a program) and what every installed program
claims (mimeinfo.cache, built from the .desktop files). The second is long and full of
programs nobody picked for that type: every browser claims the image types, every PDF
reader its neighbours. Listing it whole buries the rows the menu is for. List the
user's choices, a few stand-ins when there are none, and one row naming how many are
left that opens the full list. A test fixture with one registered program cannot show
the problem: give it several, one chosen, and check a registered-only one is absent.

## A key bar sizes each cell by its key and label

**Applies:** general · **Caught by:** a render test at the common widths that counts the labels shown · **Recorded cases:** 1

A bar of keys with their labels (the F-key bar under a file manager's panels) that gives every
cell the same width drops the label of any cell whose word is longer than the share, even when
the bar as a whole has room for every word. Give each cell its key, a space and its label, share
the spare columns out evenly, and drop labels only when the whole bar cannot fit, from the end
the user reads last. Keep one layout function for drawing and for the click zones, and test it
at the widths people use (80, 120, 160 columns), counting the labels shown, not only the cells.

## An answer that comes after a menu is drawn dims a row, it never adds or removes one

**Applies:** general · **Caught by:** the design of a menu whose entries run a check of their own · **Recorded cases:** 1

A menu opens at once, and what decides about some of its rows takes longer. A row that appears a moment later moves
the ones under it, and the key or click already on its way runs the wrong command. So every row is there from the
first frame, dimmed while its answer is out, and the box is as wide as the longest reason it may have to show, with
one line kept for it. The cursor may stand on a dimmed row, and that line then says why it is dimmed: a greyed row
without a reason is a puzzle. Enter on a row whose answer is still out waits for it, with a bound, and never runs on a
guess. A menu that is opened seldom starts its checks when it opens, not when the bar around it does.

## An answer that arrives clears only the message that waited for it

**Applies:** general · **Caught by:** a test that puts another message up while an answer is on its way · **Recorded cases:** 1

One line of the screen often serves every message. Code that shows "asking..." and clears the line
when the answer comes wipes whatever stands there by then, a warning included. Keep with the line
who put it there, and let the answer clear it only if it is still its own.

## A question that asks for trust shows every command it covers, whole and as bytes

**Applies:** general · **Caught by:** reading the dialog again when the format got a new key · **Recorded cases:** 1

A yes to "run what this folder's file says?" is worth what the box showed. Three ways it shows less: a long command is
cut at the border, and the end is where `| sh` stands; a second kind of command in the same file (a list's command, a
check that runs as the menu opens) is not listed; a control or right-to-left character makes the text read as
something else. Wrap instead of cutting, scroll when it does not fit, print such characters as escapes, and build the
lines in one function that destructures the entry, so that a new field does not compile until it is dealt with, or at
least a test that names every kind.

## A notification that asks for the user goes when it is answered

**Applies:** general (terminal) · **Recorded cases:** 1

A message "sudo waits for you" that stays after the password was typed is one more thing to click away, and each
reminder adds another. OSC 777 and OSC 9 cannot take one back. OSC 99 (kitty, foot) can: send it with an id
(`ESC ] 99 ; i=NAME:d=0:o=unfocused ; TITLE ST`), send the reminder under the same id, and close it with
`ESC ] 99 ; i=NAME:p=close ; ST`. Ask the terminal first (`ESC ] 99 ; i=NAME:p=? ; ST`) and use it only if the answer
lists `close` under `p=`; any other terminal gets OSC 777. Hold the message as a value whose `Drop` closes it, so that
the end of the program and a signal close it too.

## What a program will do by default is said before it does it

**Applies:** general · **Recorded cases:** 1

A program on top of another one inherits its defaults, and a demo or a test types the options that make it look good.
The user types the bare command and gets something else, and no screen says why. So the screen before the work names what
decides how it will go (how many at once, into which place), in the warning colour where the default is seldom what is
wanted, together with the setting and the file that change it. The film and one test start the program as the README's
first line does.
