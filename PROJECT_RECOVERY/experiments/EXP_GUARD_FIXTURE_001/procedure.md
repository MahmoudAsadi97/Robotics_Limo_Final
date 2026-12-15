# EXP_GUARD_FIXTURE_001 · Installed velocity guard under input loss and process loss

The installed classroom image's existing ROS 2 guard emitted its first zero **0.50546 s** after the fixture's last synthetic request. The private recorder received 10 nonzero messages followed by 11 consecutive zeros. In a separate process-loss injection during active output, its last observed command was nonzero. After 0.15 s for in-flight samples to drain, the recorder observed zero more messages over 0.80025 s. This is a measurement of one software process on the Jetson. The drive base was never connected. The wheel response, firmware timeout and manual stop remain unmeasured.

The image was pinned to sha256:ba683c62c16e853ba6bd3fce0d8a1d0bbda43ef8a0ee53dab5e98bc6bef1a4fa. The fixture verifies the installed guard source and parameters before launch. The configured timeout is 0.5 s. The guard's informational message prints its hardcoded original topic names. DDS discovery separately verified exactly one writer and reader per remapped fixture topic, with only the guard and test harness on the graph. [Installed software review](../../evidence/environment/20261211-jetson/lab_routing.json) · [Raw endpoint map, timing and outcome](result.json) · [Guard log](stderr.txt)

## Reproduction

Run the following command from the project root on a host with the pinned local image. Capture stdout and stderr separately. Each run produces fresh monotonic receipt times. Keep all original evidence.

```bash
bash PROJECT_RECOVERY/experiments/EXP_GUARD_FIXTURE_001/run.sh
```

The runner uses plain runc, no external network, private IPC, unprivileged user, no Linux capabilities, read-only root and a single read-only file mount. The fixture verifies loopback-only networking, the private DDS configuration and the absence of the robot's serial, video, GPU and GPIO device nodes and Docker socket. It starts only the installed cmd_vel_guard executable. Synthetic Twist messages run exclusively between two private fixture topics. After the first input, wall-clock time is measured from publication in the test process to local receiver callback. The expected software response window in this one-run fixture is 0.48–0.72 s, allowing DDS scheduling and a 20 Hz output cycle. After the second input and observed output, SIGKILL targets that same fixture-owned child process. The subscriber remains alive to check the output channel. [Hardware-free runner](run.sh) · [Source and checks](fixture.py)
