# Terminal user interfaces: drawing and width

## A cell with an escape sequence declares its width

**Applies:** ratatui · **Seen on:** ratatui-core 0.1.2 with ratatui-image 10.0.8, ratatui-core 0.1.0 with ratatui-image 10.0.6; probe on ratatui-core 0.1.0 and 0.1.2 · **Caught by:** bytes per keypress in a pty that claims sixel support · **Recorded cases:** 2

ratatui's diff works out how many columns a cell covers from the unicode width of its
symbol. A widget that smuggles a terminal command through a cell (a sixel or kitty
image) must set `CellDiffOption::ForcedWidth(1)` on it (available from ratatui 0.30.1),
or the diff takes the cells after it in buffer order for the tail of one very wide
character. With ratatui-image that means 11.0.4 or later. What shows depends on the
ratatui-core version in the lock file, not on the ratatui version. With 0.1.2 those
cells are never sent again: the screen stops updating while the program runs and keys
still work. With 0.1.0 they are all sent on every frame, changed or not: nothing looks
wrong, the output is many times what it should be, and other redraw bugs hide behind
it. Both reproduced with a probe; 0.1.1 was not checked.

## A sixel picture is a whole number of 6-pixel bands tall

**Applies:** terminal · **Caught by:** a probe that places the picture near the screen's bottom between two coloured bars and screenshots the bars before and after; reproducing at the user's exact cell pixels; and a test at cells big enough that the tile outgrows the picture's source · **Recorded cases:** 3

Sixel sends a picture in strips 6 pixels tall. Size every picture's height to a multiple
of 6 (round down: a few pixels of the tile stay empty). A height that ends mid-strip, near
the screen's bottom, made foot scroll the whole screen up a row; the TUI's diff renderer
never knew, so every redraw of the picture added a row. Whether it bites depends on the
cell height: a tile of whole cells is whole strips only when the cell height and 6 line
up, so a bug report from a zoomed or DPI-scaled terminal needs its exact cell pixels.
Check the height in the bytes that leave, not in the image you built: an image library
between you and the terminal may size the picture again (ratatui-image 11 pads it to the
cells you pass unless one side is already whole cells; give it whole-cell width and the
cells the picture covers). Cap the height at the source's own pixels too: a tile sized
from the cells grows with the font, and at large cells it outgrows the image behind it,
which then has to be upscaled or is refused.

## A sixel picture cannot paint the terminal's background

**Applies:** terminal · **Caught by:** sampling a screenshot's pixels inside and around the picture; a probe that draws an opaque picture, then a transparent one over it · **Recorded cases:** 1

Sixel colours are whole percents per channel, 101 steps for 256 levels, so many colours have
no exact sixel name: foot reads 9 % back as 22 and 10 % as 25, and a background of 24 shows
as a darker box around every picture that paints it. Leave the background unpainted
(transparent, DCS parameter P2 = 1) so the cell's own colour shows. A transparent picture
alone is not enough: foot blends a new picture with the one under it, so the last frame
stays visible. Erase the picture's cells first, ECH per row with absolute moves (ECH paints
the current background, the cell's own style), then draw. Wrap the frame in synchronized
output so the erased cells never show without the picture. Paint the strokes with the
theme's colours (OSC 4, ended by DA1) where the text version uses ANSI colours.

## Terminal images never cross mosh

