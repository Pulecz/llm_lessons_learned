# Desktop user interfaces: egui

## An occluded Wayland window spins eframe's loop: vendor the upstream fix until it is released

**Applies:** egui, desktop · **Seen on:** eframe 0.36.1, winit 0.30.13, wgpu 30.0.1 · **Caught by:** the process's CPU sampled with its window on a workspace nobody shows · **Recorded cases:** 3

On native Wayland, eframe 0.36.1 puts winit into `ControlFlow::Poll` after `request_redraw()`
and waits for the compositor's frame callback. An occluded surface never gets one, so the loop
polls a whole core while `ui()` runs zero times; a visible window polls for the rest of every
frame period when it asks for an immediate repaint. Upstream fixed it after 0.36.1 (egui issue
#8326, PR #8398). Until a release has it, vendor the crate with the patch, a note with the diff
and the condition for removing it. Forcing XWayland only hides it. A stack sample of the spin
stops in winit's poller, but the control flow is eframe's choice: name the crate that chose
it before the explanation is copied anywhere else.

```toml
# The root Cargo.toml: the vendored copy replaces the registry crate in the whole graph,
# and stays out of the workspace. Cargo.lock then lists eframe without a source line.
[patch.crates-io]
eframe = { path = "vendor/eframe" }

[workspace]
exclude = ["vendor/eframe"]
```

## Pace by the data: a waker asks `request_repaint_after(1 ms)`, never a clock

**Applies:** egui · **Seen on:** egui 0.36.1, eframe 0.36.1; egui 0.36.2, eframe 0.36.2 · **Caught by:** frames per second counted from a per-frame log line against the data's rate · **Recorded cases:** 3

`request_repaint_after(dt)` wakes `dt` minus egui's predicted frame time (1/60 s, which eframe
never updates), so any `dt` under 16.7 ms is an immediate repaint at the display's rate: it
cannot cap below 60 fps. `request_repaint()` also schedules a second "settle" frame. Do not pace
with a clock: a waker asks `request_repaint_after(Duration::from_millis(1))` once per new data
item and the display's vsync bounds the frames, so the paint rate is the data rate on any panel.
A cap below the data rate is a sleep in the waker, never in `ui()`. A timer that must land at or
after a moment (a slideshow's next picture) asks the time left plus `ctx.input(|i| i.predicted_dt)`
plus a millisecond or two; asked bare, it wakes a frame early, draws the old state and asks again.

```rust
use std::sync::mpsc::Receiver;
use std::thread::JoinHandle;
use std::time::Duration;

/// Wake the UI once per new data item; the display's vsync bounds the frames, so
/// the paint rate is the data rate on a 60 Hz and a 175 Hz panel alike.
pub fn spawn_waker<T: Send + 'static>(ctx: egui::Context, rx: Receiver<T>) -> JoinHandle<()> {
    std::thread::spawn(move || {
        while rx.recv().is_ok() {
            // Not `request_repaint()`: it also schedules a second "settle" frame.
            // Not a clock: any delay under egui's predicted frame time (1/60 s)
            // is an immediate repaint anyway.
            ctx.request_repaint_after(Duration::from_millis(1));
        }
    })
}
```

## Build a closure's data inside it, and scroll once per change

**Applies:** egui · **Seen on:** egui 0.36.1 · **Caught by:** a list of every per-frame allocation that grows with the data; scrolling away from a highlighted line by hand · **Recorded cases:** 2

In immediate mode a frame's code runs every frame. What a closure needs (a context menu's
items) is built inside the closure, which egui runs only while it is open. What must happen once
(scrolling a row into view) is done when its cause changes, remembered in egui's temp data under
the widget's id: a `scroll_to_me` on every frame re-scrolls on every repaint and pins the scroll
area, so the user cannot scroll away.

