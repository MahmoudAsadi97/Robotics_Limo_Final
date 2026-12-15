"""Replay saved stationary scans through the installed Nav2 Collision Monitor on private DDS."""
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import time

import rclpy
from geometry_msgs.msg import TransformStamped, Twist
from lifecycle_msgs.srv import ChangeState, GetState
from nav2_msgs.msg import CollisionMonitorState
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan
from tf2_ros import StaticTransformBroadcaster


EXEC = Path('/opt/ros/jazzy/lib/nav2_collision_monitor/collision_monitor')
INPUTS = {EXEC: '45ac2f3f3256e26b0d565ea6d1e1bfeef419eab85645cc9ad985c5894d2ebf6a',
          Path('/team.yaml'): 'c3ca3dd20f473e8c7a3d216b40d80c996812651b6b2ab0321308af7984bf1245',
          Path('/scans.json'): '1e032d7111aaf6c008e165fb9ec603bac54cb065ab4bbfa9a94bdfb44a86fe82'}
REQUEST = 0.10


def guard():
    if os.uname().nodename != 'limo-dds-replay' or os.geteuid() == 0:
        raise RuntimeError('expected nonroot isolated container')
    if set(os.listdir('/sys/class/net')) != {'lo'} or os.environ.get('ROS_DOMAIN_ID') != '96':
        raise RuntimeError('unexpected network or ROS domain')
    status = Path('/proc/self/status').read_text().splitlines()
    if not any(s.split() == ['NoNewPrivs:', '1'] for s in status) or not any(
            s.startswith('CapBnd:') and int(s.split()[1], 16) == 0 for s in status):
        raise RuntimeError('unexpected privileges')
    if not os.statvfs('/').f_flag & os.ST_RDONLY or Path('/run/docker.sock').exists():
        raise RuntimeError('expected private read-only filesystem')
    allowed = {(1, 3), (1, 5), (1, 7), (1, 8), (1, 9), (5, 0), (5, 2)}
    for path in Path('/dev').rglob('*'):
        s = path.stat()
        if stat.S_ISBLK(s.st_mode) or stat.S_ISSOCK(s.st_mode) or (
                stat.S_ISCHR(s.st_mode) and (os.major(s.st_rdev), os.minor(s.st_rdev)) not in allowed):
            raise RuntimeError('unexpected device ' + str(path))
    for path, digest in INPUTS.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError('unrecognized immutable input: ' + str(path))


def make_scan(row, stamp, phase):
    scan = LaserScan()
    scan.header.stamp = stamp
    scan.header.frame_id = row['frame_id']
    for key in ('angle_min', 'angle_max', 'angle_increment', 'range_min', 'range_max'):
        setattr(scan, key, row[key])
    scan.time_increment, scan.scan_time = row['time_increment_s'], row['scan_time_s']
    invalid = {'n': math.nan, '+': math.inf, '-': -math.inf,
               'l': 0.0, 'h': scan.range_max + 1.0, 'u': math.nan}
    ranges = [r if k == 'v' else invalid[k] for r,k in zip(row['ranges_m'], row['range_codes'])]
    if phase == 'all_invalid':
        ranges = [math.nan] * len(ranges)
    if phase in ('close', 'slow'):
        center = round(-scan.angle_min / scan.angle_increment)
        ranges[center - 3:center + 4] = [0.20 if phase == 'close' else 0.43] * 7
    scan.ranges = ranges
    return scan


