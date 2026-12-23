# Web pages: tooling

## Run eslint from the directory that holds the files, and judge it by its JSON, never its exit code

**Applies:** general · **Caught by:** a run over a planted file that must be reported · **Recorded cases:** 1

eslint's base path is the working directory when it runs without a config file
(`--no-config-lookup`). A file given by path outside that directory is skipped with the
warning `File ignored because outside of base path`, and eslint exits 0, the same as a clean
run. A file that does not parse exits 1, the same as a rule hit; only the JSON tells them
apart (`fatal: true` and a null `ruleId`). And the working directory does not keep a
project's own config out: eslint 10 looks for `eslint.config.*` beside each linted file, so
only `--no-config-lookup` does that.

```bash
# BAD: the files sit outside the working directory; a warning, exit 0
cd "$(mktemp -d)" && eslint --no-config-lookup --rule '{"no-eval": "error"}' ~/proj/web/a.js
```

```bash
root=$(mktemp -d)
printf 'eval(x);\n' > "$root/a.js"
printf 'eval(x;\n' > "$root/broken.js"
out=$(mktemp)
cd "$root" || exit 2
eslint --no-config-lookup --format json --rule '{"no-eval": "error"}' . > "$out"
echo "exit $?"   # 1 here: a hit and a parse error look the same
jq -r '.[] | .filePath as $f | .messages[]
  | "\($f): \(.ruleId // (if .fatal then "NOT PARSED" else "SKIPPED" end)): \(.message)"' "$out"
```

## Prove "nothing was sent" with a request barrier, and drop the old page's open requests at each navigation

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1, Chromium 151.0.7922.34 · **Caught by:** a test that navigates while a request is open and then settles · **Recorded cases:** 1

A test that checks a dismissed confirm or an Esc sent nothing needs a point after which a stray request would have
been seen; a fixed sleep only hopes for one. Make the page answer it: wrap `fetch` in an init script so each call
and each read of its body is a promise, and have an evaluate await them all. Playwright delivers a request's event
before the answer of an evaluate the page ran after it, so the record holds every request sent before the
barrier. Then wait until the requests that are not fetches (a beacon, a picture) have ended too. One trap in that
wait: a request the old page left open when the test navigated gets neither `requestfinished` nor
`requestfailed`, so a count of open requests never reaches zero. Forget the open ones at each navigation of the
main frame; leave a video's stream out, it stays open while it plays.

```js
// The init script: every fetch and every read of its body is a promise
// window.__settle waits for. A handler that awaits the answer and then acts
// has acted when it returns: its reaction was queued before the settle's.
(() => {
  const pending = new Set();
  const track = (p) => {
    const d = p.then(() => {}, () => {});
    pending.add(d);
    d.then(() => pending.delete(d));
    return p;
  };
  const fetch0 = globalThis.fetch;
  globalThis.fetch = function (...args) {
    return track(fetch0.apply(this, args).then((r) => {
      for (const k of ["json", "text", "blob", "arrayBuffer", "formData"]) {
        const read = r[k];
        r[k] = function () {
          return track(read.call(r));
        };
      }
      return r;
    }));
  };
  globalThis.__settle = async () => {
    while (pending.size) await Promise.all([...pending]);
  };
})();
```

## Move a fake page clock only after the page's own step has ended: wait for a mark the step writes last

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1, Chromium 151.0.7922.34 · **Caught by:** a test that waits for the mark before each `runFor` · **Recorded cases:** 1

Playwright's clock (`clock.install`, `pauseAt`, `runFor`) runs the page's `Date`, `performance` and timers, and
nothing else: a fetch, a decode and a video play in real time, and `runFor` does not wait for them. A timer the
page arms after an `await` is not armed yet when the test moves the clock right after the click, so the clock
passes before it and the test checks the old timer. Have the page write a mark (a `data-` attribute) in the same
step that arms the timer or opens the clock it measures with, wait for that mark, then move the clock.

```js
// The step that arms the timer writes the mark last; the test waits for it.
async function show(next, lb, play) {
  const r = await fetch(`/api/media/${next}`);
  await r.json();
  play(); // re-arms the slideshow from this picture
  lb.dataset.shown = String(next);
}
```

## A headless Chromium screenshot of a 2D canvas can hold the drawing of two frames earlier: draw 2D on the CPU rasteriser

