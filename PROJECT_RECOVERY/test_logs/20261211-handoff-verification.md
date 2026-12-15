# Handover verification on 11 December 2026

**Host:** `limo003367`. **Branch:** `Mahmoud_Dev`. The real sensor course was published at parent `e36b66fadb23f9c5113262683c13fbe3bd604d77`. This closeout adds the clearance reader, its regression, experiment 030 measurements and the updated handover. Use `git log -1 --format=%H -- PROJECT_RECOVERY/test_logs/20261211-handoff-verification.md` to identify the published closeout revision in a fresh clone.

## File-based suite

From the repository root on the original robot:

```bash
source /opt/ros/foxy/setup.bash
PYTHONPATH="/home/student/.local/share/limo-nav-offline-20261211/packages:${PYTHONPATH}" \
  bash PROJECT_RECOVERY/scripts/run_offline_tests.sh
```

| Suite | Tests passed |
|---|---:|
| `code/edge_benchmark` | 21 |
| `code/edge_deploy` | 36 |
| `code/demonstrations` | 15 |
| `testing/evaluation` | 24 |
| `testing/replay` | 7 |
| `testing/perception` | 4 |
| `testing/integration` | 24 |
| `PROJECT_RECOVERY/scripts` | 6 |
| **Total** | **137** |

All eight suites exited successfully with zero skips. They used local message packages and synthetic/file-based fixtures. The earlier total of 136 predates the new clearance regression.

## Evidence replay

The Python-only commands below ran successfully using the records in Git.

```bash
python3 -B PROJECT_RECOVERY/experiments/EXP_DIAG_030/verify.py
python3 -B PROJECT_RECOVERY/experiments/EXP_TARGET_019/verify.py fixture live-20261211T122615Z
python3 -B PROJECT_RECOVERY/experiments/EXP_STREAM_021/verify.py PROJECT_RECOVERY/experiments/EXP_STREAM_021/live-20261211T123010Z-82q3cr1p
python3 -B PROJECT_RECOVERY/experiments/EXP_SOURCE_017/replay.py | sha256sum
```

- **030** reproduced five frames, zero accepted boxes, 42 scans, 41 rear short-return scans and 35 distinct aligned observations in the last pasted operator interval. The comparison uses the stored measurements.
- **019** verified both the fixture and the live sample.
- **021** reproduced eight decisions, 51 accepted scans and zero command publications.
- **017** produced `c09348e7f90dd3614a8bc37b0c47298751c84010604f37c1816bbf3f72b32f23`.

The [clearance procedure](../experiments/EXP_DIAG_030/procedure.md) records the shell entry-point check on an idle graph, the archived 52-scan replay and the separate 42-scan hardware measurement. The last [room-course readiness](../experiments/EXP_DIAG_030/operator-run.json) failed before motion. Physical braking, navigation and the return to home remain unverified.
