# First-buffer observation on limo003367

At 20:09 on 11 December 2026 (Asia/Shanghai), the Dabai DC1 and Tmini Plus ran through separate sensor-only containers while a third, network-isolated process ran Stanford Mobiπ LeLaN on the Jetson. The camera, transfer and model input digests matched. For the prompt `chair`, the policy returned 24 finite velocity pairs. Its first predicted pair was +0.1174 m/s forward and −0.0141 rad/s yaw. The paired scan and image were both real. No target annotation was supplied. No command was published.

| Measurement | Observed |
|---|---:|
| Scans delivered across the five-second observation | 52 |
| Scans available at the decision | 17 |
| Nearest scan header minus camera buffer timestamp | +29.48 ms |
| Camera age upon first buffer dequeue | 264.12 ms |
| Policy inference, including image conversion and CUDA completion | 26.42 ms |
| Age of the model output at the decision | 1.89 ms |
| Age of the input frame at the decision | 414.36 ms |
| Paired scan age at the decision | 384.88 ms |

The 50 ms source-alignment check passed. The 250 ms input-age checks failed. The camera reported the start-of-exposure flag for buffer sequence 0. Its first buffer already exceeded the age limit upon dequeue. A newly returned model result can therefore refer to an expired observation. The evaluator returned STOP. It also recorded incomplete scan coverage for the requested turn and unavailable target, stop-state and drive-authority evidence.

Both sensor processes released their devices. The complete scan stream matched its live delivery sequence. The camera and scanner clocks were compared on the same Jetson boot. Correlation uses the V4L2 timestamp and the scan's first-ray header; optical synchronization and per-beam alignment were not measured. The frame itself was discarded.

[Live input bundle](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/89f9dfde08d44c5269a5422e093e33793ca34309/PROJECT_RECOVERY/experiments/EXP_SHADOW_014/live-20261211T120913Z-f3dsuns4/bundle.json) · [Decision](decision.json) · [Full scan stream](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/89f9dfde08d44c5269a5422e093e33793ca34309/PROJECT_RECOVERY/experiments/EXP_SHADOW_014/live-20261211T120913Z-f3dsuns4/scan.json) · [Completion](completion.json) · [Host release checks](postcheck.json)

The original evaluator and orchestrator used by this run are preserved under [source-at-run](source-at-run/). The later evaluator adds an explicit mode/experiment provenance field. Replay with it reproduces all original report fields. The [verifier](../verify.py) checks this equivalence and validates the input hashes, clock ordering, scan stream and command count.

The scan observer received 52 messages at 10.22 Hz. The SDK log contained 6 checksum-error lines. The observer reported 0 invalid timestamps and 0 stale scan messages at their callbacks.
