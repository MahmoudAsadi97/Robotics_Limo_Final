# LM-003520 · Stationary black box visibility, 15 December 2026

This investigation covers the LiDAR only. The operator reported the shared robot was free. The chassis serial port and LiDAR were unoccupied. Only the discovery container remained active, with no mapped devices. Its state was left unchanged. The two captures below used the checked-in-place scanner command `./limo.sh scan-check` from /home/student/limo-compose.vT20m9hc/project, Mahmoud_Dev 89f9dfd plus local work. No chassis access, motion command, simulation, commit or push. Each bounded capture used the physical Tmini Plus on /dev/ttyUSB0 in an unprivileged container with networking disabled. Device checks passed before and after each run. Both logs contain a startup checksum warning, a full measurement window, scanner release and a recorded exit of 2 for blocked clearance.

## Observations

The initial capture began at 16:29:40 local time. At 16:32:02 the operator had placed a black box in front and reported 75 cm. Both sessions contained 22 startup sweeps and 101 subsequent fresh scans. The user had only the black box available. This differed from the proposed wide panel.

- The original ±10° centre sector and 75 ±5 cm projected distance criterion produced zero front matches in either scene. It would be incorrect to mark that distance test as passed.
- A contiguous surface across zero had median axial range 87.01 cm in the front placement. It occupied 31 angular slots from −9.65° to +15.52°, corresponding to about 39 cm apparent width. With a separate descriptive band of 87.01 ±5 cm, 101 of 101 scans had at least three front matches, median 22 beams. No baseline sweep met this band.
- All 202 scans had close returns within ±10° of directly behind the scanner. None had any usable return beyond 40 cm in that sector. The box had not yet been confirmed behind the scanner during these observations.
- The right sector changed by 1.147 m between runs and the left by about 0.496 m, measured as the median absolute difference in per-angle medians among common slots observed in at least half the scans. In contrast, the rear sector changed by 1 mm across 19 persistent common slots. The initial scene is unsuitable as an unchanged control. This pattern adds evidence for fixed occlusion without identifying the obstructing surface.
- The initial 11.96° median forward gap fell to 5.87° in the front placement. 75 of the 101 front-placement scans exceeded 5°. Every sweep retained a turn veto.

The analysis joins the ±180° seam and takes the nearest valid endpoint when both are reported. This avoids counting the same direction twice. The original sensor readings are preserved. For a known-distance test keep the measured placement separate from a face inferred from these data. Compare side sector consistency before making a claim about a scene change.

## Box behind the chassis

The third capture started at 16:41:17. The operator confirmed the wide face of the box was centered behind the robot and its distance was unmeasured. As in the previous captures a startup checksum error preceded the 22 warmup and 101 fresh settled scans. The scanner stopped and the supervisor verified release. The other Docker service was left alone. No chassis command was sent.

| Metric | Box in front | Box behind |
|---|---:|---:|
| Scans with at least three front rays near the observed 87 cm plane | 101/101 | 0/101 |
| Rear ±10° rays beyond 40 cm across all 101 scans | 0 | 1 |
| Rear ±10° scans with at least three rays beyond 40 cm | 0/101 | 0/101 |
| Median arc across the rear without a return beyond 40 cm | 98.18° | 98.18° |
| Returns at or under 40 cm inside the nominal chassis outline | 3,540/3,542 | 3,619/3,619 |
| Median largest forward gap between usable readings | 5.87° | 7.55° |
| Turn checks blocked by proximity | 101/101 | 101/101 |

The isolated ray measured 47.4 cm at +172.45°. It did not repeat. The box distance was unknown, so the 75 cm and 87 cm bands in the [comparison](front-rear.json) serve only as front references. The rear sector showed no consistent distant surface at any range beyond 40 cm. Missing measurements establish no free space. A rear object cannot be identified from these scans.

