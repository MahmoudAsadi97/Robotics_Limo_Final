#!/usr/bin/env python3
"""Simulated mux, guard, chassis and LiDAR for testing motion_check.py. No hardware.

Refuses to start unless ROS_LOCALHOST_ONLY=1 and ROS_DOMAIN_ID is a private test domain,
so it can never share a graph with a real limo_base. Faults can be injected:

    --no-watchdog      guard keeps the last command forever
    --no-cap           guard passes speeds above 0.10 m/s
    --turn-sign -1     chassis turns the wrong way
    --front 0.30       obstacle distance ahead at start (moves closer as the robot drives)
    --stop-range 0.40  simulated collision monitor stop distance (0 disables)
"""
import argparse
from pathlib import Path
import math
import os
import sys
import time

TEST_DOMAINS = {'90', '91', '92', '96', '97', '98', '99'}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--no-watchdog', action='store_true')
    p.add_argument('--no-cap', action='store_true')
    p.add_argument('--turn-sign', type=float, default=1.0)
    p.add_argument('--front', type=float, default=2.0)
    p.add_argument('--stop-range', type=float, default=0.40)
    p.add_argument('--seconds', type=float, default=60.0)
    p.add_argument('--pose-file', type=Path, help='write the simulated x, y, yaw here 10 times a second')
    p.add_argument('--route', choices=['classroom', 'limo-nav'], default='classroom',
                   help='limo-nav: last stage is collision_monitor on /cmd_vel (use with --no-cap)')
    p.add_argument('--camera', type=Path, help='JPEG to publish as /camera/color/image_raw/compressed with each scan')
    a = p.parse_args()
    # Isolation: localhost-only DDS, or a discovery server on a docker test network (FIXTURE_TEST_NETWORK=1,
    # set by the test harness that created that internal network). Always a private domain.
    isolated = os.environ.get('ROS_LOCALHOST_ONLY') == '1' or (
        os.environ.get('FIXTURE_TEST_NETWORK') == '1' and os.environ.get('ROS_DISCOVERY_SERVER'))
    if not isolated or os.environ.get('ROS_DOMAIN_ID') not in TEST_DOMAINS:
        sys.exit('fixture requires ROS_LOCALHOST_ONLY=1 (or a test discovery network) and a private '
                 'ROS_DOMAIN_ID in ' + str(sorted(TEST_DOMAINS)))
    import rclpy
    from rclpy.executors import SingleThreadedExecutor
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from sensor_msgs.msg import CompressedImage, LaserScan
    rclpy.init()
    last, out_topic = ('collision_monitor', '/cmd_vel') if a.route == 'limo-nav' else ('cmd_vel_guard', '/cmd_vel_safe')
    mux, guard, base, laser = (rclpy.create_node(n) for n in ('twist_mux', last, 'limo_base', 'laser'))
    state = dict(cmd=(0.0, 0.0), cmd_t=0.0, x=0.0, y=0.0, yaw=0.0, v=0.0, w=0.0)
    safe_pub = guard.create_publisher(Twist, out_topic, 1)
    odom_pub = base.create_publisher(Odometry, '/odom', 10)
    scan_pub = laser.create_publisher(LaserScan, '/scan', 10)
    camera = rclpy.create_node('camera')
    image_pub = camera.create_publisher(CompressedImage, '/camera/color/image_raw/compressed', 10)
    jpeg = a.camera.read_bytes() if a.camera else None

    def on_input(msg):
        state['cmd'] = (msg.linear.x, msg.angular.z)
        state['cmd_t'] = time.monotonic()
    mux.create_subscription(Twist, '/nav/teleop_cmd_vel', on_input, 1)
    mux.create_subscription(Twist, '/nav/vla_cmd_vel', on_input, 1)
    base.create_subscription(Twist, out_topic, lambda m: None, 1)

    def front():
        return a.front - state['x']

    def step():
        dt = 0.02
        v, w = state['cmd']
        if not a.no_watchdog and time.monotonic() - state['cmd_t'] > 0.5:
            v = w = 0.0
        if not a.no_cap:
            v, w = min(v, 0.10), max(-0.30, min(0.30, w))
        if a.stop_range > 0 and front() <= a.stop_range and v > 0:
            v = 0.0
        out = Twist()
        out.linear.x, out.angular.z = v, w * a.turn_sign
        safe_pub.publish(out)
        alpha = dt / 0.1
        state['v'] += alpha * (v - state['v'])
        state['w'] += alpha * (w * a.turn_sign - state['w'])
        for key in ('v', 'w'):
            if abs(state[key]) < 1e-4:
                state[key] = 0.0
        state['x'] += state['v'] * math.cos(state['yaw']) * dt
        state['y'] += state['v'] * math.sin(state['yaw']) * dt
        state['yaw'] += state['w'] * dt
        msg = Odometry()
        msg.header.stamp = base.get_clock().now().to_msg()
        msg.header.frame_id, msg.child_frame_id = 'odom', 'base_link'
        msg.pose.pose.position.x, msg.pose.pose.position.y = state['x'], state['y']
        msg.pose.pose.orientation.z = math.sin(state['yaw'] / 2)
        msg.pose.pose.orientation.w = math.cos(state['yaw'] / 2)
        msg.twist.twist.linear.x, msg.twist.twist.angular.z = state['v'], state['w']
        odom_pub.publish(msg)

    def scan():
        msg = LaserScan()
        msg.header.stamp = laser.get_clock().now().to_msg()
        msg.header.frame_id = 'laser_link'
        msg.angle_min, msg.angle_max = -math.pi, math.pi
        msg.angle_increment = math.radians(1.0)
        msg.range_min, msg.range_max = 0.05, 12.0
        msg.ranges = [front() if abs(math.radians(i - 180)) <= math.radians(10) else 3.0 for i in range(361)]
        scan_pub.publish(msg)
        if a.pose_file:
            a.pose_file.write_text('%f %f %f\n' % (state['x'], state['y'], state['yaw']))
        if jpeg:
            image = CompressedImage()
            image.header.stamp, image.header.frame_id = msg.header.stamp, 'camera_color_optical_frame'
            image.format, image.data = 'jpeg', jpeg
            image_pub.publish(image)

    base.create_timer(0.02, step)
    laser.create_timer(0.1, scan)
    executor = SingleThreadedExecutor()
    for node in (mux, guard, base, laser, camera):
        executor.add_node(node)
    end = time.monotonic() + a.seconds
    print('fixture ready', flush=True)
    try:
        while time.monotonic() < end:
            executor.spin_once(timeout_sec=0.01)
    except KeyboardInterrupt:
        pass
    finally:
        rclpy.shutdown()


if __name__ == '__main__':
    main()
