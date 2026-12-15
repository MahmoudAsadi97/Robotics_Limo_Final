"""Measure coverage of a completed expanded-profile LiDAR observation."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent


def score(folder):
    scan_file = folder / 'scan.json'
    observation = json.loads(scan_file.read_bytes())
    if not observation['physical_scan_passed'] or not json.loads((folder / 'postcheck.json').read_text())['passed']:
        raise ValueError('incomplete physical run or release check')
    coverage = runpy.run_path(str(HERE.parent / 'EXP_COVERAGE_022/replay.py'))
    gate = runpy.run_path(str(HERE.parents[2] / 'testing/replay/replay_gate.py'))
    limits = gate['Limits'](**json.loads((HERE.parents[1] / 'config/safety.example.json').read_text()))
    rear_counts, front_gaps, turn_gaps = [], [], []
    nearest_m, nearest_deg = [], []
    front, turn = Counter(), Counter()
    for row in observation['rows']:
        assert row['frame_id'] == limits.expected_scan_frame
        assert abs(math.degrees(row['angle_min']) + 180) < 0.01 and abs(math.degrees(row['angle_max']) - 180) < 0.01
        rear_counts.append(sum(code == 'v' and abs(math.degrees(row['angle_min'] + i * row['angle_increment'])) > 110
                               for i, code in enumerate(row['range_codes'])))
        distance, index = min((value, i) for i, value in enumerate(row['ranges_m']) if value is not None)
        nearest_m.append(distance)
        nearest_deg.append(math.degrees(row['angle_min'] + index * row['angle_increment']))
        for turning, counts, gaps, span in [(False, front, front_gaps, limits.front_half_angle_deg),
                                             (True, turn, turn_gaps, 180)]:
            _, reason = gate['sector'](row, limits, turning)
            counts[reason or 'covered'] += 1
            gaps.append(coverage['gap_degrees'](row, span))
    return dict(scan_sha256=hashlib.sha256(scan_file.read_bytes()).hexdigest(), scans=len(rear_counts),
                valid_rear_returns_per_scan_min_max=[min(rear_counts), max(rear_counts)],
                nearest_m_min_max=[min(nearest_m), max(nearest_m)],
                nearest_bearing_deg_min_max=[min(nearest_deg), max(nearest_deg)],
                scans_with_rear_returns=sum(n > 0 for n in rear_counts), front=front, turn=turn,
                forward_max_gap_deg_min_max=[min(front_gaps), max(front_gaps)],
                full_max_gap_deg_min_max=[min(turn_gaps), max(turn_gaps)])


if __name__ == '__main__':
    print(json.dumps(score(Path(sys.argv[1])), indent=2))
