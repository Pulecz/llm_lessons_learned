# Terminal user interfaces: patterns held

## Pure key-to-action dispatch

**Applies:** general

A function maps an input event and the current mode to a typed action and does nothing
else; the loop applies the action. Every binding is testable without a terminal.

## One function for layout arithmetic, used by drawing and by hit-testing

**Applies:** general

The column split is computed in one place and shared by the renderer and the mouse
index math, "so clicks and cells agree".

## An ASCII mode as one pass over the finished frame

**Applies:** ratatui

`ascii = true` swaps drawing glyphs for ASCII in the finished buffer, not in each
painter, so new widgets are covered and text from tags is untouched.

## One serialized layout tree, two adapters

**Applies:** general

Leaves are numbered in tree order including those hidden behind a tab, so a leaf's
number is stable and keys per-tile state. Untested: a TUI that
edits the layout.

## Images: probe once, decode in one worker, latest job wins

**Applies:** ratatui

The graphics protocol and cell size come from one probe at start, before keys are read;
one worker decodes with hard limits and drops jobs the cursor has left; the feature is
off or falls back to half-blocks when the terminal does not answer.

## Suspend as an action handled between frames

**Applies:** ratatui

A handler never runs a child itself. It sets a pending action; the loop, between two
frames, restores the terminal, runs the step, and initialises a fresh terminal (which
also repaints everything). LibreCommander does the same
with `pending_*` fields.

## Per-item bounded log buffers and one pane that follows the cursor

**Applies:** general

Each job keeps its own bounded buffer; one pane shows the buffer of the row under the
cursor and is refilled when the cursor moves.

## Throttle progress ticks; log a stage once

**Applies:** general

Ticks are passed on at 1% steps or every 5 s; the log gets one line per stage change,
never one per tick.

## Pause signals the process group

**Applies:** terminal

Each job runs in its own session; pause and resume signal the group, and a job
registered while paused starts stopped. The price is in
`subprocess-and-suspend.md`: quit must kill the groups.

## Refuse to apply over a change the screen did not see

**Applies:** general

Size and modification time of every file are recorded before the read; apply compares
them first, refuses and names the file, and a second press re-reads.

## Words on screen are computed from structured fields

**Applies:** general

"Why it waits" is worded from the queue entry's fields, not parsed from the report's
prose, so a reworded report line cannot break a row.

## A polled, versioned snapshot instead of calls from the worker

**Applies:** textual

The worker writes fields into a lock-protected object and bumps a version; the UI polls
a snapshot twice a second and redraws only when the version changed.
