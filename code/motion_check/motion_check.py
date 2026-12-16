#!/usr/bin/env python3
"""Attended LIMO motion acceptance test through the existing guarded command route.

Run ONE test per invocation, with the operator beside the robot holding the independent
hardware stop. Every test except `idle` creates a publisher on the chosen mux input and
therefore commands the chassis. Read PROJECT_RECOVERY/SAFETY_PROTOCOL.md first.

    source /opt/ros/foxy/setup.bash
    python3 -B code/motion_check/motion_check.py --list
    python3 -B code/motion_check/motion_check.py preflight            # read-only
    python3 -B code/motion_check/motion_check.py forward --out ~/motion-checks

Exit codes: 0 PASS, 1 FAIL, 2 precondition not met or aborted before driving, 3 usage.
"""
import argparse
import json
import math
import os
from pathlib import Path
import socket
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import motion_eval as ev  # noqa: E402

RATE_HZ = 20.0
clock = time.monotonic   # replaced by the ROS clock with --sim-time, so a slow simulation scores correctly
DISCOVERY_S = 12.0


def parse(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('test', nargs='?', choices=['preflight'] + list(ev.TESTS))
    p.add_argument('--list', action='store_true', help='describe every test and exit')
    p.add_argument('--out', type=Path, default=Path.home() / 'motion-checks', help='directory for JSON reports')
    p.add_argument('--input-topic', default='/nav/teleop_cmd_vel', help='twist_mux input the test drives')
    p.add_argument('--odom-topic', default='/odom')
    p.add_argument('--scan-topic', default='/scan')
    p.add_argument('--scan-frame', default='laser_link', help='forward-aligned LiDAR frame (angle 0 = ahead)')
    p.add_argument('--sim-time', action='store_true',
                   help='time everything on the simulation clock (/clock); for simulation/run_sim.sh')
    p.add_argument('--profile', choices=sorted(ev.PROFILES), default='limo-nav',
                   help='command route of the running stack (limo-nav: ~/limo_nav lab stack; classroom: course route)')
    p.add_argument('--base-topic', help='final topic the chassis driver subscribes to (default: from profile)')
    p.add_argument('--expect-mux', help='default: from profile')
    p.add_argument('--expect-guard', help='only active publisher to the base topic (default: from profile)')
    p.add_argument('--expect-base', help='default: from profile')
    args = p.parse_args(argv)
    if not args.list and not args.test:
        p.error('choose a test, preflight or --list')
    prof = ev.use_profile(args.profile)
    args.base_topic = args.base_topic or prof['base_topic']
    args.expect_mux = args.expect_mux or prof['mux']
    args.expect_guard = args.expect_guard or prof['guard']
    args.expect_base = args.expect_base or prof['base']
    return args


class Probe:
    """Subscriptions and graph queries. Creates a publisher only through arm()."""

    def __init__(self, node, args):
        from nav_msgs.msg import Odometry
        from sensor_msgs.msg import LaserScan
        from rclpy.qos import qos_profile_sensor_data
        self.node, self.args = node, args
        self.odom = self.odom_t = None
        self.front = self.front_t = None
        self.scan_frame = None
        self.odom_log, self.front_log = [], []
        self.publisher = None
        node.create_subscription(Odometry, args.odom_topic, self.on_odom, qos_profile_sensor_data)
        node.create_subscription(LaserScan, args.scan_topic, self.on_scan, qos_profile_sensor_data)
        from geometry_msgs.msg import Twist
        self.foreign = []   # commands on the input before this runner publishes: someone else is driving
        node.create_subscription(Twist, args.input_topic, self.on_input, 10)

    def on_input(self, msg):
        if self.publisher is None:
            self.foreign.append([clock(), msg.linear.x, msg.angular.z])

    def on_odom(self, msg):
        q = msg.pose.pose.orientation
        now = clock()
        self.odom = (msg.pose.pose.position.x, msg.pose.pose.position.y,
                     ev.yaw_from_quaternion(q.x, q.y, q.z, q.w),
                     msg.twist.twist.linear.x, msg.twist.twist.angular.z)
        self.odom_t = now
        self.odom_log.append([now, *self.odom])

    def on_scan(self, msg):
        now = clock()
        self.scan_frame = msg.header.frame_id
        if msg.header.frame_id != self.args.scan_frame:
            self.front, self.front_t = None, None
            return
        self.front = ev.front_min(msg.angle_min, msg.angle_increment, msg.ranges, msg.range_min, msg.range_max)
        self.front_t = now
        self.front_log.append([now, self.front])

    def spin(self, seconds):
        import rclpy
        end = clock() + seconds
        while clock() < end:
            rclpy.spin_once(self.node, timeout_sec=0.01)

    def names(self, topic, kind):
        info = (self.node.get_publishers_info_by_topic if kind == 'pub'
                else self.node.get_subscriptions_info_by_topic)(topic)
        return sorted(i.node_name for i in info)

    def base_present(self, names):
        return any(n in names for n in {self.args.expect_base, *ev.ACTIVE.get('base_names', ())})

    def unresolved(self):
        """True while discovery is incomplete: expected nodes missing or endpoints without a node name."""
        a = self.args
        if (a.expect_mux not in self.names(a.input_topic, 'sub') or a.expect_guard not in self.names(a.base_topic, 'pub')
                or not self.base_present(self.names(a.base_topic, 'sub'))):
            return True
        return any('_NODE_NAME_UNKNOWN_' in self.names(t, k) for t in (a.input_topic, a.base_topic) for k in ('pub', 'sub'))

    def route(self, will_publish):
        """List of problems with the command route. Empty means the route matches the contract."""
        a, problems = self.args, []
        mux_in = self.names(a.input_topic, 'sub')
        if a.expect_mux not in mux_in:
            problems.append(f'{a.input_topic}: no {a.expect_mux} subscriber (found {mux_in})')
        idle_in, idle_base = ev.ACTIVE['idle_input'], ev.ACTIVE['idle_base']
        others = [n for n in self.names(a.input_topic, 'pub') if n != self.node.get_name() and n not in idle_in]
        if others and will_publish:
            problems.append(f'{a.input_topic}: other publishers {others}; stop them first')
        if self.foreign and will_publish:
            problems.append(f'{a.input_topic}: {len(self.foreign)} commands from someone else in the last '
                            f'seconds (gamepad, web app?); nobody else may drive during a test')
        guard_out = self.names(a.base_topic, 'pub')
        base_in = self.names(a.base_topic, 'sub')
        if a.expect_guard not in guard_out or any(n not in (a.expect_guard, *idle_base) for n in guard_out):
            allowed = ', '.join((a.expect_guard,) + tuple(idle_base))
            problems.append(f'{a.base_topic}: publishers {guard_out}, expected {a.expect_guard} (allowed: {allowed})')
        if not self.base_present(base_in):
            problems.append(f'{a.base_topic}: no {a.expect_base} subscriber (found {base_in})')
        return problems

    def arm(self):
        from geometry_msgs.msg import Twist
        self.twist = Twist
        self.publisher = self.node.create_publisher(Twist, self.args.input_topic, 1)

    def send(self, linear, angular):
        msg = self.twist()
        msg.linear.x, msg.angular.z = float(linear), float(angular)
        self.publisher.publish(msg)


def preconditions(probe, name):
    """Return (problems, front_before). Requires fresh, stationary odometry and fresh scans."""
    probe.spin(1.0)
    deadline = clock() + DISCOVERY_S   # DDS discovery across containers can take seconds
    while clock() < deadline and (probe.odom is None or probe.front_t is None or probe.unresolved()):
        probe.spin(0.2)
    now, problems = clock(), []
    if probe.odom is None or now - probe.odom_t > ev.ODOM_STALE_S:
        problems.append(f'no fresh odometry on {probe.args.odom_topic}')
    elif abs(probe.odom[3]) >= ev.STILL_V or abs(probe.odom[4]) >= ev.STILL_W:
        problems.append('robot is not stationary')
    if probe.front_t is None or now - probe.front_t > ev.SCAN_STALE_S:
        problems.append(f'no fresh scan in frame {probe.args.scan_frame} on {probe.args.scan_topic} '
                        f'(last frame seen: {probe.scan_frame})')
    front = probe.front
    if front is not None and front < ev.ABORT_FRONT_M:
        problems.append(f'the LiDAR reads {front:.2f} m straight ahead: either something is touching the robot, or '
                        'the scan is rotated and its "front" is the robot body (then the stop zone guards the wrong side)')
    spec = ev.TESTS.get(name, {})
    if 'obstacle' in spec:
        low, high = spec['obstacle']
        if front is None or not low <= front <= high:
            problems.append(f'place the obstacle {low:.2f}-{high:.2f} m ahead (front reads {front})')
    elif name not in ('idle', 'preflight') and spec['phases'][0][0] > 0 and front is not None \
            and front < ev.ACTIVE['clearance_m']:
        problems.append(f'front is only {front:.2f} m clear; this test needs >= {ev.ACTIVE["clearance_m"]} m')
    if name == 'speed-cap' and not ev.ACTIVE['capped']:
        problems.append(f'profile {ev.ACTIVE["name"]} has no speed cap in its route: speed-cap would really '
                        'drive at 0.20 m/s, so it is not run')
    probe.spin(0.2)
    return problems, front


def confirm(name):
    host = socket.gethostname()
    print(f'\nTEST {name}: {ev.TESTS[name]["purpose"]}')
    for linear, angular, seconds in ev.TESTS[name]['phases']:
        print(f'  command v={linear:.2f} m/s  w={angular:+.2f} rad/s  for {seconds:.1f} s, then {ev.TESTS[name]["after"]}')
    print(f'  runner aborts on |v|>{ev.ABORT_SPEED} m/s, distance>{ev.TESTS[name]["max_distance"]} m, '
          f'front<{ev.ABORT_FRONT_M} m, stale data. Ctrl+C sends zero.')
    print(f'\nRobot host: {host}   ROS_DOMAIN_ID={os.environ.get("ROS_DOMAIN_ID")}')
    print('Area clear, operator beside the robot with the hardware stop in hand?')
    typed = input(f'Type the host name ({host}) to start, anything else cancels: ').strip()
    return typed == host


def drive(probe, name):
    """Run the profile. Returns (commands, zero_sent_t, aborted_reason)."""
    import rclpy
    spec = ev.TESTS[name]
    commands, zero_sent, aborted = [], None, None
    start_pose = probe.odom[:2]
    period, t0 = 1.0 / RATE_HZ, clock()
    next_send = t0
    last_move_t = None
    try:
        while True:
            now = clock()
            cmd = ev.command_at(name, now - t0)
            driving = cmd is not None
            reason = ev.abort_reason(name, now=now, start_pose=start_pose, odom=probe.odom, odom_t=probe.odom_t,
                                     front=probe.front, front_t=probe.front_t, driving=driving)
            if reason:
                aborted = reason
                break
            if driving:
                if now >= next_send:
                    probe.send(*cmd)
                    commands.append([now, *cmd])
                    last_move_t = now
                    next_send += period
            elif spec['after'] == 'silence':
                if now - last_move_t > ev.SILENCE_LIMIT_S:
                    aborted = None
                    break
            else:
                break
            rclpy.spin_once(probe.node, timeout_sec=0.005)
    except KeyboardInterrupt:
        aborted = 'operator_interrupt'
    finally:
        moving = probe.odom is not None and (abs(probe.odom[3]) >= ev.STILL_V or abs(probe.odom[4]) >= ev.STILL_W)
        if spec['after'] == 'zero' or aborted or (spec['after'] == 'silence' and moving):
            zero_sent = clock()
            end = zero_sent + ev.ZERO_HOLD_S
            while clock() < end:
                probe.send(0.0, 0.0)
                commands.append([clock(), 0.0, 0.0])
                probe.spin(period)
    probe.spin(1.0)   # observe the settled state
    return commands, zero_sent, aborted


def main(argv=None):
    args = parse(argv)
    if args.list:
        print(f'profile {args.profile}: route ... -> {args.expect_guard} -> {args.base_topic} -> {args.expect_base}')
        for name, spec in ev.TESTS.items():
            print(f'{name:15s} {spec["purpose"]}')
        return 0
    import rclpy
    import rclpy.parameter
    rclpy.init()
    node = rclpy.create_node('motion_check', parameter_overrides=[
        rclpy.parameter.Parameter('use_sim_time', value=bool(args.sim_time))])
    if args.sim_time:
        global clock
        clock = lambda: node.get_clock().now().nanoseconds / 1e9   # noqa: E731
        wall_end = time.monotonic() + 15.0
        while clock() <= 0.0 and time.monotonic() < wall_end:
            rclpy.spin_once(node, timeout_sec=0.05)
        if clock() <= 0.0:
            print('NOT STARTED: --sim-time but nothing publishes /clock')
            return 2
    probe = Probe(node, args)
    try:
        name = args.test
        will_publish = name not in ('preflight', 'idle')
        problems, front_before = preconditions(probe, name)
        problems += probe.route(will_publish)
        print(json.dumps(dict(host=socket.gethostname(), odom=probe.odom, front_m=front_before,
                              scan_frame=probe.scan_frame, route_problems=problems), indent=2))
        if name == 'preflight':
            print('PREFLIGHT ' + ('OK' if not problems else 'NOT READY'))
            return 0 if not problems else 2
        if problems:
            print('NOT STARTED: ' + '; '.join(problems))
            return 2
        ev.validate_profile(name)
        if will_publish:
            if not confirm(name):
                print('Cancelled. Nothing was published.')
                return 2
            probe.foreign.clear()
            probe.spin(1.0)   # nobody else may have started driving while the operator confirmed
            if probe.foreign:
                print(f'NOT STARTED: someone else is publishing on {args.input_topic}. Nothing was published.')
                return 2
            probe.arm()
            probe.spin(0.5)   # let the mux discover the publisher before the first command
            problems, _ = preconditions(probe, name)
            if problems:
                print('NOT STARTED: ' + '; '.join(problems))
                return 2
            probe.odom_log.clear()
            probe.front_log.clear()
            probe.spin(0.3)
            commands, zero_sent, aborted = drive(probe, name)
        else:
            probe.odom_log.clear()
            probe.front_log.clear()
            probe.spin(ev.TESTS[name]['phases'][0][2])
            commands, zero_sent, aborted = [], None, None
        record = dict(test=name, after=ev.TESTS[name]['after'], host=socket.gethostname(),
                      domain=os.environ.get('ROS_DOMAIN_ID'), input_topic=args.input_topic,
                      profile=args.profile, sim_time=bool(args.sim_time), base_topic=args.base_topic, guard=args.expect_guard,
                      started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                      front_before_m=front_before, commands=commands, zero_sent_t=zero_sent,
                      aborted=aborted, odom=probe.odom_log, front=probe.front_log, tape_m=None)
        if name == 'forward' and not aborted:
            typed = input('Tape-measured forward travel in metres (Enter to skip): ').strip()
            record['tape_m'] = float(typed) if typed else None
        result = ev.evaluate(record)
        args.out.mkdir(parents=True, exist_ok=True)
        path = args.out / f'{time.strftime("%Y%m%d-%H%M%S")}-{name}.json'
        path.write_text(json.dumps(dict(record=record, result=result), indent=1, allow_nan=False) + '\n')
        for c in result['checks']:
            print(f'  {"PASS" if c["passed"] else "FAIL"}  {c["check"]:24s} {c["value"]}   ({c["rule"]})')
        print(f'{name}: {"PASS" if result["passed"] else "FAIL"}   report {path}')
        return 0 if result['passed'] else 1
    finally:
        node.destroy_node()
        rclpy.try_shutdown() if hasattr(rclpy, 'try_shutdown') else rclpy.shutdown()


if __name__ == '__main__':
    sys.exit(main())
