# Decision register

**15 December 2026 · [EXP_DIRECTION_064](experiments/EXP_DIRECTION_064/procedure.md).** Separate straight from turn clearance. Every bounded command with yaw needs full raw turn coverage and current map clearance. Stop for operator handoff if a necessary turn cannot be verified.

**15 December 2026 · [EXP_BODY_MAP_063](experiments/EXP_BODY_MAP_063/procedure.md).** Filter recurrent interior hits only in the SLAM copy. Keep the rear unknown and preserve the original collision and obstacle inputs.

**15 December 2026 · [EXP_SCAN_GRID_062](experiments/EXP_SCAN_GRID_062/procedure.md).** Keep the variable grid comparison confined to scan-check. It did not recover rear visibility or consistent forward coverage.

**15 December 2026 · [EXP_PREFLIGHT_061](experiments/EXP_PREFLIGHT_061/procedure.md).** Use the same sensor transform provider for the live launcher and stationary checks. Require matching per-unit evidence before publishing for motion. Retain the 10 Hz camera selection and read-only frame buffer. Faster sampling increased peak latency.

**15 December 2026 · [EXP_SEARCH_MAP_060](experiments/EXP_SEARCH_MAP_060/procedure.md).** Use a transient search copy for repeated interior returns. Keep unknowns, boundary hits and independent raw motion checks. The mapping-input alternative remains confined to diagnostics.

**15 December 2026 · [EXP_FOOTPRINT_059](experiments/EXP_FOOTPRINT_059/procedure.md).** Use the configured body with 1 cm padding and both global clearing layers on LM-003520. Preserve the local map and independent stop and search checks.

**15 December 2026 · [EXP_WHEEL_STAND_058](experiments/EXP_WHEEL_STAND_058/procedure.md).** Require the actual goal cell in NavFn. The previous fallback accepted return points 18 to 20 cm short of home, beyond the 12 cm mission tolerance.

**14 December 2026 · [EXP_LIDAR_MOUNT_053](experiments/EXP_LIDAR_MOUNT_053/procedure.md).** The operator requires sequential completion. Keep step 1 open until actual rear visibility is resolved. No removal of points using nominal geometry alone.

**14 December 2026 · [EXP_SCAN_052](experiments/EXP_SCAN_052/procedure.md).** Separate warmup from a continuous ten-second check using the older RGB-D timestamp. Measure angular gaps independently of close returns. Keep the 5° and 250 ms limits and the full physical prerequisites.

**14 December 2026 · [EXP_LIVE_051](experiments/EXP_LIVE_051/procedure.md).** Separate live-check from the supervised physical handoff. Observe real ROS stop and sensor sources on domain 93. Preserve all vetoes and report forward gaps alongside close rear returns.

**14 December 2026 · [EXP_MAPPING_050](experiments/EXP_MAPPING_050/procedure.md).** Separate display filtering from mission perception in the viewer. Report the nearest scanner sector and preserve every turn veto. Publication paused at operator request.

**14 December 2026 · [EXP_NAV_049](experiments/EXP_NAV_049/procedure.md).** Keep the navigation stack isolated from physical output. Separate passive UART capture from image transport. Enforce mission speed limits upstream of the mux with expiring permits and acknowledgements.

**14 December 2026 · [EXP_COMPOSE_048](experiments/EXP_COMPOSE_048/procedure.md).** Retain host sensor ownership checks and start Compose services individually in a unique project. Keep the synthetic safety stack isolated.

**14 December 2026 · [EXP_SAFETY_047](experiments/EXP_SAFETY_047/procedure.md).** Verify mux and watchdog ownership and active lifecycle state before isolated input.

**14 December 2026 · [EXP_UART_046](experiments/EXP_UART_046/procedure.md).** Accept the stationary telemetry check independently of movement approval.

**14 December 2026 · [EXP_FEEDBACK_045](experiments/EXP_FEEDBACK_045/procedure.md).** Separate passive observation from the standard driver, which enters commanded mode on connection.

