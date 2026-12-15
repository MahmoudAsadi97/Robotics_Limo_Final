# Failure registry

**15 December 2026 · [EXP_DIRECTION_064](experiments/EXP_DIRECTION_064/procedure.md).** Forward gaps still lack continuous near-field depth. Valid depth rays at laser height started about 11 cm past the nose. All saved sensor pairs showed side gaps. The robot was busy during this session.

**15 December 2026 · [EXP_BODY_MAP_063](experiments/EXP_BODY_MAP_063/procedure.md).** One mapping sample failed verification. Fixed a 160 mm precision boundary and verified saved scans. A second attempt ended on chassis control mode 1. Both aborts had activation shutdown timeouts.

**15 December 2026 · [EXP_SCAN_GRID_062](experiments/EXP_SCAN_GRID_062/procedure.md).** Four rear returns beyond 40 cm in 305 sweeps within ±40° of straight behind. The alternate angular grid still failed every turn.

**15 December 2026 · [EXP_PREFLIGHT_061](experiments/EXP_PREFLIGHT_061/procedure.md).** Both 12 Hz timing trials exceeded 450 ms peak age. Returning to 10 Hz left a 272 ms peak. Raw LiDAR vetoed every turn. Property 2035 recurred at camera startup. Absolute mounts and loss-stop measurements are outstanding.

**15 December 2026 · [EXP_SEARCH_MAP_060](experiments/EXP_SEARCH_MAP_060/procedure.md).** Raw startup self hits can coexist with a free Nav2 center. Interior classification resolves the center on occupied samples. Missing exterior coverage remains. Controlled executor shutdown fixed separate depth and telemetry wait-set errors in the last two runs.

**15 December 2026 · [EXP_FOOTPRINT_059](experiments/EXP_FOOTPRINT_059/procedure.md).** Clipped map corners prevented Nav2 footprint clearing. Adding an unknown border resolved the stationary case. A separate raw occupied start persists. Shutdown via SIGTERM eliminated the observed teardown traceback on repeat.

**15 December 2026 · [EXP_WHEEL_STAND_058](experiments/EXP_WHEEL_STAND_058/procedure.md).** Stand startup timing and obstacle cloud age blocked testing. The full-scan costmap marked the starting cell occupied even when front-only SLAM left it unknown.

**14 December 2026 · [EXP_LIDAR_MOUNT_053](experiments/EXP_LIDAR_MOUNT_053/procedure.md).** The separate driver owns the serial port and LiDAR. Its configuration requests 220°. The earlier full 360° diagnostic also lacks reliable external returns behind the robot. Do not mask the sector.

**14 December 2026 · [EXP_SCAN_052](experiments/EXP_SCAN_052/procedure.md).** Forward gaps persisted after startup. All 101 settled scans also saw very close rear returns. In the live check, camera age reached 466 ms, stop telemetry was absent and measured sensor transforms were missing. The driver stayed off.

**14 December 2026 · [EXP_LIVE_051](experiments/EXP_LIVE_051/procedure.md).** Unresolved forward gaps coexisted with rear returns. No local stop source or sensor-to-base transforms were available. Physical stopping remains unmeasured.

**14 December 2026 · [EXP_MAPPING_050](experiments/EXP_MAPPING_050/procedure.md).** The rear minimum remained 30–59 mm after target relocation. 116 of 404 detector results exceeded 250 ms. Mapping now rejects a 300-second duration before replacing the latest log.

**14 December 2026 · [EXP_NAV_049](experiments/EXP_NAV_049/procedure.md).** Identified extra behavior publishers, TF backlog, sweep yaw accumulation and serial packet loss. Real turn clearance, timing, mount calibration and chassis stopping are unresolved.

**14 December 2026 · [EXP_COMPOSE_048](experiments/EXP_COMPOSE_048/procedure.md).** Fixed GPU hostname and duplicate camera removal. Camera property 2035 and LiDAR checksum errors recurred during streaming.

**14 December 2026 · [EXP_SAFETY_047](experiments/EXP_SAFETY_047/procedure.md).** Discovery, a missed brief watchdog stimulus and a monitor shutdown crash required fixture changes.

