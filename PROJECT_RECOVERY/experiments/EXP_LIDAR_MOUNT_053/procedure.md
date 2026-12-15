# Step 1 · Rear LiDAR visibility on LM-003520 · 14 December 2026

The operator requested investigation of the scanner mount before starting any other task. This entry covers only step 1. Codex worked locally for Mahmoud, Person B, on Mahmoud_Dev at 89f9dfd plus the preserved local changes. No commit, push or live drive command was issued. The user had reported open floor behind the robot and supplied side views. These views cannot show the exact beam height inside the housing.

## What was measured

[The 22:17 capture](../EXP_SCAN_052/procedure.md) under the standing stationary authorization supplied 101 settled scans at 430 slots per sweep. Its Tmini Plus reported model code 151 and firmware 1.2. The diagnostic profile requested −180° to +180° with no ignore list. The [manufacturer's data sheet](https://www.ydlidar.com/static/upload/file/20260615/1781510293384466.pdf#page=4) specifies a 360° angular span and a 50 mm minimum ranging distance. The driver accepts ranges down to 30 mm. Keep closer measurements as warnings and avoid using their exact values for calibration.

The other session's installed /opt/limo_ws/install/share/limo_lab/config/ydlidar.yaml requests −110° to +110°. That 220° output is a separate configuration. The project's 5° setting limits a gap between usable readings in the checked sector. It does not configure the scanner field of view. For the 101 recorded scans, median widest gap ahead was 10.91°. Median widest gap across the entire circle, joining the two rear endpoints, was 16.78°.

## Comparison with the chassis drawing

The separate driver session used limo-lab:jazzy image 100150cfba07e868b3b5b79ea7e8031c0b4119d4ad53100c6027119a7c8f6903. Read-only inspection of its static robot description found the four-wheel model, visual mesh and scanner configuration. No process ran inside the shared container for this analysis. [mount_report.py](mount_report.py) takes a horizontal section of the installed drawing at nominal 116 mm above the floor. The model puts the scanner 103 mm ahead of the centre. The 322 × 220 mm outline comes from the lab footprint configuration. These dimensions are references and do not certify an individual robot's installation.

- All 3,686 ranges within 400 mm project inside that outline. Of these, 76 fell below the manufacturer's 50 mm minimum.
- One fixed-looking cluster between −170° and −160° occurred in all 101 scans with a median distance of 56 mm. Another at −179.5° to −175° had a median distance of 110 mm. Side clusters at roughly ±141° were close to symmetric.
- CAD surface geometry93 spans about 117° across the rear and lies 35.1 mm behind the nominal scanner centre. That sector contained all 3,686 near returns and 1,745 readings beyond 400 mm. The disagreement rules out using that drawing alone to decide which points to discard.
- In the central rear ±10°, every sweep reported a close reading. Only two sweeps returned anything beyond 400 mm there. None had three such returns. The median largest arc without a reading beyond 400 mm was 102.38°. This is a separate visibility statistic and includes angles with close reflections. It is not the 5° gap test.
- A separate scalar calculation reproduced the counts and median, and the plot was visually inspected. These are measurements from a single stationary placement. Stable nearby structure on the chassis is a likely explanation. Exact surfaces and visibility behind them are unresolved. No beam masking, free-space filling, clearance changes or deployment edits were made.

[Numeric results](result.json) · [Earlier panel trial on another unit](../EXP_REAR_TARGET_024/procedure.md)

## Why the physical comparison is pending

At 22:35:41 Asia/Shanghai a separate Docker session started. Its limo_driver had limo_base on /dev/ttyTHS0 and the LiDAR driver on /dev/ttyUSB0. The operator was advised to stay clear and hold off on the panel. The new [comparison tool](panel_check.py) refused its ownership check before any new capture. No tests were launched against that session, and no existing services were stopped. The saved-log scorer reported a front surface at 2.15 m in 101 of 101 sweeps and no 0.75 m reference in either central sector. This validates the recorded-data calculation only. No known-distance panel was placed by Codex.

Keep step 1 open. After the other session has ended and the operator has exclusive access to a stationary, drive-disabled unit, the following commands check ownership and begin a guided LiDAR-only comparison.

```bash
cd /home/student/limo-compose.vT20m9hc/project
d=PROJECT_RECOVERY/experiments/EXP_LIDAR_MOUNT_053
python3 -B "$d/panel_check.py" --idle-only && python3 -B "$d/panel_check.py"
```

The operator leaves the robot fixed, supplies a light upright flat panel at least 60 cm wide crossing scanner height, and measures 65–85 cm from the scanner centre. The procedure records a baseline, a front positive control, then a rear placement at that same distance. The scanner is released between captures. Each stage requires a fresh READY input and uses the existing bounded scanner-only command. Busy resources, missing release evidence, changed unit, stale results or cancellation end the procedure. Logs and a comparison index stay under ~/.local/state/limo-nav.

For each central ±10° sector a supporting scan needs three distinct beams within 5 cm of the reference plane after axial projection. Baseline support must be at most 20% and front support at least 80%. Rear support at most 20% with recurring close returns supports the obstruction hypothesis. A positive rear result verifies only that landmark. The comparison never authorizes driving. Once the actual obstruction is identified, verify unobstructed coverage from a suitable physical installation before attempting any subsequent step. The operator requested strict sequencing.

## Local reproduction

The private copy of the nominal drawing and rendered report are in /home/student/limo-compose.vT20m9hc/mount53.h3av8nOM. Model files came from the installed limo_description share directory, urdf/limo_four_diff.xacro and meshes/limo_base.dae. The script checks their SHA256 values. Raw recordings, photos and CAD stay local.

```bash
cd /home/student/limo-compose.vT20m9hc/project
d=PROJECT_RECOVERY/experiments/EXP_LIDAR_MOUNT_053
m=/home/student/limo-compose.vT20m9hc/mount53.h3av8nOM
log="$HOME/.local/state/limo-nav/20261214-221746-limo-0b805cf63056.log"
out=$(mktemp -d "$m/review.XXXXXXXX")
OPENBLAS_NUM_THREADS=1 python3 -B "$d/mount_report.py" "$log" "$m" "$out/mount.png" > "$out/result.json"
diff "$d/result.json" "$out/result.json"
```

The original mount.png SHA256 is ddbf6bba8103bb712df0708ad979431dcebb5b84822fdc90bf5be70521a4179d. The [source inventory](sources.sha256) identifies the analysis code, results and unchanged scanner configuration. No simulation was used.
