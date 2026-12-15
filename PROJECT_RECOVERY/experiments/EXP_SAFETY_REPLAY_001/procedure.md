# EXP_SAFETY_REPLAY_001 · Archived cup safety replay

Executed 11 December 2026 on the isolated Mahmoud_Dev checkout with host Python 3.8.10. This Person B evaluation combines historical images and scan captures, same-frame LeLaN predictions from the current Jetson, a same-frame CPU detector replay, and separately labeled synthetic fault injection. Input identities and joined per-frame outcomes appear in `results.json`. The latter contains the SHA-256 for the input archive, predictions, detector results and exact limit configuration.

From the isolated project root, these commands run the regression tests and repeat the eight-frame experiment. Supply the archived backup as a local file. No model runtime, ROS daemon, container or hardware connection is needed. A successful byte comparison produces no output.

```bash
python3 -m unittest discover -s testing/replay -v
REFERENCE_SOURCE=/path/to/five-supplied-files
python3 testing/replay/score_replay.py "$REFERENCE_SOURCE/LIMO-NAV-full-backup-test_V" | diff - PROJECT_RECOVERY/experiments/EXP_SAFETY_REPLAY_001/results.json
```

Tests exercise instruction qualifiers, missing/ambiguous targets, malformed horizons, reverse motion, angular/linear caps, invalid/stale/missing scan and camera data, skew, source conflict, e-stop, obstacle stop/slow, blind angular gaps, and the post-fault latch. The initial six-method run and a seven-method rerun, including the team recorder’s instruction/arrival cases, passed. The repeated local run matched the preserved JSON byte for byte. [Initial test output](unittest.txt) · [Recorder compatibility rerun](unittest-recorder.txt) · [Mechanism, attribution and findings](../../analysis/safety_replay.md) · [Limit configuration](../../config/safety.example.json)

Physical validation status is `AWAITING_HARDWARE_TEST_APPROVAL`. The team must verify the live safety chain and approve each physical experiment separately. This fixture has no physical execution mode.

## Production observer on the eight original scan payloads

The production observer's scan branch accepted all eight archived snapshots. Each contained 263 beams. In total 1,838 of 2,104 returns were finite and within the recorded range limits, with 225–237 valid returns per scan. [Per-snapshot results and source hashes](observer_scans.json) · [Read-only reproduction script](observer_scans.py)

The script reads the eight named scan members directly from the supplied ZIP and verifies each against the reference inventory. It rebuilds their header timestamps, frame IDs, angles, range limits and beam arrays. Archived nulls represent unavailable returns and are passed as NaN. The source format does not preserve the original kind of invalid return. The observer tests finite ordered range limits, angular consistency, finite in-range samples and coverage over a whole-scan sector (±180°). A separate count checks the accepted returns in each snapshot. Local receipt time and the observer's ROS clock are left empty because neither was recorded. This exercise cannot measure stream freshness, live receive gaps, scan rate, synchronization with depth, physical clearance or stopping. The archived RGB photographs are never opened.

From the project checkout with the original backup file available locally:

```bash
experiment=PROJECT_RECOVERY/experiments/EXP_SAFETY_REPLAY_001
python3 -B "$experiment/observer_scans.py" "$BACKUP_ZIP" | diff - "$experiment/observer_scans.json"
```

Set `BACKUP_ZIP` to the supplied `LIMO-NAV-full-backup-test_V` archive. Two runs against the original produced byte-identical JSON on the audited Jetson.
