# LM-003520 · Native LiDAR coverage and live camera timing · 14 December 2026

Mahmoud resumed work after an interruption. Codex carried out two stationary hardware observations for Person B under the [standing authorization](../../TEST_APPROVALS.md). No motion approval carried over. Work stayed local on Mahmoud_Dev in /home/student/limo-compose.vT20m9hc/project, revision 89f9dfd plus [these working sources](sources.sha256). Commits and pushes remain paused by the operator. Other work in the shared checkout and its separate container build were left alone. All times below use Asia/Shanghai.

Both procedures checked host, checkout, device and controller ownership and used a private session lock. Neither started a chassis driver, sent a chassis command, published search goals, simulated inputs or retried motion. Both finished with exit 2 and released the devices. The [preceding attempt](../EXP_LIVE_051/procedure.md) and its results remain separate.

## Real scanner only, 22:17:46 to 22:18:07

From the private checkout, `./limo.sh scan-check` runs [scan_measure.py](../../../testing/integration/scan_measure.py). The time-limited, unprivileged container had networking disabled and only /dev/ttyUSB0 mapped to /dev/ydlidar. USB port 1-2.4 and the scanner identity were checked before and after the observation. The [scanner launcher](../../../testing/integration/course_scan.sh) obtains only configuration from EXP_SCAN_WIDTH_023. All observations came directly from the Tmini Plus on this robot. The log holds each native range, missing reading class, angular metadata, timestamp, age and gap endpoints. The console hides the raw beam arrays.

The first two seconds produced 21 startup scans. The subsequent 101 scans spanned about ten seconds. All were fresh. Maximum age was 103.73 ms and the median interval was 99.47 ms. With forward defined as scanner angle zero, 2,787 of 7,272 native slots in ±30° were zero and 4,485 valid. The largest forward gap per settled scan ranged from 6.71° to 15.10°, median 10.91°. All exceeded the configured 5°. The median widest gap over the entire circle was 16.78°. Most of the widest forward gaps were on the negative-angle side. A missing range gives no evidence that the path is clear.

Every settled scan also included a rear return within 0.40 m. Rear minima ranged from 0.030 to 0.060 m with a median of eight rear beams at or below 0.065 m. The two operator photos show apparently open floor behind the unit. They do not establish which surface the scanner detected. No range was masked or reclassified. The [dashboard](../../../testing/integration/hallway.html) now marks the widest gap ahead in amber on fresh scans and reports it alongside the near return. The raw decision and thresholds were unchanged. All 101 saved gap endpoints and rear stop decisions matched an independent pass through the display calculation.

## Real RGB-D, LiDAR and wheel feedback, 22:24:55 to 22:25:49

The command was `./limo.sh live-check --target "black box" --port 18789`. This read-only entry point cannot hand off to the drive supervisor. It took five seconds of read-only UART feedback before the camera, LiDAR, loopback Jazzy relay and NanoOWL containers started. The relay had mission publication disabled on domain 93. Container inspection showed no chassis mapping. There were 250 motion packets, constant wheel counters, zero reported velocity, no chassis errors and a maximum packet gap of 20.9 ms. Release checks passed.

The live camera export now permits a new pair every 80 ms. The detector polls for the latest pair every 3 ms while idle and uses the older RGB-D acquisition time to measure age. Cold inference is logged separately. The first timely result started a full ten-second observation with no reset. Median RGB acquisition spacing in the detector log was 100 ms versus 132 ms in EXP_LIVE_051. The prior age metric used color alone. The comparison cannot isolate the effect of any single change.

| Measurement | Result |
| --- | --- |
| First timely inference | 34.073 s from session startup, 239 ms age, three stale warmup frames |
| New frames in the ten-second window | 98 at or above the 0.30 score minimum, 86 with target depth points |
| Highest case score and median displayed surface range across 102 logged frames | 0.5751 and 2.15 m |
| Camera freshness during the window | Two late publications, 65 of 469 polls over 250 ms, peak 466 ms |
| LiDAR during the same window | 101 of 101 turn vetoes and 101 forward gaps above 5° |
| Entire viewer capture including startup | 293 scans, all with forward gaps, rear minima 0.030–0.057 m |

