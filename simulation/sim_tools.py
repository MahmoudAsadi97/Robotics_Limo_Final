#!/usr/bin/env python3
"""Helpers for the simulated course. Simulation only: every entry point refuses to run anywhere else.

    OUT=~/sim-out bash code/run_in_stack.sh simulation/sim_tools.py layout '{"id": "box", "robot": [0, 0, 0], "objects": {"nightstand": [1.2, 0, 0]}}'
    OUT=~/sim-out bash code/run_in_stack.sh simulation/sim_tools.py state
"""
import json
import os
import socket
import sys
import time

SIM_HOST, SIM_DOMAIN = 'limo-sim', '97'


def require_simulation():
    """The tools below teleport the robot and drive without an operator: never outside the simulation."""
    if socket.gethostname() != SIM_HOST or os.environ.get('ROS_DOMAIN_ID') != SIM_DOMAIN:
        raise SystemExit('simulation only: source simulation/sim_env.sh and start simulation/run_sim.sh up')


class Course:
    """Talks to the referee: place a layout, read the true state."""

    def __init__(self, node):
        from rclpy.qos import QoSProfile, ReliabilityPolicy
        from std_msgs.msg import String
        require_simulation()
        self.node, self.String, self.state = node, String, None
        reliable = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE)
        self.pub = node.create_publisher(String, '/sim/layout', reliable)
        node.create_subscription(String, '/sim/referee', self.on_state, reliable)

    def on_state(self, msg):
        self.state = json.loads(msg.data)

    def spin(self, seconds):
        import rclpy
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            rclpy.spin_once(self.node, timeout_sec=0.02)

    def wait_state(self, timeout=20.0):
        end = time.monotonic() + timeout
        while self.state is None and time.monotonic() < end:
            self.spin(0.1)
        if self.state is None:
            raise SystemExit('no /sim/referee: is the simulation running?')
        return self.state

    def place(self, layout, settle_s=1.5):
        """Publish the layout until the referee reports it, then let the scene settle."""
        self.wait_state()
        end = time.monotonic() + 30.0
        while time.monotonic() < end:
            self.pub.publish(self.String(data=json.dumps(layout)))
            self.spin(1.0)
            robot = layout.get('robot')
            if self.state.get('layout_id') == layout['id'] and (robot is None or all(
                    abs(a - b) < 0.05 for a, b in zip(self.state['robot'][:2], robot[:2]))):
                self.spin(settle_s)
                return self.state
        raise SystemExit('the referee did not apply layout ' + str(layout['id']))


def main(argv):
    import rclpy
    require_simulation()
    rclpy.init()
    course = Course(rclpy.create_node('sim_tools'))
    if argv[:1] == ['layout'] and len(argv) == 2:
        layout = json.loads(argv[1])
        layout.setdefault('id', 'manual-%d' % time.time())
        print(json.dumps(course.place(layout)))
    elif argv[:1] == ['state']:
        course.wait_state()
        course.spin(0.5)
        print(json.dumps(course.state))
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
