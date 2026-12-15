import math
from types import SimpleNamespace
import unittest

from scan_interlock import NS, ZERO, ScanInterlock


REQUEST = (0.08, -0.02, 0.01, 0.002, 0.004, -0.03)


def clocks(offset=0, mono_offset=None):
    return dict(ros_now_ns=NS + offset, monotonic_ns=20 * NS + (offset if mono_offset is None else mono_offset))


def scan(offset=0, ranges=None, frame='laser_link'):
    sec, ns = divmod(NS + offset, NS)
    header = SimpleNamespace(stamp=SimpleNamespace(sec=sec, nanosec=ns), frame_id=frame)
    return SimpleNamespace(header=header, range_min=0.03, range_max=12.0, angle_min=-math.pi/2,
                           angle_max=math.pi/2, angle_increment=math.pi/6,
                           ranges=[2.0] * 7 if ranges is None else ranges)


def armed():
    guard = ScanInterlock()
    assert guard.on_scan(scan(), **clocks()) and guard.rearm(**clocks())
    return guard


class ScanInterlockTests(unittest.TestCase):
    def test_boot_zero_all_axes_until_scan_then_explicit_rearm(self):
        guard = ScanInterlock()
        self.assertFalse(guard.tick(**clocks()))
        self.assertFalse(guard.rearm(**clocks()))
        self.assertEqual(guard.filter_command(REQUEST, **clocks()), ZERO)
        self.assertTrue(guard.on_scan(scan(), **clocks()))
        self.assertFalse(guard.armed)
        self.assertEqual(guard.filter_command(REQUEST, **clocks()), ZERO)
        self.assertTrue(guard.rearm(**clocks()))
        self.assertTrue(guard.tick(**clocks()))
        self.assertEqual(guard.filter_command(REQUEST, **clocks()), REQUEST)
        self.assertEqual(guard.filter_command(ZERO, **clocks()), ZERO)

    def test_all_nan_scan_immediately_invalidates_recent_good_scan_and_latches(self):
        guard = armed()
        self.assertFalse(guard.on_scan(scan(10, [math.nan] * 7), **clocks(10)))
        self.assertEqual(guard.reason, 'insufficient_front_returns')
        self.assertFalse(guard.rearm(**clocks(11)))
        for t in range(12, 31):
            self.assertEqual(guard.filter_command(REQUEST, **clocks(t)), ZERO)
        self.assertFalse(guard.on_scan(scan(5), **clocks(31)))  # delayed pre-fault scan
        self.assertTrue(guard.on_scan(scan(40), **clocks(41)))
        self.assertEqual(guard.filter_command(REQUEST, **clocks(42)), ZERO)
        self.assertTrue(guard.rearm(**clocks(43)))
        self.assertEqual(guard.filter_command(ZERO, **clocks(44)), ZERO)
        self.assertEqual(guard.filter_command(REQUEST, **clocks(45)), REQUEST)

    def test_pipeline_latency_longer_than_period_still_recovers_after_a_fault(self):
        period, latency = 100_000_000, 105_000_000
        guard = ScanInterlock()
        self.assertTrue(guard.on_scan(scan(-latency), **clocks()))
        self.assertTrue(guard.rearm(**clocks()))
        self.assertFalse(guard.on_scan(scan(period-latency, [math.nan]*7), **clocks(period)))
        self.assertFalse(guard.on_scan(scan(2*period-latency), **clocks(2*period)))
        self.assertFalse(guard.rearm(**clocks(2*period)))
        self.assertTrue(guard.on_scan(scan(3*period-latency), **clocks(3*period)))
        self.assertEqual(guard.filter_command(REQUEST, **clocks(3*period)), ZERO)
        self.assertTrue(guard.rearm(**clocks(3*period)))
        self.assertEqual(guard.filter_command(REQUEST, **clocks(3*period)), REQUEST)

    def test_wrong_frame_empty_and_malformed_payloads_veto_cached_good(self):
        for changes in ({'header':scan(1, frame='other').header}, {'ranges':[]}, {'angle_increment':0.0},
                        {'angle_max':4.0}, {'angle_min':math.nan}, {'range_min':-1.0}, {'range_max':math.inf},
                        {'ranges':[2.0,2.0,2.0,2.0,2.0,2.0,'invalid']}, {'ranges':None}):
            with self.subTest(changes=changes):
                guard, invalid = armed(), scan(1)
                for key, value in changes.items():
                    setattr(invalid, key, value)
                self.assertFalse(guard.on_scan(invalid, **clocks(1)))
                self.assertFalse(guard.rearm(**clocks(2)))
                self.assertEqual(guard.filter_command(REQUEST, **clocks(3)), ZERO)

    def test_metadata_must_cover_both_front_bearings_with_indexed_rays(self):
        for start, end, increment, values in ((-1, 1, 1, [math.nan, 2.0, math.nan]),
                                              (-60, 0, 60, [math.nan, 2.0]),
                                              (-60, 60, 60, [math.nan, 2.0, math.nan]),
                                              (-60, 20, 10, [2.0]*9), (0, 60, 10, [2.0]*7)):
            with self.subTest(start=start, end=end, increment=increment):
                guard, incoming = armed(), scan(1, ranges=values)
                incoming.angle_min, incoming.angle_max, incoming.angle_increment = map(
                    math.radians, (start, end, increment))
                self.assertFalse(guard.on_scan(incoming, **clocks(1)))
                self.assertEqual(guard.filter_command(REQUEST, **clocks(1)), ZERO)
        # Final center is 26 degrees while declared upper limit is 30. The 4-degree
        # difference is smaller than one 14-degree bin; a single centerward return suffices.
        valid = scan(ranges=[math.nan, math.nan, 0.5, math.nan, math.nan])
        valid.angle_min, valid.angle_max, valid.angle_increment = map(math.radians, (-30, 30, 14))
        self.assertTrue(ScanInterlock().on_scan(valid, **clocks()))

    def test_requires_finite_in_range_front_returns_even_with_finite_side_returns(self):
        for value in (math.nan, math.inf, -math.inf, 0.0, 20.0):
            with self.subTest(value=value):
                guard = ScanInterlock()
                self.assertFalse(guard.on_scan(scan(ranges=[2,2,value,value,value,2,2]), **clocks()))
        for v in (0.03, 12.0):
            guard = ScanInterlock(min_front_returns=2)
            self.assertFalse(guard.on_scan(scan(ranges=[2,2,math.nan,v,math.inf,2,2]), **clocks()))
            self.assertTrue(guard.on_scan(scan(1, ranges=[2,2,v,math.nan,v,2,2]), **clocks(1)))

    def test_rejects_stale_future_duplicate_source_and_invalid_header_time(self):
        for stamp in (-250_000_001, 2, 0):
            with self.subTest(stamp=stamp):
                guard = armed()
                self.assertFalse(guard.on_scan(scan(stamp), **clocks(1)))
                self.assertEqual(guard.filter_command(REQUEST, **clocks(1)), ZERO)
        for sec, ns in ((0,0), (1,NS), (True,0), (1,-1)):
            incoming = scan(1)
            incoming.header.stamp = SimpleNamespace(sec=sec, nanosec=ns)
            self.assertFalse(ScanInterlock().on_scan(incoming, **clocks(1)))

    def test_command_source_clock_age_and_timer_monotonic_receive_age(self):
        guard = armed()
        self.assertTrue(guard.tick(**clocks(250_000_000)))
        self.assertEqual(guard.filter_command(REQUEST, **clocks(250_000_001)), ZERO)
        self.assertEqual(guard.reason, 'scan_stale')
        guard = armed()
        self.assertFalse(guard.tick(**clocks(0,250_000_001)))
        self.assertEqual(guard.reason, 'scan_receipt_timeout')
        self.assertFalse(guard.rearm(**clocks(0,250_000_002)))

    def test_old_source_expires_even_when_its_receipt_was_recent(self):
        guard = ScanInterlock()
        self.assertTrue(guard.on_scan(scan(-200_000_000), **clocks()))
        self.assertTrue(guard.rearm(**clocks()))
        self.assertFalse(guard.tick(**clocks(50_000_001)))

    def test_long_gap_on_scan_and_clock_regressions_cannot_keep_interlock_armed(self):
        guard = armed()
        self.assertFalse(guard.on_scan(scan(300_000_000), **clocks(300_000_000)))
        self.assertFalse(guard.rearm(**clocks(300_000_001)))
        self.assertTrue(guard.on_scan(scan(310_000_000), **clocks(320_000_000)))
        self.assertFalse(guard.tick(**clocks(320_000_000)))
        for bad in (clocks(-1,1), clocks(1,-1), dict(ros_now_ns=0,monotonic_ns=0)):
            with self.subTest(bad=bad):
                guard = armed()
                self.assertFalse(guard.tick(**bad))
                self.assertEqual(guard.filter_command(REQUEST, **clocks(10)), ZERO)

    def test_invalid_six_axis_command_stops_and_latches(self):
        for request in ([1], [True]*6, [float('nan')]*6, [float('inf')]*6, None):
            with self.subTest(request=request):
                guard = armed()
                self.assertEqual(guard.filter_command(request, **clocks()), ZERO)
                self.assertEqual(guard.reason, 'invalid_command')
                self.assertFalse(guard.rearm(**clocks()))

    def test_rejects_invalid_configuration(self):
        for options in ({'expected_frame':' '}, {'min_front_returns':0}, {'min_front_returns':True},
                        {'max_age_s':0}, {'max_age_s':float('nan')}, {'max_age_s':float('inf')}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                ScanInterlock(**options)


if __name__ == '__main__':
    unittest.main()
