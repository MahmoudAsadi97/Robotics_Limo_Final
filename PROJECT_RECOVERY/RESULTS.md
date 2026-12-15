# Verified results · 11 December 2026

**15 December 2026 · [EXP_DIRECTION_064](experiments/EXP_DIRECTION_064/procedure.md).** All 24 archived pairs had side gaps. None of the 15 front gaps had complete registered depth support. The six older raw maps still reject departure.

**15 December 2026 · [EXP_BODY_MAP_063](experiments/EXP_BODY_MAP_063/procedure.md).** All 67,220 exterior measurements survived filtering across 290 six-sweep windows. All 305 original sweeps failed the straight-only check on front or side gaps.

**15 December 2026 · [EXP_SCAN_GRID_062](experiments/EXP_SCAN_GRID_062/procedure.md).** All 305 scans were fresh. Front gaps over 5° occurred in 69/101, 59/102 and 73/102 sweeps. Median rear arcs spanned 94.83° to 95.66°.

**15 December 2026 · [EXP_PREFLIGHT_061](experiments/EXP_PREFLIGHT_061/procedure.md).** All 707 turn checks vetoed. The final ten-second check saw 70 forward gaps in 101 scans and 12 camera polls over 250 ms in 469 polls. No physical mission.

**15 December 2026 · [EXP_SEARCH_MAP_060](experiments/EXP_SEARCH_MAP_060/procedure.md).** The final default check changed the search center from 100 to 0 on both map updates and retained all 69 unknown cells. The alternative had 72 unknowns and rejected the forward probe on refresh.

**15 December 2026 · [EXP_FOOTPRINT_059](experiments/EXP_FOOTPRINT_059/procedure.md).** Nav2 center went from 100 to 0 with 68/68 exterior occupied cells retained in the 85 cm comparison. Plans measured 0.931 m outward and 0.887 m back. The separate search check vetoed motion.

**15 December 2026 · [EXP_WHEEL_STAND_058](experiments/EXP_WHEEL_STAND_058/procedure.md).** Nav2 rejected the 0.85 m outbound and return plans on the real map. Both wheel counters remained constant. The report links to the combined log.

**15 December 2026 · [EXP_SAFETY_LINK_057](experiments/EXP_SAFETY_LINK_057/procedure.md).** The onboard touchscreen stop stayed latched after release. Two stationary checks on LM-003520 passed the zero command route at both dashboard limits. Chassis braking and moving odometry remain unmeasured.

**15 December 2026 · [EXP_SENSOR_TF_056](experiments/EXP_SENSOR_TF_056/procedure.md).** LM-003520 resolved all three missing connections during stationary checks. In 12 independent pairs at the same case position, the median absolute difference in face position was 1.84 mm. Absolute chassis mount accuracy was not measured.

**15 December 2026 · [EXP_LIDAR_MOUNT_055](experiments/EXP_LIDAR_MOUNT_055/procedure.md).** In 505 settled scans on LM-003520, 15,208 of 15,215 rear ±40° returns projected inside the nominal chassis outline. The maximum in a single scan outside that outline was one. All 505 turn checks remained blocked.

**15 December 2026 · [EXP_LIDAR_MOUNT_054](experiments/EXP_LIDAR_MOUNT_054/procedure.md).** The front surface measured 87 cm in 101 of 101 scans. The operator had reported 75 cm. With the box behind, only one ray in the central rear ±40° reached beyond 40 cm across all 101 scans. The median rear sector without distant returns was 98.18° in both placements.

**14 December 2026 · [EXP_LIDAR_MOUNT_053](experiments/EXP_LIDAR_MOUNT_053/procedure.md).** All 3,686 distances within 40 cm project inside the nominal chassis outline. The median widest arc without a return beyond 40 cm was 102.38°. The exact obstruction remains unverified.

