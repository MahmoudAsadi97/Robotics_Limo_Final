# Search in an unfamiliar room · 14 December 2026

Mahmoud requested a named search that works across environments. Codex updated Person B's integration software on Mahmoud_Dev from 4eeb3cd. The existing mapping and live grid nodes come from the private course overlay. This extension retains the academic visible-object approach and the operator's bounded exploration and return task. Work on limo003520 used the [standing authorization](../../TEST_APPROVALS.md) for software, simulated sensors, browser checks and isolated ROS. No physical driver, camera, wheel command or shared mapping session was started.

## What changes in a new room

Start a **fresh online mapping session** whenever the robot is relocated. The launch uses slam_toolbox in mapping mode with no stored map file. A running mapper can retain the previous room even when its messages have fresh timestamps. The mission never resets shared nodes. The room menu is only for generating simulations. A physical mission gets an object instruction and the current sensor streams.

Previously the demo supplied a complete hallway, the named client read raw /map and the global planner allowed unknown cells. Now the [client](../../../testing/integration/final_mission.py), Nav2 global static layer and course dashboard for search and observation use /map_live. The viewer carries this grid under its existing /map wire key. The legacy course client still reads /map. [Parameter generation](../../../testing/integration/final_params.py) retains unknown space and disables planning through it. [Launch inspection](../../../testing/integration/final_navigation.launch.py) rejects the old configuration.

The named mission requires one slam_toolbox publisher on /map and one live_map on /map_live. It ignores earlier and out-of-order grids, checks for a grid published after client startup, and rejects future or over-six-second-old grids. It checks clearance again on map updates during navigation and waits up to six seconds after arrival for a new publication. The timestamp measures publication time. It cannot certify scan quality or localization accuracy.

After the [ten-second supervised check](../EXP_SEARCH_037/procedure.md), [search](../../../testing/integration/search_course.py) saves home, observes eight headings if needed, and ranks reachable viewpoints by additional free space and boundaries with unknown space. Only known clear corridors qualify. It confirms the target, aims for 0.65 m separation and checks the route home again on each leg. Limits remain three extra viewpoints, 3 m radius, 8 m total and 180 s including the hold. A fault stops the mission. A normal unsuccessful search returns when the route and budget permit. A negative result only describes the area searched.

## Reproduce the offline tests

From the repository root on the Jetson, run these separately. Forward port 8767, open http://127.0.0.1:8767/ and select a layout and **Out of sight**. Enter **find a red backpack** and click **Run simulation**. The first map shows the initial scan. Compare the same prompt with **In view** and **Missing**. WebKit under Xvfb displayed the growing map, two new viewpoints and the return leg in the divided room.

```bash
bash testing/integration/hallway.sh --search-demo --seconds 600
source /opt/ros/foxy/setup.bash
(cd testing/integration && python3 -B -m unittest discover -v)
python3 -B PROJECT_RECOVERY/experiments/EXP_MAPPING_038/measure.py
for layout in corner junction partition
do
  bash testing/integration/final_test.sh rehearse-search 'find my backpack' "$layout"
done
bash testing/integration/final_test.sh rehearse
```

[61 tests](tests.txt) passed. The [world](../../../testing/integration/search_world.py) starts each 6 m square grid unknown at 5 cm resolution. Each synthetic survey casts 720 rays up to 2.2 m and stops at walls. The planner only sees measured cells. The camera model uses a 62 degree field of view and line of sight. Object placement is independent of the instruction. [72 deterministic trials](sweep.csv) used three layouts, three placements and eight starting headings at 45 degree intervals. All 48 present cases reported found and all 24 missing cases reported not found. Every trial passed the home pose check. A repeat produced identical CSV. These are geometry tests with perfect pose and object labels. The sweep skips the hold and accelerates travel. It does not evaluate recognition, real SLAM, wheel dynamics or real-time search coverage.

| Hidden target at initial yaw 0 | New viewpoints | Simulated round trip | Free area at start and finish | Isolated ROS log |
| --- | ---: | ---: | --- | --- |
| L-shaped hallway | 1 | 3.90 m | 3.355 to 7.488 m² | [corner](ros-corner.txt) |
| T-junction | 2 | 4.70 m | 3.765 to 6.675 m² | [junction](ros-junction.txt) |
| Divided room | 2 | 5.725 m | 4.258 to 9.088 m² | [partition](ros-partition.txt) |

The table measures interpolated simulation. The separate ROS logs use network-disabled Jazzy on domain 97, no devices, image sha256:02e330184201eb334bfb20b6838e957ff10736dbf30a24d4d21c9b5dc4e19ceb, synthetic transforms, grids every 0.2 s, fixed scores and mock action servers. Goals complete instantly in the successful cases. Each run waited at least ten seconds before its first goal, reached 0.65 m and returned. The T-junction fault changed only the live grid at an accepted goal. Navigation was cancelled and the remote stop reached the mock mux. The other layouts injected a near obstacle during a turn. A stop before search produced no further goals. The [legacy rehearsal](ros-legacy.txt) also passed.

## Overlay inspection and physical status

The following reconstructs the isolated inspection using the existing local build. Leave the original overlay intact.

```bash
s=$(mktemp -d "$HOME/limo-map-params.XXXXXXXX")
cp -a ~/limo-final-stack.yWMR7O3a/{install,src} "$s/"
python3 -B testing/integration/final_params.py "$s"
bash testing/integration/final_stack.sh "$s" inspect
```

[Inspection](inspection.txt) passed with the regenerated files. Inspecting the previous directory exited 1 as expected. [Hashes and diagnostic](overlay.txt) identify the configuration. This checks launch arguments without activating navigation. The [last read-only graph check](../EXP_SEARCH_037/readiness.json) reported 11 unmet conditions. The launcher still excludes limo003520 for physical motion. Verify the [independent stop and command-loss response](../../SAFETY_PROTOCOL.md), guard route, odometry, transforms, mapping, sensor timing and Nav2 before a separately supervised and approved physical session. Measure map cadence and confirm that real motion leaves sufficient time for the return. The hallway monitor remains read-only. Find this revision with `git log -1 --format=%H -- PROJECT_RECOVERY/experiments/EXP_MAPPING_038/procedure.md`.