```rust
/// A group row whose menu adds every track under it. The track list is built
/// inside the closure, which egui runs only while the menu is open.
pub fn group_row(ui: &mut egui::Ui, label: &str, tracks_of: impl Fn() -> Vec<String>, queue: &mut Vec<String>) {
    ui.label(label).context_menu(|ui| {
        if ui.button("Add to queue").clicked() {
            queue.extend(tracks_of());
            ui.close();
        }
    });
}

/// The active line, scrolled into the middle once per change: a `scroll_to_me`
/// on every frame pins the scroll area and the user cannot scroll away to read.
pub fn active_line(ui: &mut egui::Ui, id: egui::Id, active: usize, text: &str) {
    let last: Option<usize> = ui.data(|d| d.get_temp(id));
    let response = ui.label(text);
    if last != Some(active) {
        response.scroll_to_me(Some(egui::Align::Center));
        ui.data_mut(|d| d.insert_temp(id, active));
    }
}
```

## `show_rows` rows are row height plus item spacing apart

**Applies:** egui · **Seen on:** egui 0.36.1 · **Caught by:** a jump to row N in a list of 1000+ rows lands on row N · **Recorded cases:** 1

`egui::ScrollArea::show_rows` lays its rows `row_height + item_spacing.y` apart. An offset
computed as `row * row_height` falls short by the spacing for every row above, so the error grows
with the index and only big lists show it. One function adds the spacing, and no tile multiplies
by a row height itself.

```rust
/// The row height every list tile passes to `ScrollArea::show_rows`.
pub const ROW_H: f32 = 20.0;

/// The distance from one row's top to the next: `show_rows` adds the vertical
/// item spacing to the row height. The only place that adds it.
pub fn stride(ui: &egui::Ui) -> f32 {
    ROW_H + ui.spacing().item_spacing.y
}

/// The scroll offset that puts `row` at the top of the view.
pub fn offset_of(ui: &egui::Ui, row: usize) -> f32 {
    row as f32 * stride(ui)
}
```

## egui bundles no CJK glyphs: append a system font as the last fallback

**Applies:** egui · **Seen on:** egui 0.36.1, egui 0.37.0 · **Caught by:** a Japanese, Chinese or Korean string, or a star, check mark or emoji, on screen: empty boxes are missing glyphs, not bad bytes; a unit test that asks the font set for each glyph the app promises · **Recorded cases:** 2

egui's bundled fonts have no CJK glyphs, so such text draws as empty boxes ("tofu"). Before
blaming the encoding, check that the bytes reach the renderer intact. At start, ask the system
(fontconfig) for a CJK-capable font and append it as the last font of each family, so Latin keeps
egui's look and only glyphs the bundled fonts lack fall through; say so when none is installed.

The bundled set also changes with egui's version. From egui 0.37, `default_fonts` carries no emoji
fonts: NotoEmoji and emoji-icon-font (stars U+2605 / U+2606, check marks, arrows, emoji) load only
with egui's `monochrome_emoji_fonts` feature. An app that sees eframe through `default_fonts` loses
them silently at the bump. Name egui at eframe's exact version with that feature (Cargo keeps one
egui crate), and keep a unit test that asks the font set for each glyph the app or its callers
send (`Fonts::has_glyph`), so the next bump fails a test instead of a screen.

```rust
/// Every glyph the app promises draws in its text font: fails at an egui bump that drops
/// a bundled font, instead of boxes on a screen. One pass loads the fonts first.
pub fn missing_glyphs(ctx: &egui::Context, font: &egui::FontId, want: &[char]) -> Vec<char> {
    let mut out = ctx.run_ui(egui::RawInput::default(), |_| {});
    out.textures_delta.clear();
    want.iter().copied().filter(|&c| !ctx.fonts_mut(|f| f.has_glyph(font, c))).collect()
}
```

```rust
use std::sync::Arc;

/// Register `bytes` (a CJK-capable font the system has, found with fontconfig,
/// e.g. `fc-match -f '%{file}' 'sans:lang=ja'`) as the LAST font of both families:
/// Latin keeps egui's bundled look, only glyphs it lacks fall through.
pub fn install_cjk_fallback(ctx: &egui::Context, bytes: Vec<u8>) {
    let mut fonts = egui::FontDefinitions::default();
    fonts.font_data.insert("cjk".to_owned(), Arc::new(egui::FontData::from_owned(bytes)));
    for family in [egui::FontFamily::Proportional, egui::FontFamily::Monospace] {
        fonts.families.entry(family).or_default().push("cjk".to_owned());
    }
    ctx.set_fonts(fonts);
}
```

## Ask wgpu for the primary backend only: GL loads a second driver

