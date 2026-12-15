# LM-003520 · LiDAR grid comparison · 15 December 2026

The operator supplied the stationary 19:55:48 scan from this unit. Under standing permission for stationary measurements only, compare that saved scan with a bounded observation using variable angular grid size and then the original fixed size. This tests the driver's output sampling at the same requested 10 Hz. Use only the scanner, an isolated guest with no network or access to the chassis port, one private temporary profile per capture, and the existing exclusive scanner lease. Check hardware identity and device release each time. Abort on ownership conflict, incomplete data or loss of the device.

Record each raw scan including invalid bins and startup warnings. Compare the ten seconds after two seconds of warmup, independently checking timing and the original 5° angular gap and 40 cm proximity rules. Check overlapping scene distances for comparability. Do not mask points, combine sweeps for clearance, modify the installed configuration, publish to the live graph or issue chassis commands. Keep logs local and leave GitHub unchanged.

## Measurements and interpretation

Private Mahmoud_Dev checkout at 89f9dfd with local changes on limo003520. The operator ran the original fixed scan. Codex ran the isolated variable scan and the fixed follow-up using the same pinned driver. The new option applies only to scan-check and to its temporary YAML. No settings from the alternate run carry over to the live launcher.

| Start, China time | Slots per scan | Fresh scans | Scans with a forward gap over 5° | Median rear arc without a return beyond 40 cm |
|---|---|---|---|---|
| 19:55:48 | 430 | 101 | 69 | 94.83° |
| 19:58:45 | 406 or 408 | 102 | 59 | 95.53° |
| 19:59:10 | 430 | 102 | 73 | 95.66° |

The original near-return stop triggered on 305 of 305 settled sweeps. Within ±40° of straight behind, only four returns exceeded 40 cm and no sweep had more than one. The closest recorded forward ranges inside ±30° were about 1.4 m. A missing beam supplies no distance. All scans were timely after warmup. The startup checksum warnings alone do not account for the persistent location of close rear returns. The variable grid changed the published slot counts and left both failures in place.

Distances at the sides offer a limited check of scene stability. In 30 common 5° bins from 30° to 110° off forward, the median spread of per-run median distances was 4 mm. The largest spread was 2.391 m. Movement in the scene or sampling at boundaries could affect some bins. This comparison cannot attribute the difference in front failure rates to the driver alone. Kept the standard 430-slot configuration.

The locally generated lab note uses the longitudinal reference section from experiment 055. Ask the lab to inspect the panel at beam height and evaluate an approved unobstructed view or additional rear sensing. Verify a known-distance target in the centre and at the rear corners before reassessing the other blockers. Raw readings, clearance rules and drive authorization remain unchanged. No motors, simulation, commits or pushes.

## Check the records locally

The captured files and reference model stay local. The analysis verifies serial identity, scanner release, clock order, full-circle geometry, nearest returns, the actual stop decision, and the forward and rear arcs using each sweep's own angular step. The previous experiment's source hashes describe the earlier launcher. This manifest records the changes to session.py, course_scan.sh and scan_measure.py. Six launcher and clearance checks passed.

```bash
d=PROJECT_RECOVERY/experiments/EXP_SCAN_GRID_062
sha256sum --quiet -c "$d/evidence.sha256"
python3 -B "$d/compare.py" | diff - "$d/result.json"
(cd testing/integration && python3 -B -m unittest -q test_session test_course_clearance)
```