**14 December 2026 · [EXP_UART_046](experiments/EXP_UART_046/procedure.md).** The physical feedback gap is resolved at rest. Command-loss behavior remains unmeasured.

**14 December 2026 · [EXP_FEEDBACK_045](experiments/EXP_FEEDBACK_045/procedure.md).** Generic launch remaps wheel odometry and the standalone driver omits the transform by default. The shared definition addresses both.

**14 December 2026 · [EXP_DISTANCE_044](experiments/EXP_DISTANCE_044/procedure.md).** Live readiness still returned 2 with 13 unmet conditions.

**14 December 2026 · [EXP_PLACEMENT_043](experiments/EXP_PLACEMENT_043/procedure.md).** Ctrl+Z suspended cleanup after Ctrl+C. Export timed out. Continuing the interrupted viewer released sensors.

**14 December 2026 · [EXP_CHASSIS_042](experiments/EXP_CHASSIS_042/procedure.md).** An unknown ROS endpoint name during discovery caused intermittent fixture failures. Wait for exact identities before testing.

**14 December 2026 · [EXP_PROFILE_041](experiments/EXP_PROFILE_041/procedure.md).** The generic launch defaults to absent ttyUSB1 while the lab selects ttyTHS0. Scanner checksum and camera property warnings persist. No chassis port was opened.

**14 December 2026 · [EXP_STOP_040](experiments/EXP_STOP_040/procedure.md).** A dashboard receipt cannot verify physical braking. Loss of SSH can prevent delivery.

**14 December 2026 · [EXP_READY_039](experiments/EXP_READY_039/procedure.md).** Exit 2 on limo003520 includes both new online mapping checks and all eleven previous unmet conditions.

**14 December 2026 · [EXP_MAPPING_038](experiments/EXP_MAPPING_038/procedure.md).** The old rehearsal gave away the hallway, the mission and planner used different grids and the planner allowed unknown space. The launcher now rejects the old parameters. Grid timestamps alone cannot identify relocation with a mapper still running.

**14 December 2026 · [EXP_SEARCH_037](experiments/EXP_SEARCH_037/procedure.md).** 036 closed the monitor at ten seconds and export.py subsequently timed out writing sensor data. The viewer now remains online and drains pending packets during shutdown. The repeat ROS fixture also exposed prior-trial odometry in the stationary check. Corrected and retested.

**14 December 2026 · [EXP_TIMER_036](experiments/EXP_TIMER_036/procedure.md).** The old launch-based minimum of 60 seconds prevented a ten-second post-load test. The new short mode reserves separate startup time. Physical timing remains unverified.

**14 December 2026 · [EXP_READY_035](experiments/EXP_READY_035/procedure.md).** Readiness exited 2 on the idle graph. No usable stop status, exclusive command route, navigation, localization or paired observations. Unknown controller stop behavior remains unresolved.

**14 December 2026 · [EXP_SEARCH_034](experiments/EXP_SEARCH_034/procedure.md).** The first blank GPU request took 664 ms against a 250 ms freshness limit. The next took 111 ms. Retain the freshness gate and measure sustained acquisition-to-result times before commissioning. Physical readiness remains open.

