# Publication and verification record

## What this edition includes

The source is the [Mahmoud_Dev tree at 89f9dfd](https://github.com/mahmoud-oscar-tofa/limo_nav/tree/89f9dfde08d44c5269a5422e093e33793ca34309), plus local work completed through 15 December 2026 on LM-003520. The destination is [Robotics_Limo_Final](https://github.com/MahmoudAsadi97/Robotics_Limo_Final). Its initial commit `dc22e98` supplies the parent history. The [original history](https://github.com/mahmoud-oscar-tofa/limo_nav/commits/89f9dfde08d44c5269a5422e093e33793ca34309) remains available for attribution.

The production source, tests, Compose configuration, scripts and 79 experiment directories cover the following work.

| Workstream | Where to start |
| --- | --- |
| Edge deployment and model provenance | [Edge decisions](edge_decisions.md), [model manifests](../PROJECT_RECOVERY/model_manifests/), [latency and memory analysis](../PROJECT_RECOVERY/analysis/) |
| Training preparation and evaluation | [Demonstration tools](../code/demonstrations/), [data manifests](../PROJECT_RECOVERY/dataset_manifests/), [trial metrics](../testing/evaluation/) |
| Search, detection, safety and return | [Mission client](../testing/integration/final_mission.py), [search policy](../testing/integration/search_course.py), [watchdog and collision test](../PROJECT_RECOVERY/experiments/EXP_SAFETY_047/) |
| Stationary deployment | [Compose session](../PROJECT_RECOVERY/experiments/EXP_COMPOSE_048/procedure.md), [passive mapping](../PROJECT_RECOVERY/experiments/EXP_MAPPING_050/procedure.md), [physical preflight](../PROJECT_RECOVERY/experiments/EXP_LIVE_051/procedure.md) |
| Calibration and control | [Sensor transform evidence](../PROJECT_RECOVERY/experiments/EXP_SENSOR_TF_056/procedure.md), [stop communication](../PROJECT_RECOVERY/experiments/EXP_SAFETY_LINK_057/procedure.md), [wheel test status](../PROJECT_RECOVERY/experiments/EXP_WHEEL_STAND_058/procedure.md) |
| Final integration | [Map checks](../PROJECT_RECOVERY/experiments/EXP_SEARCH_MAP_060/procedure.md), [scan widths](../PROJECT_RECOVERY/experiments/EXP_SCAN_GRID_062/procedure.md), [body filtering](../PROJECT_RECOVERY/experiments/EXP_BODY_MAP_063/procedure.md), [direction checks](../PROJECT_RECOVERY/experiments/EXP_DIRECTION_064/procedure.md) |

The [source README](LAB_README.md) and [source operating agreement](LAB_AGENTS.md) retain the original branch context. Existing lab notes, absolute paths and checksum ledgers refer to the environments and file versions in which measurements were made. Current code may differ from earlier experiments.

## Verify the copy

The publication checks ran on Linux aarch64 with Python 3.8, the existing ROS 2 Foxy environment, NumPy, OpenCV, PyYAML and Pillow. A private dependency directory supplied `mcap-ros2-support==0.5.7`, `mcap==1.7.0`, `lz4==4.3.3` and `zstandard==0.23.0`. These versions record the lab run. See [dependencies](../PROJECT_RECOVERY/DEPENDENCIES.md) for the individual workflows.

On a prepared Foxy host, run the following from the root with those dependencies on the Python path. The selected checks do not start a robot driver.

```bash
set -e
source /opt/ros/foxy/setup.bash
export OPENBLAS_NUM_THREADS=1
for suite in code/edge_benchmark code/edge_deploy code/demonstrations testing/evaluation testing/replay testing/perception PROJECT_RECOVERY/scripts
do
    python3 -B -m unittest discover -s "$suite" -q
done
(
    cd testing/integration
    python3 -B -m unittest -q test_speed_gate test_directional_clearance test_hallway test_session test_course_export test_course_clearance test_robot_profile
)
```

| Selected tests | Passed |
| --- | ---: |
| Edge benchmarks | 21 |
| Device and safety checks | 36 |
| Demonstration preparation | 15 |
| Trial evaluation | 24 |
| Replay | 7 |
| Perception | 4 |
| Publication and backup scripts | 6 |
| Integration contracts | 47 |
| **Total** | **160** |

The initial check skipped 13 MCAP-dependent cases. After installing those dependencies privately, all 160 selected cases ran and passed. The two quick checks in the README also completed. The separate [17 Jazzy checks](../PROJECT_RECOVERY/experiments/EXP_DIRECTION_064/ros.txt) overlap some of these cases. No physical mission was run for publication.

## Reading the evidence

- The linked upstream commit holds the previously published per-beam JSON records and historical approval files. This copy includes their summaries, plots and analysis code. Raw classroom images, bags, local run directories, private inputs, the five original supplied files, generated report PDF and preview, weights and TensorRT engines remain outside the snapshot.
- Device profiles identify the unit and sensor pair that the code checks. Calibration is relative to the nominal mount. Each physical robot needs its own verified configuration and measured stopping record. The current commissioning table is empty.
- The [lab launcher](../limo.sh) expects the prepared image versions and navigation overlay on the original robot. Some hardware prechecks explicitly require the original remote and branch. A clean clone cannot reproduce private-data checks or drive the chassis on its own.
- The archived LeLaN GitHub workflow is scoped to the source project’s development branch. This import on `main` does not run that workflow or download checkpoints.
- The [project results](../PROJECT_RECOVERY/RESULTS.md), [requirements](../PROJECT_RECOVERY/REQUIREMENTS_TRACEABILITY.md) and [team record](../PROJECT_RECOVERY/TEAM_CONTRIBUTIONS.md) document what the team measured, which work remains and where the models came from.
