# Stationary object queries on a second Jetson

On 14 December 2026 at 18:05 China time, Mahmoud requested the room as it was. Codex ran one bounded observation on limo003520 for Person B under the [standing stationary authorization](../../TEST_APPROVALS.md). The working tree was a private Mahmoud_Dev clone of 70f6ad5 because a shell occupied the original. The [report](live-01/report.json) records source hashes, checks and timings. To identify the published revision use `git log -1 --format=%H -- PROJECT_RECOVERY/experiments/EXP_SCENE_031/procedure.md`.

## What ran

The host was an Orin Nano Developer Kit with L4T 35.4.1 and Python 3.8.10. The previous Jetson's LeLaN and ONNX files were unavailable at the recorded paths. The local NanoOWL image matched the original image ID but the TensorRT engine hash differed. The new [probe](../../../testing/integration/scene_probe.py) checks engine and OWL-ViT cache revision. The original black-box detector and motion logic retain their existing filters.

The [fixture pipeline](fixture-01/result.json) and [host wrapper rehearsal](fixture-02/report.json) used the same deterministic synthetic RGB digest and produced zero proposals. The live precheck verified host, branch, remote, primary Dabai DC1 identity, visible owners, conflicting containers and controller/service checks. The nonroot, network-disabled camera container has only video0 mapped and an eight-second deadline. It decoded one 640×480 MJPEG frame and closed before inference. [Camera events](live-01/camera.txt) and the repeated ownership check passed. The separate offline GPU container has a 65-second deadline and checks device isolation. Neither container can access ROS peers or the chassis serial port. Zero command publications. No running containers or visible camera owners remained afterwards.

From the published branch, with the pinned camera and NanoOWL Docker images already available and the local model cache under ~/nanoowl-engines, run the synthetic check first. Use the second command only on the indicated stationary unit with the camera free.

```bash
objects=('a chair' 'a bottle' 'a backpack' 'a computer monitor' 'a table' 'a cup' 'a cardboard box' 'a laptop')
python3 -B testing/integration/inspect_scene.py --preview "${objects[@]}"
python3 -B testing/integration/inspect_scene.py --stationary-host limo003520 --preview "${objects[@]}"
```

Each call prints a new private directory. Keep preview.png there. Omit --preview for numeric results only. The first fixture used the EXP_VLA_006 camera.sh fixture pipe directly into box_gpu.sh --scene with the same prompts. The integration suite passed 28 tests including four scene checks with Foxy Python and library paths set. Restore from Git plus local engine/cache and pinned images. Only compact records travel with Git.

## Interpretation

At a diagnostic score cutoff of 0.10 and minimum box width and height of 12 pixels, the detector returned four chair proposals, five backpack proposals and one table proposal. Best scores were 0.413, 0.164 and 0.114 respectively. Chair boxes 2 and 3 overlap substantially. These are unverified regions, with no count of distinct objects or ground truth. An empty result for a prompt cannot establish absence. The elapsed GPU process time was 21.10 s, including startup. The first text and image query took 0.685 s after loading. Both exceed the earlier 250 ms observation budget. TensorRT warned about engine portability and the [GPU log](live-01/gpu.txt) preserves the other warnings.

Next compare present, removed and distractor scenes for a named object, consolidate duplicate regions and verify fresh registered depth and LiDAR on this unit. Mahmoud clarified that the black box was an example. Searching from additional viewpoints is an extension to visible-object approach. A turn can reveal an object outside the field of view. A target behind furniture may require travel to another viewpoint. Give searches a finite stop condition and report “not found” when no view confirms the target. No chassis commissioning, motion, search, training data or policy evaluation occurred here.