**Applies:** egui, wgpu · **Seen on:** egui-wgpu 0.36.1, wgpu 30.0.1 · **Caught by:** a memory breakdown by mapping (`/proc/<pid>/smaps`): a GL driver mapped beside the Vulkan one · **Recorded cases:** 1

egui-wgpu asks wgpu for `PRIMARY | GL` by default. On Linux the GL backend starts EGL, and EGL
loads Mesa's GL driver (libgallium and more of libLLVM) beside the Vulkan driver the window
actually uses. Ask for the primary backend only, keep `WGPU_BACKEND` as the override, and name it
in the start-up error for a system without Vulkan.

```rust
/// eframe options that ask wgpu for its primary backend only (Vulkan on Linux),
/// not egui-wgpu's default PRIMARY | GL; `WGPU_BACKEND=gl` still picks OpenGL.
pub fn native_options() -> eframe::NativeOptions {
    let mut setup = eframe::egui_wgpu::WgpuSetupCreateNew::without_display_handle();
    setup.instance_descriptor.backends =
        eframe::wgpu::Backends::from_env().unwrap_or(eframe::wgpu::Backends::PRIMARY);
    eframe::NativeOptions {
        wgpu_options: eframe::egui_wgpu::WgpuConfiguration { wgpu_setup: setup.into(), ..Default::default() },
        ..Default::default()
    }
}
```

## A font added with `add_font` is live from the next pass: draw a fallback until then

**Applies:** egui · **Seen on:** egui 0.36.1, eframe 0.36.1; egui 0.38.1 · **Caught by:** a test that starts the app straight into the screen that uses the new family; a bench that clicks a button row the moment it first appears · **Recorded cases:** 2

`Context::add_font` queues the font; egui binds it at the start of the next pass. Text in that
family in the same pass panics. Add the font once, report "not ready" for that pass, draw a
fallback (words for icons), and read layouts only from the pass after: the widths change when
the glyphs arrive. Anything clickable whose fallback is not the size of its real face draws
nothing for that pass instead: its buttons would move under the pointer a pass later.

```rust
// BAD: the family is used in the pass that adds it
ctx.add_font(FontInsert::new("phosphor", data, vec![insert]));
ui.label(RichText::new(icon).family(FontFamily::Name("phosphor".into()))); // panics this pass
```

## An in-app file picker: the app catches Esc and expands `~` itself

**Applies:** egui · **Seen on:** egui 0.36.1, egui-file-dialog 0.15.0 · **Caught by:** a headless test that types into the picker's name field, presses Esc once, and saves to `~/...` · **Recorded cases:** 1

egui-file-dialog's save mode focuses its name field, and a focused `TextEdit` takes the first
Esc for itself, so the picker closes on the second. While the picker is open, take Esc before
its update and close it yourself. A name typed with `~/Desktop/` is joined onto the current
folder as it is (`<folder>/~/Desktop/x.jpg`): read that `~` as home, but only where no folder
named `~` exists. A downloaded tree can hold a real one, and a path inside it must not turn into
one in the home. The picker asks before an overwrite about the path as joined, never about the
expanded one: look for a file there yourself and show the final path in the question. Its `/`
shortcut (type a folder path) fires inside the name field too, and a typed path must be a folder,
so a full file path cannot be typed anywhere; the keyboard route is Home, then `~/Desktop/` in
front of the name.

```rust
use std::path::{Path, PathBuf};

/// The path a save dialog's user meant. `found` looks on the disk: `|p| p.symlink_metadata().is_ok()`.
/// Limit: `~/` typed in a folder that holds a real `~` means that one, so show the result.
pub fn expand_home(picked: &Path, home: &Path, found: impl Fn(&Path) -> bool) -> PathBuf {
    let tilde = picked.ancestors().skip(1).find(|d| d.file_name().is_some_and(|n| n == "~"));
    match tilde.filter(|d| !found(d)).map(|d| picked.strip_prefix(d)) {
        Some(Ok(rest)) => home.join(rest),
        _ => picked.to_path_buf(),
    }
}

#[test]
fn only_a_tilde_that_is_no_folder_means_home() {
    let (picked, home) = (Path::new("/pics/~/a/x.jpg"), Path::new("/home/me"));
    assert_eq!(expand_home(picked, home, |_| false), Path::new("/home/me/a/x.jpg"));
    assert_eq!(expand_home(picked, home, |p| p == Path::new("/pics/~")), picked);
}
```

