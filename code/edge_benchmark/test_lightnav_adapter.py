import unittest
from unittest.mock import Mock, call

from lightnav_adapter import LightNav

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "LightNav waypoint arrays require numpy")
class LightNavTests(unittest.TestCase):
    def setUp(self):
        self.adapter = LightNav.__new__(LightNav)
        self.adapter.agent = Mock()
        self.sample = ("Go to the chair in front and stop.", ["frame A", "frame B"])

    def test_each_clip_starts_a_fresh_vln_episode(self):
        waypoints = np.zeros((10, 3))
        self.adapter.agent.predict_waypoints.return_value = (waypoints, "tokens", 12)
        for _ in range(2):
            np.testing.assert_array_equal(self.adapter.predict(self.sample), waypoints)
        text, frames = self.sample
        expected_episode = [call.reset(instruction=text), *[call.observe(f) for f in frames],
                            call.predict_waypoints(text, task_type="vlnce_traj")]
        self.assertEqual(self.adapter.agent.mock_calls, expected_episode * 2)

    def test_rejects_bad_waypoints(self):
        for bad in (np.zeros((1, 3)), np.full((10, 3), np.nan)):
            with self.subTest(shape=bad.shape):
                self.adapter.agent.predict_waypoints.return_value = (bad, "tokens", 12)
                with self.assertRaises(ValueError):
                    self.adapter.predict(self.sample)
