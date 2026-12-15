"""Recompute the day's reported counts and ranges from the published JSON records."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(name):
    return json.loads((HERE / name).read_text())


def extent(values):
    samples = list(values)
    return [min(samples), max(samples)]


def main():
    detector = read('detector.json')
    scan = read('scan-sectors.json')
    operator = read('operator-run.json')
    frames = detector['frames']
    full = [frame['views']['full'] for frame in frames]
    best = [view['best_match'] for view in full]
    rear = scan['sectors_45deg']['rear']
    right = scan['sectors_45deg']['right']
    detail = {
        'distinct_frames': len({frame['rgb_sha256'] for frame in frames}),
        'accepted_in_all_views': sum(view['accepted_anywhere'] for frame in frames for view in frame['views'].values()),
        'best_full_frame_scores': extent(row['score'] for row in best),
        'best_full_frame_dark_fractions': extent(row['dark_fraction'] for row in best),
        'rejected_proposal_median_ranges_m': extent(row['native_depth_q25_q50_q75_m'][1] for row in best),
        'scan_count': scan['count'],
        'rear_scans_with_short_returns': rear['scans_near'],
        'right_minimum_range_span_m': right['range_of_per_scan_min_m'],
        'last_reported_matched_observations': max(event.get('distinct_aligned_observations', 0)
                                                  for event in operator['sensor_terminal_events']),
        'operator_mission_started': operator['mission_started'],
    }
    expected = {
        'distinct_frames': 5,
        'accepted_in_all_views': 0,
        'best_full_frame_scores': [0.1041, 0.1373],
        'best_full_frame_dark_fractions': [0.207, 0.285],
        'rejected_proposal_median_ranges_m': [3.368, 3.371],
        'scan_count': 42,
        'rear_scans_with_short_returns': 41,
        'right_minimum_range_span_m': [0.229, 0.257],
        'last_reported_matched_observations': 35,
        'operator_mission_started': False,
    }
    if detail != expected or any(row['rejection'] != 'darkness' for row in best):
        raise SystemExit('Published measurements differ from the documented diagnostic outcome.')
    print(json.dumps(detail, indent=2))


if __name__ == '__main__':
    main()
