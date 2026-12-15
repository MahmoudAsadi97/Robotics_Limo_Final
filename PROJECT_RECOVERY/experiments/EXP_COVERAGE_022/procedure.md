# Replay the angular coverage of each stationary scanner decision

The original 021 run bound eight distinct LeLaN predictions to real camera frames and LiDAR rows. This offline replay follows the saved row index, verifies its source timestamp, and calls the same sector function with the original limits. It also checks all 51 scans independently. Angles use the laser frame. The straight sector extends 30° on either side of forward and the turn rule requests a full circle. Each edge acts as a boundary in the original gap calculation.

All 51 scans failed both angular coverage checks. For the eight decision scans the largest reported forward gap ranged from 8.39° to 16.50° against the 5° limit. The −110° to +110° profile omits a contiguous 140° rear arc. The original implementation splits this arc at the ±180° seam when it computes a maximum gap. A simulation giving every published ray a valid 2 m return cleared the forward coverage check on 51/51 grids. The same simulation still rejected every turn. Frame timing, the target confidence threshold and the independent physical stop are separate checks. No change was made to the gate.

From the repository root, reproduce the numbers with Python's standard library.

```bash
python3 -B -S PROJECT_RECOVERY/experiments/EXP_COVERAGE_022/replay.py | diff - PROJECT_RECOVERY/experiments/EXP_COVERAGE_022/result.json
```

[Measured and simulated results](result.json) · [Real stream and per-frame evidence](../EXP_STREAM_021/procedure.md) · [Wider-profile scanner experiment](../EXP_SCAN_WIDTH_023/procedure.md)
