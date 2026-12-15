# Directional clearance on LM-003520

15 December 2026. Work in the private Mahmoud_Dev project at 89f9dfd with local changes. Keep the shared checkout and the installed overlays intact. Another operator owns the running camera and chassis. This work uses archived real measurements and software checks only. No robot device, running ROS graph, motor command or Git publication.

The operator requested a forward approach with independently checked turns and registered depth evidence. Compare both saved camera and laser captures in experiment 056. Verify all gate inputs, front and side coverage, actual support for missing rays, turn and reverse decisions. Retain the physical commissioning, ownership, stop, raw obstacle and live-map checks. Describe hardware limitations explicitly.

## What changed

The LM-003520 physical preflight, physical supervisor and command gate evaluate straight and turning clearance separately. The camera, its color intrinsics and LiDAR use original timestamps with a maximum span of 50 ms. The oldest source expires at 250 ms. Front and side near returns take priority over missing rays. Within the 240° forward and side sector, a gap over 5° outside the central 60° prevents straight travel. A front gap needs current registered floor and obstacle checks plus valid depth throughout the projected laser-plane patch from the physical nose to 0.60 m. Projection uses the existing relative mount estimate, an extra pixel at the edges and 20 mm beyond the patch in optical depth. These margins are conservative design choices awaiting physical validation. No point, scan bin or occupancy cell is filled.

For straight translation, the map may leave unknown cells entirely behind the initial padded tail. Every occupied cell within the existing route margin still blocks. Grid corners determine whether a cell lies behind the tail. Tracking allows up to 10 mm of lateral localization difference and 0.04 rad of heading difference for this map query only. The original turn query always checks the full margin. The physical speed gate checks bounded commands again against independent sensor subscriptions. Any yaw, including steering, needs full raw turn clearance and a recent affirmative map check from the sole mission publisher. Rejected motion stops and latches. Reverse remains prohibited. The private navigation tree does no automatic clearing or recovery spins. Explicit turns require fresh clearance.

A blocked turn limits viewpoint selection to the current heading. If target alignment or return needs an unavailable turn, the mission requests operator handoff and enters the stop path. There is no claim of home arrival on handoff. The dashboard and combined run log distinguish forward sensor evidence from turn clearance. The commissioning record remains empty. No motor-capable test was started.

## Recorded checks

[Raw pair analysis](result.txt) used the case and hallway captures from experiment 056. [Jazzy checks](ros.txt) passed with the corresponding recorded depth converted back to millimeters and decoded as Image, LaserScan and CameraInfo messages. Metadata omitted in those archives required the fixed grid range bounds from experiment 062, depth time as the CameraInfo time, and the later sensor timestamp as the evaluation time. These substitutions are confined to offline analysis. Live streams require their own timestamps. The checks cannot establish runtime latency, motion compensation, current obstacles, absolute calibration or stopping performance.

| Recording | Pairs | Front gaps | Fully covered by depth | Side gaps | Straight passes | Turn passes |
|---|---:|---:|---:|---:|---:|---:|
| Case | 12 | 7 | 0 | 46 | 0 | 0 |
| Hallway | 12 | 8 | 0 | 37 | 0 | 0 |

All 24 pairs had at least one side gap. The nearest valid depth rays at laser height within the width of the body crossed 107.6–108.7 mm ahead of the nose under the estimated mount. Five hallway frames also failed depth coverage or floor checks. All six [older stationary maps](maps.txt) from experiment 060 retained unknown or occupied cells in the required area. These maps predate the final 063 mapping changes and do not test a newly mapped room.

The [host suite](host.txt) passed 47 tests under Foxy. An initial direct host Python invocation lacked ROS message imports. The 17 Jazzy cases in the isolated guest include overlapping gate tests and telemetry checks. V8 parsed the dashboard and checked current, frozen, offline and expired direction labels. Launch generation and XML structure passed offline. No live graph, wheel movement, target approach or return was tested. Another session held the chassis and scanner at both ownership checks. No change was made to that session, the hardware configuration or the installed course overlay.

## Reproduce from the private checkout

```bash
set -eo pipefail
d=PROJECT_RECOVERY/experiments/EXP_DIRECTION_064
sha256sum --quiet -c "$d/evidence.sha256"
OPENBLAS_NUM_THREADS=1 python3 -B "$d/verify.py" | diff -u "$d/result.txt" -
python3 -B "$d/maps.py" | diff -u "$d/maps.txt" -
bash "$d/verify.sh"
(source /opt/ros/foxy/setup.bash; cd testing/integration; OPENBLAS_NUM_THREADS=1 python3 -B -m unittest -q test_speed_gate test_directional_clearance test_hallway test_session test_course_export test_course_clearance test_robot_profile)
```

Once the robot is exclusively available and idle, the next check is ./limo.sh live-check --target "black box". It is stationary and records direction_counts and forward_checks in the session log. Confirm actual forward and side coverage, dashboard timing and physical calibration before considering any powered mission. No shared configuration needs restoring. Nothing was staged or published.
