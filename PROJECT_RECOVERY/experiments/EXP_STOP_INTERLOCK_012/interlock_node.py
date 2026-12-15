"""Fixture ROS adapter for the scan-quality interlock. All endpoints belong to the private replay."""
import json
import time

import rclpy
from geometry_msgs.msg import Twist
from rclpy.clock import Clock, ClockType
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String
from std_srvs.srv import Trigger
from scan_interlock import ScanInterlock
from original import guard as require_isolated_replay


class Guard(Node):
    def __init__(self):
        super().__init__('scan_quality_interlock', start_parameter_services=False)
        self.guard = ScanInterlock(expected_frame='laser_link', max_age_s=0.25, min_front_returns=1)
        self.command = self.create_publisher(Twist, '/cmd_vel', 10)
        self.status = self.create_publisher(String, '/fixture/interlock_state', 10)
        self.create_subscription(Twist, '/monitor_cmd', self.on_command, 10)
        self.create_subscription(LaserScan, '/scan', self.on_scan, qos_profile_sensor_data)
        self.create_service(Trigger, '/fixture/manual_rearm', self.on_rearm)
        self.create_timer(0.025, self.watchdog, clock=Clock(clock_type=ClockType.STEADY_TIME))
        self.previous_state = None

    def times(self):
        return dict(ros_now_ns=self.get_clock().now().nanoseconds, monotonic_ns=time.monotonic_ns())

    def announce(self, source, force=False):
        state = (self.guard.armed, self.guard.reason)
        if force or self.previous_state != state:
            msg = String()
            msg.data = json.dumps(dict(armed=state[0], reason=state[1], source=source))
            self.status.publish(msg)
            self.previous_state = state

    def on_scan(self, msg):
        if not self.guard.on_scan(msg, **self.times()):
            self.command.publish(Twist())
        self.announce('scan')

    def on_command(self, msg):
        v, w = msg.linear, msg.angular
        out = self.guard.filter_command((v.x, v.y, v.z, w.x, w.y, w.z), **self.times())
        filtered = Twist()
        filtered.linear.x, filtered.linear.y, filtered.linear.z = out[:3]
        filtered.angular.x, filtered.angular.y, filtered.angular.z = out[3:]
        self.command.publish(filtered)
        self.announce('command')

    def watchdog(self):
        if not self.guard.tick(**self.times()):
            self.command.publish(Twist())
        self.announce('watchdog')

    def on_rearm(self, request, response):
        response.success = self.guard.rearm(**self.times())
        response.message = self.guard.reason
        self.announce('explicit_rearm', force=True)
        return response


if __name__ == '__main__':
    require_isolated_replay()
    rclpy.init()
    node = Guard()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
