# Final test preparation for the closest black box

On 11 December 2026 Mahmoud requested a physical course consisting of a clockwise half-turn, the opposite half-turn, approach to the nearest observed box and return to the original pose. The software was prepared on limo003367. All turn and navigation actions reported here ran on a private ROS graph with synthetic sensors. The physical check queried the existing graph on domain 16 and returned exit status 2. Zero chassis commands were sent. The historical assignment supplied the approach of saving and checking the home pose. This course uses NanoOWL, registered depth, localization and Nav2. Separate LeLaN experiments cover learned policy inference.

## Current Jetson and new SSH sessions

The tested checkout is `/home/student/limo_nav_mahmoud_session` on branch `Mahmoud_Dev`. On this Jetson the prepared overlay is `/home/student/limo-final-stack.QsLEBRjv`. Inside the pinned classroom image it must be mounted at `/course`. The real sensor dashboard is served on the robot's loopback port 8766. The existing laptop forward opens at port 18766. When the matching publishers are active, it shows the ROS map, scan, odometry, plan and mission state. The separate nearest-box button requests a standalone camera capture and requires the direct camera to be free. During the mission, the ROS perception node owns no camera devices and uses the continuous ROS images instead.

### Start the live dashboard and sensor streams

In the robot terminal, start the bounded camera, LiDAR and NanoOWL session. Keep the terminal open. The default duration is 120 seconds. A cold model start can take tens of seconds. The terminal prints a health report every ten seconds and reports stream loss and recovery during the run. Set `LIMO_SENSOR_SECONDS` to a duration from 20 to 600 seconds. The command owns the two sensor interfaces for that interval. Ctrl-C closes the session and restores direct camera access.

```bash
cd /home/student/limo_nav_mahmoud_session
LIMO_SENSOR_SECONDS=300 bash testing/integration/final_test.sh sensors
```

Open the existing forwarded dashboard at `http://127.0.0.1:18766/` on the laptop. During the session the forward camera, the LiDAR plot and the live black-box overlay update automatically. Each overlay shows the image used for that inference. Labels give detector scores and measured optical surface ranges where resolved. An empty observation has zero candidates. When starting from a fresh login, start the viewer once in a second robot terminal if nothing is listening on port 8766.

```bash
cd /home/student/limo_nav_mahmoud_session
bash testing/integration/live_view.sh --domain 16 --snapshot
```

For a new laptop tunnel, run `ssh -o ExitOnForwardFailure=yes -N -L 18766:127.0.0.1:8766 student@<robot-address>` on the laptop using the address from the working SSH session. Reuse an existing forward when it is already listening on 18766.

The Jazzy camera and scanner run on loopback domain 93. The host Foxy display and detector run on domain 16. A local socket carries sensor measurements with original acquisition timestamps to Foxy and returns box observations to Jazzy. The viewer can receive room maps, odometry, plans and mission state when their native sources publish. The LiDAR view shows individual scans. A room map requires active localization or mapping with the calibrated robot frames and odometry.

While the sensor terminal is still running, a separate robot terminal can query the Jazzy mission graph.

```bash
cd /home/student/limo_nav_mahmoud_session
bash testing/integration/final_test.sh check
```

This reports the specific missing interfaces and exits 2 while blocked. A graph pass still requires the separate physical commissioning record. For independent reproduction on this Jetson:

```bash
bash testing/integration/final_test.sh rehearse
bash testing/integration/final_stack.sh /home/student/limo-final-stack.QsLEBRjv inspect
python3 -B -m unittest discover -s testing/integration
```

On another Jetson, restore the pinned classroom and GPU images and local model assets from the SSH handover. Run `bash testing/integration/final_prepare.sh` to build a fresh private overlay. The script prints its directory. It obtains the pinned team mapping, safety and Nav2 packages, builds twist_mux and its messages, and applies the previously PTY-tested shutdown patch to the classroom base driver. It compiles without hardware or host ROS networking. The existing image, services and class workspace are preserved. The build finished all six packages. The driver and mux emitted compiler warnings. Both built executable prefixes and the expanded navigation launch were checked. The private overlay includes `guard.yaml` and `nav2.yaml`.

## Physical dependencies and supervision

