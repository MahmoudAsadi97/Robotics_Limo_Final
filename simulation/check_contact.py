#!/usr/bin/env python3
"""Does the referee notice a collision? Drives the simulated chassis into each object, past the safety
layer (directly on /cmd_vel), and requires a contact with that object, then a pass beside one with none.
(The chair is offset so that a leg is in the way: the robot fits between its legs.)

    OUT=~/sim-work/contact bash code/run_in_stack.sh simulation/check_contact.py
"""
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sim_tools import Course, require_simulation  # noqa: E402


def main():
    import rclpy
    from geometry_msgs.msg import Twist
    require_simulation()
    rclpy.init()
    node = rclpy.create_node('check_contact')
    course, pub = Course(node), node.create_publisher(Twist, '/cmd_vel', 10)
    bad = 0
    for name, y, want in (('nightstand', 0.0, True), ('trash_can', 0.0, True), ('ball', 0.0, True),
                          ('chair', 0.19, True), ('nightstand', 1.2, False)):
        course.place(dict(id=f'contact-{name}-{y}', robot=[0, 0, 0], objects={name: [1.3, y, 0.0]}))
        end = time.monotonic() + 9.0
        while time.monotonic() < end and not course.state['contact']:
            msg = Twist()
            msg.linear.x = 0.25
            pub.publish(msg)
            course.spin(0.05)
        for _ in range(10):
            pub.publish(Twist())
            course.spin(0.05)
        seen = course.state['contact']
        ok = (seen == [name]) if want else (seen == [])
        bad += not ok
        print(('PASS' if ok else 'FAIL'), name, 'in the way' if want else 'beside the path', 'contact', seen,
              'travelled %.2f m' % course.state['travelled_m'], flush=True)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
