# Rust: strings and input

## Never byte-slice external strings

**Applies:** rust · **Caught by:** `clippy::string_slice` · **Recorded cases:** 7

`&s[..n]` indexes **bytes** and panics when `n` lands inside a multi-byte
UTF-8 codepoint. Any slice of an externally supplied string is a
remotely-triggerable panic. Keep the limit's unit: for a byte budget cut at
`floor_char_boundary`; for a char budget use `chars().take(n)`. Swapping one
for the other silently changes the limit (see the next lesson). Both can still
split a grapheme cluster (emoji ZWJ sequences, combining accents); use the
`unicode-segmentation` crate when the result is shown to humans.

```rust
// BAD: panics if max_len is mid-codepoint
let name = if username.len() > max_len {
    username[..max_len].to_string()
} else { username.to_string() };
```

```rust
// GOOD: byte budget kept, never splits a codepoint
/// At most `max_bytes` bytes, never splitting a codepoint.
fn truncate_bytes(s: &str, max_bytes: usize) -> &str {
    // floor_char_boundary always returns a char boundary, so split_at cannot panic.
    s.split_at(s.floor_char_boundary(max_bytes)).0
}

// GOOD: when the limit really is in chars
/// At most `max_chars` codepoints (may still split a grapheme cluster).
fn truncate_chars(s: &str, max_chars: usize) -> String {
    s.chars().take(max_chars).collect()
}
```

## `byte as char` decodes Latin-1: collect bytes, decode once

**Applies:** rust · **Caught by:** none (`clippy::string_slice` flags the slice beside it, not the push) · **Recorded cases:** 2

`b as char` maps each byte to the code point of the same number, which is
Latin-1 decoding. A loop that copies a UTF-8 `&str` byte by byte with
`out.push(bytes[i] as char)` turns every non-ASCII character into two to four
wrong ones, without an error. Unescapers are where this hides (mountinfo's
`\040`, `%xx`, C-style `\ooo`): the escape path is tested, the copy path is
assumed. Collect into a `Vec<u8>`, push escaped bytes there, decode once with
`String::from_utf8` (or `from_utf8_lossy` where invalid input is possible).
When `string_slice` fires inside such a loop, read the whole loop, not only
the slice.

```rust
// BAD
// out.push(bytes[i] as char); // Latin-1: "Č" (0xC4 0x8C) becomes "Ä" + U+008C
```

```rust
/// mountinfo escapes (`\040` for a space) to bytes; everything else copied as
/// bytes; decoded once at the end, so UTF-8 survives.
pub fn unescape_octal(s: &str) -> String {
    let bytes = s.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        let escaped = if bytes[i] == b'\\' {
            bytes
                .get(i + 1..i + 4)
                .and_then(|d| std::str::from_utf8(d).ok())
                .and_then(|d| u8::from_str_radix(d, 8).ok())
        } else {
            None
        };
        match escaped {
            Some(code) => {
                out.push(code);
                i += 4;
            }
            None => {
                out.push(bytes[i]);
                i += 1;
            }
        }
    }
    String::from_utf8_lossy(&out).into_owned()
}

#[test]
fn keeps_utf8_beside_an_escape() {
    assert_eq!(unescape_octal("/m/Caf\u{e9}\\040\u{10c}"), "/m/Caf\u{e9} \u{10c}");
}
```

## Length limits: bytes or chars? Decide and say so

**Applies:** general · **Recorded cases:** 1

Every limit check must state its unit and use it consistently across all
paths. A byte-length reject on one path plus a char-truncate on another
produces values one path considers impossible (see the panic above). When
emulating another system, match *its* behavior: if the peer truncates
over-length input, rejecting with an error breaks real clients that never
expect one.

## Never `unwrap_or(default)` on wire input

**Applies:** general · **Recorded cases:** 2

On protocol input, absence is information. Filling a missing field with a
default *fabricates a statement the peer never made*, and downstream code
can't tell the difference. Parse to `Option` and let each consumer decide.
The same holds for a required field a user left off a command line: a
default taken from list order is a guess written down as a fact.

