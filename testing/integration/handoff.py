"""Evaluate recorded RGB/text evidence on an explicitly synthetic clock and scanner."""
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'replay'))
from replay_gate import Limits, ReplayGate, select_target


def checked_target(report):
    prompt, candidates = report['prompt'], report['candidates']
    if any(c.get('name') not in ('bottle', 'cup', 'chair') or
           not .50 <= c.get('score', -1) <= 1 or not 0 <= c.get('center_x', -1) <= 1
           for c in candidates):
        raise ValueError('invalid detector evidence')
    status = select_target(prompt, candidates)
    if status != report['target_status']:
        raise ValueError('reported target disagrees with recomputed selection')
    if status != 'target_unique':
        return None
    target = next(c for c in candidates if select_target(prompt, [c]) == 'target_unique')
    policy = report['policy']
    if (target != report['selected'] or policy['prompt'] != prompt or not report['rgb_sha256']
            or policy['input_rgb_sha256'] != report['rgb_sha256']):
        raise ValueError('target or policy source mismatch')
    return target


def check_safety(report, limits):
    outcomes = {}
    stamp = 1_000_000_000
    for case, distance, age, expected in [('clear', 2., .01, None), ('slow', .50, .01, 'lidar_slow'),
                                          ('obstacle', .30, .01, 'lidar_stop'),
                                          ('stale', 2., .50, 'scan_missing_stale_or_future'),
                                          ('unknown', None, .01, 'turn_sweep_unobserved')]:
        scan = dict(frame_id=limits.expected_scan_frame, stamp_ns=stamp-int(age*1e9),
                    angle_min=-math.pi, angle_max=math.pi, angle_increment=math.pi/180,
                    ranges_m=[distance]*361, range_min=.03, range_max=12.)
        gate = ReplayGate(limits)
        d = gate.evaluate(now_ns=stamp, camera_ns=stamp, policy_ns=stamp, scan=scan,
                          prompt=report['prompt'], candidates=report['candidates'],
                          actions=report['policy']['actions'], emergency_stop=False, exclusive_source=True,
                          target_reached=False)
        # Fault and near-obstacle injections exercise a moving horizon only.
        if expected == 'turn_sweep_unobserved' and report['policy']['actions'][0][1] == 0:
            expected = 'front_unobserved'
        if (expected is not None and d['reason'] != expected) or (case == 'clear' and d['decision'] not in ('pass','restricted')):
            raise ValueError('unexpected rehearsal outcome for ' + case + ': ' + str(d))
        outcomes[case] = d
    return outcomes


def fixture_goal(target):
    # Synthetic optical depth and pinhole intrinsics. Camera at (-1,0) facing +map X.
    # Place the goal 0.5 m back along the ray through the box centre.
    forward = 2.5
    left = -(target['center_x']*640 - 320) * forward / 520
    scale = 1 - .5 / math.hypot(forward, left)
    return -1 + forward*scale, left*scale
