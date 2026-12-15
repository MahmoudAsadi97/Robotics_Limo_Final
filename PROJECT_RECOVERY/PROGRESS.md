# Session log · 11 Dec 2026 · Asia/Shanghai

**15 December 2026 · [EXP_DIRECTION_064](experiments/EXP_DIRECTION_064/procedure.md).** Implemented forward travel and separately verified turns for LM-003520. Depth and laser measurements from both saved scenes still block departure.

**15 December 2026 · [EXP_BODY_MAP_063](experiments/EXP_BODY_MAP_063/procedure.md).** LM-003520 now has a separate footprint-filtered scan for SLAM. Recorded checks passed. Live confirmation is pending.

**15 December 2026 · [EXP_SCAN_GRID_062](experiments/EXP_SCAN_GRID_062/procedure.md).** After the operator scan, changing the driver grid size and restoring it left all 305 turn checks blocked. The scanner was released.

**15 December 2026 · [EXP_PREFLIGHT_061](experiments/EXP_PREFLIGHT_061/procedure.md).** Seven stationary checks on LM-003520. Sensor identity and relative transforms verified. The final check still blocked before driver startup.

**15 December 2026 · [EXP_SEARCH_MAP_060](experiments/EXP_SEARCH_MAP_060/procedure.md).** Stationary search classified interior LiDAR returns. Independent raw departure and turn clearance remain blocked. No driving.

**15 December 2026 · [EXP_FOOTPRINT_059](experiments/EXP_FOOTPRINT_059/procedure.md).** Enabled global Nav2 footprint clearing for LM-003520. Stationary planning succeeded in two comparisons. Raw search occupancy still blocks exploration.

**15 December 2026 · [EXP_WHEEL_STAND_058](experiments/EXP_WHEEL_STAND_058/procedure.md).** Powered testing was deferred. Real online SLAM and Nav2 planning ran with devices released. The start remains blocked.

**15 December 2026 · [EXP_SAFETY_LINK_057](experiments/EXP_SAFETY_LINK_057/procedure.md).** Two consecutive stationary safety checks passed. The operator tapped the onboard screen and the stop stayed latched after release. Step 3 remains open for measured commissioning.

**15 December 2026 · [EXP_SENSOR_TF_056](experiments/EXP_SENSOR_TF_056/procedure.md).** The operator deferred the rear coverage issue. Step 2 connected the camera, LiDAR and footprint in stationary checks. Verification passed on real sensor data. Absolute chassis calibration remains open.

**15 December 2026 · [EXP_LIDAR_MOUNT_055](experiments/EXP_LIDAR_MOUNT_055/procedure.md).** The LiDAR mounting investigation is complete. A new stationary check on LM-003520 reproduced the 98.18° rear sector without distant returns. Physical clearance failed. The scanner is released.

**15 December 2026 · [EXP_LIDAR_MOUNT_054](experiments/EXP_LIDAR_MOUNT_054/procedure.md).** Completed three stationary LiDAR captures. The operator confirmed the rear placement with an unknown distance. Both rear corners fall in a persistent sector without reliable readings beyond 40 cm. The scanner was released and step 1 remains open.

**14 December 2026 · [EXP_LIDAR_MOUNT_053](experiments/EXP_LIDAR_MOUNT_053/procedure.md).** Compared LM-003520 native beams with the installed chassis drawing. Added a stationary baseline, front and rear comparison. Ownership checks blocked new capture because another driver is running.

**14 December 2026 · [EXP_SCAN_052](experiments/EXP_SCAN_052/procedure.md).** The dashboard now highlights missing forward coverage. Two real stationary sessions measured raw beam coverage, wheel feedback and case detection. Both blocked motion. The revised supervisor passed import and configuration checks only.

**14 December 2026 · [EXP_LIVE_051](experiments/EXP_LIVE_051/procedure.md).** Real sensor preflight terminated before physical startup. The attended software path is local and unverified. No simulated test or drive command.

**14 December 2026 · [EXP_MAPPING_050](experiments/EXP_MAPPING_050/procedure.md).** Reviewed the operator’s stationary mapping run, added local dashboard diagnostics and verified 78 tests. No physical motion.

**14 December 2026 · [EXP_NAV_049](experiments/EXP_NAV_049/procedure.md).** Ran installed Nav2 and SLAM on a virtual chassis and separately mapped with live read-only sensors. The hidden-corner simulation returned home. No physical driving.

