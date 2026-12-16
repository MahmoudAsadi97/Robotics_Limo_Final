# Robot inventory: LM-003367 (host `limo003367`)

Read-only observations of the robot and the software on it, taken on 16 December 2026 with the lab stack running and the robot stationary. No motion command was sent. The simulation in [`simulation/`](../simulation/) is built from these values. Camera images and recordings are kept outside this repository.

## Computer

| Item | Value |
| --- | --- |
| Board | NVIDIA Orin Nano Developer Kit, 6 cores, 7.5 GB RAM (shared with the GPU), 98 GB NVMe |
| System | Ubuntu 20.04.6, L4T R35.4.1, kernel 5.10.120-tegra, Docker 26.1.3 |
| ROS on the host | Foxy and Noetic in `/opt/ros`. The robot software itself runs in ROS 2 Jazzy containers |
| Chassis link | `/dev/ttyTHS0` (group `dialout`), opened by `limo_base` |
| LiDAR | EAI T-mini Pro on a CP210x USB serial bridge, `/dev/ydlidar` → `/dev/ttyUSB0` |
| Camera | Orbbec Dabai DC1 (USB `2bc5:0557` / `2bc5:0657`) |
| GPU runtime for LeLaN | `dustynv/nanoowl:r35.4.1` (PyTorch with CUDA). The host Python has no PyTorch |

## Software that drives the robot

The robot is driven by the team's `limo_docker` compose project in `~/limo_nav/source/limo_docker`, not by this repository's `compose.yaml`.

| Container | Image | Role |
| --- | --- | --- |
| `limo_discovery` | `limo-lab:jazzy` | Fast DDS discovery server at 172.31.242.2:11811 |
| `limo_driver` | `ros2-jazzy-limo:20260929` | `limo_base` (motors, odometry, IMU) and the YDLidar driver |
| `limo_camera` | `limo_camera:latest` | Orbbec colour and depth driver |
| `limo` | `limo_robot:latest` | Safety layer, teleop, SLAM, Nav2, object detection, mission control, web connector on port 8000 |

All four sit on the internal Docker network `limo_docker_ros` (172.31.242.0/24), ROS domain 16, Fast DDS over UDP with the discovery server. Nothing on the host network can see these topics. `code/run_in_stack.sh` starts a container on that network.

### Command route

`/nav/teleop_cmd_vel` (priority 100), `/nav/recovery_cmd_vel` (90), `/nav/vla_cmd_vel` (50) and `/nav/nav2_cmd_vel` (10) → `twist_mux` → `/cmd_vel_mux` → `collision_monitor` → `/cmd_vel` → `limo_base`.

- Each input times out after 0.5 s. `cmd_vel_watchdog` publishes one zero on `/cmd_vel_mux` when a moving command goes silent for 0.5 s.
- Locks on the mux: `/safety/estop` and `/safety/remote_estop` block everything; `/safety/pause`, `/safety/stall` and `/safety/scan_blind` block the autonomous inputs but not teleop.
- Collision monitor zones, in `base_link`, forward motion only: stop 0.161–0.361 m ahead (±0.13 m wide, 3 points), slowdown to 40 % up to 0.661 m (±0.16 m). The LiDAR sits at x = 0.105 m, so the stop zone ends 0.256 m and the slowdown zone 0.556 m ahead of the LiDAR. Turning in place stops for anything within 0.21 m. A second stop zone uses low obstacles from the depth camera.
- **There is no speed cap in this route.** The sender decides the speed.
- `limo_server`, `teleop_twist_joy_node` and `velocity_smoother` hold publishers on `/nav/teleop_cmd_vel`; `limo_vln_adapter` holds one on `/nav/vla_cmd_vel`; `limo_server` also holds one on `/cmd_vel` for its e-stop zero. All were silent during the observation.

## Sensors as observed

| Stream | Observed |
| --- | --- |
| `/scan` | 9.8 Hz, frame `laser_link`, 247 beams from -110.0° to 110.0° (0.8933° apart), range 0.03–12 m. 175 beams had a valid return |
| `/odom` | 49.3 Hz, `odom` → `base_footprint` |
| `/imu` | 99.0 Hz, frame `imu_link` |
| `/camera/color/image_raw/compressed` | 29.9 Hz JPEG, 640 × 480, frame `camera_color_optical_frame` |
| Colour intrinsics | fx = fy = 488.771, cx = 311.94, cy = 214.015 (horizontal field of view 66.4°), model `rational_polynomial`, k1 = 0.06932, k2 = -0.09229 |
| `/camera/depth/image_raw` | 26.7 Hz, 640 × 400, `16UC1` (millimetres) |

Frames (static): `base_footprint` → `base_link` (identity); `base_link` → `laser_link` at (0.105, 0, 0.11) m, no rotation; `base_footprint` → `camera_link` at (0.17, 0, 0.19) m; `camera_link` → `camera_depth_frame` → `camera_color_frame` (0.03 m to the right) → optical frames. Dynamic: `slam_map` → `odom_fused` → `odom` → `base_footprint`.

