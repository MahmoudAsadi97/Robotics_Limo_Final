# Check forward and left bearings against the room

The operator plans to center a black box ahead of the stationary LIMO and use the existing wall on its left. Reported ranges can be compared with independent distances taken horizontally from the LiDAR center. The recommended placement of approximately 0.7 m is a setup instruction only. A scan alone cannot establish the color of an object.

The previous Tmini Plus observation recorded per-scan counts. To distinguish these two surfaces, this experiment also keeps every beam index, range in meters, and missing-return code. Beam angles are computed from the message geometry. The installed model labels the predicted bearings as 0° ahead and +90° left. Classroom Xacro files inside the pinned image specify a fixed laser joint at translation (0.103, 0, −0.034) m and zero rotation. The scan covers −110° to +110° in laser_link. [Previous stream check](../EXP_SCAN_008/live-20261211T112332Z-5rw73q2y/outcome.md) · [Frozen physical procedure](proposal.md) · [Landmark criteria](criteria.md)

## Rehearsal

From the private checkout, run the following to exercise the observer with the scanner absent.

```bash
bash PROJECT_RECOVERY/experiments/EXP_SCAN_009/run.sh fixture
```

The exercise passed with SDK 1.2.20, the 230400-baud profile and zero visible physical devices or scans. It also checked the observer and cleanup path. Nine source hashes identify the wrapper, observer, gates and reused scan-health code. [Fixture output](fixture/stdout.json) · [Driver log](fixture/stderr.txt) · [Source hashes](fixture/verification.json)

The [eight targeted scoring tests](fixture/scoring-tests.txt) passed. They include actual EXP_SCAN_008 beam geometry with generated returns, a mirrored wall, a slanted surface, missing beams and an incorrect distance reference. The [frozen scoring inputs](fixture/scoring-criteria.json) identify the exact criteria and software. The [full regression suite](../../test_logs/20261211-scan009-offline.txt) also passed all 92 tests. Score a completed run using `python3 -B PROJECT_RECOVERY/experiments/EXP_SCAN_009/analyze.py PATH_TO_RESULT`. Supply `--front-m` and/or `--left-m` only for independent measurements from the LiDAR center.

The [closed physical observation](live-20261211T113520Z-2yzahwos/outcome.md) includes unrounded scan distances, per-beam values, driver diagnostics and the independent tape intervals. The unmodified scorer was run on individual scans. A separate temporal-median analysis in the [summary](live-20261211T113520Z-2yzahwos/summary.json) is exploratory.