**14 December 2026 · [EXP_DISTANCE_044](experiments/EXP_DISTANCE_044/procedure.md).** Keep the 4 m exercise isolated from the physical 3 m mission limit.

**14 December 2026 · [EXP_PLACEMENT_043](experiments/EXP_PLACEMENT_043/procedure.md).** Keep the prompt breakdown and exclude transitions when summarizing the steady observation.

**14 December 2026 · [EXP_CHASSIS_042](experiments/EXP_CHASSIS_042/procedure.md).** Test driver feedback and command expiry using synthetic serial traffic before supervised activation.

**14 December 2026 · [EXP_PROFILE_041](experiments/EXP_PROFILE_041/procedure.md).** Unknown matching lab units get inventory only. Existing physical eligibility remains unchanged. Select offline images by installed digest.

**14 December 2026 · [EXP_STOP_040](experiments/EXP_STOP_040/procedure.md).** Keep the independent physical stop. The dashboard can request cancellation only on the local host.

**14 December 2026 · [EXP_READY_039](experiments/EXP_READY_039/procedure.md).** Keep the unit restriction during commissioning. A simulation session provides no physical mission services.

**14 December 2026 · [EXP_MAPPING_038](experiments/EXP_MAPPING_038/procedure.md).** Use fresh online SLAM per environment. Rank new views from observed space, preserve unknown cells in planning and wait for an updated grid after arrival. Keep the existing motion limits.

**14 December 2026 · [EXP_SEARCH_037](experiments/EXP_SEARCH_037/procedure.md).** Keep supervision and stop checks active throughout the ten seconds. An empty view starts a search on an approved mission. The stationary viewer only inspects navigation readiness.

**14 December 2026 · [EXP_TIMER_036](experiments/EXP_TIMER_036/procedure.md).** Start the default hallway countdown at the model ready message. Keep the existing longer explicit sessions and driver timeouts bounded.

**14 December 2026 · [EXP_READY_035](experiments/EXP_READY_035/procedure.md).** Select the pinned local Jazzy lab image on limo003520 only for a private build and offline inspection. Retain the drive restrictions and require independent physical verification.

**14 December 2026 · [EXP_SEARCH_034](experiments/EXP_SEARCH_034/procedure.md).** Keep the nearest-box course for comparison. Add opt-in named search over known free viewpoints. Return after a normal miss when feasible. Faults stop the mission. Preserve the graded LeLaN study.

| ID | Choice | Rationale and consequence |
|---|---|---|
| D01 | Preserve the published baseline and distinguish Stanford's external fine-tune | [Decision](decision_records/D01_architecture.md). No waiver of original weights, local fine-tuning or physical validation. |
| D02 | Private same-branch clone at base 48ab43b | A separate shell had an open Git command in the supplied tree. The clone has independent objects/index; original untracked inputs remain intact. Guard all future edits and Git transfers. |
| D03 | Split recordings by physical collection group, then produce 24-action supervision | Reading the upstream head and training rollout identified 24 steps at 333 ms. Neighbouring frames share labels; common group/split and duplicate detection prevent repeated-window leakage. Version and freeze a manifest before model choice. |
| D04 | Freeze vision/text, fit the action head as the first small-data experiment | 30–60 trials are the target. Avoid fitting all visual parameters before a held-out test justifies it. The supervision is behavioral cloning of expert actions and differs from upstream weak visual labeling. Person A reviews before real training. |
| D05 | Predeclare observed-case intervention incidence and retain episode counts | An intervention rate per trial and severity per distance answer different questions. Missing guard logs exclude the trial only from the affected metric. |
| D06 | Reuse recorded detector frames with an independent CPU replay | The 8 labeled historical snapshots test known misses and one successful setup without actuation or new labels. Near-duplicate positions limit inference about generality. |
| D07 | Keep unverified targets disarmed | Raw LeLaN motion persisted on the absent cup frame. The separately calibrated cup gate also missed targets and admitted lookalikes. Grounding and presence remain offline diagnostics. [Presence evidence](analysis/presence_cup.md) |
| D08 | Preserve the complete-window format and offer measured-prefix supervision | A short stop in the last 7.659 s can disappear from first-step training labels. V2 stores observed contiguous actions, truncates on command gaps and masks unsupported predictions during loss/MAE computation. The synthetic fit exercises the code path. [Measurement](experiments/EXP_MASKED_TRAIN_001/procedure.md) |
| D09 | Serialize concurrent calls to one hybrid runtime on its bound CUDA stream | The prompt cache, execution context and output storage are shared. Twelve calls from two threads matched serial horizons exactly. Independent callers need fresh timing measurements on this implementation. [Stream test](experiments/EXP_HYBRID_STREAM_003/procedure.md) |
| D10 | Freeze three configurations and paired trial order before evaluation | Bind geometry, prompt, thresholds, weights and deployment identities to each setup/repeat. Report unattempted and unreported trials outside observed metric denominators. [Prospective design](../testing/evaluation/APPROACH.md) |