### LiDAR direction: check after every driver start

Earlier the same day the driver used the school image's `ydlidar.yaml` (`reversion: true`, ±180°, 670 beams). That scan showed returns 3–10 cm from the sensor around angle 0 and open space behind: the scan was rotated by 180°, so the collision monitor's forward zones looked at the robot's own body. The team's commit `077d3aa` ("lidar uses the lab's t-mini pro settings, the school file turned the scan by 180 degrees") fixed the driver settings, and the scan above is from after that fix. `motion_check.py preflight` now refuses to pass when anything is closer than 0.15 m straight ahead.

### Memory: what fits on the computer

The 7.5 GB is shared by CPU and GPU. Observed on 16 December 2026:

| Load | Available memory |
| --- | --- |
| Lab stack stopped, desktop and remote sessions only | 5.2 GB |
| Lab stack, simulator and LeLaN policy server together | about 0.1 GB, with the 3.7 GB of compressed swap full |
| Simulator and LeLaN policy server, lab stack stopped | 0.8 GB, with 3.3 GB of swap free (stable during a drive) |

The computer rebooted at 19:42 that day, minutes after the policy server had been started beside the simulator and the full lab stack while an image build was also running. Memory exhaustion is the likely cause. The kernel log needs administrator rights, so this is not confirmed. After the reboot `limo_discovery` did not come back (`Address already in use`), and without it the lab containers cannot find each other. Start the stack again in its normal order before using the robot:

```bash
cd ~/limo_nav/source/limo_docker && docker compose up -d
```

`simulation/mem_guard.sh` refuses to start the simulation without enough free memory and stops only the simulator and the policy server when memory runs low. On the robot itself, LeLaN beside the complete lab stack has no such margin: stop the perception jobs that a LeLaN trial does not need.

## Topics (133 without action and lifecycle plumbing; 48 nodes)