**14 December 2026 · [EXP_SCAN_052](experiments/EXP_SCAN_052/procedure.md).** All 101 settled scanner-only sweeps had a forward gap over 5° and a 3–6 cm rear minimum. In a separate live check the case appeared at 2.15 m median range, with depth points on 86 of 98 frames. Camera freshness and clearance failed.

**14 December 2026 · [EXP_LIVE_051](experiments/EXP_LIVE_051/procedure.md).** All 279 real scans had forward coverage gaps and short rear returns. The case peaked at 0.2608 over 77 frames. Wheel feedback remained stationary.

**14 December 2026 · [EXP_MAPPING_050](experiments/EXP_MAPPING_050/procedure.md).** A visible case had a median surface range of 2.15 m across 403 resolved frames. The operator’s stationary run produced 56 map updates. All 787 scans had a short rear return.

**14 December 2026 · [EXP_NAV_049](experiments/EXP_NAV_049/procedure.md).** An isolated Nav2 trial traveled 3.920 m and returned with ideal position error 0.057 m. Stationary LM-003520 mapping produced real occupancy grids. No physical return was attempted.

**14 December 2026 · [EXP_COMPOSE_048](experiments/EXP_COMPOSE_048/procedure.md).** Stationary runs processed 263 and 57 frames. The isolated watchdog reached zero in 0.545 s. Physical stopping remains unmeasured.

**14 December 2026 · [EXP_SAFETY_047](experiments/EXP_SAFETY_047/procedure.md).** Measured software limiting, watchdog output and obstacle suppression on a virtual port.

**14 December 2026 · [EXP_UART_046](experiments/EXP_UART_046/procedure.md).** 2,615 decoded packets with stationary wheels, 49.95 Hz motion and 99.899 Hz inertial streams.

**14 December 2026 · [EXP_FEEDBACK_045](experiments/EXP_FEEDBACK_045/procedure.md).** 70 tests passed. The virtual base and gyro published odom_fused to odom to base_link.

**14 December 2026 · [EXP_DISTANCE_044](experiments/EXP_DISTANCE_044/procedure.md).** Virtual travel reached 4.002 m in 40.06 s at the existing speed cap.

**14 December 2026 · [EXP_PLACEMENT_043](experiments/EXP_PLACEMENT_043/procedure.md).** 179/179 steady matches with median 1.42 m range. No matches in the early or late windows.

**14 December 2026 · [EXP_CHASSIS_042](experiments/EXP_CHASSIS_042/procedure.md).** Four isolated guard and odometry tests passed. The live graph remains unavailable.

**14 December 2026 · [EXP_PROFILE_041](experiments/EXP_PROFILE_041/procedure.md).** 269 stationary vision results had median age 140 ms. Two exceeded 250 ms. The carrying case prompt exceeded or met 0.31 in 263 frames and black box in three.

**14 December 2026 · [EXP_STOP_040](experiments/EXP_STOP_040/procedure.md).** 62 tests passed. A synthetic turn was cancelled on a dashboard stop request.

**14 December 2026 · [EXP_READY_039](experiments/EXP_READY_039/procedure.md).** The read-only query on domain 93 found no exclusive mapping sources or current live grid. Motion remained blocked.

**14 December 2026 · [EXP_MAPPING_038](experiments/EXP_MAPPING_038/procedure.md).** All 72 simulated searches across three layouts returned home with the expected outcome. Three isolated ROS rehearsals reached 0.65 m. Physical localization, detection and timing remain unverified.

**14 December 2026 · [EXP_SEARCH_037](experiments/EXP_SEARCH_037/procedure.md).** The physical viewer logged 72 results below the 0.31 display threshold. In isolated ROS, the first goal arrived after 10.084 s and the simulated robot returned. The live graph remains blocked.

**14 December 2026 · [EXP_TIMER_036](experiments/EXP_TIMER_036/procedure.md).** In one synthetic RGB run the Jetson model became ready after 18.409 s. Viewer teardown started 10.0004 s later.

