"""Synthetic geometry tests. Positive and ambiguous scenes use real angular metadata."""
import math
import unittest
from analyze import rays, score


def scene(front=lambda a: 0.6 / math.cos(math.radians(a)) if abs(a) <= 14 else 2.0,
          wall=lambda a: 0.5 / math.sin(math.radians(a)), direction=1):
    start = math.radians(-110)
    inc = math.radians(220 / 262)
    ranges = []
    for i in range(263):
        a = direction * math.degrees(start + i * inc)
        ranges.append(wall(a) if abs(a - 90) <= 30 else front(a))
    return dict(angle_min=start, angle_max=-start, angle_increment=inc, range_min=.03,
                range_max=12, beams=len(ranges), frame_id='laser_link', ranges_m=ranges)


class GeometryTests(unittest.TestCase):
    def test_both_surfaces_with_and_without_reference(self):
        rows = [scene()] * 6
        r = score(rows)
        self.assertEqual(r['status'], 'geometry_consistent_without_independent_metric_reference')
        self.assertAlmostEqual(r['front_box']['median_distance_m'], 0.6)
        self.assertAlmostEqual(r['left_wall']['median_distance_m'], 0.5)
        self.assertEqual(score(rows, .6, .5)['status'], 'geometry_consistent_both_references_within_tolerance')
        self.assertEqual(score(rows, None, .51)['status'], 'geometry_consistent_one_reference_within_tolerance')
        mismatched = score(rows, .8, .4)
        self.assertEqual(mismatched['status'], 'geometry_consistent_reference_mismatch')
        self.assertAlmostEqual(mismatched['front_box']['comparison']['signed_error_m'], -.2)
        self.assertAlmostEqual(mismatched['left_wall']['comparison']['signed_error_m'], .1)
        self.assertAlmostEqual(mismatched['front_box']['comparison']['error_m'], .2)

    def test_unreflective_box_is_unknown_and_left_is_still_scored(self):
        row = scene(front=lambda a: None if abs(a) <= 15 else 2.0)
        r = score([row] * 4, .6, .5)
        self.assertFalse(r['geometry_consistent'])
        self.assertFalse(r['front_box']['supported'])
        self.assertIsNone(r['front_box']['median_distance_m'])
        self.assertIsNone(r['front_box']['comparison'])
        self.assertTrue(r['left_wall']['comparison']['within_tolerance'])

    def test_unobserved_wall_and_wrong_side(self):
        for row in (scene(wall=lambda a: None), scene(direction=-1)):
            r = score([row] * 4)
            self.assertTrue(r['front_box']['supported'])
            self.assertFalse(r['left_wall']['supported'])
            self.assertFalse(r['geometry_consistent'])

    def test_continuous_frontal_wall_and_missing_flanks(self):
        front_wall = scene(front=lambda a: 0.6 / math.cos(math.radians(a)) if abs(a) <= 70 else 2.)
        hidden_edges = scene(front=lambda a: (0.6 / math.cos(math.radians(a)) if abs(a) <= 14
                                             else None if abs(a) < 40 else 2.))
        for row in (front_wall, hidden_edges):
            self.assertFalse(score([row] * 4)['front_box']['supported'])

    def test_ring_and_isolated_returns(self):
        ring = score([scene(front=lambda a: .6, wall=lambda a: .6)] * 4)
        self.assertFalse(ring['left_wall']['supported'])
        self.assertFalse(ring['front_box']['supported'])
        one = scene(front=lambda a: .6 if abs(a) < .3 else None, wall=lambda a: .5 if abs(a - 90) < .5 else None)
        self.assertFalse(score([one] * 4)['geometry_consistent'])

    def test_slanted_surfaces_and_offset_box(self):
        tilted = scene(front=lambda a: .60 / math.cos(math.radians(a - 25)) if abs(a) <= 13 else 2.,
                       wall=lambda a: .50 / math.cos(math.radians(a - 65)))
        r = score([tilted] * 4)
        self.assertFalse(r['front_box']['supported'])
        self.assertFalse(r['left_wall']['supported'])
        offcenter = scene(front=lambda a: .60 / math.cos(math.radians(a)) if -3 <= a <= 25 else 2.)
        self.assertFalse(score([offcenter] * 4)['front_box']['supported'])

    def test_driver_rounding_of_last_beam(self):
        # Previously captured 008 metadata. Its last sample is 1/6 of a bin below angle_max.
        row = dict(scene(), angle_min=-1.919862151145935, angle_max=1.919862151145935,
                   angle_increment=0.014646119438111782)
        self.assertEqual(len(rays(row)), 263)
        self.assertTrue(score([row] * 5)['geometry_consistent'])
        with self.assertRaises(ValueError):
            rays(dict(row, angle_max=row['angle_max'] + 2 * row['angle_increment']))

    def test_stability_and_malformed_scans(self):
        rows = [scene()] * 2 + [scene(wall=lambda a: .8 / math.sin(math.radians(a)))] * 2
        self.assertFalse(score(rows)['geometry_consistent'])
        self.assertFalse(score([scene()] * 2)['geometry_consistent'])
        broken = scene()
        broken['ranges_m'][0] = float('nan')
        for row in (broken, dict(scene(), frame_id='base_link'), dict(scene(), angle_increment=-.2)):
            self.assertFalse(score([row] * 3)['geometry_consistent'])


if __name__ == '__main__':
    unittest.main()
