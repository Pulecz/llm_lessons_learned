# Terminal user interfaces: textual

## call_from_thread is for thread workers, through the app

**Applies:** textual · **Seen on:** Textual 8.2.4, 8.2.8 · **Recorded cases:** 2

`@work(thread=True)` runs off the UI thread: touch widgets only through
`self.app.call_from_thread(...)`. `run_worker(coroutine)` and `async` handlers already run
on the UI loop: call directly. `call_from_thread` is a method of the `App`, not of a
`Screen` or widget, and it raises once the app has exited. Ways that avoid the call
altogether are in patterns-held.md (posted messages, a polled
snapshot).

## Never block in on_mount or an action handler

**Applies:** textual · **Caught by:** a pty smoke run: the screen must draw within a second · **Recorded cases:** 2

Textual has one UI loop. A subprocess, a network call or a long computation in
`on_mount` or in an `action_*` / `on_*` handler stops drawing and key handling until it
returns. Start it in a worker and show the result when it arrives. Compose the default
interface in `App.compose()`; push a `Screen` only for an overlay.

## Stop background painters before suspending

**Applies:** textual · **Seen on:** Textual 8.2.4 · **Recorded cases:** 1

Before `with self.suspend():` hands the terminal to another program, cancel or gate
every worker and timer that can touch widgets. `@work(exclusive=True)` cancels only
earlier runs of the same method; give related workers one `group` so a new one cancels
the others, and check `is_cancelled` after each slow call.

## Size the container, not the symptom

**Applies:** textual · **Seen on:** Textual 8.2.4, 8.1.1 · **Caught by:** a drawn-screen test at a fixed size with many rows · **Recorded cases:** 2

A widget with `height: 1fr` fills its parent; if the parent has no height, it grows to
its content instead. The same holds for width inside a `Horizontal`. Give every
container between the screen and the flexible child a size. A CSS rule whose id is never
composed fails without a word: check that each rule's target exists.

## Update cells in place

**Applies:** textual · **Seen on:** Textual 8.2.4 · **Recorded cases:** 1

When new data concerns existing rows, call `update_cell` (with explicit column keys) on
the cells that changed. `table.clear()` followed by hundreds of `add_row` calls runs on
the UI thread, stalls input for as long as it takes, and resets the cursor.

## DataTable keys are objects

**Applies:** textual · **Seen on:** Textual 8.2.4 · **Recorded cases:** 1

`coordinate_to_cell_key` and the `RowHighlighted` / `RowSelected` events give `RowKey` /
`ColumnKey` objects. The string passed as `key=` is their `.value`; `str(key)` is the
Python repr.

## Name DataTable columns with explicit keys

**Applies:** textual · **Seen on:** Textual 8.2.8, 8.1.1; probe on Textual 8.2.8 · **Caught by:** a drawn-screen test after an update · **Recorded cases:** 2

`add_columns("Status", "File")` and `add_column("Status")` give generated column keys.
Use `add_column("Status", key="status")` and update with that key. With label-only
columns `update_cell(row, "Status", value)` raises `CellDoesNotExist`.

```python
# BAD: label-only columns, then an update by label inside a catch-all
table.add_columns("Status", "Filename")
try:
    table.update_cell(row_key, "Status", status)
except Exception:
    pass
```

## update_cell keeps the column width

**Applies:** textual · **Seen on:** Textual 8.2.8 · **Caught by:** a drawn-screen test that looks for the long value · **Recorded cases:** 1

A `DataTable` column keeps the width it had when it was added; `update_cell` does not
widen it unless asked. Give each column a `width=` sized for its longest value and let
one or two columns take the rest of the screen.

## Keep a table inside its pane

**Applies:** textual · **Seen on:** Textual 8.2.8 · **Caught by:** a drawn-screen test swept over several widths · **Recorded cases:** 1

Compute column widths from the screen width: fixed widths for the narrow columns, the
remainder split between the one or two wide ones, recomputed in `on_resize` (a font zoom
changes the grid). A table wider than its pane grows a scrollbar row.

## Log does not wrap

**Applies:** textual · **Seen on:** Textual 8.2.8 · **Recorded cases:** 1

The `Log` widget never wraps a line. For tool output use `RichLog(wrap=True,
markup=False, highlight=False)` and write `Text(line)`.

## App.query_one searches the active screen

**Applies:** textual · **Seen on:** Textual 8.2.4 · **Recorded cases:** 1

`self.query_one(...)` on the app looks in the screen that is on top. A timer or worker
that belongs to the base screen and fires while a `Screen` is pushed will not find its
widgets that way. Keep the widget references when the timer is started.

## Pin the Textual version

**Applies:** textual · **Seen on:** Textual 8.0.2, 8.2.8 · **Recorded cases:** 2

Declare the Textual version (or a narrow range) the TUI was tested on, and name it next
to any code that depends on a private call or on a workaround.