The current robot still needs a commissioned chassis and a live, calibrated sensing graph. The lab must identify and verify the independent drive stop and the downstream behavior after command loss on this unit. The original onboard button was identified only by location. The earlier rotating-footprint scan check stopped on 3–6 cm returns and on gaps. Resolve the physical source and demonstrate adequate coverage before a floor run. [Chassis commissioning](../../analysis/chassis_stop_readiness.md) · [Physical laser gaps and near returns](../EXP_SCAN_WIDTH_023/procedure.md)

1. Use the reviewed corrected driver and a single classroom guard publishing to its exclusive `/cmd_vel_safe` input. The prepared `/course/guard.yaml` sets 0.10 m/s forward, 0.30 rad/s turn and a 0.5 s host timeout. Verify physical braking independently. A drive-capable hardware startup itself requires local supervision and separate approval. The stock classroom robot launch starts its own guard with higher limits. Avoid a second guard.
2. Provide live LiDAR in verified `laser_link`, wheel odometry, IMU for the team mapping launch, and the calibrated transforms from the base to the sensors. The color and registered depth images must have 640 × 480 pixels, the same RGB optical frame and calibration, and timestamps within 50 ms. Keep the Jazzy chassis, Nav2 and sensor drivers on the same local course domain. Confirm the transforms against the real mounts before sending goals.
3. Once the commissioned base, hardware stop and sensors are ready, the separately supervised navigation launcher is `bash testing/integration/final_stack.sh <private-overlay-directory> navigation`. It supplies the team mapper, collision monitor, mux, watchdog, Nav2 and costmap helpers. It takes the course speed profile and isolates automatic reverse recovery from the mux. It cannot supply the physical base, calibration, or hardware stop. Match the live scan to fixed landmarks on the current room map.
4. The `sensors` command starts the non-driving observer. On a separately supplied registered camera graph, the standalone command is `bash testing/integration/final_test.sh vision`. It subscribes to `/camera/color/image_raw`, `/camera/depth/image_raw` and `/camera/color/camera_info`. Pass normal ROS topic remaps after `vision` for alternate names. It keeps NanoOWL loaded and publishes time-stamped 3D surface points to `/mission/box_observations`. Missing or ambiguous range evidence inhibits movement. If no RGB-D messages exist the observer waits without starting the GPU worker.
5. Run the read-only check. It requires the map, fresh TF and odometry, a fresh range observation, a full turn-compatible scan, both action servers, an active collision monitor, bounded guard parameters, the expected final command route and local stop status. Verify exclusive physical ownership, calibrated TF and chassis watchdog on the actual unit. The command route expected on this course is Nav2 controller/behaviors → velocity smoother → twist_mux → collision monitor → classroom guard → patched base. The watchdog may publish a stop to the mux output. A competing active teleop, VLA or recovery velocity interrupts the course.
6. Only for a separately approved motion trial with a supervisor beside the independent stop, use `bash testing/integration/final_test.sh mission` in the robot terminal. It rechecks the graph and asks the operator to start the specific course. Only this mode can send motion goals. Keep the supervised terminal attached. Loss of its local heartbeat, a stop input, stale observations, a clearance violation or Nav2 failure terminates the trial. A failed trial requests the remote stop latch and cancellation; it never clears a stop or sends a return goal after a fault. Use the verified independent physical stop if motion continues.

## Course and acceptance measurements

The runner saves a fresh map pose with the robot stationary. It samples two distinct registered frames at each dwell and checks the measured relative yaw after each of four −45° and four +45° steps. The requested turns retrace the same half-circle. A box outside that field can remain unseen. Detections are projected through TF at the color timestamp and compared in the map frame. The closest repeatedly observed surface is selected by planar distance to the saved start. A one-frame candidate, overlapping tracks, indistinguishable distances or missing depth leaves the course stopped. Appearance false positives remain possible.

The robot turns toward the selection, confirms it in two new frames, and requests a Nav2 goal 0.65 m short of it. During approach the original target must stay observable near its mapped position. A detour that loses sight of the target may stop the trial. Arrival requires another observation and stand-off within 0.15 m. The final goal restores the original position and heading, with allowable errors of 0.12 m and 10°. The trial envelope is a 3 m radius, 8 m accumulated odometry distance and 180 s. These are engineering limits for the proposed course. The lab operator records independent tape/heading errors, braking, minimum obstacle clearance and interventions. The direct RGB-D snapshot distance from EXP_NEAREST_028 is historical and never enters a navigation goal.

## Evidence and outstanding verification

