# Web pages: forms

## A datalist option shows only when its label, else its value, holds the whole typed text

**Applies:** html · **Recorded cases:** 2

A `<datalist>` attached to an input shows the person suggestions, but the browser filters
them against what is in the input, and the page never sees that filter run. Firefox shows an
option only when the option's `label`, or its text, or else its `value`, contains the
**whole** text of the input, ignoring case; nothing else counts. So a suggestion that is
right but spelled differently from what was typed is hidden: a canonical name answered for
an alias, a quote the grammar adds around a spaced name, the earlier words of the box
re-joined with different spacing. Answer with the text that matched, and when the value has
to differ (the form a pick writes into the box), give the option a `label` that is the
typed text with the completion added. Chromium matches more loosely and shows the label next
to the value, so a page tested only in Chromium looks fine.

The rule is Firefox's own code: `getDataListSuggestions` in
`actors/FormHistoryChild.sys.mjs`, read from Firefox 158.0.1's `omni.ja`, keeps an option when
`(option.label || option.text || option.value).toUpperCase().includes(input.value.toUpperCase())`.
The popup is native UI, outside the page's DOM, so no headless page test can see which
options it shows; test the rule as a pure function, and let a headed Firefox be the proof.

```js
// BAD: the value is the only text, and it adds quotes the person did not type
el.value = head + "@" + (name.includes(" ") ? `"${name}"` : name);
```

```ts
type Term = { kind: "#" | "@"; term: string; alts: string };

/** Firefox's datalist filter, as a pure function to test against. */
export function firefoxShows(box: string, o: { value: string; label: string }): boolean {
  return (o.label || o.value).toUpperCase().includes(box.toUpperCase());
}

/**
 * The options for the names a lookup answered. value is what a pick writes (a
 * spaced name in quotes); label is the box's text with the name completed, so
 * it always holds what was typed.
 */
export function suggestionOptions(box: string, ac: Term, names: string[]) {
  const head = box.slice(0, box.length - ac.term.length - ac.alts.length - 1);
  const typedQuote = ac.term.startsWith('"');
  return names.map((n) => ({
    value: head + ac.kind + ac.alts + (n.includes(" ") ? `"${n}"` : n),
    label: head + ac.kind + ac.alts + (typedQuote ? `"${n}"` : n),
  }));
}
```

## A dialog that brings back one of its choices brings back every choice that changes the result

**Applies:** dom · **Recorded cases:** 1

A page opened again by a link or in a new tab starts every `<select>` at its markup's selected
option and every input at its markup value; only the Back button's page cache and Firefox's own
reload sometimes keep what the person picked, and a page cannot count on either. A dialog that restores some of
its fields from `localStorage` (the last folder, say) and not the others looks, on a reopen, as if
it remembered the person's setup, and sends the defaults of the rest without a word. Restore and
store every field that changes what the action does, together; restore a stored value only when
the control still offers it, and wrap each storage call in `try`, because a private window or a
blocked site can refuse storage. Then state each of those choices on the confirmation or dry run in
the words of the control the person picked it with, so a default that slipped through shows before
the action runs.

```ts
// BAD: the folder comes back, the layout starts at its first option again
tgt.value = localStorage.getItem("app.exportTarget") ?? "";
```

```ts
/** The fields of a dialog that change what its action does, kept together. */
const KEPT = { target: "app.exportTarget", layout: "app.exportLayout" } as const;

/** On open: bring each field back, a select only to a value it still offers. */
export function restore(tgt: HTMLInputElement, lay: HTMLSelectElement): void {
  try {
    tgt.value = tgt.value || localStorage.getItem(KEPT.target) || "";
    const l = localStorage.getItem(KEPT.layout);
    if (l && [...lay.options].some((o) => o.value === l)) lay.value = l;
  } catch { /* storage refused: the defaults stay */ }
}

/** On send: store every one of them, not only the one that was slow to type. */
export function store(tgt: HTMLInputElement, lay: HTMLSelectElement): void {
  try {
    localStorage.setItem(KEPT.target, tgt.value);
    localStorage.setItem(KEPT.layout, lay.value);
  } catch { /* storage refused */ }
}
```

## The page's copy of a search grammar reads every spelling the server takes

**Applies:** dom · **Recorded cases:** 2

