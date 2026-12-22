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
