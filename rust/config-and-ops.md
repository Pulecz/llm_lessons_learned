# Rust: config and ops

## Serde-default config eats typos — log what you loaded

**Applies:** rust · **Recorded cases:** 2

`#[serde(default)]` everywhere means a misplaced or misspelled key parses
cleanly and silently disables the feature it was meant to configure: the
worst failure mode for an operator, because nothing errors. Use at least one
of these mitigations:

1. **Log the effective config at startup**: one info line per meaningful
   feature ("state file directory ready", "TLS loaded, 3 certs in chain",
   `sync policy corrective_seeks=false max_lag=30`). The operator can grep the
   journal instead of diffing TOML against docs.
2. `#[serde(deny_unknown_fields)]` turns typos into load errors. It costs
   forward-compat (an old binary rejects new keys): fine for server configs
   you deploy in lockstep, wrong for configs shared across versions. It does
   not work together with `#[serde(flatten)]`.
3. The `serde_ignored` crate wraps the deserializer and calls back with the
   path of every key it ignored. Log each one at warn: typos become visible
   and old binaries still load newer configs.
4. A key with a closed set of values is an enum, not a `String`:
   `#[serde(rename_all = "kebab-case")] enum Launcher { Umu, SteamRuntime }`
   turns `launcher = "stem-runtime"` into a load error that names the
   allowed values, where a `String` field takes the typo and some later
   `match` falls through to a default.
