# Godot: 34 lessons

Written by a script from private notes; never edited here.

## Level content

- [Name left/right from the driver's seat](level-content.md#name-leftright-from-the-drivers-seat)
- [Read a .tscn Transform3D as basis rows, not axis columns](level-content.md#read-a-tscn-transform3d-as-basis-rows-not-axis-columns)

## Physics

- [Select the physics engine explicitly and assert it in a test](physics.md#select-the-physics-engine-explicitly-and-assert-it-in-a-test)
- [Never client-predict a body you cannot rewind and replay](physics.md#never-client-predict-a-body-you-cannot-rewind-and-replay)
- [Freeze a script-moved body in static mode and place it before add_child](physics.md#freeze-a-script-moved-body-in-static-mode-and-place-it-before-add_child)
- [Under Jolt, telescope a SliderJoint3D by opening its limits and driving the body, not by moving equal limits](physics.md#under-jolt-telescope-a-sliderjoint3d-by-opening-its-limits-and-driving-the-body-not-by-moving-equal-limits)
- [Under physics interpolation, place IK targets un-interpolated, from the skeleton as drawn](physics.md#under-physics-interpolation-place-ik-targets-un-interpolated-from-the-skeleton-as-drawn)
- [Set the default damps to 0 in a game with no air, and assert them](physics.md#set-the-default-damps-to-0-in-a-game-with-no-air-and-assert-them)
- [Step a CharacterBody3D up only over what is steeper than floor_max_angle](physics.md#step-a-characterbody3d-up-only-over-what-is-steeper-than-floor_max_angle)
- [Tie soft skin to its own posed place with zero-length springs, not to a point below it](physics.md#tie-soft-skin-to-its-own-posed-place-with-zero-length-springs-not-to-a-point-below-it)
- [Decide inside or outside of a mesh by its winding number, not by the nearest face's normal](physics.md#decide-inside-or-outside-of-a-mesh-by-its-winding-number-not-by-the-nearest-faces-normal)

## Rendering

- [Keep the Resource behind a RenderingServer RID alive while an instance uses it](rendering.md#keep-the-resource-behind-a-renderingserver-rid-alive-while-an-instance-uses-it)
- [Draw at the project's size when writing a movie: the writer stretches the window's picture without a word](rendering.md#draw-at-the-projects-size-when-writing-a-movie-the-writer-stretches-the-windows-picture-without-a-word)
- [After hiding a SubViewportContainer, set its SubViewport's update mode again: hiding disables it](rendering.md#after-hiding-a-subviewportcontainer-set-its-subviewports-update-mode-again-hiding-disables-it)
- [With an off-centre camera, compute the pick ray yourself: project_ray_normal leaves the frustum offset out](rendering.md#with-an-off-centre-camera-compute-the-pick-ray-yourself-project_ray_normal-leaves-the-frustum-offset-out)
- [Draw many short effects from one MultiMesh with birth times, not from a node each](rendering.md#draw-many-short-effects-from-one-multimesh-with-birth-times-not-from-a-node-each)

## Skeletons

- [In a SkeletonModifier3D, never set a bone, read a global pose, and set the bone again](skeletons.md#in-a-skeletonmodifier3d-never-set-a-bone-read-a-global-pose-and-set-the-bone-again)
- [Generate one scene per GLTFState: a second generate_scene renames every bone](skeletons.md#generate-one-scene-per-gltfstate-a-second-generate_scene-renames-every-bone)
- [Skeleton3D.advance() only queues the modifiers: send NOTIFICATION_UPDATE_SKELETON to run them now](skeletons.md#skeleton3dadvance-only-queues-the-modifiers-send-notification_update_skeleton-to-run-them-now)
- [Never take a rig's rest pose for its bind pose: move a vertex by rest times bind before measuring it](skeletons.md#never-take-a-rigs-rest-pose-for-its-bind-pose-move-a-vertex-by-rest-times-bind-before-measuring-it)
- [Set IterateIK3D.deterministic when a pose is saved or replayed, and raise its iterations with it](skeletons.md#set-iterateik3ddeterministic-when-a-pose-is-saved-or-replayed-and-raise-its-iterations-with-it)
- [Solve an IK chain that starts at a shared parent before the chains that hang on that parent](skeletons.md#solve-an-ik-chain-that-starts-at-a-shared-parent-before-the-chains-that-hang-on-that-parent)

## Testing

- [Contract tests must sample interiors, not only joins](testing.md#contract-tests-must-sample-interiors-not-only-joins)
- [Take the tick length from physics_ticks_per_second before the first physics frame](testing.md#take-the-tick-length-from-physics_ticks_per_second-before-the-first-physics-frame)
- [Run a headless check that reaches an autoload as a scene, not with godot -s](testing.md#run-a-headless-check-that-reaches-an-autoload-as-a-scene-not-with-godot--s)
- [Read a SkeletonModifier3D's result during skeleton_updated, and set its targets outside it](testing.md#read-a-skeletonmodifier3ds-result-during-skeleton_updated-and-set-its-targets-outside-it)
- [Under GUT 9.6, a GDScript warning logged inside a test fails it](testing.md#under-gut-96-a-gdscript-warning-logged-inside-a-test-fails-it)
- [Expect one Jolt job-system warning per --fixed-fps headless run, and compare a run without the flag before chasing it](testing.md#expect-one-jolt-job-system-warning-per---fixed-fps-headless-run-and-compare-a-run-without-the-flag-before-chasing-it)
- [Give a UI's headless check a layout check pinned to the base size, and still read a frame](testing.md#give-a-uis-headless-check-a-layout-check-pinned-to-the-base-size-and-still-read-a-frame)
- [Fail a Godot gate on any ERROR line it does not expect: the engine logs a failed call and runs on](testing.md#fail-a-godot-gate-on-any-error-line-it-does-not-expect-the-engine-logs-a-failed-call-and-runs-on)
- [Count a render check's pixels by a colour the background cannot produce](testing.md#count-a-render-checks-pixels-by-a-colour-the-background-cannot-produce)
- [Judge an undo by what is on screen after the next frame, not by the undo entry](testing.md#judge-an-undo-by-what-is-on-screen-after-the-next-frame-not-by-the-undo-entry)
- [After adding a class_name, run godot --headless --import once before any headless run](testing.md#after-adding-a-class_name-run-godot---headless---import-once-before-any-headless-run)
- [Free the characters before quit() in a headless gate that fails on ERROR lines](testing.md#free-the-characters-before-quit-in-a-headless-gate-that-fails-on-error-lines)