class Fixture:
    def __init__(self, rows, out):
        self.node = rclpy.create_node('software_replay', start_parameter_services=False)
        self.rows = rows
        self.out = out
        self.phase = 'setup'
        self.start = time.monotonic()
        self.command = self.node.create_publisher(Twist, '/cmd_vel_mux', 10)
        self.scan = self.node.create_publisher(LaserScan, '/scan', qos_profile_sensor_data)
        self.node.create_subscription(Twist, '/cmd_vel', self.output, 10)
        self.node.create_subscription(CollisionMonitorState, '/safety/collision_monitor_state',
                                      self.monitor_state, 10)
        self.tf = StaticTransformBroadcaster(self.node)

    def event(self, kind, **values):
        self.out['events'].append(dict(t=round(time.monotonic()-self.start, 6), phase=self.phase,
                                       kind=kind, **values))

    def output(self, msg):
        self.event('output', linear_x=msg.linear.x, angular_z=msg.angular.z,
                   other=[msg.linear.y, msg.linear.z, msg.angular.x, msg.angular.y])

    def monitor_state(self, msg):
        self.event('state', code=msg.action_type, polygon=msg.polygon_name)

    def setup(self):
        stamp = self.node.get_clock().now().to_msg()
        transforms = []
        for parent, child, x, z in [('odom', 'base_link', 0., 0.), ('base_link', 'laser_link', .103, -.034)]:
            tf = TransformStamped()
            tf.header.stamp, tf.header.frame_id, tf.child_frame_id = stamp, parent, child
            tf.transform.translation.x, tf.transform.translation.z = x, z
            tf.transform.rotation.w = 1.
            transforms.append(tf)
        self.tf.sendTransform(transforms)
        client = self.node.create_client(ChangeState, '/collision_monitor/change_state')
        states = self.node.create_client(GetState, '/collision_monitor/get_state')
        if not client.wait_for_service(timeout_sec=7) or not states.wait_for_service(timeout_sec=2):
            raise RuntimeError('monitor lifecycle services unavailable')
        for step in (1, 3):
            req = ChangeState.Request()
            req.transition.id = step
            future = client.call_async(req)
            rclpy.spin_until_future_complete(self.node, future, timeout_sec=4)
            if not future.done() or not future.result().success:
                raise RuntimeError('failed lifecycle transition ' + str(step))
        future = states.call_async(GetState.Request())
        rclpy.spin_until_future_complete(self.node, future, timeout_sec=2)
        if not future.done() or future.result().current_state.label != 'active':
            raise RuntimeError('monitor has not become active')
        deadline = time.monotonic()+3
        while time.monotonic() < deadline and (
                self.command.get_subscription_count() != 1 or self.scan.get_subscription_count() != 1
                or self.node.count_publishers('/cmd_vel') != 1):
            rclpy.spin_once(self.node, timeout_sec=.03)
        sources = self.node.get_publishers_info_by_topic('/cmd_vel')
        if len(sources) != 1 or sources[0].node_name != 'collision_monitor':
            raise RuntimeError('expected exactly one output publisher, the real monitor')
        if self.scan.get_subscription_count() != 1 or self.command.get_subscription_count() != 1:
            raise RuntimeError('replay inputs failed to connect')
        self.out['lifecycle'] = 'active'
        self.out['output_publisher'] = sources[0].node_name

    def replay(self, name, duration):
        self.phase = name
        start = time.monotonic()
        self.event('phase_start')
        next_cmd, next_scan, i = start, start, 0
        # Preserve the measured inter-scan intervals. Repeat each short phase from the same first frame.
        times = [(r['receipt_ns'] - self.rows[0]['receipt_ns'])*1e-9 for r in self.rows]
        while time.monotonic()-start < duration:
            now = time.monotonic()
            if name != 'loss' and i < len(self.rows) and now >= next_scan:
                self.scan.publish(make_scan(self.rows[i], self.node.get_clock().now().to_msg(), name))
                self.event('scan', row=i)
                i += 1
                if i < len(times):
                    next_scan = start + times[i]
            if now >= next_cmd:
                req = Twist()
                req.linear.x = REQUEST
                self.command.publish(req)
                self.event('request', linear_x=REQUEST)
                next_cmd += .05
            rclpy.spin_once(self.node, timeout_sec=.005)


def score(out):
    result = {}
    for name in ('baseline', 'slow', 'close', 'recovered', 'all_invalid', 'loss'):
        events = [e for e in out['events'] if e['phase']==name]
        start = events[0]['t']
        settled = [e for e in events if e['kind']=='output' and e['t']-start >= (1.3 if name=='loss' else .35)]
        counts = Counter(round(e['linear_x'], 5) for e in settled)
        stopped = bool(settled) and all(e['linear_x']==0 and e['angular_z']==0 and not any(e['other']) for e in settled)
        moving = bool(settled) and all(abs(e['linear_x']-REQUEST)<1e-6 and e['angular_z']==0 and not any(e['other']) for e in settled)
        slow = bool(settled) and all(abs(e['linear_x']-.4*REQUEST)<1e-6 and e['angular_z']==0 and not any(e['other']) for e in settled)
        result[name] = dict(received=len(settled), settled_linear_counts=counts, all_zero=stopped,
                            request_passed=moving, slowdown_40pct=slow,
                            scans=sum(e['kind']=='scan' for e in events), requests=sum(e['kind']=='request' for e in events))
    out['phases'] = result
    out['core_monitor_checks_passed'] = (result['baseline']['scans']==52 and result['baseline']['request_passed']
            and result['slow']['slowdown_40pct'] and result['close']['all_zero']
            and result['recovered']['request_passed'] and result['loss']['all_zero'])
    out['all_invalid_scan_stopped'] = result['all_invalid']['all_zero']
    out['all_invalid_scan_measured'] = result['all_invalid']['received'] > 0


def main(out):
    guard()
    out['isolated_no_devices'] = True
    out['input_sha256'] = {str(k): v for k,v in INPUTS.items()}
    out['monitor_package_version'] = subprocess.check_output(
        ['dpkg-query', '-W', '-f=${Version}', 'ros-jazzy-nav2-collision-monitor'], text=True)
    rows = json.loads(Path('/scans.json').read_bytes())['rows']
    rclpy.init()
    replay = Fixture(rows, out)
    monitor = subprocess.Popen([str(EXEC), '--ros-args', '--params-file', '/team.yaml'],
                               stdout=sys.stderr, stderr=sys.stderr, start_new_session=True)
    try:
        replay.setup()
        for name, duration in [('baseline', 5.2), ('slow', 1.3), ('close', 1.3), ('recovered', 1.3),
                               ('all_invalid', 1.3), ('loss', 1.9)]:
            if monitor.poll() is not None:
                raise RuntimeError('collision monitor exited')
            replay.replay(name, duration)
        score(out)
    finally:
        if monitor.poll() is None:
            monitor.send_signal(signal.SIGINT)
            try:
                monitor.wait(timeout=3)
            except subprocess.TimeoutExpired:
                monitor.kill()
                monitor.wait(timeout=2)
        out['monitor_exit'] = monitor.returncode
        replay.node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    result = {'experiment':'EXP_STOP_DDS_011','events':[]}
    try:
        main(result)
    except Exception as exc:
        result['error'] = repr(exc)
    print(json.dumps(result, allow_nan=False))
    sys.exit(0 if result.get('core_monitor_checks_passed') and result.get('all_invalid_scan_measured') else 1)