**14 December 2026 · [EXP_READY_035](experiments/EXP_READY_035/procedure.md).** The metadata check passed on limo003520. The named search graph check failed on 11 conditions with no motion commands sent. The operator’s simulation ended with no reported errors.

**14 December 2026 · [EXP_SEARCH_034](experiments/EXP_SEARCH_034/procedure.md).** The synthetic hidden box required a new viewpoint. The 3.90 m simulated round trip reached 0.65 m stand-off and returned to home. Isolated ROS accepted-spin cancellation passed. No physical trial.

**11 December close.** The 70-second course-sensor session received 640 scans and 177 detector messages. A later operator run produced 35 distinct aligned observations in the last pasted interval. Diagnostics then found zero accepted full-frame box candidates in five new matched frames and rear returns within 6.5 cm in 41/42 scans. The guarded mission issued no goal. [Streaming record](experiments/EXP_FINAL_029/stationary-sensors.json) · [Operator output](experiments/EXP_DIAG_030/operator-run.json) · [Detector](experiments/EXP_DIAG_030/detector.md) · [LiDAR](experiments/EXP_DIAG_030/procedure.md)

**On-device inference.** An Orin Nano ran a real language-conditioned LeLaN policy on recorded RGB and text through PyTorch and TensorRT. The weights were Stanford's external Mobiπ simulation fine-tune. Each configuration yielded 24 finite planar action pairs. Both full-precision and optimized inference selected the correct initial turn for four of eight labeled public cases (two independent photographs with held-fixed prompt swaps and mirroring). This measures image bearing; it cannot measure physical approach.

| Measured interval | Configuration | Mean ms | P95 ms | Capacity Hz |
|---|---|---:|---:|---:|
| Full policy on prepared GPU inputs | PyTorch FP32 | 51.06 | 54.34 | 19.59 |
| Full policy on prepared GPU inputs | PyTorch FP16 autocast | 46.84 | 48.69 | 21.35 |
| Decoded RGB + text → CPU actions | PyTorch FP32 | 58.26 | 60.79 | 17.17 |
| Decoded RGB + text → CPU actions | PyTorch FP16 autocast | 53.82 | 57.11 | 18.58 |
| GPU RGB + cached text embedding → GPU actions | PyTorch FP32 | 30.59 | 32.42 | 32.69 |
| GPU RGB + cached text embedding → GPU actions | TensorRT, FP16 enabled | 5.82 | 6.08 | 171.75 |

Each row pools 160 calls over two blocks, 16 warmups per block. The 5.25× speedup compares only the bottom two rows. A separate raw-prompt + RGB test exercised the FP32 text encoder, cache, TensorRT engine and CPU output; it agreed with all eight full FP32 turn categories. Hybrid full-horizon deviations were at most 0.00109 m/s and 0.00473 rad/s. An initial-turn agreement with the baseline can still be wrong against ground truth.

The external checkpoint is 453,508,920 bytes, while the device-specific engine covering the vision/action portion is 54,315,010 bytes. Full-policy peak PyTorch allocator memory in model-only tests was 735.44 MB (FP32) and 867.93 MB (autocast). AMP decreased mean latency by 8.3% and increased peak allocated memory. The earlier head-only benchmark recorded buffers without a comparable allocator peak. The later hybrid study measured concurrent text and TensorRT allocations, detailed below. The configured 15 W profile does not give measured power draw. Timing is single-stream offline capacity. The current hardware control-loop rate and live camera-to-command latency remain unknown.

[Latency figure](analysis/edge_latency.png) · [Raw policy comparisons](experiments/EXP_EDGE_20261211_LELAN/comparison.json) · [TensorRT matched comparisons](experiments/EXP_EDGE_20261211_ONNX/comparison.json) · [Device conditions and evidence](benchmark_results/README.md)