## A keyboard-first app opens its file picker with the path line ready; the click-only look is a setting

**Applies:** egui · **Seen on:** egui 0.36.1, egui-file-dialog 0.15.0 · **Recorded cases:** 1

In an app whose user drives it from the keyboard, a file picker opens with its path line open
and focused, prefilled with the folder: typing or pasting a path and Enter is the whole job. A
path line that hides behind a small icon with no key named anywhere reads as "there is no way
to type". A line one documented key away (`/`) is acceptable keyboard-first too, so the
picker's own look (the path as buttons, `/` or the icon opens the line) can stay as the
setting's other value; only a click-only line fails. A mouse-first app may choose the reverse. egui-file-dialog 0.15 keeps `open_path_edit` private: send the picker its own
path-line key (`/`) once, on its first frame, before its `update`.

## Downscale a picture to the device's texture limit before you upload it

**Applies:** egui, wgpu · **Seen on:** egui 0.36.1, wgpu 30.0.1 · **Caught by:** a picture taller or wider than 8192 px in the test set (a long screenshot, a panorama) · **Recorded cases:** 1

wgpu's default `max_texture_dimension_2d` is 8192 even when the GPU allows 32768, and a texture
over it fails validation with a panic, not an error. Read the limit from the device and scale
the picture to fit it before the upload; the zoom shows the scaled texture, a crop or the full
decode can still read the original pixels.

## egui-winit's clipboard starts Xwayland on a Wayland desktop: turn on arboard's data-control

**Applies:** egui, desktop · **Seen on:** egui-winit 0.36.1, arboard 3.6.1 · **Caught by:** the time to `App::new` on a desktop with no X program running (no Xwayland process yet) · **Recorded cases:** 1

egui-winit sets up two clipboards; arboard opens an X11 connection, and sway starts Xwayland on
demand, so each start waits for it. Add `arboard` with its `wayland-data-control` feature as a
direct dependency: Cargo merges features, so egui-winit's arboard uses the Wayland data-control
protocol first and falls back to X11 only where it must.

```toml
# GOOD (Cargo.toml): never called by the app; it only turns the feature on for egui-winit
arboard = { version = "3.6.1", default-features = false, features = ["wayland-data-control"] }
```

## A modal decides it owns the keys before it handles them

**Applies:** egui · **Seen on:** egui 0.36.1 · **Caught by:** a GUI proof that presses the modal's confirm and cancel keys and checks the app's state after them · **Recorded cases:** 1

In immediate mode one frame often runs a modal's key handling and then the app's main key loop.
If the modal clears itself while handling a key, the main loop's "is a modal up?" check sees it
gone and runs the same key again as an ordinary command. Sample "the modal owns the keys" once
at the frame's start and use that sample in both places.

## egui keeps shortcuts of its own: consume or clear them before you bind those keys

**Applies:** egui · **Seen on:** egui and egui-winit 0.37.0 · **Recorded cases:** 1

egui acts on some keys itself, after the app's code has run in the frame. `Context::end_pass`
sends `ViewportCommand::Close` for each of `Options::quit_shortcuts`, which defaults to Ctrl+Q
(Cmd+Q on a Mac), and zooms on Ctrl+plus, Ctrl+minus and Ctrl+0 while
`Options::zoom_with_keyboard` is on, the default (egui 0.37.0 `src/context.rs:2930`,
`src/memory/mod.rs:337`). An app that only reads such a key with `key_pressed` runs its own
command and then loses the window, or its zoom. Consume the key where the app acts on it
(`consume_shortcut`), or clear the shortcut once at start
(`ctx.options_mut(|o| o.quit_shortcuts.clear())`, `zoom_with_keyboard = false`).

The clipboard keys never arrive as keys at all. egui-winit turns Ctrl+C, Ctrl+X and Ctrl+V,
and on Windows also Shift+Delete, Ctrl+Insert and Shift+Insert, into `Event::Copy`,
`Event::Cut` and `Event::Paste` and returns without an `Event::Key` (egui-winit 0.37.0
`src/lib.rs:1131`). A handler that matches `Event::Key` never sees them: match the clipboard
events, or turn the translation off with egui-winit's `State::set_clipboard_shortcuts(false)`
where the app can reach that state, and accept that `TextEdit` then stops cutting, copying and
pasting by itself. A file manager binds exactly these keys (Shift+Delete deletes, Ctrl+C
copies files), so list egui's own keys before the keymap is drawn up.

