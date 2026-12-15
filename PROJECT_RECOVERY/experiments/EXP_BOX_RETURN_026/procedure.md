# Find Mahmoud’s black box and return home

The requested real mission saves the start location and heading, searches the course even when the box begins outside the camera view, avoids obstacles, stops at the identified box and plans a new return route. Hardware status at publication: the physical viewer received a 640×480 Dabai camera frame; chassis travel was zero. On the observed domain 16 there were no live ROS map, scan, odometry, plan or mission publishers. The private round-trip test is a software rehearsal.

## View the real robot from a laptop

The viewer binds only to the Jetson's loopback interface on port 8766. In VS Code Remote SSH open **Ports → Forward a Port → 8766 → Open in Browser**. Alternatively, from a local laptop terminal use the same host alias as the working SSH session:

```bash
ssh -N -L 8766:127.0.0.1:8766 student@limo003367
```

Open `http://127.0.0.1:8766` on that laptop. To start the viewer following a new login:

```bash
cd /home/student/limo_nav_mahmoud_session
bash testing/integration/live_view.sh --domain 16 --snapshot
```

If it is already serving port 8766, forward the existing port. Match the viewer domain and DDS discovery settings to the running stack. The separate Jazzy lab profile defines domain 42. The camera, occupancy map, scan, odometry, global path and mission state are discovered by message type. Where more than one candidate exists the panel lists the options. Use the actual topics via `--camera`, `--map`, `--scan`, `--odom`, `--plan` and `--mission`. The map displays the occupancy grid as received. The laser panel shows valid returns out to four metres, beam counts and the nearest measured return. Each panel shows the source, age and available frame information. A label of “Waiting for publisher” is a missing stream. Map updates can be infrequent in a stationary scene.

Click **Detect black box in current frame** to run NanoOWL on a fresh displayed frame. The separate result panel shows amber rectangles and scores for appearance candidates. The stored annotated frame carries its own age. Click **Capture local LiDAR map** to acquire a five-second scanner observation if the scanner is free. The local view plots the final scan at 2 cm/pixel. Dark points are measured returns, white lines are the observed rays and gray cells are unknown. This scan is relative to the laser. The separate ROS map panel waits for the mapped world frame. Both buttons operate without wheel commands.

The viewer subscribes to an active ROS camera. With `--snapshot` it can also acquire periodic frames from the free Dabai while a browser is open and there is no ROS camera source. It checks hardware ownership and releases the camera after each capture. Drop that option to obtain a strictly ROS-subscriber-only viewer. Browser traffic stays inside the SSH tunnel. The viewer keeps images in RAM. A separate private ROS publisher fixture verified delivery of actual message types for raw camera to JPEG, transient-local map to PNG and scan to PNG.

## Identity, search and return

The open-vocabulary NanoOWL worker uses the pinned local TensorRT engine and cached Google OWL-ViT weights. Its two positive prompts are a black box and a black rectangular carrying case. Chair and monitor detections provide contrast. A detection requires a score of at least 0.10 and at least 50% dark pixels in its central crop. In the operator's earlier classroom photograph the surviving case hypothesis was on the robot's screen. Keep every appearance-only result provisional. The two private photos were processed locally, with only numeric outputs retained.

For reliable instance identity, place the [assigned ArUco marker](box-marker.svg) on the box's visible face. Print at actual size, with an 80 mm black square and its white margin. Duplicate markers are ambiguous. A real-camera marker observation reports the image coordinates. A calibrated camera and synchronized robot transform are needed to turn them into a physical map goal. For an independent one-frame check with the camera free, use `python3 -B testing/integration/box_observe.py --stationary-camera --tag-only`. The real viewer requires no marker to display video.

The ROS fixture stores the home pose before search, uses a simulated 360° LiDAR and synthetic odometry to build a map with slam_toolbox, sweeps bounded viewpoints and renders a tagged face for the actual OpenCV marker decoder only when visible. Nav2 plans over an occupancy grid padded around unknown and occupied cells. The tracker checks its full disc footprint and updates scans and odometry during execution. Approach requires a fresh sighting before marking arrival. Return starts at the tracked arrival pose and restores the original heading. The absent case ends search and attempts a fresh route home. A blocked leg does not count as arrival. The simulated camera, range, layout, tracking dynamics and single extra search viewpoint do not validate classroom-wide coverage or physical braking.

```bash
d=PROJECT_RECOVERY/experiments/EXP_BOX_RETURN_026
bash testing/integration/run_ros.sh "$d/request.json" box
bash testing/integration/run_ros.sh "$d/absent-request.json" box
```

In earlier development runs the initial angular grid left the viewpoint unknown, and a centerline route intersected the modeled footprint. The tracker stopped that attempt. The recorded room uses denser synthetic beams and clearance-aware planning. The accepted trial uses a 0.205 m modeled body radius and 0.24 m planning dilation. [Round-trip record](round-trip.json) · [Absent box](absent.json) · [Original camera hypothesis](reference.json) · [Additional room control](room-control.json)

## Physical status

A person beside the robot can supervise. The independent physical stop, command-loss timeout, exclusive chassis route, calibrated target-to-map transform and reliable live localization are still unverified on this LIMO. The earlier real wide-field laser also returned obstacles within 3–6 cm. No platform configuration, driver or safety threshold was changed for this trial. There is no live-wheel mission entry point in this checkout. [Chassis commissioning](../../analysis/chassis_stop_readiness.md) · [Physical near-return evidence](../EXP_REAR_TARGET_024/procedure.md)
