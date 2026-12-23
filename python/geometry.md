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

## Give a picture its corners before `gdal_translate -of AAIGrid`: without them the rows come out bottom first

**Applies:** python · **Seen on:** GDAL 3.13.4 · **Caught by:** a test with a picture whose rows all differ · **Recorded cases:** 1

A PNG or PGM without georeferencing has no north. GDAL then treats its rows as going up, and
the text grid (`AAIGrid`, handy because it needs no numpy) starts with the picture's **last**
row. A program that knows from its own metadata that the first row is north gets a mirrored
grid, with no warning. Hand GDAL the corners with `-a_ullr`, and the order stays. Test it on a
picture in which no two rows are equal, and check real data against a second source.

GDAL picks the reader by a file's content, not by its name: a `.png` from someone else can hold a
VRT document, whose pixels come from any other file it names. Say the format with `-if`, and give
an absolute path, which is never an option.

```python
import pathlib
import subprocess
import tempfile


def rows(picture: str, driver: str, h: int, *corners: str) -> list[list[int]]:
    """The last `h` lines of the grid. driver: the one format to read, "PNG" or "PNM"."""
    path = str(pathlib.Path(picture).resolve(strict=True))
    out = subprocess.run(["gdal_translate", "-q", "-if", driver, "-of", "AAIGrid", *corners, path, "/vsistdout/"],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True).stdout
    return [[int(v) for v in line.split()] for line in out.splitlines()[-h:]]


with tempfile.TemporaryDirectory() as d:
    p = pathlib.Path(d, "t.pgm")
    p.write_bytes(b"P5\n2 2\n255\n" + bytes([1, 2, 3, 4]))
    assert rows(str(p), "PNM", 2) == [[3, 4], [1, 2]]  # mirrored
    assert rows(str(p), "PNM", 2, "-a_ullr", "0", "2", "2", "0") == [[1, 2], [3, 4]]
    up = pathlib.Path(d, "up.png")  # a VRT document under a picture's name
    up.write_text('<VRTDataset rasterXSize="2" rasterYSize="2"><VRTRasterBand dataType="Byte" band="1"><SimpleSource>'
                  f"<SourceFilename>{p}</SourceFilename></SimpleSource></VRTRasterBand></VRTDataset>")
    try:
        raise AssertionError(f"pixels of another file: {rows(str(up), 'PNG', 2)}")
    except subprocess.CalledProcessError:
        pass
```
