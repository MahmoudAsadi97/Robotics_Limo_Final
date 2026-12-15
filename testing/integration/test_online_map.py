"""Simulated scans from empty grids, no ROS or physical devices."""
import math
import unittest

import numpy as np

from search_course import current_grid, distance, next_view, run_search
from search_demo import Simulator
from search_world import LAYOUTS, PLACEMENTS, World


class OnlineMap(unittest.TestCase):
    def test_grid_is_current(self):
        start = 10**10
        self.assertFalse(current_grid(start, start, start+1))
        self.assertFalse(current_grid(start+1, start, start+7*10**9))
        self.assertFalse(current_grid(start+2, start, start+1))
        self.assertTrue(current_grid(start+1, start, start+10**9))

    def test_occluded_cells_and_separate_runs(self):
        for layout in LAYOUTS:
            scene = World(layout, 'hidden')
            self.assertTrue((scene.map.data == -1).all())
            scene.scan((0.,0.,0.))
            col,row = scene.known.index(scene.point)
            self.assertEqual(scene.known.cells[row,col], -1)
            for i in range(8):
                self.assertFalse(scene.visible((0.,0.,i*math.pi/4)))
            scene.scan((*scene.point, 0.))
            self.assertEqual(scene.known.cells[row,col], 0)
            self.assertTrue((World(layout, 'hidden').map.data == -1).all())

    def test_first_view_is_independent_of_unseen_object(self):
        for layout in LAYOUTS:
            a = Simulator('chair',layout=layout,placement='absent')
            b = Simulator('cup',layout=layout,placement='hidden')
            self.assertTrue(np.array_equal(a.map.data, b.map.data))
            self.assertEqual(next_view(a,[a.pose()]),next_view(b,[b.pose()]))
            a.map.data[:] = -1
            self.assertIsNone(next_view(a,[a.pose()]))

    def test_same_instruction_different_rooms(self):
        paths = set()
        for layout in LAYOUTS:
            for placement in PLACEMENTS:
                with self.subTest(layout=layout,placement=placement):
                    sim = Simulator('red backpack',layout=layout,placement=placement)
                    known = np.count_nonzero(sim.map.data>=0)
                    navigate = sim.navigate
                    def verify(goal, watch_target):
                        self.assertTrue(sim.space.clear(sim.pose(),goal))
                        navigate(goal,watch_target)
                    sim.navigate = verify
                    result = run_search(sim,'find a red backpack')
                    self.assertEqual(result,'not_found' if placement=='absent' else 'found')
                    self.assertLessEqual(sim.travel,8.)
                    self.assertTrue(np.allclose(sim.pose(), (0.,0.,0.)))
                    if placement == 'hidden':
                        self.assertGreater(np.count_nonzero(sim.map.data>=0),known)
                        self.assertIsNotNone(sim.last_seen)
                        path = tuple(e['goal'] for e in sim.events if e['event']=='exploring')
                        self.assertTrue(path)
                        paths.add(path)
                        arrived, = [e for e in sim.events if e['event']=='target_reached']
                        self.assertAlmostEqual(distance(arrived['pose'],sim.point),.65)
        self.assertEqual(len(paths),len(LAYOUTS))
