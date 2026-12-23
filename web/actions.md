# Web pages: actions

## What looks clickable acts on a click: a pointer cursor goes only on a link or a button

**Applies:** html, css, dom · **Recorded cases:** 1

`cursor: pointer` promises the person that a click does something. Put on a picture that only
plays a preview on hover, it promises a page that never opens. Either make the element a real
link or button, with the cursor the browser gives it, or leave the default cursor. When the same
element also previews on a touch screen, where a tap is the only way to start a hover preview,
the tap must not follow the link: on a pointer event of type `touch`, the click handler calls
`preventDefault()` and toggles the preview; a mouse click still follows the link. A link that opens
a page beside a dialog the person is filling in takes `target="_blank" rel="noopener"`, so the
dialog stays. A probe in headless Firefox 159.0.1 (the handler below on a link, on localhost): a
`pointerdown` of type `touch` and then a click toggled the preview and stayed on the page; a
`pointerdown` of type `mouse` and then a click opened the link.

```css
/* BAD: a pointer on an element whose click does nothing */
.strip .poster { cursor: pointer; }
```

```html
<a class="poster" href="/media/42" target="_blank" rel="noopener" title="clip 3: open in a new tab">
  <img src="/thumb/42" alt="clip 3">
</a>
```

```ts
/** A poster that previews on hover and opens its page on a mouse click; a tap previews. */
export function attachTap(poster: HTMLElement, toggle: () => void): void {
  let touched = false;
  poster.addEventListener("pointerdown", (e) => {
    touched = e.pointerType === "touch";
  });
  poster.addEventListener("click", (e) => {
    if (!touched) return; // a mouse click follows the link
    touched = false;
    e.preventDefault(); // a tap stays on the page and plays the preview
    toggle();
  });
}
```

## A page that asks for a delete shows each thing it deletes the way the person tells them apart

**Applies:** html, css · **Recorded cases:** 1

A preview of a bulk delete is where the person checks the plan before nothing can be undone. If
it lists the copies to keep and to delete as paths and sizes, the person cannot check what matters
to them: which picture is kept. Show each row in the form the person judges it by: a picture for a
picture, a poster for a video. For pictures that may differ only at their edges (a crop, a border,
a watermark), show the whole picture, `object-fit: contain` in a fixed box; `cover` fills the box by
cutting the edges off, which is fine for a poster strip and hides exactly what tells two copies
apart. A probe in headless Firefox 159.0.1: a 200 by 100 picture with 20 px red edges, drawn in a
128 by 96 box, kept 0 red pixels under `cover` and 1664 under `contain` (about the two 12.8 by 64
edges).

```html
<!-- BAD: a row to delete, as text only -->
<div class="row delete"><span>delete</span><code>/pictures/set/0042.png</code> 812 KB, 1600x1200</div>
```

```html
<div class="row delete">
  <span class="verdict">delete</span>
  <a class="cover" href="/media/42" title="open this copy"><img loading="lazy" src="/thumb/42" alt=""></a>
  <code>/pictures/set/0042.png</code> 812 KB, 1600x1200
</div>
```

```css
.pictures .cover, .pictures .cover img { width: 128px; height: 96px; }
.pictures .cover img { object-fit: contain; }
```

## A form that posts and comes back to the same page puts the person back where they were

**Applies:** html, dom · **Recorded cases:** 4

