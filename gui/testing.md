# Desktop user interfaces: testing

## Click with one virtual pointer for the whole test: a pointer made per call loses its events

**Applies:** desktop · **Caught by:** a click whose effect the test checks (the app's own log line for the command it ran), never only that the click tool exited 0 · **Recorded cases:** 2

On a wlroots compositor (sway), make one `zwlr_virtual_pointer_v1` before the app's window
maps, keep it for the whole test, move it with absolute motion, and destroy it at the end. A
tool that makes a new virtual pointer per call (`wlrctl pointer`) adds the seat's pointer
capability, sends its events and destroys the device on exit; the app binds `wl_pointer` only
after the capability arrives, and by then the events are gone.
The same holds for keyboards: a tool that makes a virtual keyboard per call (`wtype`) sends a
keymap holding only the keys it types, and an app that reads the keymap once misreads every
later key. Make one keyboard, with a full keymap, before the app starts.

## A screen-capture probe loads the compositor: pause it from each launch until the window maps

**Applies:** desktop · **Caught by:** the app's own start timers with the probe running and with it paused · **Recorded cases:** 1

A test that times pictures by capturing the screen in a loop (one `grim` per sample) keeps the
compositor busy, and a Vulkan app's start waits on the compositor. Pause the probe from each
launch until the window maps (a window shows no pixels before), and while idle numbers are
taken; resume for the frames being timed.

## A GUI test's private session bus gets a config with no service directories: the session config starts the accessibility bus

**Applies:** egui, desktop · **Seen on:** egui 0.36.2 (accesskit 0.24.1, accesskit_unix 0.21.1, atspi 0.29.0), dbus 1.16.2, at-spi2-core 2.62.1 · **Caught by:** a check after the suite that every process on the test's bus was started by the test · **Recorded cases:** 1

A private bus for a GUI test made with `dbus-daemon --session` and its own address still reads
the system's `session.conf`, which lists the standard session service directories: any name a
client asks for that has a `.service` file there is started on demand. An egui app asks for
`org.a11y.Bus` when its window opens (AccessKit's AT-SPI adapter), so the test's bus starts
`at-spi-bus-launcher` and whatever that pulls in: processes the test did not start, with the same
names as the user's own. Give the private bus a config file instead: `<type>session</type>`, the
listen address, a permissive policy, and no `<servicedir>` or `<standard_session_servicedirs/>`.
A name nobody owns then fails at once with `ServiceUnknown`, the app runs without the
accessibility bus, and every process on the bus is the test's. The socket goes into a fresh
`mktemp -d` folder for each run: a fixed name in `/tmp` can be made first by another user, who then
owns the folder and can swap the socket. Keep the `unix:dir=` short: a socket path longer than
`sun_path` (108 bytes) fails with `Socket name too long`.

```bash
# new for each run, mode 700, short; remove it after the run. Without the exit a failed mktemp goes on with /bus.conf
dir=$(mktemp -d /tmp/bus.XXXXXX) || exit 1
cat > "$dir/bus.conf" <<EOF
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:dir=$dir</listen>
  <auth>EXTERNAL</auth>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
EOF
dbus-daemon --config-file="$dir/bus.conf" --nofork --print-address=1
```

The last line runs until it is killed: start it in the background, record its pid, and hand the
printed address to the app as `DBUS_SESSION_BUS_ADDRESS`. Run on dbus 1.16.6 with a second user:
in a fixed folder which that user had made first, the bus started and they could move its socket
away; in the fresh one they were refused.

## A settle probe holds a picture longer than any animation on the way, and its crops are read

**Applies:** desktop · **Seen on:** audacious 4.6.2, Euphonica 0.99.8, strawberry 1.2.31, Quod Libet 4.7.1, a headless sway rig (bench_kit's grim `RegionProbe`) · **Caught by:** the probe's own before/after crops and its change timeline · **Recorded cases:** 2

A test that times "the screen shows the new state" by capturing one region until it stops
changing stops too early when "stops" means a few equal frames. Players pass through pictures on
their way to the new state, each held for a few frames: a fade's steps, a one-pixel nudge of the
old text before the new text, a glow that pulses after the change. Each looks settled for a
handful of samples. Hold the picture for a span longer than any such step (here 1 s); the number
is still the first sample of the picture that then holds, so the hold costs only waiting. Save
the region before and after and a list of every change with its time, and read them by eye on
the first runs: a number with an after-picture that still shows the old state, or both states at
once, is wrong whatever it says. An animation that never ends (a visualizer, a glow) is turned
off in the program's own config, the way a visualizer is. Take the program's largest window, not
the first in the compositor's tree: a dialog can come first.

```python
# BAD: five equal samples (about 80 ms at a 16 ms capture period) count as settled
def settled(samples, hold=5):
    run = 1
    for a, b in zip(samples, samples[1:]):
        run = run + 1 if same(a, b) else 1
        if run >= hold:
            return b
```

## A pixel check of a zoom or pan places edges, never compares colours on flat areas; prove it fails on a wrong state

**Applies:** general · **Caught by:** a flaky run, then the check's own grabs · **Recorded cases:** 2

A test that says "the picture is zoomed 2x about this point" by comparing the mean colour of
small patches at mapped points passes for a wrong zoom whenever the picture is mostly flat
colour areas (test cards, synthetic clips): a patch in the middle of a bar matches at any nearby
scale. Such a check then also passes a grab taken before the new state reached the screen, so a
later check that builds on that grab compares against a stale picture and fails "at random".
Place what moves instead: find the strong edges (a luma step) along a few rows and columns of
the transformed grab, map each back through the expected zoom and pan, and require an edge of
the reference grab within a few pixels there. Then run the same grab against a deliberately wrong
state (the zoom 0.2 off) and require it to FAIL: a check that cannot tell the two apart proves
nothing. Wait on the picture reaching that state (the edge check passing), never on a sleep.
A check that claims several marks at once (lines and labels, a frame and its fill) counts each
kind apart, each with its own minimum: one pooled count passes when the classifier misses a whole
kind, and the wrong state to try is that kind still drawn.

## A repeat series stops when two runs agree, and a replay holds only at the keys its check reads

**Applies:** general · **Recorded cases:** 1

A bug report that names a route ("after the next page, that video broke") gets replayed headless to
reproduce it, and the replay's run count and its waits are fixed in the plan before anyone knows the
bug's nature. Once the first two runs agree exactly (the same cells, the same counts), the bug is
deterministic on that rig: further runs measure nothing, so the series stops there. Each further
run must decide something: a lever, an arm, a build. A replay that holds a fixed time after
every key, so that it can grab the screen, costs that hold times the route's length. But the bug
comes at one key, and the others need no grab. Wait at each key for the events the next key depends
on (its layout line, its new cores' first frames, their first sample line). Hold and grab only at the
keys the check reads, and wait there on the condition itself (every cell lit, up to a bound), never
on a sleep.

## A click at a place the app logged is read at the window's final size, with the widget shown

**Applies:** general · **Caught by:** a click that lands on nothing in a test that reads widget places from the app's own verbose lines · **Recorded cases:** 3

A test that clicks where the app said a widget is (`bar NAME at x,y,w,h`) reads that place only
after the window has its final size, and with the widget on screen: a window manager often sizes
a new window after its first frames, and a widget that hides (a bar that goes after a few
seconds, a row shown on hover) prints nothing while hidden, so its last line can be the first
size's. Wait for the window's size (the compositor's tree, the workspace's size for a lone tiled
window), show the widget the way a user does (the pointer into its strip), let a frame or two
print, then read the place.

## A click point kept as a fraction of the window holds only at the size it was set on: pin the rig's screen

**Applies:** desktop · **Seen on:** Euphonica 0.99.8 (GTK 4.24, libadwaita 1.10), a headless sway rig (bench_kit 0.2.55) on two boxes · **Caught by:** the run's full-screen shot after the miss · **Recorded cases:** 1

A test that drives another program by clicking at fractions of its window (`queue_click=(0.02,
0.332)`) is right only for windows of the size it was set on. A sidebar, a header bar and a list
row keep their pixel sizes when the window grows, so the same fraction lands on another item, or on
nothing, in a taller window. A rig that sizes its screen from the box it runs on (the box's own
monitor, the desktop's bar) gives each box a different window, and a run on a second box misses
quietly: no error, only a view that never changes. Pin the screen the points were set on (mode and
the bar's reserved pixels) in every job that uses them, log the window area the compositor gives,
and keep a full shot of every miss: a "never settled" note alone does not say the click opened the
wrong view.

```python
# BAD: the click point's fraction assumes a 1440-high window; the rig copies each box's own panel
rig.up(gui=True)                       # box A: 2560x1600, box B: 3440x1440 less a 24 px bar
pointer.click(rect.x + 0.02 * rect.w, rect.y + 0.332 * rect.h)
```

## A synthetic modifier-click holds the modifier until the click's frame is drawn

**Applies:** desktop · **Caught by:** a check on what only the modifier selects (the row between the two clicks of a range), never only the clicked row · **Recorded cases:** 1

An immediate-mode GUI (egui and its kin) reads a click's modifiers from the frame's input
state (`ui.input(|i| i.modifiers)`), not from the button event. A test that holds Shift on a
virtual keyboard, clicks with a virtual pointer and releases Shift at once sends the button's
release and Shift's release about a millisecond apart. Both reach the app in one frame's batch,
and that frame sees no Shift: the shift-click is a plain click. A hand holds the modifier past
the frame. Keep it down until the window shows the click's effect (a shot that changed where
only the modifier can change it), then release it. A fixed sleep before the release stands in
for that event and is no fix.

## A key-to-draw time runs from the press: a synthetic tap's hold is not the app's time

**Applies:** general · **Caught by:** every press of a run reading the same time, the length of the driver's key hold · **Recorded cases:** 1

A virtual keyboard's tap is a press, a hold, then a release (bench_kit's `tap(name,
hold=0.02)`). An app acts on the press, and a frame drawn inside the hold is already logged when
the tap returns. A check that starts its clock before the tap and starts reading the app's log
after it therefore measures the hold whenever the app is faster than the hold. Tap with no hold
(press and release in one batch) when the time is what the check reports, or watch for the line
from a second thread while the key is held. A run whose presses all read the same time, the hold's
length to a few tenths of a millisecond, is the sign.

```python
# BAD: the clock spans the 20 ms hold; the line was printed inside it
t0 = time.monotonic()
kbd.tap("Down")                       # press, sleep 20 ms, release
rig.wait_for(lambda: drawn(log, k), 5, 0.002)
ms = (time.monotonic() - t0) * 1000   # 20.2-20.4 ms on every press
```

## A pixel check takes the colours it looks for from the build it tests, never from a copy of its own

**Applies:** general · **Caught by:** the check itself, failing a correct screen · **Recorded cases:** 1

A check that finds a widget by its colour (a loading gradient, a selection band, a warning plate)
holds those colours somewhere. When it holds its own copy of the app's constant, the first refactor
that moves the colour (a palette folded into tokens, a theme retuned) leaves the copy behind: the check
then fails a screen that is right, and the failure reads like the widget's own regression. Take the
colours from the build under test: its source at that build's tag, a diagnostic line the app prints, or
a table per version that the refactor's own commit extends. Learn the build's version without running
it where running is not allowed (its bytes carry it: a User-Agent, a version string). And a change that
moves a colour greps the checks for the old value in the same commit.

```python
# BAD: the check's own copy of the app's constant; a token fold moved the app's value, not this one.
TOP = (38, 41, 51)  # style::GRID_LOADING_TOP
```

```python
import re
from pathlib import Path

# The app's GRID_LOADING_TOP by the first version that drew it; the refactor that moves it adds a row.
TOPS = {(0, 5, 0): (38, 41, 51), (0, 5, 183): (28, 30, 38)}


def version_of(binary: Path) -> tuple[int, ...]:
    """The version the build carries in its bytes (here its HTTP User-Agent), read without running it."""
    m = re.search(rb"app/(\d+)\.(\d+)\.(\d+) ", binary.read_bytes())
    if m is None:
        raise SystemExit(f"no version in {binary}")
    return tuple(int(g) for g in m.groups())


def loading_top(binary: Path) -> tuple[int, int, int]:
    v = version_of(binary)
    return TOPS[max(k for k in TOPS if k <= v)]
```

## A control is pressed in the default config first: a check that sets the mode where it works proves nothing for the default

**Applies:** general · **Caught by:** a suite check that presses the control with no setting named, and fails when the press changes nothing · **Recorded cases:** 1

Every button's suite check runs once with the settings a new user has, before any variant. A
part that sets an option to make its check easy says so, and another part covers the default.
A control that would do nothing in the state on screen is not drawn, is drawn disabled, or gets
a meaning there: a click that changes nothing reads as broken. A toggle's click flips what its
icon shows (a speaker mutes, a crossed speaker unmutes); a second meaning ("give this tile the
sound") applies only where the icon's own meaning cannot.

## A layout check runs on a build with the package's features: words in place of icons change every width

**Applies:** general · **Caught by:** the same check run once on the packaged binary before the release · **Recorded cases:** 1

A test build that leaves out a feature that draws (an icon font, a theme, a bundled typeface) lays the same
controls out at other widths. A check of what fits, what is cut or what goes to an overflow list then holds
on that build and fails on the package, or the other way round. Give the test build the package's drawing
features; where it cannot have them, size the check so that it holds for both, and run it on both.

## Two windows are placed one after the other: floating the first makes the compositor stretch the second

**Applies:** desktop · **Seen on:** sway 1.12, eframe 0.38.1 · **Caught by:** a check at the END of the run that every window still has its place · **Recorded cases:** 2

A script that opens two windows and gives each half the screen (`floating enable, resize set, move position`)
races with the tiling. While both are tiled, floating the first makes sway stretch the second over the
whole screen; the second's own resize arrives while it still draws for the stretch, and sway takes a
floating window's late frame as its new size. Reading the width back right after the resize is not
enough: the late frame can come after the reading. Start and place the first window, then start the
second: nothing retiles a window that is being placed. Wait for the program's own first frame before each.

## A command is checked by what the next key would hit: the selection it leaves, seen in the real window

**Applies:** general · **Caught by:** a check that reads the selection after the command and compares it with the objects it changed · **Recorded cases:** 1

A check of a command compares the result and stops there. The user goes on: the next key acts on whatever the command left
selected. After a command that works on some of the objects, exactly those are selected, and the check says so. One picture of
the real window after the command shows what no check of the data was asked.

## A wait that runs out says so, also when the check after it passes

**Applies:** general · **Caught by:** a note printed by the wait helper itself · **Recorded cases:** 1

A UI suite waits for a line or a value for at most N seconds, then goes on, and the next check decides. If that one looks
at something else it passes, and nobody learns that the wait never saw what it waited for. The suite is only slow. Let
the helper print the caller's file and line for every wait of a second or more that ran out. A check that something does NOT
happen has to run its time out: give it a call of its own (`never(pred, secs, why)`), so that the note stays a fault.

## A test that closes a winit program on Windows waits for its title first: the first window of the process is not the app's

**Applies:** winit, Windows · **Seen on:** winit 0.30.13 (eframe 0.38.1), Windows 11 26300 · **Caught by:** a test: the program hung at quit · **Recorded cases:** 1

A test script starts the program, takes the process's main window and asks it to close (`Process.CloseMainWindow`, `WM_CLOSE`).
winit makes a window of its own before the app's: "Winit Thread Event Target", which takes the event loop's messages. It has
no title and no size, but it is marked visible, since it has to get `WM_PAINT`. Right after a start it is the only window of the
process, so Windows calls it the main one. Closing it takes the event loop's messages away: the app's window stays, drawn once,
and never reacts again. It looks like a freeze in the app. Wait for a window whose title is the app's, look the handle up anew
(`Process.Refresh()`) before the close, and only then ask.
