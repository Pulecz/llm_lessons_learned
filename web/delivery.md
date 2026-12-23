# Web pages: delivery

## A list of files is drawn as a file manager's details tree, never as bare names: name, date, type and size, folders that unfold in place

**Applies:** general, html · **Recorded cases:** 1

A page that shows files gets columns and a tree from its first board: folders first, a chevron, an icon
by kind, the name, the day it last changed, its type, its size, and a folder's number of files. A list
of names, in columns or not, reads like `ls` in a terminal, and the page looks unfinished whatever the
colours. Docked beside the text it stays in view and scrolls by itself, so the reader never scrolls past
the files to reach the text.

It needs no script. Each folder is a `<details>`; the row is a grid inside its `<summary>`, and the file
rows are links with the same grid. Two traps on the way:

- **The row's background must reach the left edge at every depth.** Indent the nested `ul`, then pull
  each row out again: `margin-left: calc(-1 * var(--pull)); padding-left: calc(var(--pull) + 8px)`, in a
  box that hides its overflow. The columns on the right stay in line without a rule per level.
- **Weigh a finished row, not a name.** Icon, date, type and size made a row 390 bytes where the plan had
  counted 80. Cap the rows by that number, and check whether the server compresses pages at all.