```rust
// BAD: the app connects, then egui's end_pass closes the window on the same Ctrl+Q
if ctx.input(|i| i.modifiers.command && i.key_pressed(egui::Key::Q)) {
    connect_to_server();
}
```

## A typed character that needs shift arrives with the shift: look it up without it too

**Applies:** egui (winit reports keys the same way) · **Seen on:** egui 0.38.1, eframe 0.38.1 · **Caught by:** a virtual keyboard that types `shift` and `=`, never the test that looks `plus` up · **Recorded cases:** 1

egui names a key by the character it types (`Key::Plus`, `Key::Questionmark`, `Key::Colon`,
`Key::OpenCurlyBracket`) and still reports `modifiers.shift` as held. For a letter that is wanted
(`shift+g` is not `g`). For a character that one keyboard types with shift and another without,
the shift says nothing: a keymap that compares key and modifiers finds no `plus` when a US user
types `+`, while a German layout and the keypad send it bare. Treat such a key's shift as part of
the character: drop it where the key is read, or, if a config may bind `shift+plus` itself, look the
full chord up first and the bare one after. Then list every bound character and ask of each whether
some common layout needs shift for it.

```rust
// BAD: the chord as reported; shift is in it, the binding is `plus`
let command = keymap.get(&Chord { key, mods });
```

No GOOD block: the fix is `keymap.get(&chord).or_else(|| keymap.get(&chord.without_shift()))`, for `+` only.

## A key typed with shift comes up under another name: track held keys by their place, not their sign

**Applies:** egui (any toolkit that keeps held keys by the logical key) · **Seen on:** egui 0.38.1, eframe 0.38.1; the same code on egui's main branch, December 2026 · **Recorded cases:** 1

egui keeps the held keys in a set of logical keys and marks a press whose key is in the set as a
repeat. `:` is shift and `;`. Fast fingers let go of shift first, so the press is `Key::Colon` and
the release `Key::Semicolon`: `Colon` stays in the set. The next press of `:` has `repeat: true`,
and an app that ignores repeats for a command loses it; `key_down(Key::Colon)` is true with nothing
held. One release in the other order clears it, so it looks random and gets blamed on whatever was
done just before. Rename the events before egui reads them: a release gets the name of its press.
Test a shifted key twice in a row in both release orders; a virtual keyboard's `tap` lets go of the
key first and never shows it.

```rust
use egui::{Event, Key};

/// The keys that are down: (place on the keyboard, the name its press had). Call `rename` from
/// eframe's `App::raw_input_hook`, before egui reads the events.
#[derive(Default)]
pub struct HeldKeys(Vec<(Key, Key)>);

impl HeldKeys {
    pub fn rename(&mut self, events: &mut [Event]) {
        for event in events {
            match event {
                Event::Key {
                    key,
                    physical_key: Some(place),
                    pressed,
                    ..
                } => {
                    let at = self.0.iter().position(|(p, _)| p == place);
                    match (at, *pressed) {
                        (Some(i), true) => *key = self.0[i].1,
                        (Some(i), false) => *key = self.0.swap_remove(i).1,
                        (None, true) => self.0.push((*place, *key)),
                        (None, false) => {}
                    }
                }
                // a window without the focus gets no release
                Event::WindowFocused(false) => self.0.clear(),
                _ => {}
            }
        }
    }
}
```

## An auto-sized modal lays its content out in last frame's size: give its scroll area the final height up front

**Applies:** egui · **Seen on:** egui 0.37.0 · **Recorded cases:** 1

