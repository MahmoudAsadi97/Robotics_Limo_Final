# Integrated LM-003520 preflight, 15 December 2026

Standing authorization for each bounded stationary check. Private Mahmoud_Dev checkout. Run ./limo.sh live-check --target "black box" on the idle unit. Preflight checks exclusive ownership and identities, feedback for five seconds on a read-only UART, the touchscreen stop publisher on the reserved ROS domain, camera, wheel rest, mount transforms, full LiDAR and on-device inference for 10 seconds after first fresh result. 150 second sensor limit. The live-check command never imports the driver supervisor. No ROS base process, velocity publisher, simulated data or chassis commands. Stop for ownership conflict, nonzero feedback, faults or sensor failure, inspect logs and verify device release. No authorization for physical motion implied. No GitHub publication.

## Results

All runs used LM-003520 and the locally pinned camera, LiDAR and NanoOWL containers. The target was "black box". All failed before motor access with exit 2. See [the measurements](result.txt) in time order. Each row counts raw turn vetoes and forward sector gap events over the ten seconds following the first fresh inference. The age is the oldest RGB or depth exposure in the most recently published result at each poll. The polling and image counts differ.

1. Initial launcher and inference pipeline.
2. Forwarding at approximately 15 Hz produced more delayed results. A faster sender can outrun inference.
3. Selected on capture timestamps with a maximum RGB and depth difference of 20 ms. Skipped the cold-start backlog.
4. Used the live read-only frame buffer. Its private host file has one writer. Each reply must match the capture stamp and image digest. The maximum polled age in this run was 272 ms.
5. Tried alternating two and three frames between sends for 12 Hz. A separate software check overlapped this capture.
6. Repeated 12 Hz without a parallel software check. The maximum age reached 505 ms. Rejected that configuration.
7. Restored the capture interval of at least 80 ms, normally one of three camera frames, retaining the read-only buffer. This is the deployed configuration. The 250 ms maximum age is unchanged. The final run exceeded this limit in 12 of 469 polls and peaked at 272 ms. The camera driver again logged property 2035 during setup, then streamed. The cause of the timing spikes is unresolved.

All sessions checked wheel feedback without a drive publisher. Serial identities matched. The last three launches checked the exact driver serials during the running preflight. There were no missing sensor transforms in the sampled mount reports. The touchscreen heartbeat had one expected publisher. The transform agreement is relative to the nominal LiDAR mount. Neither absolute body calibration nor loss-of-command stopping time and distance was established. Short rear returns and gaps persisted. The previous [search map result](../EXP_SEARCH_MAP_060/procedure.md) also requires observed free space around the start. Raw safety checks remain unchanged. No approach, return, obstacle avoidance under motion or physical stop was verified.

## Local code and handoff

The physical launcher now configures the same sensor transform source in both modes. The live path checks the reviewed mount digest and serial numbers, rechecks commissioning at handoff, and checks the robot and stop identity in the physical process. It distinguishes a verified return without a target from a stack failure. No commissioning entry was added. These drive-capable changes have only been inspected and import-checked. Sixteen selection, launch and profile unit checks passed. The command dispatch test intercepted the launch before spawning a process. The Jazzy runtime import test had no devices or network. No automatic retries. No GitHub publication.

Before a driving trial, resolve exterior coverage and map clearance, establish the sensor poses relative to the chassis, measure stopping under command loss and validate camera freshness under load. A future live session requires attended local approval after a clear preflight. Keep the hardware evidence local. The log paths in evidence.sha256 are private to the robot. Software fingerprints are for the retained tree, not the rejected timing variants.

## Verify the saved evidence

From the private checkout run

```bash
d=PROJECT_RECOVERY/experiments/EXP_PREFLIGHT_061
sha256sum --quiet -c "$d/evidence.sha256"
python3 -B "$d/verify.py" ~/.local/state/limo-nav/20261215-{185237,185428,185639,185830,190148,190301,190441}-*.log | diff - "$d/result.txt"
```
