"""Measure angular coverage for the decisions in the stationary 021 record."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
RECOVERY = HERE.parents[1]
ATTEMPT = HERE.parent / "EXP_STREAM_021" / "live-20261211T123010Z-82q3cr1p"


def gap_degrees(row, span):
    """Use the gate's sector edges as sentinels. Missing returns stay unknown."""
    span_rad = math.radians(span)
    bearings = [row["angle_min"] + i * row["angle_increment"]
                for i, value in enumerate(row["ranges_m"])
                if value is not None and row["range_min"] <= value <= row["range_max"]]
    inner = [angle for angle in bearings if -span_rad <= angle <= span_rad]
    edges = [-span_rad, *inner, span_rad]
    widest = max(b - a for a, b in zip(edges, edges[1:]))
    return round(math.degrees(widest), 4)


def replay():
    gate = runpy.run_path(str(RECOVERY.parent / "testing/replay/replay_gate.py"))
    limits = gate["Limits"](**json.loads((RECOVERY / "config/safety.example.json").read_text()))
    scan_file = ATTEMPT / "scan.json"
    rows = json.loads(scan_file.read_bytes())["rows"]
    front_results = Counter()
    turn_results = Counter()
    perfect_results = Counter()
    for row in rows:
        for turning, counts in [(False, front_results), (True, turn_results)]:
            _, reason = gate["sector"](row, limits, turning)
            counts[reason or "covered"] += 1
        # Diagnostic upper bound for this angular grid. Every published ray returns 2 m.
        perfect = dict(row, ranges_m=[2.0] * len(row["ranges_m"]))
        for turning in (False, True):
            _, reason = gate["sector"](perfect, limits, turning)
            perfect_results[("turn_" if turning else "front_") + (reason or "covered")] += 1
    samples = []
    for path in sorted(ATTEMPT.glob("sample-*.json")):
        sample = json.loads(path.read_bytes())
        decision = sample["decision"]
        pair = decision["nearest_source_pair"]
        row = rows[pair["row_index"]]
        assert row["stamp_ns"] == pair["stamp_ns"]
        turning = decision["action"]["first_pair"][1] != 0
        front = gate["sector"](row, limits, False)[1]
        requested = gate["sector"](row, limits, turning)[1]
        assert requested == decision["action"]["requested_action_sector"]["reason"]
        assert front == decision["action"]["straight_front_sector"]["reason"]
        samples.append(dict(sample=sample["sample"], scan_index=pair["row_index"],
                            front_reason=front, requested_reason=requested,
                            front_gap_deg=gap_degrees(row, limits.front_half_angle_deg),
                            full_sector_gap_deg=gap_degrees(row, 180)))
    return dict(scan_sha256=hashlib.sha256(scan_file.read_bytes()).hexdigest(), scans=len(rows),
                angle_limits_deg=sorted({(round(math.degrees(r["angle_min"]), 3),
                                          round(math.degrees(r["angle_max"]), 3)) for r in rows}),
                max_gap_allowed_deg=limits.max_unobserved_gap_deg, observed_front=front_results,
                observed_turn=turn_results, simulated_all_rays_valid=perfect_results, samples=samples)


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2, allow_nan=False))
