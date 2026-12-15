# Stationary viewer timer · 14 December 2026

Mahmoud requested a ten-second test after model load. He had started a 300-second hallway run from 78a2c64 on limo003520. Codex verified the process, command, working directory, model handshake and elapsed time before sending SIGINT to the viewer after more than ten seconds of results. Its normal cleanup completed with no reported errors and the sensor release check passed. The previous run was longer than ten seconds. Raw logs remain local.

Codex implemented the timer for Person B in a separate Mahmoud_Dev checkout based on 78a2c64. With the box already in view, use the [stationary sensor setup](../EXP_HALLWAY_032/procedure.md) and run from this updated branch.

```bash
bash testing/integration/hallway.sh --hallway --target 'black box'
```

Open the forwarded port 8767 while the model loads. The [viewer](../../../testing/integration/hallway.py) defaults to ten seconds on the monotonic clock from the NanoOWL ready handshake. Explicit `--seconds 10` works too. Time to first inference counts toward the ten seconds. Changing the query or freezing the display does not extend it. The startup deadline is 120 seconds and the worker handshake still has its own 85-second timeout. The sensor subprocess backstop includes startup and cleanup. The viewer initiates shutdown at the end of the window. Wait for release before restarting. No navigation starts. Explicit 60–600 second sessions retain their launch-based limits.

## Rehearsal

Under [stationary authorization](../../TEST_APPROVALS.md) the [test harness](rehearse.py) replaced the sensor setup with synthetic black RGB frames on port 18783. It used the real isolated [NanoOWL worker](../../../testing/integration/box_gpu.sh) with no ROS graph or hardware drivers. This harness exercises the hallway CLI, so its local session mode says hallway. The test data are synthetic. Engine SHA-256 b88716868d4f844a212f624918411236cbceb55ad6af5ff882ff468c0bce9bc6 and model revision cbc355fb364588351c5d51c7f74465e8e7ec6f72 match 034. The TensorRT portability warning persists.

The [timing record](timer.json) shows 18.409 s to readiness, then 10.0004 s to cleanup initiation. The state endpoint showed loading followed by 10 through 0. The worker exited successfully. [51 tests](tests.txt) passed. This measures a single rehearsal. Hardware teardown time is separate and the new timer has yet to run on physical camera data.

```bash
source /opt/ros/foxy/setup.bash
OPENBLAS_NUM_THREADS=1 python3 -B PROJECT_RECOVERY/experiments/EXP_TIMER_036/rehearse.py
cd testing/integration
python3 -B -m unittest discover
```