**Applies:** terminal · **Caught by:** `tmux display -p '#{client_termfeatures}'` (or the TUI's own image-protocol probe) run over the user's real connection, after a fresh attach · **Recorded cases:** 1

mosh keeps its own copy of the screen and sends only the changes, so sixel, kitty graphics
and every other image sequence are dropped before they reach the terminal; mosh closed both
requests as not planned. Before writing image setup steps or debugging "no images", ask
whether the user is on ssh or mosh. Over mosh, use the text fallback (half blocks) and say
images need plain ssh. tmux works out a client's features when it attaches, so after a
config change (`allow-passthrough on`, `terminal-features ',foot*:sixel'`) detach and
reattach before reading them again.

## Measure width per grapheme cluster

**Applies:** ratatui · **Seen on:** ratatui 0.30.0, ratatui-core 0.1.0 · **Caught by:** unit tests with CJK text, an emoji family sequence and a name of combining marks · **Recorded cases:** 2

Text in a cell grid is measured in columns, not characters or bytes: CJK characters
take two. Iterate grapheme clusters and measure each with the string-width function
(`UnicodeWidthStr::width`), which is what ratatui does; adding per-character widths
gives a different answer for emoji joined with zero-width joiners or followed by a
presentation selector. A wide cluster that would straddle the cut is dropped and padded
with a space. Cap the bytes as well as the columns: a name of zero-width marks has
width 0 and any length. Glyphs from a font's private-use area report width 1 whatever
the font draws.

## No set_string per glyph in a hot painter

**Applies:** ratatui · **Seen on:** ratatui-core 0.1.2 · **Caught by:** mean draw time per frame from a diagnostic line · **Recorded cases:** 1

`Buffer::set_string` segments its text into graphemes and measures widths on every
call. For a painter that writes single known-width glyphs thousands of times a frame,
set the cell directly. Do not write blanks into a buffer the frame already handed over
cleared, and look colours up once per row or from a table, not per cell.

## Scroll and cursor arithmetic saturates

**Applies:** general · **Caught by:** render tests with an empty list and a list shorter than the window · **Recorded cases:** 1

"Last index" is `len.saturating_sub(1)`; "maximum scroll" is
`lines.saturating_sub(height)`. Every list, popup and cursor meets the empty case and
the short case.

## The input's scroll bound is the draw's

**Applies:** general · **Caught by:** a test that scrolls to the end, then once back, and reads the drawn window · **Recorded cases:** 2

A text box scrolled by keys and the wheel has one maximum offset, `lines - page`, and
the page is what the draw showed. When the input clamps at `lines - 1` and the draw at
`lines - page`, the stored offset runs past the last page: the screen stops, the number
keeps going, and every key back first lowers an offset nobody sees. Record the drawn
page in the box's state (a `Cell` when the draw holds it by shared reference), clamp the
input to it, and fall back to the old bound only before the first draw.

## Escape control characters in outside text

**Applies:** terminal · **Caught by:** a drawn-screen test with real files whose names hold an ESC sequence, U+0085, U+2028, a tab and a byte that is not UTF-8: every drawn character `isprintable()`, and each row's column starts at one offset · **Recorded cases:** 1

A file name (any outside text) may hold every byte but `/` and NUL. Draw it through one
escaper: C0 and C1 controls, DEL, U+2028/U+2029, the direction controls (U+202E and its
kind) and the surrogates `os.fsdecode` makes of non-UTF-8 bytes become `\x1b`, `\x85`,
`\u202e`, `\xff`. Raw, an ESC sequence acts on the terminal, a newline lets a name draw a
line of its own that reads like one of yours, U+202E can show `gpj.exe` as `exe.jpg`, the
controls throw the column widths off, and a surrogate cannot be encoded at all. Only a
message of several lines keeps its line breaks, and a name is escaped before it goes into
one. Zero-width and look-alike characters pass: two names can still look the same. Machine
output (JSON) keeps the real name.

```python
# BAD: the name goes to the screen as it is
table.add_row(Text(path.name), "queued")
```

```python
import os
import re

# What a terminal acts on instead of drawing, or cannot encode. \u061c, \u200e, \u200f,
# \u202a-\u202e and \u2066-\u2069 change the direction of the text around them.
UNPRINTABLE = re.compile(
    "[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u2028-\u202e\u2066-\u2069\ud800-\udfff]"
)


def _escape(m: re.Match) -> str:
    code = ord(m.group())
    if 0xDC80 <= code <= 0xDCFF:  # os.fsdecode's stand-in for byte code - 0xDC00
        return f"\\x{code - 0xDC00:02x}"
    return f"\\x{code:02x}" if code <= 0xFF else f"\\u{code:04x}"


def printable(text: str) -> str:
    """Escape what a terminal would act on, line breaks too: a name, a cell, a row."""
    return UNPRINTABLE.sub(_escape, text)


def printable_message(text: str) -> str:
    """Keep line breaks; a name in the message has been through printable() before."""
    return "\n".join(printable(line) for line in text.split("\n"))


name = os.fsdecode(b"esc\x1b[31mred\xc2\x85\xff.mkv")
shown = printable(name)
assert shown == "esc\\x1b[31mred\\x85\\xff.mkv"
assert all(c.isprintable() for c in shown)
assert printable("a\nb\u202egpj.exe") == "a\\x0ab\\u202egpj.exe"
assert printable_message("failed:\n" + printable("a\nb")) == "failed:\na\\x0ab"
print(shown)
```

## A cut path keeps its name

**Applies:** general · **Caught by:** a drive under a long root; fixtures under a short temp path never show it · **Recorded cases:** 4

A path on a row is read from its end: the file name and the folders nearest it. When it
does not fit, cut it from the left (`.../b/c/name.ext`), counting cells, never from the
right: a right cut leaves every row of a list showing the same prefix and no name. Run
one check under a deep root, since a test's temp folder is short enough to hide it. A
row that pairs two paths (`from -> to`) is built from its parts: the name whole, each
folder cut alone around the arrow; one middle cut of the joined line lands on the name
and the arrow.
A message is read from its start the same way: when it shares a line with a field that
cuts it on the right (a border holding an alert and the free space), its verdict comes
first and the long path after it.

## A new strip takes a row of its own, not a landmark's place

**Applies:** general · **Recorded cases:** 1

A user finds their place by landmarks that never move: the folder path in a pane's top
border, the status on the last row. A feature that needs room (a tab strip, a breadcrumb,
a filter bar) and takes a landmark's cells moves the landmark only while the feature
shows, so the landmark jumps the moment the feature appears. Give the feature a row of its
own by default, and keep the compact form, the feature in the landmark's place, as a
setting for users who want the row back.

## Text in a shared border gets the width the rest leaves

**Applies:** general · **Caught by:** a drive at the user's width with the footer showing; a test that renders the text alone never shows it · **Recorded cases:** 1

A message drawn into a border line that also carries another item (a disk-usage figure,
a clock, a key hint) has only the cells that item leaves, not the line's width. Fix it at
the drawing, not per message: wrap or move a message that does not fit, or let the other
item yield while a message shows. Test the longest message with the other item present,
at the narrowest width in use; shortening one message leaves the next long one to be cut.

## An overlay renders after everything it covers

**Applies:** ratatui · **Seen on:** ratatui 0.30.2, ratatui-core 0.1.2 · **Caught by:** a toast shown in a pty at a height where a view's row crosses it, read from the screen · **Recorded cases:** 2

A frame is one buffer, and the widget that writes a cell last owns it. An overlay (a
toast, a popup, a dialog's error) renders after the view, the status line and any dialog
it may cover, as the last call of the frame's render. `Clear` under the overlay does not
help when the overlay comes first: it only wipes what was drawn before it. Rendered first,
the overlay shows wherever later widgets leave a cell alone, so it looks right over empty
space and is cut where a later widget writes text. Test it at a size where a view's text
row crosses the overlay, and run the test with the old order once to see it fail. The
other way round too: a message moved off a border or status line into a box inside a view
is covered by whatever dialog is in front of that view. While a dialog is open the message
stays on a line the dialog leaves in sight, or goes into the dialog.

```rust
// BAD: the toasts first, then the view that writes over them.
ToastsOverlay.render(area, buf, state);
EditorView.render(view_area, buf, state);
```

## A box that takes rows from a list gives the scroll back when it goes

**Applies:** general · **Caught by:** a render test: the cursor on the last row, the box drawn, the box gone, the list's first row as before · **Recorded cases:** 1

A box drawn over the foot of a list shortens the list's window. With the cursor near the foot the list scrolls
up so the cursor's row stays in sight; that is right. When the box goes, the window is long again, and a list that
only ever scrolls to keep the cursor in sight has no reason to scroll back: it stays scrolled up, with empty rows
under its last entry, and the user sees the listing jump for a message they only dismissed. Remember the scroll
the box changed (the offset before, the offset it set); when the box goes and the offset is still the one it
set, put the old one back. If the user moved the list meanwhile, leave it.

## A box sized by its item count is clamped to the screen and scrolls to its cursor

**Applies:** ratatui · **Seen on:** ratatui 0.30.2, ratatui-core 0.1.2 · **Caught by:** a render test at the smallest supported height with the cursor on the last item · **Recorded cases:** 1

A dropdown, a picker or a list box drawn as tall as its items plus borders runs off the screen once the list grows
or the terminal is short. ratatui clips what falls outside the area without a word, so the last items are never
drawn and a cursor moved onto them is invisible. Clamp the box to the area it opens in, draw the window of items
that holds the cursor, mark the side with more (` more ` in the border), and offset each click zone by the window's
first item.

## A block's style covers its whole area, not its border

**Applies:** ratatui · **Seen on:** ratatui 0.30.2 · **Caught by:** a test that reads the style of a cell of the text, or a capture with its colours (`tmux capture-pane -e`) · **Recorded cases:** 1

`Block::style`, and with it every `Stylize` shorthand on a block (`.dim()`, `.red()`,
`.on_black()`), paints all of the area the block is drawn on, inside too. What is drawn into
`inner(area)` afterwards sets only the colours it names and adds its modifiers, so a `DIM` or
`BOLD` from the block stays on all of the text. A line that is only a frame gets
`border_style`; a title `title_style`.

```rust
// BAD: the pane's text is dim as well
let edge = Block::new().borders(Borders::LEFT).dim();
```

```rust
use ratatui::style::Style;
use ratatui::widgets::{Block, Borders};

/// Only the line is dim.
pub fn edge() -> Block<'static> {
    Block::new()
        .borders(Borders::LEFT)
        .border_style(Style::new().dim())
}
```

## A screen reader hears the diff, not the screen

**Applies:** ratatui · **Seen on:** ratatui 0.30.2, ratatui-core 0.1.2, crossterm 0.29.0 · **Caught by:** the kernel's speakup on a Linux console with its soft synthesizer's text logged (`speakup_soft`, `/dev/softsynthu`), and the program's raw bytes from a pty · **Recorded cases:** 2

A console screen reader such as speakup speaks the characters a program writes, in the
order it writes them. ratatui's diff writes only the cells that changed and moves the
cursor over the rest, and a cursor move is not a space to the reader. Words written over
unchanged blank cells reach the synthesizer glued ("verify the copy" as
"verifythecopy"); a letter equal to the cell under it is never sent ("b background" as
"bbackgroud"); a ticking counter is spoken as the digits that changed ("5770", "4039");
a status line that goes from "b.txt 5" to "big.bin 120.0M" is spoken as "ig.bin
120.0M". Nothing on the screen is wrong, so no screenshot or buffer test sees it. For a
reader mode: write a changed line whole, from its first changed word to its last,
spaces included; write a ticking counter as one whole line every few seconds. On a key
press speakup drops what it was saying and reads one line: in its default mode the line
under the hardware cursor, hidden or not, and in highlight tracking the text drawn in the
highlight colour. So park the hidden cursor on purpose after every frame, on the focused
item (the cursor row's name, the focused field, after the caret), never where the last
write ended; and keep one thing in the highlight colour at a time, dimming the pane's bar
while a menu or a box has focus. Box-drawing and block characters and private-use icons
are silent in espeak-ng; another synthesizer may speak them.

## Header lines in a list: the cursor stays an entry index, only drawing, scrolling and the mouse count lines

**Applies:** general · **Caught by:** unit tests over the line map, a pty test that clicks the row under a header · **Recorded cases:** 1

The cheap way to put `Today` and `Yesterday` into a file list is to add rows of another kind to the list. Then every
place that takes the cursor for an entry (marks, a range, "N of M", select by pattern, the copy) has to ask what it is
standing on, and the one that forgets copies the wrong file. Keep the list as it is and make the headers when drawing:
one function gives, for the sorted entries, the lines with their entry or their header. Drawing, "keep the cursor in
sight", page keys and hit zones read that map; nothing else knows.

Three things bite. A click that is turned into N cursor steps must count entries, not lines. The first entry of a
group wants its header in sight too when the cursor moves up to it. And a view that scrolls by columns or by rows of
tiles divides the offset, so one header line is rounded away.
