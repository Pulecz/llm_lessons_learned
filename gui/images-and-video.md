# Desktop user interfaces: images and video

## A mode that moves on by itself asks what is shown: a slideshow's seconds are for pictures

**Applies:** general · **Recorded cases:** 1

A timer that advances the cursor (a slideshow, an auto-next, a kiosk loop) is usually written
while every item is a picture. When a new kind of item arrives (a video, an animation, a
document with pages), the timer keeps cutting it at the picture's seconds. Gate the timer, and
the progress bar it draws, on the kind of the current item, and let the item's own end move
on. mpv's `image-display-duration` already works this way: it applies to pictures only, and a
video plays to its end. When a media kind is added, every mode that moves the cursor by itself
gets a check with that kind in it, not only the keys.

## An embedded library may print past the host's log: run the plain tool beside the app first

**Applies:** general · **Recorded cases:** 1

A GUI that embeds a C library quiets it through the library's own switch (libmpv's
`terminal=no`, a log callback) and expects its stderr to stay clean. But the library can carry
a loader from another project whose log defaults to `fprintf(stderr)`, and that loader never
sees the host's switch. Before blaming the app's wiring (a callback lost, a second instance),
run the plain tool with the same quiet option beside the app: when the plain tool prints the
line too, the cause is in the library. Then skip only the probe that cannot succeed, using the
loader's own test (a `dlopen` of the same name); keep the default where the probe can succeed;
leave the user's config able to override; and tie the workaround's removal to the upstream
release. A headless check asserts the line is gone, and FAILs on the old binary first.

```rust
// The interops libmpv loads at start: skip CUDA's where its library cannot load.
fn hwdec_interop() -> &'static str {
    // SAFETY: a NUL-terminated name; the handle stays open on success, as libmpv opens it next
    let h = unsafe { libc::dlopen(c"libcuda.so.1".as_ptr(), libc::RTLD_LAZY | libc::RTLD_LOCAL) };
    if h.is_null() { "vaapi" } else { "auto" }
}
```

## Test media carries the metadata cameras write: a rotation flag took the grid down

**Applies:** general · **Caught by:** the session, with a contact sheet of a file its own new tool had turned; then a headless test that FAILed on the shipped build · **Recorded cases:** 1

A viewer's test set made by an encoder (testsrc, a generated gradient) is clean: no rotation
flag, no EXIF orientation, no odd colour tags. Real files are not: a phone writes a 90-degree
display-rotation flag on every portrait video and an EXIF orientation on most photos. Each
render path of the app (the GPU player, a software thumbnailer, a contact sheet) meets that
metadata on its own; one path handling it says nothing about the others. Put flagged copies in
the test set (one per value: 90, 180, 270 for video, orientations 2-8 for pictures), run every
path over them, and assert both "the process is still up" and "the frame stands the right way"
(a 90 frame is taller than wide). When a library path cannot handle the flag, ask it for the
raw frame and turn the pixels in your own code, which you can test.

```sh
# a flagged copy per value, without re-encoding (ffmpeg's flag is counter-clockwise)
for deg in 90 180 270; do
    ffmpeg -v error -n -display_rotation:v:0 $(( (360 - deg) % 360 )) -i clip.mkv -c copy rot$deg.mkv
done
```

## A stream-copy cut is checked by its frame count: ffmpeg's seek lands early on B-frame video

**Applies:** general · **Caught by:** a headless test that counted the cut's frames with ffprobe · **Recorded cases:** 1

