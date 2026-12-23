# Web pages: media

## Only the playing video and the next hold a src: every other video with one keeps a connection to the host

**Applies:** html, dom · **Recorded cases:** 2

A browser opens at most six connections to one host over HTTP/1.1 (Firefox's
`network.http.max-persistent-connections-per-server`, and Chromium's fixed limit). A `<video>`
with a `src` holds one of them while it downloads: a paused video, a video scrolled out of sight
and a video with `preload="auto"` or `"metadata"` all keep reading a big file. Once six do, the
next video's request waits for one of them to finish, and the video the person just scrolled to
shows its poster and never starts; the page's other requests can wait behind them too. A small
file finishes downloading in a moment and frees its connection, so a page tested on short clips,
or on a folder of small files, looks fine.

Give a `src` only to the video that plays and the one after it; keep the others' address in a
`data-src`, and show their poster meanwhile. Taking a video's stream away is two steps:
`removeAttribute("src")`, then `load()`. Without the `load()` the element keeps its request open.

A probe in headless Firefox 159.0.1 (eight such videos on a localhost page, each answer 4 MB of a
real WebM sent at about 40 KB/s): six answers opened at 0.6 s and the seventh and eighth waited, in
3 runs of 3. Taking the `src` from six of them at 7 s, with `load()`, started the other two at 7.6 s;
without `load()` (1 run) the two never started before the probe ended at 14 s. A `fetch` sent at 3 s
waited until 7.6 s in 2 runs of 3 and got through at once in the third.

```html
<!-- BAD: every video in the window streams, paused or not -->
<video src="/blob/a" preload="auto" poster="/thumb/a"></video>
<video src="/blob/b" preload="auto" poster="/thumb/b"></video>
<video src="/blob/c" preload="metadata" poster="/thumb/c"></video>
```

```ts
/** Which items of the feed hold a stream: the current one and the next. */
export function srcOf(i: number, cur: number): boolean {
  return i === cur || i === cur + 1;
}

/** How much each item preloads: the current all of it, the next its first bytes. */
export function preloadOf(i: number, cur: number): "auto" | "metadata" | "none" {
  return i === cur ? "auto" : i === cur + 1 ? "metadata" : "none";
}

/** Give or take a video's stream; its address waits in data-src meanwhile. */
export function applyVideo(v: HTMLVideoElement, i: number, cur: number): void {
  const want = v.dataset.src ?? "";
  v.preload = preloadOf(i, cur);
  if (srcOf(i, cur)) {
    if (v.getAttribute("src") !== want) v.src = want;
  } else if (v.hasAttribute("src")) {
    v.removeAttribute("src");
    v.load(); // closes the request; the poster shows again
  }
}
```

## A failed picture hidden with visibility takes no click: hide it with opacity

**Applies:** css, playwright, chromium · **Seen on:** playwright-go v0.6201.1, Chromium 151.0.7922.34; Firefox not run · **Caught by:** a browser test that clicks a card whose picture failed to load · **Recorded cases:** 1

`visibility: hidden` keeps an element's box but takes it out of hit testing: a click on that spot goes to the
element underneath, and a test driver that clicks the element itself waits for it to become visible and times
out. When a picture that failed to load is hidden so a mark can show in its place (no broken-image drawing),
`opacity: 0` draws nothing the same way and keeps the picture in place and clickable. A mark laid over it takes
`pointer-events: none`, so the click still reaches the picture.

```css
/* BAD: the card's picture leaves hit testing; a click on it misses */
.cell.no-poster > img { visibility: hidden; }
```

```css
/* Draws nothing and stays clickable; the mark over it lets clicks through. */
.cell.no-poster > img { opacity: 0; }
.noposter-mark { position: absolute; inset: 0; pointer-events: none; }
```

## A failed picture's ::before and ::after draw in Firefox only when its alt is not empty

**Applies:** css, firefox, chromium · **Seen on:** Firefox 161.0.1, Chromium 158.0.8127.107 · **Caught by:** a headless Firefox screenshot of the built page · **Recorded cases:** 1

Both engines draw an img's `::before` and `::after` once its picture fails to load, so a stand-in can take a
missing picture's place without a script. Firefox draws them only when the img's `alt` is not empty: with
`alt=""` it draws nothing but a thin frame, and the stand-in never shows. Chromium draws them either way, so a
gate that runs Chromium alone passes. Give the picture a short alt, hide its text with `color: transparent`, test
that every such img carries one, and look at the page in Firefox.

```html
<!-- BAD: Firefox draws no ::before or ::after for this img when its picture fails -->
<a class="cover" href="#a"><img src="missing-1.jpg" alt=""></a>
```

```css
/* The img carries alt="Cover"; its text stays hidden, the stand-in draws in both engines. */
.cover img { position: absolute; inset: 0; width: 100%; height: 100%; color: transparent; }
.cover img::before { content: ""; position: absolute; inset: 0; background: #ddd; }
.cover img::after { content: "No cover"; position: absolute; left: 8px; bottom: 8px; color: #333; }
```

## Swap a shown picture only after decode(): then change its layout, scroll and address in one task

**Applies:** dom, firefox, chromium · **Caught by:** a browser test that serves the next picture late and counts frames whose `<img>` is not `complete` · **Recorded cases:** 1

When an `<img>` gets a new address, the browser keeps drawing the old picture until the new one has
arrived and been decoded. Code that changes the layout (a class), the scroll and then the address shows
the old picture in the new layout for every frame the new one takes to arrive: a flash. Load and decode
the next picture first in a detached `Image` (`await next.decode()`), then change the class, the scroll
and the address one after another with no wait between. The decoded picture is in memory, so the
`<img>` is `complete` and painted in the same frame. Drop a move that a newer one overtook. A failed
decode rejects: catch it and move on, so a broken file does not stop a slideshow.

A test that watches the `<img>`'s address passes on the flash: the address changes at once, the pixels
later. And a local test server answers before the next frame. Serve the next picture late (fail the
preload, delay the rest) and count the frames whose `<img>` is not `complete`.

```ts
// BAD: the new layout and scroll show the old picture until the new one arrives
img.classList.toggle("strip", strip);
window.scrollTo(0, 0);
img.src = url;
```

```ts
// Swap a shown picture only once the new one is decoded, then change layout, scroll and address in one task.
let showSeq = 0;
export async function show(img: HTMLImageElement, url: string, strip: boolean): Promise<void> {
  const seq = ++showSeq;
  const next = new Image();
  next.src = url;
  try {
    await next.decode();
  } catch {
    // a broken file still moves on: the <img> shows its own failure
  }
  if (seq !== showSeq) return; // a newer move started meanwhile and wins
  img.classList.toggle("strip", strip);
  window.scrollTo(0, 0);
  img.src = url; // decoded and cached: painted in the same frame
}
```

## A video seeks only when its server answers Range: a live transcode has no length and no duration, so a seek restarts at 0 or stops where the data ends

**Applies:** http · **Caught by:** a browser test that seeks a video to the middle and reads `currentTime` after `seeked` · **Recorded cases:** 1

A `<video>` seeks by asking the server for the bytes at the new time (a `Range` request). A file served
with `Range` support gives the browser its length and any part of it. A transcode piped out as it runs has
neither: the length is unknown, the duration is missing or wrong, and no part can be asked for before it is
made. A seek then goes back to 0, or no further than what has arrived. Serve video files as they are, with
`Range`; hand what the browser cannot play to a real player instead of transcoding it live. Go's
`http.ServeContent` answers `Range`, `If-Range` and `416` for any file.

```go
// BAD: a transcode piped to the response; no length, no Range, nothing to seek in
cmd := exec.Command("ffmpeg", "-i", path, "-c:v", "libx264", "-movflags", "frag_keyframe+empty_moov", "-f", "mp4", "pipe:1")
cmd.Stdout = w
```

```go
// A video goes out as its file: http.ServeContent answers Range (206), If-Range and 416, so the
// browser knows the length and seeks by asking for the bytes it needs.
func video(path, mime string) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		f, err := os.Open(path)
		if err != nil {
			http.NotFound(w, r)
			return
		}
		defer f.Close()
		st, err := f.Stat()
		if err != nil {
			http.Error(w, err.Error(), http.StatusInternalServerError)
			return
		}
		w.Header().Set("Content-Type", mime) // the file's true type
		http.ServeContent(w, r, "", st.ModTime(), f)
	}
}
```

## A video gets its true type and one playability rule for every browser: a mark names no browser, and the type goes where the browser reads it, in source type

**Applies:** http, html · **Recorded cases:** 1

The server knows each file's container and codecs, so it knows which files no browser plays and can mark
them on the page. Two things go wrong. A type lookup that falls back to `video/mp4` labels every file it
does not know as MP4. And a mark written for one browser's gap ("Firefox cannot seek this") outlives the
gap: once the browser is fixed, the page warns about files that play. Map each container to its own type
and refuse an unknown one; decide "plays" by one rule for every browser, and word a mark without a browser
("won't play in a browser"). A gap the one rule cannot know, an old browser version, is read from the
request's User-Agent and adds a mark for that browser alone, still naming none.

The header alone does not make the page right: Firefox and Chromium read the file's bytes, not its
`Content-Type` (the probe below). The type pays where the page states it. A `<source type>` the browser
cannot play is skipped without a request, and the mark comes from the same type.

```go
// BAD: a name it does not know becomes MP4
func mimeFor(container string) string {
	if m, ok := mimes[container]; ok {
		return m
	}
	return "video/mp4"
}
```

```go
// mimeFor maps ffprobe's format_name by its first name: "matroska,webm" (a .mkv and a .webm
// alike), "mov,mp4,m4a,3gp,3g2,mj2", "avi". An unknown name is an error, never a default type.
func mimeFor(formatName string) (string, bool) {
	first, _, _ := strings.Cut(formatName, ",")
	m, ok := map[string]string{
		"matroska": "video/x-matroska",
		"mov":      "video/mp4",
		"avi":      "video/x-msvideo",
		"asf":      "video/x-ms-asf",
		"flv":      "video/x-flv",
		"mpegts":   "video/mp2t",
	}[first]
	return m, ok
}
```

```html
<video controls preload="metadata" poster="/thumb/7">
  <source src="/blob/7" type="video/x-matroska">
</video>
```

## A browser plays a file's first audio track and ignores the default flag: put the wanted track first

**Applies:** html, firefox, chromium · **Seen on:** headless Firefox 162.0.1 and Chromium 159.0.8154.58 · **Recorded cases:** 1

A video file can hold several audio tracks and flag one of them as the default. Players such as mpv may
follow that flag; a `<video>` element does not. Firefox and Chromium play the first audio track in the file,
and neither gives the page `audioTracks` to switch with, so the page cannot correct it. What the visitor
hears is decided when the file is written: put the wanted track first and flag it as well. A stream copy
reorders an existing file without an encode.

Do not trust a note that says a browser plays "the first or default track": the two differ in exactly the
files where it matters.

```sh
# BAD: the third track is flagged default and still third; a browser plays the first
ffmpeg -i film.mkv -map 0 -c copy -disposition:a 0 -disposition:a:2 default out.mkv
```

```sh
# The third track goes first and carries the flag; the others follow. Nothing is encoded again.
ffmpeg -i film.mkv -map 0:v -map 0:a:2 -map 0:a:0 -map 0:a:1 -map '0:s?' -c copy \
  -disposition:a 0 -disposition:a:0 default out.mkv
```

## A film in a README is a video behind a still picture, never a GIF, WebP or SVG: only a video pauses and seeks without a script, and AV1 4:4:4 is a third of the GIF

**Applies:** http, html · **Caught by:** playing, pausing and seeking the film in Firefox and Chromium from a server that answers `Range` · **Recorded cases:** 1

A GIF, an animated WebP and an animated SVG are pictures to the browser: they loop, and whoever watches cannot stop them or go back. A
script could, but no code host runs one in a README. A `<video controls preload="none" poster="still.png">` loads no byte of the
film before the click, so its size does not weigh on the page.

- In Markdown: an image as the only content of a link to the film. A host that knows it makes a player of it, every other one a
  link.
- A terminal's film: AV1 with `-pix_fmt yuv444p` and libaom's `tune-content=screen`. 4:2:0 keeps a quarter of the colour and smears text
  on a coloured bar.
- Key frames cost most: one every 20 s instead of every 5 s saved two fifths, and a seek still took 34 ms.
- Encode from the recorder's own frames, not from its GIF, which has 256 colours.
