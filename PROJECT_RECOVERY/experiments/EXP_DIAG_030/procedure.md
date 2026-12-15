# Localizing the course LiDAR turn stop

**11 December 2026 · limo003367 · stationary hardware.** Mahmoud Asadi Heris ran the sensor session and supplied the camera view and mission-readiness output. Codex implemented and ran the read-only sector analysis for Mahmoud's edge deployment and evaluation work. The sample used the sensor session already running under Mahmoud's standing authorization for stationary observations. The analysis issued zero chassis commands and started zero physical drivers.

## Measurement

A Jazzy subscriber on local domain 93 listened to `/scan` for five seconds including discovery. It accepted only `laser_link` messages and finite distances between the reported `range_min` and `range_max` inclusively. There were 42 scans spanning 4.08 seconds between their acquisition stamps. For each beam the angle is the scan's starting angle plus its index times the angular increment. Eight half-open 45° sectors are centered at multiples of 45° around the sensor, with 0° ahead, +90° left, −90° right and ±180° behind. The earlier pooled left-wall fit supports this scanner convention. The experiment did not measure the rigid transform from scanner to chassis. [Earlier landmark evidence](../EXP_SCAN_009/live-20261211T113520Z-2yzahwos/outcome.md)

For each sector, the observer counted scans with a return at or below 0.065 m, the median number of such beams per scan and the extrema of each scan's minimum valid distance. It also counted scans with a short return in each 10° bin. A scan can contribute to multiple bins. The 0.065 m threshold reproduces the short-return diagnostic used in the rear-landmark experiment. The mission evaluates full-turn clearance at 0.40 m and checks angular coverage. [Measured sector summary](scan-sectors.json) · [Mission turn rule](../../../testing/replay/replay_gate.py) · [Rear landmark comparison](../EXP_REAR_TARGET_024/procedure.md)

| Scanner sector | Scans with a return ≤6.5 cm | Per-scan minimum range |
| --- | ---: | ---: |
| Front, centered at 0° | 0/42 | 3.224–3.320 m |
| Rear, centered at ±180° | 41/42 | 0.030–0.080 m |
| Right, centered at −90° | 0/42 | 0.229–0.257 m |

The rear sector had a median of four short beams per scan. All six remaining sectors outside the front and rear had zero returns at or below 6.5 cm. The rear and right minima each crossed the course's 0.40 m turn-stop distance on all 42 scans. The measurements locate returns in scanner coordinates. Surface identity, free space throughout the turn, the range to the visible dark object and physical stopping performance remain unresolved. Keep the veto active while checking the scanner plane on the unit.

## Repeat from a robot terminal

While the course sensors are running, collect a fresh five-second summary.

```bash
cd /home/student/limo_nav_mahmoud_session
bash testing/integration/final_test.sh clearance
```

The command starts a temporary subscriber in the pinned course image. It prints per-sector counts, signed center bearings, distance ranges, short-return persistence, and `latest_turn_veto` evaluated from the most recently received scan and its current age. Empty sectors have null minima. Exit status 2 indicates a LiDAR veto or missing, stale or misframed data. Exit status 0 describes only the current scan's turn criterion. The separate mission check also requires the guarded command route, collision monitor, stop status, localization, current perception and Nav2.

The original 42-scan observation used the same bearing and range calculations in a bounded subscriber and retained only the linked aggregate. The subsequent CLI check ran after the original session ended and returned zero scans and status 2. A replay through the command's aggregation code on the 52 saved physical panel scans from experiment 024 returned `lidar_stop`. Its broader ±22.5° rear sector had short returns in 51/52 scans. The synthetic regression exercises the rear bearing wrap, a short return, a distinct right-side turn obstruction, missing returns, a coverage gap, stale input and an incorrect frame. [Saved panel scans](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/89f9dfde08d44c5269a5422e093e33793ca34309/PROJECT_RECOVERY/experiments/EXP_SCAN_WIDTH_023/live-024-panel-vj_0fi88/scan.json) · [Regression test](../../../testing/integration/test_course_clearance.py)

```bash
python3 -B -m unittest discover -s testing/integration -p test_course_clearance.py
```

## Evidence for a later SSH session

The [operator terminal excerpt](operator-run.json) records the sensor health windows provided by Mahmoud and the separate readiness result. The excerpt ends during the observation. The [paired-image comparison](detector.md) explains the zero accepted boxes. From the repository root, run `python3 -B PROJECT_RECOVERY/experiments/EXP_DIAG_030/verify.py` to recompute the stated counts and ranges from the published records with Python alone.
