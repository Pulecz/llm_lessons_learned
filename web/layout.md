# Web pages: layout

## Dates and ages in a table cell never wrap

**Applies:** css · **Caught by:** a browser test that counts the line boxes of each `<time>` (`getClientRects().length`) beside a long cell, at a desktop width and at phone width, and asserts the cell's computed `white-space` · **Recorded cases:** 1

A date, an age or a grouped number (`10 556`) in a table cell gets `white-space: nowrap`. A table gives every row the
same column widths, and a long cell in one row takes the spare width, so an unguarded date
column is left at its narrowest: one word per line, on every row, short rows too. Put the
rule on every `time` in a table cell, not on a list of tables: a list misses the next one.

```css
/* BAD */
table.log time,
table.refs time {
  white-space: nowrap;
}
```

```css
td time {
  white-space: nowrap;
}
```

## A fieldset shrinks only with min-width: 0: by default it is as wide as its widest content

**Applies:** css · **Seen on:** Firefox 159.0.1, Chromium 156.0.8078.79 · **Caught by:** a browser test that loads each page at 390 px and fails when the document is wider than the window · **Recorded cases:** 1

A `<fieldset>` keeps the default `min-inline-size: min-content`, so it is never narrower than
its widest unbreakable content: a text input with a `size`, a long word, a row of chips. In a
narrow column or on a phone it then pushes past its container, and the whole page scrolls
sideways, where a `<div>` in the same place would have shrunk. Give the fieldset `min-width: 0`,
and its text inputs `max-width: 100%` with `box-sizing: border-box`.

```css
/* BAD */
fieldset { margin: 0; }
```

```css
fieldset {
  margin: 0;
  min-width: 0;
}

fieldset input[type="text"] {
  max-width: 100%;
  box-sizing: border-box;
}
```

## A row of buttons that must stay one row gets flex: none and white-space: nowrap: a flex item shrinks to its narrowest button

**Applies:** css · **Caught by:** a browser test that collects the distinct tops of the row's buttons (one top for all of them) at a desktop width and at 390 px, and checks that nothing in the surrounding row passes its container's edge; for a bar of links, one that reads every link's height and the bar's rows with the widest label the page meets (a count of four digits), at the width it must fit and at one it cannot; for one-word labels on a page with `overflow-wrap: anywhere`, one that counts each label's line boxes (a Range over its text, `getClientRects().length === 1`) on every page at the phone's width · **Recorded cases:** 3

A group of inline buttons that reads as one control (rating stars, a pager, a segmented toggle) put inside a flex
row is a flex item, and a flex item may shrink to its min-content width: for inline buttons, the widest single
button. Squeezed, the group turns into a column, one button per line. Give the group `flex: none` and
`white-space: nowrap` where the group is defined, so every row it sits in keeps it whole, and let the row around it
wrap (`flex-wrap: wrap`) so the other items move to a second line instead of out of the box. This is the flex form
of the table case in "Dates and ages in a table cell never wrap" above. A single link of a top bar is the same case:
a bar without `flex-wrap` that grows past the window shrinks one link to its widest word, and a label such as
"Inbox (3)" breaks onto two lines; with the wrap, whole links move to a second row. A check that the bar fits
measures every link with a label as long as real use gives it, never the first link on a test catalog with empty
counts. On a page that sets `overflow-wrap: anywhere` (or `break-word`) a squeezed one-word link does not grow
past the edge: its word breaks inside the window, so a width check (scrollWidth, every control inside the window)
passes it; count each label's line boxes instead.

```css
/* BAD */
.meta-top { display: flex; }
.stars { letter-spacing: 3px; }
```

```css
.meta-top { display: flex; flex-wrap: wrap; }
.stars { letter-spacing: 3px; white-space: nowrap; flex: none; }
```

## A select is as wide as its longest option: give it max-width: 100% in any narrow box

**Applies:** css · **Seen on:** Firefox 159.0.1, Chromium 156.0.8078.79 · **Caught by:** a browser test that opens the dialog at a 390 px window and checks each control's right edge · **Recorded cases:** 2

