# Desktop user interfaces: frame pacing

## Judge a GUI's cost from a release build and a per-factor bench

**Applies:** general · **Caught by:** a per-factor bench: one window, a switch per piece of UI, CPU from `/proc/<pid>/stat` over a fixed window at a fixed frame rate, the build named in every row · **Recorded cases:** 2

Never judge a GUI framework's cost from a debug build: immediate-mode toolkits and their
renderers lean on inlining and generics, and an unoptimized build of the same app ran 5.4 times
slower per frame. Measure `--release`, and before blaming a piece, bench each piece switched on
alone. In dev builds optimize the dependencies so `cargo run` stays usable. The same goes for
weighing two frameworks: compare release binaries, count crates in the lock file (never cargo's
"Compiling N/M" progress counter), and bench on a machine that is building nothing.

```bash
# Crates in the dependency graph: count the lock file, not cargo's progress counter.
grep -c '^\[\[package\]\]' Cargo.lock
```

```toml
# Cargo.toml: dependencies optimized in dev builds, the project's own crates not;
# judge performance only from `--release`.
[profile.dev.package."*"]
opt-level = 2
```

## Measure a Vulkan app with the box's implicit layers off: each manifest names its own switch

**Applies:** general (Vulkan on Linux) · **Caught by:** a bench test that asserts the app drew (its GPU time above zero), with the app's stderr kept · **Recorded cases:** 1

An implicit Vulkan layer loads into every Vulkan program unasked: its manifest in
`/usr/share/vulkan/implicit_layer.d/` (or `/etc/vulkan`, `~/.local/share/vulkan`) says so. A
frame-generation layer picks programs by executable name and replaces their swapchain, so a
benched GUI measures the layer, or nothing when the layer fails. Before a run, list the box's
manifests and turn each layer off by the variable under its `disable_environment`, read from the
manifest on that box, never remembered: lsfg-vk renamed its switch at 2.0.0. The loader's
`VK_LOADER_LAYERS_DISABLE=~implicit~` turns them all off at once, and with them Mesa's
`VK_LAYER_MESA_device_select`, the layer that reads `MESA_VK_DEVICE_SELECT`; keep
that one when a run picks its GPU by that variable.

```bash
# every implicit layer on this box and the variable that turns it off
for f in /usr/share/vulkan/implicit_layer.d/*.json /etc/vulkan/implicit_layer.d/*.json; do
    [ -e "$f" ] || continue
    printf '%s: ' "$(basename "$f")"
    grep -A2 '"disable_environment"' "$f" | grep -o '"[A-Za-z_0-9]*": *"[^"]*"' | head -1
done
```

## A frame interval on a paced window measures the display: time the work inside the frame

**Applies:** egui, desktop · **Seen on:** eframe 0.36.1, egui-wgpu 0.36.1, wgpu 30.0.1, winit 0.30.13 · **Caught by:** the interval compared with 1000 ms divided by the output's refresh rate; a timer around the work inside the frame callback · **Recorded cases:** 2

The time between two frame callbacks includes the wait for the display. On a window the
compositor paces (every present mode on native Wayland) it is the refresh period, whatever the
frame costs. Time the work inside the callback and keep its p99 and worst frame, or free-run
the window (XWayland with `AutoNoVsync`, `Immediate` or `Mailbox`) so the interval becomes the
cost. Write the backend, present mode and run batch next to every number.

```rust
use std::collections::VecDeque;
use std::time::{Duration, Instant};

/// The work of the last `cap` frames, timed inside the frame callback. The interval
/// between two callbacks includes the wait for the display: on a compositor-paced
/// window it is the refresh period, whatever the work costs.
pub struct FrameWork {
    cap: usize,
    samples: VecDeque<Duration>,
}

impl FrameWork {
    pub fn new(cap: usize) -> Self {
        Self { cap: cap.max(1), samples: VecDeque::with_capacity(cap.max(1)) }
    }

    /// Runs one frame's work and records how long it took.
    pub fn time<T>(&mut self, work: impl FnOnce() -> T) -> T {
        let start = Instant::now();
        let out = work();
        if self.samples.len() == self.cap {
            self.samples.pop_front();
        }
        self.samples.push_back(start.elapsed());
        out
    }

    /// Mean, p99 and worst frame of the recorded work; `None` before the first frame.
    pub fn summary(&self) -> Option<(Duration, Duration, Duration)> {
        let mut sorted: Vec<Duration> = self.samples.iter().copied().collect();
        sorted.sort_unstable();
        let worst = *sorted.last()?;
        let mean = sorted.iter().sum::<Duration>() / u32::try_from(sorted.len()).ok()?;
        let p99 = sorted[(sorted.len() - 1) * 99 / 100];
        Some((mean, p99, worst))
    }
}
```

