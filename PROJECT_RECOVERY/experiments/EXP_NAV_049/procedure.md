# EXP_NAV_049 · Integrated sensing and navigation · 14 December 2026

Mahmoud, Person B, with Codex assistance. LM-003520 on Mahmoud_Dev, base e0a5cb9 plus the changes in this record. The operator reported a wall on the left, a box on the right, no box in the earlier camera view and no measured downstream stop time. No motion approval was requested or exercised. Standing authorization covers bounded sensor-only runs. The previous physical command-loss question remains open.

## Reproduce

From /home/student/limo-compose.vT20m9hc/project on the Jetson, use [the Compose setup](../EXP_COMPOSE_048/procedure.md) and the EXP_MAPPING_038 overlay. Each command runs separately. Forward loopback port 8767 over SSH for the dashboard. Tests here used --port 18789. The launcher prints the private consolidated log path. Logs, images, UART feedback, models and binaries remain local.

```bash
./limo.sh mapping --target "black box" --seconds 65
./limo.sh navigation-test --target "black box" --layout room
./limo.sh navigation-test --target "black box" --layout corner
./limo.sh rehearse --target "black box" --layout partition
```

The first command is stationary. The next two use installed Jazzy servers, generated range scans, idealized wheel and IMU feedback and synthetic optical target sightings. The last uses simulated action servers. Neither simulator tests physical braking or object recognition. No command in this procedure drives a robot.

## Physical data path

The launcher verifies host, branch, device identities, idle services and ownership. The existing camera, scanner and GPU use the EXP_COMPOSE_048 checks. The host opens /dev/ttyTHS0 read-only, with echo and software flow control off during reception. It restores the serial settings on exit. Only validated incoming sensor packets are forwarded to a private pseudo-terminal. The installed base driver writes solely to that virtual port. The host receives only display telemetry from the navigation process. Inspection during the first run confirmed the read-only access flags and no devices or network on that container.

The domain 98 container runs the prepared base and guard, safety processes, gyro fusion, SLAM Toolbox, live occupancy updates, Nav2 and the forward speed gate. Domain 94 supplies real sensor data through local sockets. No stored map is loaded. Target optical points use registered depth. The last diagnostic includes depth obstacle processing and nominal sensor poses from the pinned image's limo_four_diff.xacro with optical axes. These are uncalibrated. The passive process never sends an action goal, never supplies a speed permit and never creates a local stop heartbeat.

The overlay SHA256 values are 263985032685125169e7032ec9b95f63d2ef9881a3a4382e8ff8ea905feb10bb for guard.yaml and 956cff207aa2e5c94214bd9a8a103f20e47d370722f3a67d65aae09f50d8fb32 for nav2.yaml. Image IDs are pinned in compose_service.sh.

## Integration findings

Jazzy exposed one publisher for each behavior plugin. Limit the list to Spin and Wait used by the course tree and require both plus the controller. Allow 18 seconds for progress checks at 0.30 rad/s. A bounded callback drain and cached scan evaluation address TF backlog without increasing the 250 ms freshness limit. Stops and scan faults latch on receipt. Sweep turns now compensate for the previous measured yaw error.

The speed gate sits between the smoother and mux. A separate process accepts fresh limits of 50–100 mm/s, starts closed, prohibits reverse and lateral output and latches on a stop, invalid input or expired 200 ms lease. The mission monitors acknowledgements. The independent stock guard, watchdog and collision monitor remain downstream. The simulated dashboard uses a private session directory separate from physical supervision.

## Results and limitations

