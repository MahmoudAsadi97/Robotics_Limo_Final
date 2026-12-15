# Guard and odometry integration · 14 December 2026

Mahmoud requested the next commissioning step. Codex used the [stationary authorization](../../TEST_APPROVALS.md) for Person B on limo003520, based on 5da3d62. The [combined check](../../../testing/integration/check_robot.sh) uses the [041 profile](../EXP_PROFILE_041/procedure.md) and [038 overlay](../EXP_MAPPING_038/procedure.md). Run from the repository root on this Jetson.

```bash
bash testing/integration/check_robot.sh "$HOME/limo-map-params.JROG26XV" "find the black box"
```

The command creates a private report directory. It verifies local identity, inspects mapping and Nav2 launch arguments without activating them, runs the isolated driver test, then queries course domain 93 read-only. Exit 2 with graph_ready false means the live graph did not pass. No part launches the physical base. To repeat only the offline driver test run `bash testing/integration/chassis_check.sh "$HOME/limo-map-params.JROG26XV"`.

The [fixture](../../../testing/integration/chassis_check.py) runs in a [network-disabled container](../../../testing/integration/chassis_check.sh) with no host devices. Its only serial link is a private pseudo-terminal. The prepared limo_base subscribes to /cmd_vel_safe, fed by the installed cmd_vel_guard with the prepared guard.yaml. The driver logs commanded mode on the virtual serial device only. Synthetic differential mode, IMU and velocity feedback exercise the odom to base_link message. The fixture checks initial rest, simulated displacement, velocity limiting, packet checksum, command expiry and the final topic endpoints. Timing starts at publication and ends at the first zero packet after a nonzero response. It includes scheduling and transport delays.

Early runs exposed asynchronous endpoint discovery. The local graph briefly reported _NODE_NAME_UNKNOWN_. The fixture now waits up to seven seconds for exact names, rejects unexpected named endpoints and checks the route again at completion. This does not change any physical gate. No images, serial hardware, shared launch settings or motor commands were used on the robot. Raw output is kept locally.

The physical driver enters commanded mode on connection. Leave ttyTHS0 closed until the lab verifies the independent stop, downstream command-loss behavior and supervised procedure. This test assumes the guard and driver remain alive. It cannot establish physical braking, actuator timeout, motion mode, wheel calibration, TF or live Nav2 readiness. The next physical milestone is a separately approved supervised chassis and odometry check under the [protocol](../../SAFETY_PROTOCOL.md).

[Four consecutive trials](trials.jsonl) with the [pinned artifacts](artifacts.txt) passed. Each limited 0.18 m/s to 0.10 m/s. The first three zero packets followed after 0.549–0.557 s. The combined run also passed offline inspection and then returned 2 on the [live graph](graph.json). The integration suite passed 67 tests. No containers remained.
