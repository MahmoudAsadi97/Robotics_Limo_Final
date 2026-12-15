"""One private DDS graph with an installed guard, synthetic requester and recorder."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import rclpy
from geometry_msgs.msg import Twist

NS = '/guard_offline_fixture'
SOURCE, OUTPUT = NS + '/request', NS + '/guard_output'
CONFIG = Path('/opt/limo_ws/install/share/limo_lab/config/cmd_vel_guard.yaml')
MODULE = Path('/opt/limo_ws/install/lib/python3.12/site-packages/limo_lab/cmd_vel_guard.py')
BINARY = '/opt/limo_ws/install/lib/limo_lab/cmd_vel_guard'


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def verify_isolation():
    require(set(p.name for p in Path('/sys/class/net').iterdir()) == {'lo'}, 'unexpected network')
    require(os.environ.get('ROS_DOMAIN_ID') == '94', 'unexpected DDS domain')
    require(os.environ.get('ROS_AUTOMATIC_DISCOVERY_RANGE') == 'LOCALHOST', 'unexpected discovery')
    for pattern in ('ttyUSB*', 'ttyACM*', 'ttyTHS*', 'video*', 'ydlidar', 'nvidia*', 'nvhost*', 'bus/usb', 'gpiochip*'):
        require(not list(Path('/dev').glob(pattern)), 'hardware visible: ' + pattern)
    require(not Path('/var/run/docker.sock').exists(), 'Docker socket visible')
    require(hashlib.sha256(CONFIG.read_bytes()).hexdigest() ==
            '316bf3b303ab84e1c7be939d52320a8d37ce2d4ea034799f37f19e223226a513', 'config changed')
    require(hashlib.sha256(MODULE.read_bytes()).hexdigest() ==
            'f7071ab6dcbde0fc506997b9889931e465661c15dae45888e293476d4c92b001', 'guard changed')


def require_endpoints(node):
    expected = {SOURCE: (['requester_recorder'], ['cmd_vel_guard']),
                OUTPUT: (['cmd_vel_guard'], ['requester_recorder'])}
    require(set(node.get_node_names()) == {'requester_recorder', 'cmd_vel_guard'}, 'unexpected nodes')
    supported = {t for t, types in node.get_topic_names_and_types() if 'geometry_msgs/msg/Twist' in types}
    require(supported == set(expected), 'unexpected Twist topic')
    state = {}
    for topic, (writers, readers) in expected.items():
        w = [e.node_name for e in node.get_publishers_info_by_topic(topic)]
        r = [e.node_name for e in node.get_subscriptions_info_by_topic(topic)]
        require((w, r) == (writers, readers), 'unexpected endpoints: ' + topic)
        state[topic] = dict(writers=w, readers=r)
    return state


def run():
    verify_isolation()
    rclpy.init()
    node = rclpy.create_node('requester_recorder', namespace=NS, enable_rosout=False)
    pub = node.create_publisher(Twist, SOURCE, 10)
    outputs = []
    node.create_subscription(Twist, OUTPUT, lambda m: outputs.append(
        (time.monotonic(), m.linear.x, m.angular.z)), 10)

    def spin(duration):
        end = time.monotonic() + duration
        while time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=min(0.01, max(0.0, end - time.monotonic())))

    args = [BINARY, '--ros-args', '--params-file', str(CONFIG),
            '-r', '/cmd_vel:=' + SOURCE, '-r', '/cmd_vel_safe:=' + OUTPUT]
    guard = subprocess.Popen(args, stdout=sys.stderr, stderr=sys.stderr)
    try:
        until = time.monotonic() + 6
        while time.monotonic() < until and guard.poll() is None:
            spin(0.05)
            if outputs and node.count_subscribers(SOURCE) == 1:
                break
        graph = require_endpoints(node)
        require(outputs and outputs[-1][1:] == (0.0, 0.0), 'missing initial zero')
        cmd = Twist()
        cmd.linear.x, cmd.angular.z = 0.125, -0.25
        sent = time.monotonic()
        pub.publish(cmd)
        spin(1.05)
        selected = [(t, x, z) for t, x, z in outputs if t >= sent]
        active = [t for t, x, z in selected if (x, z) == (0.125, -0.25)]
        require(active, 'guard did not forward request')
        stopped = [t for t, x, z in selected if t > active[-1] and x == z == 0.0]
        require(len(stopped) >= 3, 'insufficient repeated zero publications')
        delay = stopped[0] - sent
        require(0.48 <= delay <= 0.72, 'timeout outside planned fixture tolerance')
        require(all((x, z) == (0.0, 0.0) for t, x, z in selected if t >= stopped[0]), 'resumed output')
        # A separate synthetic request establishes an active last output before process loss.
        require_endpoints(node)
        counts = len(outputs)
        pub.publish(cmd)
        end = time.monotonic() + 0.35
        while time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=0.01)
            if any((x,z) == (0.125,-0.25) for _,x,z in outputs[counts:]):
                break
        require(len(outputs) > counts and outputs[-1][1:] == (0.125,-0.25), 'injection setup failed')
        guard.kill()  # Kill this experiment's own child only, simulating ungraceful exit.
        rc = guard.wait(timeout=2)
        spin(0.15)   # Drain in-flight DDS samples before assessing output silence.
        before = len(outputs)
        began = time.monotonic()
        spin(0.8)
        window = time.monotonic() - began
        require(rc == -signal.SIGKILL and len(outputs) == before, 'unexpected post-exit output')
        print(json.dumps(dict(context='synthetic_private_DDS', graph=graph, last_input_to_first_zero_s=delay,
            repeated_zero_count=len(stopped), command_output_count=len(active), timeout_setting_s=0.5,
            timing_trace_ms=[[round((t-sent)*1000,3),x,z] for t,x,z in selected],
            abrupt_exit_code=rc, last_observed_output=outputs[-1][1:], late_output_count=len(outputs)-before,
            drain_s=0.15, post_exit_observation_s=window, passed=True), indent=2))
    finally:
        if guard.poll() is None:
            guard.kill()
            guard.wait(timeout=2)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    run()
