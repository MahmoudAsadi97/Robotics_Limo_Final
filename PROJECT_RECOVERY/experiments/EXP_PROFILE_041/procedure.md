# Lab robot identification and stationary integration · 14 December 2026

Mahmoud authorized stepwise work and confirmed access to the onboard emergency button. Codex used the [standing stationary authorization](../../TEST_APPROVALS.md) for Person B on the Orin Nano limo003520. Source was 91b36e9 with this revision's profile changes. No chassis port was opened. Operator access is recorded separately from measured braking and command-loss response.

The new [profile reader](../../../testing/integration/robot_profile.py) reads selected fields without executing the school configuration files. Run `python3 -B testing/integration/robot_profile.py` on each Jetson. Cross-check the printed label with the chassis. Standard new units get inventory only. The profile table preserves existing launcher eligibility for the two known hosts. It never certifies motion. Unexpected identity, base port or lab domain blocks the corresponding launch. Offline builds, inspections and rehearsals can use either reviewed installed image. The older robot was tested with synthetic metadata only.

[Inventory](inventory.json) identifies the school domain 14 and Jazzy domain 42. The project keeps its private domains separate. Lab settings select ttyTHS0. The private overlay's generic limo_base launch defaults to ttyUSB1, absent here. ttyUSB0 belongs to the scanner. Inspecting limo_driver.cpp showed that the driver enables commanded mode on connection and supplies /odom. No read-only odometry startup was attempted. The lab wrapper and inspected sources contained no measurement of downstream command-loss braking.

## Reproduction on the audited unit

After [ownership and identity checks](preflight.json), the 60-second stationary session used domain 94 with no chassis mapping. The camera container mapped video and camera USB interfaces, the scanner mapped only ttyUSB0, and the detector and telemetry containers had no explicit serial devices. A dashboard sample showed 298 scan points at 198 ms age and a 149 ms vision result. Raw logs remain local. The scene was unlabeled. Results measure transport and timing only.

```bash
source /opt/ros/foxy/setup.bash
cd testing/integration
python3 -B -m unittest discover -v
bash final_stack.sh /home/student/limo-map-params.JROG26XV inspect
bash final_test.sh rehearse-search 'find my backpack' corner
bash hallway.sh --hallway --seconds 60 --port 18789 --target 'black box'
```

[67 tests](tests.txt) passed. [Launch inspection](inspect.txt) used the private 038 overlay without hardware. The isolated [ROS fixture](ros.txt) passed the hold, approach, return, cancellation and pre-start stop cases. Restore with the [038 instructions](../EXP_MAPPING_038/procedure.md). Next verify unit-specific command-loss behavior and the guarded path before any [separately approved motion](../../SAFETY_PROTOCOL.md). Live odometry, mapping, Nav2 and search remain unverified.

[Stationary summary](stationary.json) was produced with `python3 -B measure.py LOG SESSION_DIRECTORY` from this experiment directory, using the local session ending 67b7hpwh. Median age across 269 results was 140 ms and two exceeded 250 ms. Raw scores reached 0.31 for the carrying case prompt in 263 frames and the literal black box prompt in three. Counts can overlap. No independent scene label was available. Compare placement and removal with a fixed camera before treating the broader prompt as evidence of the requested object.

The scanner logged six checksum errors at startup and the camera failed to set property 2035. Streaming continued. Last periodic totals included 343 RGB frames, 343 depth frames and 456 scans. The session exited zero, release checks passed and no containers remained. Verify sensor health and depth alignment before motion.