A search box whose server parses a small query language usually has a second, smaller reader of the
same language in the page: the one that finds the word under the caret to suggest names, or turns a
token into a chip. The two are written at different times and each is tested with the spelling its
builder had in mind, so a form the server accepts (or should) can reach the page's reader as nonsense.
Give both readers the same list of spellings, and test each with every spelling the other accepts: a
pair of inputs that mean one search must give one lookup on the page and one query on the server. A
pick from the list writes back what was typed, so the box keeps the person's spelling.

## A GET form sends only the fields that are filled: drop the empty ones on formdata, for GET forms alone

**Applies:** html, dom · **Recorded cases:** 2

A browser sends every field of a GET form, an empty one too, as `name=`. A search page with a few selects
and a box makes a URL that lists each control, and the person reading it cannot tell which one meant
anything; two URLs give one page, and a copied link carries noise. The fix belongs in one place for every
page: the `formdata` event, which the browser fires while it builds the entry list, on a button's submit
and on `form.submit()` (a select that submits itself) alike, with the list in hand to change. Drop the
empty entries there, and only for a form whose markup says `method="get"`: `new FormData(form)` in a
script fires the same event on any form, and an empty field of a POST form can be a value (a setting
cleared). Read the attribute, not the `method` property, which reports `get` for a form with no method.
A page that reads a field sent empty apart from no field marks it (`data-keep-empty`) and the filter keeps
it. Test in a real browser: the URL after Enter in the box, after a select's own submit, a POST form's
empty field still sent, and the marked field kept.

## An input pattern compiles with the v flag: escape a hyphen at either end of a class, or the browser drops the check

**Applies:** html, chromium, firefox · **Seen on:** Chromium of playwright-go v0.6201.1; a probe here on Firefox 161.0 and Chromium 158.0.8127.88 · **Caught by:** a browser test that fails on any console error · **Recorded cases:** 1

The HTML spec compiles a `pattern` attribute as a regular expression with the `v` flag. In `v` mode a `-`
at the start or the end of a character class is a syntax error, and so are `(`, `)`, `{`, `}`, `/` and `|`
inside one; the older `u` mode read all of them as plain characters. A pattern that does not compile is
ignored, not reported: the field takes any value, `validity.patternMismatch` stays false, and the form
submits. Chromium logs "Pattern attribute value ... is not a valid regular expression" to the console;
Firefox says nothing a test can read. Escape those characters inside a class (`[A-Za-z0-9_\-]`), and test
each pattern by compiling it with the `v` flag, or by typing a value it must refuse and asserting
`checkValidity()` is false.

```html
<!-- BAD -->
<input name="name" pattern="[A-Za-z0-9_-]+">
```

```html
<label>name <input name="name" pattern="[A-Za-z0-9_\-]+" title="letters, digits, _ and -"></label>
```

```ts
// Every pattern on the page compiles the way the browser compiles it: with the v flag.
export function brokenPatterns(root: ParentNode): string[] {
  const broken: string[] = [];
  for (const el of root.querySelectorAll<HTMLInputElement>("input[pattern]")) {
    try {
      new RegExp(`^(?:${el.pattern})$`, "v");
    } catch {
      broken.push(`${el.name}: ${el.pattern}`);
    }
  }
  return broken;
}
```

## A field staged on Enter and again by a flush stages only text that is there: an emptied field wipes the staged value

**Applies:** dom · **Caught by:** a unit test that stages with Enter, then runs the submit's flush · **Recorded cases:** 1

A form that stages a typed value when Enter is pressed, and clears the field for the next one, often
flushes every field once more before it posts, so text typed without Enter is not lost. That second
flush reads the field Enter just emptied. If it stages whatever the field holds, it stages the empty
text over the value Enter staged, and the post goes out without it. A flush stages only text that is
there. Test the order a person uses: type, Enter, then the submit, and assert the staged value went out.

```ts
// BAD
const commitDetails = () => {
  state = setDetails(state, detailsInp.value || "");
  detailsInp.value = "";
};
```

```ts
// A field stages its text on Enter, and again in the flush every Apply runs first.
export type Staged = { details?: string };

export function flushDetails(state: Staged, field: { value: string }): Staged {
  const text = field.value.trim();
  if (!text) return state; // an emptied field stages nothing: Enter already staged it
  field.value = "";
  return { ...state, details: text };
}
```

## One choice gets one control: a filter field over the hidden select, opened empty, never with its text selected

