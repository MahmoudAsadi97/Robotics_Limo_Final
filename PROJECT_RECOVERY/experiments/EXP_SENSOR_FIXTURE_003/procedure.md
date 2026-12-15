# Stationary observer software rehearsal

This is a software integration exercise for the proposed sensor run. An unprivileged Jazzy container publishes generated RGB, 16-bit depth and three-beam scan messages to three fixture-only DDS topics at nominal 10 Hz. The repository observer subscribes for 20 seconds, validates timestamps, geometry, payload shape, frame continuity and receive gaps, and analyzes its saved descriptors. The previous recorder fixture tested MCAP recording. This one exercises the observer itself.

The launcher uses the pinned school Jazzy image and stock ROS installation with private IPC, loopback-only networking, domain 92, plain runc, no capabilities, no device passthrough and no hardware drivers. It mounts just the fixture and observer source read-only. The Python harness checks its isolation and supplies a synthetic test value to the observer's mandatory approval argument. No physical approval is claimed. The camera images contain generated zero bytes. Scan beams are fixed at one, two and three metres. A whole-scan sector is used.

Run the fixture from the private checkout. The command writes JSON, including synthetic per-message descriptors, to stdout. Each stream has a distinct frame ID and the RGB/depth descriptors must agree with the input dimensions and encodings. Each scan must have three valid returns. Agreement with the observer on the held descriptors checks the data path. These assertions and timing results do not measure sensor hardware.

```bash
bash PROJECT_RECOVERY/experiments/EXP_SENSOR_FIXTURE_003/run.sh
```

[Observer](../../scripts/sensor_health.py) · [Fixture](fixture.py) · [Launcher](run.sh) · [Private raw output directory](artifact-location.txt)

**Original observer.** In 20.016 s the observer accepted 198 generated RGB images, 197 depth images and 197 scans (592 messages). The largest gap across all streams including both time-window edges was 0.172 s and the oldest observation was 0.0032 s. Independent calculations from the captured descriptors confirmed the per-stream gaps, age extrema and strictly increasing source timestamps. No invalid payloads or frames were recorded. The pinned image warned that the localhost-only variable is deprecated and honored it. [Observer summary](result.json) · [Runtime warnings](stderr.txt)


## Deadline regression and corrected run

The first observer reported a successful software run, but inspection of every receipt against start + 20 seconds found one RGB message 15.295 ms outside that window. Its metadata used the later loop-completion time. The exact observer at that point can be recovered with `git show 2c283be:PROJECT_RECOVERY/scripts/sensor_health.py`; its SHA-256 agrees with the first raw run. Preserving that first result exposes the false positive.

The corrected observer bounds the executor wait by the remaining interval, rejects callbacks arriving at or after the deadline, and computes the receive window up to the deadline, with a separate capture-loop completion timestamp. The check for a stream gap uses the same bounded interval. A fault from a message received before expiry remains visible even if dispatch finishes after expiry. Earlier capture metadata remains readable by the analyzer.

With the same isolated fixture, run 2 accepted 197 samples from each of RGB, depth and scan, **591 generated samples in a 20.000000000-second observation window**. The executor loop finished 0.344038 ms after that interval. None of the 591 receipt times was at or beyond the deadline. The regression test also dispatches samples 1 ms early, exactly at the deadline, and 2 ms late; a separate case verifies preservation of an earlier invalid frame. [Run 2 report](run2-result.json) · [Raw-file checksums and signed per-stream boundary offsets](deadline-comparison.json) · [Regression suite](run2-tests.txt)
