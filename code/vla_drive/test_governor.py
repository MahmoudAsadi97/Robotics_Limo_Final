"""Offline checks for the live LeLaN governor and the socket protocol. No ROS, no GPU."""
import math
import socket
import unittest

import governor as gov
import protocol

LIMITS = gov.load_limits(gov.DEFAULT_LIMITS)
NOW = 10_000_000_000


def scan(front=3.0, rear=3.0, stamp=NOW, frame='laser_link', missing=()):
    ranges = []
    for i in range(361):
        angle = math.radians(i - 180)
        value = front if abs(angle) <= math.radians(30) else (rear if abs(angle) > math.radians(150) else 3.0)
        ranges.append(float('nan') if i in missing else value)
    return gov.scan_dict(frame, stamp, -math.pi, math.pi, math.radians(1.0), 0.02, 12.0, ranges)


def horizon(v, w):
    return [[v, w]] * 24


class Governor(unittest.TestCase):
    def decide(self, g=None, **kw):
        g = g or gov.Governor(LIMITS)
        args = dict(now_ns=NOW, image_ns=NOW, scan=scan(), actions=horizon(0.2, 0.0))
        args.update(kw)
        return g.decide(**args)

    def test_caps_speed_and_turn(self):
        d = self.decide(actions=horizon(0.5, 1.0))
        self.assertEqual((d['decision'], d['v'], d['w']), ('drive', LIMITS.speed_cap_m_s, LIMITS.turn_cap_rad_s))

    def test_tiny_angular_counts_as_straight(self):
        d = self.decide(actions=horizon(0.05, 0.004), scan=scan(missing=range(0, 30)))
        self.assertEqual((d['decision'], d['w']), ('drive', 0.0))

    def test_lidar_stop_ends_and_latches(self):
        g = gov.Governor(LIMITS)
        self.assertEqual(self.decide(g, scan=scan(front=0.35))['reason'], 'lidar_stop')
        self.assertEqual(self.decide(g)['decision'], 'end')

    def test_slow_zone(self):
        d = self.decide(actions=horizon(0.10, 0.0), scan=scan(front=0.5))
        self.assertEqual(d['reason'], 'lidar_slow')
        self.assertAlmostEqual(d['v'], 0.10 * LIMITS.slow_ratio)

    def test_turn_needs_full_sweep_unless_arc(self):
        blind_rear = scan(missing=range(0, 40))
        self.assertEqual(self.decide(actions=horizon(0.05, 0.2), scan=blind_rear)['reason'], 'turn_sweep_unobserved')
        arc = gov.Governor(LIMITS, turn_check='arc')
        self.assertEqual(self.decide(arc, actions=horizon(0.05, 0.2), scan=blind_rear)['decision'], 'drive')
        # A pure rotation still needs the full sweep in arc mode.
        arc = gov.Governor(LIMITS, turn_check='arc')
        self.assertEqual(self.decide(arc, actions=horizon(0.0, 0.2), scan=blind_rear)['reason'], 'turn_sweep_unobserved')

    def test_body_reflection_filter(self):
        body = scan(rear=0.05)
        self.assertEqual(self.decide(actions=horizon(0.05, 0.2), scan=body)['reason'], 'lidar_stop')
        filtered = gov.scan_dict('laser_link', NOW, -math.pi, math.pi, math.radians(1.0), 0.02, 12.0,
                                 body['ranges_m'], self_filter_m=0.10)
        # Filtered returns become unobserved, so a turn is still held until coverage exists.
        self.assertEqual(self.decide(actions=horizon(0.05, 0.2), scan=filtered)['reason'], 'turn_sweep_unobserved')
        arc = gov.Governor(LIMITS, turn_check='arc')
        self.assertEqual(self.decide(arc, actions=horizon(0.05, 0.2), scan=filtered)['decision'], 'drive')

    def test_stale_inputs_hold_then_end(self):
        g = gov.Governor(LIMITS, hold_limit_s=1.0)
        old = NOW - 1_000_000_000
        self.assertEqual(self.decide(g, image_ns=old)['reason'], 'camera_stale')
        self.assertEqual(self.decide(g, now_ns=NOW + 500_000_000, image_ns=old)['decision'], 'hold')
        d = self.decide(g, now_ns=NOW + 1_200_000_000, image_ns=old)
        self.assertEqual((d['decision'], d['reason']), ('end', 'held_too_long:camera_stale'))

    def test_skew_reverse_and_missing_policy_hold(self):
        self.assertEqual(self.decide(image_ns=NOW - 100_000_000)['reason'], 'sensor_skew')
        self.assertEqual(self.decide(actions=horizon(-0.05, 0.0))['reason'], 'reverse_unsupported')
        self.assertEqual(self.decide(actions=None)['reason'], 'policy_unavailable')
        self.assertEqual(self.decide(actions=[[0.1, 0.0]] * 3)['decision'], 'end')
        self.assertEqual(self.decide(actions=horizon(float('nan'), 0.0))['decision'], 'end')

    def test_wrong_scan_frame_holds(self):
        self.assertEqual(self.decide(scan=scan(frame='base_link'))['reason'], 'unverified_scan_frame')

    def test_policy_stop_and_timeout_end(self):
        g = gov.Governor(LIMITS, still_ticks=3)
        for _ in range(2):
            self.assertEqual(self.decide(g, actions=horizon(0.0, 0.0))['reason'], 'policy_zero')
        self.assertEqual(self.decide(g, actions=horizon(0.0, 0.0))['reason'], 'policy_stopped')
        g = gov.Governor(LIMITS, budget_s=1.0)
        self.decide(g)
        self.assertEqual(self.decide(g, now_ns=NOW + 2_000_000_000, image_ns=NOW + 2_000_000_000,
                                     scan=scan(stamp=NOW + 2_000_000_000))['reason'], 'timeout')


class Protocol(unittest.TestCase):
    def test_round_trip_and_limits(self):
        a, b = socket.socketpair()
        with a, b:
            protocol.send(a, dict(id=1, prompt='go'), b'\xff\xd8jpeg')
            header, payload = protocol.receive(b)
            self.assertEqual((header['id'], header['prompt'], payload), (1, 'go', b'\xff\xd8jpeg'))
            protocol.send(a, dict(id=2))
            self.assertEqual(protocol.receive(b)[1], b'')
            with self.assertRaises(ValueError):
                protocol.send(a, dict(id=3), b'x' * (protocol.MAX_PAYLOAD + 1))


if __name__ == '__main__':
    unittest.main()