```rust
// BAD: fabricates paused=true from a message that said nothing
let ps = state.get("playstate").unwrap_or(state); // fallback also wrong!
let paused = ps.get("paused").and_then(|v| v.as_bool()).unwrap_or(true);
```

```rust
// GOOD: absence stays absent; pause handling runs only on Some(paused)
use serde_json::Value;

fn reported_paused(state: &Value) -> Option<bool> {
    state.get("playstate")?.get("paused")?.as_bool()
}
```

```rust
// BAD: an omitted flag becomes whatever is first in the vocabulary
let location = f.loc.clone().unwrap_or_else(|| first(&tax.locations));
```

```rust
// GOOD: absence is an error that says what to pass
struct Fields { loc: Option<String> }
struct Taxonomy { locations: Vec<String> }

fn location(f: &Fields, tax: &Taxonomy) -> Result<String, String> {
    f.loc.clone().ok_or_else(|| {
        format!("no location given - pass --loc, a path under one of: {}", tax.locations.join(", "))
    })
}

fn main() {
    let tax = Taxonomy { locations: vec!["workshop".into()] };
    assert!(location(&Fields { loc: None }, &tax).is_err());
    assert_eq!(location(&Fields { loc: Some("workshop".into()) }, &tax).unwrap(), "workshop");
}
```

## Sanitize before `Path::join` with client strings

**Applies:** general · **Recorded cases:** 2

`dir.join(name)` happily escapes `dir` when `name` contains `..`, `/`, or is
absolute. Any client-influenced string used as a path component is arbitrary
file read/write/delete until proven otherwise. Sanitize at the sink with an
**allowlist** of bytes: a blocklist (`/`, `\`, `..`) misses what you didn't
think of (Windows drive prefixes and reserved names, NUL, case-insensitive
collisions). Bytes alone let two of these through, `con` and `Room` beside
`room`: refuse them too. If every name must get a file, hex-encode it instead of
filtering; that is collision-free and has no filesystem semantics.

```rust
// GOOD: allowlist; one safe component or nothing
/// A single safe file stem, or None (that room gets no state file). Upper case is refused, not
/// lowered: `Room` and `room` must never share a file, and on a disk that ignores case they do.
fn safe_state_stem(room: &str) -> Option<&str> {
    // Windows opens a device for these, `nul.txt` included, and drops a dot at the end.
    let device = room.split('.').next().unwrap_or(room);
    let port = device.strip_prefix("com").or_else(|| device.strip_prefix("lpt"));
    let reserved = matches!(device, "con" | "prn" | "aux" | "nul")
        || port.is_some_and(|n| n.len() == 1 && n.bytes().all(|b| b.is_ascii_digit()));
    let ok = !room.is_empty()
        && room.len() <= 128
        && !room.starts_with('.')
        && !room.ends_with('.')
        && !reserved
        && room
            .bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || matches!(b, b'-' | b'_' | b'.'));
    ok.then_some(room)
}

#[test]
fn a_stem_is_one_file_on_every_system() {
    for name in ["", "../x", "a/b", ".x", "x.", "CON", "con", "nul.txt", "com1", "Room"] {
        assert_eq!(safe_state_stem(name), None, "{name}");
    }
    for name in ["room", "movie-night_2", "console", "com10", "v1.2"] {
        assert_eq!(safe_state_stem(name), Some(name));
    }
}
```

## A process name is the kernel's first 15 bytes, any bytes: read `/proc` text lossily, cut a user's name the same way

**Applies:** general · **Caught by:** a workload that names itself past 15 bytes with a multi-byte character across the cut · **Recorded cases:** 3

Linux keeps a process's `comm` in 16 bytes with the NUL: `exec` copies the first 15 bytes of the
file name, `prctl(PR_SET_NAME)` any 15 bytes, and neither cares about UTF-8, so a non-ASCII name is
cut inside a character. `/proc/PID/stat`, `/proc/PID/comm` and `/proc/PID/status` carry those bytes
as they are. Read kernel text with `fs::read` and decode it with `String::from_utf8_lossy`:
`read_to_string` fails the whole file on one bad byte, and in a scan over every pid that one process
ends the scan. A name the user gives (`--comm`, a config) is compared after the same cut and the same
decoding, and the tool says when it cut one, or a long name never matches anything.

```rust
use std::fs;
use std::io;
use std::path::Path;