A `<select>` takes the width of its longest option, whichever option is shown, and a text
input takes the width of its `size`. Neither shrinks to its container, so in a dialog or a
narrow column on a phone one long option pushes the box, and the page, past the window. No
fieldset is needed for this: the fieldset lesson above is the same failure one level up.
Give every select and text input in a box that can get narrow `max-width: 100%` with
`box-sizing: border-box`. When the control sits in a label laid out as a flex row (a text and
its box side by side), that is not enough: a flex item does not shrink below its own width,
so the control also needs `min-width: 0`, and the label `max-width: 100%`.

```css
/* BAD */
.dialog select { font: inherit; }
```

```css
.dialog select,
.dialog input[type="text"] {
  font: inherit;
  max-width: 100%;
  box-sizing: border-box;
}
```

```css
/* BAD */
.filters label { display: inline-flex; gap: 6px; }
.filters input[type="text"] { max-width: 100%; box-sizing: border-box; }
```

```css
.filters label {
  display: inline-flex;
  gap: 6px;
  max-width: 100%;
}

.filters input[type="text"] {
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
}
```

## A page's own class names take a prefix the shared stylesheet does not use: grep for it first

**Applies:** css · **Seen on:** Firefox 160.0, Chrome for Testing 151.0.7922.34 · **Caught by:** a browser test that compares each picture's box with the picture's own shape and fails on any card text wider than its card (`scrollWidth > clientWidth`) · **Recorded cases:** 3

A class name is global: a page's own `<style>` and the shared stylesheet both style every element
that carries it. When a new page reuses a name another feature already styles, the rules merge: each
property the page does not set comes from the other feature, and nothing in either file looks wrong.
Before the first rule, grep the shared stylesheet for the prefix; pick one with no hit.
The same holds inside one page: a state class set on `body` (`.x-showall`) is named apart from any element's
class (`.x-all`, the button that sets it), or every selector for one matches both.

```css
/* BAD: shared.css already styles another feature's .rv-card */
.rv-card img { display: block; width: 100%; height: auto; object-fit: contain; }
```

```css
/* the page's own prefix: grep -c 'rrv-' shared.css printed 0 */
.rrv-card img {
  display: block;
  width: 100%;
  height: auto;
  object-fit: contain;
}
```

## A content-sized grid column beside a 1fr column leaves the 1fr none when the content is long: stack the two

**Applies:** css · **Caught by:** a browser test that measures the second column's width beside a long first cell, at a desktop width and at phone width · **Recorded cases:** 1

`grid-template-columns: minmax(0, max-content) minmax(0, 1fr)` reads as "the first as wide as it needs, the
second the rest". The rest is what the first leaves, and content that never ends (a path or a URL with no
spaces, held by `overflow-wrap: anywhere`) is as wide as the whole box, so the second track gets 0 px and its
text wraps after every letter. For a pair where either side can be long (a file and why it failed, a key and
its value), stack them: a flex column per item, each line the box's full width. Side by side only works with a
cap on the first track (`minmax(0, 40%)`) and a floor on the second. A test that checks the text is present
passes on the broken layout: it is all there, a letter a line. Measure the width.

```css
/* BAD: a long path takes the row, the reason's track gets 0 px */
.failed-list { display: grid; grid-template-columns: minmax(0, max-content) minmax(0, 1fr); }
.failed-list li { display: contents; }
```

```css
/* GOOD: each file a stack, path over reason, both the full width */
.failed-list { display: flex; flex-direction: column; gap: 8px; }
.failed-list li { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.failed-list .path, .failed-list .reason { overflow-wrap: anywhere; }
```

## A link keeps a link colour on every page: a base `a { color: inherit }` makes a link in muted text read as grey text, and pages built one at a time drift into many looks

**Applies:** css · **Recorded cases:** 1

A link has to look like a link wherever it sits. A base rule that resets links to their surrounding colour and drops
the underline (often written once to tame the toolbar) leaves every other link to opt back in block by block; each
block that forgets it shows its links as plain text, and inside a muted line as grey text. Give links one link
colour in the base rule and let the few places that must look plain (a toolbar item, a card) opt out instead.
Buttons the same: one button look, defined once, never restyled page by page. Both drift because pages are built one
feature at a time with nobody looking at the whole; a page that is new, or whose look changes, gets a design board
first, so the look is decided once and the pages move from their first look to a finished one over time.

```css
/* BAD */
a { color: inherit; text-decoration: none; }
```

## A grid with fixed cells names every child's area: an extra element takes the next free cell and pushes the rest out of theirs

