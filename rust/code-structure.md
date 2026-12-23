# Rust: code structure

## Split a long function where a part has one job and a name; a loop body that needs a struct to carry the loop's state stays inline

**Applies:** rust · **Caught by:** clippy `too_many_lines` flags the length, never where to cut · **Recorded cases:** 1

`too_many_lines` (pedantic, 100 lines by default) says a function is long. It says nothing about
where to cut, and two splits that both silence it read very differently:

- A dispatcher whose arms use nothing but the command's own fields splits cleanly. Each arm
  becomes one call, the bodies move unchanged, and the `match` reads as a table of contents.
- A loop that builds several accumulators (a seen-set, the entries it replaces, its results, notes
  for the user) does not. Moving the loop body out needs a struct whose only job is to carry those
  accumulators across the call, plus a long parameter list. The reader of the new function then has
  to know what each field means outside it.

Take out only the parts that have one job, a name and few inputs: a four-way input check, a
fallback with its note, a check after the loop. Keep a sequence of checks whose order matters
inline. Draft the split in a scratch copy and read it before committing, because the lint cannot
tell the two kinds apart.

## A big source file is split in two releases: moves first, proven by a text compare, then the long functions

**Applies:** rust · **Caught by:** `cargo hack check --each-feature` finds the lost gates; nothing finds the rest · **Recorded cases:** 1

Moving code and changing code in one step hides the change. First move whole functions with a script and
prove it: a second script compares the text of every function before and after, without indentation and
`pub(crate)`, and names each one that differs. Release that. Cut the long functions in the next release;
a fault then says by itself which half it came from.

What a move breaks in Rust, and what to do about it:

- **Feature gates.** An import that was used by a `#[cfg(feature = "video")]` function stood beside other
  users in the big file. Alone in a new file it is unused, or missing, in the build without the feature.
  The full build is silent. Check each feature alone after every move.
- **Private fields.** A field is seen by the module that defines it and the modules below it. Keep the
  state struct in the parent file and put the new files under it; in a sibling file each field needs a
  `pub(crate)`.
- **File names.** `mod.rs`-free folders invite a second `bar.rs` or `frame.rs`. Logs and panics print the
  name, so keep names unique across the workspace.

Before a table, a reader or a command line is cut, write down what the old one answers: every command with
its group and phrase, every key, the words and the exit code for a few thousand command lines. The new one
must print the same list. Mask process ids and socket paths first, or everything differs.

## A store that gains a second tenant gets a folder per tenant, not a filter: every uniqueness check and listing would need the filter

**Applies:** general · **Recorded cases:** 1

A store written for one tenant (one game, one account, one project) often records the tenant in
each entry "for later", while its reads and checks still cover every entry. When the second tenant
arrives, a filter on that recorded field looks cheaper than moving data. It is not:
- each read must remember the filter: the catalog, every listing, every report;
- worse, so must each uniqueness check. A check written as "this id is already in the store"
  starts refusing a valid entry of tenant B whose id equals one of tenant A's.

A missed filter fails quietly: two tenants' entries mix. Give each tenant its own folder
(`store/<tenant>/...`), so a read sees one tenant without anyone remembering anything. Keep it
beside, not inside, a folder whose children are user-named (`data/<tenant>/<profile>/`), or a
user-chosen name collides with it. Pay for the one-time move with a test, including a move that
stops halfway.

## A lazy global's initializer does no user-visible work: whichever thread touches it first decides when that work happens

**Applies:** general · **Recorded cases:** 1

A `OnceLock` / `LazyLock` / `Once` runs its initializer for the first caller,
on that caller's thread, at that caller's moment. A notice, a log line, a
prompt or a counter bumped inside it fires wherever the global is first
touched, which a later feature can move without touching the global: a
background worker added for something else becomes the first caller, and
the one-time message is spent before the use that should say it. Keep the
initializer quiet; give the side effect to the callers that ask for it, each
with its own one-time guard.

```rust
use std::sync::{Mutex, Once, OnceLock};

pub struct Db {
    pub found: bool,
}

static DB: OnceLock<Db> = OnceLock::new();
static NOTICE: Mutex<Option<String>> = Mutex::new(None);

fn load() -> Db {
    // BAD would be: setting NOTICE here, for whoever comes first.
    Db { found: false }
}

/// For work nobody asked for (a background pass): never speaks.
pub fn db_quiet() -> &'static Db {
    DB.get_or_init(load)
}

/// For a use the user asked for: a missing database is said once.
pub fn db() -> &'static Db {
    let d = db_quiet();
    if !d.found {
        static SAID: Once = Once::new();
        SAID.call_once(|| {
            *NOTICE.lock().unwrap_or_else(|p| p.into_inner()) = Some("no database".to_owned());
        });
    }
    d
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_quiet_first_touch_leaves_the_notice_for_the_asking_use() {
        std::thread::spawn(|| {
            db_quiet();
        })
        .join()
        .unwrap();
        assert!(NOTICE.lock().unwrap().is_none());
        db();
        assert_eq!(NOTICE.lock().unwrap().as_deref(), Some("no database"));
    }
}
```

## Insert a new item above the old item's doc comment and attributes, never just above its `fn`: they bind to whatever item comes next

