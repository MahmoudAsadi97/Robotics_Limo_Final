"""Offline regression tests for RGB-D packet selection and acquisition timestamps."""
from types import SimpleNamespace
import unittest

from course_export import CameraSampler


def message(stamp_ns):
    sec, ns = divmod(stamp_ns, 10**9)
    return SimpleNamespace(header=SimpleNamespace(stamp=SimpleNamespace(sec=sec, nanosec=ns)))


class CameraSamplerTest(unittest.TestCase):
    def setUp(self):
        self.wall = 50_000_000_000
        self.tick = 0
        self.sent = []
        self.s = CameraSampler(lambda topic, msg: self.sent.append((topic, msg)), lambda: self.wall, lambda: self.tick)

    def triplet(self, stamp_ns):
        for topic in (self.s.rgb, self.s.depth, self.s.info):
            self.s.receive(topic, message(stamp_ns))

    def test_outliers_do_not_block_following_valid_samples(self):
        self.triplet(self.wall + 20_000_000_000)
        self.triplet(self.wall - 300_000_000)
        self.assertEqual(self.sent, [])
        self.triplet(self.wall - 15_000_000)
        self.assertEqual([t for t, _ in self.sent], [self.s.info, self.s.depth, self.s.rgb])
        self.triplet(self.wall - 1_000_000)
        self.assertEqual(len(self.sent), 3)
        self.tick += 125_000_000
        self.wall += 125_000_000
        self.triplet(self.wall - 5_000_000)
        self.assertEqual(len(self.sent), 6)

    def test_late_depth_matches_older_color_within_window(self):
        older = self.wall - 135_000_000
        self.s.receive(self.s.rgb, message(older))
        self.s.receive(self.s.rgb, message(self.wall - 5_000_000))
        self.s.receive(self.s.info, message(older))
        self.s.receive(self.s.depth, message(older))
        self.assertEqual(self.s.last_rgb, older)
        self.assertEqual(len(self.sent), 3)

    def test_elapsed_limit_and_clock_step(self):
        self.triplet(self.wall - 10_000_000)
        self.tick += 125_000_000
        self.wall -= 2_000_000_000
        self.triplet(self.wall - 5_000_000)
        self.assertEqual(len(self.sent), 6)
        self.assertEqual(self.s.last_rgb, self.wall - 5_000_000)

    def test_live_cadence_uses_capture_stamps_and_skips_backlog(self):
        self.s = CameraSampler(lambda t, m: self.sent.append(t), lambda: self.wall, lambda: self.tick,
                               minimum_interval_ns=80_000_000, by_capture=True)
        accepted = []
        for i in range(11):
            self.wall += 33_333_333
            self.triplet(self.wall)
            if self.s.last_rgb == self.wall:
                accepted.append(i)
        self.assertEqual(accepted, [0, 3, 6, 9])
        self.wall += 600_000_000
        self.triplet(self.wall)
        self.wall += 33_333_333
        self.triplet(self.wall)
        self.assertEqual(len(self.sent), 5 * 3)

    def test_live_waits_for_near_depth(self):
        self.s.by_capture = True
        self.s.receive(self.s.rgb, message(self.wall))
        self.s.receive(self.s.info, message(self.wall))
        self.s.receive(self.s.depth, message(self.wall-21_000_000))
        self.assertFalse(self.sent)
        self.s.receive(self.s.depth, message(self.wall-2_000_000))
        self.assertEqual(self.s.last_depth, self.wall-2_000_000)


if __name__ == '__main__':
    unittest.main()
