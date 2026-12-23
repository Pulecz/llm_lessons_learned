# Web pages: htmx

## Give every htmx.ajax call its own source: calls without one share the body's queue, and htmx drops the middle ones

**Applies:** htmx · **Seen on:** htmx 2.0.11, Chromium 155.0.8059.84, Firefox 158.0.1 · **Caught by:** a browser test that checks every target after one event · **Recorded cases:** 1

`htmx.ajax(verb, path, {target})` without a `source` sends the request from `document.body`.
htmx keeps one request in flight per source element and queues the others with its default
`last` strategy: a new request replaces whatever is queued. So several calls in a row without a
source send the first and the last, and every call in between is dropped: no error, no event.
When one event refreshes several parts of a page, give each call its own `source` (its target
works), or fetch once and update the other parts from that response (`hx-swap-oob`).

```js
// BAD: all three share document.body's queue; the middle request is dropped
for (const [id, path] of parts) {
  htmx.ajax("GET", path, { target: id, swap: "innerHTML" });
}
```

```js
const parts = [["#toolbar", "/toolbar"], ["#deck", "/deck"], ["#panel", "/panel"]];
for (const [id, path] of parts) {
  // Each target is its own source, so each request has its own queue.
  htmx.ajax("GET", path, { source: id, target: id, swap: "innerHTML" });
}
```

## Content htmx swaps in works only after settle: act on htmx:afterSettle, and make a test wait for it

**Applies:** htmx|playwright · **Seen on:** htmx 2.0.11, playwright 1.63.0, Chromium 155.0.8059.84, Firefox 158.0.1 · **Caught by:** a test driver that waits until no `htmx-request`, `htmx-settling`, `htmx-swapping` or `htmx-added` class is on the page before each step · **Recorded cases:** 1

htmx puts new content into the page at swap time but processes it in its settle step,
`htmx.config.defaultSettleDelay` (20 ms) later: only then are its `hx-*` attributes wired and
its `[autofocus]` element focused. A click on a new button before settle sends nothing, and keys
typed before settle go to whatever had focus. A person is never that fast; a test driver and a
script on `htmx:afterSwap` are. Script that touches new content runs on `htmx:afterSettle`, and
a browser test waits for a settled page before each step. Do not focus `[autofocus]` yourself:
htmx does it at settle, while the browser's own autofocus ignores content inserted after
something already has focus.

```js
// BAD: at afterSwap the new button is in the page but not wired; this click sends nothing
document.addEventListener("htmx:afterSwap", () => document.getElementById("go").click());
```

```js
document.addEventListener("htmx:afterSettle", (e) => {
  // Settled: the new content's hx-* attributes are wired and its [autofocus] field has focus.
  const go = e.detail.target.querySelector("#go");
  if (go) go.click();
});
```

```python
SETTLED = "document.querySelectorAll('.htmx-request, .htmx-settling, .htmx-swapping, .htmx-added').length === 0"


def settled_step(page, act):
    """Run one test step on a page that htmx has finished swapping and settling."""
    page.wait_for_function(SETTLED)
    act()
    page.wait_for_function(SETTLED)
```

## A write answers with the list alone; a side panel of counts reloads itself after the swap, and the page is timed before and after a redesign

**Applies:** htmx, http, axum · **Caught by:** a bench of the list page and a write, run before and after the redesign against the budget · **Recorded cases:** 1

A page that adds a side panel (counts per report, a sidebar of projects) and renders it into every answer
makes every write pay for the panel's reads, and those reads may wait on each other or on the write. Answer a
write with the main fragment only. Let the panel reload itself: it listens for an event the answer names in a
header and fetches its own fragment from its own route. `HX-Trigger-After-Swap` fires that event once the
list is swapped in; a plain `HX-Trigger` fires it as the answer arrives, so the panel's request goes out
just before the swap. Render the panel only into full pages, and give it `hx-disinherit="*"` so its own
`hx-get` and `hx-swap` do not pass to its links. A redesign that adds such a panel is timed before and after
it, against the page's budget.

```html
<!-- The rail fetches itself when an answer names "rail-stale"; its links inherit nothing from it. -->
<nav id="rail" aria-label="Reports" hx-get="/rail" hx-trigger="rail-stale from:body" hx-swap="outerHTML" hx-disinherit="*"><a id="next" href="/?report=next">Next 12</a></nav>
```

```rust
use axum::{http::HeaderName, response::{Html, IntoResponse}};

// A write answers with the list alone. The rail, the panel of counts beside it, asks for itself
// once the list is swapped in: HX-Trigger-After-Swap fires its `rail-stale` after the swap,
// where a plain HX-Trigger fires as the answer arrives, before it.
const AFTER_SWAP: HeaderName = HeaderName::from_static("hx-trigger-after-swap");

async fn add() -> impl IntoResponse {
    // ... the write, then the list of the view that sent it
    let list = "<ul><li>a</li><li>buy milk</li></ul>".to_string();
    ([(AFTER_SWAP, "rail-stale")], Html(list))
}

async fn rail() -> Html<String> {
    // the counts, computed only here and in full pages
    Html(r#"<nav id="rail" hx-get="/rail" hx-trigger="rail-stale from:body" hx-swap="outerHTML" hx-disinherit="*"><a href="/?report=next">Next 13</a></nav>"#.into())
}
```