## A wake is for news: a source that delivers nothing must not repaint

**Applies:** general · **Caught by:** CPU while paused beside other players (a benchmark row); a per-second count of what asked for each frame · **Recorded cases:** 2

A GUI that repaints on data repaints as often as its source publishes. A source that keeps
delivering "nothing" (chunks of digital silence from a paused stream, a state equal to the last
one) must publish nothing, or a paused window repaints at the data rate. Decide at the source
what is news; let the last change (a fade, a final frame) go out once, then stop. Not
publishing is not sleeping: while nothing can be news (playback paused), switch the source off
and drop any timer that re-arms with nothing to do, or the process still wakes per chunk.

```rust
/// -100 dBFS as a linear amplitude: a chunk with no sample above it is digital silence.
const SILENCE: f32 = 1e-5;

/// Whether an audio chunk is news for the display. A paused player behind a tap that
/// keeps running delivers chunks of zeros; counting them as data repaints a paused
/// window at the data rate.
pub fn is_news(chunk: &[f32]) -> bool {
    chunk.iter().any(|s| s.abs() > SILENCE)
}
```

## What a frame shows while it waits asks for the frame it waits for

**Applies:** general · **Recorded cases:** 4

A reactive GUI draws when something asks: input, a timer, a callback. A frame that draws a
"loading" placeholder for work that starts in the NEXT frame (a load step that runs early in
the frame, a mode that moves the cursor later in the same frame) has to ask for that next frame
itself; the work's own completion callback only fires once the work has started. Whoever draws
the placeholder asks, with a guard so an error placeholder does not spin. The same holds for
state the frame derives from a worker's result: a worker that publishes a result twice (a
full-size copy, then a smaller one) wakes the window for EACH publish, or what the frame works
out from the second (a cache budget, a read-ahead width) stays as the first left it until input.
A check of "it happens by itself" sends nothing to the window while it waits: any request over
a control socket, a key or a pointer move wakes the window and hides exactly this bug. In an
immediate-mode GUI a click is read after its widget was drawn, so what the click changes (a
button's armed label) is the next frame's: the handler asks for it. Frames nobody asked for
(a hover tooltip fading in while the pointer rests) cover a missing request, and a check that
shoots at the first changed pixel shoots the click's own frame: settle the hover first, then
wait for the change itself, and run the check on the old build before calling it a bug.

## Animate while visible, not while focused

**Applies:** desktop · **Caught by:** the window on a second monitor while typing in another; its CPU with the window on a workspace nobody shows · **Recorded cases:** 1

Gate a live view on whether anyone can see it, not on focus: an unfocused window on a second
monitor is still watched. On native Wayland an occluded or minimized window gets no frame
callback and draws nothing, so animating while unfocused costs nothing when nobody can see it.
Offer freezing as an option, not as the default.

## A loop paced by something else never waits on its window's frame callback

**Applies:** desktop, egui · **Seen on:** EGL on Mesa, sway, an OpenXR player with a Wayland preview window; eframe 0.36.2 + egui-wgpu 0.36.2, winit 0.30.13 · **Recorded cases:** 2

On Wayland, `eglSwapBuffers` at the default swap interval 1 blocks until the compositor's frame
callback for the previous frame, and a hidden window (another workspace, a fullscreen window over
it) gets none, so the call does not return. That is right for a loop its window paces and wrong
for one paced by something else: an XR runtime's `xrWaitFrame`, an audio clock, a stream. There a
secondary window (a preview, a mirror) calls `eglSwapInterval(display, 0)` once after
`eglMakeCurrent`, or skips the swap while hidden, and the real clock paces the loop. The check is
the hidden window: hide it and watch the other output keep moving.

In eframe the gate sits before the frame, not in the swap: egui-wgpu calls winit's
`pre_present_notify` before every present, and on Wayland winit then delivers `RedrawRequested`
only on the next frame callback, so a hidden window runs no frame at all; eframe's own path for
invisible windows never fires there, because winit on Wayland reports visible and minimized as
unknown. Anything done in `ui()` or `logic()` stops while hidden: answering a control socket,
draining a queue other programs wait on. egui's glow renderer makes no such call and keeps
running frames on request. Serve such requests off the window thread, or keep that work on glow.

## A display faster than its data interpolates between received frames

**Applies:** general · **Caught by:** a falling meter watched at a high display rate; frames drawn per second against data frames per second · **Recorded cases:** 1

A display that draws faster than its data repeats each data frame, so motion steps at the data
rate however high the frame rate is set. Draw between two frames already received (a short
delay buffer holds the next one) along the source's own curve, so each frame's value is still
hit exactly; never draw a rise before its frame arrives, so an attack stays instant.

```rust
/// A bar drawn a fraction `t` (0..1) of the way from one analyzer frame (`old`) to the
/// next (`new`), both already received. The analyzer falls by `new = target + (old -
/// target) * k` per frame, so a fall follows that curve for a fraction of a frame and
/// hits each frame's value exactly; a rise is never drawn before its frame arrives.
pub fn bar_between(old: f32, new: f32, k: f32, t: f32) -> f32 {
    if new >= old || !(0.0..1.0).contains(&k) {
        return if t >= 1.0 { new } else { old };
    }
    let target = (new - old * k) / (1.0 - k);
    target + (old - target) * k.powf(t.clamp(0.0, 1.0))
}

#[cfg(test)]
mod tests {
    #[test]
    fn a_fall_meets_both_frames_and_a_rise_waits() {
        let (old, new, k) = (1.0_f32, 0.8, 0.8);
        assert!((super::bar_between(old, new, k, 0.0) - old).abs() < 1e-6);
        assert!((super::bar_between(old, new, k, 1.0) - new).abs() < 1e-6);
        let mid = super::bar_between(old, new, k, 0.5);
        assert!(mid < old && mid > new);
        assert!((super::bar_between(0.2, 0.9, k, 0.5) - 0.2).abs() < 1e-6, "a rise is not drawn early");
    }
}
```

## A benchmark step is named after what it checked happened, not after the keys it sent

**Applies:** general · **Caught by:** a variant that had to cost more measuring the same (smooth scrolling on and off), then the arithmetic: 61 key repeats against 66 visible rows · **Recorded cases:** 1

A scripted GUI benchmark sends input and reads CPU, and the label in its results says what the
input was meant to cause. Check that it happened before the label goes into a finding: for a
scroll, compare the rows near the top before and after (they move only when the list scrolls);
for a frame, count the presents. Size each step from the window it runs in: a held key repeats
about 25 times a second after its delay, so a 3 s hold moves a cursor about 61 rows, and a list
that shows more rows than that never scrolls.

```python
# A scroll step checks that the list scrolled: rows near the top move only then.
from PIL import Image, ImageChops


def top_rows_changed(before, after, top=0.08, bottom=0.35):
    a, b = Image.open(before).convert("RGB"), Image.open(after).convert("RGB")
    w, h = a.size
    box = (0, int(h * top), w, int(h * bottom))
    return ImageChops.difference(a.crop(box), b.crop(box)).getbbox() is not None
```

## A held key's rate is the toolkit's timer: count the repeats a redrawing window gets on a real screen

**Applies:** egui, desktop · **Seen on:** eframe 0.36.2, winit 0.30.13, calloop 0.13.0; the same `ToDuration(gap)` on winit master · **Caught by:** per-frame lines (key presses and repeats per drawn frame) on three boxes' own screens, after two fleet runs had only the outcome (pictures shown per second) · **Recorded cases:** 1

On Wayland the compositor only sends the repeat rate and delay; the client repeats a held key
itself, on a timer in its event loop. winit 0.30 (and master, as of 2026-11) reschedules that
timer with calloop's `TimeoutAction::ToDuration(gap)`, which counts from the moment the timer
was served, not from its deadline. A window that redraws every frame serves its timers about
once a refresh, so each repeat lands on the first frame after `gap` and the slip starts the next
interval: at sway's default 25 a second (40 ms), one repeat per three refreshes, 50 ms at 60 Hz,
52 ms at 57.7 Hz, about 20 % fewer than the desktop's rate. A headless compositor with no vsync
hides it. So a held-key feature (a riffle, a scroll) is measured on a real refreshing screen with
the repeats counted per frame, and its expected rate is computed from the frame period, not
from `repeat_info`. Fix it upstream (`ToInstant(deadline + gap)`), not with a private repeat
clock: the toolkit keeps the compositor's rate private, so an own clock needs a second setting.

```python
# Held-key check from per-frame lines: what the app got against what the rate implies.
import statistics


def repeat_spacing_ms(frames):
    """frames: (t_ms, events) per drawn frame, in order; median ms between frames with an event."""
    times = [t for t, n in frames if n > 0]
    gaps = [b - a for a, b in zip(times, times[1:])]
    return statistics.median(gaps) if gaps else None


def events_lost(frames, hold_ms, delay_ms, gap_ms):
    """The press plus the repeats the compositor's rate implies, minus the events the app got."""
    implied = 1 + max(0, int((hold_ms - delay_ms) // gap_ms))
    return implied - sum(n for _, n in frames)
```