| ID · phase | Observed, expected and reproduction | Diagnosis, action and state |
|---|---|---|
| F01 · 0/1 | Shell initially lacked working ROS 2 CLI; limited graph discovery after sourcing host Foxy on loopback domains 0,16,42 found zero peer nodes. Device descriptors existed. | Host setup and container profiles differ. Guard and live topic evidence absent. Do not infer sensor failure solely from DDS visibility. See [audit](ENVIRONMENT_AUDIT.md). BLOCKED for physical validation. |
| F02 · 1 | Approved stationary EXP_SENSOR_001 prechecks again found no verified sensor-only deployment, guard or base watchdog. | Canceled once, before sampling. The default launcher can start the base and force-remove a container. Separate static inspection identified camera/LiDAR launch files and coupled odometry/IMU/base. Reconcile with operator and Tofa before a new proposal. [Evidence](TEST_APPROVALS.md). |
| F03 · 7 | Public author weight folder required sign-in; user confirmed they also lack the checkpoint. The prior cloud runner recorded HTTP 401. | Stanford publishes an independently fine-tuned checkpoint with a verified digest. Tested separately. Author baseline remains BLOCKED; obtain an authorized artifact via the team/course or explicitly approved baseline change. No credential workaround. [Provenance](model_manifests/lelan.md). |
| F04 · 5/6 | Saved cup detector missed six of seven present labels. Actual VLA requested a forward turn on a cup-absent photo. | Historical labels/visibility and difficult scale/viewpoint may contribute; cause of model output unproven. Replay verifies the failure. Require independent target validation and evaluate abstention/distractors before moving. [Rows](experiments/EXP_CUP_REPLAY_001/results.json). OPEN. |
| F05 · 9 | TensorRT parser initially refused opset 17 LayerNormalization. | Export using opset 16 decomposed the unsupported representation. New engine loaded and actual predictions/timings were compared. [Both builds](experiments/EXP_EDGE_20261211_ONNX/). RESOLVED for tested fixed-shape graph only. |
| F06 · 0/8 | Host Python venv creation failed because ensurepip is absent; pip could not find ONNX Runtime 1.17.1 for Python 3.8/aarch64. | Used private --target and compatible wheels 1.16.3/NumPy 1.24.4. Replayed all eight images and executed real synthetic CDR decoding. Factory environment unchanged. [Setup](SETUP_GUIDE.md). |
| F07 · 8 | Team recorder's logged /cmd_vel can be post-filter; its index names bag directories and lacks grouping. Original input/reference trees contained no qualifying trajectory corpus. | Explicit topic roles, exact text, group IDs and single MCAPs in collection handoff; reject unknown expert labels. A minimum complete 24-step window discards terminal tails. Collect sufficient stop coverage or validate a masked-tail loss. [Dataset](dataset_manifests/README.md). OPEN for real collection. |
| F08 · 8 | Review identified whitespace-induced group leakage and potential evaluation of a local checkpoint on a re-split dataset. | Canonical group IDs plus exact training record, manifest and checkpoint matching; regression tests exercise both. Detector replay also verifies the eight archived input digests before scoring. RESOLVED for these paths. |
| Historical · see inventory | Archived container/driver, missing torch, interrupted export, detector, LightNav and optional speech issues came from other configurations. | Preserve source evidence and observed scope. Historical Jetson measurements do not certify the current deployment. [Known limits and artifacts](REFERENCE_INVENTORY.md). |

## Follow-up findings

* F09, Phase 9. A CPU-traced text encoder returned identical embeddings on CPU but failed on the first CUDA attention operation with different tensor devices. A separately stored eager text-only state and the upstream CLIP text operations resolved device placement. A subsequent wrapper filename mistake exited before loading weights. Both console records are retained. The final profiler callbacks serialize allocation accounting; the verified locked runs returned all TensorRT allocations. [Experiment](experiments/EXP_HYBRID_MEMORY_002/procedure.md)
* F10, Phase 8. Full 24-step targets systematically omitted first-step stop labels near trajectory ends in the synthetic short-course fixture. Masked observed prefixes restored all 12 explicit first-step stop labels. Real stopping accuracy and label quality remain open. [Dataset analysis](dataset_manifests/masked_tail_example.md)
* F11, Phase 1. Static inspection established the school base source enables commanded mode upon startup. Its combined base launch cannot safely serve as a passive reader for odometry/IMU. A narrowly device-bound camera/LiDAR profile still needs the operator and propulsion interlocks. [Static evidence and candidate profile](analysis/bringup_and_routing.md)

**EXP_RGB_003.** One supervised direct-camera acquisition on limo003367 timed out. The prechecks passed, no frame descriptor was returned, and the container exited and was removed. Stage-level diagnosis requires a separately approved follow-up. [Run record](experiments/EXP_RGB_003/run-20261211T105739Z-f4y0szgr/outcome.md)

**EXP_RGB_004.** The Dabai UVC color node accepted the requested mode and started streaming. A four-second poll timed out before the first ready buffer. Stream shutdown and close completed. Zero captured frames and zero wheel commands. [Trace and conclusion](experiments/EXP_RGB_004/run-20261211T110124Z-ouze02kh/outcome.md)

