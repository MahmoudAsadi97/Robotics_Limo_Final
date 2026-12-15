# EXP_STOP_INTERLOCK_012 · Downstream scan-quality stop on private ROS 2 DDS

The candidate interlock sits between the installed Nav2 Collision Monitor and the final velocity topic. The replay uses the same recorded scans, Nav2 binary, team YAML, synthetic static transforms and 0.10 m/s forward requests as [EXP_STOP_DDS_011](../EXP_STOP_DDS_011/procedure.md). The launch remaps the monitor's output from `/cmd_vel` to `/monitor_cmd`. The interlock is the only publisher on `/cmd_vel`. This arrangement exists solely in the device-free test container.

**The final software replay passed on December 11, 2026.** On fresh all-NaN scans the monitor kept issuing 0.10 m/s, while the interlock delivered zero on all 66 settled final messages. The first final zero arrived 2.192 ms after the first invalid scan. These are elapsed times on the Jetson for this replay, measured from publication of the faulty input to receipt of the final Twist by the harness. They exclude hardware braking.

| Stimulus | Settled raw monitor output | Settled final output | First final zero after stimulus |
|---|---|---|---:|
| 52 original scans, fresh and armed | 97 × 0.10 m/s | 97 × 0.10 m/s | — |
| Seven central rays at 0.43 m | 19 × 0.04 m/s | 19 × 0.04 m/s | — |
| Seven central rays at 0.20 m | 19 × zero | 19 × zero | — |
| Fresh scans with all 263 ranges NaN | 19 × 0.10 m/s | 66 × zero | 2.192 ms |
| Freshly received scans stamped 2 s old | 13 × zero | 45 × zero | 2.483 ms |
| Scan publication ceased, commands continued | 12 × zero | 36 × zero | 270.226 ms after last scan |
| Both scans and command requests ceased | 0 messages | 30 × zero | 250.506 ms after last scan |

During each of three fresh-data recovery phases, the monitor produced 13 settled forward Twist messages. The interlock maintained zero until rearmed, then passed all 13 settled forward commands in each release phase. Rearm attempts at startup without a scan and during invalid, stale and missing data were rejected. Sixteen endpoint checks matched the table below. During total input silence, the interlock explicitly reported a watchdog transition; the zero commands continued even with no incoming Twist. Both processes exited with status zero. [Final timestamps, intermediate/final Twist messages, states and graph](attempt-2/result.json) · [Final monitor log](attempt-2/monitor.log)

The final test used scan interlock SHA-256 `c7544dee67cff0057d23a97a08afba63338a6fec4aecad78b06d7b1a7ae255f8`. The output file's SHA-256 is `e30debb25a95c44ee64df74ca0ba08ea53ba92ed780394908844c8da236d7827`. The initial trial is retained under `attempt-1`; it exercised a preceding revision and omitted the final silent-input phase. [Initial trial](attempt-1/result.json)

The adapter consumes `/scan` and every raw monitor Twist. It requires fresh scans in `laser_link` and at least one usable ray in the configured front sector. A rejected scan immediately publishes a six-component zero. A 25 ms steady-clock timer checks for loss even in complete input silence. It publishes zeros while inhibited. Each raw Twist also undergoes the same freshness and latch checks before forwarding. The candidate age limit is 250 ms. Clearing a fault requires both a subsequent accepted scan and a deliberate rearm service call. The service publishes status and stores no motion request. [Pure interlock](../../../code/edge_deploy/scan_interlock.py) · [ROS adapter](interlock_node.py)

The harness checks the publishers and subscribers for the four listed topics at startup and after every phase. It records both raw and final Twist receipts, lifecycle state, monitor-selected polygon, trigger for each interlock state change, and every explicit rearm result. A single-threaded executor serializes scan, Twist, timer and rearm callbacks inside the guard.

| Private topic | Sole publisher | Subscribers |
|---|---|---|
| `/scan` | Synthetic replay of 009 data | Nav2 monitor and interlock |
| `/cmd_vel_mux` | Replay fixture | Nav2 monitor |
| `/monitor_cmd` | Nav2 monitor | Interlock and recording fixture |
| `/cmd_vel` | Scan-quality interlock | Recording fixture |

After startup, all-invalid scans, two-second stale stamps, and full scan loss, the harness separately tests fresh-data recovery and an explicit rearm request. The synthetic input continues during inhibited stages so explicit zeros can be distinguished from absence of output. A final trial with both scans and input Twists withheld tests whether the adapter's independent timer still publishes zeros.

A plain ROS Twist has no generation timestamp. A forwarded receipt after rearm establishes its arrival at the guard after rearm. The original intent could have been generated earlier. The model's governor, the team's mux/locks, downstream actuator timeout, stop authority under process death, wheel response and braking distance require further integration. Scan validity by itself establishes neither free space nor obstacle detection throughout the footprint.

Run the following from the private checkout with the pinned local image and an existing checkout of the team commit. The wrapper invokes plain runc with private PID/IPC, network none, read-only root, no capabilities, a nonroot operator, no additional devices and read-only mounts. Both processes check their container and input identity before initialization. All command publishers and subscribers run inside the private ROS domain. [Wrapper](run.sh) · [Stimuli, endpoint checks and scoring](replay.py)

```bash
bash PROJECT_RECOVERY/experiments/EXP_STOP_INTERLOCK_012/run.sh /home/student/limo_nav
```
