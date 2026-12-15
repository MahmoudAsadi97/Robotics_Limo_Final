import math
import unittest

import numpy as np
from final_course import choose, confirm, run_course
from final_vision import optical_points


class Port:
    def __init__(self):
        self.current = (0.,0.,0.)
        self.goal_log = []
        self.failure = None

    def state(self,name,**details):
        self.phase=name

    def pose(self):
        return self.current

    def spin(self,angle):
        self.current=(*self.current[:2],self.current[2]+angle)

    def navigate(self,pose):
        self.goal_log.append(pose)
        if self.failure == 'blocked': raise RuntimeError('blocked')
        self.current=(.4,.4,0.) if self.failure=='bad home' and self.phase=='returning_home' else pose

    def observe(self):
        if self.failure=='absent' or (self.failure=='lost' and self.phase=='confirming_target'):
            return [[],[]]
        return [[(1.7,0.),(2.2,-.4)],[(1.7,0.),(2.2,-.4)]]


class FinalCourseTests(unittest.TestCase):
    def test_return_requires_measured_home(self):
        robot=Port(); robot.failure='bad home'
        with self.assertRaisesRegex(ValueError,'home pose'): run_course(robot)

    def test_rejection_does_not_send_return(self):
        robot=Port(); robot.failure='blocked'
        with self.assertRaisesRegex(RuntimeError,'blocked'): run_course(robot)
        self.assertEqual(len(robot.goal_log),1)

    def test_lost_or_missing_box_has_no_drive_goal(self):
        for fault in ['absent','lost']:
            robot=Port(); robot.failure=fault
            with self.assertRaises(ValueError): run_course(robot)
            self.assertEqual(robot.goal_log,[])

    def test_close_ranges_and_one_frame_outlier(self):
        for views in [[[(1.,0.),(0.,1.05)]]*2, [[(1.,0.),(2.,0.)],[(1.,0.)]]]:
            with self.assertRaises(ValueError): choose(views,(0.,0.,0.))

    def test_multiple_candidates_in_same_box_gate(self):
        with self.assertRaises(ValueError): confirm([[(1.,0.),(1.1,0.)]]*2,(1.,0.))

    def test_camera_projection(self):
        rgb=np.zeros((480,640,3),np.uint8)
        depth=np.ones((480,640))
        boxes=[{'box':[300,220,340,260]}, {'box':[400,220,440,260]}]
        depth[:,400:440]=2.
        points=optical_points(rgb,depth,(500.,500.,320.,240.),boxes)
        self.assertLess(math.dist(points[0],[0.,0.,1.]),.002)
        self.assertLess(math.dist(points[1],[.4,0.,2.]),.003)
        depth[:,400:440]=0
        with self.assertRaises(ValueError): optical_points(rgb,depth,(500.,500.,320.,240.),boxes)
