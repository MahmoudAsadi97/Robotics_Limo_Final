# Stationary chassis integration · 14 December 2026

Mahmoud requested chassis integration on limo003520. Codex worked for Person B from 1336a85 under the standing stationary authorization. [Inventory](inventory.json) checked school identity, console status, visible port ownership, services and container conflicts without opening ttyTHS0. Only virtual serial devices were opened. No live base or motor command was started.

The generic launch defaults to ttyUSB1 and remaps odom to /wheel/odom. The driver executable instead expects a bare port name and defaults to no odometry transform. The [shared definition](../../../testing/integration/chassis_nodes.py) uses the guard on /cmd_vel and remaps the driver subscription to /cmd_vel_safe. It preserves /odom and /imu, enables odom to base_link and validates the reduced guard limits. [Launch inspection](inspect.txt) checks executables and parameters only. There is no new physical drive activation.

From testing/integration on the Jetson, with the [038 overlay](../EXP_MAPPING_038/procedure.md), run these software checks.

```bash
python3 -B chassis_feedback.py
bash final_stack.sh ~/limo-map-params.JROG26XV inspect
bash chassis_check.sh ~/limo-map-params.JROG26XV
source /opt/ros/foxy/setup.bash
python3 -B -m unittest discover -v
```

[70 tests](tests.txt) passed. Private serial tests covered partial frames, corrupt checksums, synthetic motion, settings restoration and absence of outbound bytes. The [042 fixture](../EXP_CHASSIS_042/procedure.md) now also runs the installed gyro_odom executable. [Synthetic results](fixture.txt) show gyro input, both odometry transforms, 174 odometry samples and a zero packet after 0.553 s. The fixture checks final fused displacement within 2 mm of wheel odometry. This is ideal feedback with no physical brake measurement.

## Pending physical sample

With drive power isolated while the controller remains powered or the wheels clear on a stable lab stand, the attending operator can run `python3 -B chassis_feedback.py --listen`. The [receiver](../../../testing/integration/chassis_feedback.py) opens only the reviewed UART read-only, temporarily sets raw 460800 baud, reads for five seconds and restores the terminal configuration on exit. It never writes packets or enables commanded mode. Opening a physical UART can affect line state. The settings and ownership checks cannot establish electrical isolation. Local samples and summary remain in a private limo-feedback directory. An incomplete report can indicate missing passive broadcasts. Do not start the commanded driver as a workaround. Verify actual motion mode, feedback, stop and command-loss response before any separately approved [physical trial](../../SAFETY_PROTOCOL.md).
