# Godot: rendering

## Keep the Resource behind a RenderingServer RID alive while an instance uses it

**Applies:** godot · **Seen on:** Godot 4.7.2, 4.8 · **Recorded cases:** 1

`mesh.get_rid()` hands the RenderingServer a handle, not a reference: the RID does not keep the
`Mesh` (or its material) alive. When the last GDScript or Rust reference to the Resource goes,
the mesh is freed and every instance made with `instance_create2()` from it renders nothing,
with no error and no warning. Hold the Resource for as long as any instance uses its RID: a
member of the node that owns the instances, or a cache keyed by mesh.

```gdscript
# BAD: the mesh dies when this function returns; the instance draws nothing, silently
func spawn(pos: Vector3) -> RID:
	var mesh := BoxMesh.new()
	var inst := RenderingServer.instance_create2(mesh.get_rid(), get_world_3d().scenario)
	RenderingServer.instance_set_transform(inst, Transform3D(Basis(), pos))
	return inst
```

```gdscript
extends Node3D

var _mesh: BoxMesh = BoxMesh.new()  # lives as long as the instances made from it
var _instances: Array[RID] = []


func spawn(pos: Vector3) -> RID:
	var inst: RID = RenderingServer.instance_create2(_mesh.get_rid(), get_world_3d().scenario)
	RenderingServer.instance_set_transform(inst, Transform3D(Basis(), pos))
	_instances.append(inst)
	return inst


func _exit_tree() -> void:
	for inst: RID in _instances:
		RenderingServer.free_rid(inst)
	_instances.clear()
```

## Draw at the project's size when writing a movie: the writer stretches the window's picture without a word

**Applies:** godot · **Seen on:** Godot 4.8 · **Recorded cases:** 1

`--write-movie` takes the picture's size from `display/window/size/viewport_width` and `_height`
and scales whatever the window shows to it. If the window has another size (a tiling compositor,
a small screen, an off-screen runner), the pictures are resampled and their proportions change,
with no message; `--resolution` does not help. Set the root window's content scale to the
project's size in the scene that is filmed. For another size in one run, name a settings file in
`application/config/project_settings_override.movie`; it is read only when a movie is written.

```gdscript
extends Node
## In the scene that is filmed: the window draws at the project's size, whatever size it has.


func _ready() -> void:
	var window: Window = get_tree().root
	window.content_scale_mode = Window.CONTENT_SCALE_MODE_VIEWPORT
	window.content_scale_aspect = Window.CONTENT_SCALE_ASPECT_IGNORE
	window.content_scale_size = Vector2i(
		int(ProjectSettings.get_setting("display/window/size/viewport_width")),
		int(ProjectSettings.get_setting("display/window/size/viewport_height"))
	)
```

## After hiding a SubViewportContainer, set its SubViewport's update mode again: hiding disables it

**Applies:** godot · **Seen on:** Godot 4.8 · **Recorded cases:** 1

A `SubViewportContainer` sets its viewport's `render_target_update_mode` when its visibility
changes: `UPDATE_DISABLED` when hidden. Code that shows the viewport's texture elsewhere (a
full-screen view, a thumbnail, a film) then gets a black or frozen picture with no message. Set
the mode to `UPDATE_ALWAYS` after hiding. Set before it, it is overwritten.

```gdscript
extends RefCounted
## Hides a viewport's own frame and keeps the viewport drawing for whoever shows its texture.


static func hide_frame(box: SubViewportContainer, view: SubViewport) -> void:
	box.hide()  # sets the update mode to disabled
	view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
```

## With an off-centre camera, compute the pick ray yourself: project_ray_normal leaves the frustum offset out

**Applies:** godot · **Seen on:** Godot 4.8 · **Recorded cases:** 1

`Camera3D.set_frustum(size, offset, near, far)` with an offset moves the middle of the picture,
for example up when a bar covers the bottom of the screen. `unproject_position` counts the
offset; `project_ray_normal` does not. The picture is right and every mouse click lands
elsewhere, by more the larger the offset is. Compute the ray from the lens and the offset in one
function and give every caller that one. Test it as a round trip: `unproject_position` of a
ground point, then the ray through that pixel, must meet the same point.

```gdscript
extends Camera3D
## A camera whose middle lies above a bar that covers `bar_share` of the screen's height.

var bar_share := 0.0


func set_bar(share: float) -> void:
	bar_share = share
	var tall := 2.0 * near * tan(deg_to_rad(fov) / 2.0)
	set_frustum(tall, Vector2(0.0, -share / 2.0 * tall), near, far)


## The line of sight through a point of the screen.
func ray_through(at: Vector2) -> Vector3:
	var screen := get_viewport().get_visible_rect().size
	var half := tan(deg_to_rad(fov) / 2.0)
	var across := (at.x / screen.x * 2.0 - 1.0) * half * screen.x / screen.y
	var up := (1.0 - at.y / screen.y * 2.0 - bar_share) * half
	return (global_basis * Vector3(across, up, -1.0)).normalized()
```

## Draw many short effects from one MultiMesh with birth times, not from a node each

**Applies:** godot · **Seen on:** Godot 4.8 · **Recorded cases:** 1

Muzzle flashes, smoke and shells live for a fraction of a second and come by the hundred. A node
with a tween for each costs its creation, its removal and a script call a frame. Write each one
once into a fixed list of a `MultiMesh`, with the time it begins in the instance's custom data,
and let the shader move, grow and fade it from the clock. Nothing is done for it afterwards.
Colours given to `set_instance_color` reach the shader unconverted: pass
`color.srgb_to_linear()`, or they come out too pale.

```gdscript
extends MultiMeshInstance3D
## A ring of effects. The shader reads INSTANCE_CUSTOM (begin, life) and its own clock.

const ROOM := 1024

var _next := 0


func _ready() -> void:
	multimesh = MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_3D
	multimesh.use_colors = true
	multimesh.use_custom_data = true
	multimesh.mesh = QuadMesh.new()
	multimesh.instance_count = ROOM


func add(at: Vector3, width: float, color: Color, begins: float, life: float) -> void:
	multimesh.set_instance_transform(_next, Transform3D(Basis.from_scale(Vector3.ONE * width), at))
	multimesh.set_instance_color(_next, color.srgb_to_linear())
	multimesh.set_instance_custom_data(_next, Color(begins, life, 0.0, 0.0))
	_next = (_next + 1) % ROOM
```
