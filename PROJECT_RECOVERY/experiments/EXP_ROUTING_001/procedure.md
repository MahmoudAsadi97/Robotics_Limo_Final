# EXP_ROUTING_001 · static bring-up and synthetic routing study

Recorded 11 December 2026 on Mahmoud_Dev, base 2c283be2e0b202f9082fa290ce66c932dfc38791. This was an offline study of installed software profiles and declared graph invariants. No ROS environment was sourced for discovery, no middleware participant or container was started and no sensor, serial or actuation interface was opened. A host Python import was used to inspect Foxy's enum names without initializing ROS. Physical approval was unnecessary for this study. EXP_SENSOR_001's closed approval remains independent.

## Inputs and method

| Input | Check |
|---|---|
| Local school image 75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401 | Read Docker image tar members and order layers according to its manifest. Inspect selected package definitions, launch includes, driver source and entrypoint. Record file hashes and relevant lines. The first inventory is in school_image.json. The second pass added command-mode and auxiliary stream settings in school_driver_review.json. |
| Local classroom image ba683c62c16e853ba6bd3fce0d8a1d0bbda43ef8a0ee53dab5e98bc6bef1a4fa | Read the image without starting the default entrypoint. Prior guard evidence and this image's source/launch inventory establish its separate control profile. |
| Host launcher/service definitions | Record hashes, relevant device/IPC/network/restart flags and the allowlisted nonsecret configuration fields in host_launchers.json. |
| Team safety source at 31eccddbd87135e599020cf522773e7e8b20f2d9 | Read-only git show of twist_mux.yaml, collision_monitor.yaml, safety.launch.py, cmd_vel_watchdog.py and intervention_logger.py. Inspect writers/readers, lock and watchdog placement. Attribution remains with the team. |
| Synthetic nominal graph and eight fault injections | Compare contract.json with synthetic_graph.json, then replay each explicit mutation using replay.py. One scope comparison uses the unmodified previous local graph-16.json captured during the first read-only ROS audit. |

From the repository root, file-only commands reproduce the results. CLI exit 0 means the saved graph matched the declared contract. Exit 1 means mismatch and exit 2 means invalid input. No output releases a physical test.

```bash
python3 -B -m unittest discover -s code/edge_deploy -p test_command_route.py -v
python3 -B code/edge_deploy/check_command_route.py PROJECT_RECOVERY/experiments/EXP_ROUTING_001/contract.json PROJECT_RECOVERY/experiments/EXP_ROUTING_001/synthetic_graph.json
python3 -B PROJECT_RECOVERY/experiments/EXP_ROUTING_001/replay.py
```

With the same local images available, the following commands reproduce static inspection. Run outside performance measurements because image export reads several GB. Review stdout or save into a new evidence directory.

```bash
python3 PROJECT_RECOVERY/scripts/inspect_bringup_image.py --sensor-details ros2-jazzy-limo:20260929
python3 PROJECT_RECOVERY/scripts/inspect_bringup_image.py --sensor-details limo-lab:jazzy-cam
```

The nominal fixture matched and eight fault variants failed their required invariants. Nine tests passed. The previous loopback-only domain-16 snapshot could not establish the command contract. A matched route supplies topology evidence within one observed domain. The true middleware participant identities, all actuators and bridges, stream health, lock/lifecycle state, physical wiring, downstream fail-safe and stopping response remain separate verification obligations. [Findings and concrete sensor-only preparation](../../analysis/bringup_and_routing.md)
