# LIMO-NAV | Robotics_Limo_Final

**Text-guided object search and approach on the AgileX LIMO Pro with NVIDIA Jetson Orin Nano**

The operator enters a request such as *find the black box*. The system uses the camera to identify candidates, registered depth to estimate distance, and a live occupancy map to plan an approach. The extended mission saves the starting pose, searches from additional viewpoints when the object is hidden, and attempts a return. A blocked maneuver ends with an operator handoff.

**Status on 15 December 2026** · The team verified stationary sensing and mapping on hardware. An isolated Nav2 run demonstrated search and return with generated inputs. Physical autonomous travel, braking on command loss and the complete round trip remain unverified. The latest directional checks blocked departure in all 24 recorded sensor pairs.

**Update on 16 December 2026** · The LeLaN approach now runs end to end in a Gazebo model of LM-003367 with the lab's own safety layer. The physical robot has not been driven by it. **[Start here: how it works, what is done, what is next](docs/PROJECT_STATUS.md)** · [Continue the work](docs/NEXT_SESSION.md)

[Quick checks](#quick-checks) · [Results](#measured-results) · [Reproduction and publication notes](docs/SNAPSHOT.md) · [Experiment index](PROJECT_RECOVERY/EXPERIMENT_INDEX.md) · [Team and attribution](PROJECT_RECOVERY/TEAM_CONTRIBUTIONS.md)

## Two project goals

| Work | Scope | Evidence |
| --- | --- | --- |
| [Academic proposal](PROJECT_RECOVERY/PROJECT_SPEC.md) | A learned vision-language-action policy approaches a visible object. Independent LiDAR supervision checks translated velocities. | LeLaN and external checkpoint evaluation, deployment measurements, demonstration preparation, trial scoring and replay tools. Real LIMO fine-tuning and the matched physical comparison remain open. |
| [Search and return extension](testing/integration/search_course.py) | Search a new indoor space from a typed object description, approach a stable target and return to the saved pose. | Open-vocabulary detection, online SLAM, Nav2, a dashboard and a supervised command path. The default black box is an example target. |

## How a mission works

```mermaid
flowchart TD
    A["Typed target"] --> B["Prompt matching and NanoOWL"]
    C["RGB and registered depth"] --> B
    B --> D["Confirm target across observations"]
    E["Raw LiDAR"] --> F["Mapping copy with body reflections filtered"]
    F --> G["SLAM Toolbox and live occupancy map"]
    H["Wheel odometry and transforms"] --> G
    G --> I["Viewpoint search and Nav2 planning"]
    D --> I
    I --> J["Speed and direction checks"]
    E --> J
    C --> J
    J --> K["Mux, watchdog, collision monitor and velocity guard"]
    E --> K
    K --> L["Commissioned chassis interface"]
    M["Dashboard stop and local stop"] --> J
    M --> K
```

1. **Acquire and synchronize.** The sensor relay checks timestamps, frame IDs and sensor identity. The dashboard displays image age, model score, range, scan coverage and navigation state. Treat the displayed score as a model output. Its probability calibration has not been established.
2. **Build the map.** The LM-003520 profile filters recurring interior reflections on a separate mapping stream. The obstacle layers retain the original LiDAR measurements. Unknown space stays unknown.
3. **Choose a viewpoint.** The planner considers the current view first, then reachable viewpoints with useful unexplored space. A candidate needs consistent observations before it can become an approach goal.
4. **Supervise each command.** The physical profile prohibits reverse. Straight travel checks the front, sides and registered depth. Any steering or pivot also requires a full raw turn check and current map clearance. The physical behavior tree has no automatic recovery spin or backup.
5. **Verify the outcome.** The mission records target arrival separately from home arrival. If returning requires an unavailable turn, the supervisor stops and reports a handoff.

The implementation uses a nominal 0.65 m target stand-off and a 10 s stationary phase. The search budget allows up to three additional viewpoints, a 3 m radius, 8 m of cumulative travel and 180 s. These are software settings. The current unit has no completed physical commissioning record.

## Measured results

| Test | Result | Interpretation |
| --- | --- | --- |
| [Jetson inference](PROJECT_RECOVERY/analysis/hybrid_memory.md) | Compact hybrid mean latency of 12.01 ms for repeated prompts and 35.85 ms for changed prompts | Decoded RGB and text through CPU action output using an external checkpoint. Sensor acquisition and robot control are outside this timing. |
| [Stationary LIMO integration](PROJECT_RECOVERY/experiments/EXP_NAV_049/procedure.md) | 559 viewer scans, 262 detector frames and 32 navigation grids in a 65 s session | Passive wheel feedback and isolated driver output. No chassis command was sent. |
| [Isolated Nav2 corner trial](PROJECT_RECOVERY/experiments/EXP_NAV_049/results.jsonl) | 3.920 m simulated travel and 0.057 m simulated home error | Generated scans, idealized odometry and synthetic target observations. |
| [Mapping filter](PROJECT_RECOVERY/experiments/EXP_BODY_MAP_063/procedure.md) | 10,760 likely internal returns omitted and 67,220 exterior returns preserved | Recorded measurements in 290 six-scan windows. |
| [Directional clearance](PROJECT_RECOVERY/experiments/EXP_DIRECTION_064/procedure.md) | All 24 recorded pairs had side gaps. Depth fully covered 0 of 15 front gaps. | With the estimated mount, the closest valid depth rays at LiDAR height crossed about 11 cm past the nose. Neither straight travel nor a turn passed. |

## Quick checks

Use Python 3.8 or later from the repository root. These two commands run locally without motor access.

```bash
python3 -B code/edge_benchmark/bench.py --kind smoke --config cpu-smoke --output /tmp/limo-bench.csv
python3 -B testing/evaluation/compute_metrics.py testing/evaluation/examples/run_sheet.csv testing/evaluation/examples/events.csv
```

The first exercises the benchmark runner with a fixed CPU calculation. The second scores three example missions. [The verification guide](docs/SNAPSHOT.md) lists the selected test suites, dependencies and lab-specific files.

## Source guide

| Area | Entry points |
| --- | --- |
| Simulation | [Gazebo model and study tools](simulation/README.md) · [Robot inventory](docs/ROBOT_INVENTORY.md) |
| Final physical tests | [Final runbook](docs/FINAL_RUNBOOK.md) · [Motion acceptance tests](code/motion_check/motion_check.py) · [Live LeLaN bridge](code/vla_drive/vla_node.py) · [Demo recorder](code/demonstrations/record_demo.sh) · [Demo-to-results pipeline](code/demonstrations/run_pipeline.sh) |
| Jetson deployment and performance | [Benchmark runner](code/edge_benchmark/README.md) · [Models](code/edge_benchmark/MODELS.md) · [Device checks](code/edge_deploy/README.md) |
| Data preparation and evaluation | [Demonstration preparation](code/demonstrations/) · [Evaluation protocol](testing/evaluation/PROTOCOL.md) · [MCAP import](testing/evaluation/MCAP.md) · [Approach scoring](testing/evaluation/APPROACH.md) |
| Perception and geometry | [Sensor relay](testing/integration/course_export.py) · [Object observations](testing/integration/search_perception.py) · [Transforms](testing/integration/sensor_tf.py) |
| Mapping and planning | [Room map](testing/integration/room_map.py) · [Search maps](testing/integration/search_map.py) · [Nav2 launch](testing/integration/final_navigation.launch.py) · [Behavior tree](testing/integration/forward_navigation.xml) |
| Supervision | [Directional clearance](testing/integration/directional_clearance.py) · [Speed gate](testing/integration/speed_gate.py) · [Physical supervisor](testing/integration/live_runtime.py) · [Stop protocol](PROJECT_RECOVERY/SAFETY_PROTOCOL.md) |
| Dashboard and logs | [Web interface](testing/integration/hallway.html) · [Server](testing/integration/hallway.py) · [Session manager](testing/integration/session.py) · [Compose services](compose.yaml) |
| Technical record | [Project recovery](PROJECT_RECOVERY/README.md) · [Decisions](PROJECT_RECOVERY/DECISIONS.md) · [Failure registry](PROJECT_RECOVERY/FAILURE_REGISTRY.md) · [Presentation evidence](PROJECT_RECOVERY/PRESENTATION_EVIDENCE.md) |

## Deployment boundary

The lab launcher uses the robot-specific ROS installation, pinned images, cached model assets and a prepared navigation overlay. The dashboard listens on loopback port 8767 and the session manager keeps a combined log. Hardware checks also verify the original project checkout. A fresh clone of this repository supports code review and offline checks. The [lab handover](PROJECT_RECOVERY/HANDOVER_NEW_SSH.md) documents the separate installed environment and the remaining physical checks.

The original team repository is [limo_nav](https://github.com/mahmoud-oscar-tofa/limo_nav). This edition includes the local integration work through experiment 064. See [contributors and upstream sources](PROJECT_RECOVERY/TEAM_CONTRIBUTIONS.md) for role assignments, external models and AI-assisted development.