5. Name every unknown key with its line, with no new crate: parse the text
   with `toml::de::DeTable::parse` (toml 1.x keeps each key's byte span),
   walk it against the program's list of documented keys, and count the
   `\n` before each span; keep `deny_unknown_fields` under it as the
   backstop. Build that list so it cannot miss a field: an `Option` that is
   `None` does not serialize, so a list taken from the serialized defaults
   lacks it. Ask serde instead: deserialize a key no struct has and read the
   field names from its error (`unknown field `zz_probe`, expected one of
   ...`), which lists every field, unset ones included.

## Define zero semantics for every numeric config

**Applies:** general · **Recorded cases:** 2

For every numeric knob, decide what `0` (and negative, where the type allows)
means (unlimited? disabled? literal zero?), then either implement that
meaning or reject the value at load. A guard added to prevent a crash can
hide the real bug: the code stops panicking and starts misbehaving. When
zero is never valid, make the type say so: serde deserializes
`std::num::NonZeroU32` and rejects `0` at load with a clear error.

## A library's default limit is a decision you did not make — set your own, name the knob

**Applies:** general · **Recorded cases:** 6

A decoder, parser or client that you call with no limits still applies one:
its own default, chosen for nobody's workload. Pick the limit yourself, from
what the input can legitimately need and what the machine holds, pass it to
the library explicitly, and check it before the expensive work starts, so the
refusal can say the size, the need, the limit and the setting that moves it.
Libraries beside it on the same path (a faster backend for one format) may
have no limit at all; the same check covers them. One library can have two
front doors with two defaults: a codec's decoder built directly (`new`) may
start with no limit where the reader applies one, so set the limit on every
construction path, and when the result is kept in parts (an animation's
frames), hold their sum to it too. Check the size the allocating decoder itself
reads, where it allocates: a header check through another parser is a second
reading of crafted bytes, and the two can disagree. One limit is also spent
differently by different calls of the same library (`image`'s `decode()`
reserves the output before the decoder sees the rest; `into_decoder()` hands
over all of it): size the limit for the call the product makes, and test it
through that call, on the largest input it must pass.

```rust
// BAD: the library's Limits::default() decides, and its message names nothing
let img = image::ImageReader::new(std::io::Cursor::new(bytes))
    .with_guessed_format()?
    .decode()?;
```

```rust
/// Refuse before any decoder allocates; the message names the knob. The sizes come from the file,
/// so the product is taken in 128 bits: in 64, 2^31 x 2^31 x 4 is 0.
fn check_size(width: u32, height: u32, max_mb: u64) -> Result<(), String> {
    let need = u128::from(width) * u128::from(height) * 4;
    if need > u128::from(max_mb) * 1024 * 1024 {
        return Err(format!(
            "{width} x {height} needs {} MB decoded, over the {max_mb} MB limit \
             ([perf] decode_max_mb)",
            need.div_ceil(1024 * 1024)
        ));
    }
    Ok(())
}

#[test]
fn refuses_with_the_knob_and_decodes_under_it() {
    let err = check_size(1100, 1000, 4).unwrap_err();
    assert!(err.contains("needs 5 MB") && err.contains("decode_max_mb"), "{err}");
    assert!(check_size(1100, 1000, 8).is_ok());
    assert!(check_size(1 << 31, 1 << 31, 8).is_err());
    assert!(check_size(u32::MAX, u32::MAX, u64::MAX).is_ok());
}
```

## A TLS client's root store is a feature choice: ureq 3 on native-tls without one panics at the first request

**Applies:** rust · **Caught by:** none (a test against a plain-HTTP stand-in never reaches the TLS setup) · **Recorded cases:** 1

An HTTP client that takes its TLS stack and its root certificates from cargo features can build
cleanly with a set that fails only at the first `https://` request. ureq 3's `TlsConfig` defaults to
`RootCerts::WebPki`, a list compiled into the binary. Its `native-tls` feature brings that list in, so
the program trusts the list of its build day, not the system's store; `native-tls-no-default` leaves
it out, and the default then reaches `panic!("WebPki is disabled. You need to explicitly configure
root certs on Agent")` in `src/tls/native_tls.rs` (ureq 3.5.x). Take `native-tls-no-default` and set
the store in code, `TlsConfig::builder().root_certs(RootCerts::PlatformVerifier)`: on native-tls that
is OpenSSL's own roots, the ones the system keeps current. Read the crate's TLS setup for the
features you picked before the first request, and send one request through TLS in a smoke check: a
stand-in server on `127.0.0.1` speaks plain HTTP and never runs that code.

```toml
# GOOD: no bundled list; the root store is chosen in code (RootCerts::PlatformVerifier)
ureq = { version = "3.5", default-features = false, features = ["native-tls-no-default", "json", "gzip"] }
```

## Heuristics: configurable, windowed, journal-visible

**Applies:** general · **Recorded cases:** 1

Any server-side behavioral heuristic (stall detection, abuse throttling,
drift policing) follows three rules:

1. **Thresholds are config keys** with sane defaults, so the operator can
   tighten to "act on the first event" without a rebuild.
2. **Count in a sliding time window** (~minutes). Never per-session
   cumulative (false positives over a 2-hour session) and never
   consecutive-ticks-only (misses the client that misbehaves intermittently).
3. **Log every counted event at info with username + peer address**, and the
   intervention at warn: `journalctl` must answer "which user/IP is causing
   this" *before* the intervention threshold, not after.

## Trust-gate every input that moves shared state

**Applies:** general · **Recorded cases:** 1

Role/permission checks on the *command* path (seek, pause, delete) are not
enough: any input that indirectly moves shared state (telemetry, position
reports, presence data feeding an algorithm) is an unauthenticated command
with extra steps. Put the gate where the role lives, so promotions and
demotions take effect automatically, and gate on an allowlisted capability,
not `role == Viewer`: a denylist lets every role added later through by
default. Any client can hand-craft any message, so client-side omission is
UX, never security.

```rust
// GOOD: gate where the role lives; promotion auto-enables reports
#[derive(Clone, Copy)]
enum Role {
    Viewer,
    Member,
    Operator,
}

impl Role {
    /// Exhaustive on purpose: a new role fails to compile until someone decides.
    fn can_move_shared_state(self) -> bool {
        match self {
            Role::Viewer => false,
            Role::Member | Role::Operator => true,
        }
    }
}

struct Member {
    role: Role,
    reported_position: Option<f64>,
}

fn update_member_report(member: &mut Member, position: f64) {
    if !member.role.can_move_shared_state() {
        return;
    }
    member.reported_position = Some(position);
}
```

The same audit caught a related check: `if let Some(role) = get_role() {
deny-if-insufficient }` silently **allows** the `None` (non-member/kicked)
case. Non-membership must be an explicit deny arm, not a fall-through.

## target/ never shrinks — cap debuginfo, clean after a toolchain upgrade

**Applies:** rust · **Recorded cases:** 6

Cargo only ever adds to `target/`. Every profile, feature set and rustc
version gets its own artifacts, and cargo never deletes the stale ones. Full
debuginfo on every dependency makes each copy big. Cap it in the workspace
`Cargo.toml` the day the project starts. Run `cargo clean` after each
toolchain upgrade, and give `target/` a budget that a project check enforces
with `du -x -s -B1`, so the growth fails a run instead of waiting for a full
disk; the debuginfo cap shrinks each copy but does not stop the copies. A repo of
separate crates (spikes, examples, no workspace) gets one `target/` per crate:
cap every manifest, and delete a crate's `target/` once it stops being built.
A scratch copy of the tree (a mutation run, a build of an old tag) builds into
one shared dir under the repo's `target/`, never a target dir of its own beside
the copy, and never on a RAM-backed `/tmp`.

```toml
# Workspace Cargo.toml
[profile.dev]
debug = "line-tables-only"   # panics/backtraces keep file:line; a debugger loses locals

[profile.dev.package."*"]
opt-level = 2                # optional: fast deps for egui/wgpu-style workloads
debug = false                # dependencies: no debuginfo at all
```

`test` inherits `dev`. If you need a real debugger session, drop
`line-tables-only` for that session only; don't commit full debuginfo as
the default.

## A packaged binary names its build directory — remap paths yourself

**Applies:** rust · **Recorded cases:** 2

Rust writes source paths into the binary for panic locations, and C code a
`-sys` crate compiles keeps `__FILE__`. Built under `/home/<user>/...`, the
installed binary names the builder's home. makepkg rewrites those paths only
when its `debug` option is on, so with `!debug` in `/etc/makepkg.conf`
nothing does. Set the maps in the PKGBUILD's `build()`, aimed at makepkg's
own debug path so a `-debug` package still lines up, and scan the result:

```sh
export RUSTFLAGS="${RUSTFLAGS:-} --remap-path-prefix=$srcdir=/usr/src/debug/$pkgname"
export CFLAGS="${CFLAGS:-} -ffile-prefix-map=$srcdir=/usr/src/debug/$pkgname"
export CXXFLAGS="${CXXFLAGS:-} -ffile-prefix-map=$srcdir=/usr/src/debug/$pkgname"
# afterwards, from the build directory: must print 0 for the binary and for pkg/<name>-debug
strings pkg/<name>/usr/bin/<name> | grep -c -F "$PWD/src"
```

Generated sources are the second hole: code generators that embed assets by
absolute path (`include_bytes!("/abs/path/...")` in a build script's
`OUT_DIR` output, as Slint's compiler writes) put the path in the generated
`.rs`, not the binary, and makepkg copies that file into the `-debug`
package. No compiler flag reaches file contents. Do not rewrite the generated
file in `target/`: cargo's own output, edited, breaks the next build in the
same tree (`makepkg -f` twice, or `-e`) as soon as that crate recompiles, with
"couldn't read" errors for every rewritten path. Build in a clean chroot,
where `$srcdir` is `/build/...`, or accept the build directory in `-debug`'s
copy of that one file; only the builder sees it.

## A crate that links a system library is a package dependency: map ldd to packages after adding one

**Applies:** general · **Caught by:** none (namcap would, on a built package) · **Recorded cases:** 4

A new crate can pull in a `-sys` crate that links a C library: an HTTP client
with `native-tls` brings `openssl-sys`, an audio crate `alsa-sys`. `cargo
build` finds the library on the developer's machine and the tests pass, so
nothing in the Rust tooling says the package now needs it at run time. The
PKGBUILD's `depends` stays as it was. After adding a dependency, map what the
binary loads to the packages that own it, and compare with `depends`:

```sh
ldd target/release/<name> | awk '$3 ~ /^\// {print $3}' | xargs pacman -Qqo | sort -u
```

A library that arrives only through another one (zlib through libcrypto) is
that package's dependency, not the binary's; list what the binary links
itself. Write the reason for each entry as a comment beside `depends`, so the
next reader can tell which crate needs it.

## cargo fmt formats every file of the package, whatever you name: keep the tree clean, checked

**Applies:** rust · **Recorded cases:** 1

`cargo fmt -p <crate>` formats every file of that crate, and `cargo fmt -- <file>`
formats the whole workspace plus the file: the arguments after `--` go to
rustfmt *in addition to* every crate root. In a tree that is not
rustfmt-clean, a fix you format comes back mixed with reflowed code in files
you never opened, which a commit-size bound then refuses or a reviewer has to
pick apart. Format the whole tree once in its own commit, and make the lint
target fail on drift so it stays clean:

```sh
cargo fmt --all --check    # in `make lint` / CI, next to clippy
```

## `cfg(test)` stops at the crate's edge: a split crate's test helpers go behind a `test-support` feature

**Applies:** rust · **Caught by:** the compiler, one round per class of item, while splitting a crate · **Recorded cases:** 3

`#[cfg(test)]` is set only while a crate builds its own tests; a crate that depends on it links the
library built without it. Split a binary crate into a library and a front end, and every
`#[cfg(test)]` helper, constructor or field the front end's tests call is gone from the library they
see. Gate those items `#[cfg(any(test, feature = "test-support"))]`, declare the feature in the
library, and turn it on only in the dependent's `[dev-dependencies]` entry: with resolver 2 (edition
2021 and later) a dev-dependency's features reach test builds only, so the shipped binary carries none
of them. Two neighbours move with the gate: a `#[cfg(not(test))]` twin of a gated item takes the same
widening, or one build has both and the other neither; and an item made `pub` for the other crate
loses its `#[expect(dead_code)]`, since rustc never calls a library's public item dead, so the
expectation fails the build as unfulfilled (say in a doc comment why the item exists instead).

The feature gates helpers, never behaviour. `cargo test` builds the front end's own binary with its
dev-dependencies' features on, and that is the binary its integration tests spawn: a library item
that behaves differently under `cfg(any(test, feature = "test-support"))` (a fixed date style, no
read of the host's devices) behaves so in those end-to-end runs too, and the library compiled
without `cfg(test)` loses it in the front end's unit tests. Behaviour that only unit tests may change
keys on a runtime flag the unit-test binary sets as it loads (a `.init_array` entry in that test
module, a constructor the shipped and the integration builds never contain).

```toml
# the library, app-core/Cargo.toml
[features]
test-support = []

# the front end, Cargo.toml
[dependencies]
app-core = { path = "app-core" }

[dev-dependencies]
app-core = { path = "app-core", features = ["test-support"] }
```

```rust
// BAD: invisible to the other crate's tests; its twin must widen with it
#[cfg(test)]
pub fn with_fake_clock(&mut self, now: u64) { self.now = now; }
#[cfg(not(test))]
fn now(&self) -> u64 { clock() }
```

## A setting read in one constructor misses the paths that build the value another way

**Applies:** general · **Caught by:** a review that checked each claim of the change's own notes · **Recorded cases:** 2

A new setting that changes how a job starts is read in the constructor the visible path
calls, and the change looks done when that path's test passes. Before writing it, grep
every place the value is built (`JobOpts::` here), and decide per path whether the
setting reaches it. A path that must ignore the setting pins the field at its own call
site, where a reader sees it, not in a shared constructor that other paths use:

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct JobOpts {
    pub verify: bool,
    pub follow: bool,
}

pub struct Settings {
    pub follow_links: bool,
}

impl JobOpts {
    /// Every copy the user starts: the form and the instant copy
    /// that skips it.
    pub fn copy(s: &Settings) -> Self {
        JobOpts { verify: false, follow: s.follow_links }
    }
}

/// A tree sync mirrors links as links, whatever the setting says.
pub fn sync_opts(s: &Settings) -> JobOpts {
    JobOpts { follow: false, ..JobOpts::copy(s) }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_setting_reaches_copies_not_syncs() {
        let s = Settings { follow_links: true };
        assert!(JobOpts::copy(&s).follow);
        assert!(!sync_opts(&s).follow);
    }
}
```

## A `[patch]` path crate is local code to cargo: keep it out of the workspace, cap its lints, ship it in the tarball

**Applies:** general · **Caught by:** the release gate (a warnings guard, then makepkg's prepare) · **Recorded cases:** 1

Copying a crate into `vendor/` and pointing `[patch.crates-io]` at it changes how cargo treats
it in three ways a registry crate never showed. A path dependency inside the workspace folder
becomes a member, so `cargo test --workspace` and clippy run on it; add the folder to
`[workspace] exclude`. A registry crate builds with `--cap-lints allow`, a path crate does not,
so a newer rustc's lint in its code shows up in your build and trips a warnings-as-errors
gate; turn them off in the copy's own manifest rather than editing its code, so the patch
stays one marked block. And a source tarball made from an explicit file list (a `dist`
recipe) leaves the copy out, so the package build fails in `cargo fetch` with "patch location
... does not contain packages"; add the folder to the list and check every `[patch]` path is
in the tarball.

```toml
# GOOD: the workspace root
[workspace]
members = [".", "core"]
exclude = ["vendor"]

[patch.crates-io]
crossterm = { path = "vendor/crossterm" }

# GOOD: appended to vendor/crossterm/Cargo.toml
[lints.rust]
warnings = "allow"
```

## A commented example in a first-match config is tested uncommented for which rule answers, not only that it parses

**Applies:** general · **Caught by:** a test written for a new example · **Recorded cases:** 1

A shipped config template with commented examples ("delete the `# ` to use it") makes a promise per
example: uncommented, it does what its comment says. When the file is read top to bottom and the first
fitting rule wins, an example placed below a live rule for the same input can never win, and parsing
says nothing about that. A file manager's extension template had shipped "open PDFs in zathura" at its
bottom, under the live rule that opens every PDF with the desktop default; uncommented in a graphical
session it changed nothing. Its test already uncommented every example and asserted the rule count, so
the template stayed green for every release that carried it. The first test that asked which rule
answers for `paper.pdf` failed. For every example that competes with a live rule, uncomment the whole
template and ask the lookup the user would trigger; place such examples above the rule they replace.

```rust
// BAD: proves the examples parse, not that any of them can win
let all = uncomment(TEMPLATE);
assert_eq!(parse(&all).unwrap().rules.len(), live_count + 8);
```

```rust
/// First fitting rule wins: (suffix, command).
fn first_match<'a>(rules: &'a [(&'a str, &'a str)], name: &str) -> Option<&'a str> {
    rules.iter().find(|(suffix, _)| name.ends_with(suffix)).map(|(_, cmd)| *cmd)
}

/// The template's lines; `# ` marks a commented example.
const TEMPLATE: &[&str] = &["# .pdf zathura", ".pdf xdg-open", ".png xdg-open"];

fn rules(uncommented: bool) -> Vec<(&'static str, &'static str)> {
    TEMPLATE
        .iter()
        .filter_map(|l| match l.strip_prefix("# ") {
            Some(ex) if uncommented => Some(ex),
            Some(_) => None,
            None => Some(*l),
        })
        .filter_map(|l| l.split_once(' '))
        .collect()
}

#[test]
fn an_uncommented_example_wins_for_its_input() {
    assert_eq!(first_match(&rules(false), "paper.pdf"), Some("xdg-open"));
    assert_eq!(first_match(&rules(true), "paper.pdf"), Some("zathura"));
}
```

## A TOML table of named records keeps the file's order only with the toml crate's `preserve_order`

**Applies:** rust · **Caught by:** the first test of the new form · **Recorded cases:** 1

Records written as named tables (`[entry.rename]`, `[entry.follow]`, ...) instead of an array of tables
(`[[entry]]`) read as a map from name to record. The order of the file is often the meaning: a menu's
order, the first rule that matches. The `toml` crate keeps a table in a sorted map unless its
`preserve_order` feature is on, so a serde visitor that walks the map gets the names in alphabetical
order and the file's order is gone without an error. Turn the feature on, and prove the order with a
test whose names are out of alphabetical order (`zeta` before `alpha`, `m10` before `m2`): a test whose
names happen to be sorted passes either way. Other languages differ: Go's `map[string]T` has no order at
all (read it from the decoder's metadata), Python's dicts keep it.

```toml
# Cargo.toml: without the feature, [entry.zeta] comes back after [entry.alpha]
toml = { version = "1", features = ["preserve_order"] }
```

## A TOML key written as text is quoted as a basic string: the toml crate's string Display can pick a multi-line string, which a key cannot be

**Applies:** rust · **Caught by:** a round-trip test with both quote kinds in the name · **Recorded cases:** 1

A program that adds a record to a human-edited TOML file appends text, so the user's comments stay
(a parse and re-serialize drops them), and the record's name goes into the header quoted:
`[search."NAME"]`. The crate's own string form, `toml::Value::String(name).to_string()`, looks like
the tool for it: it quotes and escapes. But it picks the form that reads best as a value, and for a
text holding both `'` and `"` toml 1.1.2 writes a multi-line basic string, `"""it's "odd""""`. A key
may only be bare, a basic string or a literal string, so the header written for such a name stops the
next start on a parse error. Quote a key as a basic string written by hand (`"`, `\` and control
characters escaped) and test the round trip with a name that holds both quote kinds, a tab and a
backslash.

```rust
// BAD: right for a value, wrong for a key
let header = format!("[search.{}]", toml::Value::String(name.to_owned()));
```

```rust
/// A TOML basic string for `s`: valid as a key and as a value.
pub fn basic_string(s: &str) -> String {
    let mut t = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => t.push_str("\\\""),
            '\\' => t.push_str("\\\\"),
            c if (c as u32) < 0x20 || c == '\u{7f}' => t.push_str(&format!("\\u{:04X}", c as u32)),
            c => t.push(c),
        }
    }
    t.push('"');
    t
}

#[cfg(test)]
mod tests {
    use super::basic_string;

    #[test]
    fn a_name_with_both_quotes_reads_back_as_a_key() {
        let name = "it's \"odd\"\tC:\\x";
        let text = format!("[search.{}]\nfolder = \"/tmp\"\n", basic_string(name));
        let doc: toml::Table = toml::from_str(&text).expect("the header parses");
        let search = doc.get("search").and_then(toml::Value::as_table).expect("a table");
        assert!(search.contains_key(name), "{text}");
    }
}
```

## A seed that writes every key makes each rename a stop at the user's next start: a renamed-keys table names the new place and moves the value

**Applies:** general · **Recorded cases:** 1

A first run that writes every setting into the user's file at its default (a "populated seed", so
the file is its own manual) puts every key name the program has ever had into every file there
is. A strict loader then refuses the file at the first rename. "Nobody's config holds the old key"
is never true there, even before a release: the developer's own machine runs the seed too. So a
rename, while the names are still free to change, leaves one row behind it in the same commit: the
old path, the new one, and whether the value means the same there. The strict error looks the
unknown key up in that table and says where it went. A command moves a same-value key to its new
place through the program's own checked rewrite, removes one whose unit changed with a line saying
why, and keeps a new key the user already set. Test the mover on the file an old version really
seeds, kept as a fixture, not on today's seed with the old keys put back: today's seed already
holds the new keys at their defaults, so every key looks "already set" and nothing moves.

```rust
/// How a renamed key's value carries to its new place.
#[derive(Clone, Copy)]
pub enum Carry {
    Same,
    Dropped(&'static str),
}

pub struct Renamed {
    pub old: &'static str,
    pub new: &'static str,
    pub carry: Carry,
}

/// One row per rename, written in the commit that renames.
pub const RENAMED: &[Renamed] = &[
    Renamed { old: "tui.spectrum_octaves", new: "spectrum.octaves", carry: Carry::Same },
    Renamed {
        old: "tui.spectrogram_px_per_s",
        new: "visualizers.spectrogram.seconds",
        carry: Carry::Dropped("pixels a second became seconds across the tile"),
    },
];

/// What the strict error adds after an unknown key's line.
pub fn where_it_went(path: &str) -> Option<String> {
    let row = RENAMED.iter().find(|r| r.old == path)?;
    let unit = match row.carry {
        Carry::Same => "",
        Carry::Dropped(_) => " in another unit",
    };
    Some(format!("now {}{unit}", row.new))
}

#[cfg(test)]
mod tests {
    #[test]
    fn a_renamed_key_says_where_it_went() {
        assert_eq!(super::where_it_went("tui.spectrum_octaves").as_deref(), Some("now spectrum.octaves"));
        assert_eq!(super::where_it_went("tui.fsp"), None);
    }
}
```

## A distro's rustc is pinned by nothing: when a lint fails in code you did not touch, check the compiler version first

**Applies:** rust · **Recorded cases:** 1

`rust-toolchain.toml` is read by rustup's proxies only. With a distro's `rust` package it is
never opened: the compiler and clippy are whatever the last system update installed, and a new
default lint fails `-D warnings` in code nobody touched. So when ci fails in a file outside your
diff, compare `rustc --version` with the last green run before reading your own change, fix the
lint in its own commit ahead of your change, and run `cargo fmt --check` and `cargo clippy` to
their end before you start the long ci run again.

```sh
command -v cargo                      # /usr/bin/cargo: the distro's; rust-toolchain.toml is not read
pacman -Qo "$(command -v cargo)"      # which package and version owns it
grep ' upgraded rust ' /var/log/pacman.log | tail -3   # when the compiler last moved
```

## A strict reader that keeps its own key list beside a serde struct drops a new field: round-trip every field set through it

**Applies:** rust · **Caught by:** a test, before it shipped · **Recorded cases:** 1

A strict loader that names an unknown key with its line often keeps the known keys as its own list
(a `const` of names, a match over table keys) beside the struct serde fills. A new field then has two
homes, and the compiler checks only one: the struct gets it, the list does not. Everything the program
writes still serializes, and the next start refuses the file the program saved itself. Test the pair,
not each half: build a value with every field set, in a literal that names every field and no
`..Default::default()` (so the compiler makes the next field appear in the test), write it with the
program's own serializer, read it back through the strict reader, and compare.

```rust
use serde::{Deserialize, Serialize};

#[derive(Debug, Default, PartialEq, Serialize, Deserialize)]
pub struct TileSettings {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub columns: Option<Vec<String>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub axis: Option<String>,
}

/// The keys the strict reader takes, kept by hand so its error can name an unknown one.
const KEYS: &[&str] = &["columns", "axis"];

/// Read a settings table strictly: an unknown key is an error that names it.
pub fn read_strict(text: &str) -> Result<TileSettings, String> {
    let table: toml::Table = toml::from_str(text).map_err(|e| e.to_string())?;
    if let Some(k) = table.keys().find(|k| !KEYS.contains(&k.as_str())) {
        return Err(format!("an unknown key: {k}"));
    }
    toml::from_str(text).map_err(|e| e.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Every field set, no `..Default::default()`: a new field fails to compile here until it is set,
    /// and then fails the strict read until the key list has it too.
    #[test]
    fn every_setting_written_reads_back() {
        let all = TileSettings {
            columns: Some(vec!["title".into()]),
            axis: Some("log".into()),
        };
        let text = toml::to_string(&all).expect("serializes");
        assert_eq!(read_strict(&text), Ok(all));
    }
}
```

## A commit stages the Cargo.lock its own Cargo.toml resolves to: gate on `--locked`, or a stale lock passes

**Applies:** rust · **Caught by:** none (`cargo build --locked` fails on it; a plain build rewrites the lock and passes) · **Recorded cases:** 1

Cargo writes `Cargo.lock` as a side effect of whatever build ran last, so the lock in the tree belongs to the last
workspace built, not to the commit being made. A commit list made of "the files I edited" leaves it out, and a
history assembled after the fact (staged per milestone, an intermediate `Cargo.toml` swapped in to prove each step
builds) picks up whichever lock the verification builds left behind. A gate without `--locked` hides both: cargo
regenerates the lock and every check is green. Before each commit that touches a manifest, run
`cargo build --locked --workspace` against the staged tree and stage `Cargo.lock` with it; make the gate run with
`--locked` so a stale lock fails there instead of months later.

```sh
# before committing a manifest change: build exactly what is staged, in a copy (it stays: remove $d
# afterwards). Not below /tmp: cargo obeys the .cargo/config.toml of every folder above the one it
# starts in, and any user can make /tmp/.cargo. Not below the repository either: an unstaged
# `[workspace]` in its Cargo.toml claims the copy. A new account or a container has no ~/.cache yet,
# so it is made first
cache=${XDG_CACHE_HOME:-$HOME/.cache}
mkdir -p -m 700 "$cache" && d=$(mktemp -d "$cache/staged.XXXXXX") || exit 1
git checkout-index -a --prefix="$d/"
(cd "$d" && CARGO_TARGET_DIR="$d/target" cargo build --locked --workspace)
```

## Start cargo outside a tree you do not trust: every command, `cargo fetch` too, runs what its `.cargo/config.toml` names

**Applies:** rust · **Caught by:** a made-up crate whose config names a program that leaves a mark · **Recorded cases:** 1

Cargo looks for `.cargo/config.toml` in the directory it is started in and in each one above it, not beside the
manifest. The file may name programs: `build.rustc`, `build.rustc-wrapper`, a credential helper, a linker. `cargo fetch`
compiles nothing, and still asks `rustc` for its version first, so it runs the named program. Fetching is the step a
sandbox leaves the network on for, on the thought that no code of the crate runs in it. Start it in an empty directory
outside the tree, below none that another user can write (`/tmp` is one), and name the crate with `--manifest-path`;
build afterwards with the network off.

```sh
# BAD: the tree's own config is read
(cd "$tree" && cargo fetch --locked)
```

```sh
# started outside the tree: the config of $empty, of each folder above it and of CARGO_HOME counts,
# so $empty is made where all of these are yours or root's. Never below /tmp: any user can make
# /tmp/.cargo/config.toml. A new account or a container has no ~/.cache yet, so it is made first
cache=${XDG_CACHE_HOME:-$HOME/.cache}
mkdir -p -m 700 "$cache" && empty=$(mktemp -d "$cache/empty.XXXXXX") || exit 1
(cd "$empty" && cargo fetch --locked --manifest-path "$tree/Cargo.toml")
```

## A "keep everything" pattern from the user is asked only about names the program does not write itself

**Applies:** general · **Recorded cases:** 1

A setting that lists what to keep of the user's data (`keep = ["MOOD", "X-*"]`) is read by code that writes
its own values under known names. As long as the list holds other names, nobody notices which of the two is asked first.
The widest value, `["*"]`, then matches the program's own names too: the old value is kept and the new one written
beside it. Ask first whether the program writes that name, and only then the user's patterns. Test the setting with
its widest value, by saving the same file twice and counting the values under each name. A read-back of the written
file against the planned one does not find this when both come from the same function: the plan holds the fault too.

```rust
// BAD: the pattern is asked about every name
fn keeps(patterns: &[&str], name: &str) -> bool { patterns.iter().any(|p| matches(p, name)) }
```

```rust
const WRITTEN: [&str; 2] = ["ARTIST", "TITLE"];

fn matches(pattern: &str, name: &str) -> bool {
    pattern.strip_suffix('*').map_or(pattern == name, |start| name.starts_with(start))
}

pub fn keeps(patterns: &[&str], name: &str) -> bool {
    !WRITTEN.contains(&name) && patterns.iter().any(|pattern| matches(pattern, name))
}

#[test]
fn everything_kept_is_everything_of_the_users() {
    assert!(keeps(&["*"], "SOURCEID"));
    assert!(!keeps(&["*"], "ARTIST"));
}
```