* [ROS rehearsal](ros-rehearsal.jsonl) used real Jazzy action clients, services, topics and TF with synthetic bearings, ranges, pose updates and action servers. It selected a box at 1.70 m over another at 2.00 m, requested a 1.05 m translation from home, checked the stand-off, and returned to the origin and heading. Idealized instantaneous action feedback gave zero final pose error. A close scan during an accepted turn produced an acknowledged cancellation; a close scan before motion produced zero additional goals. The first implementation checked pose before post-action TF arrived and stopped early. The runner now waits for post-action TF and settled odometry before checking an endpoint.
* [Resident model](vision-model.json) used eight identical synthetic black RGB images on the Jetson. The first forward took 151.0 ms; the next seven took 76.7–81.5 ms. [ROS observation timing](vision-ros.json) measured 81.1–162.1 ms from a synthetic message stamp to receipt of the observer output, including image transfer, inference and ROS delivery. Both measurements exclude model startup. The end-to-end ROS fixture used empty scenes. Physical detection accuracy, calibrated map registration and timing under simultaneous real SLAM and Nav2 load remain unverified. [Prior physical RGB-D observation](../EXP_NEAREST_028/procedure.md)
* [Read-only physical readiness](live-readiness.json) found the hardware graph incomplete. The earlier actual planner rehearsal on the [archived classroom map](../EXP_ARCHIVE_PATROL_027/procedure.md) complements the transport fixture. A complete physical trial has not been run.

The readiness probe subscribes to sensor topics. The dashboard originally listed these subscriber-only names as available, which could disable its direct LiDAR button after a probe. Discovery now checks for an actual publisher. Repeating the read-only check on domain 16 left the physical map, scan and odometry panels waiting and the direct camera updating.

## Continuous sensor run on limo003367

The first startup joined Jazzy drivers to a host Foxy graph and the viewer and detector terminated during DDS deserialization. Separating the ROS domains restored RGB-D frames. A subsequent run delivered images and detections, but the scanner's publisher was visible across containers with zero scans received. The scanner process itself received scans on its local graph. Changing the native consumer middleware to CycloneDDS delivered the actual measurements across private container IPC namespaces. The export session samples matched camera messages at up to 8 Hz and retains original sensor timestamps.

The successful bounded run delivered 262 scans at 10.01 Hz by the time the readiness sampler passed. It matched 2 distinct observations to the received RGB, registered depth and camera calibration. The dashboard displayed live camera JPEG, box overlay and scan. An independent three-second subscriber on the native Jazzy course graph received 31 scans and 18 box-observation messages, all with zero target points. The minimum valid range per scan varied from 0.030 to 0.059 m. The floor course returned `lidar_stop`, with odometry, localization, occupancy map, guarded chassis route, Nav2 and stop status still unavailable. Source of the near returns remains unresolved. No chassis command was sent. [Numeric record](stationary-sensors.json)

The classroom joystick publishes its local stop heartbeat once a second with volatile durability. The mission now accepts that QoS and evaluates the DDS writer's timestamp. The isolated checks exercised both volatile and transient-local publishers under Fast DDS and CycloneDDS. A queued release older than two seconds and a late-subscription release could not satisfy readiness. Loss of the heartbeat restored the stop issue. Actual wheel braking, loss of a physical radio link and the command watchdog still require measurement on the chassis.

The device-free regression suite passed 136 tests with the Jetson's Foxy environment and offline packages. The private round-trip rehearsal and cancellation case also passed after the transport changes.

A later operator session showed a frozen camera panel while scans continued. We changed the Jazzy camera subscriptions to reliable delivery and added bounded matching across recent RGB, depth and calibration messages. The sampler uses monotonic elapsed time for its rate limit and rejects stale or future acquisitions. At two-second dashboard polls in a subsequent run, all three panels returned data at 31 successive observations spanning 60.2 seconds. Maximum displayed receipt ages were 0.34 s for the camera, 0.11 s for the scan and 1.66 s for the detector overlay.

The final 70-second session kept a health monitor subscribed through shutdown. It received 640 scans and 177 detector messages, of which 139 distinct observations matched fresh RGB, depth and calibration with a fresh scan. The monitor flagged one loss of joint freshness lasting over two seconds and detected recovery. At the final sample the latest observation was 727.5 ms old. A stationary session can end successfully after a recent recovery while the instantaneous 250 ms mission requirement still fails. Treat the live ages and mission readiness as separate measurements. [Complete numeric summary](stationary-sensors.json)