/// `/proc` text as the kernel wrote it; a bad byte becomes U+FFFD instead of failing the file.
pub fn read_proc_text(path: &Path) -> io::Result<String> {
    Ok(String::from_utf8_lossy(&fs::read(path)?).into_owned())
}

/// A user's name cut the way the kernel cuts `comm` and decoded like [`read_proc_text`], so the
/// two compare equal.
pub fn kernel_comm(name: &str) -> String {
    let b = name.as_bytes();
    String::from_utf8_lossy(&b[..b.len().min(15)]).into_owned()
}

#[test]
fn a_long_name_matches_its_cut() {
    assert_eq!(kernel_comm("a-very-long-process-name"), "a-very-long-pro");
    // 14 ASCII bytes and a two-byte character: the cut lands inside it
    assert_eq!(kernel_comm("abcdefghijklmn\u{e9}x"), "abcdefghijklmn\u{fffd}");
}
```

## A name taken from a path must come from the input: the tool's own temp folder is never a name

**Applies:** general · **Recorded cases:** 2

When a missing field falls back to "the name of the folder it came from", check which folder
that is in every layout. Where the input has no folder of its own, the path's last component
is the tool's staging or temp folder (`unpacked`, `tmpXXXX`). The fallback then invents a name
that passes every format check and refers to nothing the author wrote. Refuse that case, or
compare the folder with the staging root before using its name. The mirror case: a name
that leaves the process (a wire field, a state file, a checksum key) is the input's
basename, decided at the one place the path is read; the path as typed stays local. Two
peers naming the same file must produce the same string, and a user's directory layout is
not part of the file's identity.

## A format with repeated keys does not fit a JSON map: group them or lose all but the last

**Applies:** general · **Recorded cases:** 1

Paradox save text, INI dialects, HTTP headers and query strings may repeat a
key inside one object. Deserializing into `HashMap` or `serde_json::Value`
keeps one value per key, silently: no error, no warning, the output looks
complete. Parse such formats with a mode that groups repeated keys into an
array, and cross-check one known repeated field against the raw text before
anything downstream trusts the result.

```rust
// BAD: a map keeps one value per key; `chain=a chain=b` comes back as "b"
let gs: HashMap<String, Value> = jomini::text::de::from_windows1252_slice(&raw)?;
```

```rust
// GOOD: repeated keys become one array; scalars stay strings as before
use jomini::TextTape;
use jomini::json::{DuplicateKeyMode, JsonOptions, TypeNarrowing};
use serde_json::Value;

fn parse_grouped(raw: &[u8]) -> Result<Value, Box<dyn std::error::Error>> {
    let tape = TextTape::from_slice(raw)?;
    let opts = JsonOptions::new()
        .with_duplicate_keys(DuplicateKeyMode::Group)
        .with_type_narrowing(TypeNarrowing::None);
    let json = tape.windows1252_reader().json().with_options(opts).to_string();
    Ok(serde_json::from_str(&json)?)
}

#[test]
fn repeated_keys_survive() -> Result<(), Box<dyn std::error::Error>> {
    let v = parse_grouped(b"events={ chain=a chain=b chain=c }")?;
    assert_eq!(v["events"]["chain"], serde_json::json!(["a", "b", "c"]));
    Ok(())
}
```

## A file name in a command line is an option until `--`: end the options, or prefix `./`

**Applies:** general · **Caught by:** an audit; a test that compresses a file named `--totals` · **Recorded cases:** 1

A name that starts with `-` (`-rf`, `--totals`, `--checkpoint-action=exec=...`) reaches the
program you run as an option, not as a file, wherever you put it in an argument list:
`Command::new("tar").arg("-czf").arg(out).arg(name)`, a `sh -c 'basename "$1"' sh <name>`, a
menu macro expanded into a shell line. File names come from whoever made the files. End the
options with `--` before the first name when the program supports it, and where you cannot
(a user's own command template, a program without `--`), expand a relative name that starts
with `-` as `./<name>`. Both end the options and nothing else: in a line a shell reads, the
name is quoted as well, or `a;id` runs `id`.

```rust
use std::path::{Path, PathBuf};
use std::process::Command;

