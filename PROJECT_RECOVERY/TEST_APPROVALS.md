# Physical approval register

**14 December 2026 · [EXP_PROFILE_041](experiments/EXP_PROFILE_041/procedure.md).** Mahmoud confirmed access to the onboard emergency button. Standing stationary authorization covered this 60-second sensor check. No movement approval or measurement of braking behavior was implied.

## Standing authorization from 11 December 2026

After confirming the EXP_GUI_013 preview, the operator amended the prior approval cadence in the following words.

> ok good that is correct what is next , you must not wait for my approval. if there is no movement on the robot , you must autonomously conitue working on it. you must only ask me th watch over robot when you plan to comaand it to run or move

This authorizes ongoing stationary sensor and compute work isolated from the chassis command path. When planning to issue an actual drive command, arrange supervision and wait for the operator's confirmation before executing that motion procedure. For each stationary experiment, record this authorization and the procedure-specific evidence, including isolation and termination. Experiments already closed retain their outcomes and one-shot approval records. Git publication and the five local-only reference files follow their separate permissions.

## Earlier individual approvals

| Experiment | Approved envelope and supervisor | Outcome | Reuse |
|---|---|---|---|
| EXP_SENSOR_001, 11 Dec 2026 | User explicitly approved this stationary test and confirmed physical presence. Zero travel or velocity, up to 20 s observation in an already-running verified sensor-only configuration, 60 s total. | Canceled during post-approval prechecks beginning 17:37:52 Asia/Shanghai. No sensor samples. The sensor-only graph, guard chain and robot command watchdog could not be verified. | Closed. Fresh approval and a reviewed, viable configuration required for any attempt. |
| EXP_SENSOR_002, 11 Dec 2026 | User approved a one-shot, 20 s stationary RGB/depth/scan test with sensor-only driver startup and zero chassis travel. | Canceled during host-only prechecks. Operator was unsure of physical isolation and independent stop. Guard/watchdog evidence remained unresolved. Zero drivers started and zero samples. [Outcome](experiments/EXP_SENSOR_002/precheck-20261211T103822Z-2uo5ctj6/outcome.md) | Closed. |
| EXP_RGB_003, 11 Dec 2026 | Supervisor answered “yes” to the one-frame camera-only test, presence and area clearance. No wheel access. | All host prechecks passed. The one process timed out without a frame report and was removed. Zero verified frames. [Outcome](experiments/EXP_RGB_003/run-20261211T105739Z-f4y0szgr/outcome.md) | Closed. |
| EXP_RGB_004, 11 Dec 2026 | Explicit approval from supervisor beside the robot with area clear, one native 320×240 YUYV acquisition. | Stream started; no buffer became ready in four seconds. Stream stopped and camera closed. Zero frames dequeued. [Outcome](experiments/EXP_RGB_004/run-20261211T110124Z-ouze02kh/outcome.md) | Closed. |
| EXP_RGB_005, 11 Dec 2026 | Explicit approval from supervisor beside the robot with area clear, one 640×480 MJPEG frame with in-memory decode only. | Passed. One real frame decoded to RGB8, pixels discarded, stream stopped and container exited. [Outcome](experiments/EXP_RGB_005/run-20261211T110414Z-7s_tjeig/outcome.md) | Closed. |
| EXP_VLA_006, 11 Dec 2026 | Supervisor explicitly approved one live camera frame to report-only LeLaN for “chair,” confirmed presence and a clear area. | Passed. Camera and inference hashes matched, 24 finite output pairs, no chassis commands, both containers exited. [Outcome](experiments/EXP_VLA_006/live-20261211T110906Z-6f2pftgu/outcome.md) | Closed. |
| EXP_SCAN_007, 11 Dec 2026 | One stationary scanner-only attempt with the operator beside limo003367, area clear and local stop in reach. | Zero scans. Driver exited during startup. [Run record](experiments/EXP_SCAN_007/live-20261211T111418Z-s_mrv93v/outcome.md) | Closed. |
| EXP_SCAN_008, 11 Dec 2026 | Explicit current approval and supervision on limo003367 for one stationary classroom-profile observation. | Passed. 52 fresh scans in five seconds. Driver reported stop and exited. [Live scan result](experiments/EXP_SCAN_008/live-20261211T112332Z-5rw73q2y/outcome.md) | Closed. |
| EXP_SCAN_009, 11 Dec 2026 | Operator confirmed readiness to the specific box-and-wall procedure and supplied tape intervals. | Completed once with 52 fresh scans. Landmark check inconclusive. [Scene check](experiments/EXP_SCAN_009/live-20261211T113520Z-2yzahwos/outcome.md) | Closed. |
| EXP_GUI_013, 11 Dec 2026 | Operator approved one current camera preview and confirmed supervision. | Frame visually inspected. Camera and viewer closed. [Result](experiments/EXP_GUI_013/live-20261211T120058Z-97_erodf/outcome.md) | Closed. |

The user's response was “I approve EXP_SENSOR_001 and am physically present and ready to supervise”. It applied only to the [frozen proposal](experiments/EXP_SENSOR_001/proposal.md). [Post-approval evidence](experiments/EXP_SENSOR_001/precheck-20261211T093752Z-3AqA4U/outcome.md)

EXP_SENSOR_001 produced zero physical samples. The user separately authorized the reviewed Git commit and its push only to origin/Mahmoud_Dev, with all five original reference files explicitly excluded.

EXP_SHADOW_014 used the standing stationary-work authorization above. Each run has its own timestamped scope, physical device ownership checks and closure record. The chassis controller was outside every component's device and network permissions. [Experiment procedure](experiments/EXP_SHADOW_014/proposal.md)

EXP_RGB_STREAM_016, EXP_TARGET_019 and EXP_STREAM_021 used the same standing stationary-work authorization. All were limited to their respective sensor and compute endpoints. The Nav2 tests, driver patch and private pseudo-terminal exercise lacked access to any robot actuator. [Commissioning report](phase_reports/stationary_commissioning.md)
