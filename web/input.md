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
