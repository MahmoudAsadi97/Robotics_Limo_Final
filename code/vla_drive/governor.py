"""Pure decision rule from one LeLaN horizon to one guarded velocity. No ROS, no device I/O.

The VLA itself chooses the target (that is what the trials measure), so unlike the archived
replay gate this rule does not require a detector. It keeps every other check from
testing/replay/replay_gate.py: fresh camera and scan, bounded camera/scan skew, no reverse,
the speed and turn caps, the LiDAR stop and slow ranges, and observed sector coverage.

Decisions:
    drive  publish (v, w)
    hold   publish zero this tick, keep running (one stale frame, an unobserved sector, ...)
    end    publish zero and finish the trial with `reason` as the outcome
"""
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'testing' / 'replay'))
from replay_gate import Limits, number, sector  # noqa: E402

HORIZON = 24
POLICY_STILL_V = 0.01
POLICY_STILL_W = 0.02
STRAIGHT_BAND_RAD_S = 0.01


def scan_dict(frame_id, stamp_ns, angle_min, angle_max, angle_increment, range_min, range_max, ranges,
              self_filter_m=0.0):
    """Convert a LaserScan to the replay gate's dict. Returns closer than self_filter_m are dropped
    as body reflections (inf). The default 0.0 keeps every return."""
    values = [float('inf') if number(r) and r < self_filter_m else r for r in ranges]
    return dict(frame_id=frame_id, stamp_ns=stamp_ns, angle_min=angle_min, angle_max=angle_max,
                angle_increment=angle_increment, range_min=range_min, range_max=range_max, ranges_m=values)


class Governor:
    """One trial. Call decide() once per control tick with the newest inputs."""

    def __init__(self, limits, *, budget_s=60.0, hold_limit_s=1.0, still_ticks=10, turn_check='full'):
        if turn_check not in ('full', 'arc'):
            raise ValueError('turn_check must be full or arc')
        if not (number(budget_s) and budget_s > 0 and number(hold_limit_s) and hold_limit_s > 0):
            raise ValueError('budget and hold limit must be positive')
        self.limits = limits
        self.budget_ns = int(budget_s * 1e9)
        self.hold_limit_ns = int(hold_limit_s * 1e9)
        self.still_ticks = still_ticks
        self.turn_check = turn_check
        self.start_ns = None
        self.hold_since = None
        self.still = 0
        self.ended = None

    def _end(self, reason):
        self.ended = reason
        return dict(decision='end', reason=reason, v=0.0, w=0.0)

    def _hold(self, now_ns, reason):
        if self.hold_since is None:
            self.hold_since = now_ns
        if now_ns - self.hold_since > self.hold_limit_ns:
            return self._end('held_too_long:' + reason)
        return dict(decision='hold', reason=reason, v=0.0, w=0.0)

    def _coverage(self, scan, linear, angular):
        """Nearest return and coverage failure for the motion actually requested."""
        if angular == 0 or self.turn_check == 'full' or linear <= 0:
            return sector(scan, self.limits, turning=angular != 0)
        # 'arc': forward travel on a curve. Check the front sector widened toward the turn side.
        widened = Limits(**dict(vars(self.limits), front_half_angle_deg=min(90.0, self.limits.front_half_angle_deg * 2)))
        return sector(scan, widened, turning=False)

    def decide(self, *, now_ns, image_ns, scan, actions):
        if self.ended:
            return dict(decision='end', reason=self.ended, v=0.0, w=0.0)
        if type(now_ns) is not int or now_ns <= 0:
            return self._end('invalid_clock')
        if self.start_ns is None:
            self.start_ns = now_ns
        if now_ns - self.start_ns > self.budget_ns:
            return self._end('timeout')
        max_age = int(self.limits.max_age_s * 1e9)
        scan_ns = scan.get('stamp_ns') if isinstance(scan, dict) else None
        for name, stamp in (('camera', image_ns), ('scan', scan_ns)):
            if type(stamp) is not int or not 0 <= now_ns - stamp <= max_age:
                return self._hold(now_ns, name + '_stale')
        if abs(image_ns - scan_ns) > self.limits.max_rgb_scan_skew_s * 1e9:
            return self._hold(now_ns, 'sensor_skew')
        if actions is None:
            return self._hold(now_ns, 'policy_unavailable')
        if not (isinstance(actions, list) and len(actions) == HORIZON and all(
                isinstance(p, (list, tuple)) and len(p) == 2 and all(number(x) for x in p) for p in actions)):
            return self._end('invalid_policy_horizon')
        linear, angular = float(actions[0][0]), float(actions[0][1])
        if abs(angular) <= STRAIGHT_BAND_RAD_S:
            angular = 0.0   # LeLaN rarely outputs exactly zero; same band as lelan_baseline.bearing
        if linear < 0:
            return self._hold(now_ns, 'reverse_unsupported')
        if abs(linear) < POLICY_STILL_V and abs(angular) < POLICY_STILL_W:
            self.still += 1
            self.hold_since = None
            if self.still >= self.still_ticks:
                return self._end('policy_stopped')
            return dict(decision='hold', reason='policy_zero', v=0.0, w=0.0)
        self.still = 0
        nearest, failure = self._coverage(scan, linear, angular)
        if failure == 'lidar_stop':
            return self._end('lidar_stop')
        if failure:
            return self._hold(now_ns, failure)
        self.hold_since = None
        v = min(linear, self.limits.speed_cap_m_s)
        w = max(-self.limits.turn_cap_rad_s, min(angular, self.limits.turn_cap_rad_s))
        if nearest is not None and nearest <= self.limits.slow_range_m:
            return dict(decision='drive', reason='lidar_slow', v=v * self.limits.slow_ratio,
                        w=w * self.limits.slow_ratio)
        return dict(decision='drive', reason='clear' if (v, w) == (linear, angular) else 'speed_cap', v=v, w=w)


def load_limits(path):
    import json
    return Limits(**json.loads(Path(path).read_text()))


DEFAULT_LIMITS = Path(__file__).resolve().parents[2] / 'PROJECT_RECOVERY' / 'config' / 'safety.example.json'