**Applies:** rust · **Caught by:** clippy `-D warnings` (dead code, too many arguments); a compile error only when the moved attribute cannot apply · **Recorded cases:** 1

Outer doc comments and attributes belong to the next item in the file. An
edit that anchors on `fn old(` and puts a new function in front of it slips
the new function between the old one's `///` lines and `#[...]` attributes
and its `fn` line: the new function inherits them. A `#[cfg(test)]` then
compiles the new helper only in tests and leaves the old function in every
build (or the other way round), an `#[allow(...)]` silences the wrong
function and stops covering the old one, and the old function's doc comment
describes the new one. Nothing fails until a lint or a dead-code warning
notices, if one does. Anchor an insertion on the line before the old item's
first `///` or `#[`, or on the end of the item before it.

```rust
// GOOD: the new helper goes above the old item's doc comment and attributes.

/// A new helper, documented on its own.
pub fn helper() -> u32 {
    1
}

/// The old function keeps its doc comment and its attribute.
#[allow(clippy::too_many_arguments)]
pub fn old(a: u32, b: u32, c: u32, d: u32, e: u32, f: u32, g: u32, h: u32) -> u32 {
    a + b + c + d + e + f + g + h + helper()
}

#[cfg(test)]
mod tests {
    #[test]
    fn the_old_function_keeps_its_attribute() {
        assert_eq!(super::old(1, 1, 1, 1, 1, 1, 1, 1), 9);
    }
}
```

## A field taken out of a struct for a borrow is gone for every helper called meanwhile: pass the helper what it needs

**Applies:** rust · **Caught by:** nothing; a test that opens the screen the way each caller does · **Recorded cases:** 1

To hand a function `&App` and `&mut Screen` at once, a draw loop takes the screen state out
of the struct (`let mut shown = app.screen.take();`), calls the function, and puts the
state back. While it is out, `app.screen` is `None`. A helper the function calls that
reads `app.screen` sees "no screen" and does whatever its fallback does: it falls back to
the selected row, a default, an empty list. The borrow checker is satisfied and nothing
warns. The bug shows only when the fallback differs from what the screen holds. Give the
function what it needs from the taken value (`&shown.key`). A helper that reads the
field is then for the key handlers only, which run with the field in place.

```rust
// GOOD: the drawing gets the key of the state it holds; the fallback stays for keys.

pub struct Shown {
    pub key: String,
}

pub struct App {
    pub rows: Vec<String>,
    pub cursor: usize,
    pub shown: Option<Shown>,
}

impl App {
    /// For key handlers: the screen's row, else the cursor's.
    pub fn focus(&self) -> Option<&str> {
        match &self.shown {
            Some(shown) => self.row(&shown.key),
            None => self.rows.get(self.cursor).map(String::as_str),
        }
    }

    pub fn row(&self, key: &str) -> Option<&str> {
        self.rows.iter().find(|r| *r == key).map(String::as_str)
    }
}

/// Draws with the state taken out: it never calls `focus`.
pub fn draw_screen(app: &App, shown: &mut Shown) -> String {
    app.row(&shown.key).unwrap_or("gone").to_string()
}

pub fn draw(app: &mut App) -> String {
    let Some(mut shown) = app.shown.take() else {
        return String::new();
    };
    let text = draw_screen(app, &mut shown);
    app.shown = Some(shown);
    text
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_screen_draws_its_own_row_with_the_cursor_elsewhere() {
        let mut app = App {
            rows: vec!["a".to_string(), "b".to_string()],
            cursor: 0,
            shown: Some(Shown { key: "b".to_string() }),
        };
        assert_eq!(draw(&mut app), "b");
        assert_eq!(app.focus(), Some("b"));
    }
}
```

## A memo's key names every input its value is computed from: a setting read inside is in the key or fixed before first use

**Applies:** general · **Recorded cases:** 1

A memoized value is recomputed when its key changes. Whatever the computation reads that
is not in the key is assumed constant, silently. Add a setting to the computation (a unit, a
mode, a locale) and the memo keeps answering with the value of the old setting until some
unrelated input moves the key. Either the setting goes into the key (a stamp bumped by its
setter is enough), or it is made constant in fact: set once at startup, before anything can
ask, with no setter reachable later. Say which in a comment at the memo, and test the memo
across a change of every input it has.

## A property of an enum's variants is one method with a full `match`, not a `matches!` list where it is asked: a new variant then stops the build

**Applies:** rust · **Caught by:** `clippy::wildcard_enum_match_arm` for a `_` arm; nothing sees a `matches!` list · **Recorded cases:** 1

`matches!(command, A | B)` answers "no" for every variant that nobody listed, the ones added next year included. The compiler
checks a `match` without a `_` arm, so ask the question there, once, next to the enum:

```rust
// BAD: two places route by list; a new Load variant goes to the wrong player and nothing complains
if matches!(command, Command::Load { .. } | Command::LoadClips { .. }) { return self.window(command); }
```

```rust
pub enum Command {
    Load(String),
    LoadClips(String),
    Pause,
}

impl Command {
    /// The window answers this one itself; every other goes to the player with the keys.
    #[must_use]
    pub const fn is_for_window(&self) -> bool {
        match self {
            Self::Load(_) | Self::LoadClips(_) => true,
            Self::Pause => false,
        }
    }
}
```

A short `matches!` stays right for a question about one variant.
