# EXP_REARM_015 · Stamped intent across an explicit rearm

A delayed, nonzero result from the installed Nav2 Collision Monitor and a queued request generated before rearm both produced zero when delivered after rearm. The subsequent fresh request passed at 0.10 m/s. All eleven cases passed in a device-free ROS 2 DDS replay on the Jetson. The monitor exited with status zero. [Recorded cases and endpoint ownership](attempt-1/result.json) · [Monitor log](attempt-1/monitor.log)

## What the replay exercised

The fixture used the pinned classroom image, its installed Nav2 collision monitor and the published team collision configuration at `31eccdd`. It set the private monitor’s `enable_stamped_cmd_vel` parameter to true and remapped both velocity topics. A test source produced stamped synthetic requests. The guard submitted accepted requests to the monitor. A relay could deliver, duplicate, or hold the real monitor response before it reached the guard’s final filter. The software recorder was the only subscriber on the final topic. Every tested velocity remained inside a private network namespace with no robot devices. The scan geometry and beam values came from EXP_SCAN_009. The fixture generated new timestamps for replay and injected the documented slowdown, stop and invalid-range stimuli. [DDS harness](replay.py) · [Parent obstacle replay](../EXP_STOP_DDS_011/procedure.md)

| Stimulus | Observed final speed |
|---|---:|
| New 0.10 m/s intent on a clear scan | 0.10 m/s |
| Seven central rays at 0.43 m | 0.04 m/s |
| Seven central rays at 0.20 m | 0 m/s |
| Positive monitor result held during a scan fault, delivered after rearm | 0 m/s |
| Intent generated before rearm, first delivered after rearm | 0 m/s |
| Fresh intent after explicit rearm | 0.10 m/s |
| Duplicate monitor result, replayed intent, or future-dated intent | 0 m/s in all three cases |
| Fresh intent after those rejections | 0.10 m/s |
| Fresh intent after command silence | 0.10 m/s |

The first post-rearm fresh request was generated 166.7 ms after the held result’s original stamp and 87.1 ms after the queued intent’s original stamp. Both rejections had already been recorded by then, inside the 250 ms maximum age. At the end of one positive request, scans continued while command generation paused. The recorder received seven explicit zero messages and no positive messages in a 0.403 s window. This observation window includes the command’s remaining valid lifetime. [Raw output](attempt-1/result.json)

## Release conditions

The guard accepts an intent only while the previous scan-quality criteria and explicit arm are valid. The source stamp must be strictly newer than the last arm, strictly newer than the last accepted intent, and within the age bound. Rearming discards any pending response. Each monitor response must echo exactly the outstanding source stamp. A response authorizes at most one final output, with original source age and local monotonic elapsed time checked again. The monitor may reduce individual axes or stop. A sign reversal, increased magnitude, missing association or malformed vector produces zero. Each intent expires on its own deadline while scan updates continue. The fixture runs the deadline check on a 25 ms steady-clock timer. [Stamped guard](../../../code/edge_deploy/stamped_scan_interlock.py) · [Scan-quality core](../../../code/edge_deploy/scan_interlock.py) · [Original unstamped replay](../EXP_STOP_INTERLOCK_012/procedure.md)

The source must bind its timestamp to the original intent or observation. A producer that gives old data a new timestamp can defeat this check. The team’s published mux and classroom base use plain Twist by default. Their compatibility with the stamped path, live writer authentication, and behavior after guard process loss remain open. The fixture measured software output only. Wheel response, firmware timeout and braking require separate evidence.

## Reproduction

Run these commands from the private project checkout on a Jetson that already has the pinned image and team Git object. The first command runs five pure-Python regressions. The second runs the isolated DDS fixture and writes its JSON result to standard output.

```bash
python3 -B -m unittest discover -s code/edge_deploy -p test_stamped_scan_interlock.py -v
bash PROJECT_RECOVERY/experiments/EXP_REARM_015/run.sh
```

The wrapper uses a private network and IPC namespace, a nonroot identity, a read-only filesystem, a temporary parameter file and read-only mounts. The startup check verifies the monitor binary, team YAML, scan archive, network interface, device list and capability restrictions before launching ROS. The output includes hashes of the loaded guard and replay sources. The recorded result SHA-256 is `d4cd99178126c2d0b00b1f65334ad9379c786db28441c7c7ad75258e3c9de40b`. [Runner](run.sh) · [Targeted tests](../../../code/edge_deploy/test_stamped_scan_interlock.py)