The median absolute shift in per-angle medians was 1 mm at 20 persistent rear bearings and 2 mm at 65 persistent right bearings. The left surroundings changed more, by 28.3 mm at 28 bearings. Both captures had the same median rear arc. These observations and the [section through the chassis drawing](../EXP_LIDAR_MOUNT_053/procedure.md) support a fixed obstruction on the robot. The model shows a surface 35 mm behind the scanner centre, spanning heights of 113–124 mm, which includes the nominal 116 mm scan plane. The drawing alone cannot identify the exact surface on LM-003520. It cannot justify suppressing any readings.

The additional overhead photo shows a case behind the robot and a trailing cable. It does not show the internal housing at beam height. From the nominal scanner centre the rear corners are at ±22.62° from straight back, from atan(110 / 264) in mm. Even widening the analysis to ±40° around the rear still produced just that one ray beyond 40 cm across both sets. The [plot on the robot](/home/student/.local/state/limo-nav/mount54-CEMcjGcm/visibility.png) marks the nominal rear corners and the arc from a sweep at the median width. The photo and plot are local.

Forward coverage also changed with the scene. The five slots from −6.29° to −2.94° returned no readings in any of the 101 box-behind sweeps. They had valid readings with the box in front. The missing forward data cannot all be attributed to the fixed rear obstruction.

### Depth and rear coverage

The [previous stationary RGB-D check](../EXP_SCAN_052/procedure.md) showed depth points in 86 of 98 scored frames. The camera faces forward. The deployment files under ~/limo-map-params.JROG26XV configure /depth/obstacles for Nav2 and /depth/low_obstacles for the low stop zone. [The live supervisor](../../../testing/integration/live_runtime.py) checks for fresh depth updates. This capture used only the LiDAR. Camera obstacle protection during motion remains unverified.

Inspect the rear line of sight at beam height. If the mount itself obstructs the scanner, evaluate a lab-supported mount or additional rear sensing. Verify a known-distance object behind and at both rear corners, including the nearest range and overlap with side coverage. Investigate forward gaps separately. Keep step 1 open until the physical coverage problem is corrected.

## Display and verification

The dashboard uses the ends of the full scan to show the rear angular span without returns beyond the 40 cm stop distance in purple. It keeps near points visible, excludes stale and frozen overlays and retains the amber gap ahead. This statistic includes directions with close returns. It is separate from coverage between valid beams. No limits or motion decisions were changed. Checking against the real logs above and the 14 December full scan reproduced the gap and gate results of all 303 settled scans. A Firefox rendering used the middle recorded front sweep at 102 ms acquisition age. The scan had a rear arc of 99.02° and a forward gap of 9.23°.

## Reproduce the analysis

Original logs and figures stay on the Jetson in ~/.local/state/limo-nav. The private output folder is mount54-CEMcjGcm. The [numeric comparison](initial-and-front.json) identifies the inputs by hash. [Source hashes](sources.sha256) identify the local analysis and dashboard after this update. The two captures preceded the rear display change. Their scanner software matches the recorded source set in [EXP_LIDAR_MOUNT_053](../EXP_LIDAR_MOUNT_053/procedure.md).

```bash
cd /home/student/limo-compose.vT20m9hc/project
d=PROJECT_RECOVERY/experiments/EXP_LIDAR_MOUNT_054
root="$HOME/.local/state/limo-nav"
initial="$root/20261215-162940-limo-998cee333e73.log"
front="$root/20261215-163202-limo-15f6a3da21bc.log"
rear="$root/20261215-164117-limo-e03ca48039bd.log"
OPENBLAS_NUM_THREADS=1 python3 -B "$d/visibility.py" --baseline "$initial" --front "$front" | diff - "$d/initial-and-front.json"
OPENBLAS_NUM_THREADS=1 python3 -B "$d/visibility.py" --front "$front" --rear "$rear" | diff - "$d/front-rear.json"
out=$(mktemp -d "$root/mount54-review.XXXXXXXX")
OPENBLAS_NUM_THREADS=1 python3 -B "$d/plot.py" --front "$front" --rear "$rear" "$out/front-rear.png"
sha256sum -c "$d/sources.sha256"
```