**14 December 2026 · [EXP_COMPOSE_048](experiments/EXP_COMPOSE_048/procedure.md).** Tested the Compose launcher twice on stationary LM-003520 and verified explicit stop, timeout and private logging.

**14 December 2026 · [EXP_SAFETY_047](experiments/EXP_SAFETY_047/procedure.md).** Integrated the installed safety launch into the private chassis test.

**14 December 2026 · [EXP_UART_046](experiments/EXP_UART_046/procedure.md).** Mahmoud recorded five seconds of physical UART feedback with no drive request.

**14 December 2026 · [EXP_FEEDBACK_045](experiments/EXP_FEEDBACK_045/procedure.md).** Added a receive-only chassis reader and tested the odometry transform chain using virtual feedback.

**14 December 2026 · [EXP_DISTANCE_044](experiments/EXP_DISTANCE_044/procedure.md).** Added a four-metre virtual odometry trial and checked final zero feedback.

**14 December 2026 · [EXP_PLACEMENT_043](experiments/EXP_PLACEMENT_043/procedure.md).** Analyzed the operator’s stationary placement and removal run. Sensor release passed.

**14 December 2026 · [EXP_CHASSIS_042](experiments/EXP_CHASSIS_042/procedure.md).** Combined lab identification, offline launch inspection, a driver and guard exercise and the live graph query.

**14 December 2026 · [EXP_PROFILE_041](experiments/EXP_PROFILE_041/procedure.md).** Centralized lab identity and launch compatibility. Stationary sensor verification passed on limo003520.

**14 December 2026 · [EXP_STOP_040](experiments/EXP_STOP_040/procedure.md).** Added a one-way mission stop and tested a browser click and ROS cancellation separately.

**14 December 2026 · [EXP_READY_039](experiments/EXP_READY_039/procedure.md).** Rechecked the named mission on the idle course graph with the search demo open. No chassis startup.

**14 December 2026 · [EXP_MAPPING_038](experiments/EXP_MAPPING_038/procedure.md).** Named search and Nav2 now share the online grid. In isolated ROS, three different routes reached the hidden target and returned. A change to the live grid cancelled an accepted navigation goal.

**14 December 2026 · [EXP_SEARCH_037](experiments/EXP_SEARCH_037/procedure.md).** The supervised named mission enters search automatically after ten healthy stationary seconds. The dashboard now shows why exploration is blocked. No physical motion occurred.

**14 December 2026 · [EXP_TIMER_036](experiments/EXP_TIMER_036/procedure.md).** The previous operator session released its sensors cleanly. The revised ten-second viewer passed isolated testing with 51 integration tests.

**14 December 2026 · [EXP_READY_035](experiments/EXP_READY_035/procedure.md).** After the operator reviewed the simulated search, the live client found no usable motion graph. The device checks passed. No motor startup or physical mission.

**14 December 2026 · [EXP_SEARCH_034](experiments/EXP_SEARCH_034/procedure.md).** Mahmoud requested an extended course. Codex implemented bounded search and the visual rehearsal for Person B. Both isolated ROS fixtures and 48 integration tests passed. No chassis commands.

**End-of-day milestone.** Phase 2 is active. The latest operator run supplied fresh linked sensor observations but stopped at mission readiness. Five detector replays and a 42-scan sector sample now locate separate perception and turn-clearance blockers. [Resume here](HANDOVER_NEW_SSH.md) · [Complete experiment records](EXPERIMENT_INDEX.md) · [End-of-day verification](test_logs/20261211-handoff-verification.md)

**Live LeLaN on the Jetson.** One supervised frame and the instruction “chair” produced 24 predictions through the real hybrid policy. The frame digest matched across the camera and model processes. Predictions were recorded without actuation. [Evidence](experiments/EXP_VLA_006/live-20261211T110906Z-6f2pftgu/outcome.md)

**18:57–19:05 local.** Three individually approved, supervised, single-camera attempts on limo003367. OpenCV timed out; native YUYV reached stream startup but returned no frame; the manufacturer-profile MJPEG attempt passed. One live frame was validated and discarded. No wheel commands were sent. [Acquisition evidence](experiments/EXP_RGB_005/run-20261211T110414Z-7s_tjeig/outcome.md)

## Offline follow-up · 18:00–18:20 local

