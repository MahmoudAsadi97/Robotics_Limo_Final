# EXP_ROUTE_020 · Checked intent to the classroom base driver over a private PTY

**Command transport passed all four cases. Driver shutdown was abnormal.** The installed classroom `limo_base` executable received a private ROS Twist after the 015 guard checked the original stamped intent and corresponding monitor response. The harness read the driver's actual 14-byte packets on an anonymous pseudoterminal. At the start and end, DDS discovery showed `stamped_guard` as the sole final publisher and `limo_base` as the sole subscriber. [Captured packets and graph](attempt-1/result.json) · [Base driver log](attempt-1/driver.log)

| Stimulus | Observed 14-byte frame, hexadecimal |
|---|---|
| Fresh checked 0.100 m/s forward, −0.050 rad/s yaw | `550e01110064ffce000000000031` |
| Replayed source stamp | `550e011100000000000000000000` |
| New source stamp with the original forward and yaw rates | `550e01110064ffce000000000031` |
| All-invalid scan following that fresh command | `550e011100000000000000000000` |

The fixture retained the original six-component command until the stamped guard's final callback. Only then did its output adapter publish the `twist` member to `/fixture/private_base_twist`. An in-process simulated monitor provided the correlated response over private DDS. The separate 015 replay exercised the actual Nav2 monitor. The 020 driver opened `/dev/fixture/tty_replay`, a link to the slave created by `pty.openpty()` inside the container. The harness verified that this link identified the same character device as the returned slave descriptor. It provided one synthetic system-state message declaring four-wheel differential mode and confirmed the values through the driver's `/limo_status` publication. The actual driver binary SHA-256 was `8095ac10c0b140f029c86d79094b41d31aa84771e72c702dba1df4567ca0cf5e`. [Previous Nav2 test](../EXP_REARM_015/procedure.md) · [Conversion and PTY checks](route.py)

After the final zero frame, the fixture sent SIGINT to the driver. Its ROS signal handler ran, the process exited with signal 6 (`SIGABRT`), and the open PTY yielded zero additional frames. The log reads `terminate called without an active exception`. This single observation covers shutdown after an explicit zero. Physical drive firmware, receipt acknowledgements, serial-link loss response, motor stopping and braking distance remain unmeasured. The fixture used its own final topic, so command ownership on an active classroom robot also remains unverified.

## Reproduction

Run `bash PROJECT_RECOVERY/experiments/EXP_ROUTE_020/run.sh` from the private checkout. The command emits one JSON report on stdout and driver diagnostics on stderr. The wrapper supplies no robot devices or GPU, private network and IPC namespaces, a nonroot identity, a read-only root filesystem, a temporary directory for the PTY alias, no capabilities and an on-container timeout. Before it creates the PTY, the harness checks existing device types, loopback-only networking, privileges and input hashes. All four expected byte sequences were compared with the literal packet oracles. The recorded result SHA-256 is `245ae4a69a6f955818f54c6a3bc8b8ddf30a571f3f4541391926165fb1ef0ee6`. [Wrapper](run.sh)

A subsequent disposable source overlay tested orderly shutdown after a nonzero command and retained the original installed-driver outcome. [Source fixes and teardown evidence](shutdown.md)
