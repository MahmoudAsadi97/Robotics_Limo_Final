# Model-specific classroom scanner profile

The October launch recorded a Tmini Plus on this robot. Model 151 uses 230400 baud, a 4 kHz sample rate and 8-bit intensity. The older school image used 115200 baud and produced zero scans. EXP_SCAN_008 selects the classroom image, its matching version of the SDK and the same robot's classroom settings together. A future result from this comparison can establish the behavior of that combination. It cannot attribute a change to baud rate alone. [Historical source and hash](../EXP_SCAN_007/historical-profile.json) · [Previous physical result](../EXP_SCAN_007/live-20261211T111418Z-s_mrv93v/outcome.md) · [Vendor model table](https://github.com/YDLIDAR/YDLidar-SDK/blob/master/doc/Dataset.md)

## Rehearse without hardware

Run from the private checkout. The default fixture starts the pinned scanner binary on an absent serial endpoint. Its expected result is a missing-port diagnostic at 230400 baud, zero physical messages and cleanup. The process records the installed configuration, executable, source and SDK archive hashes. The local classroom YAML declares dual-channel operation, intensity, ten scans per second, an angular window of ±110° and a nominal range of 0.03–12 m. These are configuration values.

```bash
bash PROJECT_RECOVERY/experiments/EXP_SCAN_008/run.sh fixture
```

[Observer](observe.py) · [Container and device restrictions](run.sh) · [Approval and single-use gate](host_precheck.py) · [Physical procedure and limits](proposal.md)

The first rehearsal stopped when DDS temporarily returned an unresolved publisher identity. The next revision retained strict checks for named publishers and required a resolved scanner publisher for the live pass criterion. The exact wrapper then passed its hardware-free control on SDK 1.2.20 at 230400 baud. [Initial fixture](fixture/initial-discovery/stdout.json) · [Final fixture](fixture/stdout.json) · [Pinned inputs](fixture/verification.json)
