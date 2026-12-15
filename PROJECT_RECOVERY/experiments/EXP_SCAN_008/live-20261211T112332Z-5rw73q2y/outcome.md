# EXP_SCAN_008 · Live stationary Tmini Plus check

**Passed on limo003367, 11 December 2026 at 19:23 Asia/Shanghai.** The observer received 52 fresh LaserScan messages during a five-second window. The device identified itself as a YDLIDAR Tmini Plus, model 151, firmware 1.2 and hardware revision 1. The classroom profile used SDK 1.2.20 at 230400 baud. The earlier generic-profile attempt delivered zero scans. The SDK and several settings changed together.

| Measured quantity | Result |
|---|---:|
| Average receipt rate | 10.21 Hz |
| Maximum receipt gap, including window edges | 101.22 ms |
| Scan age, minimum / median / maximum | 13.37 / 100.35 / 101.95 ms |
| Angular coverage in laser_link | −110° to +110°, 263 beams per scan |
| Finite in-range returns per scan, minimum / median / maximum | 92 / 161 / 177 |
| Finite in-range returns over five seconds | 8,398 of 13,676 beam slots |
| Invalid messages, future timestamps or regressing timestamps | 0 |
| Wheel commands from the experiment | 0 |

All 52 messages came from the expected private topic and frame, with consistent angular bounds and increasing source timestamps. The reported sensor range limits were 0.03–12 m. The recorder retained descriptors and counts. Object distances, distance accuracy and chassis-relative obstacle coverage were outside the measurement.

**Startup diagnostics.** The SDK logged six checksum-error lines in the same one-second interval as the first received scan. One pair of lines is identical. The driver also reported adjusting intensity decoding to 0, 16 and then 8 bits. No later checksum-error lines appeared during this run. The available diagnostics do not identify how many distinct packets were lost. The five-second stream passed the preregistered checks; longer-duration integrity and braking remain unverified.

**Teardown.** The driver accepted SIGINT, reported that the LiDAR had stopped and exited with code 0. The whole wrapper took 12.49 s. The postcheck found zero running containers and no device owners visible to the operator. The scanner serial endpoint was the only physical device exposed. This one-attempt authorization is closed.

[Verified summary](summary.json) · [Per-scan descriptors and graph](result.json) · [Driver and SDK log](stderr.txt) · [Teardown checks](completion.json) · [Host configuration and hashes](host-precheck.json) · [Approval](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/89f9dfde08d44c5269a5422e093e33793ca34309/PROJECT_RECOVERY/experiments/EXP_SCAN_008/live-20261211T112332Z-5rw73q2y/approval.json) · [Frozen proposal](../proposal.md)
