# EXP_STOP_DDS_011 · Replay through the team's Nav2 collision monitor configuration

The installed Collision Monitor emitted a zero velocity request for a close obstacle and for a missing scan stream. **Fresh scans containing only NaNs let the full forward request through.** The test ran against the ROS executable in a device-free container on December 11, 2026. All velocities below are DDS messages. Physical stopping distance and wheel response remain unmeasured.

| Input to the installed monitor | Scan messages | Settled output messages | Forward velocity |
|---|---:|---:|---:|
| All stationary EXP_SCAN_009 scans in their recorded order | 52 | 97 of 97 | 0.10 m/s |
| Seven central rays edited to 0.43 m | 14 | 19 of 19 | 0.04 m/s |
| Seven central rays edited to 0.20 m | 14 | 19 of 19 | 0 m/s |
| Original stationary scans resumed | 14 | 19 of 19 | 0.10 m/s |
| All 263 ranges set to NaN on fresh scans | 14 | 19 of 19 | 0.10 m/s |
| Scan publication ceased, velocity requests continued | 0 | 12 of 12 | 0 m/s |

The monitor reported `slowdown_zone`, `stop_zone` and recovery, then reported `invalid source` on scan loss. It emitted the first zero on loss **1.004 seconds after the last published scan**, measured with the replay process's monotonic clock. The configured source timeout is 1.0 s. This single DDS run does not measure a worst-case deadline. [Timestamped inputs, outputs and states](attempt-1/result.json) · [Installed monitor log](attempt-1/monitor.log)

## What ran

The container used local image `sha256:ba683c62c16e853ba6bd3fce0d8a1d0bbda43ef8a0ee53dab5e98bc6bef1a4fa`, the installed Jazzy package `ros-jazzy-nav2-collision-monitor` version `1.3.13-1noble.20260921.045545`, and the team's unchanged `source/limo_safety/config/collision_monitor.yaml` at commit `31eccddbd87135e599020cf522773e7e8b20f2d9`. The ROS package index listed `nav2_collision_monitor` and `nav2_lifecycle_manager`. It returned “Package not found” for both `twist_mux` and `limo_safety`. The private Mahmoud branch had no tracked `source/limo_safety` package at its current HEAD. The original checkout's cached team commit supplied the YAML. [Team configuration](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/31eccddbd87135e599020cf522773e7e8b20f2d9/source/limo_safety/config/collision_monitor.yaml) · [Team launch composition](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/31eccddbd87135e599020cf522773e7e8b20f2d9/source/limo_safety/launch/safety.launch.py)

The harness directly configured and activated the installed lifecycle node, verified its active state and checked that it was the sole publisher on `/cmd_vel`. It published synthetic forward Twist requests of 0.10 m/s at 20 Hz on `/cmd_vel_mux`. A separate subscription recorded actual `/cmd_vel` Twist messages including all six components. The command mux, team lifecycle helper, logger, classroom downstream guard and chassis were outside this test. The container used plain runc, network none, private IPC/PID, read-only root, a nonroot operator with zero capabilities, and read-only mounts for the input beams, team configuration and harness. The script checked the visible character devices before opening DDS. [Container invocation](run.sh) · [Replay and scoring](replay.py)

The harness replayed measured EXP_SCAN_009 ranges with the original relative inter-scan receipt times and fresh ROS stamps. It retained every finite in-range value. For unavailable measurements, it reconstructed the recorded invalidity class. For example, a finite reading tagged below the minimum became 0.0 m. The fresh-invalid condition injected only NaNs. It broadcast synthetic static transforms for a stationary robot, identity from `odom` to `base_link` and (0.103, 0, −0.034) m with identity rotation to `laser_link`, matching the classroom Xacro. No depth messages were supplied. The unmodified YAML enables the depth input with its own timeout of 0.0 s. The recorded baseline establishes that the absent depth stream allowed forward commands in this runtime. [Physical scan source](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/89f9dfde08d44c5269a5422e093e33793ca34309/PROJECT_RECOVERY/experiments/EXP_SCAN_009/live-20261211T113520Z-2yzahwos/result.json)

The slowdown and close-obstacle inputs replaced seven central rays, indexed from three below through three above the ray nearest zero degrees. Their approximate forward coordinates in `base_link` were 0.533 m and 0.303 m respectively. The monitor therefore saw at least three points in the corresponding team velocity polygons. The summary counts output receipts after a 0.35 s settling interval in each phase, or 1.30 s after scan publication ceased in the final phase. Raw events include every transition and the warm-up interval. The next software check is to route the fresh-invalid case through an independent scan-quality stop and verify that the final output is explicitly zero while this monitor would pass 0.10 m/s.

## Reproduce the offline run

From the private checkout, run the command below with a local Git checkout containing the pinned team commit. The wrapper defaults to `/home/student/limo_nav`. It starts the pinned local image with no physical device mounts and prints JSON to stdout and monitor diagnostics to stderr. The replay verifies the team YAML, physical scan file and binary hashes before activation. One attempt ran and the monitor exited with status zero.

```bash
bash PROJECT_RECOVERY/experiments/EXP_STOP_DDS_011/run.sh /home/student/limo_nav
```

| Recorded artifact | SHA-256 |
|---|---|
| Wrapper | `9bcb112d6623f590224221827827b3cb9366dc4c5f6ac8c196c55d306855cbfa` |
| Replay source | `d6790bedba299720f7fe0902ea03be4b9530e3171e189ffca44376a575b30a2c` |
| Team YAML | `c3ca3dd20f473e8c7a3d216b40d80c996812651b6b2ab0321308af7984bf1245` |
| Nav2 executable | `45ac2f3f3256e26b0d565ea6d1e1bfeef419eab85645cc9ad985c5894d2ebf6a` |
| Physical scan input | `1e032d7111aaf6c008e165fb9ec603bac54cb065ab4bbfa9a94bdfb44a86fe82` |
| Timestamped DDS evidence | `0ad10bb2af426f21dc08b6a44c3b5bdbc9b270c21c6a99528d783f8376e80e1c` |
| Monitor log | `a4c93305d740c6d6cb7de70e71613d416daf73f4b4e0bcb4ab7f5b2c7fa43967` |
