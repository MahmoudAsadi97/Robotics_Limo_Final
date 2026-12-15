"""Synthetic motion, geometry and perception tests. No ROS graph or hardware."""
import json
import math
import struct
import time
import unittest
from unittest.mock import Mock, patch

import numpy as np

import course_export
from final_vision import optical_points
from search_course import SEARCH_TOPIC, validate_observation
from search_course import FreeSpace, next_view, run_search, target_from_instruction
from search_demo import Simulator
from search_perception import regions


class MissionTests(unittest.TestCase):
    def test_instruction(self):
        for text, expected in [('Go for the black box and come back.', 'black box'),
                               ('find an orange cup', 'orange cup'),
                               ('look for a blue bottle and return home', 'blue bottle')]:
            self.assertEqual(target_from_instruction(text), expected)
        for text in ['drive forward', 'find the', 'go to it', 'find box or mug', 'find a chair then turn']:
            with self.assertRaises(ValueError):
                target_from_instruction(text)

    def test_occlusion_and_reverse_route(self):
        sim = Simulator('black box')
        for i in range(8):
            self.assertFalse(sim.visible())
            sim.spin(math.pi/4)
        self.assertEqual(run_search(sim, 'go to the black box'), 'found')
        goals = [e['goal'] for e in sim.events if 'goal' in e]
        self.assertTrue(np.allclose([p[:2] for p in goals], [(1.25, 0), (1.25, .7), (1.25, 0), (0, 0)]))
        self.assertAlmostEqual(sim.travel, 3.9)
        self.assertEqual(sim.events[-1]['event'], 'returned_home')
        self.assertTrue(np.allclose(sim.pose(), (0, 0, 0)))

    def test_visible_at_home(self):
        sim = Simulator('blue bottle', placement='visible')
        self.assertEqual(run_search(sim, 'find blue bottle'), 'found')
        self.assertAlmostEqual(sim.travel, 2.3)
        self.assertFalse(any(e['event'] in ['scanning', 'exploring'] for e in sim.events))

    def test_absence_returns(self):
        sim = Simulator('backpack', placement='absent')
        self.assertEqual(run_search(sim, 'find backpack'), 'not_found')
        self.assertLessEqual(sim.travel, 8)
        self.assertGreater(sim.travel, 0)
        self.assertLessEqual(sum(e['event']=='exploring' for e in sim.events), 3)
        self.assertTrue(np.allclose(sim.pose(), (0, 0, 0)))

    def test_no_blind_approach(self):
        for frames in [[[(1., 0.)], []], [[(1., 0.)]*2]*2, [[(1., 0.)], [(2., 0.)]]]:
            sim = Simulator('cup')
            sim.observe = lambda: frames
            with self.assertRaises(ValueError):
                run_search(sim, 'find a cup')
            self.assertEqual(sim.travel, 0)

    def test_ambiguity_after_confirmation(self):
        sim = Simulator('blue bottle', placement='visible')
        sim.observe = Mock(side_effect=[[[sim.point]]*2, [[sim.point, (1., 0.)]]*2])
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            run_search(sim, 'find blue bottle')
        self.assertEqual(sim.travel, 0)

    def test_lost_during_approach_no_return(self):
        sim = Simulator('blue bottle', placement='visible')
        sim.visible = lambda: sim.travel < .5
        with self.assertRaisesRegex(RuntimeError, 'lost'):
            run_search(sim, 'find blue bottle')
        self.assertEqual(sim.phase, 'approaching')

    def test_blocked_return(self):
        sim = Simulator('blue bottle', placement='visible')
        def change(phase, **details):
            sim.phase = phase
            if phase == 'target_reached':
                sim.space.cells[60,70] = 100
        sim.state = change
        with self.assertRaisesRegex(ValueError, 'blocked'):
            run_search(sim, 'find blue bottle')
        self.assertAlmostEqual(sim.travel, 1.15)

    def test_no_success_when_nav_drifts(self):
        sim = Simulator('blue bottle', placement='visible')
        original = sim.navigate
        def drift(goal, watch_target):
            original(goal, watch_target)
            if not watch_target:
                sim.current = (.15, 0, 0)
        sim.navigate = drift
        with self.assertRaisesRegex(ValueError, 'tolerance'):
            run_search(sim, 'find blue bottle')
        self.assertEqual(sim.phase, 'returning_home')

    def test_radius_and_reserve(self):
        sim = Simulator('cup')
        sim.observe = lambda: [[(3.83, 0.)]]*2
        self.assertEqual(run_search(sim, 'find a cup'), 'outside_course')
        self.assertEqual(sim.travel, 0)
        sim = Simulator('blue bottle', placement='visible')
        sim.travel = 6.
        self.assertEqual(run_search(sim, 'find blue bottle'), 'insufficient_return_budget')
        self.assertEqual(sim.travel, 6.)
        sim.travel = 0.
        sim.deadline = time.monotonic()+30
        self.assertIsNone(next_view(sim, [sim.pose()]))

    def test_unknown_cells_and_rotated_origin(self):
        grid = Simulator('cup').map
        q = grid.info.origin.orientation
        q.w = q.z = math.sqrt(.5)
        grid.info.origin.position.x = 3.
        space = FreeSpace(grid)
        self.assertTrue(space.clear((0,0), (0,1.25)))
        space.cells[60,70] = -1
        self.assertFalse(space.clear((0,0), (0,1.25)))
        grid.header.frame_id = 'odom'
        with self.assertRaises(ValueError):
            FreeSpace(grid)


