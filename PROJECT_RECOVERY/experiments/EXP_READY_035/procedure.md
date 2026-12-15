# Physical search readiness · 14 December 2026

Mahmoud requested a physical test after watching the simulated search. Under [stationary authorization](../../TEST_APPROVALS.md), Codex ran host metadata checks and a read-only ROS graph query for Person B on limo003520. Source [091fe76](https://github.com/mahmoud-oscar-tofa/limo_nav/commit/091fe76bd1fd9b8e1af1bcbb86743d61cf9655f8) was also in use by the operator. Build and documentation work used a separate clean Mahmoud_Dev clone. [Timing and authorization](context.txt) · [preflight](preflight.json) · [graph result](graph.json)

## Observation

The Dabai and scanner USB identities and ownership checks passed. There were no visible conflicting drivers, controllers or services. These are metadata checks only. The operator's simulation had ended. The query used the camera image pinned by final_test.sh, no device mappings and loopback domain 93. The client in check mode subscribes and inspects readiness for three seconds. It never enters the supervised execution method. To reproduce on the same Jetson from the repository root, run the following separately from any drive trial.

```bash
cd testing/integration
source /opt/ros/foxy/setup.bash
python3 -B -c "import hallway,json; print(json.dumps(hallway.preflight('limo003520')))"
LIMO_COURSE_DOMAIN=93 bash final_test.sh check --instruction 'go to the black box'
```

The check exited 2 with 11 unmet conditions. No usable search observation source, camera transform, scan, map, wheel odometry or base transform was available to the client. It also could not verify the collision monitor, exclusive guarded route, speed and timeout parameters, navigation actions or local stop. This is a snapshot of an idle graph. No evidence here establishes a hardware defect. The localhost deprecation warning was informational. No physical goal or velocity command was sent.

## Next physical test

Use the [stationary hallway procedure](../EXP_HALLWAY_032/procedure.md) with an empty view, a black box 1–2 m from the camera, then removal. The monitor on domain 94 is separate from the domain 93 mission graph. Detector proposals and camera surface range are inspection data. They cannot establish map localization or qualify an approach. Keep the current unit excluded from drive launch until its independent stop, braking and command-loss behavior have been verified, the exclusive command path and localization are commissioned, and the operator has approved a specific supervised trial. [Physical test protocol](../../SAFETY_PROTOCOL.md)

## Preparing this unit without a motor connection

The old build image ba683c62 was absent on this host. Inspected selected file hashes with an unprivileged read-only shell in a container without a network or hardware mappings. The [available image](image.txt) includes Nav2 and SLAM. Its original driver source matches the hash in [020](../EXP_ROUTE_020/attempt-patched-3/result.json). The separate camera image supplies CycloneDDS in a temporary directory for launch inspection. This identifies software only. It cannot certify chassis behavior.

The [private preparation script](../../../testing/integration/final_prepare.sh) now selects the available lab image on this host. It retrieves pinned source revisions, applies the existing shutdown patch and builds in a temporary private directory. The [stack script](../../../testing/integration/final_stack.sh) selects this image for inspection only. Navigation activation and the physical mission remain restricted to the older host. Neither inspection starts ROS motion services or a driver. The operator reported a stop option. Its function and downstream timeout on this unit remain unmeasured.

Run from the updated branch with the local pinned images. Use the directory the first command prints for STACK.

```bash
bash testing/integration/final_prepare.sh
bash testing/integration/final_stack.sh "$STACK" inspect
```

[Build summary and artifact hashes](build.txt) · [Launch inspection](inspect.txt) · [Integration tests](tests.txt)

All six packages built in 2 min 29 s on the Jetson. The driver produced four unused-variable warnings and the separate twist_marker utility had a possible uninitialized variable. The course does not launch twist_marker. Launch argument inspection passed on private networking with no hardware. The runtime check created and destroyed a temporary node and verified the expected executables. The 48 integration tests passed with Foxy sourced and `python3 -B -m unittest discover` in testing/integration. No containers remained after inspection. The local overlay is /home/student/limo-final-stack.yWMR7O3a. No physical stop, map or driving capability was established by this build.
