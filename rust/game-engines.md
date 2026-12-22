# Rust: game engines

## Never hand Bevy an empty mesh: hide the entity (0.19 logs `slab_allocator: Use-after-free`)

**Applies:** rust · **Recorded cases:** 1

Bevy 0.19's mesh allocator (`bevy_render/src/mesh/allocator.rs`, `allocate_meshes`) skips a
mesh whose vertex data is 0 bytes, then copies every extracted mesh, the skipped one included,
and logs `ERROR bevy_render::slab_allocator: Use-after-free: attempted to copy element data for
an unallocated key`. Nothing draws wrong, but a scene that rebuilds a mesh per frame or per
step floods the log, and the message reads like memory corruption. When a rebuilt mesh would
have no vertices, keep the old handle and set the entity's `Visibility::Hidden`; check with
`Mesh::count_vertices() == 0`. When an engine logs an error about its own state, read the
function that logs it before guessing at drivers or the GPU.

```rust
// BAD: an empty mesh goes to the allocator every rebuild
*mesh = Mesh3d(meshes.add(links_mesh(run, year)));
```

The fix: build the mesh first; if `new.count_vertices() == 0`, set `*visibility =
Visibility::Hidden` and leave the handle; else add it and set `Visibility::Inherited`.

## Bevy 0.19 can present a swapchain image it never drew while a pipeline compiles: keep the camera off for the first frames

**Applies:** rust · **Recorded cases:** 1

While the upscaling pipeline is not built yet, Bevy 0.19's upscaling node
(`bevy_core_pipeline-0.19.0/src/upscaling/node.rs:76`) returns without touching the swapchain;
only macOS gets a dummy pass. The window's image is then presented untouched, and Vulkan's
validation layer logs `VUID-VkPresentInfoKHR-pImageIndices-01430` (an image presented in
`VK_IMAGE_LAYOUT_UNDEFINED`), sometimes with `VUID-vkAcquireNextImageKHR-semaphore-01286`. A
window that no active camera covers is cleared by Bevy itself (`handle_uncovered_swap_chains`,
`bevy_render` `schedule.rs:242`), so a camera spawned with `is_active: false` and switched on
after a few frames never shows an untouched image. With `RenderPlugin {
synchronous_pipeline_compilation: true, .. }`, the pipeline asked for in the first active frame
is built in that frame. Hiding the lines with `WGPU_VALIDATION=0` hides real presents of garbage.

```rust
// BAD: the camera is active in frame 1, before its upscaling pipeline exists
commands.spawn((Camera3d::default(), Camera::default()));
```

The fix: spawn it with `Camera { is_active: false, ..default() }`, count frames in an `Update`
system with a `Local<u32>`, set `is_active = true` after 3, and set
`synchronous_pipeline_compilation: true` on `RenderPlugin`.

## A strip mesh along a polyline drops zero-length pieces first: `normalize_or_zero` gives a doubled point zero width, and no error

**Applies:** rust · **Recorded cases:** 1

A road, a rail bed or a trail drawn as a triangle strip takes a direction at each point from
its neighbour and puts one edge to each side. Where two neighbours are the same point there is
no direction. glam's `normalize_or_zero` then returns the zero vector: no NaN, no panic, no
log line, and both edges sit on the centre line. The strip tapers to nothing between the last
good point and the doubled one. Drop every point that repeats the one before it, measured in
the plane the direction is taken in, before building the strip; a line left with fewer than
two points draws nothing. Do it in the mesh builder even when the doubled point is a defect of
whatever made the line: imported data carries doubles too. Give the builder a test with a
doubled end point and assert the width of every cross-section. Then fix the maker too, so other
readers of the line get a direction: a cut of a polyline leaves no piece shorter than a floor
(a stored point within it before the cut gives way to the cut point, one within it after is
dropped). Near points count, not only exact doubles: `f32` coordinates 16 km from the origin
step about 2 mm, so the direction of a piece under 1 cm is mostly rounding.

```rust
// BAD: for a doubled point dir is zero, so side is zero and the strip has no width
let dir = (pts[i + 1] - pts[i]).with_y(0.0).normalize_or_zero();
let side = Vec3::new(-dir.z, 0.0, dir.x) * half;
```

```rust
/// The points with every repeat of the one before dropped (`min`: the shortest piece kept).
pub fn distinct(points: &[[f32; 2]], min: f32) -> Vec<[f32; 2]> {
    let mut out: Vec<[f32; 2]> = Vec::new();
    for &p in points {
        let apart = |q: &[f32; 2]| (p[0] - q[0]).hypot(p[1] - q[1]) > min;
        if out.last().is_none_or(apart) {
            out.push(p);
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_doubled_end_point_is_dropped() {
        let line = [[900.0, 1000.0], [1000.0, 1000.0], [1000.0, 1000.0]];
        assert_eq!(distinct(&line, 0.01), vec![[900.0, 1000.0], [1000.0, 1000.0]]);
    }
}
```

## A resource written every frame makes `is_changed()` true every frame: guard costly work by its own input, and measure at the size the gate names

**Applies:** rust · **Caught by:** a frame-time flight over the full map size · **Recorded cases:** 1

Bevy's `is_changed()` says somebody took the value mutably, not that it is different. One term in
the guard that is written each frame (a clock, a camera, anything a system assigns without
`set_if_neq`) turns `if a.is_changed() || clock.is_changed()` into "always". Split the work: format
the cheap part (the hour) each frame, and compute the costly part (counts over all cells) once per
new input, in a task. For a snapshot that arrives now and then, keep one slot: at most one
`AsyncComputeTaskPool` task on its way, the newest input waits for it, nothing queues up.

Two more costs look like the renderer's and are not: a large mesh rebuilt on each snapshot (its
upload is one long frame), and the benchmark's own bookkeeping. Before touching shaders or shadows,
add `RenderDiagnosticsPlugin` and compare the GPU time per pass with the frame time.