/// tar of `names` into `out`; `--` ends the options, so no name is read as one.
fn tar_command(out: &Path, names: &[PathBuf]) -> Command {
    let mut tar = Command::new("tar");
    tar.arg("-czf").arg(out).arg("--").args(names);
    tar
}

/// A name as one word of a shell template that has no `--`: a leading `-` becomes `./-`, and the
/// quotes keep `;`, `$` and spaces inside the name. They are those of `single_quoted` in the
/// lesson on quoting a name for a shell. The template puts none of its own around the word.
fn shell_word(name: &str) -> String {
    let mut word = String::from(if name.starts_with('-') { "'./" } else { "'" });
    for c in name.chars() {
        match c {
            '\'' => word.push_str(r"'\''"),
            '\\' => word.push_str(r"'\\'"),
            c => word.push(c),
        }
    }
    word + "'"
}

#[test]
fn a_name_is_one_word_and_no_option() {
    for (name, word) in [("-rf", "./-rf"), ("a;id", "a;id"), ("it's $HOME", "it's $HOME")] {
        let line = format!("printf '%s|' {}", shell_word(name));
        let out = Command::new("sh").args(["-c", &line]).output().unwrap();
        assert_eq!(String::from_utf8_lossy(&out.stdout), format!("{word}|"));
    }
}
```

## A pattern or file from a stranger's folder sets your cost: match in linear time, read only small regular files

**Applies:** general · **Caught by:** an audit; tests with a pathological glob and a FIFO under the config's name · **Recorded cases:** 2

A config file that comes with a folder (`.editorconfig`, a project's ignore file) is input
from whoever made the folder. A backtracking glob matcher tries every way a `*` can split the
name, so a crafted pattern with many `*` runs for minutes on one name; and opening the file
by name blocks forever when that name is a FIFO, or reads without end from a link to
`/dev/zero`. Match by walking the set of pattern positions (time grows with name length
times pattern length), cap the pattern length and the brace alternatives, and open the file
`O_NONBLOCK`, then read it only when it is a regular file under a size cap.

```rust
use std::fs::OpenOptions;
use std::io::Read;
use std::os::unix::fs::OpenOptionsExt;
use std::path::Path;

/// `*` and `?` glob by walking the set of live pattern positions: time is name
/// length times pattern length, whatever the number of `*`.
fn glob_match(pattern: &[char], name: &[char]) -> bool {
    // A position followed by `*` also stands at the position after it.
    let close = |live: &mut [bool]| {
        for (i, &p) in pattern.iter().enumerate() {
            if live[i] && p == '*' {
                live[i + 1] = true;
            }
        }
    };
    let mut live = vec![false; pattern.len() + 1];
    live[0] = true;
    close(&mut live);
    for &c in name {
        let mut next = vec![false; pattern.len() + 1];
        for (i, &p) in pattern.iter().enumerate() {
            if live[i] {
                match p {
                    '*' => next[i] = true,
                    '?' => next[i + 1] = true,
                    _ if p == c => next[i + 1] = true,
                    _ => {}
                }
            }
        }
        close(&mut next);
        live = next;
    }
    live[pattern.len()]
}

/// A config file from a folder the user only browses: never blocks on a FIFO,
/// never reads past `cap`, and only a regular file counts.
fn read_small_file(path: &Path, cap: u64) -> Option<String> {
    let file = OpenOptions::new().read(true).custom_flags(libc::O_NONBLOCK).open(path).ok()?;
    let meta = file.metadata().ok()?;
    if !meta.is_file() || meta.len() > cap {
        return None;
    }
    let mut text = String::new();
    file.take(cap).read_to_string(&mut text).ok()?;
    Some(text)
}