**Applies:** dom, chromium · **Seen on:** Chromium 158.0.8127.88 and Firefox 161.0 (a probe here) · **Recorded cases:** 1

A menu with a filter box beside it is two controls for one choice: the person types in one place and
picks in another. Put one field over the select instead. Hide the select and keep it in the form: a
pick sets its value and fires its own `change` event, so the page applies a choice exactly as before,
and without scripts the plain select is all there is. Open the field empty, with the current choice as
its placeholder, and put the name back on close. Selecting the field's text on open is not enough: in
Chromium a second click into a field that already has focus moves the caret when the mouse is released,
after the page's click handler. The text a person types is then added to the old name, and matches
nothing.

```ts
// One field over the select: the select stays in the form, keeps the value and fires its own change.
export function pickField(select: HTMLSelectElement): HTMLInputElement {
  const field = document.createElement("input");
  field.setAttribute("role", "combobox");
  const current = () => select.selectedOptions[0]?.text ?? "";
  field.value = current();
  field.addEventListener("focus", () => {
    // Open empty, the current choice as the placeholder: a select() here does not survive a
    // second click in Chromium, and typed letters would be added to the old name.
    field.placeholder = current();
    field.value = "";
  });
  field.addEventListener("blur", () => {
    field.value = current();
  });
  select.hidden = true;
  select.after(field);
  return field;
}

export function pick(select: HTMLSelectElement, value: string): void {
  select.value = value;
  select.dispatchEvent(new Event("change", { bubbles: true })); // the page applies it as before
}
```

## A text box stages its value on change, not on Enter alone, and Apply flushes every box first: a pick from a list is a change, not a key press

**Applies:** dom, html · **Caught by:** a test that types a value, presses no Enter, applies, and finds the value in the post · **Recorded cases:** 1

A box that adds what was typed to a list (an artist, a tag) often stages it on Enter only. People do not
press Enter: they pick a name from the suggestions, which is a `change` and no key press, or they type and
click Apply. Both stage nothing, and Apply posts without the value. Stage on `change` too (it fires on a
pick, and on leaving the box), and let Apply flush every box before it posts, for a submit that does not
move the focus (a keyboard shortcut). The flush stages only text that is there: see "A field staged on
Enter and again by a flush stages only text that is there".

```ts
// BAD: a pick, or a value typed before Apply, never stages
box.addEventListener("keydown", (e) => { if (e.key === "Enter") stage(box.value); });
```

```ts
// A text box stages its value on change (a pick, a blur, Enter), and Apply flushes every box first.
export function stageOnChange(box: HTMLInputElement, stage: (text: string) => void): () => void {
  const flush = () => {
    const text = box.value.trim();
    if (!text) return; // an emptied box stages nothing
    stage(text);
    box.value = "";
  };
  box.addEventListener("change", flush);
  box.addEventListener("keydown", (e) => {
    if (e.key === "Enter") flush();
  });
  return flush;
}

export function onApply(flushes: Array<() => void>, post: () => void): void {
  for (const f of flushes) f(); // a value typed and never left still goes out
  post();
}
```

## Save posts only the fields that changed since editing started: a stored value the field cannot show reads back empty, and posting every field blanks it

**Applies:** dom, html · **Caught by:** a test that renders a stored value the field cannot show, saves an edit of another field, and finds the stored value untouched · **Recorded cases:** 1

A field reads back only what it can show. A date input given `2026`, `2026-8-5` or `2026-02-30` has `value`
`""`. A Save that posts every field of the form posts that empty value too, and the stored date is gone though the person only changed the title.
Snapshot each field's `value` when editing starts and post only the fields whose value differs at Save.
A check box and a radio button keep the same `value` whether ticked or not, so read `checked` there, and every picked option
of a select. A cleared box sends nothing in a form's own post: send its name with an empty value, and have the
server read that as cleared.
Compare with that snapshot, not with the value attribute: the attribute still holds `2026`, so the untouched
date would count as changed.

```ts
// BAD: every field goes out, the date the input could not show as ""
await fetch(form.action, { method: "POST", body: new FormData(form) });
```