A "fast" cut copies packets without re-encoding, so it must start on a keyframe, and the
usual recipe is `ffmpeg -ss A -i FILE -t D -c copy`. Its result is not where the docs suggest:
when the video has B-frames, ffmpeg moves an input seek 3/23 s earlier, so an A up to 0.13 s
after a keyframe starts the copy at the keyframe before that one, a whole keyframe interval
early (5-10 s in phone and screen recordings). Assert the cut by its content (frames by
`ffprobe -count_packets`, duration), with A placed right on a keyframe, on every codec the app
plays; a duration range wide enough to "allow the keyframe" hides the miss. To start on the
right keyframe: read its pts and dts from the packets (`-show_entries
packet=pts_time,dts_time,flags`), seek the input to just before its dts, drop what the seek
read before it with an output `-ss 0`, and give `-t` as B minus its pts (`-t` counts decode
times, which lag display times by the reorder delay). And read ffmpeg's stderr, not only its
status: with `-n` it refuses a taken name with "already exists. Exiting." and exit status 0.

```sh
# K = the last keyframe at or before A (pts 2.000, dts 1.967 here); B = 5
ffmpeg -n -ss 1.966 -i in.mkv -ss 0 -t 3.000 -map 0:v -map '0:a?' -c copy \
    -avoid_negative_ts make_zero out.mkv
```

## A filter that waits for its input's end needs the input bounded: a GIF palette read the whole video

**Applies:** general · **Recorded cases:** 1

Some filters give out nothing until their input ends: ffmpeg's `palettegen` (one palette for
the whole GIF), any two-pass analysis, a "normalize over the clip" step. An output option such
as ffmpeg's `-t D` trims what leaves the filter graph, after such a filter, so the filter keeps
pulling frames until the input itself ends: from A to the end of the file. The output still
has the right length, so a check of frames or duration passes; only the time and the result's
quality give it away, and only on a source much longer than the range. Bound the input
(`-ss A -t D -i FILE`, or a `trim` before the filter), and test on a clip whose rest differs
from the range: a palette taken from the range is close to it, one taken from everything is
not.

```sh
# BAD: palettegen waits for the input's end; -t trims only the output
ffmpeg -ss 2 -i in.mkv -t 3 -filter_complex '[0:v]split[a][b];[a]palettegen[p];[b][p]paletteuse' out.gif
# the range bounds the input
ffmpeg -ss 2 -t 3 -i in.mkv -filter_complex '[0:v]split[a][b];[a]palettegen[p];[b][p]paletteuse' out.gif
```

## A grown window is not a zoom: decide the full decode against the window's fit copy

**Applies:** general · **Caught by:** a headless timing of a key that runs a filter on the shown picture, then the app's own decode log · **Recorded cases:** 1

A viewer that decodes pictures at window size (decode-to-fit) needs a rule for when to fetch
the full picture: "the view needs more pixels than the texture holds". The texture lags one
decode behind every change of size. When the window grows, the old small texture is on screen
and the rule fires with no zoom at all, so the full picture is fetched and, unless something
shrinks it later, stays the entry: a picture of 70 MB where 10 would do, a smaller read-ahead,
and every filter on the shown picture runs on full resolution. Compare what the view needs with
what a fit copy for the CURRENT window would hold (the same bound the decoder uses), and let a
grown window ask for a bigger fit copy at once instead of waiting for the next list change.

## A part that needs a bigger copy than the cache keeps holds that copy itself

**Applies:** general · **Caught by:** a window test that counts the decodes of one picture larger than the cache keeps whole · **Recorded cases:** 1

A cache that keeps pictures at the window's size may drop a full copy as soon as it was handed out. A part
that needs the full pixels (a loupe, a pixel readout) and looks into the cache on each frame then asks
again on each frame, and decodes the file without an end. Such a part keeps a shared handle on the copy
while it is on, one picture at a time, and lets go when the picture, its file or the part itself goes. Never
"ask when it is not in the cache" from a draw function without that. The test uses a picture the cache
cannot keep whole and counts its decodes: one.

## A texture drawn into a rect lands on whole pixels: a fractional rect resamples it by a shift per column

**Applies:** general (any painter that draws a texture into a layout cell) · **Caught by:** a headless check that compared two tiles of one clip on screen, after the renderer's own output had been shown identical · **Recorded cases:** 2

