# Python: geometry

## Triangulate a polygon with constrained Delaunay: plain Delaunay ignores its outline

**Applies:** python · **Seen on:** shapely 2.1.2 to 2.2.0, GEOS 3.15.0 · **Caught by:** sum of triangle areas against `poly.area` · **Recorded cases:** 1

`shapely.ops.triangulate(poly)` triangulates the polygon's corner points as a point cloud: it
knows nothing of the outline. Filtering the result with "keep a triangle whose centroid lies in
the polygon" cannot repair that. Across a notch, a triangle that straddles the outline is
either kept (roofing over the notch) or dropped (a hole in the fill). Use
`shapely.constrained_delaunay_triangles(poly)` (shapely 2.1+, GEOS 3.10+): every polygon edge,
holes included, becomes a triangle edge, so the triangles cover the polygon exactly. GEOS
returns them clockwise; a mesh whose normals come from winding needs them flipped.

Test it with an area check on shapes that break the old path. Squares, L-shapes, combs and
a square with a square hole all pass the plain-Delaunay version. Watch the test fail on the
old code first: a random search over 5-point polygons found one in a few thousand tries.

```python
# BAD: Delaunay of the corner points; the centroid filter cannot restore the outline
from shapely.ops import triangulate
tris = [t for t in triangulate(poly) if poly.contains(t.centroid)]
```

```python
import shapely
from shapely.geometry import Polygon


def triangles(poly: Polygon) -> list[tuple]:
    """Triangles that cover `poly` exactly (holes kept), each counter-clockwise."""
    out = []
    for t in shapely.constrained_delaunay_triangles(poly).geoms:
        a, b, c = t.exterior.coords[:3]
        cross = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if cross:  # skip a zero-area triangle
            out.append((a, b, c) if cross > 0 else (a, c, b))  # GEOS returns them clockwise
    return out


notch = Polygon([(16, 9), (6, 18), (0, 5), (7, 16), (12, 0)])
assert abs(sum(Polygon(t).area for t in triangles(notch)) - notch.area) < 1e-9
```