A plain form whose server answers "go back to this page" (post, redirect, get) gives the browser a new load of
that address, and a new load starts at the top. The browser restores the scroll only for a reload or the back
button. On a long list where each row has such a button (mark, hide, approve), the person scrolls back down after
every press. Before the form goes, note in `sessionStorage` which row it was and how far it sat from the window's
top; on load, read the note once, delete it, find the row and scroll it back to that height. Find the row by
something that survives the action (its members' ids, not a key the action can change), fall back to the row
after it when the action removed the row, and drop a note older than a minute so a later visit opens at the top.
A saved `scrollY` alone lands elsewhere when the pictures above load lazily after the restore; the row found by
its ids stays put, because scroll anchoring (`overflow-anchor`, on by default) shifts the scroll as they load.

A form that a script sends with `form.submit()` fires no `submit` event (`requestSubmit()` fires one), so a note
written on `submit` alone is never written for a field that saves on change: write it from the field's `change`
event too, in the capture phase, before the handler that sends the form. And when the answer's address ends in a
`#fragment`, the browser's own scroll to it competes with the restore: restore at once, again at `load`, and once
more a turn after it.

What the person opened by hand is part of where they were: a section shown, a fold opened. Note which ones were
open before the form goes, and open them again on the load that comes back.

When the action changes the very value the list is ordered by, the acted-on row moves, often far down, and
following it takes the person away from the rows they were working through. Note the row after it as well, and on
load compare where the two stand: if the next row is now above the acted-on one, the next row goes to the noted
height; if not, the acted-on row does.

```html
<!-- BAD: the form posts, the server redirects back, the page opens at its top -->
<form method="post" action="/api/notsame"><input type="hidden" name="id" value="42">...</form>
```

```js
document.addEventListener("submit", (ev) => {
  const g = ev.target.closest(".group");
  if (!g) return;
  const ids = [...g.querySelectorAll("[data-id]")].map((m) => m.dataset.id);
  try {
    sessionStorage.setItem("place", JSON.stringify({ ids, top: g.getBoundingClientRect().top, at: Date.now() }));
  } catch { /* no storage: the page opens at its top */ }
});
let mark = null;
try { mark = JSON.parse(sessionStorage.getItem("place")); sessionStorage.removeItem("place"); } catch {}
if (mark && Date.now() - mark.at < 60_000) {
  const g = mark.ids.map((id) => document.querySelector(`.group [data-id="${id}"]`)?.closest(".group")).find(Boolean);
  if (g) window.scrollTo(0, window.scrollY + g.getBoundingClientRect().top - mark.top);
}
```

```js
// A field that saves on change has its form sent with form.submit(): no submit event. Note the
// place from the change too, in the capture phase, before the handler that sends the form.
const note = (el) => {
  const row = el instanceof Element ? el.closest(".row") : null;
  if (!row?.id) return;
  try {
    sessionStorage.setItem("place", JSON.stringify({ id: row.id, top: row.getBoundingClientRect().top, at: Date.now() }));
  } catch { /* no storage: the page opens at the row's address */ }
};
document.addEventListener("submit", (ev) => note(ev.target), true);
document.addEventListener("change", (ev) => {
  if (ev.target instanceof Element && ev.target.hasAttribute("data-autosubmit")) note(ev.target);
}, true);

// The answer's address ends in #row-id, and the browser scrolls to it in its own time:
// restore now, at load, and a turn after load.
let place = null;
try { place = JSON.parse(sessionStorage.getItem("place")); sessionStorage.removeItem("place"); } catch { /* nothing noted */ }
if (place && Date.now() - place.at < 60_000) {
  const back = () => {
    const row = document.getElementById(place.id);
    if (row) scrollBy(0, row.getBoundingClientRect().top - place.top);
  };
  back();
  addEventListener("load", () => { back(); setTimeout(back, 0); });
}
```

```js
// ids: the acted-on row's; next: the row after it; placeOf: a row's index on the page now, -1 when gone
const own = ids.find((id) => placeOf(id) >= 0), after = next.find((id) => placeOf(id) >= 0);
const target = own === undefined ? after
  : after === undefined ? own
  : placeOf(after) < placeOf(own) ? after : own; // it sank below the next one: stay with the next one
```

## A form whose action fails comes back to its own page, the error beside the form, never a bare error response

**Applies:** http, html · **Recorded cases:** 2

A handler that answers a failure with the framework's plain error (`http.Error`, a 502 or 429 with one line of
text) gives the person a white page with no form, no way on but Back, and no hint whether anything was written.
The failures a person can meet on a working app (the other service did not answer, a budget is spent, the thing
named is gone, the input is not the right shape) answer the way success does: redirect back to the page the form
came from, carrying what it needs to stand where the person was (the search words, the ticks, an `#anchor` on the
form's box, the box opened if it folds), and show the note in the place the house style gives errors, beside what
caused it. The note is a fixed sentence picked by a short code in the address (`?err=read`), never the error's text
carried in the address: a page that prints the address's text prints what a stranger's link puts there. The error
itself goes to the server's log. Keep the plain error answer for what only a crafted request can reach.

What was typed comes back too, but not all of it by the address, which stays in the browser's history and in
server logs. The code names the fields that may ride there: short ones anyone may read (a name, a date, a search word;
a check box only when it changed against what the page showed, or its off state is lost). Long or private text waits
in the server's session and is dropped once shown. A password, a key or a token never comes back: its field is empty
again, and the note says so. Another row the refusal clashes with is linked by its id, labelled from the database,
never from the address. A test posts a refused form with every field filled and finds only the named ones in the
redirect's address. A test that follows the redirect by hand cuts the `#anchor` off first: a browser never sends
it, and a server handed it reads it into the last value.

## A count shown beside a list is the list's own count: build it from the list's filter, never a second query

**Applies:** general · **Caught by:** a screenshot of the rendered page, then a handler test with the case the second query missed · **Recorded cases:** 2

A tab, badge or subtab that says how many items a list holds reads the same filter the list runs and the count
the list itself shows, through the list's own code path. A second query written for the badge ("count the files
with this tag") agrees on the test data and drifts on the first rule the list applies that the badge does not
(a fold, a hidden kind, a per-user setting). Test it with a case where the two would differ, and compare the
badge with the list's own figure on the page, not with a number worked out by hand. The same holds for a number
written into a label's words ("median of the last 3 runs"): it comes from the data the figure was made from,
never from the template or a string literal.

## A handler test posts what the page posts: the path, the field names and every value its script sends

**Applies:** general · **Caught by:** a browser test that clicks the control and waits for the server's answer, or a handler test whose request is copied from the page's script · **Recorded cases:** 1

A control's request is three things the server must take: the path the script posts to, the names of its
fields and the values it fills in. A handler test written from the server's side posts the values the server
was written for, often to a sibling path that leads to the same check, and passes while the page sends
something else. When a new kind of page adds a value to an old control (a third scope beside two), the
server's list of allowed values is the line that falls behind. Copy the test's request from the page's script
(path, names, every value it can send), or drive the control in a real browser and wait for the answer.

## A list page finds and adds: editing one item lives on that item's page, behind one edit, view first

**Applies:** html · **Recorded cases:** 1

A list of things (publishers, tags, people) is where a person finds one and adds a new one. Every action that changes
one item (rename, merge, parent, note, other names, stars, favourite, links, the rules that match it) goes on that
item's own page, behind one `edit` that opens the forms; the page opens in view and shows what the item is. Forms
that sit on the list page and take the item by a typed name grow one per feature: each is small when it is added,
and together they bury the list under fields the person can only fill with an exact name looked up first. Before a
form goes onto a list page, ask whether it acts on the list (find, filter, sort, add) or on one item: the second
kind goes to the item's page. A card on the list shows the name; any other line under it (counts, notes,
suggestions) is the person's choice, off until they turn it on.