#[cfg(test)]
mod tests {
    use super::glob_match;

    fn m(p: &str, n: &str) -> bool {
        glob_match(&p.chars().collect::<Vec<_>>(), &n.chars().collect::<Vec<_>>())
    }

    #[test]
    fn matches_and_stays_fast_on_a_crafted_pattern() {
        assert!(m("*.rs", "main.rs"));
        assert!(m("a?c*", "abcdef"));
        assert!(!m("*.rs", "main.py"));
        let started = std::time::Instant::now();
        assert!(!m(&"a*".repeat(30), &"a".repeat(29)));
        assert!(started.elapsed() < std::time::Duration::from_millis(100));
    }
}
```

## A scan that restarts a parser at every signature shares one work budget across the restarts

**Applies:** general · **Caught by:** an audit; a test with a crafted file that must end within a fixed time · **Recorded cases:** 2

A fallback that searches a file for a format's magic bytes and parses from each hit does the
parse's work once per hit. When the parse follows lengths the file names (a JPEG's marker
segments, a TIFF's offsets, a chunk list), a crafted file can make every hit's walk run to the
file's end: n hits times n bytes. A bound inside one parse does not help, since each parse is
linear; the sum over the restarts is what grows. Give the whole scan one budget (a few times
the file's size is plenty for real data), charge each parse what it read even when it found
nothing, stop the scan at zero, and parse each hit once, reusing its result to step past it.
The charge is arithmetic between the start and the stop, and a start offset the file names
(not one the scan found) can lie past the file's end, below the stop: refuse it before the
charge, or the clamp or subtraction panics where the scan was meant to fail quietly.

```rust
/// A chain of length-prefixed segments from `off`: each is `0xAA`, then a
/// big-endian u16 length of the bytes after it; `0xFF` ends the chain. Its end, or
/// `None` for a broken chain. `budget` loses the bytes the walk passed over, found
/// or not, and the walk stops where the budget does.
fn walk(b: &[u8], off: usize, budget: &mut usize) -> Option<usize> {
    // an offset the file names may lie past its end, below `stop`: the charge needs off <= stop
    if off >= b.len() {
        return None;
    }
    let stop = off.saturating_add(*budget).min(b.len());
    let mut i = off;
    let found = loop {
        match b[..stop].get(i) {
            Some(0xFF) => break Some(i + 1),
            Some(0xAA) => match b[..stop].get(i + 1..i + 3) {
                Some(len) => i += 3 + usize::from(u16::from_be_bytes([len[0], len[1]])),
                None => break None,
            },
            _ => break None,
        }
    };
    *budget -= i.min(stop) - off;
    found
}

/// Every chain that starts at a `0xAA`, one budget for the whole scan.
fn scan(b: &[u8]) -> Vec<(usize, usize)> {
    let mut budget = b.len().saturating_mul(4).saturating_add(1 << 20);
    let mut found = Vec::new();
    let mut i = 0;
    while budget > 0 {
        let Some(p) = b.get(i..).and_then(|s| s.iter().position(|&x| x == 0xAA)) else {
            break;
        };
        let off = i + p;
        // each hit walked once; its end steps past what it covered
        i = match walk(b, off, &mut budget) {
            Some(end) => {
                found.push((off, end));
                end
            }
            None => off + 1,
        };
    }
    found
}

#[cfg(test)]
mod tests {
    use super::{scan, walk};

    #[test]
    fn finds_a_chain_and_ends_fast_on_hops_to_the_end() {
        assert_eq!(scan(&[0, 0xAA, 0, 1, 7, 0xFF, 0]), vec![(1, 6)]);
        // every 0xAA's chain hops 65535 + 3 bytes, onto another 0xAA, to the end
        let unit = [0xAA, 0xFF, 0xFF];
        let b: Vec<u8> = unit.iter().copied().cycle().take(8 << 20).collect();
        let started = std::time::Instant::now();
        assert!(scan(&b).is_empty());
        assert!(started.elapsed() < std::time::Duration::from_secs(2));
    }

