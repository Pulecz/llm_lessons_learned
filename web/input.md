# Web pages: input

## Text another user sends is processed in linear time and tested at the size the server accepts

**Applies:** dom · **Caught by:** a security rescan of the change before it was offered · **Recorded cases:** 1

A page that turns another user's text into markup (links, mentions, emoji) runs that code
on everyone's browser who sees the message, and a chat may replay recent messages to whoever
joins later. A step that rescans the whole string inside a loop over that string is
quadratic: invisible on the examples a test is written from, a frozen tab on a message the
size the server accepts. Bound the work twice: make each pass linear (count once, update the
count as the loop moves), and cap what one match may cover before the loop runs. Test it with
an input as large as the server allows, not only with the cases from the bug report.

```js
// BAD: two full scans of the link for every character dropped, and no cap on the link
while (link.length > 0 && link.endsWith(")") &&
       link.split("(").length < link.split(")").length) link = link.slice(0, -1);
```

```js
// @ts-check
const MAX_LINK = 2048;
/** @type {Record<string, string>} */
const OPENERS = { ")": "(", "]": "[", "}": "{" };

/**
 * Drops trailing punctuation and closing brackets the link does not open.
 * Counts the brackets once, so the cost is linear in the link's length.
 * @param {string} link
 * @returns {string}
 */
export function trimTail(link) {
  /** @type {Record<string, number>} */
  const count = { "(": 0, ")": 0, "[": 0, "]": 0, "{": 0, "}": 0 };
  for (const c of link) if (c in count) count[c]++;
  let end = link.length;
  while (end > 0) {
    const c = link[end - 1];
    if (".,;:!?'*".includes(c)) {
      end--;
    } else if (c in OPENERS && count[OPENERS[c]] < count[c]) {
      count[c]--;
      end--;
    } else {
      break;
    }
  }
  return link.slice(0, end);
}

/**
 * The link a match becomes: at most MAX_LINK characters, then trimmed;
 * the rest of a longer match stays text.
 * @param {string} match
 * @returns {string}
 */
export function linkOf(match) {
  return trimTail(match.slice(0, MAX_LINK));
}
```

## A tap acts on its click, and a tenth of a second later without one: Chromium sends no click for a tap soon after a swipe

**Applies:** dom, chromium, playwright · **Caught by:** a browser test that sends real touches (`Input.dispatchTouchEvent`), a tap right after a swipe · **Recorded cases:** 1

A page that reads gestures from pointer events knows of a tap at `pointerup`. Acting there is too early when the
tap shows buttons: the browser finds the click's target after `pointerup`, so a button that just came back under
the finger takes the click and is pressed. Acting on `click` alone is too late or never: Chromium takes a tap
soon after a swipe for "stop the scroll" and sends no click, also where `touch-action: none` lets nothing scroll.
So remember the tap at `pointerup`, act on the click that follows, and act 100 ms later when none came. Test with
touches sent through the browser's protocol, not with made-up pointer events: those always bring what the test
sends, and hide both faults. Where the page itself scrolls, leave the tap to `click`: there it does stop a glide.

```ts
// BAD: a button the tap brings back gets this same tap's click
box.addEventListener("pointerup", () => box.classList.toggle("bare"));
```

```ts
// tap() runs once for a finger that went down and up in place: on its click, or 100 ms after it without one.
export function onTap(box: HTMLElement, tap: () => void): void {
  let from: { x: number; y: number } | null = null;
  let waiting: ReturnType<typeof setTimeout> | undefined;
  const act = () => {
    if (waiting === undefined) return;
    clearTimeout(waiting);
    waiting = undefined;
    tap();
  };
  box.addEventListener("pointerdown", (e) => {
    act();
    from = e.pointerType === "touch" && e.isPrimary ? { x: e.clientX, y: e.clientY } : null;
  });
  box.addEventListener("pointercancel", () => (from = null));
  box.addEventListener("pointerup", (e) => {
    if (from && Math.hypot(e.clientX - from.x, e.clientY - from.y) < 10) waiting = setTimeout(act, 100);
    from = null;
  });
  box.addEventListener("click", act);
}
```

## Firefox tells a page of no press on a video with the browser's own controls: a hold or a swipe there is made from its touch events and :active

**Applies:** dom, css, firefox · **Seen on:** Firefox 162.0.2, headless; Chromium tells the page everything but presses on the control bar · **Caught by:** the same script run in a real Firefox; no Chromium test can · **Recorded cases:** 1

On `<video controls>` Firefox keeps `pointerdown`, `pointerup`, `mousedown`, `mouseup` and `click` for its own
controls, on the whole picture, and capture on `window` does not see them either. The page gets the moves, `play` and
`pause`, and a finger's `touchstart`, `touchmove` and `touchend`. So a gesture on such a video works in Chromium and does
nothing in Firefox, without an error. Best is a player with controls of its own: without the attribute every event
arrives. Until then make the press from what leaks: a finger's from its touch events, a mouse button's from `:active`,
which Firefox does set on the video, by an animation that begins with it. While your gesture runs take `controls` off,
or the release pauses the video, which the page cannot prevent; put it back a task after the release. In Chromium skip
what arrives twice: a trusted `pointerdown` comes before the `touchstart` and before the animation.

```css
.viewer video:active { animation: video-pressed 60s; }
@keyframes video-pressed { from { outline-offset: 0; } }
```

```ts
// press and release run for a mouse button on a <video controls> that the browser kept to itself.
export function keptPresses(vid: HTMLVideoElement, press: (x: number, y: number) => void, release: () => void): void {
  let at: { x: number; y: number } | null = null; // where the mouse lies, no button down
  vid.addEventListener("pointermove", (e) => {
    if (e.pointerType === "mouse" && e.buttons === 0) at = { x: e.clientX, y: e.clientY };
  });
  vid.addEventListener("pointerdown", () => (at = null)); // the browser tells: nothing to make up
  vid.addEventListener("touchstart", () => (at = null), { passive: true }); // a finger sets :active too
  vid.addEventListener("animationstart", (e) => {
    if (e.animationName === "video-pressed" && at) press(at.x, at.y);
  });
  vid.addEventListener("animationcancel", (e) => {
    if (e.animationName === "video-pressed" && at) release();
  });
}
```
