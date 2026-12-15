# LM-003520 stationary footprint comparison, 15 December 2026

Standing authorization for each bounded stationary run. From the private Mahmoud_Dev checkout run ./limo.sh route-check --compare-footprint on real room observations. The preflight checks ownership, camera and scanner identities and the idle chassis before each session. The host samples feedback through an exclusive read-only descriptor and checks zero velocity and stable wheel counters. Sensors limited to 95 s, isolated planning guest 55 s. No command device, network interface beyond loopback, driver, motion controller or simulation. No approval or authorization for physical motion implied. Stop on hardware faults, movement, unexpected publishers or missing fresh data. Verify device release and inspect session logs.

Compare Nav2 layers on the same live costmap, clearing off first and then obstacle only and both layers. Confirm the settings via ROS parameter services and check the published polygon against the 322 by 220 mm nominal body plus 10 mm navigation padding. Count cells in and outside the footprint, with boundary-intersecting cells separate. Keep full scans, raw SLAM, registered depth, the unknown-space policy, exact goal cell and exploration checks. Test the final settings again on a fresh startup. Keep logs local and do not publish to GitHub.

In a repeat comparison, request ComputePathToPose from the same robot reference to 85 cm forward and back at each stage. Log the destination cell cost and the measured path lengths separately from the autonomous exploration check.

In a full-scan measurement the y maximum was 0.0184 m and the outer pair of vertices was at y = 0.12 m. Nav2 Jazzy [setConvexPolygonCost](https://api.nav2.org/nav2-jazzy/html/costmap__2d_8cpp_source.html#l00399) returns false when any corner falls outside the map. Add a border of unknown grid cells to the stationary planner input, preserving all cell positions and raw /map values. Check the added border and published polygon at each stage.

Repeat with ROS context shutdown via SIGTERM to avoid Python SIGINT interrupting Future construction. Check all five process exits and the combined log for tracebacks.

## Results on LM-003520

The private checkout is /home/student/limo-compose.vT20m9hc/project on Mahmoud_Dev, based on 89f9dfd with local changes. All times are Asia/Shanghai on 15 December 2026. Logs and session directories are under ~/.local/state/limo-nav. The published polygon reached ±17.1 and ±12 cm in base_link, matching the [AgileX body specifications](https://github.com/agilexrobotics/limo_pro_doc/blob/master/Limo%20Pro%20user%20manual%28EN%29.md#13-tech-specifications) and this deployment’s padding. This checks configured geometry. The particular unit was not independently measured.

| Start | Global center across stages | Observation |
| --- | --- | --- |
| 18:23:51 | 100 → 99 → 75 | All 73 wholly exterior occupied cells remained. One cell crossing the padded edge cleared. |
| 18:24:32 | 0 on startup | Outbound plan failed. A free center alone does not establish a route. |
| 18:25:38 | 100 → 99 → 99 | The original map cut off part of the footprint. Both legs failed. |
| 18:26:55 | 100 → 99 → 0 | After adding an unknown border, the same known goal 85 cm ahead failed in the first two stages. Both layers together yielded 0.931 m out and 0.887 m back. All 68 wholly exterior occupied cells remained. No boundary losses or exterior unknowns converted to free. See route-xc531ftd/footprint.png and route.png. |
| 18:27:28 | 0 on startup | Planned to 55 cm and back. A Python Future traceback during shutdown invalidated clean completion. |
| 18:28:32 | 100 → 99 → 0 | Original map again cut the footprint. With the unknown border the center cleared. All 62 wholly exterior occupied cells remained. The 85 cm goal was unknown, outbound rejected. Both paths to the nearer 55 cm point succeeded. All five child processes exited 0 after the shutdown change. See route-_0odq6ke. |

Counts refer to a 49 × 49 window at 5 cm resolution and the occupied cells observed at baseline. These measurements do not establish detection of every real obstacle. In both final comparisons the independent exploration check saw a start value of 100 on /map_live. Exit 2 reports this veto. No mission was authorized or executed. The robot remained stationary and the host released the devices.

## Reproduction and limitations

Run `./limo.sh route-check --compare-footprint` from the private checkout for the bounded stationary diagnostic after checking exclusive access. Use `./limo.sh route-check` for direct startup with clearing on. The isolated stationary planner pads its map with six unknown cells per side at this resolution. This border is specific to the diagnostic. The original SLAM grid is preserved. The live launch selects both global layer flags for LM-003520 only. Generated YAML was checked in the pinned Jazzy image without executing launch actions. Global geometry, clearing flags, unknown policy and planner settings matched the diagnostic. The local costmap was unchanged, and the unlabeled configuration kept its original global costmap. A powered launch and the map-edge case on that launch remain untested.

Run `python3 -B PROJECT_RECOVERY/experiments/EXP_FOOTPRINT_059/verify.py ~/.local/state/limo-nav/20261215-18{2351,2432,2538,2655,2832}-*.log` from the checkout to recount retained cells and check stationary feedback. The known failed shutdown at 18:27:28 is preserved separately in the manifest. The next issue is attributing the occupied raw search cells to individual observations, including possible body returns. Keep unobserved areas unknown and preserve the independent collision checks. No GitHub publication.