An egui `Modal` (or any `Area` that sizes itself) lays its content out inside the size it had
the frame before. A `ScrollArea` in it takes the height that is left; anything below the scroll
area (a footer line) then makes the content one line taller than that box, so the box grows a
line a frame, and an anchored box re-centres as it grows, until the scroll area meets its
`max_height`. It grows only while frames are drawn, so mouse moves make it grow again. An
`egui::Grid` inside adds its own narrow first pass (its column widths come from the frame
before), and a `VisibleWhenNeeded` bar's width is only known after an overflowing frame: both
put the first shown frame a few pixels off. Give the scroll area its final height in the first
pass (`min_scrolled_height` = the cap; `auto_shrink` still shrinks a short list), measure a
fixed column from the texts before drawing instead of a `Grid`, decide the bar from the row
count, and log the box's rect per shown frame so a test can check it holds from frame 1.

```rust
// BAD: the scroll area takes last frame's leftover height, the footer pushes past it
egui::ScrollArea::vertical().max_height(cap).show(ui, |ui| {
    egui::Grid::new("keys").show(ui, |ui| { /* rows */ });
});
ui.label("Esc closes.");
```

```rust
/// The body of a key list inside an auto-sized `Modal`: every size known in the first pass.
pub fn key_list(ui: &mut egui::Ui, rows: &[(&str, &str)], cap: f32) {
    // the key column measured before anything is drawn (a Grid learns it a frame late)
    let mono = egui::TextStyle::Monospace.resolve(ui.style());
    let key_w = rows
        .iter()
        .map(|(keys, _)| {
            ui.painter()
                .layout_no_wrap((*keys).to_owned(), mono.clone(), egui::Color32::WHITE)
                .size()
                .x
        })
        .fold(0.0_f32, f32::max);
    egui::ScrollArea::vertical()
        .max_height(cap)
        // the final height from the first pass; a short list still shrinks to fit
        .min_scrolled_height(cap)
        .show(ui, |ui| {
            for (keys, what) in rows {
                ui.horizontal(|ui| {
                    let r = ui.monospace(*keys).rect;
                    ui.add_space((key_w - r.width()).max(0.0));
                    ui.label(*what);
                });
            }
        });
    ui.label("Esc closes.");
}
```

## A view drawn inside another window's cell reads that window's state: ask your own host

**Applies:** egui · **Seen on:** egui 0.37.0, eframe 0.37.0 · **Recorded cases:** 2

Every `Ui` inside one eframe window shares that window's `Context`, so
`ctx.input(|i| i.viewport().fullscreen)`, the pointer, the focus and the window size are the
WINDOW's, wherever the asking code is drawn. A whole app view hosted in one cell of another
window (a tile, a pane, a preview) that decides by those answers decides for the cell by the
window's state. Give the view its host (window or cell) and let each such question ask it first:
a cell is windowed, its pointer leaves when the pointer is over another cell, its size is the
cell's. Check it by running the hosted view in the state where host and window differ (a
fullscreen window of several cells), and run the check once on the build before the fix: it must
fail there.

The same holds for the pointer when the host takes it over for a mode of its own (a reorder, a
pick, a drag between cells). A click area the host makes over the cells wins egui's click and
drag, but a hosted view that reads the raw `i.events` list or `i.pointer` (to forward them to an
embedded player, say) still sees every press. Take the pointer out of the input while the hosted
views draw (`ctx.input_mut`: the pointer events, `i.pointer` and `smooth_scroll_delta` moved out
with `std::mem::take`) and put it back before the host's own area reads it.

## A locked egui_tiles layout answers the drag and resize hooks itself: both default to yes

**Applies:** egui · **Seen on:** egui 0.36.2, egui_tiles 0.17.1 · **Recorded cases:** 1

A "lock layout" switch over egui_tiles is more than hiding the tab bars, the close buttons and the
add menu. `egui_tiles::Behavior` asks two more questions every frame, and their default bodies
answer yes: `is_tile_draggable` (a tab, a tab bar's background, a pane that returns
`UiResponse::DragStarted`) and `is_container_resizable` (the dividers of a `Linear` and a `Grid`).
A `Behavior` that overrides neither leaves every divider live and every tab of a group of two or
more draggable while the layout reads as locked. Answer both from the lock flag. A tab still
switches on a click, because egui_tiles then gives it a click sense instead of click-and-drag.