**Applies:** css · **Seen on:** a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a browser test that measures the main element's box with every optional element on the page · **Recorded cases:** 2

A page laid out as a CSS grid with fixed rows and columns places each child in the next free cell, in
source order, unless the child names its own. An element added later (a banner, a notice) takes the cell
of the element that came after it, and every child after that moves one cell on. The main column can
land in a narrow rail, and a row sized `minmax(0, 1fr)` can shrink it to nothing. Give every child its
area by name (`grid-template-areas`, `grid-area`). Then an element with no area goes to a new row at the
end, out of place but visible, and the others keep their cells. An optional element goes inside a cell
that spans, such as the header. In a list whose rows line up under a head row, a cell some rows lack is
drawn in every row, empty where it has nothing, and the head names it.

```css
/* BAD: children are placed in source order; a banner added after .head takes .player's cell */
.page { display: grid; grid-template-columns: minmax(0, 1fr) 8px 300px;
        grid-template-rows: auto auto minmax(0, 1fr) auto; }
.bar, .head, .foot { grid-column: 1 / -1; }
```

```html
<style>
.page {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 8px 300px;
  grid-template-rows: auto auto minmax(0, 1fr) auto;
  grid-template-areas: "bar bar bar" "head head head" "player rail side" "foot foot foot";
}
.bar { grid-area: bar; } .head { grid-area: head; } .player { grid-area: player; }
.rail { grid-area: rail; } .side { grid-area: side; } .foot { grid-area: foot; }
</style>
<div class="page">
  <div class="bar">toolbar</div>
  <div class="head"><h1>title</h1><p class="banner">A match is waiting</p></div>
  <div class="player">player</div><div class="rail"></div><div class="side">sidebar</div>
  <div class="foot">footer</div>
</div>
```

## A box that scrolls inside a flex column shrinks to nothing: give it flex-shrink: 0, and test in a short window

**Applies:** css · **Seen on:** a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a browser test in a short desktop window that measures the box's height · **Recorded cases:** 1

A flex item normally refuses to shrink below its content: its automatic minimum size is the content's.
A box that scrolls (`overflow: auto` or `hidden`) has no such floor: its automatic minimum is 0. In a
column flex box of fixed height (a video, its bars, a strip of stills), a short window shrinks every
item, and the scrolling strip shrinks past its content until its stills are gone. Give the box that
scrolls `flex-shrink: 0`, and let the item that can give room (the video, with `min-height: 0`) give it.
Test in a window that is short, where the shrink happens, not only in one that is narrow.

```html
<style>
.viewer { display: flex; flex-direction: column; height: 100vh; }
.video { flex: 1 1 auto; min-height: 0; }
.strip { display: flex; overflow-x: auto; flex-shrink: 0; } /* scrolls sideways, never shrinks */
</style>
<div class="viewer">
  <video class="video" controls></video>
  <div class="strip"><img src="s1.webp" alt="still 1" width="140" height="80"></div>
</div>
```

## A picture that keeps its shape in a flex card gets height: auto and flex: none: height: 100% takes the cell's height

**Applies:** css · **Seen on:** Chromium of playwright-go; a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a browser test that reads each picture's rendered ratio in every view · **Recorded cases:** 1

A card laid out as a flex column in a grid cell is as tall as its row, and the row's tallest card sets
that. A picture in it with `height: 100%` takes the card's height, not the height its `aspect-ratio`
asks for. So a card with fewer text lines than its neighbours stretches its picture, and a card with
more squeezes it. Give a picture that must keep its shape `height: auto` (the width and `aspect-ratio`
set the height) and `flex: none`, so the column neither stretches nor shrinks it. Only a browser shows
it: a test that reads the picture's rendered width and height in each view catches it, and a handler
test or a DOM test without layout cannot.

```css
/* BAD: the picture takes the card's height, which the row's tallest card sets */
.card img { width: 100%; height: 100%; aspect-ratio: 1; object-fit: cover; }
```

```html
<style>
.card { display: flex; flex-direction: column; }
.card img { width: 100%; height: auto; flex: none; aspect-ratio: 1; object-fit: cover; }
</style>
<div class="card"><img src="p.webp" alt="Jane Doe" width="200" height="200"><p>Jane Doe</p></div>
```

