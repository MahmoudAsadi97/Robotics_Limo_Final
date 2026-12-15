# LM-003520 · LiDAR mounting investigation · 15 December 2026

**Investigation complete. Physical rear coverage failed.** The most likely cause is a fixed obstruction on the chassis. The exact reflecting surface is unconfirmed. Keep the physical test at step 1.

[Side section and real measurements](/home/student/.local/state/limo-nav/mount55-bqFhxKCh/mount.png) · [Results and raw log hashes](result.json) · [Final physical log](/home/student/.local/state/limo-nav/20261215-170008-limo-9a304457a401.log) · [Earlier controlled placements](../EXP_LIDAR_MOUNT_054/procedure.md)

## Physical evidence

At 17:00:08 Asia/Shanghai a new stationary capture started on the same T-mini Plus as the four previous captures. The private container had networking disabled and only the LiDAR serial device mapped. A checksum warning occurred at startup. After 22 warmup scans, all 101 measured sweeps were fresh. The median rear sector with no return beyond 40 cm was 98.18°. One ray reached 46.4 cm there within ±40° of straight back. No other ray in that sector passed 40 cm. The largest forward gap exceeded 5° in all 101 scans, median 6.71°. The scanner stopped, the device ownership check passed and the session exited with status 2 because clearance failed. The discovery service remained untouched.

The [manufacturer's data sheet](https://www.ydlidar.com/static/upload/file/20260615/1781510293384466.pdf#page=3) describes a 360° scanner. All five real logs contain full-circle data. The 5° rule checks the largest gap between usable readings. The independent rear visibility statistic includes close reflections and missing readings. It measures the arc crossing straight back without a return beyond the 40 cm stop distance. A wider driver angle cannot restore this view.

Across 505 settled scans on 14–15 December, 15,208 of 15,215 valid readings within ±40° of straight back projected inside the nominal 322 × 220 mm chassis rectangle. Even with the boundary drawn 20 mm farther inward on each side, all 505 scans still had at least one such point. This sensitivity check does not establish a mounting tolerance. No sweep recorded two external points in that sector. The control measurement in front was 87 cm against a reported 75 cm, and rear placement was unmeasured. This is evidence for an obstruction, not a sensor calibration.

For each direction seen in at least half the sweeps in each capture, we calculated the spread of its five median ranges. The median spread was 4 mm over 19 recurring rear bearings and 2,194 mm over 75 front and side bearings within ±110°. Sectioning the installed drawing along the chassis centreline places a panel 35.1 mm behind the scanner centre at the nominal 116 mm scan height. This supports the fixed obstruction explanation. No points were discarded from obstacle checks.

## Software and follow-up

[Scan clearance](../../../testing/integration/course_clearance.py) now reports near readings and distant returns separately for the centre ±10° and each flank from 10° to 40° off the rear axis. The two endpoints share a bearing and their nearest valid value is counted once for diagnostics. [Scan-check](../../../testing/integration/scan_measure.py) adds the summary to its single session log. No clearance thresholds, steering, TF or commissioning settings changed. The [verification script](verify.py) independently checked all 505 sets of gap endpoints and stop decisions. The new hardware summary matched the recorded arrays.

The lab can use the side section to inspect the sightline at beam height and evaluate an approved mount or supplementary rear sensing. Verify a known-distance object at centre and both corners after any physical correction. Recheck forward gaps as a separate fault. No physical drive, simulation, commit or push took place.

## Reproduce from recorded data

```bash
cd /home/student/limo-compose.vT20m9hc/project
set -eo pipefail
export OPENBLAS_NUM_THREADS=1
d=PROJECT_RECOVERY/experiments/EXP_LIDAR_MOUNT_055
sha256sum -c "$d/sources.sha256"
python3 -B "$d/verify.py" | diff - "$d/result.json"
out=$(mktemp -d "$HOME/.local/state/limo-nav/mount-review.XXXXXXXX")
python3 -B "$d/section.py" /home/student/limo-compose.vT20m9hc/mount53.h3av8nOM "$out/mount.png"
```