    #[test]
    fn an_offset_the_file_names_past_its_end_is_no_chain() {
        let mut budget = 10;
        for off in [3, 4, usize::MAX] {
            assert_eq!(walk(&[0xAA, 0, 0], off, &mut budget), None);
        }
        assert_eq!(budget, 10, "nothing walked, nothing charged");
    }
}
```

## `PathBuf::pop` does nothing at the root: undo a `push` by the length or a saved copy, never by `pop`

**Applies:** rust · **Caught by:** none (a test with a relative path beside an absolute one) · **Recorded cases:** 1

`push` then `pop` is not a round trip. `pop` removes the last component only when the path
has a parent: on `/` it returns `false` and leaves `/`. And `push` of an absolute name
replaces the whole path. So a walk that keeps one `PathBuf`, pushes a child's name, goes
down and pops on the way back is wrong whenever a name it pushes is `/` (a tree whose first
level holds the root and relative names side by side, a prefix on Windows): after the
subtree under `/` the path is still `/`, and every later sibling is reported under the
root. Read `pop`'s result, or undo by what was there before: keep a copy, or the byte
length and cut back to it.

```rust
use std::path::PathBuf;

/// Every path of a two-level tree, the names of each level in order.
pub fn paths(tree: &[(&str, &[&str])]) -> Vec<PathBuf> {
    let mut found = Vec::new();
    let mut path = PathBuf::new();
    for (top, kids) in tree {
        let above = path.clone();
        path.push(top);
        found.push(path.clone());
        for kid in *kids {
            found.push(path.join(kid));
        }
        // Not `path.pop()`: at `/` it returns false and changes nothing.
        path = above;
    }
    found
}

#[cfg(test)]
mod pop_tests {
    use super::paths;
    use std::path::PathBuf;

    #[test]
    fn a_relative_name_after_the_root_stays_relative() {
        let got = paths(&[("/", &["h"]), ("rel", &["r"])]);
        assert_eq!(got, ["/", "/h", "rel", "rel/r"].map(PathBuf::from));
        let mut root = PathBuf::from("/");
        assert!(!root.pop());
        assert_eq!(root, PathBuf::from("/"));
    }
}
```

## A shell completer gets the word as typed: take the quoting off before matching, and test it in a real shell

**Applies:** rust · **Recorded cases:** 1

A dynamic completer (`clap_complete`'s `unstable-dynamic`, a `complete -F` function) is handed
the word on the command line as the user typed it, quoting included: `card\ sam` or `'card sam`.
A prefix match against plain values then finds nothing once the word holds a quoted space. Take
the shell's quoting off first, which in clap means `ArgValueCompleter` (it hands you the word and
keeps your answer) instead of `ArgValueCandidates` (it keeps the values that `starts_with` the
raw word). Inserting is the shell's job: zsh and fish quote a match themselves, while bash's
readline inserts `COMPREPLY` raw unless the function sets `compopt -o filenames`. Unit tests of
the candidate list never see any of this; type into the real shells through a pty.

```rust
/// The word as the shell will pass it once the line runs.
pub fn unquote(typed: &str) -> String {
    let mut out = String::with_capacity(typed.len());
    let mut quote: Option<char> = None;
    let mut chars = typed.chars().peekable();
    while let Some(c) = chars.next() {
        match (quote, c) {
            (None, '\\') => out.extend(chars.next()),
            (None, '\'' | '"') => quote = Some(c),
            (Some('\''), '\'') | (Some('"'), '"') => quote = None,
            (Some('"'), '\\') => match chars.peek() {
                Some(&n) if matches!(n, '"' | '\\' | '$' | '`') => {
                    out.push(n);
                    chars.next();
                }
                _ => out.push(c),
            },
            _ => out.push(c),
        }
    }
    out
}

