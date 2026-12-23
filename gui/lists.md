# Desktop user interfaces: lists

## A selection follows its rows by key through a list change

**Applies:** general · **Caught by:** a list that changes while the user works in it (a live queue that a feeder tops up), with a context menu open on a selected row · **Recorded cases:** 1

Keep a selection as stable keys (an id, a URI), not row indices, and carry it across every
change of the list: each key to its new row; rows that are gone leave the selection. A cursor
whose row is gone moves to the nearest survivor. Clearing the selection because "the list
changed" breaks it whenever the list changes on its own.

```rust
use std::collections::HashMap;
use std::hash::Hash;

/// Carry a selection across a change of the list: each selected row follows its
/// stable key (an MPD song id, a file URI) to its new index; rows that are gone
/// leave the selection.
pub fn remap<K: Eq + Hash + Copy>(selected: &[usize], old: &[K], new: &[K]) -> Vec<usize> {
    let at: HashMap<K, usize> = new.iter().enumerate().map(|(i, k)| (*k, i)).collect();
    let mut out: Vec<usize> = selected.iter().filter_map(|&i| old.get(i)).filter_map(|k| at.get(k).copied()).collect();
    out.sort_unstable();
    out
}

#[cfg(test)]
mod tests {
    #[test]
    fn a_selection_follows_its_rows_and_drops_the_gone() {
        // Ids 7 and 9 selected; the list trims 5 from the top and drops 9.
        assert_eq!(super::remap(&[1, 3], &[5, 7, 8, 9], &[7, 8, 10]), vec![0]);
    }
}
```

## Chrome does not move under the pointer

**Applies:** general · **Caught by:** clicking the same control twice in a row (a header sort, then its flip) · **Recorded cases:** 2

A control that appears on a state change must not shift what the user is about to click again.
Put it where space is already reserved (a context menu, a fixed strip), or reserve the space
always.

A bar the user calls up with a key is the exception: it takes its conventional place (a menu
bar on the very top) and the chrome below it moves. The user is not about to click where it
lands.

## A header spans exactly what its rows span

**Applies:** general · **Caught by:** a gutter or icon column switched on: each header label still starts over its column's first cell · **Recorded cases:** 1

The header and the rows get their column area from one function; anything drawn left of the
columns (a gutter, an icon, a selection strip) is subtracted there, once. Two pieces of
arithmetic for one layout drift apart as soon as one of them changes.

## An automatic scroll yields to the user

**Applies:** general · **Caught by:** a double-click on a row that is already visible; a change of the current item while the user reads far down the list · **Recorded cases:** 1

An automatic scroll (the current item changed, a keyboard move) first checks whether the row is
already fully in view, and does nothing if so. It also yields for a few seconds after the user
scrolled the list or moved its cursor. Only an explicit "jump to current" scrolls
unconditionally.

```rust
use std::time::{Duration, Instant};

/// After the user scrolled a list or moved its cursor, automatic follows wait this long.
pub const FOLLOW_PAUSE: Duration = Duration::from_secs(8);

/// Where an automatic scroll to `row` should go, or `None` to leave the list where it
/// is: the row is already fully in view, or the user browsed it lately. `force` is an
/// explicit "jump to current", which always scrolls.
pub fn follow_target(row: usize, stride: f32, view_h: f32, offset: f32, force: bool, last_browse: Option<Instant>) -> Option<f32> {
    let top = row as f32 * stride;
    let in_view = top >= offset && top + stride <= offset + view_h;
    let browsing = last_browse.is_some_and(|t| t.elapsed() < FOLLOW_PAUSE);
    if !force && (in_view || browsing) {
        return None;
    }
    Some((top - view_h * 0.4).max(0.0))
}
```

## A list that makes its rows on demand is checked at its lowest row, and by how many rows it made

**Applies:** general · **Caught by:** after a turn of the wheel, a check that the lowest row on screen has its content; a count of the rows made before the first frame, on a list of 50,000 · **Recorded cases:** 1

A list that makes rows or pictures only when they come into view can fail in two ways that look
like something else. The toolkit scrolls it by itself (wheel, bar, finger) and never tells the
code that makes the rows, so the new part stays empty. Or it quietly makes every row at once, and
the window seems to hang. Connect the toolkit's own scroll position to the code that makes the
rows, not only the scrolling the app does itself. A check that "the list moved" passes in the
first case: look at the lowest row.