class PerceptionTests(unittest.TestCase):
    def test_search_only_bridge(self):
        obs = dict(frame='camera', target='cup', stamp_ns=1, rgb_stamp_ns=2,
                   points=[[0.,0.,1.]], scores=[.33])
        header = json.dumps(dict(topic=SEARCH_TOPIC)).encode()
        body = json.dumps(obs).encode()
        data = bytearray(struct.pack('!II',len(header),len(body))+header+body)
        with self.assertRaises(ValueError):
            list(course_export.receive_observations(data.copy()))
        with patch.object(course_export, 'OBSERVATIONS', SEARCH_TOPIC):
            part = data[:-1]
            self.assertEqual(list(course_export.receive_observations(part)), [])
            part.extend(data[-1:])
            result, = course_export.receive_observations(part)
            validate_observation(json.loads(result), 'cup')
        for change in (dict(target='bottle'), dict(scores=[.29]), dict(scores=[]),
                       dict(error='depth'), dict(rgb_stamp_ns=60000000), dict(points=[[0,0,-1]])):
            with self.assertRaises(ValueError):
                validate_observation(dict(obs, **change), 'cup')

    def test_black_box_filters(self):
        rgb = np.zeros((480,640,3), np.uint8)
        row = dict(query='a black box', score=.32, xyxy=[20,20,90,90])
        self.assertEqual(len(regions(rgb,'black box',[row,row])), 1)
        self.assertFalse(regions(rgb,'black box',[row,dict(row,query='a chair')]))
        self.assertFalse(regions(rgb+255,'black box',[row]))

    def test_other_name_score_depth(self):
        rgb = np.full((480,640,3),255,np.uint8)
        row = dict(query='cup', score=.30, xyxy=[300,220,340,260])
        kept = regions(rgb,'cup',[row,dict(row, score=.29),dict(row,query='bottle')])
        self.assertEqual(len(kept),1)
        depth = np.ones((480,640))
        cal = (500,500,320,240)
        self.assertAlmostEqual(optical_points(rgb,depth,cal,kept)[0][2],1.,places=3)
        with self.assertRaises(ValueError):
            optical_points(rgb,depth*0,cal,kept)


class StationaryPhase(unittest.TestCase):
    def test_no_search_on_fault_during_hold(self):
        from search_course import start_search
        sim = Simulator('blue bottle', placement='visible')
        sim.stationary_tick = Mock(side_effect=[None, RuntimeError('stop')])
        with self.assertRaisesRegex(RuntimeError, 'stop'):
            start_search(sim, 'find blue bottle')
        self.assertEqual(sim.travel, 0)
        self.assertEqual(sim.phase, 'stationary_check')

    def test_hold_before_search(self):
        import search_course
        sim = Simulator('black box')
        sim.stationary_tick = Mock()
        with patch.object(search_course.time, 'monotonic', side_effect=[0, .1, 9.99, 10.]), \
                patch.object(search_course, 'run_search', return_value='found') as run:
            self.assertEqual(search_course.start_search(sim, 'find black box'), 'found')
            run.assert_called_once_with(sim, 'find black box')
        self.assertEqual([e.get('remaining_s') for e in sim.events], [10, 1, None])
        self.assertEqual(sim.events[-1]['elapsed_s'], 10.)