#[cfg(test)]
mod unquote_tests {
    use super::unquote;

    #[test]
    fn a_quoted_space_matches_the_plain_value() {
        assert_eq!(unquote(r"card\ sam"), "card sam");
        assert_eq!(unquote("'card sam"), "card sam");
        assert_eq!(unquote(r#""a \"b\" \x"#), r#"a "b" \x"#);
        assert!("card samsung".starts_with(&unquote(r"card\ sam")));
    }
}
```

## Quoting a name for a shell is tested in every shell that may read it: fish reads a backslash inside single quotes

**Applies:** rust · **Caught by:** a test that sends every ASCII sign through the real sh, bash, zsh and fish · **Recorded cases:** 1

`'` + name + `'` with each inner `'` written as `'\''` is right for POSIX shells only. Between single quotes fish
still reads `\\` and `\'`, so a name that ends a chunk with a backslash keeps the quote open there and what
follows runs as typed. A program that builds a line for `$SHELL` does not know which shell reads it: write the
backslash outside the quotes too, which all four read alike. The same goes for escaping with backslashes (a
completed word): the list of special signs is the union of the shells' lists, not the ones that come to mind;
the backtick is the one that hurts, and zsh adds a leading `=` and, with `extended_glob`, `^` and `#`. An argument passed to
a program needs none of this: `Command::arg` has no shell in it.

```rust
/// `s` in quotes, one word with these bytes in sh, bash, zsh and fish.
pub fn single_quoted(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('\'');
    for c in s.chars() {
        match c {
            '\'' => out.push_str("'\\''"),
            '\\' => out.push_str("'\\\\'"),
            c => out.push(c),
        }
    }
    out.push('\'');
    out
}

#[cfg(test)]
mod single_quoted_tests {
    use super::single_quoted;
    use std::process::Command;

    #[test]
    fn a_name_is_one_word_in_every_shell_here() {
        for shell in ["sh", "bash", "zsh", "fish"] {
            for name in ["a'b", "a\\", "a\\'\"(echo ran)", "`echo ran`", "$(echo ran)", "=ls", "a\nb"] {
                let line = format!("printf %s {}", single_quoted(name));
                // No rc files: they could print something of their own.
                let quiet: &[&str] = match shell {
                    "zsh" => &["-f"],
                    "fish" => &["--no-config"],
                    _ => &[],
                };
                match Command::new(shell).args(quiet).arg("-c").arg(&line).output() {
                    Ok(out) => assert_eq!(String::from_utf8_lossy(&out.stdout), name, "{shell}"),
                    Err(e) => eprintln!("{shell} did NOT run: {e}"),
                }
            }
        }
    }
}
```

## An archive's layout is decided from what came out, never from its listing

**Applies:** general · **Caught by:** an outside review with a crafted tar · **Recorded cases:** 1

A tool that unpacks "here" asks the listing whether the archive has one top entry or many, and whether a name is
taken. The extractor does not write the names the listing shows: bsdtar takes a leading `/` and a `c:` off, so a
member stored as `/.bashrc` lists as a folder `/` and lands as `./.bashrc` over the file already there. Correcting the
listing for each such rule chases another program's code. Unpack into a new empty folder made in the target's own
filesystem, look at what is in it, then rename the one entry out when its name is free, or keep the folder under a free
name. A failed run leaves one folder to remove, and nothing is written over as long as two things hold. The extractor
stays in its folder: it refuses `..`, takes a leading `/` off, and does not write through a link the archive made.
bsdtar 3.8.11 and GNU tar 1.35 passed all three, and wrote outside with `-P`; so did Python's `tarfile` with
`filter="fully_trusted"`. And the last rename itself fails on a taken name (`renameat2` with `RENAME_NOREPLACE`): between
a look and a plain rename another program can take it.

## `base.join(name)` with an absolute `name` is `name`: a copy's target becomes its source

**Applies:** rust · **Caught by:** a unit test that copies an entry a list names by its full path · **Recorded cases:** 1

`Path::join` replaces the base when its argument starts at the root. That is right for a path a user typed and wrong
for a name. A file manager's entry has a name, until one list (search results, a clipboard of files from several
folders) holds entries whose name is the full path. Then `target.join(&entry.name)` is the source itself, the "copy"
finds it exists, and at best nothing happens.

For the target use `file_name()` and treat `None` as an error. Where a value may be a name or a path by design, give
the two a type each or one method that says which (`entry.real(dir)`, `entry.target_name()`), so no call site joins by
itself.

## `$1_$2` in a regex replacement asks for a group called `1_`, and an unknown group is empty text

**Applies:** rust · **Caught by:** reading the crate's replacement rules before a rename dialog used them · **Recorded cases:** 1

The `regex` crate takes the longest name of letters, digits and `_` after a `$`, so `$1_$2` is the group `1_` followed
by group 2. A group the pattern does not have stands for the empty string, no error. In an editor's replace that is a
visible slip; in a tool that renames files by it, `IMG_2041.jpg` and its neighbours all become `.jpg`. Before the
first replacement, walk the string once: `$$` is a dollar, `${name}` and `$name` are looked up in
`Regex::capture_names()` (or its count for a number), and one that is not there is an error which shows the braces:
`${1}_`. A typed text without groups goes through `NoExpand`.

## Many words in much text: one pattern over the whole buffer finds the lines, the exact question is asked of those alone

**Applies:** general · **Recorded cases:** 1

A search for a list of words with rules of its own (stands alone, not inside a longer allowed name) is written first as a
loop: each line, each word, each rule. Its cost is lines times words, and nearly every line holds nothing. Join the words
into one `regex::bytes::Regex`, a pattern that may find too much and never too little, and run it over the whole buffer.
Only the line around a find gets the exact rules; then the search goes on behind that line. The line number is counted from
the last find, not from the start. Two checks that read the same data share one read: a second pass over git's objects costs
as much as the first.

```rust
/// Every line that `exact` confirms, with its number. `candidate` finds at least all of them; with the `regex` crate it is
/// `|data, from| all_words.find_at(data, from).map(|found| found.start())`.
pub fn scan(
    data: &[u8],
    candidate: impl Fn(&[u8], usize) -> Option<usize>,
    exact: impl Fn(&[u8]) -> bool,
    mut take: impl FnMut(usize),
) {
    let (mut from, mut counted, mut number) = (0, 0, 1);
    while let Some(found) = candidate(data, from) {
        let (before, after) = data.split_at(found);
        let start = before.iter().rposition(|b| *b == b'\n').map_or(0, |at| at + 1);
        let end = after.iter().position(|b| *b == b'\n').map_or(data.len(), |at| found + at);
        number += data.get(counted..start).unwrap_or_default().iter().filter(|b| **b == b'\n').count();
        counted = start;
        if exact(data.get(start..end).unwrap_or_default()) {
            take(number);
        }
        if end >= data.len() {
            break;
        }
        from = end + 1;
    }
}
```

The filter is the risk: a word the pattern misses is never asked about, and nothing says so. Keep the old program's output on
real data and compare line by line, then plant a fault in each part and see a test fail.

## A downloaded file's name comes from the service's record of that file, never from its URL's last segment

**Applies:** general · **Recorded cases:** 1

A download client that names a file after the last path segment of its download URL trusts a detail the service never
promised. A CDN can change its paths: one that served `/files/Mod-1-2.zip` can serve `/files/<uuid>` the next month,
and every file from then on lands with no name and no extension. Whatever reads the name later (an importer taking it
as the archive's or the mod's name) carries the UUID along. When the service describes the file in an API (a file list
with each file's name), take the name from there by the file's id and check it as untrusted input: not empty, not
hidden, no folder separator or control character, a length limit. The URL's segment is the fallback only when the
service names nothing, and it goes through the same check: it comes from the same stranger. Decode it first, then
check, since `..%2F..%2Fx` is a path only after the decoding. Test with a location that ends in a bare id, not only
with the shape recorded years ago.
