#!/usr/bin/env python3
"""Live LeLaN bridge: camera + instruction -> policy server -> governor -> /nav/vla_cmd_vel.

SHADOW by default: no publisher exists, decisions are only logged. `--drive` creates the
publisher on the twist_mux policy input, after a route check and a typed host-name
confirmation. Downstream, the collision monitor, cmd_vel_guard (0.10 m/s, 0.30 rad/s,
0.5 s timeout) and the operator's hardware stop remain in force.

    source /opt/ros/foxy/setup.bash
    python3 -B code/vla_drive/vla_node.py --prompt "go to the bottle in front and stop" \
        --socket ~/vla-socket/policy.sock --image-topic /camera/color/image_raw/compressed \
        --trial-id pilot-01 --out ~/vla-trials            # shadow
    ... --drive                                           # attended trial only

One trial per invocation. Exit 0 when the trial ended normally (any outcome), 2 when it
could not start, 1 on an internal fault.
"""
import argparse
from collections import Counter, deque
import json
import os
from pathlib import Path
import socket
import statistics
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import governor as gov  # noqa: E402
import protocol  # noqa: E402

PERIOD_S = 0.1


def parse(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--prompt', required=True)
    p.add_argument('--socket', type=Path, required=True, help='policy server Unix socket')
    p.add_argument('--trial-id', required=True)
    p.add_argument('--out', type=Path, default=Path.home() / 'vla-trials')
    p.add_argument('--config-label', default='unlabelled', help='pretrained / finetuned / finetuned-fp16 ...')
    p.add_argument('--image-topic', required=True)
    p.add_argument('--image-type', choices=('compressed', 'raw'), default='compressed')
    p.add_argument('--scan-topic', default='/scan')
    p.add_argument('--output-topic', default='/nav/vla_cmd_vel')
    p.add_argument('--profile', choices=sorted(ROUTES), default='limo-nav',
                   help='command route of the running stack (see code/motion_check/motion_eval.py PROFILES)')
    p.add_argument('--base-topic', help='default: from profile')
    p.add_argument('--expect-mux', default='twist_mux')
    p.add_argument('--expect-guard', help='default: from profile')
    p.add_argument('--limits', type=Path, default=gov.DEFAULT_LIMITS)
    p.add_argument('--budget-s', type=float, default=60.0)
    p.add_argument('--turn-check', choices=('full', 'arc'), default='full',
                   help='full: any turn needs a fully observed 360 degree sweep (repo default). '
                        'arc: forward curves check a widened front sector; pure rotation still needs full.')
    p.add_argument('--self-filter-m', type=float, default=0.0,
                   help='ignore LiDAR returns closer than this as body reflections (default off)')
    p.add_argument('--sim-time', action='store_true', help='use the simulation clock (/clock)')
    p.add_argument('--drive', action='store_true', help='publish to the robot (attended trial only)')
    args = p.parse_args(argv)
    route = ROUTES[args.profile]
    args.base_topic = args.base_topic or route['base']
    args.expect_guard = args.expect_guard or route['guard']
    args.idle_output, args.idle_base = route['idle_output'], route['idle_base']
    return args


# Nodes that may stay connected but must stay silent: the lab stack's own VLN adapter on the VLA input,
# limo_server's e-stop zero on the base topic.
ROUTES = {
    'limo-nav': dict(base='/cmd_vel', guard='collision_monitor', idle_output=('limo_vln_adapter',),
                     idle_base=('limo_server',)),
    'classroom': dict(base='/cmd_vel_safe', guard='cmd_vel_guard', idle_output=(), idle_base=()),
}


class PolicyClient:
    def __init__(self, path, timeout_s=0.3):
        self.path, self.timeout_s, self.sock, self.counter = str(path), timeout_s, None, 0

    def query(self, jpeg, prompt):
        try:
            if self.sock is None:
                self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sock.settimeout(self.timeout_s)
                if len(self.path) < 100:
                    self.sock.connect(self.path)
                else:   # Unix socket paths are limited to ~108 bytes; go through the directory fd.
                    folder = os.open(os.path.dirname(self.path), os.O_RDONLY)
                    try:
                        self.sock.connect(f'/proc/self/fd/{folder}/{os.path.basename(self.path)}')
                    finally:
                        os.close(folder)
            self.counter += 1
            start = time.perf_counter()
            protocol.send(self.sock, dict(id=self.counter, prompt=prompt), jpeg)
            reply, _ = protocol.receive(self.sock)
            reply['round_trip_ms'] = (time.perf_counter() - start) * 1e3
            if reply.get('id') != self.counter:
                raise ConnectionError('out-of-order reply')
            return reply
        except (OSError, ConnectionError, ValueError) as exc:
            self.close()
            return dict(error=f'{type(exc).__name__}: {exc}')

    def close(self):
        if self.sock is not None:
            self.sock.close()
        self.sock = None


def to_ns(stamp):
    return stamp.sec * 1_000_000_000 + stamp.nanosec


class Bridge:
    def __init__(self, node, args):
        from sensor_msgs.msg import CompressedImage, Image, LaserScan
        from rclpy.qos import qos_profile_sensor_data
        self.node, self.args = node, args
        self.limits = gov.load_limits(args.limits)
        self.governor = gov.Governor(self.limits, budget_s=args.budget_s, turn_check=args.turn_check)
        self.client = PolicyClient(args.socket)
        self.image = self.image_ns = None
        self.scans = deque(maxlen=8)
        self.last_inferred = None
        self.actions = None
        self.publisher = None
        self.log, self.reply = [], {}
        kind = CompressedImage if args.image_type == 'compressed' else Image
        node.create_subscription(kind, args.image_topic, self.on_image, qos_profile_sensor_data)
        node.create_subscription(LaserScan, args.scan_topic, self.on_scan, qos_profile_sensor_data)
        from geometry_msgs.msg import Twist
        self.foreign = []
        node.create_subscription(Twist, args.output_topic, self.on_output, 10)

    def on_image(self, msg):
        if self.args.image_type == 'compressed':
            data = bytes(msg.data)
        else:
            import cv2
            import numpy as np
            if msg.encoding not in ('rgb8', 'bgr8'):
                return
            frame = np.frombuffer(bytes(msg.data), np.uint8).reshape(msg.height, msg.step)[:, :msg.width * 3]
            frame = frame.reshape(msg.height, msg.width, 3)
            if msg.encoding == 'rgb8':
                frame = frame[:, :, ::-1]
            ok, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
            if not ok:
                return
            data = buffer.tobytes()
        self.image, self.image_ns = data, to_ns(msg.header.stamp)

    def on_scan(self, msg):
        self.scans.append(gov.scan_dict(msg.header.frame_id, to_ns(msg.header.stamp), msg.angle_min, msg.angle_max,
                                  msg.angle_increment, msg.range_min, msg.range_max, list(msg.ranges),
                                  self_filter_m=self.args.self_filter_m))

    @property
    def scan(self):
        """The buffered scan closest in time to the current camera frame (camera 30 Hz, LiDAR 10 Hz)."""
        if not self.scans:
            return None
        if self.image_ns is None:
            return self.scans[-1]
        return min(self.scans, key=lambda s: abs(s['stamp_ns'] - self.image_ns))

    def names(self, topic, kind):
        info = (self.node.get_publishers_info_by_topic if kind == 'pub'
                else self.node.get_subscriptions_info_by_topic)(topic)
        return sorted(i.node_name for i in info)

    def route_problems(self):
        a, problems = self.args, []
        if a.expect_mux not in self.names(a.output_topic, 'sub'):
            problems.append(f'{a.output_topic}: no {a.expect_mux} subscriber')
        others = [n for n in self.names(a.output_topic, 'pub') if n != self.node.get_name() and n not in a.idle_output]
        if others:
            problems.append(f'{a.output_topic}: other publishers {others}')
        if self.foreign:
            problems.append(f'{a.output_topic}: {len(self.foreign)} commands from another source; it must be silent')
        base_pubs = self.names(a.base_topic, 'pub')
        if a.expect_guard not in base_pubs or any(n not in (a.expect_guard, *a.idle_base) for n in base_pubs):
            problems.append(f'{a.base_topic}: publishers {base_pubs}, expected {a.expect_guard}')
        return problems

    def on_output(self, msg):
        if self.publisher is None:
            self.foreign.append(time.monotonic())

    def arm(self):
        from geometry_msgs.msg import Twist
        self.twist = Twist
        self.publisher = self.node.create_publisher(Twist, self.args.output_topic, 1)

    def publish(self, v, w):
        if self.publisher is None:
            return
        msg = self.twist()
        msg.linear.x, msg.angular.z = float(v), float(w)
        self.publisher.publish(msg)

    def tick(self):
        now_ns = self.node.get_clock().now().nanoseconds
        if self.image is not None and self.image_ns != self.last_inferred:
            self.last_inferred = self.image_ns
            self.reply = self.client.query(self.image, self.args.prompt)
            self.actions = self.reply.get('actions') if 'error' not in self.reply else None
        scan = self.scan or {}
        decision = self.governor.decide(now_ns=now_ns, image_ns=self.image_ns, scan=scan, actions=self.actions)
        self.publish(decision['v'], decision['w'])
        self.log.append(dict(t_ns=now_ns, image_ns=self.image_ns, scan_ns=scan.get('stamp_ns'),
                             first_action=self.actions[0] if self.actions else None,
                             infer_ms=self.reply.get('infer_ms'), round_trip_ms=self.reply.get('round_trip_ms'),
                             policy_error=self.reply.get('error'), **decision))
        return decision


def summarize(log, args, outcome, reply, published):
    def stats(key):
        values = [r[key] for r in log if r.get(key) is not None]
        if not values:
            return None
        ordered = sorted(values)
        return dict(n=len(values), mean=statistics.fmean(values), p95=ordered[max(0, int(0.95 * len(ordered)) - 1)])
    return dict(trial_id=args.trial_id, config_label=args.config_label, prompt=args.prompt, outcome=outcome,
                mode='drive' if published else 'shadow', host=socket.gethostname(),
                domain=os.environ.get('ROS_DOMAIN_ID'), ticks=len(log),
                duration_s=(log[-1]['t_ns'] - log[0]['t_ns']) / 1e9 if len(log) > 1 else 0.0,
                decisions=dict(Counter(r['decision'] for r in log)), reasons=dict(Counter(r['reason'] for r in log)),
                infer_ms=stats('infer_ms'), round_trip_ms=stats('round_trip_ms'),
                weights_sha256=reply.get('weights_sha256'), precision=reply.get('precision'),
                turn_check=args.turn_check, self_filter_m=args.self_filter_m, budget_s=args.budget_s,
                started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))