From published base `2c283be`, reproduced hybrid memory savings, tested concurrent CUDA calls, and checked target-absence and stop-label failures. Rehearsed ROS recording in an isolated synthetic graph, audited installed launch source and prepared a counterbalanced trial schedule. [Phase report](phase_reports/offline_followup.md) · [Changed files](test_logs/away-session-files.txt) · [Suite transcript](test_logs/20261211-away-offline-tests.txt)

## Published work earlier on 11 December

Workspace base 48ab43bbb8f70ca0be0a05a1e7a314a69bafd3e7, branch Mahmoud_Dev. User owns Person B; code and experiments recorded here were AI-assisted. See [handover](HANDOVER.md), [complete file list](test_logs/session-files.txt), [test transcript](test_logs/20261211-final-offline-tests.txt) and experiment-specific raw artifacts.

| Local time (approximate except precheck) | Objective, action and evidence | Outcome and next dependency |
|---|---|---|
| 17:29–17:32 · Phase 0 | Checked pwd/Git root/branch/status/remotes/worktrees/owners and existing processes. Inspected both PDFs with pdftotext and identified three ZIPs by magic/CRC. Isolated checkout with git clone --no-hardlinks --branch Mahmoud_Dev, then set the private origin URL. Reviewed source and other team refs with git show/ls-tree; extracted reference files under a private external path. | Found previous cloud baseline, detector, safety/recorder configurations and archived failure cases. Preserved original five untracked inputs. D01, D02. |
| 17:30–17:38 · Phases 0/1 | Read OS/L4T/package and GPU metadata, Docker catalog, USB/udev and selected runtime configuration; bounded ROS graph introspection on domains 0/16/42. Rechecked after the user's exact approval at 17:37:52. Reviewed installed Jazzy launch/image layers and lab guard source read-only. | EXP_SENSOR_001 canceled before acquisition. No verified sensor-only chain, command watchdog or complete interlocks. Resolve configuration with Tofa and operator; next physical test needs fresh approval. F01–02. |
| 17:32–17:46 · Phases 4–8,10 | Inspected team recorder and mux, pretrained code and action horizon; developed saved-image replay, typed/gated action evaluator, MCAP preparation, grouped splits, head training, held-out scoring and recording plan. Replayed all eight archived cup inputs and synthetic fault cases. Ran two CPU epochs on the external pretrained architecture using synthetic CDR data, reloaded and scored the checkpoint. | EXP_CUP_REPLAY_001, EXP_SAFETY_REPLAY_001 and EXP_TRAIN_FIXTURE_001. Negative grounding evidence and complete synthetic training path. Added regression protection for split leakage and lost/changed archive frames. D03–06; F04, F07–08. |
| 17:31–17:47 · Phases 7/9 | Acquired pinned released Stanford checkpoint and sources from published locations. Used isolated compute-only runtime; ran public prompt swaps and historical RGB replay. Synchronized matched PyTorch blocks; exported fixed-shape ONNX, compiled TensorRT from opset 16 after documenting opset 17 failure, verified raw-text hybrid inference and tabulated matched blocks. | EXP_EDGE_20261211_LELAN and EXP_EDGE_20261211_ONNX. 640 full/scope calls plus 320 cached-input comparison calls, 5.25× cached-stage speedup, 4/8 correct public bearings with both precisions. Author weights unavailable; user confirmed lack of access. F03, F05. |
| 17:42–17:53 · Phase 11 and recovery | Defined all official metrics, added intervention incidence, checked actual outputs vs summaries, generated comparative plot and recovery documentation. Ran all six offline suites on the host using private MCAP packages, checked reference digests, Git diff and source files. | 66 passing tests, zero skips. Physical target-selection, success, collisions and interventions unmeasured; original baseline and real LIMO fine-tune open. Portable snapshot and restore procedure documented. |

Commands, version pins, configurations and limits for each experiment are in the [index](EXPERIMENT_INDEX.md), [command catalog](COMMANDS.md), [setup](SETUP_GUIDE.md) and [model manifest](model_manifests/lelan.md). Keep new changes, test records and assumptions in the same traceability chain. The next development action is to resolve the current sensor-only/guard configuration and expert-command recording contract with the operator and Tofa before preparing a revised stationary trial; Person A can concurrently request a course-authorized baseline decision.

