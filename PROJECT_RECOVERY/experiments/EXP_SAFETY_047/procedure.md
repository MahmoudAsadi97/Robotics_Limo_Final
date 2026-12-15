# Guard, watchdog and collision monitor · 14 December 2026

Mahmoud requested the remaining safety checks. Codex used the standing stationary authorization on limo003520 from 5bb7947. The preceding supervised attempt was cancelled before activation. Its domain 93 query found no verified guard route or collision monitor. No motion approval carried forward.

From the repository root run `bash testing/integration/test_safety_stack.sh "$HOME/limo-map-params.JROG26XV"`. This uses the [038 overlay](../EXP_MAPPING_038/procedure.md) and [045 fixture](../EXP_FEEDBACK_045/procedure.md). The installed safety launch, mux, watchdog, lifecycle monitor, guard, fused odometry and driver run on domain 96 in one network-disabled container with no host devices. Synthetic scan and velocity inputs exercise a private serial device. This neither starts nor certifies the physical domain 93 stack.

The [fixture](../../../testing/integration/safety_check.py) checks active lifecycle state, named publishers, the 0.10 m/s clamp on a 0.18 m/s input, zero on the mux and serial output following silence, and sustained zero for 0.6 s under continued demand with a synthetic obstacle at 0.25 m. Timings include ROS scheduling. No physical braking or sensor performance is inferred.

Two discovery attempts timed out because the intervention logger also subscribes to the input. The fixture now checks both named listeners. A first successful functional run crashed the monitor on simultaneous shutdown. The test now waits for transforms, deactivates the monitor before teardown and requires its clean exit. The stock Python logger and watchdog report SIGINT on ROS shutdown. Complete logs stay in the local report directory. Physical commissioning still requires the unit-specific guarded path, downstream stopping verification and fresh supervised approval under the [protocol](../../SAFETY_PROTOCOL.md).

One intermediate run also missed the watchdog zero after a brief initial command. The revised test checks the monitor and watchdog subscriptions, then exercises two seconds of sustained commands before loss. Short-burst coverage remains unverified. A software watchdog response cannot establish downstream controller behavior if the host fails.

[Two final runs](results.jsonl) observed zero after 0.561 s and 0.555 s from stopping the stream. Each saw 12 consecutive zero packets during continued obstacle demand and clean monitor exit.
