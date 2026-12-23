# Godot: testing

## Contract tests must sample interiors, not only joins

**Applies:** general · **Seen on:** Godot 4.7 · **Recorded cases:** 2

A test that checks where pieces meet (edges, sockets, seams) says nothing
about the space between them. For modular content (track pieces, rooms,
tiles), add a sweep over every occupied cell of every piece in every
rotation that asserts the property the player relies on, e.g. "there is
floor under this point". Sample several points per cell, not just the
centre. The same holds in time: a movement check that samples once a second
says nothing about the frames between; measure what the player sees every
frame (vertical jump per frame, frames off the floor).

```gdscript
extends GutTest

const CELL := 2.0
const OFFSETS: Array[Vector3] = [
	Vector3.ZERO, Vector3(0.5, 0, 0), Vector3(-0.5, 0, 0),
	Vector3(0, 0, 0.5), Vector3(0, 0, -0.5),
]


# Returns every sample point in the given cells with no surface below it.
func find_holes(space: PhysicsDirectSpaceState3D, cells: Array[Vector3i]) -> Array[Vector3]:
	var holes: Array[Vector3] = []
	for cell: Vector3i in cells:
		var center := Vector3(cell.x * CELL + CELL / 2.0, 0.0, cell.z * CELL + CELL / 2.0)
		for off: Vector3 in OFFSETS:
			var p: Vector3 = center + off
			var query := PhysicsRayQueryParameters3D.create(p + Vector3.UP * 3.5, p + Vector3.DOWN * 0.5)
			if space.intersect_ray(query).is_empty():
				holes.append(p)
	return holes
```

## Take the tick length from physics_ticks_per_second before the first physics frame

**Applies:** godot · **Seen on:** Godot 4.7.2 · **Recorded cases:** 1

`get_physics_process_delta_time()` returns 0.0 until the first physics frame
has run, for example in `_ready()` of a node added at startup. Code that
caches it there (a headless check that drives its own ticks, a fixed-step
helper) then runs with a zero step: nothing moves, and a loop that waits for
motion never ends. In setup code use `1.0 / Engine.physics_ticks_per_second`;
inside `_physics_process(delta)` use its `delta`.

```gdscript
extends Node

var _delta := 0.0


func _ready() -> void:
	# Not get_physics_process_delta_time(): it is 0.0 before the first physics frame.
	_delta = 1.0 / Engine.physics_ticks_per_second
```

## Run a headless check that reaches an autoload as a scene, not with godot -s

**Applies:** godot · **Seen on:** Godot 4.7.2 · **Recorded cases:** 1

A `godot -s` script is compiled before autoload names exist as globals. It, and every script it
reaches at compile time (a `class_name` it names, a `preload`), fails with `Identifier not found:
<Autoload>` if that script names an autoload. Godot logs `Failed to load script ... Compilation
failed` and runs the `-s` script anyway; the first call into the broken class is a runtime error
that ends the function before `quit()`, and the headless main loop then idles until something
kills it. Run such a check as a scene (`godot --headless --path . res://probe.tscn`), where every
global resolves, or `load()` the code at runtime from `_initialize()`; either way, under a
timeout (the watchdog entry above), because any runtime error before `quit()` hangs the same way.

```gdscript
# BAD: godot --headless -s probe.gd, where UsesEvents names the Events autoload
extends SceneTree

func _initialize() -> void:
	UsesEvents.fire()  # the class failed to compile; this errors and quit() is never reached
	quit()
```

```gdscript
extends SceneTree
## godot --headless --path . -s probe.gd, under a timeout: compile the code that
## names an autoload at runtime, after the autoloads exist.


func _initialize() -> void:
	var script: Script = load("res://uses_events.gd") as Script
	var probe: Object = script.new() as Object
	probe.call("fire")
	quit()
```

## Read a SkeletonModifier3D's result during skeleton_updated, and set its targets outside it

**Applies:** godot · **Seen on:** Godot 4.7.2 · **Recorded cases:** 2

A `SkeletonModifier3D`'s output (`TwoBoneIK3D`, `FABRIK3D`, `LookAtModifier3D`, your own GDScript
modifier) is in the `Skeleton3D` only while `skeleton_updated` is being emitted; afterwards Godot
puts the unmodified pose back, so `get_bone_global_pose()` read a frame later returns the pose
before IK, headless or rendered. Read solved poses right after `await skeleton.skeleton_updated`.
Code resumed there runs inside the emission, so set modifier inputs (targets, poles, anything that
reads "the pose IK starts from") one plain frame earlier, and step out with one plain frame before
the skeleton's owner can be freed. Keep a modifier `active` and fade it by `influence`: one
switched from inactive to active did not solve in its first two updates.

```gdscript
# BAD: a frame later the unmodified pose is back
target.global_position = new_target
await get_tree().process_frame
var hand: Vector3 = skeleton.get_bone_global_pose(hand_idx).origin  # the pose before IK
```

