# Desktop user interfaces: 91 lessons

Written by a script from private notes; never edited here.

## Choosing a toolkit

- [A toolkit comparison credits only what ran, measured the same way on both sides](choosing-a-toolkit.md#a-toolkit-comparison-credits-only-what-ran-measured-the-same-way-on-both-sides)

## Egui

- [An occluded Wayland window spins eframe's loop: vendor the upstream fix until it is released](egui.md#an-occluded-wayland-window-spins-eframes-loop-vendor-the-upstream-fix-until-it-is-released)
- [Pace by the data: a waker asks `request_repaint_after(1 ms)`, never a clock](egui.md#pace-by-the-data-a-waker-asks-request_repaint_after1-ms-never-a-clock)
- [Build a closure's data inside it, and scroll once per change](egui.md#build-a-closures-data-inside-it-and-scroll-once-per-change)
- [`show_rows` rows are row height plus item spacing apart](egui.md#show_rows-rows-are-row-height-plus-item-spacing-apart)
- [egui bundles no CJK glyphs: append a system font as the last fallback](egui.md#egui-bundles-no-cjk-glyphs-append-a-system-font-as-the-last-fallback)
- [Ask wgpu for the primary backend only: GL loads a second driver](egui.md#ask-wgpu-for-the-primary-backend-only-gl-loads-a-second-driver)
- [A font added with `add_font` is live from the next pass: draw a fallback until then](egui.md#a-font-added-with-add_font-is-live-from-the-next-pass-draw-a-fallback-until-then)
- [An in-app file picker: the app catches Esc and expands `~` itself](egui.md#an-in-app-file-picker-the-app-catches-esc-and-expands--itself)
- [A keyboard-first app opens its file picker with the path line ready; the click-only look is a setting](egui.md#a-keyboard-first-app-opens-its-file-picker-with-the-path-line-ready-the-click-only-look-is-a-setting)
- [Downscale a picture to the device's texture limit before you upload it](egui.md#downscale-a-picture-to-the-devices-texture-limit-before-you-upload-it)
- [egui-winit's clipboard starts Xwayland on a Wayland desktop: turn on arboard's data-control](egui.md#egui-winits-clipboard-starts-xwayland-on-a-wayland-desktop-turn-on-arboards-data-control)
- [A modal decides it owns the keys before it handles them](egui.md#a-modal-decides-it-owns-the-keys-before-it-handles-them)
- [egui keeps shortcuts of its own: consume or clear them before you bind those keys](egui.md#egui-keeps-shortcuts-of-its-own-consume-or-clear-them-before-you-bind-those-keys)
- [A typed character that needs shift arrives with the shift: look it up without it too](egui.md#a-typed-character-that-needs-shift-arrives-with-the-shift-look-it-up-without-it-too)
- [A key typed with shift comes up under another name: track held keys by their place, not their sign](egui.md#a-key-typed-with-shift-comes-up-under-another-name-track-held-keys-by-their-place-not-their-sign)
- [An auto-sized modal lays its content out in last frame's size: give its scroll area the final height up front](egui.md#an-auto-sized-modal-lays-its-content-out-in-last-frames-size-give-its-scroll-area-the-final-height-up-front)
- [A view drawn inside another window's cell reads that window's state: ask your own host](egui.md#a-view-drawn-inside-another-windows-cell-reads-that-windows-state-ask-your-own-host)
- [A locked egui_tiles layout answers the drag and resize hooks itself: both default to yes](egui.md#a-locked-egui_tiles-layout-answers-the-drag-and-resize-hooks-itself-both-default-to-yes)
- [A card that rises under the pointer needs room over the first row: the tile clips at the grid's top](egui.md#a-card-that-rises-under-the-pointer-needs-room-over-the-first-row-the-tile-clips-at-the-grids-top)
- [A click on a bar's own button takes the keyboard from its text field: say what happens to the field first](egui.md#a-click-on-a-bars-own-button-takes-the-keyboard-from-its-text-field-say-what-happens-to-the-field-first)
- [Raw pointer events pass behind an open popup: what reads them itself holds still while one is up](egui.md#raw-pointer-events-pass-behind-an-open-popup-what-reads-them-itself-holds-still-while-one-is-up)
- [A drag starts at `press_origin()`, and its last frame moves too](egui.md#a-drag-starts-at-press_origin-and-its-last-frame-moves-too)

## Frame pacing

- [Judge a GUI's cost from a release build and a per-factor bench](frame-pacing.md#judge-a-guis-cost-from-a-release-build-and-a-per-factor-bench)
- [Measure a Vulkan app with the box's implicit layers off: each manifest names its own switch](frame-pacing.md#measure-a-vulkan-app-with-the-boxs-implicit-layers-off-each-manifest-names-its-own-switch)
- [A frame interval on a paced window measures the display: time the work inside the frame](frame-pacing.md#a-frame-interval-on-a-paced-window-measures-the-display-time-the-work-inside-the-frame)
- [A wake is for news: a source that delivers nothing must not repaint](frame-pacing.md#a-wake-is-for-news-a-source-that-delivers-nothing-must-not-repaint)
- [What a frame shows while it waits asks for the frame it waits for](frame-pacing.md#what-a-frame-shows-while-it-waits-asks-for-the-frame-it-waits-for)
- [Animate while visible, not while focused](frame-pacing.md#animate-while-visible-not-while-focused)
- [A loop paced by something else never waits on its window's frame callback](frame-pacing.md#a-loop-paced-by-something-else-never-waits-on-its-windows-frame-callback)
- [A display faster than its data interpolates between received frames](frame-pacing.md#a-display-faster-than-its-data-interpolates-between-received-frames)
- [A benchmark step is named after what it checked happened, not after the keys it sent](frame-pacing.md#a-benchmark-step-is-named-after-what-it-checked-happened-not-after-the-keys-it-sent)
- [A held key's rate is the toolkit's timer: count the repeats a redrawing window gets on a real screen](frame-pacing.md#a-held-keys-rate-is-the-toolkits-timer-count-the-repeats-a-redrawing-window-gets-on-a-real-screen)

## Iced

- [Every widget style is paint-stable from the first frame, whatever the status](iced.md#every-widget-style-is-paint-stable-from-the-first-frame-whatever-the-status)
- [A list that follows a cursor owns its scroll offset: `on_scroll` arrives a frame late](iced.md#a-list-that-follows-a-cursor-owns-its-scroll-offset-on_scroll-arrives-a-frame-late)
- [Give iced a fixed theme as a value; a theme closure needs its argument typed](iced.md#give-iced-a-fixed-theme-as-a-value-a-theme-closure-needs-its-argument-typed)

## Images and video

- [A mode that moves on by itself asks what is shown: a slideshow's seconds are for pictures](images-and-video.md#a-mode-that-moves-on-by-itself-asks-what-is-shown-a-slideshows-seconds-are-for-pictures)
- [An embedded library may print past the host's log: run the plain tool beside the app first](images-and-video.md#an-embedded-library-may-print-past-the-hosts-log-run-the-plain-tool-beside-the-app-first)
- [Test media carries the metadata cameras write: a rotation flag took the grid down](images-and-video.md#test-media-carries-the-metadata-cameras-write-a-rotation-flag-took-the-grid-down)
- [A stream-copy cut is checked by its frame count: ffmpeg's seek lands early on B-frame video](images-and-video.md#a-stream-copy-cut-is-checked-by-its-frame-count-ffmpegs-seek-lands-early-on-b-frame-video)
- [A filter that waits for its input's end needs the input bounded: a GIF palette read the whole video](images-and-video.md#a-filter-that-waits-for-its-inputs-end-needs-the-input-bounded-a-gif-palette-read-the-whole-video)
- [A grown window is not a zoom: decide the full decode against the window's fit copy](images-and-video.md#a-grown-window-is-not-a-zoom-decide-the-full-decode-against-the-windows-fit-copy)
- [A part that needs a bigger copy than the cache keeps holds that copy itself](images-and-video.md#a-part-that-needs-a-bigger-copy-than-the-cache-keeps-holds-that-copy-itself)
- [A texture drawn into a rect lands on whole pixels: a fractional rect resamples it by a shift per column](images-and-video.md#a-texture-drawn-into-a-rect-lands-on-whole-pixels-a-fractional-rect-resamples-it-by-a-shift-per-column)
- [An embedded player's bar is one switch for several uses: list them all before the host turns it off](images-and-video.md#an-embedded-players-bar-is-one-switch-for-several-uses-list-them-all-before-the-host-turns-it-off)
- [Several embedded players starting together can hang in a driver probe that fails: leave out a driver that cannot work](images-and-video.md#several-embedded-players-starting-together-can-hang-in-a-driver-probe-that-fails-leave-out-a-driver-that-cannot-work)
- [An embedded player's position names the frame it queued: know which frame a render drew by construction](images-and-video.md#an-embedded-players-position-names-the-frame-it-queued-know-which-frame-a-render-drew-by-construction)
- [An embedded player's default bindings move with its releases: the host owns the ones its users rely on](images-and-video.md#an-embedded-players-default-bindings-move-with-its-releases-the-host-owns-the-ones-its-users-rely-on)
- [A picture that comes while the old one fades out goes over what is on screen: keep the fading layer at the alpha it reached](images-and-video.md#a-picture-that-comes-while-the-old-one-fades-out-goes-over-what-is-on-screen-keep-the-fading-layer-at-the-alpha-it-reached)
- [A self-heal that judges by the picture must tell the content from the fault: check the other path on the same frames before switching](images-and-video.md#a-self-heal-that-judges-by-the-picture-must-tell-the-content-from-the-fault-check-the-other-path-on-the-same-frames-before-switching)
- [A wide-colour picture turns the whole window wide: make the link before the window is on a screen, convert the host's own colours, leave the toolkit's marker colour alone](images-and-video.md#a-wide-colour-picture-turns-the-whole-window-wide-make-the-link-before-the-window-is-on-a-screen-convert-the-hosts-own-colours-leave-the-toolkits-marker-colour-alone)
- [A foreign renderer in the host's OpenGL context gets the state its header asks for, before every call](images-and-video.md#a-foreign-renderer-in-the-hosts-opengl-context-gets-the-state-its-header-asks-for-before-every-call)

## Lifecycle

- [Budget the close: cancel what you own, then exit the process](lifecycle.md#budget-the-close-cancel-what-you-own-then-exit-the-process)
- [File work never runs on the window thread](lifecycle.md#file-work-never-runs-on-the-window-thread)
- [Check the window library's backend before shipping drag and drop on Wayland](lifecycle.md#check-the-window-librarys-backend-before-shipping-drag-and-drop-on-wayland)
- [Parse the command line before the window, the config or a connection](lifecycle.md#parse-the-command-line-before-the-window-the-config-or-a-connection)

## Lists

- [A selection follows its rows by key through a list change](lists.md#a-selection-follows-its-rows-by-key-through-a-list-change)
- [Chrome does not move under the pointer](lists.md#chrome-does-not-move-under-the-pointer)
- [A header spans exactly what its rows span](lists.md#a-header-spans-exactly-what-its-rows-span)
- [An automatic scroll yields to the user](lists.md#an-automatic-scroll-yields-to-the-user)
- [A list that makes its rows on demand is checked at its lowest row, and by how many rows it made](lists.md#a-list-that-makes-its-rows-on-demand-is-checked-at-its-lowest-row-and-by-how-many-rows-it-made)

## Look and style

- [A status line's information fades in seconds; a failure stays until the next action](look-and-style.md#a-status-lines-information-fades-in-seconds-a-failure-stays-until-the-next-action)
- [A question whose answer writes a file shows each choice live and writes only on OK](look-and-style.md#a-question-whose-answer-writes-a-file-shows-each-choice-live-and-writes-only-on-ok)
- [One save, the same on every view that edits, and the view shows what it writes](look-and-style.md#one-save-the-same-on-every-view-that-edits-and-the-view-shows-what-it-writes)
- [Zoom keeps the point under the pointer still](look-and-style.md#zoom-keeps-the-point-under-the-pointer-still)
- [A hint never covers the state it labels](look-and-style.md#a-hint-never-covers-the-state-it-labels)
- [A key pair's hint puts each key beside its own word; a made file is named by what was pressed](look-and-style.md#a-key-pairs-hint-puts-each-key-beside-its-own-word-a-made-file-is-named-by-what-was-pressed)
- [An icon says what its button does to the user's data: a close is an X, the trash can only deletes](look-and-style.md#an-icon-says-what-its-button-does-to-the-users-data-a-close-is-an-x-the-trash-can-only-deletes)
- [Chrome whose hide reshapes the content holds while the pointer works the content](look-and-style.md#chrome-whose-hide-reshapes-the-content-holds-while-the-pointer-works-the-content)

## Testing

- [Click with one virtual pointer for the whole test: a pointer made per call loses its events](testing.md#click-with-one-virtual-pointer-for-the-whole-test-a-pointer-made-per-call-loses-its-events)
- [A screen-capture probe loads the compositor: pause it from each launch until the window maps](testing.md#a-screen-capture-probe-loads-the-compositor-pause-it-from-each-launch-until-the-window-maps)
- [A GUI test's private session bus gets a config with no service directories: the session config starts the accessibility bus](testing.md#a-gui-tests-private-session-bus-gets-a-config-with-no-service-directories-the-session-config-starts-the-accessibility-bus)
- [A settle probe holds a picture longer than any animation on the way, and its crops are read](testing.md#a-settle-probe-holds-a-picture-longer-than-any-animation-on-the-way-and-its-crops-are-read)
- [A pixel check of a zoom or pan places edges, never compares colours on flat areas; prove it fails on a wrong state](testing.md#a-pixel-check-of-a-zoom-or-pan-places-edges-never-compares-colours-on-flat-areas-prove-it-fails-on-a-wrong-state)
- [A repeat series stops when two runs agree, and a replay holds only at the keys its check reads](testing.md#a-repeat-series-stops-when-two-runs-agree-and-a-replay-holds-only-at-the-keys-its-check-reads)
- [A click at a place the app logged is read at the window's final size, with the widget shown](testing.md#a-click-at-a-place-the-app-logged-is-read-at-the-windows-final-size-with-the-widget-shown)
- [A click point kept as a fraction of the window holds only at the size it was set on: pin the rig's screen](testing.md#a-click-point-kept-as-a-fraction-of-the-window-holds-only-at-the-size-it-was-set-on-pin-the-rigs-screen)
- [A synthetic modifier-click holds the modifier until the click's frame is drawn](testing.md#a-synthetic-modifier-click-holds-the-modifier-until-the-clicks-frame-is-drawn)
- [A key-to-draw time runs from the press: a synthetic tap's hold is not the app's time](testing.md#a-key-to-draw-time-runs-from-the-press-a-synthetic-taps-hold-is-not-the-apps-time)
- [A pixel check takes the colours it looks for from the build it tests, never from a copy of its own](testing.md#a-pixel-check-takes-the-colours-it-looks-for-from-the-build-it-tests-never-from-a-copy-of-its-own)
- [A control is pressed in the default config first: a check that sets the mode where it works proves nothing for the default](testing.md#a-control-is-pressed-in-the-default-config-first-a-check-that-sets-the-mode-where-it-works-proves-nothing-for-the-default)
- [A layout check runs on a build with the package's features: words in place of icons change every width](testing.md#a-layout-check-runs-on-a-build-with-the-packages-features-words-in-place-of-icons-change-every-width)
- [Two windows are placed one after the other: floating the first makes the compositor stretch the second](testing.md#two-windows-are-placed-one-after-the-other-floating-the-first-makes-the-compositor-stretch-the-second)
- [A command is checked by what the next key would hit: the selection it leaves, seen in the real window](testing.md#a-command-is-checked-by-what-the-next-key-would-hit-the-selection-it-leaves-seen-in-the-real-window)
- [A wait that runs out says so, also when the check after it passes](testing.md#a-wait-that-runs-out-says-so-also-when-the-check-after-it-passes)
- [A test that closes a winit program on Windows waits for its title first: the first window of the process is not the app's](testing.md#a-test-that-closes-a-winit-program-on-windows-waits-for-its-title-first-the-first-window-of-the-process-is-not-the-apps)

## View state

- [Derive view state in one place; a refresh that must be called by hand has one writer](view-state.md#derive-view-state-in-one-place-a-refresh-that-must-be-called-by-hand-has-one-writer)
- [An automatic rule never overwrites the user's own setting: keep it when taking over, give it back after](view-state.md#an-automatic-rule-never-overwrites-the-users-own-setting-keep-it-when-taking-over-give-it-back-after)
- [A layout's shown tab is session state: remember it apart from the layout the user edits](view-state.md#a-layouts-shown-tab-is-session-state-remember-it-apart-from-the-layout-the-user-edits)
- [A filter that follows typing holds still while a word is half typed, and knows "not known yet"](view-state.md#a-filter-that-follows-typing-holds-still-while-a-word-is-half-typed-and-knows-not-known-yet)
- [A guess drawn over the user's files is looked at on a plain copy of them first](view-state.md#a-guess-drawn-over-the-users-files-is-looked-at-on-a-plain-copy-of-them-first)
