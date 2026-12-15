# School sensor startup with hardware absent

**Two isolated eight-second observations.** On the LIMO Jetson we ran the school Jazzy image and its actual camera and LiDAR launch files under a fixture namespace. Neither run exposed physical devices. Both discovered the scanner node and static transform publisher and observed the camera component container. No chassis node, velocity topic or hardware samples appeared. The installed ROS launch processes remained alive after their device-dependent child processes failed. A node name, process or published static transform alone cannot establish sensor readiness.

| Observation | Stock sensor parameters | Explicitly scoped sensor parameters |
|---|---|---|
| Baud requested in the scanner driver’s missing-port diagnostic | 230400 | 115200 |
| Orbbec camera component | Library loaded, libusb initialization failed, component exited with signal 11 | Same result |
| RGB / depth / scan payloads | 0 / 0 / 0 | 0 / 0 / 0 |
| Discovery | No image publishers. A scan publisher existed briefly. A static transform publisher persisted | Same observations |
| Shutdown | Both ROS launch parents exited when interrupted, container removed | Same outcome |

The stock YAML declares 115200 baud under the unqualified node name `ydlidar_ros2_driver_node`. The school's launcher runs that node beneath a namespace, so the parameters did not select the observed node in the first run. For the second run, the exact same source YAML and all its parameter values were copied to temporary storage under the fully qualified node key. A temporary ament resource entry made the stock school launch resolve that copy. The scanner then reported 115200 on its attempted open of the absent port. The school's source image and host configuration were left intact. The observation establishes the effect of ROS parameter matching; the scanner’s physical baud rate and timing require independently obtained measurements. [Parameter overlay](profile.py) · [Stock log](launch-console.txt) · [Scoped log](scoped-console.txt)

The container had a private IPC namespace and ROS domain, loopback-only networking, plain runc, an unprivileged user, no effective Linux capabilities, no device passthrough, a read-only root filesystem and read-only mounts of the fixture programs. The hardware-free environment exposes only standard pseudo-devices, checked before starting either ROS launch. The runner and an inner timeout bound the exercise. ROS inspection used metadata and three private sensor subscriptions. No wheel commands were published. The camera log separately reports an unwritable SDK file logger and failed libusb initialization when the USB filesystem was absent. Its physical behavior is untested. Future sensor readiness should require valid payloads on every required stream.

From the project checkout, reproduce the two fixture conditions with the pinned local image. Capture stdout and stderr separately at new paths for a new run.

```bash
bash PROJECT_RECOVERY/experiments/EXP_SENSOR_LAUNCH_FIXTURE_004/run.sh stock
bash PROJECT_RECOVERY/experiments/EXP_SENSOR_LAUNCH_FIXTURE_004/run.sh scoped
```

[Stock launch graph, process inventory and topic counts](result.json) · [Scoped launch graph, process inventory and topic counts](scoped-result.json) · [Acquisition and isolation checks](fixture.py) · [Hardware-free launcher](run.sh)
