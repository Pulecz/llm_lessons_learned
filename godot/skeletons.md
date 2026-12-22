# Godot: skeletons

## In a SkeletonModifier3D, never set a bone, read a global pose, and set the bone again

**Applies:** godot · **Seen on:** Godot 4.7.2 · **Recorded cases:** 1

Inside `_process_modification_with_delta`, take this order: a bone is set, then any
`get_bone_global_pose()` is read, then the same bone is set again. Godot then blends that bone
from its first setting, not from the pose the modifier received. At `influence` 0 the bone
shows the first setting instead of the animation, and at 0.5 it sits halfway between the two
settings. Two other orders are harmless: setting a bone twice with no read between, and reading
after the last setting. So do the reads first, compute every bone's pose, and set each bone
once. A modifier faded by `influence` needs a test at influence 0 that the clip comes through
unchanged.

```gdscript
# BAD: below influence 1 the bone blends from its first setting, not from the clip
skel.set_bone_pose_rotation(bone, rest_rotation)
var parent_pose := skel.get_bone_global_pose(skel.get_bone_parent(bone))
skel.set_bone_pose_rotation(bone, turned_from(parent_pose))
```

```gdscript
extends SkeletonModifier3D
## Turns one bone about its parent's up axis: every read first, then one setting per bone.

@export var bone := 1
@export var turn_rad := 0.5


func _process_modification_with_delta(_delta: float) -> void:
	var skel := get_skeleton()
	if skel == null:
		return
	var parent := skel.get_bone_parent(bone)
	var parent_basis := Basis.IDENTITY
	if parent >= 0:
		parent_basis = skel.get_bone_global_pose(parent).basis.orthonormalized()
	var rest := Basis(skel.get_bone_rest(bone).basis.get_rotation_quaternion())
	var global_rest := parent_basis * rest
	var turned := Basis(global_rest.y.normalized(), turn_rad) * global_rest
	skel.set_bone_pose_rotation(bone, (parent_basis.inverse() * turned).get_rotation_quaternion())
```

## Generate one scene per GLTFState: a second generate_scene renames every bone

**Applies:** godot · **Seen on:** Godot 4.7.2 · **Recorded cases:** 1

`GLTFDocument.generate_scene(state)` can be called again on a `GLTFState` that is already
filled. It returns a new, valid scene, but every bone in it gets a `_2` suffix: `spine_01`
becomes `spine_01_2`, and the third call gives `spine_01_2_2`. Code that finds bones by name
then finds nothing, and the generate call reports no error. That covers `find_bone`, IK and
retarget settings, bone attachments and a `SkeletonProfile`. To build a model twice, read the
file into a new `GLTFState` each time, or keep the first build and reuse it.

```gdscript
# BAD: the second scene's bones are named root_2, pelvis_2, spine_01_2, ...
var first := doc.generate_scene(state)
var second := doc.generate_scene(state)
```

```gdscript
extends RefCounted
## Builds a glTF file's scene from a new GLTFState on every call.


static func build(path: String) -> Node:
	var doc := GLTFDocument.new()
	var state := GLTFState.new()
	var err := doc.append_from_file(path, state)
	if err != OK:
		push_error("cannot read %s (error %d)" % [path, err])
		return null
	return doc.generate_scene(state)
```

## Skeleton3D.advance() only queues the modifiers: send NOTIFICATION_UPDATE_SKELETON to run them now

**Applies:** godot · **Seen on:** Godot 4.8 · **Recorded cases:** 1

With `modifier_callback_mode_process` set to manual, `advance(delta)` reads as "run the modifiers
for this much time". It only marks the skeleton as due: the modifiers run once at the end of
the frame, however often it was called. A driver that steps a simulation, an offline renderer or
a test that needs one solve per call sends `NOTIFICATION_UPDATE_SKELETON` right after it.

```gdscript
extends Skeleton3D
## Runs every modifier once per call, now, instead of once at the frame's end.


func _ready() -> void:
	modifier_callback_mode_process = Skeleton3D.MODIFIER_CALLBACK_MODE_PROCESS_MANUAL


func solve(delta: float) -> void:
	advance(delta)
	notification(Skeleton3D.NOTIFICATION_UPDATE_SKELETON)
```

## Never take a rig's rest pose for its bind pose: move a vertex by rest times bind before measuring it

**Applies:** godot · **Seen on:** Godot 4.8 · **Recorded cases:** 1

A mesh's stored vertices are where the skin was when it was bound. The skeleton's rest is where
the bones stand with no pose. A glTF file stores the two separately, and nothing makes them
agree. Code that mixes them (a vertex from the mesh, a bone from `get_bone_global_rest`) measures
distances that exist in neither. Move the vertex first, by the weighted sum of
`get_bone_global_rest(bone) * skin.get_bind_pose(bind)`, or by the global pose for the skin as
drawn.

```gdscript
extends RefCounted
## Where a skin's binds stand in the skeleton's rest, one transform per bind.


static func rest_from_bind(skeleton: Skeleton3D, skin: Skin) -> Array[Transform3D]:
	var out: Array[Transform3D] = []
	for i: int in skin.get_bind_count():
		var bone: int = skin.get_bind_bone(i)
		if bone < 0:  # an imported skin may name its bones instead
			bone = skeleton.find_bone(skin.get_bind_name(i))
		out.append(skeleton.get_bone_global_rest(bone) * skin.get_bind_pose(i))
	return out
```

## Set IterateIK3D.deterministic when a pose is saved or replayed, and raise its iterations with it

**Applies:** godot · **Seen on:** Godot 4.8 · **Recorded cases:** 1

`FABRIK3D`, `CCDIK3D` and the other `IterateIK3D` solvers have `deterministic = false`: each
frame starts from the solver's last result, so the pose depends on the way the target took, not
only on where it is. If targets are saved, replayed, undone or rendered to video, set it to true.
The solver then goes the whole way in one frame, and the defaults (4 iterations, 2 degrees each)
stop far short, so raise `max_iterations` and `angular_delta_limit` in the same change.

```gdscript
extends RefCounted
## Makes a chain's pose depend on its target alone.


static func repeatable(solver: IterateIK3D) -> void:
	solver.deterministic = true
	# It now goes the whole way in one frame; the defaults, 4 steps of 2 degrees, stop short.
	solver.max_iterations = 30
	solver.angular_delta_limit = deg_to_rad(4.0)
```

## Solve an IK chain that starts at a shared parent before the chains that hang on that parent

**Applies:** godot · **Seen on:** Godot 4.8 · **Recorded cases:** 1

`SkeletonModifier3D` children run in tree order, and each sees the bones as the one before left
them. A chain turns its root bone too. So a spine chain that starts at the hips, run after the leg
IK, turns the hips and swings the finished legs off their targets. Put the chain that starts
highest first in the tree, and start it below the shared bone when that bone should not turn.
Test it by moving one chain's target and measuring the ends of the others.

```gdscript
extends RefCounted
## Runs `chain` before every other modifier: they run in the order of the tree.


static func solve_first(skeleton: Skeleton3D, chain: SkeletonModifier3D) -> void:
	skeleton.move_child(chain, 0)
```
