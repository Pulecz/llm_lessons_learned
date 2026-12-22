# Godot: physics

## Select the physics engine explicitly and assert it in a test

**Applies:** godot · **Seen on:** Godot 4.7 · **Recorded cases:** 2

Never rely on `physics/3d/physics_engine="DEFAULT"`: on 4.7 it still means
GodotPhysics. Set the engine by name in `project.godot` and add a test that
fails if the effective engine is not the one the design assumes. Jolt-only
settings (`physics/jolt_physics_3d/*`) are inert on GodotPhysics and nothing
warns you. In the test, read the setting with
`ProjectSettings.get_setting_with_override()`, never `get_setting()`: a
feature-tag override such as `3d/physics_engine.linux=` switches the engine
in either direction while `get_setting()` keeps returning the base value.
A driver that picks the engine per run by writing `override.cfg` in the
project root removes it in the same recipe, or every later start reads it,
headless checks and tests included; the check asserts the engine it asked
for.

```ini
; project.godot
[physics]
3d/physics_engine="Jolt Physics"
```

```gdscript
extends GutTest


func test_engine_is_jolt() -> void:
	var engine: Variant = ProjectSettings.get_setting_with_override("physics/3d/physics_engine")
	assert_eq(engine, "Jolt Physics", "effective physics engine must be Jolt, not DEFAULT")
```

## Never client-predict a body you cannot rewind and replay

**Applies:** godot · **Seen on:** Godot 4.6.3 · **Recorded cases:** 1

