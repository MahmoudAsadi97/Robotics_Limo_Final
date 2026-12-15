#!/usr/bin/env python3
"""Replay two separate recordings with the existing file-only stop gate. Print deterministic JSON."""
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
RECOVERY = ROOT / 'PROJECT_RECOVERY'
SCAN_PATH = RECOVERY / 'experiments/EXP_SCAN_009/live-20261211T113520Z-2yzahwos/result.json'
VLA_PATH = RECOVERY / 'experiments/EXP_VLA_006/live-20261211T110906Z-6f2pftgu/result.json'
LIMITS_PATH = RECOVERY / 'config/safety.example.json'
GATE_PATH = ROOT / 'testing/replay/replay_gate.py'
PINS = {SCAN_PATH: '1e032d7111aaf6c008e165fb9ec603bac54cb065ab4bbfa9a94bdfb44a86fe82',
        VLA_PATH: '15ce0194ff943709b7e0df52c68ae7b151df2630410468cf3be9c0173110e12a',
        LIMITS_PATH: 'bc1fac73acd5e87f364485879d4663d28b8438262a5770c5d79a93707158c92b',
        GATE_PATH: '3889690800ec984bdbd2b1c20c0ead07fe2a31a1667439fe1db0349a2cb33341'}


def require(ok, text):
    if not ok:
        raise ValueError(text)


def control_scan(distance, stamp):
    return dict(angle_min=-math.pi, angle_max=math.pi, angle_increment=math.pi / 180,
                range_min=0.03, range_max=12.0, ranges_m=[distance] * 361,
                frame_id='laser_link', stamp_ns=stamp)


def controls(make_gate, actions, prompt):
    # All data in the control scan, target, time and authority inputs are generated.
    start = 10_000_000_000
    straight = [[0.08, 0.0] for _ in range(24)]
    gate = make_gate()
    outcomes = []

    def check(name, trial, scan, now, horizon, expected):
        result = trial.evaluate(now_ns=now, camera_ns=now, policy_ns=now, scan=scan, prompt=prompt,
                                candidates=[{'name': 'chair'}], actions=horizon, exclusive_source=True,
                                emergency_stop=False)
        require((result['decision'], result['reason'], result['evaluated_m_s'], result['evaluated_rad_s']) == expected,
                'control disagrees with expected outcome: ' + name)
        outcomes.append(dict(case=name, now_ns=now, scan_ns=scan['stamp_ns'], outcome=result))

    check('clear_straight', gate, control_scan(2.0, start), start, straight, ('pass', 'clear', 0.08, 0.0))
    later = start + 100_000_000
    close = control_scan(2.0, later)
    close['ranges_m'][180] = 0.25
    check('center_return_0.25m', gate, close, later, straight, ('stop', 'lidar_stop', 0.0, 0.0))
    later += 100_000_000
    clear = control_scan(2.0, later)
    check('clear_after_stop_same_gate', gate, clear, later, straight, ('stop', 'lidar_stop', 0.0, 0.0))
    check('clear_in_separate_new_trial', make_gate(), clear, later, straight, ('pass', 'clear', 0.08, 0.0))
    check('stale_scan_only', make_gate(), control_scan(2.0, later - 300_000_000), later, straight,
          ('stop', 'scan_missing_stale_or_future', 0.0, 0.0))
    check('clear_full_sweep_original_turn', make_gate(), clear, later, actions,
          ('restricted', 'speed_cap', 0.1, actions[0][1]))
    check('slow_center', make_gate(), control_scan(0.5, later), later, straight,
          ('restricted', 'lidar_slow', 0.08 * 0.40, 0.0))
    return outcomes


