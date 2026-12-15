# Stationary multi-frame LeLaN, RGB and LiDAR on limo003367

One camera stream samples up to eight frames over 2.8 seconds. One scanner process collects five seconds of per-beam observations. The same warmed Jetson process runs the Stanford Mobiπ LeLaN checkpoint for each selected RGB frame and the cached prompt `chair`. A separate CPU detector processes sample 3 during streaming. The evaluator reports STOP and has no command publisher. All runs save timing, ranges, hashes and predictions. Pixels exist only in process memory and local pipes.

## Measured result on the robot

Eight successive sampled LeLaN decisions passed both timing checks in one 2.8-second camera stream. The decisions spanned **2.211 s**, or **3.165 sampled decisions/s** across seven intervals. The camera dequeued 76 buffers. It skipped one startup buffer, selected eight, skipped 59 within the sampling interval and skipped eight after reaching the cap. The scanner delivered 51 accepted scans. Its driver logged one checksum diagnostic. All four components exited successfully and both host ownership checks passed. [Physical run](live-20261211T123010Z-82q3cr1p/completion.json) · [Camera log](live-20261211T123010Z-82q3cr1p/camera.stderr) · [Scanner log](live-20261211T123010Z-82q3cr1p/scan.stderr)

| Sample | Camera sequence | Camera age at decision (ms) | Scan age upper bound (ms) | Scan minus camera time (ms) | First evaluation timely? |
|---:|---:|---:|---:|---:|---|
| 1 | 2 | 77.89 | 107.34 | −29.45 | Yes |
| 2 | 12 | 136.39 | 103.63 | +32.75 | After next scan |
| 3 | 22 | 101.72 | 102.84 | −1.11 | After next scan |
| 4 | 32 | 73.41 | 112.29 | −38.87 | Yes |
| 5 | 41 | 78.76 | 119.50 | −40.73 | Yes |
| 6 | 50 | 80.36 | 122.63 | −42.26 | Yes |
| 7 | 59 | 78.85 | 126.72 | −47.87 | Yes |
| 8 | 68 | 81.36 | 131.21 | −49.84 | Yes |

All eight distinct image digests matched their policy inputs. Each produced 24 finite velocity pairs. Every decision reported STOP with four vetoes. The target lacked independent verification, source authority and local stop state were unknown, and the requested turn extended into unobserved space. The detector returned on sample 3 at a frame age of 134.005 ms, **32.281 ms after** that sample's decision. It reported one right-edge candidate at score 0.256 and zero chairs at the preset 0.50 threshold. [Verified per-sample records](live-20261211T123010Z-82q3cr1p/verified.json) · [Detector output](live-20261211T123010Z-82q3cr1p/detector.json)

The cadence applies to eight deliberately sampled decisions in one stationary scene. The result leaves continuous operation over longer intervals, positive identification of the requested target and physical drive behavior open. Each sample's full decision history can be verified without hardware by running `python3 -B verify.py live-20261211T123010Z-82q3cr1p` from this experiment directory. [Offline verifier](verify.py)

## Acquisition and replay

The Dabai color endpoint uses 640 × 480 MJPEG at 30 Hz with four clean MMAP queue submissions. Selection skips the startup buffer, flagged errors, unavailable source clocks, source ages over 70 ms and source intervals below 300 ms since the last accepted sample. The JPEG decoder requires clean full-size entropy decoding, an end marker and permitted trailing padding. It records a SHA-256 digest of the decoded RGB8 bytes. The host checks that digest before handoff and checks the GPU worker's independent digest on receipt. Every dequeue has a reason in `camera.stderr`. [Camera selection](camera_packet.h) · [Pinned sources and assembled-code recipe](source.py)

The LiDAR uses the unchanged classroom profile and per-beam observer from the prior stationary work, with its own 021 claim and private namespace. The camera, scanner, GPU and CPU detector each run in a separate restricted container. The host records scan delivery timestamps in `delivery.json`, in the same order as `scan.json`. The first evaluation follows arrival of each prediction. When a matching scan has yet to arrive, only a new delivery can trigger another evaluation before the 250 ms budget expires. Each sample records its clock observations, available scan count and decision time for each evaluation. The 50 ms source-skew limit compares the kernel-reported camera buffer time with the first-ray ROS scan header using the measured host clock offset. Optical exposure and per-beam hardware synchronization remain uncalibrated. [Host runner](runner.py) · [Original evaluator](../EXP_SHADOW_014/evaluate.py)

The CPU detector receives the exact same RGB8 bytes as the policy for sample 3. Its result has a separate host receipt timestamp and remains a diagnostic. Measured frame age at detector receipt cannot establish target identity or command authority. The single camera lease remains open throughout the stream. Each physical run includes host ownership checks before and after the component lifetimes. [Detector](../EXP_TARGET_019/detect.py) · [Camera isolation](camera.sh)

The software rehearsal runs with `python3 -B PROJECT_RECOVERY/experiments/EXP_STREAM_021/runner.py fixture` from the private checkout. It links the native queue loop to simulated V4L2 operations, generates JPEGs in memory, retimes saved scan geometry and uses the real policy and CPU detector. It produced eight timely decisions. With the scanner device absent, the separate scanner rehearsal passed and returned zero scans. [Software rehearsal](fixture-20261211T122903Z-orpafpf0/completion.json) · [Scanner rehearsal](scanner-device-free/stdout.json)

A physical run uses the same invocation with `capture-approved` and verifies the local camera and scanner identities, device ownership, running controllers and three container image IDs before opening either sensor. The operating basis is the operator's standing authorization for stationary work. This procedure never sends a candidate to ROS or the chassis.
