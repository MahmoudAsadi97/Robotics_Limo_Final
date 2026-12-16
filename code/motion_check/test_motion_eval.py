"""Offline checks of the motion acceptance scoring with simulated odometry. No ROS."""
import math
import unittest

import motion_eval as ev

DT = 0.05


def simulate(test, *, gain=1.0, cap=0.10, turn_sign=1.0, timeout=0.5, blocked=False,
             stop_front=None, front0=2.0, lag=0.1, after=None):
    """First-order robot following the profile through an ideal guard with a watchdog."""
    spec = ev.TESTS[test]
    after = after or spec['after']
    t, x, y, yaw, v, w = 10.0, 0.0, 0.0, 0.0, 0.0, 0.0
    odom, cmds, front = [], [], []
    front_now = front0
    for _ in range(10):
        odom.append([t, x, y, yaw, 0.0, 0.0])
        front.append([t, front_now])
        t += DT
    start, last_cmd, zero_t = t, None, None
    total = sum(p[2] for p in spec['phases'])
    end = start + total + 2.0
    while t < end:
        cmd = ev.command_at(test, t - start)
        if cmd is not None and spec['after'] != 'none':
            cmds.append([t, *cmd])
            last_cmd = (t, cmd)
        elif after == 'zero' and spec['after'] != 'none' and t - start < total + ev.ZERO_HOLD_S:
            zero_t = zero_t or t
            cmds.append([t, 0.0, 0.0])
            last_cmd = (t, (0.0, 0.0))
        target_v = target_w = 0.0
        if last_cmd and t - last_cmd[0] <= timeout:
            target_v = min(last_cmd[1][0], cap) * gain
            target_w = last_cmd[1][1] * turn_sign
        if blocked or (stop_front is not None and front_now <= stop_front):
            target_v = 0.0
        alpha = min(1.0, DT / lag)
        v += alpha * (target_v - v)
        w += alpha * (target_w - w)
        if abs(v) < 1e-4:
            v = 0.0
        if abs(w) < 1e-4:
            w = 0.0
        x += v * math.cos(yaw) * DT
        y += v * math.sin(yaw) * DT
        yaw = ev.wrap(yaw + w * DT)
        front_now = front0 - x
        odom.append([t, x, y, yaw, v, w])
        front.append([t, front_now])
        t += DT
    return dict(test=test, after=spec['after'], commands=cmds, zero_sent_t=zero_t, aborted=None,
                odom=odom, front=front, front_before_m=front0, tape_m=None)


def failed(result):
    return sorted(c['check'] for c in result['checks'] if not c['passed'])


class Scoring(unittest.TestCase):
    def test_correct_robot_passes_every_test(self):
        setups = {'idle': {}, 'forward': {}, 'turn-left': {}, 'turn-right': {}, 'speed-cap': {},
                  'command-loss': {}, 'lidar-block': dict(blocked=True, front0=0.30),
                  'lidar-approach': dict(stop_front=0.40, front0=1.0)}
        for test, kwargs in setups.items():
            with self.subTest(test=test):
                result = ev.evaluate(simulate(test, **kwargs))
                self.assertTrue(result['passed'], (test, failed(result), result['measured']))

    def test_forward_measures_about_ten_centimetres(self):
        m = ev.evaluate(simulate('forward'))['measured']
        self.assertAlmostEqual(m['forward_m'], 0.10, delta=0.01)
        self.assertLess(abs(m['lateral_m']), 1e-6)

    def test_inverted_turn_sign_fails(self):
        self.assertIn('turn_direction', failed(ev.evaluate(simulate('turn-left', turn_sign=-1.0))))

    def test_reversed_drive_fails_forward(self):
        self.assertIn('moves_forward', failed(ev.evaluate(simulate('forward', gain=-1.0))))

    def test_missing_speed_cap_fails(self):
        self.assertIn('speed_capped', failed(ev.evaluate(simulate('speed-cap', cap=0.20))))

    def test_missing_watchdog_fails_command_loss(self):
        result = ev.evaluate(simulate('command-loss', timeout=10.0))
        self.assertIn('stops_without_zero', failed(result))

    def test_lidar_not_blocking_fails(self):
        self.assertIn('blocked', failed(ev.evaluate(simulate('lidar-block', front0=0.30))))

    def test_lidar_approach_without_stop_fails(self):
        result = ev.evaluate(simulate('lidar-approach', front0=1.0))
        self.assertIn('stopped_by_safety', failed(result))

    def test_tape_measure_disagreement_fails(self):
        record = simulate('forward')
        record['tape_m'] = 0.20
        self.assertIn('odometry_matches_tape', failed(ev.evaluate(record)))
        record['tape_m'] = 0.105
        self.assertNotIn('odometry_matches_tape', failed(ev.evaluate(record)))

    def test_abort_always_fails(self):
        record = simulate('forward')
        record['aborted'] = 'operator_interrupt'
        self.assertIn('no_abort', failed(ev.evaluate(record)))


class Limits(unittest.TestCase):
    def test_profiles_respect_hard_limits_and_never_reverse(self):
        for name in ev.TESTS:
            spec = ev.validate_profile(name)
            for linear, angular, seconds in spec['phases']:
                self.assertGreaterEqual(linear, 0)
                self.assertLessEqual(seconds, 15)
            if name != 'speed-cap':
                self.assertTrue(all(p[0] <= ev.GUARD_LINEAR for p in spec['phases']))

    def test_abort_reasons(self):
        base = dict(now=1.0, start_pose=(0.0, 0.0), odom_t=1.0, front=1.0, front_t=1.0, driving=True)
        self.assertIsNone(ev.abort_reason('forward', odom=(0.01, 0, 0, 0.05, 0), **base))
        self.assertEqual(ev.abort_reason('forward', odom=(0, 0, 0, 0.2, 0), **base), 'speed_above_guard_limit')
        self.assertEqual(ev.abort_reason('forward', odom=(0, 0, 0, -0.05, 0), **base), 'unexpected_reverse')
        self.assertEqual(ev.abort_reason('forward', odom=(0.3, 0, 0, 0.05, 0), **base), 'distance_limit')
        self.assertEqual(ev.abort_reason('forward', odom=None, **base), 'odometry_stale')
        near = dict(base, front=0.1)
        self.assertEqual(ev.abort_reason('forward', odom=(0, 0, 0, 0.05, 0), **near), 'front_obstacle_too_close')
        stale = dict(base, front_t=0.0)
        self.assertEqual(ev.abort_reason('forward', odom=(0, 0, 0, 0.05, 0), **stale), 'scan_stale')
        # A pure turn does not need the front sector.
        self.assertIsNone(ev.abort_reason('turn-left', odom=(0, 0, 0, 0, 0.3), **stale))

    def test_front_sector(self):
        ranges = [0.2] + [2.0] * 9 + [0.9] + [2.0] * 9 + [0.2]
        step = math.radians(9)
        self.assertAlmostEqual(ev.front_min(-math.radians(90), step, ranges, 0.05, 10.0), 0.9)
        self.assertIsNone(ev.front_min(-0.1, 0.01, [float('inf')] * 21, 0.05, 10.0))

    def test_command_schedule(self):
        self.assertEqual(ev.command_at('forward', 0.0), (0.05, 0.0))
        self.assertEqual(ev.command_at('forward', 1.99), (0.05, 0.0))
        self.assertIsNone(ev.command_at('forward', 2.0))


if __name__ == '__main__':
    unittest.main()