**Applies:** chromium · **Seen on:** Chromium 158.0.8127.88 (Arch Linux), `--headless=new --use-angle=swiftshader`; Firefox not run (the flag and the fault are Chromium's) · **Caught by:** the same frame drawn after other frames, and drawn alone in a fresh browser, must be the same bytes · **Recorded cases:** 1

A page that clears its whole 2D canvas, draws, and is screenshot over the DevTools protocol after each draw can get
screenshots that still hold the drawing of two draws earlier, under the new one. Start the browser with
`--disable-accelerated-2d-canvas`, which moves every 2D canvas to the CPU rasteriser, or ask one context for
`getContext("2d", { willReadFrequently: true })`, which moves that canvas only. A full clear does not help.

```html
<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>2D canvas over WebGL</title>
<style>html, body { margin: 0; background: #000; } canvas { position: absolute; left: 0; top: 0; }</style></head>
<body>
<canvas id="gl" width="1920" height="1080"></canvas>
<canvas id="ui" width="1920" height="1080"></canvas>
<script>
const gl = document.getElementById("gl").getContext("webgl", { preserveDrawingBuffer: true });
const ui = document.getElementById("ui").getContext("2d");
// draw(n) is a pure function of n: the 2D layer is cleared whole, then a blurred stroke, a long path, words.
window.draw = (n) => {
  gl.clearColor(0.02, 0.03, 0.06, 1);
  gl.clear(gl.COLOR_BUFFER_BIT);
  ui.clearRect(0, 0, 1920, 1080);
  const y = 100 + 7 * n;
  ui.save();
  ui.shadowBlur = 14;
  ui.shadowColor = "rgba(255, 190, 90, 0.9)";
  ui.strokeStyle = "rgb(255, 210, 140)";
  ui.lineWidth = 3;
  ui.beginPath();
  ui.moveTo(0, y);
  ui.lineTo(1500, y + 300);
  ui.stroke();
  ui.restore();
  ui.strokeStyle = "rgb(120, 170, 255)";
  ui.lineWidth = 2;
  ui.beginPath();
  for (let i = 0; i <= 400; i += 1) ui.lineTo(200 + 4 * i, 700 + 60 * Math.sin(i / 20 + n / 5));
  ui.stroke();
  ui.fillStyle = "#fff";
  ui.font = "28px sans-serif";
  ui.fillText(`STATION ${n}`, 1500, y + 290);
  return new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done(n))));
};
</script>
</body>
</html>
```

```js
// The browser's flags: 2D canvases on the CPU rasteriser, so a screenshot depends on the last draw only.
export const BROWSER_FLAGS = [
  "--headless=new",
  "--use-angle=swiftshader",
  "--disable-accelerated-2d-canvas",
];
```

## Chromium takes an unknown command-line flag without a word: test what a flag does, not that it is in the list

**Applies:** chromium · **Seen on:** Chromium 158.0.8127.88 (Arch Linux) · **Caught by:** the flag's behaviour test, run once with the flag misspelt, must be red · **Recorded cases:** 1

Chromium starts and runs with a flag it does not know (misspelt, or dropped by a later version) and prints nothing
about it. A test that the flag is in the launch list passes either way. Give a flag that a result depends on a test of
what it changes, and plant a misspelling once to see that test turn red.

```bash
# A flag that does not exist: exit 0, and the page is served.
chromium --headless=new --this-flag-does-not-exist --dump-dom about:blank </dev/null 2>/dev/null
echo "exit $?"
```

## An experiment on a copy of a page serves the copy: assert the served root before reading a result

**Applies:** general · **Caught by:** an assert in the harness that the server's root is the copy under test; and the tell, different changes giving one identical result · **Recorded cases:** 1

When a change to a page is tried in a scratch copy, the harness must serve that copy, not the tree it was copied from.
Assert the served root before reading any result. When several different changes give the very same result, suspect
the harness before the changes.

```js
import { resolve } from "node:path";

// In the harness, before any result is read: the pages served are the copy's.
export function assertServesCopy(servedRoot, copyRoot) {
  if (resolve(servedRoot) !== resolve(copyRoot)) {
    throw new Error(`the harness serves ${servedRoot}, not the copy under test ${copyRoot}`);
  }
}
assertServesCopy("/tmp/copy/web", "/tmp/copy/web/");
```

## A closed details gives its content an offsetParent and a size: test a fold with checkVisibility()

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1, Chromium 151.0.7922.34; Firefox not run · **Caught by:** a test that reads `checkVisibility()` of the fold's content, closed and then open · **Recorded cases:** 4

A closed `<details>` hides its content without `display: none`. The content keeps its `offsetParent`, and
`getBoundingClientRect()` lays it out and returns a real box when a script asks. A test that proves "the fold is
closed" by `offsetParent === null` or by a height of 0 fails on a correct page; the same check used as "the
content shows" passes while the fold is closed. Ask `element.checkVisibility()`, which is false inside a closed
fold, or read the `open` of the `details` itself.

```js
// BAD: true for the content of a closed <details> too
const shown = (el) => el.offsetParent !== null && el.getBoundingClientRect().height > 0;
```

```js
// False for the content of a closed <details>, true once it is open.
export const shown = (el) => el.checkVisibility();
```

## Text that overflows its box moves no element's edge: prove nothing leaves the window with the page's scrollWidth

**Applies:** playwright, chromium, firefox · **Seen on:** playwright-go v0.6201.1, Chromium 151.0.7922.34; Firefox not run; Python playwright 1.65.3, Chromium 158.0.8127.107, Firefox 161.0.1; Python playwright 1.63.0, Chromium 159.0.8154.58 · **Caught by:** the width test run once with the box's scroll rule removed must be red; a box meant to fit, checked with a fixture name too long for it; text drawn in SVG, each text box checked against its svg and against the other texts · **Recorded cases:** 3

A long line in a box with `overflow: visible` runs past the box, and the box's own `getBoundingClientRect()` does
not move: every element's right edge can sit inside the window while the text does not. A test that compares
element edges with the window proves nothing about text. Compare the page's `documentElement.scrollWidth` with
its `clientWidth`, and where a box is meant to scroll inside itself, read its computed `overflow-x` as well.
Plant the fault once (take the box's scroll rule away) and see the test turn red.

The opposite hides too: a box with `overflow-x: auto` keeps its overflow inside, so the page's `scrollWidth` stays
at the window and no control leaves it. Where such a box is meant to fit (a list's table at a desktop width), check
the box itself, its `scrollWidth` against its `clientWidth`. A probe page, a 400 px box with `overflow-x: auto`
holding a table with one 140-character word, in a 1280 px window: the page's `scrollWidth` 1280 in both Chromium
158 and Firefox 161, the box's 986 and 1042.

An inline SVG hides it a third way. The browser's own style gives an `<svg>` inside a page `overflow: hidden`, so a
label drawn past the picture's viewBox is cut at the picture's edge, and neither the page's `scrollWidth` nor the
svg's box moves. Where a page draws text in SVG (map labels, legends, labels at the end of a line), check each
`<text>` box against its `<svg>` box, and, since nothing lays SVG text out, each pair of text boxes for overlap. A
probe page, a 360 px svg in a 390 px window with one label ending past its viewBox: the svg's computed `overflow`
`hidden`, the page's `scrollWidth` 390, the label's right edge at 442 px, in Chromium 159.0.8154.58.

```js
// BAD: text that overflows a box with overflow: visible moves no element's right edge
const fits = [...document.querySelectorAll("body *")].every((e) => e.getBoundingClientRect().right <= innerWidth);
```

```js
// The page itself says whether anything, text too, reaches past the window.
const root = document.documentElement;
export const fits = root.scrollWidth <= root.clientWidth;
```

```js
// A box that scrolls inside itself keeps the page's scrollWidth at the window: ask the box too.
export const boxFits = (box) => box.scrollWidth <= box.clientWidth;
```

```js
// An inline svg is overflow: hidden, so text past its viewBox is cut and the page's scrollWidth stays at
// the window. Check every text box against its picture, and every pair of text boxes against each other.
export function svgTextFaults(root = document) {
  const cut = [], overlap = [];
  for (const svg of root.querySelectorAll("svg")) {
    const s = svg.getBoundingClientRect();
    const boxes = [...svg.querySelectorAll("text")].filter((t) => t.textContent.trim())
      .map((t) => [t.textContent.trim(), t.getBoundingClientRect()]);
    for (const [txt, r] of boxes)
      if (r.left < s.left - 1 || r.right > s.right + 1 || r.top < s.top - 1 || r.bottom > s.bottom + 1)
        cut.push(txt);
    for (let i = 0; i < boxes.length; i++)
      for (let j = i + 1; j < boxes.length; j++) {
        const a = boxes[i][1], b = boxes[j][1];
        const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);
        const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
        if (w > 1 && h > 2) overlap.push(`${boxes[i][0]} / ${boxes[j][0]}`);
      }
  }
  return { cut, overlap };
}
```

```js
// The page is wider than its window, yet no element's box is: a text node overflows. Walk the text
// nodes and measure each one's own box with a Range; the test names what it found.
export function overflowingText(root = document.body) {
  const edge = document.documentElement.clientWidth;
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  const found = [];
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (!n.textContent?.trim()) continue;
    range.selectNodeContents(n);
    if (range.getBoundingClientRect().right > edge + 0.5) found.push(n.textContent.slice(0, 40));
  }
  return found;
}
```

## A width budget shared by every item of a bar is a test of its own, named for the bar

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1, Chromium 151.0.7922.34; Firefox not run · **Caught by:** another feature's browser test, one round later · **Recorded cases:** 2

A top bar that must stay one row at a given width has a budget every item spends: a link added for one feature
takes room from all the others. A check of that budget written inside the test of the feature that first needed
it (the go-to button) is run when that feature changes, and not when the next item goes into the bar: the
focused run of the new item's own tests passes, and the bar wraps. Put the budget in a test named for the bar,
so that the `-run` pattern of any change to the bar finds it, and plant the fault once (the item's padding back
up) to see it fail.
Measure the bar in every state that adds items to it: logged in, as each role, with optional integrations on,
with counts at their real size. A gate run in one state passes while the widest bar a real user sees
overflows.

```js
// The bar's rows: how many distinct row tops its visible links stand at.
export function barRows(bar) {
  const items = [...bar.querySelectorAll("a, button")].filter((e) => e.offsetParent);
  const one = Math.min(...items.map((e) => e.getBoundingClientRect().height));
  return new Set(items.map((e) => Math.round(e.getBoundingClientRect().top / one))).size;
}
```

## A layout test's pictures need real bytes: a picture that fails to load takes no room

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1, Chromium 151.0.7922.34; Firefox not run · **Recorded cases:** 1

A test that seeds a page's records but points its pictures at nothing measures a page the user never sees: an
`<img>` whose source fails draws at 0 x 0, so a photo meant to stand beside a column of text leaves the column
its full width. Every width check then passes, and the real page, where the photo loads and takes its 220 px, runs
past a phone's screen. Seed each picture a layout test opens with real bytes at a realistic shape (a portrait, a
wide one), and assert that every picture on the page drew before measuring.

```js
// The pictures that did not draw: a layout measured over them is not the user's.
export function undrawnPictures(doc) {
  return [...doc.images]
    .filter((img) => img.complete && img.naturalWidth === 0)
    .map((img) => img.currentSrc || img.getAttribute("src"));
}
```

## Test a press-and-move on a link or picture with dispatched pointer events: a driven mouse starts the browser's own drag

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1, Chromium 151.0.7922.34 · **Caught by:** a test that hung · **Recorded cases:** 1

A press on a link or an image and a move start the browser's own drag of it, unless the page prevents
`dragstart`. From then on the page gets `pointercancel` and no more `pointermove`, and no `pointerup` at the
release: a gesture the page builds from pointer events (a sweep that ticks the cards it passes, a lasso, a
reorder) never sees the move. Playwright's driven mouse sends real input, so it starts that drag too. A test of
"with the gesture switched off, a press and move does nothing" then passes or hangs for the wrong reason. Send the
press, the moves and the release as dispatched `PointerEvent`s on the elements instead, and run the same events
once with the gesture on, so the test shows they reach the code at all. Keep the driven mouse for the case where
the page prevents the drag.

```ts
/// <reference lib="dom" />
// Sends a press on the first element, a move over each of the others and a
// release on the last, as a mouse would, without starting the browser's drag.
export function sweepEvents(els: Element[]): void {
  const ev = (type: string, el: Element, buttons: number) =>
    el.dispatchEvent(
      new PointerEvent(type, { bubbles: true, pointerType: "mouse", button: 0, buttons }),
    );
  ev("pointerdown", els[0], 1);
  for (const el of els.slice(1)) ev("pointermove", el, 1);
  ev("pointerup", els[els.length - 1], 0);
}
```

## Give a drag-and-drop test a window that shows the dragged element and its target at once

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1, Chromium 151.0.7922.34 · **Caught by:** a browser test that timed out waiting for the moved element · **Recorded cases:** 1

Playwright's `DragAndDrop(source, target)` drives the real mouse: a press at the source's centre, a move to the
target's centre, a release. With a centre outside the window the page's HTML5 drag did not happen: no `dragstart`
reached it, and the test waited for a drop that never came. Before a drag, make the window hold both elements
(`SetViewportSize`, or a layout that keeps them in one view), and do not trust the default 1280 by 720 window: a change
that pushes the target down, such as an edit mode that opens every section, breaks the drag and not the page.

## Firefox keeps a window at least 500 px wide: test a phone width inside an iframe of that width, and wait for a laid-out frame

**Applies:** firefox · **Seen on:** Firefox 157.0.1, geckodriver 0.37.1, fantoccini 0.22.1; Firefox 161.0.1, geckodriver 0.37.1, fantoccini 0.22.2 · **Caught by:** a harness assertion that the page's `innerWidth` equals the width the test asked for; an assertion that an element of the app is in the frame · **Recorded cases:** 2

A WebDriver request for a 390 px window gets 500 px from Firefox, without an error, at any
device scale. A phone check run that way checks the 500 px layout and passes. Open the page
in a same-origin `<iframe>` of the phone width inside the wider window: media queries and
`innerWidth` follow the iframe's viewport. A fresh iframe's load event can come before its
layout, so wait until its document reports `readyState === 'complete'` and a non-zero
`innerWidth` before measuring. Assert the measured width equals the one asked, so a floor
the browser imposes fails the test instead of narrowing it.

A frame the page's own Content-Security-Policy blocks (`frame-ancestors`) passes that wait
too: it settles on Firefox's error page, `about:neterror?e=cspBlocked`, complete, with a
non-blank `documentURI` and the frame's full `innerWidth`, and every width check then
measures the error page. Before measuring, assert that an element only the app renders is in
the frame. An app that refuses every framer (`frame-ancestors 'none'`) is framed by a test
server whose outer response layer turns the directive into `'self'` for its own wrapper
page; the app's policy, and its own test that no other site can frame it, stay unchanged.

## A launched Chromium leaves files in TMPDIR after a clean close: give each test's browser a temp folder of its own

**Applies:** playwright, webdriver, chromium · **Seen on:** playwright-go v0.6201.1, Chromium 151.0.7922.34; chromedriver with Chromium 158.0.8127.107, fantoccini 0.22.1; Firefox not run · **Caught by:** the test runner gives the whole run a TMPDIR of its own and fails, naming each entry, on anything left there · **Recorded cases:** 3

Chromium writes temp files named `.org.chromium.Chromium.XXXXXX` into TMPDIR, page data it spools (scripts, fonts,
media, some empty), and some of them stay after `browser.Close()`. Under a test runner that leaves TMPDIR alone they
land in the machine's `/tmp`, which on many desktops is RAM: a few a run, for as long as the suite exists, and every
test green. Launch each browser with an environment whose TMPDIR is a folder the test made, remove the folder once the
browser has closed, and have the runner fail on what is left in the run's own temp dir. Playwright's launch option
`env` replaces the browser's whole environment, so pass the test's own with only TMPDIR changed. Keep the folder's path
short: Chromium puts a unix socket under TMPDIR, and a socket's path holds at most 107 bytes. Under WebDriver,
chromedriver's own profile leaves Chromium's singleton folder in TMPDIR after the browser has exited: give Chromium a
`--user-data-dir` in a folder of the test's own, outside TMPDIR.

```go
// chromiumTmp makes a temp folder for one browser and the environment that
// points the browser there; the caller removes the folder after the close.
func chromiumTmp() (string, map[string]string, error) {
	dir, err := os.MkdirTemp("", "c") // short: a unix socket lives under it
	if err != nil {
		return "", nil, err
	}
	env := map[string]string{}
	for _, kv := range os.Environ() {
		if k, v, ok := strings.Cut(kv, "="); ok {
			env[k] = v
		}
	}
	env["TMPDIR"] = dir
	return dir, env, nil
}

// ownChromium: a browser for one test, its folder removed after its close.
func ownChromium(t *testing.T, pw *playwright.Playwright) playwright.Browser {
	t.Helper()
	dir, env, err := chromiumTmp()
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { os.RemoveAll(dir) }) // registered first, so it runs after the close
	b, err := pw.Chromium.Launch(playwright.BrowserTypeLaunchOptions{Env: env})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { b.Close() })
	return b
}
```

## A WebDriver element screenshot in Chromium holds only what is inside the viewport: scroll the element into view first, and make the check fail on a partial image

**Applies:** webdriver, chromium · **Seen on:** Chromium 158.0.8127.107 and its chromedriver, fantoccini 0.22.1; Firefox 161.0.1 with geckodriver 0.37.1 returned the whole element · **Caught by:** a check that decodes the screenshot (`zbarimg`) at every scale and scheme · **Recorded cases:** 1

WebDriver's element screenshot in Chromium returns only the part of the element inside the viewport; Firefox's
returns the whole element. A check that reads the image (decodes a code, compares pixels, measures it) then depends
on where the element sits: it passes in a tall window and reads a part at a bigger scale, in a shorter window, or with
more content above. Scroll the element into view (`scrollIntoView({block: "center"})` through the driver's execute)
before taking the screenshot, and give the check a way to fail on a partial image: a decode that must return the
whole text, or the image size compared with the element's rectangle times the scale.

## An option of a closed select is never visible: wait for it attached

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1, Chromium 151.0.7922.34; Firefox not run · **Caught by:** the test itself, which timed out on a correct page · **Recorded cases:** 1

Playwright's default wait asks for a visible element, and an `<option>` inside a closed `<select>` has no box of its
own: it is never visible, whatever the page does. A test that waits for an option with the default state times out on
a correct page. Wait for the state `attached`, then read the option or pick it with `selectOption`, which needs no
visible option.

```go
// BAD: times out, an option of a closed select is never visible
err := opt.WaitFor()
```

```go
// the option is in the page; a closed select never shows it
err := opt.WaitFor(playwright.LocatorWaitForOptions{State: playwright.WaitForSelectorStateAttached})
```

## A click on something that cannot be pressed waits the whole timeout: click by position, and never drop a click's error

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1, Chromium 151.0.7922.34; Firefox not run · **Caught by:** the slowest tests of the suite, listed by time · **Recorded cases:** 1

Before a click Playwright waits until the element is visible, still and enabled, 30 s by default. A label whose
control is disabled counts as not enabled, so a test that presses such a label to prove that nothing happens waits
the 30 s, gets an error and never presses. With the error dropped the test is green, slow and proves nothing. To
prove that a press does nothing, press the mouse at the middle of the element's box. Check the error of every
click, and print the slowest tests when a suite passes its time budget.

```go
// BAD: the label's box is disabled: 30 s, then an error nobody reads
page.Click(".chip.mine")
```

```go
// a real press on the spot, whatever the element allows
box, err := page.Locator(".chip.mine").BoundingBox()
if err != nil {
	t.Fatal(err)
}
if err := page.Mouse().Click(box.X+box.Width/2, box.Y+box.Height/2); err != nil {
	t.Fatal(err)
}
```

## A poll that evaluates on a page that reloads itself reads "Execution context was destroyed" as not yet

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1 with Chromium; a probe here on playwright-go v0.6201.1 and Chromium 158.0.8127.88 · **Caught by:** the flaky test itself, run five times · **Recorded cases:** 1

A page that reloads itself (after a deploy, a save, a timer) destroys the JavaScript context a test
reads from. A poll that calls `Evaluate` and fails on any error fails whenever one read lands on the
reload: "Execution context was destroyed, most likely because of a navigation". How often depends on
the poll's pace and the machine, so the test is flaky rather than red. Inside the poll, read that error
as "not yet" and go on polling until the deadline. Or wait for the navigation first and read the new page
after it.

```go
// BAD: one read that lands on the reload fails the test
v, err := page.Evaluate(`document.getElementById("ver")?.textContent || ""`)
if err != nil {
	t.Fatal(err)
}
```

```go
// poll reads the version until it says v2; an evaluate error (the page reloading) is "not yet".
func poll(page playwright.Page, want string, wait time.Duration) bool {
	deadline := time.Now().Add(wait)
	for time.Now().Before(deadline) {
		v, err := page.Evaluate(`document.getElementById("ver")?.textContent || ""`)
		if s, _ := v.(string); err == nil && s == want {
			return true
		}
		time.Sleep(50 * time.Millisecond)
	}
	return false
}
```

## A click that makes the page reload or leave is waited for as a navigation: the row in the database is there before the page goes

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1 with Chromium · **Caught by:** the same suite run faster, six processes at once · **Recorded cases:** 1

A save that ends in `location.reload()`, or a delete that leaves the page, starts a navigation of its own. A test
that clicks, polls the database for the new row and then calls `Goto` can be ahead of it: the row is written before the
page has its answer. The page's navigation then cancels the test's, and `Goto` fails with `net::ERR_ABORTED` on an
address that is fine. Wrap the click in the navigation it causes, then read the database. Do not repeat a `Goto` that
was aborted: that hides a page that reloads when it should not.

```go
// BAD: the row is there before the page has reloaded; the reload cancels the Goto
page.Locator(".save").Click()
waitForRow(t, db)
page.Goto(base + "/people/2") // net::ERR_ABORTED
```

```go
// GOOD: the click and the page's own navigation are one step
if _, err := page.ExpectNavigation(func() error { return page.Locator(".save").Click() }); err != nil {
	t.Fatal(err)
}
waitForRow(t, db)
page.Goto(base + "/people/2")
```

## Firefox's navigation entry ends a streamed page's response at its first byte: time the transfer with a mark at the body's end

**Applies:** dom, firefox · **Seen on:** Firefox 158; a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a benchmark whose transfer column read 0 in one browser only · **Recorded cases:** 2

In Firefox, `PerformanceNavigationTiming.responseEnd` for the page itself equals `responseStart`, even
when the body keeps arriving for hundreds of milliseconds after its first byte. Chromium reports the
real end. So a page probe or benchmark that reads the transfer time as `responseEnd - responseStart`
gets 0 in Firefox and a number in Chromium, and a comparison across browsers is wrong. Time a streamed
page's transfer with a mark that a script at the end of the body writes (`performance.mark`), or on the
server. Read the mark against `responseStart`.

```js
// BAD: 0 in Firefox for a page whose body streams
const nav = performance.getEntriesByType("navigation")[0];
const transfer = nav.responseEnd - nav.responseStart;
```

```html
<!-- the last thing in the body -->
<script>performance.mark("body-end");</script>
```

```ts
// The transfer of a streamed page: from the first byte to the mark the body's last script writes.
export function transferMs(): number {
  const nav = performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming;
  const end = performance.getEntriesByName("body-end")[0];
  if (!nav || !end) throw new Error("no navigation entry or no body-end mark");
  return end.startTime - nav.responseStart;
}
```

## Under a CSP without 'unsafe-eval', Playwright's waitForFunction takes a function, never a bare expression string

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1 with Chromium; a probe here on playwright-go v0.6201.1 and Chromium 158.0.8127.88 · **Caught by:** the first whole browser run after the page policy went strict · **Recorded cases:** 1

Playwright's `waitForFunction` with a bare expression string (`!document.getElementById("b").disabled`)
hands the string to a poller in the page, which evaluates it as code. A page whose policy has no
`'unsafe-eval'` refuses that: "EvalError: Evaluating a string as JavaScript violates the following
Content Security Policy directive". The function form (`() => ...`) goes through the protocol and runs.
`Evaluate` with a bare expression is not affected. When a page's policy goes strict, rewrite every
`waitForFunction` string as a function, and have the suite run under the policy the live serve sends.

```go
// BAD: the page-side poller evals the string; script-src 'self' refuses it
_, err := page.WaitForFunction(`!document.getElementById("b").disabled`, nil)
```

```go
func waitEnabled(page playwright.Page) error {
	// the function form goes through the protocol; a page with script-src 'self' runs it
	_, err := page.WaitForFunction(`() => !document.getElementById("b").disabled`, nil)
	return err
}
```

## A scroll or anchor test must need the scroll: put the target where only a scroll brings it to the top, and see it fail without the fix

**Applies:** dom, playwright · **Seen on:** playwright-go v0.6201.1 with Chromium; a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** the same test run with the fix taken out, which must fail · **Recorded cases:** 1

A browser test of a jump (a letter row, an anchor link, a "go to" button) checks where the target ends
up. When the target already sits in view, or so near the page's end that no scroll can bring it to the
top, the check passes whether the jump works or not. A check that the target clears a sticky bar then
passes on a page with no `scroll-margin-top`. Put the target where only a scroll brings it to the top,
with a window's height of page after it. Assert that before the jump, and run the test once with the fix
taken out to see it fail.

```ts
// BAD: the target is the page's last element; the check passes with or without scroll-margin-top
link.click();
if (card.getBoundingClientRect().top < bar.getBoundingClientRect().bottom) throw new Error("under the bar");
```

```ts
// A jump test first proves the jump must scroll: the target starts below the window, and enough page
// follows it for a scroll to bring it to the top. Otherwise the test passes on a page that never scrolled.
export function assertJumpNeedsScroll(doc: Document, targetId: string): void {
  const win = doc.defaultView;
  const target = doc.getElementById(targetId);
  if (!win || !target) throw new Error(`no window or no #${targetId}`);
  const top = target.getBoundingClientRect().top + win.scrollY;
  if (top - win.scrollY < win.innerHeight) throw new Error(`#${targetId} is already in view`);
  if (doc.documentElement.scrollHeight - top < win.innerHeight) {
    throw new Error(`#${targetId} is too near the end: no scroll can bring it to the top`);
  }
}
```

## A commit runs the browser tests of what it changed; the whole browser suite runs after a few tasks, against a time budget

**Applies:** playwright · **Seen on:** playwright-go v0.6201.1 with Chromium · **Recorded cases:** 2

A real-browser suite takes minutes. A session that runs the whole of it after every commit spends most
of its time waiting on tests that the change cannot reach. Run the browser tests of what a commit
changed, picked by name, and the whole suite once after a few tasks and before the close. This is no
license to let the suite grow slow: time the whole run against a budget measured from a clean run, warn
past it, and fail past a margin even when every test passed. Then the cost is cut, or the budget raised in
a commit that says why.

```bash
#!/bin/bash
# budget.sh <budget_s> <command...>: run a whole suite, print its time against its budget,
# warn past +25 %, fail past +50 % even when every test passed; otherwise pass the suite's status on.
set -u
budget=$1; shift
start=$SECONDS
"$@"; status=$?
took=$((SECONDS - start)); warn=$((budget * 125 / 100)); fail=$((budget * 150 / 100))
echo "$*: ${took} s, budget ${budget} s (warn ${warn}, fail ${fail})"
if [ "$took" -gt "$fail" ]; then
  echo "FAIL: past the budget; cut the cost, or raise the budget in a commit that says why" >&2
  exit 1
fi
[ "$took" -gt "$warn" ] && echo "WARN: more than 25 % past the budget" >&2
exit "$status"
```

## deno fmt moves an optional call's type arguments and the result fails deno check: guard with instanceof and call plainly

**Applies:** deno · **Caught by:** `deno check` after the format · **Recorded cases:** 2

`deno fmt` rewrites an optional call with type arguments, `t?.closest?.<HTMLAnchorElement>(sel)`, into
`t?.closest<HTMLAnchorElement>?.(sel)`. That is an instantiation expression, which TypeScript checks
against every overload of `closest`, and `deno check` refuses it (TS2344, "does not satisfy the
constraint 'keyof HTMLElementTagNameMap'"). The formatter changed what the code means to the checker.
Don't write that form. Test that the target is an `Element`, then call `closest<T>()` plainly. And run
`deno check` after every format, or format only files the repo keeps formatted.

**Check here (2026-12-24, deno 2.9.10):** changed files named `a /b.ts` and `-q.ts`. Through a plain `xargs` the
first became two arguments, `a` and `/b.ts`, the second an option, and nothing was formatted; the lines below formatted
and checked both, and nothing else. A `--` does not help: deno drops the names after it, and `deno fmt -- plain.ts`
in a folder with a `deno.json` formatted every file there.

```bash
# NUL between the names, ./ before each: a space splits nothing and "-q.ts" is no option.
git diff -z --name-only --diff-filter=AM HEAD -- '*.ts' | sed -z 's|^|./|' | xargs -0 -r deno fmt
git diff --stat HEAD
git diff -z --name-only --diff-filter=AM HEAD -- '*.ts' | sed -z 's|^|./|' | xargs -0 -r deno check
```

```ts
// BAD: deno fmt turns this into t?.closest<HTMLAnchorElement>?.(...), which fails with TS2344
const a = (e.target as Element | null)?.closest?.<HTMLAnchorElement>("a[href]");
```

```ts
// The target may be a text node or the document: test it is an Element, then call closest plainly.
export function link(e: Event): HTMLAnchorElement | null {
  const t = e.target;
  return t instanceof Element ? t.closest<HTMLAnchorElement>("a[href]") : null;
}
```

## An emulated phone's innerWidth grows with a page too wide for it: measure overflow against clientWidth

**Applies:** playwright, chromium · **Seen on:** playwright-go v0.6201.1 with Chromium; a probe here on playwright-go v0.6201.1 and Chromium 158.0.8127.88 · **Caught by:** a phone test that failed to see a table wider than the screen · **Recorded cases:** 1

A browser context opened as a phone (`IsMobile`, touch, a device scale) behaves like a phone's browser:
a page wider than the screen is zoomed out to fit, and `window.innerWidth` grows to the page's width. A
width check that looks for anything past `innerWidth` then finds nothing, on exactly the page it is
meant to catch. Measure against the layout width, `document.documentElement.clientWidth`, which stays
the screen's. A desktop context, without `IsMobile`, keeps `innerWidth` at the window's width.

```go
// BAD: on an emulated phone innerWidth grows to the page's width, so nothing is ever past it
v, err := page.Evaluate(`() => [...document.querySelectorAll("body *")].some(e => e.getBoundingClientRect().right > innerWidth)`)
```

```go
// overflowsPhone reports whether any element passes the layout width. On an emulated phone
// (IsMobile) innerWidth grows with a too-wide page; the layout width does not.
func overflowsPhone(page playwright.Page) (bool, error) {
	v, err := page.Evaluate(`() => { const w = document.documentElement.clientWidth;
		return [...document.querySelectorAll("body *")].some(e => e.getBoundingClientRect().right > w + 0.5); }`)
	past, _ := v.(bool)
	return past, err
}
```

## A test of the page's background reads the root's colour, then the body's: either one's computed style alone can be transparent

**Applies:** css, dom · **Seen on:** Firefox; a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** the colour test itself, which read transparent · **Recorded cases:** 1

The browser paints the page's canvas with the root element's background, or with the body's when the
root has none. `getComputedStyle` reports each element's own value, not the canvas. A stylesheet that
sets the background on `html` (or `:root`) leaves the body's computed `backgroundColor` at
`rgba(0, 0, 0, 0)`, and one that sets it on `body` leaves the root's at the same. A theme test that
reads one element gets transparent on half the stylesheets it could meet. Read the root's colour, and
the body's when the root's is transparent.

```js
// BAD: transparent when the stylesheet colours html
getComputedStyle(document.body).backgroundColor;
```

```ts
// The colour the page is painted with: the root's background, or the body's when the root has none
// (the browser then paints the canvas with the body's). getComputedStyle(body) alone misses the first case.
export function canvasBackground(doc: Document): string {
  const none = (c: string) => c === "transparent" || c === "rgba(0, 0, 0, 0)";
  const root = getComputedStyle(doc.documentElement).backgroundColor;
  return none(root) ? getComputedStyle(doc.body).backgroundColor : root;
}
```

## A page the browser renders proves nothing about its markup: tidy every generated page and read all of its output

**Applies:** html, firefox, chromium · **Seen on:** html5lib and tidy 5.7.45; a probe here on Firefox 161.0, Chromium 158.0.8127.88 and tidy 5.8.0 · **Caught by:** tidy over every page, any warning failing the build · **Recorded cases:** 1

A browser and an HTML5 parser such as html5lib take invalid markup without a word: a `div` inside a `pre`
(which allows only phrasing content) stays in the tree, renders, and logs nothing. So "the strict parse
passed" and "it looks right" say nothing about validity. Run tidy over every generated page, read the
whole output, and fail the build on any warning. A warning class that is accepted is switched off by name,
with the reason in a comment, never by reading only the first lines.

```bash
# BAD: five lines of 285 pages of warnings read, the rest never seen
make check | head -5
```

```bash
#!/bin/bash
# tidy-all.sh <site dir>: tidy every generated page and read all of it; any warning or error fails,
# and so does a site with no page in it or a folder find cannot read.
# A browser and an HTML5 parser take invalid markup without a word, so they prove nothing here.
set -u
pages=0; bad=0
while IFS= read -r -d '' f; do
  pages=$((pages + 1))
  out=$(tidy -q -e "$f" 2>&1)
  if [ -n "$out" ]; then
    bad=$((bad + 1))
    printf '%s\n%s\n' "$f:" "$out"
  fi
done < <(find "$1" -name '*.html' -print0)
wait "$!" || { echo "tidy: find did not read all of $1" >&2; exit 1; }
echo "tidy: $bad of $pages pages with warnings"
[ "$pages" -gt 0 ] && [ "$bad" = 0 ]
```

```html
<style>
.icon { fill: none; stroke: #5ea8ec; stroke-width: 1.6; } /* presentation in CSS, not on the svg element */
</style>
<svg class="icon" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 22 14" width="22" height="14"><rect x="1" y="1" width="17" height="12" rx="2"/></svg>
```

## A browser's TMPDIR is an absolute path: Firefox's content processes resolve a relative one elsewhere, and a video that leaves its memory cache fails

**Applies:** firefox, webdriver, playwright · **Seen on:** Firefox 161.0 under geckodriver 0.37.1 · **Caught by:** Firefox's own log, `ReadCacheFile failed` from `dom/media/MediaCache.cpp` · **Recorded cases:** 1

A test that gives each browser a temp folder of its own (see "A launched Chromium leaves files in TMPDIR
after a clean close") is tempted to keep the path short with a relative one, because Chromium puts a unix
socket under TMPDIR and a socket path holds at most 107 bytes. Firefox's content processes do not run in
the driver's directory, so a relative TMPDIR points nowhere for them. Firefox keeps a small media file of
known length in memory and spools everything else to a file under TMPDIR: a big video, or one sent with no
length, then fails (`error` 4 or 3, no metadata, a seek that never ends) while a small one plays. Pages
without media show nothing wrong. Give the browser an absolute TMPDIR, and make it short by choosing a short
root, never by making it relative.

```python
# BAD: Chromium's socket fits, Firefox's media cache does not
env = dict(os.environ, TMPDIR="t")
```

```python
import os
import tempfile
from pathlib import Path


def browser_env(root: Path) -> tuple[Path, dict[str, str]]:
    """A temp folder for one browser and the environment that points it there.

    TMPDIR is absolute: Firefox's content processes do not start in the driver's directory,
    and its media cache file lives under TMPDIR. Keep root short for Chromium's unix socket
    (107 bytes at most), but never shorten the path by making it relative.
    """
    tmp = Path(tempfile.mkdtemp(prefix="b", dir=root)).resolve()
    return tmp, dict(os.environ, TMPDIR=str(tmp))
```

## A DOM test harness under Deno installs its fake localStorage with Object.defineProperty: a plain assignment is ignored and the tests share Deno's store on disk

**Applies:** deno · **Caught by:** a test that seeds Deno's own store with a stale key, then expects the harness's store to be empty · **Recorded cases:** 1

Deno has a `localStorage` of its own, an accessor on `globalThis` that persists on disk per `--location`.
`globalThis.localStorage = fake` does not throw and does not replace it: the setter ignores the assignment.
A harness that installs its fake that way runs every test against Deno's store, so a key one test or one
run leaves behind changes what the next one sees, and a test fails only after another has run. The accessor
is configurable: install a fresh in-memory store per test with `Object.defineProperty`.

```ts
// BAD: no error, no effect; the tests keep using Deno's store on disk
(globalThis as any).localStorage = fakeStorage;
```

```ts
// A DOM test harness installs its own localStorage: a fresh in-memory store per test.
// Deno's own is an accessor on globalThis whose setter ignores a plain assignment, and it
// persists on disk, so keys would leak across tests and runs.
export function installStorage(): Map<string, string> {
  const m = new Map<string, string>();
  const store: Storage = {
    get length() { return m.size; },
    clear: () => m.clear(),
    getItem: (k) => m.get(k) ?? null,
    key: (i) => [...m.keys()][i] ?? null,
    removeItem: (k) => void m.delete(k),
    setItem: (k, v) => void m.set(k, String(v)),
  };
  Object.defineProperty(globalThis, "localStorage", { value: store, configurable: true, writable: true });
  return m;
}
```

## Never return, from an evaluate, the promise of a request the test holds: start it with a click or an evaluate that returns nothing

**Applies:** playwright, htmx · **Seen on:** Playwright for Python 1.63.0 (sync API), Chromium 158.0.8127.107, htmx 2.0.4 · **Caught by:** the test's own time cap, set near the suite's budget · **Recorded cases:** 1

`page.evaluate` waits for the value the page function returns, and a returned promise is
awaited. `htmx.ajax(...)` and `fetch(...)` return a promise that settles only when the
request ends. A test that holds that request (a `page.route` handler that keeps the route
to fulfill it later, to see the page while it waits) can only let it go after the evaluate
returns, and the evaluate returns only after the request ends: the test hangs until its
timeout, with no error naming why. Send the request the way a person does (click the
control that sends it), or from an evaluate whose function returns nothing, and keep any
promise on `window` to read after the release.

```python
# BAD: the evaluate awaits the fetch's promise; the route holds the fetch until
# after the evaluate returns, so neither ever happens
held = []
page.route(re.compile(r"/held$"), lambda route: held.append(route))
page.evaluate("() => fetch('/held').then(r => r.text())")
```

```python
held = []
page.route(re.compile(r"/held$"), lambda route: held.append(route))
# The evaluate returns nothing: the request starts, the call ends at once
page.evaluate("() => { window.got = fetch('/held').then(r => r.text()); }")
while not held:
    page.wait_for_timeout(20)  # runs the route handler (sync API)
# ... check the page while the request is held ...
held[0].fulfill(body="released")
assert page.evaluate("() => window.got") == "released"
```