A layout that splits an area into cells (a grid, a collage, compare panes) gives fractional
edges: 3440 px into two columns with a gap puts the second column at 1722.4. An app that makes a
cell's texture at the ROUNDED pixel size and then draws it into the FRACTIONAL rect has the
painter stretch it by a fraction and sample it off the texel centres: bilinear filtering softens
every cell a little, and by a different sub-pixel phase per column, so two cells of the same
picture differ at every edge. Flat areas match, which hides it from a mean or a spot check; and
a debug line that prints the rects rounded hides the cause. Snap each cell's rect to whole
PHYSICAL pixels (round `edge * pixels_per_point`, divide back) once, before both the texture's
size and the draw, so the texture is drawn 1:1. Whatever reports the rect (a verbose layout line,
a test hook) names that snapped rect, never the layout's rect rounded field by field: x, y, w and
h rounded apart can end a pixel short of the drawn edge.

```rust
// BAD: the texture is the rounded size, the draw is the fractional rect
let size = ((r.width() * ppp).round() as i32, (r.height() * ppp).round() as i32);
tex = video.frame(size);
painter.image(tex, r, uv, Color32::WHITE); // r.min.x = 1722.4: resampled, softened, column-dependent
```

The GOOD form snaps `r` first and uses the snapped rect for the size and the draw. It needs egui, so
no compiled block here. Test it the way it was found: the same source in two cells of one ROW (one
column hides it), compared on a screen grab clear of plates and outlines; when cells differ, ask
the renderer for its own output of each (libmpv: `screenshot-to-file ... window`) to tell the
renderer from the painter. A painter that dithers (eframe's `dithering`, on by default) still
leaves 1 level between two places on screen.

## An embedded player's bar is one switch for several uses: list them all before the host turns it off

**Applies:** general (libmpv's `osd-bar`; any engine whose on-screen display the host replaces) · **Recorded cases:** 1

A host that draws its own seekbar turns the player's bar off, so a seek does not show two. In mpv that is `osd-bar=no`,
and the same bar shows the volume, and every other option changed with a bar. The seek is fine, and a wheel turn now
gives words and no bar. Nothing fails: the part that was asked for works, and the tests written with it look at the seek.

Before the switch, list what draws through it (mpv: each binding whose command changes a number, `input-bindings` names
them), and give each use its place in the host's display or a sentence saying why it has none. Raise the host's display
from the input, not from the value's change: at 0 and at the top nothing changes, and the bar should come all the same. A
value set by a program over the socket raises nothing. The check is one line per use: do it, look for a bar, count that
there is exactly one.

The fix needs libmpv and a window, so no compiled block here.

## Several embedded players starting together can hang in a driver probe that fails: leave out a driver that cannot work

**Applies:** general (libmpv with several cores in one host; any library whose start probes drivers that set up and tear down process-wide state) · **Caught by:** 20 headless runs with a log per core, a miss's log against a hit's, then an arm with the suspect driver left out · **Recorded cases:** 1

A player program has one player per process, so its audio probe's set-up and tear-down never
overlap anything. mpv tries PipeWire first. Where no PipeWire server runs, the connect fails, and
its cleanup (`pw_context_destroy`, `pw_thread_loop_stop` / `_destroy`, `pw_deinit`, which tears
down state the whole process shares) runs while the next core of the same host is in its own
set-up. One core in about six never came back from it: no video, no frame, and a close that
never returned, so the host's quit hung too. The plain player on the same box never shows it,
and neither does a test of one core. Where the host can tell the driver cannot work, it leaves
it out before the start:
- ask the way the library itself looks (PipeWire's own `local-socket.c` rule: `PIPEWIRE_REMOTE`
  or `pipewire-0` in the first of `PIPEWIRE_RUNTIME_DIR`, `XDG_RUNTIME_DIR`, `USERPROFILE`, then
  `/run/pipewire`);
- connect rather than test that the file exists, since a crashed server leaves its socket file;
- set the list (`ao=`, mpv's own order without the driver, no trailing comma) before the config
  is read, so the user's own choice still wins;
- make a headless check wait for every player's first frame, not only its labels.

## An embedded player's position names the frame it queued: know which frame a render drew by construction

**Applies:** general (libmpv's render API; any player whose position is set before its frame reaches the renderer) · **Caught by:** a test that stored a rendered frame and compared it later, in a parallel run under load · **Recorded cases:** 1

A player's position property names the frame it has handed on, not the frame on screen: mpv
sets `time-pos` and then queues the frame, and the host's renderer can render once in between,
a redraw of the frame before (mpv asks for one whenever its on-screen messages change, as at a
pause). A host that reads the position beside each render and says "this render drew that
frame" is right almost always and one frame wrong under load. Nothing shows on screen: the next
pass draws the right frame. It shows the moment the host keeps or compares that picture. Know
the frame by construction instead: an exact seek's first new frame is its target, and each new
frame after it (the render API's next-frame flags: present, not a redraw, not a repeat) counts
on by one while the position and the drop counter agree. A redraw shows the frame already
known. Stop the count at the first disagreement instead of guessing past it.

## An embedded player's default bindings move with its releases: the host owns the ones its users rely on

**Applies:** general (libmpv; any embedded player or widget whose input the host passes through) · **Caught by:** reading the new release's default input.conf before the first run; the suite's right-click check would have failed · **Recorded cases:** 1

A host that hands the pointer to an embedded player as it is (mpv's `MBTN_RIGHT`, a wheel step)
inherits whatever the player's defaults bind it to, and the player changes them in a release
without touching the host. Nothing errors: the click still reaches the player and does the new
thing. Read the player's default bindings at each upgrade for every button and key the host
passes through. A binding that a mode of the host promises (a profile another program drives, a
habit the users have) is the host's to keep: send the player's command yourself on that button
and do not pass the button at all, neither press nor release, so the player never sees half a
click. Assert each pass-through binding by its effect, keyed on the player's own version
(`mpv-version`), so the upgrade fails a named check instead of a user.

## A picture that comes while the old one fades out goes over what is on screen: keep the fading layer at the alpha it reached

**Applies:** general · **Seen on:** egui 0.36.2 · **Caught by:** the rig's DIAG fade lines on a real album change, before the build shipped; the unit test had passed · **Recorded cases:** 1

A cross-fade keeps two layers: the old picture and the newest one fading in over it. "No picture"
is a state too: the newest layer is empty and the old one fades out under it. When a picture comes
while that fade-out runs, the usual step "the newest becomes the old" makes the empty layer the
old one, so the picture still on screen (nearly whole, a few milliseconds into its fade-out)
vanishes in one frame and the new one fades in from the bare background: a flash. The empty state
is common between two real ones (a playlist cleared and filled, a selection replaced, a file
reloaded). Keep the fading picture as the old layer and carry the alpha it had reached; draw it at
that alpha under the new one, so a picture that comes late in a fade-out goes over a faint old one,
not one snapped back to full.

```rust
// BAD: the newest layer becomes the old one, even when it is the empty fade-out layer
fn start(&mut self, tex: Option<TextureHandle>, now: f64) {
    self.old = self.shown.take().filter(|l| l.tex.is_some()); // the fading picture is lost
    self.shown = Some(Layer { tex, since: now });
}
```

No GOOD block: the fix is a `match` on the newest layer (a picture: it becomes the old one at
alpha 1; the empty layer: the old one stays and its alpha is multiplied by `1 - eased(t)` of the
fade-out), which needs the layer type around it.

## A self-heal that judges by the picture must tell the content from the fault: check the other path on the same frames before switching

**Applies:** general (a player that switches decoder, renderer or driver when the picture reads wrong; any self-repair keyed on what the output looks like) · **Seen on:** libmpv 0.42 with VA-API on radeonsi · **Recorded cases:** 1

A decoder that hands back black frames looks the same, row by row, as a video whose own frames
are black: a night scene, a fade-in, a film that opens on a black title card. A heal that reads
the picture and switches on "black twice" switches healthy players, for good, whenever the
content is dark at the moment it looks. A longer wait does not fix it, since an opening's black
has no bound and a broken decoder stays black just as long. What separates the two is the other
path on the same content:
- read black on the fast path: try the safe path and read again, only after it has settled;
- black there too: the black is the content's; go back to the fast path and stop watching until
  the next file;
- lit there: try the fast path once more; black again around the lit read is the fault, and only
  that verdict keeps the safe path;
- the verdict line is for users: what happened and what the player does now, no task or ticket id.

## A wide-colour picture turns the whole window wide: make the link before the window is on a screen, convert the host's own colours, leave the toolkit's marker colour alone

**Applies:** egui, general · **Seen on:** eframe 0.38.1 (glow), winit's Wayland backend, sway 1.12 with wlroots 0.20.3 (Vulkan) · **Recorded cases:** 2

A photo in Display P3 or Adobe RGB shows its own colours only when the compositor knows the window's colour space. A
toolkit that has no colour management does not stop this: a Wayland client can open an event queue of its own on the
toolkit's connection and speak `wp_color_manager_v1` for the toolkit's surface. Four rules come with it:

- **Ask before the window is on a screen.** sway (1.12) tells a surface what its screen is when the surface enters the
  output. A feedback object made later is told sRGB and never hears more.
- **The surface has one colour space.** The host's own colours are converted with the picture, on the finished shapes.
  A toolkit's marker colours are no colours: egui's `Color32::PLACEHOLDER` means "the text's fallback colour", and
  converted it is no longer recognised.
- **Tag only where it gains.** The compositor converts for the mode the screen is in, so the colours are right without
  asking; but 8 bits spread over BT.2020 are coarser, and a plain sRGB screen pays up to 6 levels for nothing.
- **P3's red lies a hair outside BT.2020.** A colour library that writes into a named space cuts it there; apply the
  profile's curves and matrix yourself, with values past 0..1 in between.

**HDR is the same window with PQ in place of gamma, and three rules more:**

- **White is a colour too.** PQ's 1.0 is 10,000 nits, so the host's white must become the code of SDR white (203 nits in
  sway: 148 of 255). A picture's tint is no colour: its white means "as it is".
- **See-through colours need two points.** The card mixes PQ codes, not gamma ones, so a half-black plate with its alpha
  kept is wrong. A colour and an alpha are two unknowns: solve them over black and over a middle grey.
- **The compositor may not know the peak.** sway 1.12 says 10,000 nits for every HDR screen, so tone-mapping to what it
  says squeezes nothing. Say so in the manual and leave the peak to the user.

## A foreign renderer in the host's OpenGL context gets the state its header asks for, before every call

**Applies:** egui, general (libmpv's render API, or any library that draws in the toolkit's own context) · **Seen on:** eframe 0.38.1 (glow), libmpv 0.42.0, mesa 26.3.3 radeonsi · **Caught by:** a test that compares every row of the screen with the clip's known pixels, over 20 cold starts · **Recorded cases:** 2

OpenGL's state is one switchboard for the whole context. egui switches `GL_BLEND` on and leaves it on; libmpv's
`render_gl.h` ("OpenGL state") asks for blending and the scissor test off. Read that paragraph of the library's header
before the first draw, and set what it lists in one function called before the renderer is created and before every
render. The toolkit sets its own state again before it paints (egui does); check that yours does.

The fault hides well. With blending on, an opaque pass still covers what was there, so the picture looks right, until a
float texture's fresh memory holds a NaN: 0 times NaN is NaN, the pixel is black, and each later frame mixes it in
again. So it needs memory something else just used (a resize, a closed video, a photo), comes and goes with order and
load, and goes away with other formats, other decoders or kept textures. All of that reads as "the driver".
