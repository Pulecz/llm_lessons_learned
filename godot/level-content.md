# Godot: level content

## Name left/right from the driver's seat

**Applies:** general · **Seen on:** Godot 4.7 · **Recorded cases:** 1

Any content named by direction (curve_left, wall_right, turn signs) is named
from the player's point of view while travelling through it, never from the
map or editor view. Write the convention and the axis math into the design
doc before the first piece exists, and fix a wrong name the moment it is
found: piece ids become level-file vocabulary, and after user levels exist
the inversion is permanent.

```gdscript
# right-handed, Y up: right = forward x up
static func driver_right(forward: Vector3) -> Vector3:
	return forward.cross(Vector3.UP).normalized()
```

## Read a .tscn Transform3D as basis rows, not axis columns

**Applies:** godot · **Seen on:** Godot 4.7.2 · **Recorded cases:** 1

In a `.tscn` or `.tres`, `Transform3D(a, b, c, d, e, f, g, h, i, ox, oy, oz)` lists the basis
row by row. The first three numbers are the x components of the X, Y and Z axes, so
`basis.x` is `(a, d, g)`. Text written or read as if `(a, b, c)` were the X axis transposes
the basis: a rotation turns the other way, and a slope runs backwards. Read or build the
transform in code through `Basis(x_axis, y_axis, z_axis)` (its arguments are columns), and
test the placed geometry, not the numbers.

```gdscript
# BAD: takes the first three numbers as the X axis
var x_axis := Vector3(n[0], n[1], n[2])
```

```gdscript
# The twelve numbers of a .tscn Transform3D(...), in file order.
static func transform_from_tscn_numbers(n: PackedFloat64Array) -> Transform3D:
	var x_axis := Vector3(n[0], n[3], n[6])
	var y_axis := Vector3(n[1], n[4], n[7])
	var z_axis := Vector3(n[2], n[5], n[8])
	return Transform3D(Basis(x_axis, y_axis, z_axis), Vector3(n[9], n[10], n[11]))
```
