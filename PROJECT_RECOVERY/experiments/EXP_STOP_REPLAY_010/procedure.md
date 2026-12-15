# Phase 2 · LeLaN and LiDAR stop decisions in offline replay

This replay takes the 52 measured scans from EXP_SCAN_009 and the actual LeLaN horizon for “chair” from EXP_VLA_006. The camera receipt preceded the first LiDAR stamp by 24 min 40.45 s. The camera exposure timestamp, active command ownership and operator stop state were not recorded for this pairing. The two recordings cannot describe a single navigation decision.

| Case on the recorded scans | Decisions | Explanation |
|---|---:|---|
| Available inputs only | 52 stops | The independent emergency-stop state is unknown. |
| Assume command ownership and inactive emergency stop | 52 stops | Source timing is missing. Using camera receipt as a proxy still gives a stale observation. |
| Artificially align observations and assume a unique chair | 52 stops | The stored first action requests a turn. The replay rule requires coverage through its full sweep. |
| Same constructed inputs, first yaw replaced with zero | 52 stops | Each scan has at least one observation gap exceeding the configured limit in the forward sector. |

Each row was scored independently, except for the explicit latch test. The tests use the original replay settings. A stop on missing angular coverage does not identify a nearby object. In a separate fully synthetic clear scene, a straight request passed. Injecting a 0.25 m obstacle stopped it, and replacing that obstacle with clear data kept the stop latched. Starting a new case with clear data allowed the request again. Another control withheld a scan for 300 ms and stopped. A generated 0.50 m obstacle reduced a 0.08 m/s request to 0.032 m/s. These are software fixtures and experimental thresholds. No braking distance or target identity was inferred.

From the checkout, the command below generates a deterministic JSON report. Source digests, exact timestamps, all cases and trial assumptions are recorded in the output.

```bash
python3 -B PROJECT_RECOVERY/experiments/EXP_STOP_REPLAY_010/replay.py
```

[Replay and assertions](replay.py) · [Decisions and provenance](results.json) · [LiDAR source](../EXP_SCAN_009/live-20261211T113520Z-2yzahwos/outcome.md) · [LeLaN source](../EXP_VLA_006/live-20261211T110906Z-6f2pftgu/outcome.md)
