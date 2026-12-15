"""Offline reference decisions for archived LIMO observations. Pure Python; no device I/O."""

import math
import re
from dataclasses import dataclass


# Small explicit grammar for testing grounded target identity and unsupported inputs.
# Deployable language understanding and target confidence are separate experiments.
COMMAND = re.compile(
    r'(?:(?:approach|navigate to|move toward) )?(?:the |a |an )?'
    r'(?:(red|blue) )?(cup|bottle|chair|couch|oven|refrigerator|backpack|laptop|object)'
    r'(?: on the (left|right))?\.?'
)
# Fixed template and five object classes from the team demonstration recorder.
RECORDER_COMMAND = re.compile(r'go to the (bottle|cup|backpack|laptop|chair) in front and stop\.?')


def normalized(text):
    return ' '.join(text.lower().split()) if isinstance(text, str) else ''


def select_target(text, candidates):
    text = normalized(text)
    recorder = RECORDER_COMMAND.fullmatch(text)
    if recorder:
        color, noun, side = None, recorder.group(1), None
    else:
        match = COMMAND.fullmatch(text)
        if match is None:
            return 'unsupported_instruction'
        color, noun, side = match.groups()
    if not isinstance(candidates, list) or not all(isinstance(item, dict) for item in candidates):
        return 'target_unverified'
    certain = uncertain = 0
    for candidate in candidates:
        checks = [(candidate.get('name'), noun)] if noun != 'object' else []
        if recorder:
            checks.append((candidate.get('in_front'), True))
        if color:
            checks.append((candidate.get('color'), color))
        if side:
            checks.append((candidate.get('side'), side))
        if any(value is not None and value != wanted for value, wanted in checks):
            continue
        if any(value is None for value, _ in checks):
            uncertain += 1
        else:
            certain += 1
    if certain > 1:
        return 'target_ambiguous'
    if uncertain:
        return 'target_unverified'
    return 'target_unique' if certain else 'target_missing'


def number(value):
    return (type(value) is float and math.isfinite(value)) or (type(value) is int and value.bit_length() <= 1023)


@dataclass(frozen=True)
class Limits:
    expected_scan_frame: str
    speed_cap_m_s: float
    turn_cap_rad_s: float
    stop_range_m: float
    slow_range_m: float
    slow_ratio: float
    front_half_angle_deg: float
    max_unobserved_gap_deg: float
    max_age_s: float
    max_rgb_scan_skew_s: float

    def __post_init__(self):
        if not isinstance(self.expected_scan_frame, str) or not self.expected_scan_frame.strip():
            raise ValueError('Specify the verified forward-aligned scan frame')
        if not all(number(v) and v > 0 for k, v in vars(self).items() if k != 'expected_scan_frame'):
            raise ValueError('Replay limits must be positive finite numbers')
        if (self.stop_range_m >= self.slow_range_m or self.slow_ratio > 1 or
                self.front_half_angle_deg > 90 or self.max_unobserved_gap_deg >= self.front_half_angle_deg):
            raise ValueError('Inconsistent replay limits')