**Author checkpoint availability.** On 11 Dec 2026 the user confirmed they lacked access to the authors' pretrained model and could not locate it independently. The approved experiment list contains no substitution for the original baseline. Keep the Stanford diagnostic reproducible and refer the academic baseline choice to the team/course.

**EXP_SCAN_009 operator disposition, 11 December.** Accept the distances as wheel clearances and sensor ranges from different origins. Close the scene check and advance to independent obstacle-stop evaluation. No numerical bias correction or physical stopping-distance parameter was derived. [Stationary scene check](experiments/EXP_SCAN_009/live-20261211T113520Z-2yzahwos/outcome.md)

**Independent scan validity during Phase 2.** An isolated replay showed that the installed Nav2 proximity monitor admitted a 0.10 m/s request when all range values were NaN. Test a downstream guard that latches faults and checks both scan source age and monotonic receive time. Keep the candidate in the private fixture pending a fresh-command handoff and review of the final actuator route. [Fault case](experiments/EXP_STOP_DDS_011/procedure.md) · [Candidate](experiments/EXP_STOP_INTERLOCK_012/procedure.md)

**Freshness follows the original observation.** For the Stanford LeLaN runner, keep the camera buffer timestamp and hash through prediction. Evaluate only scans actually delivered by the decision and record source age, image/scan skew and output age separately. An aligned scan and a recent inference can accompany an expired image. The isolated stamped command experiment also rejects requests generated before the latest rearm. [Real measurement](experiments/EXP_SHADOW_014/live-20261211T120913Z-f3dsuns4/outcome.md) · [Rearm evidence](experiments/EXP_REARM_015/procedure.md)

## 11 December end-of-day decisions

Use Jazzy loopback domain 93 for the native course graph and Foxy domain 16 for host display and detection. Report sensor freshness and mission readiness independently. Keep the existing appearance and LiDAR gates while investigating the dark-case false negative and short returns. The additional classroom round trip has its own acceptance record alongside the proposal's learned-policy comparison. [Transport and readiness](experiments/EXP_FINAL_029/procedure.md) · [Evidence and next work](HANDOVER_NEW_SSH.md)

## 14 December 2026 · [EXP_SCENE_031](experiments/EXP_SCENE_031/procedure.md)

Mahmoud clarified that the black box was an example. Keep the existing rehearsal reproducible while testing arbitrary object descriptions separately. Bounded viewpoint search remains an extension.

## 14 December 2026 · [hallway monitor](experiments/EXP_HALLWAY_032/procedure.md)

Separate camera-relative candidates from LiDAR and same-frame map overlays. The monitor has no return channel to the mission. Keep the navigation filter independent of the display score slider.

**14 December 2026 · [operator hallway observation](experiments/EXP_HALLWAY_033/procedure.md).** Preserve raw rows and add measured candidates and result age separately. Display filter comparisons do not change navigation criteria.
