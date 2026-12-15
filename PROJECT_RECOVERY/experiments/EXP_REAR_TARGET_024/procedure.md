# Operator test of a measured rear landmark

On limo003367, leave the robot where it is. Bring the black box and a tape measure. Use a flat box face at least 30 cm wide that crosses the horizontal laser plane. Start with the area directly behind the robot clear of the test box. Run from any directory on the original Jetson.

```bash
python3 -B /home/student/limo_nav_mahmoud_session/PROJECT_RECOVERY/experiments/EXP_REAR_TARGET_024/run.py
```

The program prompts for a five-second baseline, then pauses with the scanner released. Place the box 50–70 cm directly behind the scanner with its flat face perpendicular to that line. Measure from the scanner center, enter the actual centimeters, and step clear. Use the same robot pose throughout. The program performs a second five-second observation and prints the result path. The guarded 023 subprocedure checks ownership before both captures and verifies release after each. It exposes only the LiDAR to the isolated process. If interrupted or a check fails, the program stops and preserves the attempt folder. Check scan.stderr and postcheck.json there before repeating.

## How to read the result

The scorer checks a ±10° sector around the robot's rear axis, including both sides of the ±180° boundary. Each valid range is projected onto the rear axis. A scan supports the panel when three or more beams fall within 5 cm of the tape distance. The result is “observed” when at most 20% of baseline scans and at least 80% of panel scans support that distance. These are exploratory criteria for a scene change. The output also counts scans with any valid return at or below 6.5 cm, separately inside and outside the rear sector. An inconclusive result, or persistent close returns alongside the new landmark, still provides diagnostic evidence. The test cannot establish which close returns originate on the chassis or establish braking performance.

The session folder stores the measurement, operator observation, capture references and result with the input hashes. If reporting an interrupted test, send the printed attempt path and the error. A new run creates new folders. Review free-text notes before sharing.

## Rehearsal

Two offline checks cover the guided input sequence, scene comparison, rear-angle wraparound and cancellation between scans. Applied to the previously recorded 51 scans at a hypothetical panel distance of 60 cm, the scorer found zero supported scans, rear near returns in 46 scans and other near returns in all 51. A new physical baseline and panel pair is required for the landmark comparison.

```bash
python3 -B -m unittest discover -s PROJECT_RECOVERY/experiments/EXP_REAR_TARGET_024
```

[Previous scanner observation](../EXP_SCAN_WIDTH_023/procedure.md)

## Operator run on 11 December

Mahmoud ran both scenes on limo003367. Source hashes and per-scene counts reproduced from the two raw scan files. All prechecks and postchecks passed. The program accepted 60 cm after the operator initially entered “almost 100 cm”. The physical tape distance remains uncertain. The operator reported being unsure what intersected the laser plane.

| Measurement | Baseline | Box placed |
|---|---:|---:|
| Scans | 51 | 52 |
| Scans meeting the declared 60 cm panel rule | 0 | 0 |
| Scans with a valid return within 6.5 cm in the rear sector | 47 | 50 |
| Scans with a valid return within 6.5 cm elsewhere | 48 | 49 |

An exploratory replay with a hypothetical 100 cm distance also found zero supported scans in either scene. It uses the same saved scans and cannot resolve the tape distance. The result is inconclusive for box identification. The robot remained stationary. These records count as zero teleoperated training trajectories and zero approach trials.

[Numeric outcome](run-5pv0my45/result.json) · [Entered distance and observation](run-5pv0my45/setup.json) · [Baseline returns](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/89f9dfde08d44c5269a5422e093e33793ca34309/PROJECT_RECOVERY/experiments/EXP_SCAN_WIDTH_023/live-024-baseline-4n11hhxn/scan.json) · [Box-scene returns](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/89f9dfde08d44c5269a5422e093e33793ca34309/PROJECT_RECOVERY/experiments/EXP_SCAN_WIDTH_023/live-024-panel-vj_0fi88/scan.json)