**Failure on archived observations.** LeLaN requested forward-left for all eight cup snapshots, including the labeled absent cup. The archived detector replicated only one of seven labeled visible cups at threshold 0.5. The separate replay vetoed all eight under conservative evidence requirements; an unknown target or unobserved swept area can correctly prevent motion but also prevents task completion. These outcomes do not establish collision avoidance in hardware. [Cup replay](experiments/EXP_CUP_REPLAY_001/analysis.md) · [Safety analysis](analysis/safety_replay.md)

**Training and physical evidence.** The action-head fitter updated an actual checkpoint on four synthetic trajectory files, reloaded it and produced finite held-out errors. No performance claim uses those toy labels. No real-demo fine-tune, matched physical trial, current collision rate, intervention rate, successful navigation rate or physical target selection accuracy is available. The approved stationary attempt was canceled at precheck and supplies zero new sensor records. [Training rehearsal](experiments/EXP_TRAIN_FIXTURE_001/procedure.md) · [Cancellation record](TEST_APPROVALS.md)

## Follow-up from the on-robot offline work period

The compact eager text encoder and the same TensorRT engine reduced measured peak allocations through a common GPU allocator by **351.92 MB** (680.63 → 328.71 MB). Full 24-step actions matched the original raw-prompt hybrid exactly on all eight public cases. With the compact encoder, repeated prompts took 12.01 ms mean and changed prompts took 35.85 ms mean, measured from decoded RGB to validated CPU actions. The native driver's entire device footprint is still unknown. [Full measurement boundary and raw blocks](analysis/hybrid_memory.md)

Eight archived frames replayed in both orientations under three prompts yielded 96 FP32 horizons. Forward speed on the cup-absent frame overlapped speeds on cup-present frames; mirroring even reversed the turn in the absent scene. This supports withholding movement when the target is unverified. [Grounding experiment](analysis/grounding_cup.md)

The opt-in masked-tail converter retained 78 windows and all 12 recorded first-step stops in three deliberately synthetic trajectories; the old full-horizon method retained 9 windows and zero first-step stops. A separate actual LeLaN fit/reload on the CPU exercised the new masked loss, preserved short stops and produced nonzero predictions on stop labels. The isolated Jazzy recorder rehearsal recovered 192/192 generated messages across all six planned streams. These are engineering checks on data preparation and middleware. Physical stopping performance, trials and real demonstrations remain pending. [Masked rehearsal](experiments/EXP_MASKED_TRAIN_001/procedure.md) · [Recording rehearsal](experiments/EXP_DDS_FIXTURE_001/procedure.md)