17:53 Asia/Shanghai — Rebuilt a fresh private, same-branch checkout using the generated source archive and verified its full file inventory and per-member hashes. The restored tree passed the same 66 tests. Both raw benchmark summaries, the eight-frame action/safety replay and historical reference reanalysis reproduced byte-for-byte. The operator's original working tree still listed only its five supplied untracked inputs. Portable snapshot location and limitations are in HANDOVER.

17:54–17:55 Asia/Shanghai — User confirmed Git authorization conditional on actual on-robot LeLaN testing. The measured tests ran on limo003367 with the real LeLaN architecture and the explicitly identified Stanford checkpoint. User explicitly authorized pushing the reviewed commit to origin/Mahmoud_Dev and required keeping all five supplied originals local. The staging check compared exact paths and blobs against their names and SHA-256 digests. The private checkout lacked a Git identity, so the commit uses a command-scoped Codex identity to preserve AI attribution without changing shared settings.

**19:17 Asia/Shanghai, 11 December.** Completed one supervised LiDAR-only attempt. Zero scans. Traced the settings to a mismatch with the classroom profile and an October log naming the Tmini Plus on this robot. [Run record](experiments/EXP_SCAN_007/live-20261211T111418Z-s_mrv93v/outcome.md)

**19:23 Asia/Shanghai, 11 December.** Updated the isolated scanner path to the classroom SDK and dual-channel 230400-baud profile. A hardware-free rehearsal exposed a discovery race and the corrected observer passed. Following separate permission, one supervised scanner-only run delivered 52 valid messages and stopped cleanly. [Live scan result](experiments/EXP_SCAN_008/live-20261211T112332Z-5rw73q2y/outcome.md)

**19:35 Asia/Shanghai, 11 December.** Recorded 52 scans with indexed ranges under separate box-and-wall approval. Preserved partial landmark support, both reference intervals and figure. No wheel commands. [Scene check](experiments/EXP_SCAN_009/live-20261211T113520Z-2yzahwos/outcome.md)

**Phase 2, 11 December.** Recorded operator acceptance of the wheel-referenced measurements, then used two separate recordings for evaluator rejection tests. Exercised the actual Nav2 monitor; fresh all-invalid scans passed. Implemented the scan-validity interlock and reproduced the fix in a device-free 15-phase DDS fixture. The 104-test software suite passed. [Measured integration](experiments/EXP_STOP_INTERLOCK_012/procedure.md)

**20:09–20:13 Asia/Shanghai, 11 December.** Completed a simultaneous on-robot camera, LiDAR and LeLaN observation under the new standing stationary-work authorization. Timing analysis identified a stale first buffer even though the learned output was only 1.89 ms old. A bounded warm selector subsequently withheld an expired frame. [Integration evidence](experiments/EXP_SHADOW_014/live-20261211T120913Z-f3dsuns4/verified.json) · [Repeat](experiments/EXP_SHADOW_014/live-20261211T121250Z-z9_57epq/verified.json)

**20:18–20:21 Asia/Shanghai, 11 December.** Measured both camera-only VGA profiles on hardware, then completed three independent four-buffer integrations with the camera, LiDAR and Stanford LeLaN. All three passed source age and pairing limits. The new source adapter independently rejected all three for unresolved release conditions. [Integrated series](experiments/EXP_SHADOW_014/results.md) · [Source adapter](experiments/EXP_SOURCE_017/procedure.md)

**20:26–20:31 Asia/Shanghai, 11 December.** Extended testing to a second independent chair detector, simulated serial output from the actual classroom driver, and an eight-decision live stationary stream. The streaming detector result arrived inside the time budget. Its highest candidate remained below the preselected score threshold. [Evidence summary](phase_reports/stationary_commissioning.md)

**Session handover and GitHub publication, 11 December.** Mahmoud requested a fresh-SSH recovery guide, a presentation dossier and regular publication of reviewed milestones. The new documents preserve source identities, measurements, branch and environment checks, code entry points, failed attempts, unresolved requirements and scope for supervision. The staged-data audit checks protected artifacts in Git objects; the regression suite now includes four publication checks. The final source/evidence backup for this handover is under `/home/student/.local/share/limo-published-handover.AIk6fU6B/` on the original Jetson, with a creation receipt, readback receipt and verified remote revision recorded alongside it. [Session record](SESSION_RECORD_2026-12-11.md) · [SSH handover](HANDOVER_NEW_SSH.md) · [Presentation guide](PRESENTATION_EVIDENCE.md)

## 11 December follow-up on LiDAR coverage