The live HTTP response confirmed the new gap information, including a 9.23° gap from −25.59° to −16.36° and a 0.036 m rear return. The detector's top label was a black rectangular carrying case. Frame scores are model outputs from correlated views. They do not establish general accuracy, map localization, approach or return. Camera property 2035 and LiDAR checksum errors appeared at startup. One later detector request took 303 ms. There was no continuously clear interval. The relay saw no local /safety/estop publisher or base_link transforms for laser_link, camera_color_optical_frame and base_footprint. The separate physical button does not supply these ROS measurements.

## Post-check changes and limits

The physical supervisor now queries the watchdog timeout, diagnoses missing publishers and subscribers per topic, ages guard zeros by their source time and waits at most 200 ms for its own probe to disappear. Unexpected subscribers, expired data and nonzero pre-start commands still abort. A failed or late camera publication during the supervised phase latches a failure. The registered depth processor is configured for up to 10 Hz. The process timeout allows teardown while the mission deadline remains 180 seconds. None of this post-approval path has been exercised on the chassis.

The pinned Jazzy image loaded the Python imports and generated the launch description in an unprivileged container with no hardware, networking or ROS initialization. The required package paths, guard and base executables and generated depth rate were checked. No launch actions were executed. Shell, Python and browser script syntax checks passed. There was no simulation.

Keep motion disabled. The lab needs to establish the cause of the recurring short rear readings and forward gaps, measure the sensor mounting transforms and loss-of-command stopping, and supply the independent live stop signal. Resolve camera latency on actual hardware and review the exact unit profile. LM-003520 currently supports the stationary hallway launcher only. Follow [the physical protocol](../../SAFETY_PROTOCOL.md) before any drive-capable startup. No moving mission is verified.

## Local restoration and evidence

Use the private checkout above. Run `sha256sum -c PROJECT_RECOVERY/experiments/EXP_SCAN_052/sources.sha256` to check the source snapshot. Run `./limo.sh logs` for the latest local session. The files listed here stay on the robot. To regenerate the chart, run `python3 -B PROJECT_RECOVERY/experiments/EXP_SCAN_052/plot.py` with a copy of the scanner log in a private folder. The script creates a PNG next to the log and will not overwrite an existing one.

| Private evidence | SHA256 |
| --- | --- |
| ~/.local/state/limo-nav/20261214-221746-limo-0b805cf63056.log | c450f1563eff0f381ea58f08df2be3c0c0a9d055bcb2cc97230c9cb374660b74 |
| ~/.local/state/limo-nav/20261214-221746-limo-0b805cf63056.png | 157b657cc34837f7ac5ab14af0f5695c2c984692d9836e5133a2d135ee765290 |
| ~/.local/state/limo-nav/20261214-222455-limo-7e4e63220898.log | 588f65ef499aad067b71739814f07b38798110b95c349c7f0a2074e66c76fd42 |
| ~/limo-real-cc9ekd3v/detections.jsonl | 956dfd6082ff9c4bc6137449c5abcc53fddde4f29b90aedbd55d65f23e520f16 |
| ~/limo-real-cc9ekd3v/feedback.jsonl | 3ff6e479f6deb679b9f92fc212a42eb022015a96bbe0681804c8b1f3a94f16ac |

The detector engine was b88716868d4f844a212f624918411236cbceb55ad6af5ff882ff468c0bce9bc6 on cached revision cbc355fb364588351c5d51c7f74465e8e7ec6f72. The scanner image was 02e330184201eb334bfb20b6838e957ff10736dbf30a24d4d21c9b5dc4e19ceb. The other pinned sensor and inference image identities are in [compose_service.sh](../../../testing/integration/compose_service.sh).