Client-side prediction only converges if the client can reset its body to
the server's corrected state and replay the inputs the server has not
acknowledged yet. Godot exposes no way to rewind a `RigidBody3D` or step the
physics world on demand (4.7.2's `PhysicsServer3D` has no step method), so a
predicting client can only blend or snap stale corrections onto its current
state, and every correction is a visible yank. For physics-driven bodies,
use a server-authoritative model: the server applies the latest input,
clients interpolate every body (own included) from a snapshot buffer. Budget
the input lag instead of fighting it; if prediction is a must, the body needs
a simulation you can step and replay yourself. Jolt is also not
deterministic across machines (upstream README; not reproduced here), which
rules out lockstep and rollback even with a step API.

## Freeze a script-moved body in static mode and place it before add_child

**Applies:** godot · **Seen on:** Godot 4.7.2 · **Recorded cases:** 1

A `RigidBody3D` that code moves by setting its transform (a steered falling
piece, a carried object) must be frozen with `FREEZE_MODE_STATIC`, not
`FREEZE_MODE_KINEMATIC`. Under Jolt, a frozen kinematic body that is
teleported travels to the new transform during the next step, at the velocity
that covers the distance, and shoves every dynamic body in the way. A static
freeze is a true teleport. Set the transform before `add_child()` as well: a
body that enters the tree at the origin and is moved on the next line has
already been created inside whatever sits at the origin.

```gdscript
extends Node3D


func spawn_steered(parent: Node3D, place: Transform3D) -> RigidBody3D:
	var body := RigidBody3D.new()
	# Static, not kinematic: Jolt sweeps a teleported kinematic body through the world.
	body.freeze_mode = RigidBody3D.FREEZE_MODE_STATIC
	body.freeze = true
	# Placed before it enters the tree, so it is never created at the origin.
	body.transform = parent.global_transform.affine_inverse() * place
	parent.add_child(body)
	body.reset_physics_interpolation()
	return body
```

## Under Jolt, telescope a SliderJoint3D by opening its limits and driving the body, not by moving equal limits

**Applies:** godot · **Seen on:** Godot 4.7.2 · **Recorded cases:** 1

A `SliderJoint3D` whose lower and upper linear limits are equal holds a fixed length, and Jolt
applies a limit changed with `set_param` on the next step. But equal limits lock the axis at
the velocity level, so any push along it is cancelled, and a limit moved every tick is only
reached by Jolt's gradual position correction, so the body lags behind it. To change the
length, open the limit on the side the body moves toward, drive the body along the axis with
an impulse (the commanded rate plus a pull toward the set length), give the other body the
opposite impulse, and close the limits again once the length is reached. Engage the same drive
whenever the body has strayed past a small tolerance. Jolt also ignores the slider's limit
softness, restitution and damping, so none of those can tune it.

```gdscript
extends Node3D

const MIN_LENGTH := 1.8
const FULL_LENGTH := 3.0
const CATCH_UP := 10.0  # 1/s: pull toward the set length while it changes

var slider: SliderJoint3D
var anchor: RigidBody3D  # the body the slider is attached to
var head: RigidBody3D  # the body that slides
var length := FULL_LENGTH


func set_length(wanted: float, rate: float, delta: float) -> void:
	var previous := length
	length = move_toward(length, clampf(wanted, MIN_LENGTH, FULL_LENGTH), rate * delta)
	var offset := length - FULL_LENGTH  # the slider's zero is the full length
	var distance := head.global_position.distance_to(anchor.global_position)
	if length == previous and absf(distance - length) < 0.01:
		_limits(offset, offset)  # settled: rigid
		return
	# Equal limits would cancel the drive at the velocity level: let only the set length bind.
	_limits(MIN_LENGTH - FULL_LENGTH, offset)
	var direction := (head.global_position - anchor.global_position).normalized()
	var radial := (head.linear_velocity - anchor.linear_velocity).dot(direction)
	var wanted_radial := (length - previous) / delta + (length - distance) * CATCH_UP
	var impulse := direction * head.mass * (wanted_radial - radial)
	head.apply_central_impulse(impulse)
	anchor.apply_central_impulse(-impulse)  # equal and opposite: momentum is conserved


func _limits(lower: float, upper: float) -> void:
	slider.set_param(SliderJoint3D.PARAM_LINEAR_LIMIT_LOWER, lower)
	slider.set_param(SliderJoint3D.PARAM_LINEAR_LIMIT_UPPER, upper)
```

## Under physics interpolation, place IK targets un-interpolated, from the skeleton as drawn

**Applies:** godot · **Seen on:** Godot 4.7.2 · **Recorded cases:** 1

With `physics/common/physics_interpolation` on, `TwoBoneIK3D` maps its target node and its
skeleton through their interpolated transforms, not `global_transform`. A target moved every
rendered frame (in `_process`) is interpolated between physics ticks, so the IK reaches for
where the target was before the last tick until the next tick catches up. When the frame rate
is above the tick rate, the IK aims at the old place for several frames, and uncapped headless
frames make that many. Turn interpolation off for nodes moved every frame (targets, poles,
anything drawn at the hands), and place them from the skeleton's
`get_global_transform_interpolated()`, the body as it is drawn, not from `global_transform`.
Measure solved bones the same way.

```gdscript
# BAD: interpolated between ticks, the IK reaches for this target where it was
func _process(_delta: float) -> void:
	hand_target.global_position = skeleton.global_transform * grip
```

```gdscript
extends Node3D
## Parent of the IK targets and poles, which inherit its interpolation mode.

@export var skeleton: Skeleton3D
@export var hand_target: Marker3D
@export var grip := Vector3(0.0, 1.0, 0.4)


func _ready() -> void:
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	hand_target.top_level = true


func _process(_delta: float) -> void:
	var drawn := skeleton.get_global_transform_interpolated()
	hand_target.global_position = drawn * grip
```

## Set the default damps to 0 in a game with no air, and assert them

**Applies:** godot · **Seen on:** Godot 4.7.2 · **Recorded cases:** 1

`physics/3d/default_linear_damp` and `physics/3d/default_angular_damp` are 0.1 out of the box: a
drag on every RigidBody3D that has no damp of its own, under Jolt as under GodotPhysics. In zero
gravity, or anywhere a thrown or pushed body should keep its speed, set both to 0 in
`project.godot` and add a test that fails if either changes. Check every spike or benchmark
that simulates drifting bodies too: its numbers were measured with the drag unless it set them.

```ini
; project.godot
[physics]
3d/default_linear_damp=0.0
3d/default_angular_damp=0.0
```

```gdscript
extends GutTest


func test_no_hidden_damping() -> void:
	for key: String in ["physics/3d/default_linear_damp", "physics/3d/default_angular_damp"]:
		var damp: float = ProjectSettings.get_setting_with_override(key)
		assert_eq(damp, 0.0, "%s must be 0: nothing slows a body without a force" % key)
```

## Step a CharacterBody3D up only over what is steeper than floor_max_angle

**Applies:** godot · **Seen on:** Godot 4.7.2, 4.8 · **Recorded cases:** 1

A hand-written stair step-up (`test_move` forward, then up, then forward at step height, then
lift the body) cannot tell a step from a walkable slope: a rising slope also blocks the forward
`test_move`. Read the normal of that first hit and step only when the surface is steeper than
`floor_max_angle`; a slope is `move_and_slide()`'s job. Keep `floor_snap_length` at least the
step height, or the body leaves the floor on every descent.

```gdscript
extends CharacterBody3D

@export var step_height: float = 0.35


func _ready() -> void:
	floor_snap_length = 0.5  # at least step_height: holds the floor on descents


func _try_step_up() -> void:
	var forward: Vector3 = Vector3(velocity.x, 0.0, velocity.z).normalized() * 0.3
	var hit: KinematicCollision3D = KinematicCollision3D.new()
	if not test_move(global_transform, forward, hit):
		return
	# A walkable slope blocks the forward test too: leave it to move_and_slide().
	if acos(clampf(hit.get_normal().dot(Vector3.UP), -1.0, 1.0)) <= floor_max_angle:
		return
	if test_move(global_transform, Vector3.UP * step_height):
		return
	var raised: Transform3D = global_transform
	raised.origin.y += step_height
	if test_move(raised, forward):
		return
	global_position.y += step_height
```

## Tie soft skin to its own posed place with zero-length springs, not to a point below it

**Applies:** general · **Seen on:** Godot 4.8 (Jolt 5.6.0 in a GDExtension) · **Recorded cases:** 1

A spring of fixed length L from a skin vertex to an anchor below it has more than one rest
position. Press the vertex down by d, and it is just as relaxed lying over sideways by
`sqrt(L*L - (L-d)*(L-d))`. A hand that presses straight down then drags the skin aside and curls
it up. Give each vertex a spring of length zero to the place its bones put it. That has one rest
position, and its stiffness alone says how far the skin gives.

## Decide inside or outside of a mesh by its winding number, not by the nearest face's normal

**Applies:** general · **Seen on:** Godot 4.8 · **Recorded cases:** 1

"Find the nearest triangle, look which side of it the point is on" fails wherever a surface folds
or has a sharp edge: two faces are equally near, and one of them looks the other way. A point in
the open then counts as deep inside. Sum the solid angle of all faces instead (the winding
number): about 1 inside a closed surface, about 0 outside. It needs a closed surface, so cap
the holes or take a closed layer. It visits every face, so use it to check, or on a small region.

```gdscript
extends RefCounted
## About 1 inside a closed surface and 0 outside. `corners` holds three points per face,
## all faces wound the same way.


static func winding(point: Vector3, corners: PackedVector3Array) -> float:
	var sum: float = 0.0
	for i: int in range(0, corners.size(), 3):
		var a: Vector3 = corners[i] - point
		var b: Vector3 = corners[i + 1] - point
		var c: Vector3 = corners[i + 2] - point
		var reach: float = (
			a.length() * b.length() * c.length()
			+ a.dot(b) * c.length()
			+ b.dot(c) * a.length()
			+ c.dot(a) * b.length()
		)
		sum += 2.0 * atan2(a.dot(b.cross(c)), reach)
	return absf(sum) / (4.0 * PI)
```
