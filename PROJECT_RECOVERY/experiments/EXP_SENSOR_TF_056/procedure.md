# LM-003520 · Camera and LiDAR transforms · 15 December 2026

The operator deferred the [rear visibility failure](../EXP_LIDAR_MOUNT_055/procedure.md) and requested step 2. The real stationary sensor check and the transform portion of the dashboard preflight passed. The chassis was never commanded. Absolute mounting relative to the chassis remains unverified. Keep this result separate from the commissioning record.

## What changed

The previous disconnected mapping graph placed the optical centre at 0.45 m above the floor. The sensor relay had no connection between the base and either sensor. The new [profile](../../../testing/integration/mounts/LM-003520.json) is specific to the camera and LiDAR recorded on LM-003520. The host checks the unit and camera identity. The dedicated check verifies both serial numbers from the driver logs.

| Parent → child | Source |
|---|---|
| base_link → base_footprint | Robot description, inverse height −0.150 m because this overlay uses odom → base_link |
| base_link → laser_link | Robot description, x +0.103 m, z −0.034 m, nominal zero rotation |
| base_footprint → camera_link | Estimated from the floor, right wall and front case, then corrected for the camera's internal lens spacing |
| camera_link → camera_depth_frame → camera_color_frame → camera_color_optical_frame | Orbbec driver, including approximately 30 mm of sideways lens separation |

The stationary [relay](../../../testing/integration/sensor_tf.py) waits for the driver's internal chain and checks its values before broadcasting the three mount edges. It checks the static publishers, rejects conflicting values or dynamic parents and resolves both sensor frames to the floor and base at acquisition time. The separate disconnected mapping graph uses the stored chain because the camera driver is outside that graph. That graph was edited and syntax checked only. The profile is enabled for tf-check and live-check. It does not enable driving or supply a certified physical mount for live.

## Measurements

The [fit](fit_mount.py) used 24 paired physical depth and laser samples from two captures, one of the hallway and one with the case in front. The downward image region provided a robust estimate of the floor normal and height. The right wall supplied yaw and lateral alignment. The central case face supplied forward alignment. These features and selection windows are specific to the calibration scene. The runtime transform does not rely on that environment or any room map. The registered depth uses the same pinhole projection as the deployed obstacle detector.

The fitted color optical centre in floor coordinates was approximately (113, −25, 176) mm. In a separate capture with the case left in the same position, the [comparison](validation.json) used 12 new pairs. The median absolute difference between case face positions was 1.84 mm. The median lateral difference on the wall at one metre was 1.31 mm. The repeat floor fit differed by 0.69 mm and 0.076°. These are local repeatability results. A different case distance, off-axis positions and an independent physical measurement from the chassis are still needed to evaluate general accuracy.

[Dedicated check](/home/student/.local/state/limo-nav/20261215-171851-limo-c6d9bb00b7a3.log) passed with 43 sets of camera observations and 47 laser scans. All ten reports from the [stationary dashboard preflight](/home/student/.local/state/limo-nav/20261215-172016-limo-3209502fb2d5.log) had both expected static publishers and no missing sensor transforms. The last report counted 274 camera sets and 264 scans. The full preflight exited 2 due to other blockers listed in [verification.json](verification.json). Raw case detections had range near 0.82 m but the mission appearance filter yielded no target points in this placement. The camera reported a property warning and the scanner logged startup checksum errors. Both devices were released and the separate discovery container was left running.

Earlier attempts exposed a relay timeout on shutdown, unavailable publisher metadata on Jazzy, a shutdown race and a Compose option overwriting the mount profile. The final runs above include the corrections. All data and edits remain local.

## Reproduce the stationary check

```bash
cd /home/student/limo-compose.vT20m9hc/project
./limo.sh tf-check
```

The check uses real sensors on loopback domain 94. It needs a visible floor and leaves the chassis alone. It logs the estimated height and tilt and checks repeatability within 20 mm and 2°. Those tolerances are diagnostic choices. The report never authorizes motion.

## Verify the saved evidence without opening devices

```bash
cd /home/student/limo-compose.vT20m9hc/project
export OPENBLAS_NUM_THREADS=1
d=PROJECT_RECOVERY/experiments/EXP_SENSOR_TF_056
sha256sum -c "$d/sources.sha256"
python3 -B "$d/fit_mount.py" | diff - testing/integration/mounts/LM-003520.json
python3 -B "$d/validate.py" | diff - "$d/validation.json"
python3 -B "$d/verify_session.py" | diff - "$d/verification.json"
```