def run():
    hashes = {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest()
              for path in [*PINS, Path(__file__).resolve()]}
    for path, digest in PINS.items():
        require(hashes[str(path.relative_to(ROOT))] == digest, 'input pin changed: ' + str(path))
    sys.path.insert(0, str(GATE_PATH.parent))
    from replay_gate import Limits, ReplayGate, sector

    scan_record = json.loads(SCAN_PATH.read_bytes())
    vla = json.loads(VLA_PATH.read_bytes())
    limits = Limits(**json.loads(LIMITS_PATH.read_bytes()))
    rows = scan_record['rows']
    model, camera = vla['inference'], vla['camera']
    actions, prompt = model['actions'], model['prompt']
    require(scan_record['physical_scan_passed'] is True and len(rows) == 52 and vla['passed'] is True,
            'expected completed camera and scanner observations')
    require(camera['rgb8_sha256'] == model['input_rgb_sha256'] and model['units'] == ['m/s', 'rad/s']
            and prompt == 'chair' and len(actions) == 24 and actions[0][1] != 0,
            'model prediction does not match the recorded camera input, units or expected horizon')
    receipt = camera['receipt_unix_ns']
    straight = [[linear, 0.0] for linear, _ in actions]
    summaries = {}
    comparisons = []
    separation = []
    for index, row in enumerate(rows):
        stamp, now = row['stamp_ns'], row['ros_now_ns']
        separation.append((stamp - receipt) / 1e9)
        base = dict(now_ns=now, scan=row, camera_ns=None, policy_ns=None, prompt=prompt, actions=actions,
                    candidates=None, exclusive_source=None, emergency_stop=None)
        prerequisites = dict(exclusive_source=True, emergency_stop=False)
        synchronized = dict(prerequisites, candidates=[{'name': 'chair'}], camera_ns=stamp, policy_ns=stamp)
        # Independent trials avoid counting a latched first decision 52 times.
        cases = {'recorded_inputs_only': {}, 'source_stamps_missing': prerequisites,
                 'camera_receipt_as_time_proxy': dict(prerequisites, camera_ns=receipt, policy_ns=receipt),
                 'aligned_observations_original_turn': synchronized,
                 'aligned_observations_straight': dict(synchronized, actions=straight)}
        reasons = {}
        for name, changes in cases.items():
            outcome = ReplayGate(limits).evaluate(**dict(base, **changes))
            counts = summaries.setdefault(name, {'decisions': Counter(), 'reasons': Counter()})
            counts['decisions'][outcome['decision']] += 1
            counts['reasons'][outcome['reason']] += 1
            require(outcome['decision'] == 'stop' and outcome['evaluated_m_s'] == outcome['evaluated_rad_s'] == 0.0,
                    'saved recording unexpectedly produced a nonzero replay output')
            reasons[name] = outcome['reason']
        nearest = {name: sector(row, limits, turning)[0] for name, turning in [('straight', False), ('turn', True)]}
        comparisons.append(dict(index=index, scan_stamp_ns=stamp, scan_ros_receipt_ns=now,
                                nearest_valid_in_requested_sector_m=nearest, reasons=reasons))
    expected_reasons = {'recorded_inputs_only': 'emergency_stop_or_unknown',
                        'source_stamps_missing': 'camera_missing_stale_or_future',
                        'camera_receipt_as_time_proxy': 'camera_missing_stale_or_future',
                        'aligned_observations_original_turn': 'turn_sweep_unobserved',
                        'aligned_observations_straight': 'front_unobserved'}
    require(all(summaries[k]['reasons'] == {reason: len(rows)} for k, reason in expected_reasons.items()),
            'decision counts differ from the expected saved-recording regression')
    control_rows = controls(lambda: ReplayGate(limits), actions, prompt)
    return dict(experiment_id='EXP_STOP_REPLAY_010', offline=True, source_sha256=hashes, limits=vars(limits),
                inputs=dict(scan_count=len(rows), camera_receipt_unix_ns=receipt, camera_acquisition_ns=None,
                            policy_source_stamp_ns=None, source_rgb_sha256=camera['rgb8_sha256'], prompt=prompt,
                            model=model['model'], checkpoint_sha256=model['checkpoint_sha256'],
                            horizon_length=len(actions), original_first_action=actions[0], units=model['units'],
                            scan_stamp_minus_camera_receipt_s=[min(separation), max(separation)]),
                trial_definitions={
                    'recorded_inputs_only': 'Original scan/header and ROS receipt. Supervisory inputs, source stamps and target proof unavailable.',
                    'source_stamps_missing': 'Assume exclusive source and inactive emergency stop to expose the absent camera and policy source timestamps.',
                    'camera_receipt_as_time_proxy': 'Same supervisory fixtures. Camera receipt is a proxy for exposure and for the source frame linked to the policy by RGB hash.',
                    'aligned_observations_original_turn': 'Keep the original scan, receipt, prompt and all 24 actions. Assign both missing source stamps to the scan stamp and supply one hypothetical chair, exclusive source and inactive emergency stop.',
                    'aligned_observations_straight': 'Same aligned fixtures and original scan, with every policy yaw replaced by zero. Keep each predicted forward component.',
                    'controls': 'Generated 361-bin full-circle scans, clock, authority flags and unique chair. The straight requests are generated. Only the full-sweep turning control uses the recorded horizon. The first three controls share one gate.'},
                evaluation='Each 52-scan comparison evaluates the first action of the horizon in a fresh gate per row. All outputs are in-memory numbers.',
                summary=summaries, rows=comparisons, controls=control_rows,
                control_reason_counts=Counter(item['outcome']['reason'] for item in control_rows),
                regression_passed=True)


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, allow_nan=False))