## Under a CSP without 'unsafe-inline', turn off htmx 2's includeIndicatorStyles in its config meta: by default htmx inserts an inline style, and every page that loads it sends a report

**Applies:** htmx, http · **Seen on:** htmx 2.0.11, Firefox 161.0.1, Chromium 158.0.8127.107 · **Caught by:** a browser test that serves the pages with a `report-uri` and fails on any report · **Recorded cases:** 1

When htmx 2 starts, it inserts a `<style>` element for its request indicators. A
Content-Security-Policy whose `style-src` (or `default-src`) lacks `'unsafe-inline'` refuses
it, and both browsers send a `style-src-elem` report with `blocked-uri: inline` for every page
that loads htmx. Nothing on the page looks wrong. Turn it off with
`"includeIndicatorStyles": false` in the `htmx-config` meta. If the pages show indicators, style
`.htmx-indicator` in their own stylesheet.

```html
<meta name="htmx-config" content='{"includeIndicatorStyles":false}'>
<script src="/htmx.min.js"></script>
```

## Under a tidy gate, write htmx attributes as data-hx-*: tidy calls hx-* proprietary, and htmx reads both

**Applies:** htmx, html · **Seen on:** htmx 2.0.11, HTML Tidy 5.8.0, Firefox 161.0.1, Chromium 158.0.8127.107 · **Caught by:** `tidy -q -e` on every generated page · **Recorded cases:** 1

A page under a tidy gate (see "A page the browser renders proves nothing about its markup") fails
on every htmx attribute spelled the short way. tidy 5.8 warns `<div> proprietary attribute
"hx-get"`, once for each attribute. htmx reads the same attribute with a `data-` prefix, and
`data-*` is valid HTML, so tidy says nothing about it. Write `data-hx-*` everywhere a page
carries one. tidy's warning then catches a bare `hx-` that slips back in. Selectors in the
page's script and in its tests match the spelling the page uses.

```html
<!-- BAD -->
<div id="t" hx-get="/frag" hx-trigger="load">waiting</div>
```

```html
<div id="t" data-hx-get="/frag" data-hx-trigger="load">waiting</div>
```

## Swap a designed error status without htmx's error flag: with error: true htmx calls console.error for each such answer, and a console-clean gate fails a page that works

**Applies:** htmx · **Seen on:** htmx 2.0.11, Firefox 161.0.1, Chromium 158.0.8127.107 · **Caught by:** a browser test that fails on any console error · **Recorded cases:** 1

By default htmx 2 swaps no 4xx or 5xx answer. Its default `responseHandling` ends with
`{"code":"[45]..","swap":false,"error":true}`. A form that answers a refusal as a 422 page, with
the fields kept and the error beside them, needs an entry that swaps that status. If that entry
keeps `"error": true`, htmx swaps the page and also calls `console.error("Response Status Error
Code 422 from /path, ...")` for every such answer. A gate that fails on console errors then
fails a page that does exactly what it was designed to do. Leave the flag off the statuses the
pages answer on purpose, and name each of them: an entry that swaps every status also puts a
proxy's 500 page into the box, and the console stays silent. Keep htmx's own `[45]..` entry last.
It swaps nothing and shows the person nothing, so let the page say it from `htmx:responseError`.

Chromium also logs a "Failed to load resource" line of its own for a 4xx answer. That line is a
different message, and the gate allows it by status.

```html
<!-- BAD -->
<meta name="htmx-config" content='{"responseHandling":[{"code":"422","swap":true,"error":true},{"code":"...","swap":true}]}'>
```

```html
<meta name="htmx-config" content='{"includeIndicatorStyles":false,"responseHandling":[{"code":"204","swap":false},{"code":"[23]..","swap":true},{"code":"422","swap":true},{"code":"[45]..","swap":false,"error":true}]}'>
```

## An element that loads itself inside a form inherits the form's hx-target: give it hx-target="this"

**Applies:** htmx · **Seen on:** htmx 2.0.4, Chromium 158.0.8127.107 · **Caught by:** a browser test that checks where each answer lands · **Recorded cases:** 1

htmx inherits `hx-target` (and `hx-swap`) from the nearest ancestor that sets it. A part of
a form that fetches itself (`hx-trigger="load"` on a row group, a lazy panel) has no target
of its own, so its answer goes to the form's: the status line, a result box. Nothing fails:
the request answers 200, the answer replaces the wrong element, and the part keeps showing
its placeholder. Give every self-loading element inside a form `hx-target="this"`, or
`hx-disinherit="*"` on it when it sets none of its own.

```html
<!-- BAD: the row group takes the form's target; its rows replace the status line -->
<form hx-post="/pick" hx-target="#status">
  <table><tbody hx-get="/rows/a" hx-trigger="load" hx-swap="outerHTML">
    <tr><td>Asking a...</td></tr></tbody></table>
</form>
<p id="status"></p>
```

```html
<form hx-post="/pick" hx-target="#status">
  <table>
    <!-- Its own target: the answer replaces this row group, never the form's status line -->
    <tbody hx-get="/rows/a" hx-trigger="load" hx-target="this" hx-swap="outerHTML">
      <tr><td>Asking a...</td></tr></tbody>
  </table>
</form>
<p id="status"></p>
```