Test it with the real `Behavior` and the real tree in a headless frame
(`ctx.run_ui(RawInput { screen_rect, time, events, .. }, |ui| tree.ui(&mut behavior, ui))`), feeding
what a mouse sends one frame at a time: `PointerMoved` to the divider (found between the two
children's `tree.tiles.rect(id)`), a `PointerButton` press, ten `PointerMoved` steps, the release.
Run it unlocked first and require a change, so a wrong aim cannot pass as a lock; then locked,
require none.

```rust
// BAD: only the visible editing controls follow the lock
fn simplification_options(&self) -> egui_tiles::SimplificationOptions {
    egui_tiles::SimplificationOptions { all_panes_must_have_tabs: !self.locked, ..Default::default() }
}
fn is_tab_closable(&self, _tiles: &Tiles<Pane>, _id: TileId) -> bool { !self.locked }
// is_tile_draggable and is_container_resizable are not written: egui_tiles answers `true`
```

The fix is the two missing methods with the same body, `!self.locked`. No GOOD block here: it needs
the app's `Behavior` type around it to compile.

## A card that rises under the pointer needs room over the first row: the tile clips at the grid's top

**Applies:** egui · **Seen on:** egui 0.36.2, egui_tiles 0.17.1 · **Caught by:** the rig's shot of the hovered card, before the build shipped; the unit test had passed · **Recorded cases:** 1

A hover lift (the card drawn a few points up, over a shadow) moves the card outside the rect it
was laid out in. On every row but the first the gap above takes it. On the first row it goes over
the scroll area's top, and what is drawn there depends on the clip of the Ui around it: egui widens
a scroll area's own clip by `visuals.clip_rect_margin` (3 points), but the tile the grid sits in
clips at its own edge, and there the risen top was cut. The card looked as if it grew downward.
Lay the content out from the lift's height down (the first row's top at `LIFT`, not 0), and test the
shape that reaches the edge (the card's fill), against a clip that starts where the grid starts.

```rust
// BAD: the first row starts at the content's top; a risen card goes over it
let mut y = 0.0;
for row in rows {
    lines.push((y, row));
    y += card_h + gap;
}
// and the test reads the cover's well, `pad` points inside the card, which stays in the clip
```

No GOOD block: the fix is `let mut y = LIFT;` in the grid's layout, which needs the grid around it.

## A click on a bar's own button takes the keyboard from its text field: say what happens to the field first

**Applies:** egui · **Seen on:** egui 0.38.1 · **Caught by:** a test that types a word, clicks a button of the same bar, and types on · **Recorded cases:** 1

A bar with a text field and buttons (a filter, a search) has two hands on one state. egui takes the focus from a
`TextEdit` at a press anywhere else, the bar's own buttons included, and `lost_focus()` is true in the very frame
in which the button says `clicked()`. So the field's "done" handler hands in the old text beside the button's
change, and what is typed next goes to the application's keys. Collect what the frame wants in one `Option` and
let the first answer stand; when the press was inside the bar, ask the focus back. Put the text cursor behind
what the button wrote, with a blank, so that the next letters start a word of their own.

## Raw pointer events pass behind an open popup: what reads them itself holds still while one is up

**Applies:** egui · **Seen on:** egui 0.38.1 · **Caught by:** a test that opens a menu over the content, clicks beside it, and checks that the content did nothing · **Recorded cases:** 1

egui's own widgets are covered by a popup's layer. Code that reads `ctx.input(|i| i.events ...)` is not: a video player
that gets every button and every move handed on, a canvas with its own drag. The press that closes the menu reaches it as
an ordinary click. Ask once a frame, before the events are handed on, whether a menu is up (`Popup::is_any_open`), and
hand on nothing then, the frame of the closing click included. A menu also remembers the item it was opened on and closes when
another takes its place (a slideshow's next picture, a video's end), or its "move to trash" acts on something nobody
clicked.

## A drag starts at `press_origin()`, and its last frame moves too

**Applies:** egui · **Seen on:** egui 0.38.1 · **Caught by:** a drag of a virtual pointer in few steps, its result compared with where the button went down and up · **Recorded cases:** 1

`drag_started()` comes only after the pointer has gone egui's click distance, so the pointer's place in that frame is
already past the corner the user pressed on. And in the frame of `drag_stopped()` the pointer can have moved once more,
while `dragged()` is false. Take the start from `ctx.input(|i| i.pointer.press_origin())` and run the same code for
`dragged() || drag_stopped()`. By hand the error is a few pixels and is taken for a shaky hand; a crop says it in numbers.