## A rule for a card's picture reaches every picture nested in the card: select the card's own picture, not every img below it

**Applies:** css · **Seen on:** Chromium of playwright-go; a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a browser test that reads the nested picture's box and transform · **Recorded cases:** 2

A descendant selector (`.cell img`) styles every picture inside the card: the card's own cover, and a
logo, an avatar or an icon added inside the card later. The new picture takes the cover's sizes and its
hover zoom. Its own rule (`.slogo img`) loses whenever it comes earlier or is less specific. Select the
card's own picture by a class or a child combinator (`.cell > .pic`), so a picture nested deeper is not
hit, and test a nested picture by reading its box and its computed `transform` in a browser.
`!important` on the nested picture's sizes also wins, but leaves the next nested picture to meet the
same trap.
The trap is not only pictures': a rule for any wrapper element (a code line's `span`) reaches the same
element nested inside it (a highlighter's word spans). Select the wrapper by something only it has
(`span[id]`).

```css
/* BAD: every picture in the card gets the cover's sizes and zoom */
.cell img { width: 100%; height: 100%; aspect-ratio: 1; object-fit: cover; }
.cell:hover img { transform: scale(1.04); }
```

```html
<style>
.cell > .pic { width: 100%; height: auto; aspect-ratio: 1; object-fit: cover; }
.cell:hover > .pic { transform: scale(1.04); }
.slogo img { max-width: 100%; max-height: 100%; object-fit: contain; }
</style>
<div class="cell">
  <img class="pic" src="cover.webp" alt="Video title" width="200" height="200">
  <p><span class="slogo"><img src="logo.webp" alt=""></span>Studio</p>
</div>
```

## A theme with a dark set declares color-scheme in the same block: the browser's own fields and scrollbars stay light without it

**Applies:** css, firefox, chromium · **Seen on:** Firefox 157.0.1 (both projects); a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a browser test in a dark session that reads `colorScheme` and a field's background · **Recorded cases:** 2

Dark colour tokens restyle what the page draws. The browser still draws its own parts (text fields,
selects, checkboxes, scrollbars) for the scheme the page declares, and a page that declares none gets
`color-scheme: normal`, which is light. So a dark page shows white fields and a white scrollbar strip.
Declare `color-scheme` in the block that holds the tokens: `light dark` on `:root` for a theme that
follows the system, `dark` (or `light`) for a set that is only one. Test in a dark session: read the
computed `colorScheme`, and a field's background colour.

```css
/* BAD: dark tokens only; the browser's fields and scrollbars stay light */
@media (prefers-color-scheme: dark) { :root { --bg: #16181c; --fg: #e6e6e6; } }
```

```html
<style>
:root { color-scheme: light dark; --bg: #fff; --fg: #111; }
@media (prefers-color-scheme: dark) { :root { --bg: #16181c; --fg: #e6e6e6; } }
:root.only-dark { color-scheme: dark; } /* a theme with one set says which */
body { background: var(--bg); color: var(--fg); }
</style>
<p><input name="q" value="search" aria-label="search"></p>
```

## A code box that should scroll inside a table cell needs the cell capped: max-width: 0, or the whole page scrolls

**Applies:** css · **Seen on:** Firefox 157.0.1; a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a browser test that compares the page's `scrollWidth` with its `clientWidth` on a file with a long line · **Recorded cases:** 1

A table cell grows to its widest unbreakable content before anything inside it can scroll. A `pre` with
`overflow-x: auto` in a cell therefore never scrolls: the cell, the table and the page take the longest
line's width, and the whole page scrolls sideways. Give the cell `max-width: 0` (with the table at
`width: 100%`): the cell takes the rest of the row, and the long line scrolls inside its `pre`.

```css
/* BAD: the cell grows to the longest line first; the pre never scrolls, the page does */
table.blob pre { overflow-x: auto; }
```

```html
<style>
table.blob { width: 100%; border-collapse: collapse; }
table.blob td.code { max-width: 0; } /* takes the rest of the row; the long line scrolls in its pre */
table.blob pre { overflow-x: auto; margin: 0; }
</style>
<table class="blob"><tr><td class="num">1</td><td class="code"><pre>x = a very long line</pre></td></tr></table>
```

## A long unbroken string: overflow-wrap: break-word on the page, anywhere only on data cells

