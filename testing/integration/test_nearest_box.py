import unittest
import numpy as np
from nearest_box import rank


class CameraRangeTest(unittest.TestCase):
    def setUp(self):
        self.depth = np.ones((100, 160))
        self.boxes = [{'box': [70, 40, 90, 60]}, {'box': [10, 30, 50, 70]}]
        self.intrinsics = (250., 250., 80., 50.)

    def test_smaller_and_lower_scoring_box_can_be_closer(self):
        self.boxes[0]['score'] = .18
        self.boxes[1]['score'] = .89
        self.depth[:, :55] = 2.
        estimates, selected = rank(self.boxes, self.depth, self.intrinsics)
        self.assertEqual(selected, 0)
        self.assertLess(estimates[0][2], estimates[1][0])

    def test_unmeasured_candidate_prevents_selection(self):
        self.depth[:, :55] = 0.
        self.assertIsNone(rank(self.boxes, self.depth, self.intrinsics)[1])

    def test_overlapping_range_intervals_prevent_selection(self):
        self.assertIsNone(rank(self.boxes*2, self.depth, self.intrinsics)[1])

    def test_empty_scene(self):
        self.assertEqual(rank([], self.depth, self.intrinsics), ([], None))