def spin_for(node, seconds):
    import rclpy
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        rclpy.spin_once(node, timeout_sec=0.01)


def main(argv=None):
    args = parse(argv)
    import rclpy
    rclpy.init()
    import rclpy.parameter
    node = rclpy.create_node('vla_drive', parameter_overrides=[
        rclpy.parameter.Parameter('use_sim_time', value=bool(args.sim_time))])
    bridge = Bridge(node, args)
    out = args.out / args.trial_id
    try:
        out.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        print(f'{out} exists; choose a new --trial-id')
        return 2
    outcome = None
    try:
        deadline = time.monotonic() + 6.0   # DDS discovery across containers can take seconds
        spin_for(node, 1.0)
        while time.monotonic() < deadline and (bridge.image is None or bridge.scan is None or (
                args.drive and any('_NODE_NAME_UNKNOWN_' in bridge.names(t, k)
                                   for t in (args.output_topic, args.base_topic) for k in ('pub', 'sub')))):
            spin_for(node, 0.2)
        problems = []
        if bridge.image is None:
            problems.append(f'no image on {args.image_topic}')
        if bridge.scan is None:
            problems.append(f'no scan on {args.scan_topic}')
        probe = bridge.client.query(bridge.image, args.prompt) if bridge.image else {'error': 'no image'}
        if 'error' in probe:
            problems.append('policy server: ' + probe['error'])
        if args.drive:
            problems += bridge.route_problems()
        print(json.dumps(dict(mode='drive' if args.drive else 'shadow', prompt=args.prompt, problems=problems,
                              first_action=(probe.get('actions') or [None])[0], infer_ms=probe.get('infer_ms')), indent=2))
        if problems:
            print('NOT STARTED')
            return 2
        if args.drive:
            host = socket.gethostname()
            print(f'\nDRIVE trial {args.trial_id}: "{args.prompt}" on {host}, budget {args.budget_s:.0f} s.')
            print('Operator beside the robot with the hardware stop? Ctrl+C stops the trial.')
            if input(f'Type the host name ({host}) to start: ').strip() != host:
                print('Cancelled. Nothing was published.')
                return 2
            bridge.arm()
            spin_for(node, 0.5)
        next_tick = time.monotonic()
        while outcome is None:
            spin_for(node, max(0.0, next_tick - time.monotonic()))
            next_tick += PERIOD_S
            decision = bridge.tick()
            if decision['decision'] == 'end':
                outcome = decision['reason']
    except KeyboardInterrupt:
        outcome = 'operator_stop'
    finally:
        if bridge.publisher is not None:
            end = time.monotonic() + 1.0
            while time.monotonic() < end:
                bridge.publish(0.0, 0.0)
                spin_for(node, 0.05)
        bridge.client.close()
        if bridge.log:
            with (out / 'decisions.jsonl').open('x') as stream:
                for row in bridge.log:
                    stream.write(json.dumps(row) + '\n')
            summary = summarize(bridge.log, args, outcome, bridge.reply, bridge.publisher is not None)
            (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
            print(json.dumps(summary, indent=2))
        node.destroy_node()
        rclpy.try_shutdown() if hasattr(rclpy, 'try_shutdown') else rclpy.shutdown()
    return 0


if __name__ == '__main__':
    sys.exit(main())