**Applies:** css · **Seen on:** Firefox 157.0.1; a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a width test with a 255-byte name and a 10,000-character run, and a screenshot of the table headers · **Recorded cases:** 2

A string with no break opportunity (a long filename, a hash, a run of one letter) widens whatever holds it.
`overflow-wrap: break-word` breaks a word only when it alone is wider than its line, but it does not
lower an element's minimum width, so a table column stays as wide as its longest word. `overflow-wrap:
anywhere` does lower it, so the column can shrink, but on the whole page it also lets every short word
break when space is tight ("Referenc/e" in a header). Put `break-word` on the page and `anywhere` on the
data cells that hold such strings.

```css
/* BAD: every element's minimum width drops, so short words in headers break too */
body { overflow-wrap: anywhere; }
```

```html
<style>
body { overflow-wrap: break-word; } /* an unbroken string breaks instead of widening the page */
td { overflow-wrap: anywhere; }      /* a long name narrows its column, not the page */
</style>
<table><tr><th>Name</th><th>Reference</th></tr><tr><td>a-very-long-file-name.txt</td><td>refs/heads/main</td></tr></table>
```

## A bare hidden attribute loses to any display rule: re-assert [hidden] for that class, and check the computed display in a browser

**Applies:** css · **Seen on:** Chromium of playwright-go; a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a real-browser test that reads the element's computed `display` or `checkVisibility()` · **Recorded cases:** 3

The `hidden` attribute hides an element only through the browser's own stylesheet, `[hidden] { display:
none }`. Any author rule that sets `display` on the element's class (`display: flex` on a bar) is more
specific and wins, so the element shows with `hidden` set. A script that toggles `hidden`, and a test that
reads the attribute, both look right. For each class that sets `display`, add `.cls[hidden] { display: none }`
(or toggle a class whose rule wins), and test the computed `display` in a real browser.

```css
/* Every part of the window that carries hidden stays hidden, whatever display its class sets. */
.modal [hidden] { display: none !important; }
```

```css
/* BAD: the class's display wins over the browser's [hidden] */
.edit-bar { display: flex; }
```

```html
<style>
.edit-bar { display: flex; gap: 6px; }
.edit-bar[hidden] { display: none; } /* the attribute wins again over the rule above */
</style>
<div class="edit-bar" hidden><button type="button">save</button><button type="button">cancel</button></div>
```

## Sticky sticks inside the nearest box with an overflow: a pane with overflow: auto that grows with its content never scrolls, so its sticky bar stays below the fold

**Applies:** css · **Caught by:** a browser test that fills the pane past the window and checks the sticky bar is inside the window · **Recorded cases:** 1

`position: sticky` sticks inside its nearest ancestor that has an `overflow` other than `visible`, not inside
the window. A sidebar given `overflow: auto` "so it scrolls", but no height limit, grows with its content and
never scrolls: the page scrolls instead, and a `bottom: 0` save bar at the sidebar's end stays where it is,
below the fold. Make the page one window tall, give the pane a grid track that cannot grow (`minmax(0, 1fr)`),
and give the pane `min-height: 0; overflow: auto`. Then the pane scrolls and the bar sticks to its bottom.

```css
/* BAD: overflow set, no height limit; the pane never scrolls and the sticky bar stays at its end */
.page { display: grid; grid-template-columns: 1fr 320px; }
.side { overflow: auto; }
.save { position: sticky; bottom: 0; }
```

```html
<style>
body { margin: 0; }
.page { display: grid; grid-template-columns: 1fr 320px; grid-template-rows: minmax(0, 1fr); height: 100vh; }
.side { min-height: 0; overflow: auto; } /* a pane that scrolls inside its track */
.save { position: sticky; bottom: 0; background: Canvas; }
</style>
<div class="page">
  <main>video</main>
  <aside class="side"><p>marker 1</p><div class="save"><button type="button">save</button></div></aside>
