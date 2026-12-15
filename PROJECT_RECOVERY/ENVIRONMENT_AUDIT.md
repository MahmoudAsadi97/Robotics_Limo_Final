# Jetson and ROS inventory

On 11 December 2026 at 17:34 Asia/Shanghai the SSH host identified itself as `limo003367`. Its school profile reported robot label `LM-003367`. The device tree identified the board as an NVIDIA Orin Nano Developer Kit. The course identifies the chassis as a LIMO Pro. A hardware label and physical stop still require operator verification for each approved configuration. [Host inventory](evidence/environment/20261211-jetson/host.json)

| Host measurement | Result |
|---|---|
| CPU, kernel and OS | Six aarch64 CPUs, 5.10.120-tegra, Ubuntu 20.04.6 |
| Jetson release | L4T 35.4.1. NVIDIA maps this BSP to JetPack 5.1.2. The JetPack metapackage did not appear in the installed package query. |
| Compute stack | CUDA toolkit 11.4.19, CUDA runtime 11.4.298, cuDNN 8.6.0.166, TensorRT Python 8.5.2.2, OpenCV 4.2.0 |
| Driver check | `libcuda.so.1` loaded, `cuInit` succeeded, one device and driver API version 11040. Host system Python 3.8.10 lacked torch. The optional PyTorch arithmetic check exited 1. |
| Resources at capture | 7.30 GiB Linux-visible RAM, 4.57 GiB available, 20.51 GiB free on the checkout filesystem. MemAvailable includes reclaimable memory. |
| Power | `nvpmodel -q` printed profile 0, 15 W, and a permission error reading the EMC cap. Clock limits were only partially observable. Configured mode alone provides no electrical measurement. |
| Container engine | Docker 26.1.3, default runtime runc, nvidia runtime registered. At the initial snapshot there were zero containers and five local images, including two lab Jazzy builds, ROS Jazzy base, the school LIMO Jazzy image and NanoOWL R35.4.1. Exact image IDs and available registry digests are recorded. Container GPU and model measurements belong to their own experiment. |

The storage, package and driver probes have different meanings. Model-execution evidence, when available, belongs with its image, interpreter and checkpoint. [Platform commands](evidence/environment/20261211-jetson/platform.txt) · [Accelerator probe](evidence/environment/20261211-jetson/accelerator.json) · [Compatibility](ENVIRONMENT_COMPATIBILITY.md) · [JetPack 5.1.2 release](https://developer.nvidia.com/embedded/jetpack-sdk-512)

## Device and ROS observations

Sysfs identified both video0 and video1 as Dabai DC1 with the uvcvideo driver. The USB topology included a vendor-specific interface, a CP210x UART bridge and the host symlink /dev/ydlidar to ttyUSB0. YDLIDAR and Orbbec udev rules were present. These observations identify device enumeration. The actual depth channel, calibration, scanner orientation, IMU, wheel encoders, image encoding, update rates and coordinate transforms remain unmeasured.

The initial shell had no active ROS distribution. The host contains /opt/ros/foxy and /opt/ros/noetic. Sourcing only the installed Foxy setup in a subprocess made ros2 and rclpy available with rmw_fastrtps_cpp. The lab profile sets domain 16. The school's separate systemd configuration sets domain 42 and selects Cyclone DDS on the WLAN. Both values are profile-specific. The archived lab launch also expects a Fast DDS discovery server. No local UDP listener appeared on its port 11811.

On default domain 0 and the two configured domain numbers, three-second Foxy localhost-only observations saw zero other nodes and only the diagnostic process's parameter-event topic. The reader created no sensor subscriptions. These probes cannot discover every WLAN-only or remote DDS participant. No active LIMO systemd unit or lab container appeared in the host snapshot. The command route, required QoS, stop, guard, watchdog and exclusivity of physical control remain unverified. [Domain 0](evidence/environment/20261211-jetson/graph-0.json) · [Domain 16](evidence/environment/20261211-jetson/graph-16.json) · [Domain 42](evidence/environment/20261211-jetson/graph-42.json)

## Supervised attempt

EXP_SENSOR_001 was approved and canceled in prechecks. Fresh inspections found no existing sensor-only stack. The raw record includes the SSH/branch checks, active services, unrelated container state and three fresh graph snapshots. There were zero sensor samples. The attempt ended before acquisition and the approval is closed. [Cancellation evidence](experiments/EXP_SENSOR_001/precheck-20261211T093752Z-3AqA4U/outcome.md)

## Repeatable observations

Run from the intended checkout. The first command requires a new output directory. The inventory reads host metadata and Docker inventory. The optional driver and tensor probes use compute hardware only.

```bash
bash PROJECT_RECOVERY/scripts/inspect_environment.sh /path/to/new-audit
python3 code/edge_deploy/preflight.py --check-driver
python3 code/edge_deploy/preflight.py --check-cuda
```

For graph metadata, first select the distribution, domain and discovery settings confirmed for this robot. Source its installed ROS setup in an ordinary Bash subprocess. Foxy's setup expects undefined variables to be allowed. Use the repository tool directly. The school's limo-jazzy ros2 wrapper can create a container when none is running. A graph snapshot exits 0 on successful discovery. With a topic mapping it exits 1 if any configured check remains unresolved, and exits 2 on a probe error.

```bash
python3 PROJECT_RECOVERY/scripts/verify_robot_interfaces.py --seconds 3
python3 PROJECT_RECOVERY/scripts/verify_robot_interfaces.py --seconds 3 --topics /path/to/verified-topics.yaml
```

## Inactive image inspection after cancellation

A subsequent static inspection of the local images confirmed Ubuntu 24.04.5 release records in both the school systemd image and the separate classroom camera image. The latter contains an installed Python 3.12 cmd_vel_guard, a configuration with a 0.5 s command timeout and source connecting /cmd_vel to /cmd_vel_safe. The school image's base launch places odometry, IMU and velocity commands in the same base-driver launch. These files identify potential integration points. They do not establish which process owns a live base or whether a hardware watchdog stops motion after guard loss. [School image](evidence/environment/20261211-jetson/bringup_image.json) · [Lab image](evidence/environment/20261211-jetson/bringup_lab_image.json)