- Initial integrated trials exposed the extra publishers and the TF timing issue. The first regular room return after those fixes traveled 0.918 m with 0.077 m ideal home error. With the new gate, peak speed fell to 80 mm/s and the next return error was 0.076 m.
- In the separate room interruption test limo-bf5c8c4b0326, HTTP changed the forward limit from 80 to 60, 90 and 50 mm/s. The gate reported each change. During approach at 50 mm/s a dashboard stop yielded an acknowledged Nav2 cancellation, mux intervention and a failed session as intended. A partition fixture separately verified stop during spin and no further goals on a close scan.
- The first corner trial failed the pose tolerance on the fourth turn. Correcting the relative yaw command allowed a second test to reach the target. During that return a stale observation stopped the mission while a separate fixture was running. No automatic resumption occurred. This timing sensitivity matters under load.
- The isolated corner run limo-e33fb137ccad completed with limit acknowledgements enabled. Actual Nav2 planned using a new SLAM grid based on generated scans. A wall blocked line of sight from home. After a sweep, an exploration goal near (1.26, −0.03) m led to another sweep, detection and approach. The estimated target distance at arrival was 0.724 m. The controller reported a progress error on return and its behavior tree retried. The mission returned via the saved viewpoint in 155 s including the initial check. Total ideal travel was 3.920 m, peak 80 mm/s, map pose error 0.068 m and ideal home error 0.057 m. The fixture does not model slip, physical braking, real image noise or a target collision volume. The viewer reported socket disconnection on container teardown. The stock watchdog and logger print KeyboardInterrupt at launch teardown.
- Stationary lidar run limo-c8a9df9ff31e saw 511 distance vetoes and one coverage gap in 512 scans. This policy checks all directions before a turn. In run limo-68c28cf4216d the −170° bin had a return at or below 65 mm on 544 of 546 scans. Even with the reported left wall and right box these readings cannot be attributed reliably. No self-filter, mask or reduced clearance has been applied.
- The first stationary mapping trial obtained 23 grids. The receiver counted unused shutdown allowance as a three-second feedback gap and the release check ran before V4L2 reappeared. We use the actual capture duration and wait for device restoration. The second trial produced 24 grids and 247 observations, with one invalid serial packet. The third included depth obstacles, yielded 55 grids, 153 low obstacle clouds and two invalid packets. The calibration warning also incorrectly counted as a missing software component. Separate the stream check from physical readiness, retain the calibration warning, and run receive-only serial capture on a dedicated process and socket. Raw frames and hardware logs remain local.
- The fourth run limo-34a13f86d0b7 produced 50 grids, 157 depth clouds and 237 observations. Eight invalid UART packets caused a failure. After staggering startup so the GPU was ready for two seconds before the navigation launch, limo-df3cb135d0b0 produced 29 grids, 84 depth clouds and 218 observations with no invalid UART packets and a maximum 41.3 ms motion feedback gap. The dashboard recorded two disconnects on shutdown. Signal closure before unwinding the mapping callbacks.
- Final 65 s stationary trial limo-f5fa802dc27f exited successfully. The viewer received 559 scans and processed 262 detector frames. The navigation process received 349 scans, 1,477 odometry samples, 32 grids, 91 depth clouds and 223 observations including frames without a detection. The driver produced 611 zero commands on the private virtual serial port. No command went to the robot. Over 34.06 s of passive UART capture the maximum motion feedback gap was 25.3 ms, with no invalid packets, no error code and constant wheel counters. Camera property 2035 and a LiDAR checksum warning recurred. The devices were released and idle checks passed.
- The rear minimum was 30–58 mm across all 559 scans, and 533 also had a right-side return in the 400 mm turn exclusion zone. All 559 scans vetoed a turn. The last scan age in the [compact results](results.jsonl) is recorded after teardown. The combined local log is ~/.local/state/limo-nav/20261214-214432-limo-f5fa802dc27f.log. The full integration suite passed 75 tests with the host Foxy environment.

## Before any physical mission

The sensing experiment established simultaneous availability of the software graph and real sensor feeds. Physical readiness stayed false. The passive setup deliberately has no local stop heartbeat. The lab needs to identify the rear returns, check all-around clearance and sensor mounting transforms, provide a verified local stop signal, and measure how this chassis stops on loss of host commands. Resolve intermittent RGB-D timing failures before relying on live perception. Review the real command path separately and follow the [physical procedure](../../SAFETY_PROTOCOL.md) for a specific attended trial. No physical start, speed adjustment, obstacle avoidance, approach or return has been verified.