```ts
// Save posts only the fields the person changed. The snapshot is what each name holds when editing
// starts, as the browser reads it: a stored value the field cannot show reads "" then and at Save.

/** What a field holds: a box or a radio only when ticked, a select every picked option. */
function picked(el: Element): string[] {
  if (el instanceof HTMLSelectElement) return [...el.selectedOptions].map((o) => o.value);
  if (el instanceof HTMLTextAreaElement) return [el.value];
  if (!(el instanceof HTMLInputElement) || el.type === "file") return []; // a file has its own upload
  return /^(checkbox|radio)$/.test(el.type) && !el.checked ? [] : [el.value];
}

/** Each name's values; a radio group, or the boxes of one name, is one list. */
export function startEdit(form: HTMLFormElement): Map<string, string[]> {
  const out = new Map<string, string[]>();
  for (const el of form.elements) {
    const name = el.getAttribute("name");
    if (name) out.set(name, [...(out.get(name) ?? []), ...picked(el)]);
  }
  return out;
}

export function changedFields(form: HTMLFormElement, start: Map<string, string[]>): FormData {
  const out = new FormData();
  for (const [name, now] of startEdit(form)) {
    if (JSON.stringify(now) === JSON.stringify(start.get(name))) continue;
    for (const v of now.length ? now : [""]) out.append(name, v); // nothing picked: "" says cleared
  }
  return out;
}

/** In the browser test: clearing the box posts the box alone, not the date, not the radio group. */
export function checkChangedFields(): void {
  const form = document.createElement("form");
  form.innerHTML = `<input name="title" value="a"><input type="date" name="date" value="2026">
    <input type="checkbox" name="sealed" value="1" checked>
    <input type="radio" name="kind" value="film"><input type="radio" name="kind" value="clip" checked>`;
  const start = startEdit(form);
  form.querySelector<HTMLInputElement>("[name=sealed]")!.checked = false;
  const sent = JSON.stringify([...changedFields(form, start)]);
  if (sent !== '[["sealed",""]]') throw new Error(`posted ${sent}`);
}
```

## A search token reads what gets pasted with it, and the syntax help lists every value: a copied trailing colon or a placeholder in the help makes a search match nothing

**Applies:** dom · **Caught by:** a test of the reader with each token as copied out of a sentence; a test that the help names every value the reader takes · **Recorded cases:** 1

Search tokens get typed from help text and pasted from notes, chats and handovers. A token copied from
"Search `opt:failed`: ..." arrives as `opt:failed:`, and a reader that takes only the exact form matches
nothing and says nothing. A help that writes `opt:VALUE` leaves the person to guess the values. Draw the help
from the same table the reader uses, so it names each value and what it means. Drop the trailing colon a
key:value word picked up, and only that: a trailing `.` can be part of a path search. A known key with a
value that does not read is said beside the result count, with the values it takes, and filters nothing.

```ts
// One table holds every token and every value: the parser reads it, and the help is drawn from it,
// so the help can never say "opt:VALUE" while the parser knows three values.
export const TOKENS: Record<string, Record<string, string>> = {
  opt: { yes: "optimized", no: "not optimized yet", failed: "the optimizer gave up" },
  plays: { yes: "plays in the browser", no: "needs a transcode", silent: "plays, no sound" },
};

export type Read = { key: string; value: string } | { error: string } | { text: string };

// A word copied out of a sentence brings its colon ("Search opt:failed: ..."). A key:value word
// drops one trailing colon; a one-colon word and a quoted string stay as typed.
export function readWord(word: string): Read {
  if (word.startsWith('"')) return { text: word };
  const w = /^[^:]+:[^:]+:$/.test(word) ? word.slice(0, -1) : word;
  const i = w.indexOf(":");
  const key = w.slice(0, i), value = w.slice(i + 1);
  // Object.hasOwn, not "in": every object inherits a "constructor", and "in" takes it for a token.
  if (i < 0 || !Object.hasOwn(TOKENS, key)) return { text: word };
  if (!Object.hasOwn(TOKENS[key], value)) {
    // Said beside the result count; the token filters nothing.
    return { error: `not understood: ${w} - ${key}: takes ${Object.keys(TOKENS[key]).join(", ")}` };
  }
  return { key, value };
}

export function helpItems(): string[] {
  return Object.entries(TOKENS).flatMap(([k, vs]) => Object.entries(vs).map(([v, what]) => `${k}:${v} - ${what}`));
}

/** For the test: a word every object inherits is no key and no value. */
export function checkInherited(): void {
  if (!("text" in readWord("constructor:name"))) throw new Error("constructor: read as a key");
  if (!("error" in readWord("opt:constructor"))) throw new Error("opt:constructor read as a value");
}
```
