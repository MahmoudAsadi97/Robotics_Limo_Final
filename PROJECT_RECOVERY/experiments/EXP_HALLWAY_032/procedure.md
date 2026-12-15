# Stationary hallway monitor · 14 December 2026

Mahmoud requested a white dashboard and will operate the real test himself. Codex prepared the [viewer](../../../testing/integration/hallway.py) and [interface](../../../testing/integration/hallway.html) for Person B in a private Mahmoud_Dev checkout based on d4a9325. The black box is the initial example. This record covers software tests only. No live acquisition, chassis startup or command occurred in 032.

## Run on limo003520

Use the published Mahmoud_Dev checkout. This session used `/home/student/limo-review.68GhPSdX/project`. Forward robot TCP port 8767 in VS Code Remote SSH under **Ports**. Use the forwarded localhost address. It normally opens at http://127.0.0.1:8767/. Keep the terminal open. Ctrl+C ends the session. Closing the tab alone does not stop the processes. A new run creates a private directory under the operator's home with session identity, checks, detector responses, timings and frame hashes. Keep any PNG captures and raw logs private. Do not share the forwarded port publicly.

Optional display rehearsal from the repository root, with no Docker, sensors or ROS graph.

```bash
bash testing/integration/hallway.sh --demo
```

For the physical test use a stationary LIMO with its camera and scanner free. Check the Tmini connects to the labeled scanner port. Keep the hallway clear of foot traffic and keep the box out of the walking path. Stop the demo first. Run this in the robot terminal.

```bash
bash testing/integration/hallway.sh --hallway --seconds 300 --target 'black box'
```

1. Observe the hallway without the box for a few seconds. Wait for the model to load. Record any false matches.
2. Place the box in a clear forward view around 1–2 m from the camera. Compare the outline, score and measured surface range against the actual placement. Try a second position and remove it again. Keep the chassis stationary. A hidden object requires another viewpoint.
3. The score filter starts at 0.10. For diagnostic review slide it to 0.05. Changing this filter only changes the display. The camera view uses the exact scored image, even if a newer one is available. The minimap uses a separate LiDAR sample. Compare ages. Missing or spread-out depth yields no range. Values over 250 ms are for inspection only.
4. Type another short object description and click **Apply target** to replace the queries. With the default target, NanoOWL compares a black box and carrying case against chair and monitor labels. Overlapping proposals are consolidated at IoU above 0.45. Amber denotes an overlapping, equal or higher competing score. Up to eight candidate regions are displayed. These are uncalibrated model scores. The earlier black-box navigation filter is unchanged. No outputs go to any motion or mission topic.
5. Freeze holds the display. Save PNG downloads the annotated image. Export readings downloads the best raw target score and associated measurements per displayed frame, up to 3,000 rows since a target change or history clear. Zero denotes no target returned at the 0.05 worker cutoff. The age and round trip times use different clocks and scopes. Inspect the terminal and local end and release records after stopping.

## Reading the maps

**LiDAR** plots returns in scanner coordinates. **Targets** plots each resolved surface at its approximate camera range and horizontal bearing. The plots have separate origins. The images alone cannot place an object in a room map. **Room map** draws the occupancy grid and a same-frame Nav2 path. **Travel** draws odometry samples relative to the most recent robot position, with odometry axes. It resets on frame changes. A stationary session does not provide room mapping, localization or travel.

For an existing, separately commissioned Jazzy session on loopback domain 93, `bash testing/integration/hallway.sh --observe` subscribes to registered camera streams, /scan, /map, /plan, /odom and /mission/state. This mode starts a local detector and subscriber only. It needs free GPU memory. Do not compete with another detector on a loaded device. Neither mode starts a base, maps the room or initiates navigation.

## Environment and verification

Orin Nano, L4T 35.4.1, Python 3.8.10, Foxy message classes on the host. The viewer requires the local Docker images pinned in course_camera.sh, course_scan.sh, course_export.sh and box_gpu.sh, plus the NanoOWL cache and engine from [031](../EXP_SCENE_031/procedure.md). Domain 94 isolates the stationary run from the earlier course. It checks for existing sensor and control publishers before starting. The scanner image on this unit differs from the original unit. Its driver SHA-256 matches the historical driver. The scanner runs with auto reconnect disabled. The network-disabled GPU worker uses the pinned local engine. The export path uses a private Unix socket without a return publisher in either viewing mode.

Tests below used no camera or scanner device. A separate disposable exporter with Docker networking disabled sent its idle marker. Stopping it immediately initially interrupted ROS subscription setup with an invalid context error. Moving the ready message after subscriptions fixed the race on repeat. WebKit under Xvfb displayed the demo, freeze, target view, changed query, absent target and waiting map states. The [test transcript](checks.txt) covers message decoding, depth, timing, duplicate and conflict handling, odometry and same-frame plan overlay.

```bash
cd testing/integration
source /opt/ros/foxy/setup.bash
python3 -B -m unittest discover
bash course_camera.sh inspect
bash course_scan.sh hallway-check
```

Three uniform synthetic RGB8 frames of pixel values 0, 1 and 2 were sent through the resident worker on this Jetson. The detector and host checked the matching digests. The measured round trips were 723, 74 and 103 ms for black box, black box and a red bottle respectively. Zero candidates on each. These three observations do not establish throughput or recognition accuracy. TensorRT warned about engine portability as in 031. Physical RGB-D and LiDAR together on this unit, hallway detection, live maps and navigation remain unverified. Keep real results in a new experiment directory. Find the publication using `git log -1 --format=%H -- PROJECT_RECOVERY/experiments/EXP_HALLWAY_032/procedure.md`.
