# Stationary chassis feedback · 14 December 2026

Mahmoud ran the [045 receiver](../EXP_FEEDBACK_045/procedure.md) on LM-003520 at 7f8ce6d using the five-second --listen option on /dev/ttyTHS0. Codex reviewed the operator's report and local decoded packets for Person B under the standing stationary authorization. No actuator command was requested. The user did not independently report the physical support configuration. The port had no visible owner after the test.

Run `python3 -B measure.py ~/limo-feedback-z_z45sf8` here to reproduce [measurements](results.json). The [receiver summary](summary.json) recorded no checksum failures. The decoded log omits wire checksums. The course limo_protocol.h maps mode zero to four-wheel differential. The system-state layout in limo_driver.cpp gives 12.6 V and zero reported error in all ten status packets. Motion and wheel messages averaged 49.95 Hz. Velocity remained zero, wheel counts unchanged and the three IMU streams each averaged 99.899 Hz. The maximum motion update gap was 20.914 ms.

This establishes stationary reception only. Verify downstream command-loss stopping with the lab and the guarded ROS route before an approved supervised motion trial. Neither wheel distance calibration nor braking was measured.