## Back closes the top window: one history entry per window opened, never history.back() from the window's own close

**Applies:** dom, firefox, chromium · **Seen on:** a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a browser test that opens each kind of window and presses Back · **Recorded cases:** 3

A person presses Back to close the lightbox or dialog in front of them. Without an entry of its own the
window is not in the history, so Back leaves the page, and the scroll and the selection go with it. Push
one entry per window opened (`history.pushState`, the page's own URL, a depth in the state), and close the
top window on `popstate`. Listen in the capture phase, so the page's other `popstate` listeners can tell
the event was a window's. A window closed by its button, Esc or a finished action leaves its entry
behind, stale. Calling `history.back()` there to drop it is a trap. The step back is queued, and an
action that reloads or navigates right after closing races it: in Firefox 161 a `location.reload()`
right after `history.back()` cancels the step back and reloads on the window's entry, while Chromium 158
steps back first. So leave the entry stale. When Back lands with no window open, jump over every stale
entry with `history.go(-(depth + 1))` and leave the page in that one press, as the person meant.
A link that leaves the page from inside an open window replaces the window's entry (`location.replace`),
as a picked choice does. A plain link pushes the next page on top of the window's entry, and Back from that
page lands on it, stale. Let a Ctrl, Shift or middle click keep the link's own way, so a new tab still opens.

```ts
// BAD: the window's own close drops its entry; a reload or navigation right after races the queued step back.
dialog.addEventListener("close", () => history.back());
```

```ts
// Back closes the top window. Each window opened pushes one entry, {overlay: depth}.
// A window closed by its own button or Esc leaves its entry, stale: no history.back().
const open: Array<() => void> = [];
let depth = Number((history.state as { overlay?: number } | null)?.overlay ?? 0);
let skipping = false;

// Capture phase: this runs before the page's other popstate listeners.
addEventListener("popstate", () => {
  const left = depth;
  depth = Number((history.state as { overlay?: number } | null)?.overlay ?? 0);
  if (skipping) {
    skipping = false; // landed on the page's own entry below the stale ones
    return;
  }
  if (depth >= left) return; // Forward, or not one of our entries
  if (open.length === 0) {
    skipping = true; // Back from a stale entry: leave the page in this one press
    history.go(-(depth + 1));
    return;
  }
  for (let n = left - depth; n > 0 && open.length; n--) open.pop()!();
}, true);

// Call where a window opens; call the result where the window closes by itself.
export function openOverlay(close: () => void): () => void {
  open.push(close);
  depth++;
  history.pushState({ overlay: depth }, "");
  return () => {
    const i = open.indexOf(close);
    if (i >= 0) open.splice(i, 1);
  };
}
```

```ts
// A link out of an open window replaces the window's entry, as a picked choice does.
// A plain link would push the next page above the window's entry, and Back would land on it, stale.
const out = document.querySelector<HTMLAnchorElement>("dialog a.out")!;
out.addEventListener("click", (e) => {
  if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey) return; // a new tab keeps the link's own way
  e.preventDefault();
  location.replace(out.href);
});
```

## One module in several bundles is several modules: what belongs to the page is kept on window, and only the first copy listens

**Applies:** dom, deno · **Caught by:** a browser test that reloads the page before it presses Back · **Recorded cases:** 1

A page made of small scripts, each bundled by itself, holds one copy of a shared module per bundle, and each copy has
its own variables. For a helper that is only weight. For a module that counts something the page has one of (its
history, its open windows, its one player) every copy keeps a count, hears the same event and acts on it. While only
one copy was used the others stand at zero and do nothing, so it works; after a reload each reads the same start
from the page and all act. Keep such state on `window`, made by the copy that comes first, and let that copy alone
add the listeners.

```ts
// BAD: each bundle's copy has its own depth and its own listener
let depth = Number(history.state?.overlay ?? 0);
addEventListener("popstate", () => leave(depth));
```

```ts
interface Windows {
  depth: number;
}
// The page's one count, whichever bundle's copy of this module comes first.
const page = globalThis as { myWindows?: Windows };
const first = !page.myWindows;
const windows = page.myWindows ??= { depth: Number((history.state as { overlay?: number } | null)?.overlay ?? 0) };
if (first) addEventListener("popstate", () => console.log("one copy hears it, at depth", windows.depth));
```

## A region swapped in by a script brings its own target: move the box's attributes with the content, and abort the last start's listeners

**Applies:** dom · **Seen on:** a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a browser test that swaps to the next item and saves · **Recorded cases:** 1

A page that shows the next item without loading a page fetches the new markup and puts it inside the
old box (`innerHTML`, `replaceChildren`). The box itself stays, and so do its attributes. A script that
reads what it acts on from the box (`data-edit-id`) keeps the first item's id, and every save after a
swap writes to the item the page was first opened on. Starting the script again does not help. Its
listeners on `document` from the first start stay too, each holding the old id, so one key press runs
every old save as well. Copy the new box's data attributes onto the old box with the content, and tie
each start's document listeners to an `AbortController` that the next start aborts.

```ts
// BAD: the inside changes, the box keeps data-edit-id of the first video, and the first start's listener stays.
box.innerHTML = next.innerHTML;
startEdit(box);
```

```ts
// The swap moves the outer box's data attributes with its content: the island reads its target there.
export function swapRegion(box: HTMLElement, fresh: HTMLElement): void {
  for (const name of Object.keys(box.dataset)) delete box.dataset[name];
  Object.assign(box.dataset, fresh.dataset);
  box.replaceChildren(...fresh.childNodes);
}

// Each start drops the last start's document listeners, which hold the old target.
let started: AbortController | null = null;
export function startEdit(box: HTMLElement, save: (id: string) => void): void {
  started?.abort();
  started = new AbortController();
  const id = box.dataset.editId!;
  document.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.ctrlKey) save(id);
  }, { signal: started.signal });
}
```

## A dialog inside a closed details shows nothing and blocks the page: keep dialogs outside menus built from details

**Applies:** html, firefox, chromium · **Seen on:** a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a browser test that clicks a button in the dialog · **Recorded cases:** 1

A menu built from `<details>` closes when an item is picked. A `<dialog>` written inside that menu is
then inside a closed `<details>`, whose content the browser does not render, the top layer included.
`showModal()` still opens it: `open` and `:modal` are true, and the rest of the page turns inert. So the
person sees the page as it was and nothing on it takes a click, until Esc. Put every dialog outside the
menus, beside the other dialogs, and let the menu's button open it by id. Test it by clicking a control
inside the dialog, as a person would. A handler test, or a test that reads `dialog.open`, passes.

```html
<!-- BAD: the item closes the menu, and the dialog closes with it -->
<details class="menu"><summary>Selection</summary>
  <button type="button" data-opens="add-dataset">add to dataset...</button>
  <dialog id="add-dataset">...</dialog>
</details>
```

```html
<details class="menu"><summary>Selection</summary>
  <button type="button" data-opens="add-dataset">add to dataset...</button>
</details>
<dialog id="add-dataset"><p>Which dataset?</p><button type="button" class="close">ok</button></dialog>
```

## A worker's load failure reaches every view that waits on it: keep it as state the views read, not as one request's rejection

**Applies:** dom, chromium · **Seen on:** Chromium 154, React 19.3, Pyodide v314.0.7 in a web worker · **Caught by:** a browser test that blocks the CDN and reads every view · **Recorded cases:** 1

A page that does its work in a web worker often loads the worker's runtime from a CDN. When that load
fails (offline, a proxy, an outage), the failure comes back as the rejection of whichever request was
first, and that view shows it. Every other view waiting on the worker, for data the worker would have
sent, waits forever. Keep the worker's state (loading, ready, failed with its message) in one place
that every view reads and re-renders from, and test the failure by blocking the CDN in the browser and
reading each view.

```ts
// One state for the engine that every view reads: a load failure is part of it, not one request's rejection.
export type Engine<T> =
  | { kind: "loading" }
  | { kind: "ready"; value: T }
  | { kind: "failed"; error: string };

export function engineState<T>(load: () => Promise<T>) {
  let state: Engine<T> = { kind: "loading" };
  const views = new Set<(s: Engine<T>) => void>();
  const set = (s: Engine<T>) => {
    state = s;
    for (const view of views) view(s);
  };
  load().then(
    (value) => set({ kind: "ready", value }),
    (e) => set({ kind: "failed", error: String(e?.message ?? e) }),
  );
  return {
    subscribe(view: (s: Engine<T>) => void): () => void {
      views.add(view);
      view(state);
      return () => views.delete(view);
    },
  };
}
```

## A fetch is over when its body is read: read the body inside the try, and never turn a failed read into an empty object

**Applies:** dom · **Seen on:** Chromium 159 · **Caught by:** a browser test that gives up a request between the headers and the body, and a check that the console is empty · **Recorded cases:** 1

`await fetch(...)` returns at the headers. The body is still on its way, and an abort or a
broken line then rejects `r.json()`, not `fetch`. A common one-liner hides that:
`const answer = await r.json().catch(() => ({}))`, meant for error pages without JSON, turns
"given up" and "broken off" into a good answer with nothing in it, with `r.ok` true. Read the
body in the same `try` as the `fetch`, decide by `Content-Type` whether it is JSON, and let
every other failure through.

```ts
// BAD
const r = await fetch(path, { signal }); // an abort after this line is not seen here
const answer = await r.json().catch(() => ({})); // {} for an abort, for a broken line, for an HTML error page
```

```ts
export async function ask(path: string, signal?: AbortSignal): Promise<Record<string, unknown>> {
  const r = await fetch(path, { signal });
  const raw = await r.text(); // rejects on an abort or a broken line: the caller must see it
  const json = r.headers.get("Content-Type")?.includes("json");
  const answer = json ? JSON.parse(raw) : {};
  if (!r.ok) throw new Error(String(answer.error ?? `the server answered ${r.status}`));
  return answer;
}
```

## A Copy button catches a refused clipboard write and says so: writeText rejects without a click behind it

**Applies:** dom, firefox, chromium · **Seen on:** Chromium 154 (the app); a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a browser test that denies the clipboard and reads the button · **Recorded cases:** 1

`navigator.clipboard.writeText` returns a promise that can reject. It needs a user activation (a click
just before), a permission the browser can deny, and a secure context. On a plain-http page at a LAN
address `navigator.clipboard` is not there at all. A Copy button that only `await`s the
write says nothing when it is refused. The button keeps its label, the error goes to the console, and
the person pastes what was on the clipboard before. Catch the rejection, tell the person in the button
or beside it, and leave the text selectable so Ctrl+C still works.

```ts
// BAD: a refused write leaves the button as it was, and the error goes to the console.
const copy = async (t: string) => {
  await navigator.clipboard.writeText(t);
  setCopied(true);
};
```

```ts
// A Copy button says when the browser refused: no click behind the call, a denied permission, plain http.
export async function copyText(button: HTMLButtonElement, text: string): Promise<boolean> {
  const label = button.textContent;
  let ok = false;
  try {
    if (!navigator.clipboard) throw new Error("no clipboard on this page");
    await navigator.clipboard.writeText(text);
    button.textContent = "Copied";
    ok = true;
  } catch {
    button.textContent = "Copy refused: select the text and press Ctrl+C";
  }
  setTimeout(() => (button.textContent = label), 2000);
  return ok;
}
```

## A link that carries state never equals an element's id: #n4 makes the browser jump on load, #show=n4 does not

**Applies:** html, dom, chromium · **Seen on:** headless Chromium 153; a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a screenshot of the page opened at a state link · **Recorded cases:** 1

A fragment that matches an element's id is a scroll target: on load (and on each change) the browser
scrolls the page, and any scrolling box around the element, to bring it into view. A link that only
carries state for a script ("show node 4") written as `#n4` beside an element `id="n4"` (a drawing's node,
a card) moves the view as well as the state. Give such a link a form no element can have, `#show=n4`,
and let the script read it.

```html
<!-- BAD: the card link is the drawing's id; the browser scrolls the map on load -->
<a href="#n4">node 4</a> <svg><g id="n4"><rect width="100" height="40"/></g></svg>
```

```ts
// A link that carries state uses a hash no element has (#show=n4): the browser jumps to nothing,
// and the script reads the state and opens the panel.
export function shownNode(hash: string): string | null {
  const m = /^#show=([\w-]+)$/.exec(hash);
  return m ? m[1] : null;
}

export function openFromHash(open: (node: string) => void): void {
  const go = () => {
    const node = shownNode(location.hash);
    if (node) open(node);
  };
  addEventListener("hashchange", go);
  go();
}
```

## A link into a scoped page targets the scope that holds the item, and a card with several links nests no anchors

**Applies:** html · **Caught by:** a test that follows each card's link and finds the item on the page it opens; tidy for the nesting · **Recorded cases:** 1

A page scoped to one kind (a video grid, an image grid) shows only that kind, so a link into it from a mixed
place (a bucket, a folder) must target the scope that holds the item, or the person lands on an empty page.
When the place holds several kinds, give one link per kind with its count. Such a card holds several links,
so it is a box with links inside, not one big anchor around the others: an anchor inside an anchor is invalid,
and the browser's parser closes the outer one at the inner one's start.

```html
<!-- BAD: the image grid for a bucket of videos; an anchor inside an anchor -->
<a href="/images?bucket=7"><span>bucket 7 <a href="/videos?bucket=7">videos</a></span></a>
```

```html
<div class="card">
  <a class="main" href="/videos?bucket=7">bucket 7</a>
  <a class="count" href="/videos?bucket=7">12 videos</a> <a class="count" href="/images?bucket=7">3 images</a>
</div>
```

## Cancel never restores a region from an innerHTML snapshot: the copy drops every listener on the old nodes; reset the fields in place, or reload

**Applies:** dom · **Caught by:** a browser test that cancels an edit, then uses a control of another script in the same region · **Recorded cases:** 1

Taking `innerHTML` when an edit starts and writing it back on Cancel looks like an exact undo. It is not:
the string makes new nodes, and every listener that any script attached to the old ones is gone, including
the listeners of scripts that know nothing about the edit. The region looks right and its other controls do
nothing. Put the fields back in place: `form.reset()` returns each field to its value attribute, the one the
server rendered, and the nodes stay. When nothing was written, a reload is the other exact undo.

```ts
// BAD: new nodes; every listener on the old ones is gone
const snapshot = aside.innerHTML;
cancel.onclick = () => { aside.innerHTML = snapshot; };
```

```ts
// Cancel puts the fields back in place: the nodes, and every listener on them, stay.
export function cancelEdit(form: HTMLFormElement): void {
  form.reset(); // each field returns to its value attribute, as the server rendered it
}
```

## A question about an item acts on the item it asked about: take its id before the question, and stop what moves the page while it is open

**Applies:** dom · **Caught by:** a session reading the code · **Recorded cases:** 1

`await confirmDelete()` is a gap in time. Whatever the page shows as "the current one" can be another item when the
answer comes: a slideshow's timer fired, a video ended, an arrow key went through to the page behind the question.
A handler that reads the current item again after the `await` then deletes a file nobody was asked about. The
browser's own `confirm()` never had this gap, because it stops the page's timers; a dialog of the page's own does
not, so the bug comes in on the day `confirm()` is replaced.

Take the id into a `const` before the question and use only that afterwards, also to find the item in the list again
(by its id, not by the old index). Hold everything that moves the page on its own while the question is open, so the
person sees the item the question names, and let it go on after "cancel".

```ts
// BAD: shown is read again after the question
async function reject() {
  if (!(await ask("Delete this file?"))) return;
  await fetch(`/api/media/${shown.id}/reject`, { method: "POST" });
}
```

```ts
interface Walk {
  shown: number;
  ids: number[];
  hold(): void; // the timer, a playing video
  goOn(): void;
}

/** Asks about the item in view and deletes that one, whatever is in view by then. */
export async function rejectShown(w: Walk, ask: (q: string) => Promise<boolean>): Promise<void> {
  const id = w.shown;
  w.hold();
  if (!(await ask("Delete this file?"))) return w.goOn();
  const r = await fetch(`/api/media/${id}/reject`, { method: "POST" });
  if (r.ok) w.ids.splice(w.ids.indexOf(id), 1);
  w.goOn();
}
```

## A slideshow re-arms its timer on every new picture: a repeating timer left running gives the picture after a manual next only the rest of the old tick

**Applies:** dom · **Caught by:** a browser test that presses next late in a tick and measures how long the next picture stays · **Recorded cases:** 1

A slideshow armed with one `setInterval` when play is pressed keeps its own rhythm. A manual next (an
arrow, a button, a reject) shows a new picture but does not touch the timer, so the timer fires at the end
of the tick already running, and the new picture leaves after what was left of it. Send every way to a new
picture through one function that shows it and arms a fresh timer, so each picture gets a whole interval.

```ts
// BAD: armed once; a manual next inherits the rest of the running tick
play.onclick = () => { timer = setInterval(next, ms); };
nextButton.onclick = next;
```

```ts
// A slideshow whose every way to a new picture re-arms the timer: the new one gets a whole interval.
export class Slideshow {
  #timer: number | undefined;
  #i = 0;
  constructor(private count: number, private ms: number, private render: (i: number) => void) {}

  play(): void {
    this.show(this.#i);
  }

  stop(): void {
    clearTimeout(this.#timer);
    this.#timer = undefined;
  }

  next(): void {
    this.show((this.#i + 1) % this.count);
  }

  show(i: number): void { // arrows, buttons and the timer all come through here
    this.#i = i;
    this.render(i);
    clearTimeout(this.#timer);
    this.#timer = setTimeout(() => this.next(), this.ms);
  }
}
```

## Every view of a list takes its ids and order from one query: the address plus the page's scope, a random order pinned by a seed in the address, and the action says what it will play

**Applies:** http, dom · **Caught by:** a test that opens the page bare, scoped by its path and in random order, and compares the ids of every view with the grid's · **Recorded cases:** 2

A list page has more views than the grid: its pager, a lightbox, a detail page's queue, "play all" in another
player, "apply to all matching", a saved search. Each asks the server for the list's ids. When one of them
builds its query from fewer inputs than the page (only `location.search`, not the artist in the path; not
the default sort the page resolved), it gets another list, and nothing on screen shows it. Build one query for
all of them, from the address and the scope the page adds, and let the server resolve defaults in one place.
A random order that pages needs a seed: redirect a seedless one to the address with the seed. Say what the
action acts on ("playing 214"), so a wrong list shows at once.

```ts
// BAD: the artist is in the path, not the search; "play all" plays the whole library
const ids = await (await fetch(`/api/ids${location.search}`)).json();
```

```ts
// Every view of a list (the grid, its pager, the lightbox, the queue, "play all", "save search")
// asks the server with this one query: the address's parameters and the scope the page adds.
export function listQuery(search: string, scope: Record<string, string>): URLSearchParams {
  const q = new URLSearchParams(search);
  for (const [k, v] of Object.entries(scope)) q.set(k, v); // the artist of /artists/7, a data-* attribute
  return q;
}

// A random order that pages needs its seed in the address: the server redirects a seedless one
// once, so the page and every view that re-reads the address walk the same order.
export function pinSeed(url: URL, newSeed: () => string): URL | null {
  if (url.searchParams.get("sort") !== "random" || url.searchParams.has("seed")) return null;
  const to = new URL(url);
  to.searchParams.set("seed", newSeed());
  return to;
}
```

## "Select all" says whether it means the page or the filter, a whole-filter action confirms with the count, and the server takes the whole list or refuses it

**Applies:** http · **Caught by:** a handler test that posts more ids than any earlier cap and checks the last one was acted on · **Recorded cases:** 2

A grid that pages shows 128 items of a filter that matches thousands. "Select all" that ticks the page makes a
bulk edit or a delete reach one page while the person meant the filter; one that takes the filter must say
so and confirm with the count. Behind it, the server's id parser has a limit of its own. When it stops at
its limit and goes on with what it read, the action reaches part of the selection and reports success. Keep
one limit for the page and the server, and refuse a longer list with the count instead of cutting it. Bound the
body too, and count the commas before the split: the split alone makes a 16-byte string of each comma.

**Check here (2026-12-24, Go 1.27):** a body of 10 MB of commas. Split before the count, the list was refused only after
168 MB were allocated; the test below passes with the count first. A full selection of 50,000 ids of 20
characters is a body of 1.15 MB and is still taken.

```go
// BAD: past the cap the rest is dropped and the action reports success
if len(out) >= 5000 {
	break
}
```

```go
// SelectionMax is the one limit: the page's "select all matching" reads it, and so does the server.
const SelectionMax = 50000

// selectionBytes holds that many ids in a posted form: 20 characters each, and the comma as %2C.
const selectionBytes = SelectionMax*23 + 64<<10

// selection reads the ids a form posted; a body past the bound is refused, never held whole.
func selection(w http.ResponseWriter, r *http.Request) ([]int64, error) {
	r.Body = http.MaxBytesReader(w, r.Body, selectionBytes)
	if err := r.ParseForm(); err != nil {
		return nil, fmt.Errorf("the selection was not read: %w", err)
	}
	return parseIDs(r.PostForm.Get("ids"))
}

// parseIDs takes the whole list or refuses it with the count; it never acts on the first part.
func parseIDs(csv string) ([]int64, error) {
	if n := strings.Count(csv, ",") + 1; n > SelectionMax { // counted before the split allocates
		return nil, fmt.Errorf("%d ids selected, at most %d", n, SelectionMax)
	}
	parts := strings.Split(csv, ",")
	out := make([]int64, 0, len(parts))
	for _, p := range parts {
		id, err := strconv.ParseInt(strings.TrimSpace(p), 10, 64)
		if err != nil {
			return nil, fmt.Errorf("id %q: %w", p, err)
		}
		out = append(out, id)
	}
	return out, nil
}
```

```go
// 10 MB of commas: as much as Go's ParseForm reads of a body nothing else bounds.
func TestALongListIsRefusedBeforeTheSplit(t *testing.T) {
	commas := strings.Repeat(",", 10<<20)
	var before, after runtime.MemStats
	runtime.ReadMemStats(&before)
	_, err := parseIDs(commas)
	runtime.ReadMemStats(&after)
	if took := after.TotalAlloc - before.TotalAlloc; err == nil || took > 1<<20 {
		t.Fatalf("err %v, %d bytes taken for a list of %d", err, took, len(commas))
	}
	r := httptest.NewRequest("POST", "/", strings.NewReader("ids="+commas[:2<<20]))
	r.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	var past *http.MaxBytesError
	if _, err := selection(httptest.NewRecorder(), r); !errors.As(err, &past) {
		t.Fatalf("a body past the bound: err %v", err)
	}
}
```

## A job's progress says something from the first second: the count at once, time so far and a moving bar while no percent comes, a rounded time left, a closing line that counts each outcome

**Applies:** dom, css · **Caught by:** a test of the row's text at the first second, during a stage with no percent and at the end; a browser check of the bar with reduced motion on · **Recorded cases:** 1

A long job's row that waits for its first result or its first percent before it says anything reads as
stuck: "0%" for minutes, or an empty bar while the tool works on a stage it sends no percent for. Say what
is known from the first second: "0 of 128 files" at once; while no percent comes, the time so far and a
moving bar instead of "0%"; a percent with one decimal under 10 %, so a job of 300,000 files visibly moves;
a time left only once there is enough to go on, rounded ("about 12 min left", "under a minute left"); and at
the end a line that counts each outcome, so files the job could not handle do not read as done. The moving
bar stands still under `prefers-reduced-motion`.

```ts
// What a job's row says from the first second: the count at once; time so far and a moving bar
// while the tool sends no percent; a rounded time left once there is enough to go on.
export type Job = { done: number; total: number; startedMs: number; percent: number | null };

function minutes(ms: number): string {
  const m = Math.round(ms / 60_000);
  if (ms < 60_000) return "under a minute";
  return m < 90 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

// percent null: draw the moving bar (class "busy"); a string: the bar's value.
export function row(j: Job, nowMs: number): { text: string; percent: string | null } {
  const elapsed = nowMs - j.startedMs;
  const count = `${j.done} of ${j.total} files`;
  if (j.percent === null) return { text: `${count}, ${minutes(elapsed)} so far`, percent: null };
  const f = j.percent / 100;
  const left = elapsed >= 60_000 && f >= 0.02 ? `, about ${minutes(elapsed * (1 - f) / f)} left` : "";
  // one decimal under 10 %, so a long job visibly moves
  return { text: count + left, percent: j.percent < 10 ? j.percent.toFixed(1) : String(Math.round(j.percent)) };
}

// The closing line counts each outcome, so a job that skipped files does not read as all done.
export function closing(j: Job, endMs: number, outcomes: Record<string, number>): string {
  const counted = Object.entries(outcomes).filter(([, n]) => n > 0).map(([k, n]) => `${n} ${k}`);
  return `${j.done} of ${j.total} files in ${minutes(endMs - j.startedMs)}` + (counted.length ? `: ${counted.join(", ")}` : "");
}
```

```css
/* A stage with no percent: a moving striped bar, standing still for prefers-reduced-motion. */
.bar.busy {
  height: 6px;
  background: repeating-linear-gradient(45deg, var(--accent) 0 6px, transparent 6px 12px);
  background-size: 17px 100%;
  animation: busy 0.8s linear infinite;
}
@keyframes busy { to { background-position: 17px 0; } }
@media (prefers-reduced-motion: reduce) {
  .bar.busy { animation: none; }
}
```

## Setting a details element's open from a script fires toggle a moment later: a fold saved on toggle lets the load's own event pass

**Applies:** dom · **Seen on:** Chromium 151.0.7922.34 (Chrome for Testing, playwright-go v0.6201.1); Firefox not run · **Caught by:** a browser test that loads the page at phone width twice and reads what storage holds · **Recorded cases:** 1

A page that remembers which `<details>` folds a person opened or shut, saved from the `toggle` event, meets its own
load: setting `open` from a script (a default fold on a phone, a saved state restored) queues the same `toggle` a
click does, fired after the script has returned. A plain "save on toggle" then saves the load's default as if the
person had chosen it, and the next load on a wide screen shows every group folded. Note the change the load makes
and let its one event pass unsaved; save only the toggles after it.

```ts
// BAD: the load's own d.open = false fires this too, and saves the phone's default as a choice.
d.addEventListener("toggle", () => save(d.dataset.fold!, d.open));
```

```ts
// Each fold keeps what the person chose, per browser; an untouched one takes the page's default.
const KEY = "folds";
function saved(): Record<string, boolean> {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "{}");
  } catch {
    return {};
  }
}
const byDefault = !matchMedia("(max-width: 700px)").matches; // folded on a phone
const was = saved();
document.querySelectorAll<HTMLDetailsElement>("details[data-fold]").forEach((d) => {
  const name = d.dataset.fold!;
  const want = was[name] ?? byDefault;
  let ours = d.open !== want; // this load's own change fires one toggle, a moment later
  d.open = want;
  d.addEventListener("toggle", () => {
    if (ours) {
      ours = false;
      if (d.open === want) return; // the load's event: not the person's choice
    }
    const now = saved();
    now[name] = d.open;
    localStorage.setItem(KEY, JSON.stringify(now));
  });
});
```

## A bar or menu heavy with buttons puts an icon beside every label from one inline sprite, and a script that rewrites a label writes only the label's span

**Applies:** html, css, dom, chromium, go-template · **Seen on:** Chrome for Testing 151.0.7922.34 (playwright-go v0.6201.1), Go 1.27.0; Firefox not run · **Caught by:** a browser test that, at the desktop and the phone width, finds every visible button of the bar and of each open menu, checks it holds an icon that draws (its `<use>` has a non-zero box, 16 px) beside a non-empty label, that nothing leaves the window, and that a label a click rewrites keeps its icon · **Recorded cases:** 1

A selection bar with three menus of actions in bare words is read word by word; an icon beside each label lets
the eye find an action by shape. Draw the icons once, as `<symbol>`s in one hidden inline `<svg>` a page, and place
each with `<use href="#i-name">` in `currentColor`, beside the label, never instead of it: no request per icon and no
flash of missing ones. Setting `textContent` on a button deletes the icon with the old label, so a label a script
rewrites lives in a span of its own. A label beside every icon widens the bar: hold it to a width budget at the phone
width too, where a column beside it squeezes the bar one button a line.

```ts
// BAD: the new label replaces the button's whole content, the icon with it.
playAll.textContent = `playing ${n}`;
```

```html
<svg class="icon-sprite" aria-hidden="true" width="0" height="0">
  <symbol id="i-trash" viewBox="0 0 24 24"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></symbol>
</svg>
<button type="button" class="sel-del"><svg class="ic" aria-hidden="true"><use href="#i-trash"></use></svg><span class="bl">delete</span></button>
```

```css
.icon-sprite { position: absolute; width: 0; height: 0; overflow: hidden; }
.ic { width: 16px; height: 16px; flex: none; fill: none; stroke: currentColor; stroke-width: 1.8;
  stroke-linecap: round; stroke-linejoin: round; }
button:has(> .ic) { display: inline-flex; align-items: center; gap: 6px; }
```

```ts
/// <reference lib="dom" />
// setLabel writes a button's label into its own span when it has one, so the icon beside it stays.
export const setLabel = (b: Element, text: string): void => {
  (b.querySelector(".bl") ?? b).textContent = text;
};
```

## An entry point (log in, settings, the account) goes in the header bar, checked at the phone's width: never in the footer

**Applies:** html, css · **Recorded cases:** 1

A link that starts what a person comes to do (log in, their settings, their account, a manual) is looked for where
sites put it: the top bar, at its right end. In the footer only someone who scrolls to a page's end finds it, and a
long list or a gallery may never end within reach. The footer holds what nobody looks for on purpose (the version,
the source). Put the entry point in the bar of every page, let its text name the person once they are logged in,
and give it a place at the phone's width too: in a bar that wraps its sections, the link stays on the first row the
eye reaches, beside the brand, never pushed to a last row.
