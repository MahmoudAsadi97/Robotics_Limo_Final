import math
from types import SimpleNamespace as Record
import unittest
from stamped_scan_interlock import StampedScanInterlock, ZERO


T = 100_000_000_000
V = (.10, 0., 0., 0., 0., 0.)


def clock(n):
    return dict(ros_now_ns=T + n, monotonic_ns=n)


def scan(n, valid=True):
    return Record(header=Record(frame_id='laser_link', stamp=Record(sec=100, nanosec=n)),
                  ranges=[1.] * 181 if valid else [math.nan] * 181, angle_min=-math.pi/2,
                  angle_max=math.pi/2, angle_increment=math.pi/180, range_min=.03, range_max=12.)


class StampedInterlockTests(unittest.TestCase):
    def setUp(self):
        self.guard = StampedScanInterlock()
        self.assertTrue(self.guard.on_scan(scan(1), **clock(1)))
        self.assertTrue(self.guard.rearm(**clock(2)))

    def test_latest_intent_single_use_and_no_acceleration(self):
        g=self.guard
        self.assertEqual(g.offer(T+3,V,**clock(4)),V)
        slow=(.04,0.,0.,0.,0.,0.)
        self.assertEqual(g.filtered(T+3,slow,**clock(6)),slow)
        self.assertEqual(g.filtered(T+3,slow,**clock(7)),ZERO)
        self.assertIsNone(g.offer(T+3,V,**clock(8)))
        for n,bad in ((10,(.11,0.,0.,0.,0.,0.)),(14,(-.05,0.,0.,0.,0.,0.)),(18,(.05,0.,0.,0.,0.,.9))):
            self.assertEqual(g.offer(T+n,V,**clock(n)),V)
            self.assertEqual(g.filtered(T+n,bad,**clock(n+1)),ZERO)

    def test_pre_fault_command_and_delayed_monitor_after_rearm(self):
        g=self.guard
        self.assertEqual(g.offer(T+3,V,**clock(4)),V)
        self.assertFalse(g.on_scan(scan(5,False), **clock(5)))
        self.assertFalse(g.rearm(**clock(6)))
        self.assertTrue(g.on_scan(scan(7), **clock(7)))
        self.assertTrue(g.rearm(**clock(8)))
        self.assertEqual(g.filtered(T+3,V,**clock(9)),ZERO)
        for t in (T+3,T+7,T+8,T+50,None):
            self.assertIsNone(g.offer(t,V,**clock(10)))
        self.assertEqual(g.offer(T+11,V,**clock(12)),V)
        self.assertEqual(g.filtered(T+11,V,**clock(13)),V)

    def test_out_of_order_monitor_and_stale_or_mutated_stamp(self):
        g=self.guard
        self.assertEqual(g.offer(T+3,V,**clock(4)),V)
        self.assertEqual(g.offer(T+5,V,**clock(6)),V)
        self.assertEqual(g.filtered(T+3,V,**clock(7)),ZERO)
        self.assertEqual(g.filtered(T+5,V,**clock(8)),ZERO)
        self.assertEqual(g.offer(T+9,V,**clock(10)),V)
        self.assertEqual(g.filtered(T+11,V,**clock(12)),ZERO)
        for n in (100_000_000,200_000_000,300_000_000):
            self.assertTrue(g.on_scan(scan(n),**clock(n)))
        self.assertIsNone(g.offer(T+20,V,**clock(300_000_001)))

    def test_command_silence_while_scans_continue(self):
        g=self.guard; self.assertEqual(g.offer(T+3,V,**clock(3)),V)
        self.assertEqual(g.filtered(T+3,V,**clock(4)),V)
        for n in (100_000_000,200_000_000):
            self.assertTrue(g.on_scan(scan(n),**clock(n)))
            self.assertTrue(g.tick(**clock(n)))
        self.assertFalse(g.tick(**clock(260_000_000)))
        self.assertEqual(g.reason,'command_silence')

    def test_time_and_scan_regression_revoke_pending(self):
        g=self.guard; self.assertEqual(g.offer(T+3,V,**clock(10)),V)
        self.assertEqual(g.filtered(T+3,V,**clock(9)),ZERO)
        self.assertFalse(g.tick(**clock(11)))


if __name__ == '__main__':
    unittest.main()