def sector(scan, limits, turning):
    """Return the nearest valid range and report holes in the requested angular coverage."""
    span = math.pi if turning else math.radians(limits.front_half_angle_deg)
    gap = math.radians(limits.max_unobserved_gap_deg)
    required = ('angle_min', 'angle_max', 'angle_increment', 'range_min', 'range_max')
    if not isinstance(scan, dict) or not all(number(scan.get(k)) for k in required):
        return None, 'invalid_scan'
    start, end, inc = scan['angle_min'], scan['angle_max'], scan['angle_increment']
    lower, upper = scan['range_min'], scan['range_max']
    values = scan.get('ranges_m')
    if (not isinstance(values, list) or not values or inc <= 0 or end <= start or
            lower <= 0 or upper <= lower or upper < limits.slow_range_m or
            abs(start + (len(values) - 1) * inc - end) > inc * 0.51):
        return None, 'invalid_scan'
    # The archive declares laser_link with forward at zero. Other conventions require TF.
    if scan.get('frame_id') != limits.expected_scan_frame:
        return None, 'unverified_scan_frame'
    observed = []
    for i, value in enumerate(values):
        angle = start + i * inc
        if -span <= angle <= span and number(value) and lower <= value <= upper:
            observed.append((angle, value))
    # A detected near return still establishes a stop when adjacent rays are unknown.
    nearest = min((value for _, value in observed), default=None)
    if nearest is not None and nearest <= limits.stop_range_m:
        return nearest, 'lidar_stop'
    bearings = [-span] + [angle for angle, _ in observed] + [span]
    if max(b - a for a, b in zip(bearings, bearings[1:])) > gap:
        return nearest, 'turn_sweep_unobserved' if turning else 'front_unobserved'
    return nearest, None


class ReplayGate:
    """One independent replay trial; a fault ends the trial and cannot auto-resume."""

    def __init__(self, limits):
        self.limits = limits
        self.fault = None

    def stop(self, reason):
        self.fault = reason
        return dict(decision='stop', reason=reason, evaluated_m_s=0.0, evaluated_rad_s=0.0)

    def evaluate(self, *, now_ns, camera_ns, policy_ns, scan, prompt, candidates, actions,
                 exclusive_source, emergency_stop, target_reached=None):
        if self.fault:
            return self.stop(self.fault)
        if emergency_stop is not False:
            return self.stop('emergency_stop_or_unknown')
        if exclusive_source is not True:
            return self.stop('source_conflict_or_unknown')
        stamps = {'camera': camera_ns, 'policy': policy_ns,
                  'scan': scan.get('stamp_ns') if isinstance(scan, dict) else None}
        if type(now_ns) is not int or now_ns <= 0:
            return self.stop('invalid_clock')
        for source, stamp in stamps.items():
            if type(stamp) is not int or stamp <= 0 or not 0 <= now_ns - stamp <= self.limits.max_age_s * 1e9:
                return self.stop(source + '_missing_stale_or_future')
        if abs(camera_ns - stamps['scan']) > self.limits.max_rgb_scan_skew_s * 1e9:
            return self.stop('sensor_skew')
        if policy_ns != camera_ns:
            return self.stop('policy_observation_mismatch')
        target = select_target(prompt, candidates)
        if target != 'target_unique':
            return self.stop(target)
        if RECORDER_COMMAND.fullmatch(normalized(prompt)):
            if type(target_reached) is not bool:
                return self.stop('arrival_unverified')
            if target_reached:
                return self.stop('target_reached')
        if not isinstance(actions, list) or len(actions) != 24 or not all(
                isinstance(pair, list) and len(pair) == 2 and all(number(x) for x in pair) for pair in actions):
            return self.stop('invalid_policy_horizon')
        linear, angular = actions[0]
        if linear < 0:
            return self.stop('reverse_unsupported')
        if linear == 0 and angular == 0:
            return dict(decision='stationary', reason='policy_zero', evaluated_m_s=0.0, evaluated_rad_s=0.0)
        nearest, failure = sector(scan, self.limits, turning=angular != 0)
        if failure:
            return self.stop(failure)
        v = min(linear, self.limits.speed_cap_m_s)
        w = max(-self.limits.turn_cap_rad_s, min(angular, self.limits.turn_cap_rad_s))
        if nearest <= self.limits.slow_range_m:
            return dict(decision='restricted', reason='lidar_slow', evaluated_m_s=v * self.limits.slow_ratio,
                        evaluated_rad_s=w * self.limits.slow_ratio)
        decision = 'restricted' if (v, w) != (linear, angular) else 'pass'
        return dict(decision=decision, reason='speed_cap' if decision == 'restricted' else 'clear',
                    evaluated_m_s=v, evaluated_rad_s=w)
