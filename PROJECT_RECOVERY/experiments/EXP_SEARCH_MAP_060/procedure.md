# Search map consistency on LM-003520

15 December 2026. Private Mahmoud_Dev checkout with Git publication paused. Stationary observations under the operator's standing authorization. Use ./limo.sh route-check with the real LiDAR, registered depth, read-only chassis telemetry and isolated Jazzy planner, bounded to 95 s for sensors and 55 s for the planner. Check idle devices, exclusive inputs and correct identities before capture. No motor interface in the planner, controller startup, navigation goal, simulator or drive command. Abort on movement, stale input, device contention, or changed identity. Check wheel counters and hardware release after each run.

Compare raw SLAM, raw live, virtual obstacles, costmap and a transient search copy under the same geometry. Check repeated rear returns against the unpadded chassis, confirm any changed cell is wholly interior, preserve unknowns, obstacles on the boundary and outside, and independent depth and virtual obstacles. Keep the 30 cm start and route checks. Record any remaining visibility limitation and distinguish any forward-only planner probe from an exploration goal. Check both plans on updated maps.

For an independent comparison, ./limo.sh route-check --compare-body sends only SLAM an additional scan topic. Only repeated returns deep within the nominal body can be set to NaN on that topic. The full scan still feeds the obstacle layer. No active motion graph changes.

## Results

All runs used LM-003520 and the pinned course overlay in /home/student/limo-map-params.JROG26XV. The private checkout is /home/student/limo-compose.vT20m9hc/project at 89f9dfd plus local changes. Logs, reports and feedback are in ~/.local/state/limo-nav. Times below are Asia/Shanghai on 15 December.

| Start | Search check and outcome |
| --- | --- |
| 18:38:12 | Three of five occupied cells matched the chassis. The center remained unknown. Two cells overlapped the edge. The original 85 cm probe failed outbound. |
| 18:40:42 | Four of four matched. Center 100 → 0. All 68 unknowns preserved. Nav2 returned paths of 0.422 m and 0.424 m for a point 40 cm forward. |
| 18:43:02 | Three of five matched. Center 100 → 0 on both fresh maps. Two edge cells and 79 unknowns retained. Both paths computed to a point 30 cm ahead. |
| 18:45:58 | Alternative mapping input. Center unknown. Depth node failed during shutdown. Excluded from clean results. |
| 18:46:55 | Alternative. Zero occupied cells, 84 unknown including center. Two plans for a point 30 cm ahead. Clean shutdown. |
| 18:47:42 | Four matches. The telemetry relay failed during shutdown. Excluded from clean results. |
| 18:48:37 | Final standard run. Center 100 → 0 on both snapshots. Two matches, one occupied cell retained, 69 unknown. Nav2 planned both legs to a point 40 cm ahead. [Comparison](/home/student/.local/state/limo-nav/route-_xle3_3w/search.png) and [routes](/home/student/.local/state/limo-nav/route-_xle3_3w/route.png). |
| 18:49:16 | Final alternative using --compare-body. Zero occupied and 72 unknown in the 13 × 13 start window. The forward probe failed on refresh, so both proposed paths were discarded. [Log](/home/student/.local/state/limo-nav/20261215-184916-limo-f77ac30ba2b6.log). |

The exit code of 2 in the six clean diagnostics reports insufficient clearance. Each had stationary velocity, stable wheel counters, no chassis fault, five clean planner child exits and successful hardware release. The diagnostic wrappers now finish executor work before releasing the ROS context. The activation and sensor startup warnings are preserved in the logs.

## Interpretation and boundaries

The default check preserves /scan, /map and /map_live. search_map.py uses a transient search copy to separate likely rear self returns. A correction requires a matching SLAM cell, three distinct sweeps with near interior endpoints, a complete cell strictly within the unpadded body, a stationary transform history and no conflicting observed endpoints, low obstacles or virtual walls. The configured dimensions and mount have residual uncertainty. The numbers are cell counts and planned lengths. There was no physical travel.

The physical supervisor and the search client use the classification at a stationary start. Dispatch and the independent moving corridor monitor still require the unmodified map to pass. A corrected planning center alone cannot release the robot. The physical supervisor was import-checked in a device-free Jazzy container. Its drive-capable startup remains untested. The raw front and turn checks, guard and commissioning requirements remain intact.

The alternative scan copy is confined to the stationary route-check guest. It omits supported interior hits from the SLAM input only, using NaN and retaining all bearings. The alternative still leaves unobserved areas, including the center. A fresh planning request ahead of the robot is a probe only. Its initial rectangle covers new space in a straight translation and does not establish turning clearance, controller tracking or a safe return. A probe cannot become an autonomous goal. If it closes on refresh the diagnostic discards the paths.

All six successful acquisitions contained at least 26 unknown cells wholly behind the chassis inside the start check. The next physical dependency is actual coverage of the blind side. Inspect the scanner mounting with the lab or add calibrated rear sensing, then recheck the full exterior and the raw departure corridor. Do not substitute extra padding or assumed free cells. No changes were committed or pushed.

## Verify the evidence

From the private checkout run the following for the saved reports and the six archived depth/LiDAR captures. The beam test uses 254 windows of six real sweeps. It checks that the original input arrays are unchanged, that removed returns fall strictly inside the inset rectangle and that every measured exterior return is retained. The test only checks recorded returns. It cannot infer unobserved objects.

```bash
d=PROJECT_RECOVERY/experiments/EXP_SEARCH_MAP_060
sha256sum --quiet -c "$d/evidence.sha256"
OPENBLAS_NUM_THREADS=1 python3 -B "$d/verify.py" ~/.local/state/limo-nav/20261215-18{3812,4042,4302,4655,4837,4916}-*.log | diff - "$d/result.txt"
```