```gdscript
extends Node
## Change a modifier's inputs outside skeleton_updated, read its result inside it.

@export var skeleton: Skeleton3D
@export var target: Marker3D


func solved_position(bone: int, new_target: Vector3) -> Vector3:
	await get_tree().process_frame  # outside the emission: inputs see the pose IK starts from
	target.global_position = new_target
	await skeleton.skeleton_updated  # the first update may predate the change
	await skeleton.skeleton_updated  # inside it: the modifiers' result is in the skeleton
	var solved: Vector3 = skeleton.get_bone_global_pose(bone).origin
	await get_tree().process_frame  # step out before anything frees the skeleton
	return solved
```

## Under GUT 9.6, a GDScript warning logged inside a test fails it

**Applies:** gdscript · **Seen on:** Godot 4.7.2 · **Recorded cases:** 1

GUT 9.6 fails a test on any "engine" error logged while that test runs
(`failure_error_types` defaults to engine, gut and push_error), and an engine
warning is an engine error to it. A script whose first compile happens inside
the test, through a `load()` or a scene instanced there, logs its GDScript
warnings (shadowed variables, integer division) into that test and fails it.
The same warnings logged before the tests start, or sent with `push_warning`,
do not count. So a test fails on code it never meant to check. Fix the
warnings in the script under test; a project that keeps its scripts
warning-free never meets this.

## Expect one Jolt job-system warning per --fixed-fps headless run, and compare a run without the flag before chasing it

**Applies:** godot · **Seen on:** Godot 4.7.2 · **Recorded cases:** 1

`godot --headless --fixed-fps <ticks>` runs one physics tick per frame as fast as the machine
can, which turns a 140 s scripted check into about 14 s of wall time. Under Jolt that mode
prints one warning per run, "job system exceeded the maximum number of jobs", and the results
match a run without the flag. Treat it as noise only after that comparison: rerun the same
check without `--fixed-fps` and compare the numbers; a check that fails on any engine warning
needs the warning allowed for this mode, not the flag dropped.

## Give a UI's headless check a layout check pinned to the base size, and still read a frame

**Applies:** godot · **Seen on:** Godot 4.7.2 · **Recorded cases:** 1

A headless check that plays a UI through its own widgets proves the handlers, not the screen:
a root at zero size, a column past the right edge and a button under the bottom edge all pass
it. Add a layout check to the same run. Pin the window to the project's base size first: a
`--headless` window is 64x64 on 4.7.2, and with stretch aspect `"expand"` the visible rect
becomes something else again (1600x1600 for a 1600x900 base). Wait until no widget moves
between two frames, then list every visible label or button whose rect leaves the screen.
Let the check refuse to measure on any other screen size, so it can never pass on a screen
nobody has, and prove once that it bites (a copy with a smaller base height must fail). It
still misses what only eyes catch (a see-through panel, overlap, a duplicated title), so
read a frame from `xvfb-run` too (the off-screen lesson above).

```gdscript
extends Control


static func base_size() -> Vector2i:
	return Vector2i(
		int(ProjectSettings.get_setting("display/window/size/viewport_width")),
		int(ProjectSettings.get_setting("display/window/size/viewport_height")),
	)


## Headless runs only (it resizes the window). True once no widget moved between two
## frames; false if it still moves after 10.
func settle() -> bool:
	get_tree().root.size = base_size()
	var last: String = ""
	for i: int in 10:
		await get_tree().process_frame
		var now: String = ""
		for control: Control in _widgets(self, []):
			now += str(control.get_global_rect())
		if now == last:
			return true
		last = now
	return false


## Visible labels and buttons past the screen's edge; empty when everything fits.
func offscreen() -> PackedStringArray:
	var screen: Rect2 = get_viewport().get_visible_rect()
	if Vector2i(screen.size) != base_size():
		return PackedStringArray(["the screen is %s, not the base; nothing measured" % screen.size])
	var out: PackedStringArray = PackedStringArray()
	for control: Control in _widgets(self, []):
		if not screen.grow(1.0).encloses(control.get_global_rect()):
			out.append("%s at %s" % [control.get_class(), control.get_global_rect()])
	return out


func _widgets(node: Node, found: Array) -> Array:
	for child: Node in node.get_children():
		var control: Control = child as Control
		if control != null and control.is_visible_in_tree():
			if control is Label or control is BaseButton:
				found.append(control)
			_widgets(control, found)
	return found
```

## Fail a Godot gate on any ERROR line it does not expect: the engine logs a failed call and runs on

**Applies:** godot · **Seen on:** Godot 4.7.2, 4.8 · **Recorded cases:** 3

Most engine-side failures (`add_child` refused, a resource that would not load, an extension
binding clash) print `ERROR:` and return; the scene keeps running without the node or the
data, and a gate that checks only its own assertions and the exit code passes. Capture the
run's output, and fail when it holds an `ERROR:`, `SCRIPT ERROR:` or `SHADER ERROR:` that is not on
a short list of expected ones, each listed with the reason it is expected. Look for it anywhere in
the line, not only at its start: after `printraw("loading")` the engine writes `loadingERROR:`. The
block skips it only after a capital and an underscore, as in a project's own `NO_ERROR:`, so never
leave unfinished output that ends in those two. Drop the list's blank lines before `grep -f` reads
it: an empty pattern matches every line, so one blank line excuses every error; and give each `grep`
`-a`, or one NUL byte in the log hides every error.

