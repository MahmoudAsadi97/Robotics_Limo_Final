# LM-003520 stationary safety communication · 15 December 2026

Step 3 covers communication and driver configuration. All runs used the physical robot in its original position. The chassis stayed in its existing mode. The driver would switch the controller into commanded mode on startup, so the session checked its configuration and executable hash and opened the chassis UART read-only. No wheel commands, hardware simulations, virtual serial ports or Nav2 goals were sent.

## Repeat from the private checkout

```bash
cd /home/student/limo-compose.vT20m9hc/project
./limo.sh safety-check
```

This stationary diagnostic owns the cameras and scanner for about 25 seconds. Keep the touchscreen untouched during this command. A new log is saved in `~/.local/state/limo-nav` with the sensors, ROS processes, dashboard responses, controller summary, result and release checks. The command prints its exact log path. Run `./limo.sh logs` to see the last run.

Use `./limo.sh touch-check` separately to check actual panel contact. Tap a blank area once after the ready message and release. This check uses only the onboard screen in a network-disabled container. Any contact latches a software stop. Disconnect, unreadable state, lost events and delayed polling also latch a stop. The panel checker records contact state only. The physical emergency button is independent.

## Evidence and limits

- The panel check logged a real press and release with 38 stop messages. The stop stayed latched through release. See `20261215-173916-limo-d9297191ae21.log`.
- The isolated communication check receives live registered depth, camera intrinsics and LiDAR on one socket and actual timestamped controller feedback on a second. Only zero velocities, constant encoder counts and valid controller status permit updates of the stationary odom transform. The pose origin is local to this diagnostic. Moving odometry has not been measured.
- The private ROS graph uses domain 95 without a network or serial device. The touchscreen has read-only access. The only commanded input in this graph is an all-zero Twist. It exercises the real speed gate, velocity multiplexer, collision monitor, guard and watchdog endpoints. The gate receives actual dashboard HTTP requests for 50 and 80 mm/s. Stop must latch, return a zero applied limit, prevent further gate output and reject a subsequent speed request. The final zero and the gate acknowledgement can arrive in either order. The check compares their source timestamps and verifies a quiet interval.
- The monitor reported ACTIVE with both laser and low depth subscriptions. The velocity guard reported 0.10 m/s, 0.30 rad/s, 20 Hz and a timeout of 0.50 s. The watchdog reported a timeout of 0.50 s. The controller's reaction to actual command loss, obstacle intervention while moving, stopping time and stopping distance remain unmeasured.
- The private graph now starts services before feeding the sensor streams and waits for measured wheel transforms. It uses the same UDP transport as the supervised launcher. Earlier attempts caught delayed wheel transforms and a late depth cloud. The relay continues reading during shutdown to prevent a blocked image sender while waiting for the ROS processes to exit.

## Repeatability

Both consecutive runs finished with exit 0 and all devices released. The guard counts include timer-driven zeros at idle. The additional counts on the mux and monitor confirm messages along the entire zero-only route.

| Log under ~/.local/state/limo-nav | Wheel samples | Largest feedback gap | Scans | Low obstacle clouds | Mux zeros | Monitor zeros | Guard zeros |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `20261215-174604-limo-74063781a054.log` | 129 | 21.4 ms | 26 | 19 | 10 | 10 | 176 |
| `20261215-174632-limo-9962351dc5f5.log` | 130 | 22.9 ms | 24 | 20 | 11 | 11 | 123 |

## Live dashboard preflight

The supervised configuration uses a separate LM-003520 profile with the reviewed driver image, controller port, sensor domain and exclusive local touchscreen stop source. The live launcher still requires unit-specific stopping and calibration records. The drive process is excluded from all diagnostic commands. The legacy course launch permissions are unchanged.

The dashboard preflight uses domain 93. It checks the touchscreen heartbeat independently from the dashboard stop. The speed gate also checks heartbeat freshness during a supervised run. The dedicated contact test verified a physical tap. The separate link test checked a stop on source shutdown. Neither check measures physical braking.

An inference delay near frame 80 recurred in four real runs. A full memory collection during startup took about 216 ms. In the first run after that change the peak inference time after warmup dropped to 85 ms. Forwarding every frame increased load and coincided with a late LiDAR reading. The retained configuration limits the camera relay, processes the latest aligned frame, encodes the preview during inference and keeps the 250 ms veto.

The last live preflight was `20261215-174702-limo-9f5bbc8d9ab5.log`. All 10 one-second reports showed one fresh panel source and no missing transforms. All 100 turn checks stopped on LiDAR. Rear minimum returns ranged from 0.03 to 0.06 m across 279 scans. During the ten-second window, 10 of 469 camera checks found the most recent result older than 250 ms, with a peak of 267 ms. All 100 new inference results met the score threshold but none passed through to a mission depth point. A detection overlay alone cannot establish a navigation goal. The preflight returned exit 2 before driver startup.

The current blockers are rear clearance, camera freshness, measured command-loss stopping and absolute chassis-to-sensor calibration. The actual chassis driver, braking response and the mission are still unverified in motion. No physical movement was requested by these checks. All test devices were released.