Two concurrent callers shared a compact hybrid policy on the Orin Nano and submitted different fixed images and prompts from different CUDA streams. All 12 full 24-step horizons matched their respective serial predictions exactly. Each caller retained its original stream. This regression measured concurrency correctness. The earlier latency measurements apply to the separately restorable measured source. [Stream regression](experiments/EXP_HYBRID_STREAM_003/procedure.md) · [Measured-source restoration](experiments/EXP_HYBRID_MEMORY_002/procedure.md#restore-the-exact-measured-hybrid-source)

The installed classroom command guard produced a first zero 0.505 s after a synthetic input, with 11 zero messages observed while the guard kept running. After abrupt process loss on a second request, the last output remained nonzero and the subscriber saw no further message during 0.800 s following a 0.150 s drain. The test used two synthetic endpoints on private DDS. Its result leaves the response of the physical chassis open. [Full timing trace and conditions](experiments/EXP_GUARD_FIXTURE_001/procedure.md)

A 20-second rehearsal of the production sensor observer accepted one generated RGB message 15.295 ms past the acquisition deadline. After the callback and wait-loop fix, the same fixture delivered 197 RGB, 197 depth and 197 scan observations strictly within the window. The separate loop-completion time was 0.344 ms after the boundary. [Observer measurements](experiments/EXP_SENSOR_FIXTURE_003/procedure.md) · [Regression tests](test_logs/20261211-sensor-deadline-offline.txt)

On the Jetson, a hardware-free run of the school sensor launches revealed that the namespaced LiDAR requested 230400 baud despite the YAML specifying 115200. Supplying the same parameter values under the actual node name restored the requested 115200. Neither run acquired physical data. Independently, the production scan payload validator passed all eight archived physical scans (1,838 valid returns in 2,104 beams). The archive lacks timing evidence for a current robot run. [Launch experiment](experiments/EXP_SENSOR_LAUNCH_FIXTURE_004/procedure.md) · [Archived scan results](experiments/EXP_SAFETY_REPLAY_001/observer_scans.json)

**EXP_RGB_003.** One supervised direct-camera acquisition on limo003367 timed out. The prechecks passed, no frame descriptor was returned, and the container exited and was removed. Stage-level diagnosis requires a separately approved follow-up. [Run record](experiments/EXP_RGB_003/run-20261211T105739Z-f4y0szgr/outcome.md)

**EXP_RGB_004.** The Dabai UVC color node accepted the requested mode and started streaming. A four-second poll timed out before the first ready buffer. Stream shutdown and close completed. Zero captured frames and zero wheel commands. [Trace and conclusion](experiments/EXP_RGB_004/run-20261211T110124Z-ouze02kh/outcome.md)

**First verified live RGB frame.** On limo003367 the native 640×480 MJPEG, nominal 30 Hz profile returned a 20,912-byte JPEG. Its decoded RGB8 buffer contained 921,600 bytes. The one-frame capture verifies camera operation for this combination; rate, depth and navigation remain unmeasured. [EXP_RGB_005](experiments/EXP_RGB_005/run-20261211T110414Z-7s_tjeig/outcome.md)

**First live camera-to-policy inference.** LeLaN produced 24 finite action pairs for “chair” on a real LIMO frame. The first predicted pair was 0.256 m/s and -0.108 rad/s. One cold inference took 189.9 ms after loading the model. The action horizon was logged without physical movement commands. [Measured result](experiments/EXP_VLA_006/live-20261211T110906Z-6f2pftgu/outcome.md)

**EXP_SCAN_007, failed on the robot.** The 115200-baud single-channel profile produced zero scans. The driver reported successful initialization, then timed out before delivery. No freshness or ranging metrics are available. [Run record](experiments/EXP_SCAN_007/live-20261211T111418Z-s_mrv93v/outcome.md)

**EXP_SCAN_008, verified on the robot.** 52 scans in 5.000 s, mean 10.21 Hz, maximum gap 101.22 ms and maximum age 101.95 ms. Each scan contained 263 beam slots over ±110° in laser_link. Six checksum-error lines occurred during startup. [Live scan result](experiments/EXP_SCAN_008/live-20261211T112332Z-5rw73q2y/outcome.md)

**EXP_SCAN_009.** Straight ahead, the central ray returned a median of 1.080 m versus the supplied 0.95–1.00 m tape interval. To the left it returned 0.500 m versus 0.35–0.40 m. The operator confirmed the tape originated at the wheels and accepted the measurements for project use. The per-scan landmark check was inconclusive. Range error relative to the scanner is unknown. [Scene check](experiments/EXP_SCAN_009/live-20261211T113520Z-2yzahwos/outcome.md)

**Phase 2, shadow command results.** In isolated ROS 2 DDS on the Jetson, the stock monitor passed all 19 settled requests for 0.10 m/s during fresh all-invalid scans. The added interlock emitted zero in all 66 settled final messages in the same phase. For injected obstacle returns at 0.43 and 0.20 m, the monitored and guarded outputs were 0.04 and 0 m/s, respectively. Complete scan and command silence produced a first zero after 250.5 ms in the final run. All timings are software-message observations. [Monitor alone](experiments/EXP_STOP_DDS_011/procedure.md) · [Final guarded trace](experiments/EXP_STOP_INTERLOCK_012/attempt-2/result.json)

**EXP_GUI_013.** One forward-camera frame visually confirmed a dark case centered ahead, a wall to the left and tables and chairs to the right. [Preview record](experiments/EXP_GUI_013/live-20261211T120058Z-97_erodf/outcome.md)

**Live synchronized observations.** LeLaN predicted 24 velocity pairs for “chair” on a real frame whose timestamp was within 29.48 ms of an available LiDAR scan. At decision time, the observation was 414.36 ms old against a 250 ms budget. The stop decision included incomplete turn coverage. A subsequent warm-buffer run discarded the only buffer delivered in two seconds. The command count was zero across both attempts. [Paired measurement](experiments/EXP_SHADOW_014/live-20261211T120913Z-f3dsuns4/outcome.md) · [Warm selection](experiments/EXP_SHADOW_014/live-20261211T121250Z-z9_57epq/outcome.md)

**Command generation time after rearm.** The private ROS 2 test delivered both an earlier monitor response and a queued earlier intent after rearm. Both were younger than 250 ms and both produced zero. The same guard passed 0.10 m/s from a new test source after rearm. The full route ended at a software recorder. [Measured Nav2 replay](experiments/EXP_REARM_015/procedure.md)

**Streaming and generation-time evidence.** With four capture buffers, the 30 Hz camera profile delivered 148 buffers in 5.2 s, with median age 32.07 ms at dequeue. These were buffer deliveries, with only a lightweight JPEG marker inspection. The integrated path separately checks decoding. An offline source adapter rejected the earlier expired live image even with a recent model output, and a synthetic positive retained its original camera-derived time through the command guard. [Camera profile](experiments/EXP_RGB_STREAM_016/procedure.md) · [Stamped-source replay](experiments/EXP_SOURCE_017/procedure.md)

**Corrected simultaneous live integration.** All three four-buffer stationary starts, including both prospectively specified confirmations, met the 250 ms original-input age and 50 ms source-alignment requirements. LeLaN returned 24 finite action pairs each time. In all three cases the software retained STOP and published zero commands. [Measurements for each run](experiments/EXP_SHADOW_014/results.md)

**Continuous stationary observation.** Eight sampled model decisions from the live camera stream met the 50 ms alignment and 250 ms age checks. At the third frame, the same-image detector was available at 134.00 ms and returned zero chair candidates at 0.50. All decisions remained STOP. [Commissioning report](phase_reports/stationary_commissioning.md)

## 11 December follow-up on LiDAR coverage

A scanner-only test on limo003367 obtained 51 full-width scans with 63–87 valid rear returns per scan. All 51 triggered the existing turn stop on a near return (0.03–0.06 m). The forward gap remained above 5° on every scan. The source of those near returns and physical braking are open. [Stock-profile replay](experiments/EXP_COVERAGE_022/procedure.md) · [Expanded-profile physical test](experiments/EXP_SCAN_WIDTH_023/procedure.md)

## Final integration rehearsal, 11 December

The [five-stage final integration plan](FINAL_INTEGRATION.md) includes one command to rehearse text grounding, YOLO and LeLaN, mapping, obstacle handling and Nav2 navigation. The [025 experiment](experiments/EXP_INTEGRATION_025/procedure.md) verified a detected cup, three rejected requests, a generated map, direct and detour paths, and an impassable barrier. Model inference used archived real images. Tracking and mapping used a synthetic room. The physical integration milestone remains open.

## 14 December 2026 · [EXP_SCENE_031](experiments/EXP_SCENE_031/procedure.md)

One physical frame on limo003520 returned 10 raw proposals across 8 prompts. Best chair score 0.413. No independent labels, distances or travel.

## 14 December 2026 · [hallway monitor](experiments/EXP_HALLWAY_032/procedure.md)

Uniform RGB8 inputs, resident GPU worker, zero proposals. Three host round trips took 723, 74 and 103 ms. No physical scene or motion.

**14 December 2026 · [operator hallway observation](experiments/EXP_HALLWAY_033/procedure.md).** 291/448 samples passed 0.31 in the box region. The worker median and p95 were 79 and 82 ms. A displayed sample exceeded the 250 ms age budget.