| Group | Topics |
| --- | --- |
| `/amcl_pose` | `/amcl_pose` (PoseWithCovarianceStamped) |
| `/behavior_tree_log` | `/behavior_tree_log` (BehaviorTreeLog) |
| `/bond` | `/bond` (Status) |
| `/camera` | `/camera/color/camera_info` (CameraInfo), `/camera/color/image_raw` (Image), `/camera/color/image_raw/compressed` (CompressedImage), `/camera/depth/camera_info` (CameraInfo), `/camera/depth/image_raw` (Image), `/camera/depth/image_raw/compressed` (CompressedImage), `/camera/depth/image_raw/compressedDepth` (CompressedImage), `/camera/depth/image_raw/theora` (Packet), `/camera/depth/image_raw/zstd` (CompressedImage), `/camera/depth_filter_status` (String), `/camera/depth_to_color` (Extrinsics) |
| `/cmd_vel` | `/cmd_vel` (Twist) |
| `/cmd_vel_mux` | `/cmd_vel_mux` (Twist) |
| `/cmd_vel_nav` | `/cmd_vel_nav` (Twist) |
| `/collision_monitor` | `/collision_monitor/collision_points_marker` (MarkerArray) |
| `/controller_selector` | `/controller_selector` (String) |
| `/curvature_lookahead_point` | `/curvature_lookahead_point` (PointStamped) |
| `/depth` | `/depth/floor` (PointCloud2), `/depth/low_obstacles` (PointCloud2), `/depth/obstacles` (PointCloud2) |
| `/detections` | `/detections` (Detection2DArray), `/detections/classes` (String), `/detections/frame` (CompressedImage), `/detections/image` (Image) |
| `/diagnostics` | `/diagnostics` (DiagnosticArray) |
| `/global_costmap` | `/global_costmap/costmap` (OccupancyGrid), `/global_costmap/costmap_raw` (Costmap), `/global_costmap/footprint` (Polygon), `/global_costmap/obstacle_layer` (OccupancyGrid), `/global_costmap/obstacle_layer_raw` (Costmap), `/global_costmap/published_footprint` (PolygonStamped), `/global_costmap/static_layer` (OccupancyGrid), `/global_costmap/static_layer_raw` (Costmap) |
| `/goal_pose` | `/goal_pose` (PoseStamped) |
| `/imu` | `/imu` (Imu) |
| `/initialpose` | `/initialpose` (PoseWithCovarianceStamped) |
| `/is_rotating_to_heading` | `/is_rotating_to_heading` (Bool) |
| `/joy` | `/joy` (Joy), `/joy/set_feedback` (JoyFeedback) |
| `/limo_status` | `/limo_status` (LimoStatus) |
| `/local_costmap` | `/local_costmap/costmap` (OccupancyGrid), `/local_costmap/costmap_raw` (Costmap), `/local_costmap/footprint` (Polygon), `/local_costmap/obstacle_layer` (OccupancyGrid), `/local_costmap/obstacle_layer_raw` (Costmap), `/local_costmap/published_footprint` (PolygonStamped), `/local_costmap/virtual_layer` (OccupancyGrid), `/local_costmap/virtual_layer_raw` (Costmap) |
| `/localization` | `/localization/status` (String) |
| `/lookahead_collision_arc` | `/lookahead_collision_arc` (Path) |
| `/lookahead_point` | `/lookahead_point` (PointStamped) |
| `/map` | `/map` (OccupancyGrid), `/map/clean` (OccupancyGrid), `/map/event` (String), `/map/open` (String), `/map/sessions` (String) |
| `/map_live` | `/map_live` (OccupancyGrid) |
| `/map_slam` | `/map_slam` (OccupancyGrid) |
| `/map_slam_metadata` | `/map_slam_metadata` (MapMetaData) |
| `/mission` | `/mission/cancel` (Empty), `/mission/find` (String), `/mission/goto` (String), `/mission/home` (String), `/mission/home_pose` (String), `/mission/instruction` (String), `/mission/objective` (String), `/mission/path` (String), `/mission/preview` (String), `/mission/result` (String), `/mission/start_pose` (PoseStamped), `/mission/state` (String), `/mission/target_class` (String), `/mission/target_color` (String) … |
| `/mpc` | `/mpc/cmd_vel` (TwistStamped), `/mpc/enable` (Bool), `/mpc/prediction` (Path), `/mpc/reference` (Path), `/mpc/status` (String) |
| `/nav` | `/nav/bump` (PolygonStamped), `/nav/min_gap` (Float32), `/nav/nav2_cmd_vel` (Twist), `/nav/padding` (Float32), `/nav/recovery_cmd_vel` (Twist), `/nav/teleop_cmd_vel` (Twist), `/nav/virtual_map` (OccupancyGrid), `/nav/vla_cmd_vel` (Twist) |
| `/objects` | `/objects` (Detection3DArray), `/objects/markers` (MarkerArray), `/objects/photos` (CompressedImage), `/objects/tag` (String) |
| `/odom` | `/odom` (Odometry) |
| `/odom_fused` | `/odom_fused` (Odometry) |
| `/plan` | `/plan` (Path) |
| `/planner_selector` | `/planner_selector` (String) |
| `/pose` | `/pose` (PoseWithCovarianceStamped) |
| `/received_global_plan` | `/received_global_plan` (Path) |
| `/safety` | `/safety/collision_monitor_state` (CollisionMonitorState), `/safety/estop` (Bool), `/safety/intervention` (String), `/safety/low_stop_zone` (PolygonStamped), `/safety/pause` (Bool), `/safety/remote_estop` (Bool), `/safety/scan_blind` (Bool), `/safety/slowdown_zone` (PolygonStamped), `/safety/stall` (Bool), `/safety/stall_event` (String), `/safety/stop_zone` (PolygonStamped) |
| `/scan` | `/scan` (LaserScan) |
| `/scan_clearing` | `/scan_clearing` (LaserScan) |
| `/slam_toolbox` | `/slam_toolbox/feedback` (InteractiveMarkerFeedback), `/slam_toolbox/graph_visualization` (MarkerArray), `/slam_toolbox/scan_visualization` (LaserScan), `/slam_toolbox/update` (InteractiveMarkerUpdate) |
| `/speech` | `/speech/heard` (String), `/speech/text` (String) |
| `/speed_limit` | `/speed_limit` (SpeedLimit) |
| `/target` | `/target/distance` (Float32) |
| `/tf` | `/tf` (TFMessage) |
| `/tf_static` | `/tf_static` (TFMessage) |
| `/unsmoothed_plan` | `/unsmoothed_plan` (Path) |
| `/user` | `/user/distance` (Float32) |
| `/vln` | `/vln/instruction` (String), `/vln/mode` (String), `/vln/path_body` (Path), `/vln/path_odom` (Path), `/vln/response` (String), `/vln/server_url` (String), `/vln/server_url_status` (String), `/vln/status` (String) |

## Other project material on the robot

| Path | Content |
| --- | --- |
| `~/limo_nav` | Team repository (`limo_docker` stack, `simulation/limo_sim` Gazebo model and house world, navigation tests) |
| `~/limo-edge-artifacts.vaDkd2GH` | LeLaN source, CLIP, dependencies, the Stanford checkpoint `lelan_finetuned.pth` and public test images |
| `~/limo-mcap-deps` | Pinned MCAP reader libraries for the demonstration converter |
| `~/limo-private-snapshots/stationary-20261216` | 15 s recording of scan, odometry, IMU, transforms and colour images with the robot stationary (private, not published) |
| `~/motion-checks` | JSON reports of the read-only checks |

Gazebo was not installed in any image on the robot. `simulation/docker/Dockerfile` adds Gazebo Harmonic to the lab image.