```bash
# Run a gate, keep its log, fail on an engine error the gate does not expect.
# tests/expected-errors.txt holds one fixed string per line, each with its reason in a comment above it.
# Blank lines and comments in it are skipped. An error can follow unfinished output on its line; NO_ERROR:
# is the project's own word. LC_ALL=C: without it a broken UTF-8 byte right before an error hides it.
unexpected() { LC_ALL=C grep -aE '(^_?|[^_]|[^A-Z]_)ERROR:' | grep -avF -f <(grep -avE '^[[:space:]]*(#|$)' "$1"); }
# The filter's own check: a list with blank lines, two errors to show, two lines of the project's to skip.
[ "$(printf 'ERROR: a\nloading\377ERROR: b\nNO_ERROR: c\n0 ERRORS\n' | unexpected <(printf '# why\n\n \n'))" \
    = $'ERROR: a\nloading\377ERROR: b' ] \
    || { echo "gate: the filter hides an error or reports the project's own words" >&2; exit 1; }

log=$(mktemp)
status=0
godot --headless --path . --scene res://tests/gate.tscn -- --auto > "$log" 2>&1 || status=$?
cat "$log"
if unexpected tests/expected-errors.txt < "$log"; then
    echo "gate: unexpected engine error (above)" >&2
    exit 1
fi
exit "$status"
```

## Count a render check's pixels by a colour the background cannot produce

**Applies:** godot · **Seen on:** Godot 4.7.2, 4.8 · **Recorded cases:** 1

A check that reads a frame to prove geometry is drawn (count, centroid, bounding box) must
separate the geometry from the background by a colour class the background never holds, such
as an object colour far from any sky, ground or fog tint, not by "differs from a corner pixel"
or a fixed threshold. Sky gradients, fog, tonemapping and shadows make most of a 3D frame
differ from any one reference pixel, so the count is huge and the centroid sits at the frame's
middle whatever moves. Assert the class is absent from a frame with no geometry before trusting
it.

```gdscript
extends Node

# Pixels of the object's colour class, sampled every `stride` pixels, and their centroid.
# Pick the class from the object's material; assert it on an empty frame first.
func occupancy(img: Image, stride: int = 3) -> Dictionary:
	var count: int = 0
	var sum: Vector2 = Vector2.ZERO
	for y: int in range(0, img.get_height(), stride):
		for x: int in range(0, img.get_width(), stride):
			var c: Color = img.get_pixel(x, y)
			if c.r - c.b > 0.2 and c.r > 0.3:
				count += 1
				sum += Vector2(x, y)
	var centroid: Vector2 = sum / count if count > 0 else Vector2.ZERO
	return {"count": count, "centroid": centroid}
```

## Judge an undo by what is on screen after the next frame, not by the undo entry

**Applies:** general · **Seen on:** Godot 4.8 · **Recorded cases:** 1

When what the user sees is computed from other state every frame (bones from IK targets, a layout
from sizes, a mesh from sliders), restoring the computed part does nothing: the next frame
computes it again from the inputs. A test that reads the undo entry, or the value right after
`undo()`, passes. Compare the end result before the action and after the undo, once a frame has
run, and store the inputs in the entry.

## After adding a class_name, run godot --headless --import once before any headless run

**Applies:** godot · **Seen on:** Godot 4.8 · **Recorded cases:** 1

Global class names live in a cache (`.godot/global_script_class_cache.cfg`) that the editor or
`--import` writes. A headless run only reads it. So a file with a new `class_name`, or a fresh
clone, fails in every script that names the class, with `Identifier "X" not declared in the
current scope` or `Could not find type "X"`. That reads like a typo in code that is correct. Run
`godot --headless --path . --import` after adding, renaming or moving such a file, and at the
start of CI.

```bash
godot --headless --path . --import > /dev/null
godot --headless --path . -s res://probe.gd
```

## Free the characters before quit() in a headless gate that fails on ERROR lines

**Applies:** godot · **Seen on:** Godot 4.8 · **Recorded cases:** 1

If a gate treats every `ERROR:` line as a failure, the way it ends matters. With a character still
in the tree at `quit()`, the headless renderer can print `ERROR: Parameter "material" is null.`
while it shuts down. The run was fine and the exit code is 0. Free what you built before
`quit()`, rather than put the line on the list of expected errors: there it would also hide a
material that is really missing.

```gdscript
extends Node
## Ends a headless run with nothing left for the renderer to clean up.


func finish(built: Array[Node], failed: int) -> void:
	for node: Node in built:
		node.queue_free()
	await get_tree().process_frame
	get_tree().quit(0 if failed == 0 else 1)
```
