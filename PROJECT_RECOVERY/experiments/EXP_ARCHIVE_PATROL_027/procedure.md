# Replay the November classroom patrol

Mahmoud, Noah and Kilian's November assignment report describes a successful physical patrol from A through B, B_turn and C, then back to A in 46.6 seconds. They had previously skipped an unreachable A goal and adjusted C after pauses near the side of the aisle. They initialized the pose on their saved map and checked that the live scan aligned with the wall. In separate straight-line tests the reported mean travel for a 2.00 m goal was 2.0543 m at the lower speed and 2.0817 m at the higher speed. These are historical group measurements. [Source inventory](../../REFERENCE_INVENTORY.md#ros-lab-report-and-media)

## Reproduce the December comparison

From the private checkout on the Jetson, supply the original local lab ZIP. The container reads the arena_v2 image, map metadata and waypoint YAML. It does not execute programs from the archive. The other submission ZIP supplies the historical report and is unnecessary for running the replay.

```bash
cd /home/student/limo_nav_mahmoud_session
bash testing/integration/run_ros.sh /home/student/limo_nav/Labo_ROS_Noah__Mahmoud__Kilian_Anton20261125_111255.zip patrol
```

The runner uses the same pinned, device-free Jazzy image and planner configuration as the black-box rehearsal. It converts the saved image to ROS trinary cells, including the image-to-map row flip and origin, and uses the box mission's 0.24 m planning margin around unknown and occupied cells. Nav2 plans each leg from the last simulated endpoint. The tracker checks its disc footprint against the original grid on each step. Waypoint headings are assigned ideally after each arrival. The tracker accepts a position error up to 0.06 m. The procedure sends zero wheel commands.

## Outcome and next use

All four goals were reached on the 379 × 216 map at 0.05 m per cell. The simulated path lengths were 1.968, 0.030, 1.168 and 0.749 m. The route ended 0.056 m from its start. The short B_turn leg measures translation only. The replay does not measure turn execution, localization accuracy, obstacle motion or physical arrival. Its 5.6 cm endpoint error comes from the tracker tolerance. The separately reported 5.6 cm in the November SLAM exercise compared estimated poses on return to a taped starting point. [Per-leg numeric evidence](result.json)

Use the archived patrol as a regression for changes to route planning and footprint handling. On the current robot, record the starting pose from live localization, verify agreement between the scan and the current room map, and record target arrival and return-home errors separately. A skipped waypoint is a failed leg for these metrics. The prior route used preset coordinates. Finding a black box from a text request requires separate identity and localization evidence.
