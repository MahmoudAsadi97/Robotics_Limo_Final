"""Software contracts only. No robot, velocity publisher or simulated drive."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
import directional_clearance as clearance
import search_course
import speed_gate


class Checks(unittest.TestCase):
    def setUp(self):
        self.now=1_000_000_000
        self.report=dict(forward_issue=None,turn_issue='lidar_stop',
                         depth_issue=None,valid_until_ns=self.now+100_000_000)

    def test_stationary_and_reverse(self):
        self.assertIsNone(clearance.veto(None,0.,0.,self.now))
        for value in (-.001,float('nan'),float('-inf')):
            self.assertTrue(clearance.veto(self.report,value,0.,self.now))
        self.assertTrue(clearance.veto(self.report,0.,float('nan'),self.now))

    def test_rear_veto_only_allows_straight(self):
        self.assertIsNone(clearance.veto(self.report,.05,0.,self.now))
        for angular in (-.3,-1e-10,.001,.3):
            for linear in (0.,.05):
                self.assertEqual(clearance.veto(self.report,linear,angular,self.now),'lidar_stop')
        self.report['turn_issue']=None
        self.assertIsNone(clearance.veto(self.report,.05,.3,self.now))
        self.report['forward_issue']='side_unobserved'
        self.assertEqual(clearance.veto(self.report,.05,.3,self.now),'side_unobserved')

    def test_missing_stale_and_future(self):
        for report in (None, {}, {'valid_until_ns':self.now+1},clearance.blocked('test')):
            self.assertTrue(clearance.veto(report,.1,0.,self.now))
        for now in (self.now+100_000_000,self.now-200_000_000):
            self.assertTrue(clearance.veto(self.report,.05,0.,now))
        self.report['depth_issue']='invalid_depth'
        self.assertTrue(clearance.veto(self.report,.1,0.,self.now))

    def test_selects_synchronized_triple_instead_of_nearest_two(self):
        def camera(offset):
            sec,ns=divmod(self.now+offset*1_000_000,10**9)
            return SimpleNamespace(width=640,height=480,encoding='16UC1',step=1280,
                is_bigendian=False,data=bytes(480*1280),k=[0.]*9,
                header=SimpleNamespace(frame_id=clearance.COLOR,
                    stamp=SimpleNamespace(sec=sec,nanosec=ns)))
        pairs=clearance.Pairs()
        pairs.depth(camera(-20))
        pairs.depth(camera(25))
        pairs.info(camera(35))
        with patch.object(clearance,'evaluate') as evaluator:
            pairs.scan(camera(0))
            self.assertEqual(evaluator.call_args.args[3:5],(self.now+25_000_000,self.now+35_000_000))

    def test_gate_checks_clipped_command_and_latches_zero(self):
        gate=speed_gate.Gate.__new__(speed_gate.Gate)
        gate.cap,gate.until,gate.latched=50,10**18,False
        gate.command=(0.,0.)
        gate.node,gate.output,gate.feedback=Mock(),Mock(),Mock()
        gate.twist=Mock(side_effect=lambda: SimpleNamespace(
            linear=SimpleNamespace(x=0.,y=0.,z=0.),angular=SimpleNamespace(x=0.,y=0.,z=0.)))
        gate.integer=Mock()
        gate.direction=Mock()
        gate.direction.issue.side_effect=lambda v,w:clearance.veto(self.report,v,w,self.now)
        msg=gate.twist()
        msg.linear.x=.09
        msg.angular.z=.002
        with patch.object(speed_gate.time,'time_ns',return_value=self.now):
            gate.apply(msg,dict(source_timestamp=self.now))
            gate.direction.issue.assert_called_with(.05,.002)
            self.assertTrue(gate.latched)
            sent=gate.output.publish.call_args[0][0]
            self.assertEqual((sent.linear.x,sent.angular.z),(0.,0.))
            self.report['turn_issue']=None
            gate.apply(msg,dict(source_timestamp=self.now))
            gate.output.publish.assert_called_once()

    def test_timer_expires_a_moving_command_without_another_message(self):
        gate=speed_gate.Gate.__new__(speed_gate.Gate)
        gate.cap,gate.until,gate.latched=80,10**18,False
        gate.node,gate.output,gate.feedback=Mock(),Mock(),Mock()
        gate.twist,gate.integer=Mock(),Mock()
        gate.command=(.07,0.)
        gate.direction=Mock()
        gate.direction.issue.return_value='direction_timeout'
        self.assertFalse(gate.check())
        gate.direction.issue.assert_called_once_with(.07,0.)
        gate.output.publish.assert_called_once_with(gate.twist.return_value)

    def test_handoff_before_unsafe_action(self):
        robot=Mock()
        robot.turn_issue.return_value='lidar_stop'
        robot.pose.return_value=(1.,0.,0.)
        home=(0.,0.,0.)
        with self.assertRaisesRegex(RuntimeError,'operator handoff'):
            search_course.move(robot,home,home,'returning_home')
        robot.state.assert_called_once_with('operator_handoff',phase='returning_home',reason='lidar_stop')
        robot.navigate.assert_not_called()
        robot.spin.assert_not_called()

    def test_constrained_observation(self):
        robot=Mock(travel=0.,deadline=float('inf'))
        robot.pose.return_value=(0.,0.,0.)
        robot.turn_issue.return_value='turn_sweep_unobserved'
        robot.observe.return_value=[[],[]]
        self.assertIsNone(search_course.look(robot,[robot.pose()]))
        robot.observe.assert_called_once()
        robot.spin.assert_not_called()

    def test_straight_in_body_frame(self):
        from math import pi
        start=(2.,1.,pi/2)
        self.assertTrue(search_course.straight_leg(start,(2.,2.,pi/2)))
        for goal in ((2.,0.,pi/2),(2.01,2.,pi/2),(2.,2.,0.),start):
            self.assertFalse(search_course.straight_leg(start,goal))

    def test_map_permission_is_fresh_exclusive_and_required_for_every_yaw(self):
        gate=speed_gate.Gate.__new__(speed_gate.Gate)
        gate.latched=False
        gate.cap=None
        gate.direction,gate.node=Mock(),Mock()
        gate.direction.issue.return_value=None
        gate.stop=Mock()
        gate.node.get_publishers_info_by_topic.return_value=[SimpleNamespace(node_name='limo_final_mission')]
        with patch.object(speed_gate.time,'time_ns',return_value=self.now), \
                patch.object(speed_gate.time,'monotonic_ns',return_value=self.now) as now:
            self.assertTrue(gate.direction_ok(.07,0.))
            self.assertFalse(gate.direction_ok(.07,.01))
            gate.turn_map(SimpleNamespace(data=True),dict(source_timestamp=self.now))
            self.assertTrue(gate.direction_ok(.07,.01))
            gate.node.get_publishers_info_by_topic.return_value*=2
            self.assertFalse(gate.direction_ok(0.,-.1))
            gate.node.get_publishers_info_by_topic.return_value.pop()
            now.return_value+=speed_gate.MAX_AGE
            self.assertFalse(gate.direction_ok(.07,.01))

    def test_straight_map_exception_is_limited_to_unknown_wholly_behind(self):
        # Grid geometry contract, without ROS, a world model or a motion trial.
        grid=search_course.FreeSpace.__new__(search_course.FreeSpace)
        grid.w=grid.h=50
        grid.x=grid.y=-1.
        grid.res=.05
        grid.pad=6
        grid.c,grid.s=1.,0.
        grid.cells=np.zeros((50,50),dtype=np.int8)
        origin=(0.,0.,0.)
        goal=(.3,0.,0.)
        for col,value,ok in [(14,-1,True),(14,100,False),(16,-1,False),
                             (17,-1,False),(20,-1,False),(25,-1,False),(26,60,False)]:
            grid.cells[20,col]=value
            before=grid.cells.copy()
            self.assertEqual(grid.clear(origin,goal,straight=True),ok)
            self.assertFalse(grid.clear(origin,goal))
            self.assertFalse(grid.clear(origin,(.3,0.,.05),straight=True))
            self.assertEqual(grid.clear(origin,(.3,.001,.001),straight=True),ok)
            self.assertTrue(np.array_equal(before,grid.cells))
            grid.cells[20,col]=0
        # Grid whose +x axis points left in the world.
        grid.c,grid.s=0.,1.
        grid.x=1.
        grid.cells[20,14]=-1
        from math import pi
        self.assertTrue(grid.clear((0.,0.,pi/2),(0.,.3,pi/2),straight=True))
        self.assertFalse(grid.clear((0.,0.,pi/2),(0.,-.3,pi/2),straight=True))


if __name__=='__main__':
    unittest.main()