**EXP_SCAN_007.** SDK 1.1.3 exited normally after logging a scan-start failure. A positive startup diagnostic and zero process exit code can coincide with zero scan messages. The private observer caught the failure. A historical Tmini Plus configuration provides a distinct candidate. [Run record](experiments/EXP_SCAN_007/live-20261211T111418Z-s_mrv93v/outcome.md)

**EXP_SCAN_008 follow-up.** The classroom image and Tmini profile restored ranging. Six checksum-error lines appeared at startup, in the same second as the first ROS scan, while intensity decoding was adjusted. Packet-loss count and geometry relative to the chassis remain unmeasured. [Live scan result](experiments/EXP_SCAN_008/live-20261211T112332Z-5rw73q2y/outcome.md)

**EXP_SCAN_009 landmark evidence.** Occluded or missing edge evidence and gaps in wall returns prevented a joint landmark pass. A temporal median reconstructed a left-side line at 0.501 m. The front edges were inconclusive. The operator subsequently confirmed wheel-referenced tape readings and accepted the scene. The difference between measuring origins prevents an absolute range-accuracy comparison. [Scene check](experiments/EXP_SCAN_009/live-20261211T113520Z-2yzahwos/outcome.md)

**EXP_STOP_DDS_011.** The installed collision monitor with team settings stopped for a close obstacle and total loss of scans. Fresh all-NaN arrays preserved the requested 0.10 m/s in all 19 settled output messages. No device received these commands. [Measured outputs](experiments/EXP_STOP_DDS_011/procedure.md)

**EXP_SHADOW_014, stale first camera buffer.** The Dabai sequence-zero frame was already 264.12 ms old when dequeued. The policy output arrived 1.89 ms before the decision, but its source frame was then 414.36 ms old. The evaluator withheld the predicted turn and retained the failed observation. [Original measurements](experiments/EXP_SHADOW_014/live-20261211T120913Z-f3dsuns4/outcome.md)

**Installed base driver shutdown in EXP_ROUTE_020.** With only a private in-container pseudo-terminal and a software recorder, the classroom executable produced the expected command and zero packets. It subsequently exited with SIGABRT during the SIGINT shutdown check and emitted no further serial frames. The unmodified classroom executable and physical controller remain distinct systems. [Raw test and shutdown evidence](experiments/EXP_ROUTE_020/procedure.md)

## Final operator run and follow-up

| Symptom | Evidence and next diagnostic |
|---|---|
| A visible dark case produced an empty overlay | All five full-frame positive proposals in the inspected region with the strongest score passed confidence, but their dark-pixel fractions were below 0.50. More zoom raised scores and acceptance stayed at zero. Evaluate lighting and distractors with independent labels. [Detector diagnosis](experiments/EXP_DIAG_030/detector.md) |
| The scan stream was fresh and readiness still reported `lidar_stop` | On 42 live scans, the right-sector minimum was 22.9–25.7 cm. In 41 scans, the rear sector also contained a return within 6.5 cm. Both sectors were within the full-turn 40 cm limit on every scan. Identify the physical surfaces and mount. [Clearance measurements](experiments/EXP_DIAG_030/procedure.md) |
| `check && mission` returned to the shell before a turn | The conjunctive command stopped at the failed readiness check. The registered sensor graph alone lacks the commissioned base, stop chain, map, transforms and Nav2 actions. [Operator record](experiments/EXP_DIAG_030/operator-run.json) · [Motion dependencies](experiments/EXP_FINAL_029/procedure.md) |

## 14 December 2026 · [EXP_SCENE_031](experiments/EXP_SCENE_031/procedure.md)

Porting issue on limo003520. Earlier LeLaN paths are unavailable and the local TensorRT engine differs. NanoOWL ran with a portability warning. Its 685 ms first query is too slow for the prior freshness limit. Do not feed snapshot proposals to motion.

## 14 December 2026 · [hallway monitor](experiments/EXP_HALLWAY_032/procedure.md)

Early relay shutdown interrupted ROS subscription creation after the idle marker. Deferred that marker until subscriptions exist and verified immediate shutdown without devices.

**14 December 2026 · [operator hallway observation](experiments/EXP_HALLWAY_033/procedure.md).** Raw detections replaced depth-enriched rows in the 032 JSON log. Store both separately and test serialization. Prior ranges require operator screenshots or exports.