</div>
```

## A row of controls wraps, or it pushes controls past the right edge unseen: a browser test finds every control outside the window

**Applies:** css, playwright · **Caught by:** a browser test at each house width that lists every visible control whose right edge is past the window · **Recorded cases:** 2

A flex row of controls (a header with edit forms, a bulk bar) does not wrap by default. When its items no
longer fit, the ones at the end sit past the right edge: the page gets a sideways scroll nobody uses, and the
controls are simply not seen. Give such a row `flex-wrap: wrap` (and a count that must not shrink `flex:
none`). Test every visible control against the window's layout width at each width the pages must fit. A
popover hung from a button can run off a narrow window the same way: anchor it to the row's edge with a width
of `min(560px, calc(100vw - 32px))`.

```css
/* BAD: the forms at the end sit past the right edge */
.head { display: flex; gap: 8px; }
```

```ts
// Every control outside the window's layout width: a row that does not wrap pushes them there, unseen.
export function controlsPastEdge(doc: Document): string[] {
  const w = doc.documentElement.clientWidth;
  return [...doc.querySelectorAll<HTMLElement>("a, button, input, select, textarea")]
    .filter((e) => e.checkVisibility() && e.getBoundingClientRect().right > w + 0.5)
    .map((e) => e.outerHTML.slice(0, 80));
}
```

## A flex item will not shrink below its longest word: a name in a flex row gets min-width: 0, and the width test seeds a long unbroken name

**Applies:** css, playwright · **Seen on:** Chromium of playwright-go; a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a width test at every house width whose fixture holds a 140-character name with no space · **Recorded cases:** 2

A flex item's automatic minimum width is its content's: it never shrinks below its longest unbreakable
word. A name the user typed (an artist, a file, a tag) in a flex row with a button beside it therefore
pushes the row, and the page, as wide as the name. Let the row wrap, give the name `min-width: 0` and
`overflow-wrap: anywhere`. Fixture data with ordinary names never shows this: seed the width test with a long
name that has no space.

```css
/* BAD: the name's minimum width is its whole length; the row and the page grow to it */
.title { display: flex; gap: 8px; }
```

```html
<style>
.title { display: flex; flex-wrap: wrap; gap: 8px; }
.title .name { min-width: 0; overflow-wrap: anywhere; } /* may shrink below its longest word, then break */
</style>
<div class="title"><h1 class="name">NNNNNNNNNNNNNNNNNNNNNNNNNNNNNNNNNNNNNNNN</h1><button type="button">edit</button></div>
```

## A menu's pop placed from its button runs past a phone's right edge: under the phone width, position it against the full-width bar, never by measuring it when it opens

**Applies:** css, dom, chromium · **Seen on:** Chromium of playwright-go · **Caught by:** a real-browser test at 390 px that opens the menu after the bar has reflowed and reads the pop's box against `clientWidth` · **Recorded cases:** 2

A drop-down pop is `position: absolute; left: 0` inside its positioned menu, so it starts at its button and runs right
for its own width: a button in the right half of a phone's window takes the pop past the edge. Two fixes that look
right fail. Measuring the pop when it opens and shifting it is wrong as soon as the bar reflows while it is open (a
count's text grows and moves the button). `position: fixed` with `top: auto` puts the pop at its place in the page,
which is outside the window once the page has scrolled. Under the phone width, make the menu not positioned: the pop
then positions against the nearest positioned ancestor, a sticky bar as wide as the window, with `left` and `right`
at a margin and `top: auto` keeping its place under the button. Nothing is measured, so a reflow moves it along.

Above the phone width a pop as wide as the bar is wrong, so a measured fit stays there, and it runs again on every
reflow while the menu is open, not only when it opens: a `MutationObserver` on the bar's text, a `ResizeObserver` on
the bar, the window's resize and scroll. A test of the pop's box waits for that fit: the menu's `toggle` event, where
the fit runs, fires a task after the click, and a box read once right after the click is read before the script and
before the reflow.

```css
/* BAD: the pop starts at its button and runs past a phone's right edge */
.menu { position: relative; }
.menu > .pop { position: absolute; top: calc(100% + 4px); left: 0; white-space: nowrap; }
```

```html
<style>
.bar { position: sticky; top: 0; display: flex; flex-wrap: wrap; gap: 10px; }
.menu { position: relative; }
.menu > .pop { position: absolute; top: calc(100% + 4px); left: 0; min-width: 200px; }
@media (max-width: 600px) {
  .menu { position: static; } /* the pop now positions against the sticky bar */
  .menu > .pop { top: auto; left: 8px; right: 8px; min-width: 0; margin-top: 4px; }
}
</style>
<div class="bar"><span>2 selected</span><details class="menu"><summary>more</summary><div class="pop"><button type="button">rate</button></div></details></div>
```

## A percentage max-width inside a box its own content sizes caps nothing: cap a fixed-width field by the viewport

**Applies:** css · **Seen on:** Chromium 151.0.7922.34 (Chrome for Testing, playwright-go v0.6201.1); Firefox not run · **Caught by:** a browser test that loads the page at 390 px and fails when the document is wider than the window · **Recorded cases:** 1

A field given a fixed width (`textarea { width: 420px }`) inside a `<label>` that is a flex item, or any box whose
width comes from its content, is not tamed by `max-width: 100%`: the percentage resolves against the label, and the
label is as wide as the field, so the cap is the field's own width and the form stays 420 px on a 390 px phone. Cap
the field by something its content does not size: the viewport (`max-width: calc(100vw - 40px)`, the margin the page's
padding takes), with `box-sizing: border-box` so its border stays inside the cap.

```css
/* BAD */
.editor textarea { width: 420px; max-width: 100%; }
```

```css
.editor textarea {
  width: 420px;
  max-width: calc(100vw - 40px);
  box-sizing: border-box;
}
```

## A button's label in a fixed-width column may wrap, and a wider-font test widens the button itself: a button does not inherit letter-spacing

**Applies:** css, playwright · **Caught by:** a browser test that sets `letter-spacing` on each button, then requires every button to end before the next column · **Recorded cases:** 1

A button told never to wrap (`white-space: nowrap`) in a fixed-width column fits in the font it was built and
tested in. Another browser or system draws the same label a few pixels wider, and the button grows past its
column over whatever sits next to it. Let the label wrap inside its column: `max-width: 100%` and no `nowrap`.
A test of that has to make the text wider than the test browser draws it, and the obvious way fails: a button
does not inherit `letter-spacing` (each browser's own stylesheet resets it to `normal` on form controls), so
spacing set on the container leaves every button as it was and the check passes on the broken rule. Set the
spacing on the buttons themselves, measure, then take it off.

```css
/* BAD: fits only in the font it was made in */
.act { width: 168px; }
.act button { white-space: nowrap; }
```

```css
/* GOOD: the label wraps inside its column, whatever the font */
.act button { max-width: 100%; text-align: left; overflow-wrap: break-word; }
```

## A 3D view fitted to less than its bounding sphere cuts the model off: fit the whole sphere, and test that no drawn pixel touches the canvas border

**Applies:** general · **Caught by:** a browser test that reads the canvas back and counts the drawn pixels on its outer two pixels, which must be none, in the default view and the exploded one · **Recorded cases:** 1

A camera that frames a model by its bounding sphere stands at `radius / sin(half the narrower
field of view)` or further; any factor below 1 on that distance lets a box's near corner leave
the picture. A check that the canvas is not blank passes such a picture: count the drawn pixels
on the border, and look at the screenshot.

```js
// BAD: 0.9 of the distance that fits the sphere
const dist = radius * 0.9 / Math.sin(half);
```

```js
// GOOD: the whole bounding sphere stays in view, whatever the aspect ratio
export function fitDistance(radius, fovDeg, aspect) {
  const halfV = fovDeg * Math.PI / 360;
  const halfH = Math.atan(Math.tan(halfV) * aspect);
  return radius / Math.sin(Math.min(halfV, halfH));
}
```

## A state's colour loses to the column's: a rule for a cell in a state names everything the column's rule names, and a browser test compares the two states

**Applies:** css · **Caught by:** a browser test that reads the computed `color` of the same cell in two states and requires them to differ · **Recorded cases:** 1

`table.issues td:nth-child(2)` paints a column and weighs a class, a pseudo-class and two elements.
`.closed > td:nth-child(2)`, written below it to mute a closed row, weighs one element less, so it never
wins, and being later in the file does not help. The rest of the row mutes as meant, which hides the one cell that does
not. Write the state's rule as the column's rule plus the state: `table.issues .closed > td:nth-child(2)`.

```css
/* BAD: (0,2,1) loses to table.issues td:nth-child(2), (0,2,2) */
.closed > td:nth-child(2) { color: var(--muted); }
```

```css
/* GOOD: (0,3,2) */
table.issues .closed > td:nth-child(2) { color: var(--muted); }
```