A scanner-only test on limo003367 obtained 51 full-width scans with 63–87 valid rear returns per scan. All 51 triggered the existing turn stop on a near return (0.03–0.06 m). The forward gap remained above 5° on every scan. The source of those near returns and physical braking are open. [Stock-profile replay](experiments/EXP_COVERAGE_022/procedure.md) · [Expanded-profile physical test](experiments/EXP_SCAN_WIDTH_023/procedure.md)

Mahmoud completed the stationary rear-target test. At the entered 60 cm, 0/51 baseline scans and 0/52 panel scans met the three-beam target criterion. Close rear returns persisted in 47/51 and 50/52 scans. The operator first described almost 100 cm, so actual placement is uncertain. Replay at 100 cm also gave zero supported scans. Both release checks passed. [Recorded outcome](experiments/EXP_REAR_TARGET_024/procedure.md#operator-run-on-11-december)

## Three-phase project status after EXP_REAR_TARGET_024

This planning split groups the proposal's deliverables. The proposal assigns no percentage weights or phase deadlines. Status refers to verified work available on Mahmoud_Dev.

| Phase | Current evidence | Exit milestone |
|---|---|---|
| 1. Run and benchmark the policy on the Jetson | Core platform milestone achieved. The real RGB/text policy produced eight complete action horizons in the stationary camera–LiDAR stream. Precision, latency, throughput, memory and artifact-size measurements are available on the external Stanford checkpoint. | An authors' baseline or an approved substitute is still needed for the final model comparison. |
| 2. Commission motion, collect demonstrations and fine-tune | Early, active. LiDAR integration, recorder, conversion, trajectory splits and synthetic training rehearsal exist. The available record contains 0 of the planned 30–60 real synchronized expert trajectories and no project-trained policy. | Verify chassis stop and loss-of-command behavior on a supervised bench, validate one real recorder-to-training trajectory, collect the corpus and train on frozen trajectory splits. |
| 3. Demonstrate and compare approaches | Trial planner, scorer and some edge benchmarks exist. Zero documented held-out physical approach trials. | Repeat matched trials of the pretrained, locally fine-tuned and optimized models. Report selection and approach success, collision/intervention rates and the matched edge metrics. |

The most direct schedule improvement is to resolve the baseline with the course/team in parallel with supervised chassis commissioning. A single audited teleoperation recording then checks the data pipeline before collection scales. [Proposal scope](PROJECT_SPEC.md) · [Requirements](REQUIREMENTS_TRACEABILITY.md) · [Physical stop readiness](analysis/chassis_stop_readiness.md)

## Final integration rehearsal, 11 December

The [five-stage final integration plan](FINAL_INTEGRATION.md) includes one command to rehearse text grounding, YOLO and LeLaN, mapping, obstacle handling and Nav2 navigation. The [025 experiment](experiments/EXP_INTEGRATION_025/procedure.md) verified a detected cup, three rejected requests, a generated map, direct and detour paths, and an impassable barrier. Model inference used archived real images. Tracking and mapping used a synthetic room. The physical integration milestone remains open.

The [black-box round trip and real dashboard](experiments/EXP_BOX_RETURN_026/procedure.md) add a bounded out-of-view search, stop at the box and return to the saved start in simulation. The real camera viewer runs over SSH port 8766. Physical driving is pending commissioning.

**Final course prepared.** Six Jazzy packages built in a private overlay. The ROS action client completed the signed sweep, approach and return in the private fixture and canceled an active turn on injected LiDAR stop. Live commissioning and supervised travel remain pending. [Runbook and evidence](experiments/EXP_FINAL_029/procedure.md)

## 14 December 2026 · [EXP_SCENE_031](experiments/EXP_SCENE_031/procedure.md)

18:05 Asia/Shanghai · Phase 2 · Verified one isolated camera observation and eight NanoOWL queries on limo003520. Two synthetic runs and 28 integration tests passed. Next verify labeled presence and absence.

## 14 December 2026 · [hallway monitor](experiments/EXP_HALLWAY_032/procedure.md)

18:24 local · Added display-only sensor and telemetry modes. Synthetic integration and browser checks passed. Mahmoud will run the physical test.

**14 December 2026 · [operator hallway observation](experiments/EXP_HALLWAY_033/procedure.md).** 18:35 China time · Analyzed the operator run in isolation and fixed per-frame range logging for future sessions. 34 integration tests passed.
