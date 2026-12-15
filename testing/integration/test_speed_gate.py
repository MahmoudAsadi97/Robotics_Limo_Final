import math
from types import SimpleNamespace
import unittest

import speed_gate


class Limits(unittest.TestCase):
    def setUp(self):
        self.command = SimpleNamespace(linear=SimpleNamespace(x=.09,y=0.,z=0.),
                                       angular=SimpleNamespace(x=0.,y=0.,z=-.25))

    def test_limit_never_accelerates(self):
        self.assertEqual(speed_gate.bounded(self.command,50),(.05,-.25))
        self.assertEqual(speed_gate.bounded(self.command,100),(.09,-.25))
        self.command.linear.x=0.
        self.assertEqual(speed_gate.bounded(self.command,100),(0.,-.25))

    def test_limits_fail_closed(self):
        for bad in (None, True, 0, 49, 101, 80., '90'):
            with self.assertRaises(ValueError):
                speed_gate.bounded(self.command,bad)
        for bad in (-.01, math.nan, math.inf):
            self.command.linear.x=bad
            with self.assertRaises(ValueError):
                speed_gate.bounded(self.command,80)
        self.command.linear.x=0.
        self.command.angular.z=.31
        with self.assertRaises(ValueError):
            speed_gate.bounded(self.command,80)

    def test_expiry_latches_once_and_cannot_restart(self):
        from unittest.mock import Mock, patch
        gate = speed_gate.Gate.__new__(speed_gate.Gate)
        gate.cap, gate.until, gate.latched = 80, 5, False
        gate.output, gate.feedback, gate.node = Mock(), Mock(), Mock()
        gate.twist, gate.integer = Mock(), Mock()
        with patch.object(speed_gate.time,'monotonic_ns',return_value=5):
            self.assertFalse(gate.check())
            gate.apply(self.command, {})
            gate.limit(SimpleNamespace(data=100), {})
        self.assertTrue(gate.latched)
        gate.output.publish.assert_called_once_with(gate.twist.return_value)
        gate.integer.assert_called_once_with(data=0)
        self.assertEqual(gate.cap,80)
