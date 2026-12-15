"""Observe raw and guarded Twist outputs while replaying real stationary LiDAR data and faults."""
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import sys
import time

import rclpy
from geometry_msgs.msg import TransformStamped, Twist
from lifecycle_msgs.srv import ChangeState, GetState
from std_msgs.msg import String
from std_srvs.srv import Trigger

import original


EXPECTED_GRAPH = {
    '/cmd_vel_mux': (['software_replay'], ['collision_monitor']),
    '/monitor_cmd': (['collision_monitor'], ['scan_quality_interlock', 'software_replay']),
    '/cmd_vel': (['scan_quality_interlock'], ['software_replay']),
    '/scan': (['software_replay'], ['collision_monitor', 'scan_quality_interlock']),
}


class Fixture(original.Fixture):
    def __init__(self, rows, out):
        super().__init__(rows, out)
        self.node.create_subscription(Twist, '/monitor_cmd', self.raw, 10)
        self.node.create_subscription(String, '/fixture/interlock_state', self.status, 10)
        self.rearm = self.node.create_client(Trigger, '/fixture/manual_rearm')

    def raw(self, msg):
        self.event('raw', linear_x=msg.linear.x, angular_z=msg.angular.z,
                   other=[msg.linear.y, msg.linear.z, msg.angular.x, msg.angular.y])

    def status(self, msg):
        self.event('interlock', **json.loads(msg.data))

    def endpoints(self):
        return {topic: (sorted(ep.node_name for ep in self.node.get_publishers_info_by_topic(topic)),
                        sorted(ep.node_name for ep in self.node.get_subscriptions_info_by_topic(topic)))
                for topic in EXPECTED_GRAPH}

    def call(self, client, request):
        if not client.wait_for_service(timeout_sec=5):
            raise RuntimeError('unavailable service ' + client.srv_name)
        future = client.call_async(request)
        rclpy.spin_until_future_complete(self.node, future, timeout_sec=4)
        if not future.done():
            raise RuntimeError('service timed out: ' + client.srv_name)
        return future.result()

    def setup(self):
        transforms = []
        for parent, child, x, z in [('odom', 'base_link', 0., 0.), ('base_link', 'laser_link', .103, -.034)]:
            tf = TransformStamped()
            tf.header.stamp = self.node.get_clock().now().to_msg()
            tf.header.frame_id, tf.child_frame_id = parent, child
            tf.transform.translation.x, tf.transform.translation.z = x, z
            tf.transform.rotation.w = 1.
            transforms.append(tf)
        self.tf.sendTransform(transforms)
        change = self.node.create_client(ChangeState, '/collision_monitor/change_state')
        states = self.node.create_client(GetState, '/collision_monitor/get_state')
        for step in (1, 3):
            req = ChangeState.Request()
            req.transition.id = step
            if not self.call(change, req).success:
                raise RuntimeError('failed monitor lifecycle transition ' + str(step))
        if self.call(states, GetState.Request()).current_state.label != 'active':
            raise RuntimeError('monitor inactive')
        deadline = time.monotonic() + 4
        while self.endpoints() != EXPECTED_GRAPH and time.monotonic() < deadline:
            rclpy.spin_once(self.node, timeout_sec=.03)
        self.check_graph()

    def check_graph(self):
        endpoints = self.endpoints()
        self.out['graph_checks'].append(dict(phase=self.phase, endpoints=endpoints))
        if endpoints != EXPECTED_GRAPH:
            raise RuntimeError('unexpected command or scan endpoint: ' + str(endpoints))

    def deliberate_rearm(self, expected):
        response = self.call(self.rearm, Trigger.Request())
        self.event('rearm_result', accepted=response.success, reason=response.message)
        if response.success != expected:
            raise RuntimeError('unexpected rearm result during ' + self.phase + ': ' + response.message)

    def replay(self, name, duration):
        # 011 assembles the same scans, injected ranges and continued 20 Hz positive requests.
        original.Fixture.replay(self, name, duration)
        self.check_graph()

    def quiet(self):
        self.phase = 'quiet'
        self.event('phase_start')
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            rclpy.spin_once(self.node, timeout_sec=.01)
        self.check_graph()


def zero_or_speed(e, speed):
    return abs(e['linear_x']-speed)<1e-6 and e['angular_z']==0 and not any(e['other'])


def score(out):
    phases = {}
    events = out['events']
    first_zero = {}
    # Expected raw and guarded values after each DDS transition.
    expected = {'startup': (.10, 0), 'baseline': (.10, .10), 'slow': (.04, .04), 'close': (0, 0),
                'recovered': (.10, .10), 'all_invalid': (.10, 0), 'await_rearm': (.10, 0),
                'released': (.10, .10), 'old_stamps': (0, 0), 'after_stale': (.10, 0),
                'before_loss': (.10, .10), 'loss': (0, 0), 'after_loss': (.10, 0),
                'final_release': (.10, .10)}
    for phase, speeds in expected.items():
        samples = [e for e in events if e['phase']==phase]
        start = next(e['t'] for e in samples if e['kind']=='phase_start')
        settled_after = 1.30 if phase=='loss' else .35
        values = {}
        for channel, speed in zip(('raw','output'), speeds):
            messages = [e for e in samples if e['kind']==channel]
            settled = [e for e in messages if e['t']-start >= settled_after]
            values[channel] = dict(expected_m_s=speed, settled_receipts=len(settled),
                                   matching_receipts=sum(zero_or_speed(e, speed) for e in settled),
                                   passed=bool(settled) and all(zero_or_speed(e, speed) for e in settled))
            if phase in ('all_invalid', 'old_stamps', 'loss') and channel=='output':
                zeros = [e for e in messages if zero_or_speed(e, 0)]
                mark = (next(e['t'] for e in samples if e['kind']=='scan') if phase!='loss' else
                        max(e['t'] for e in events if e['phase']=='before_loss' and e['kind']=='scan'))
                first_zero[phase] = next((round(e['t']-mark, 6) for e in zeros if e['t']>=mark), None)
        values['requests'] = sum(e['kind']=='request' for e in samples)
        values['scans'] = sum(e['kind']=='scan' for e in samples)
        phases[phase] = values
    out['phases'] = phases
    last_scan = max(e['t'] for e in events if e['phase']=='final_release' and e['kind']=='scan')
    silent = [e for e in events if e['phase']=='quiet' and e['t']-last_scan > .35]
    zero = [e for e in events if e['phase']=='quiet' and e['kind']=='output' and zero_or_speed(e, 0)]
    first_zero['no_scan_or_command'] = round(zero[0]['t'] - last_scan, 6) if zero else None
    final = [e for e in silent if e['kind']=='output']
    raw = [e for e in silent if e['kind']=='raw']
    out['quiet'] = dict(settled_final_receipts=len(final), settled_raw_receipts=len(raw),
                        guarded_zeros=bool(final) and all(zero_or_speed(e, 0) for e in final),
                        timer_reported_fault=any(e['phase']=='quiet' and e['kind']=='interlock'
                                                 and e['source']=='watchdog' and not e['armed']
                                                 for e in events))
    out['first_final_zero_after_fault_s'] = first_zero
    out['passed'] = (all(v[k]['passed'] for v in phases.values() for k in ('raw','output'))
                     and phases['baseline']['scans']==52 and all(t is not None for t in first_zero.values())
                     and first_zero['all_invalid'] < .10
                     and first_zero['old_stamps'] < .10 and first_zero['loss'] < .35
                     and first_zero['no_scan_or_command'] < .35 and not raw
                     and out['quiet']['guarded_zeros'] and out['quiet']['timer_reported_fault'])


def main(out):
    original.guard()
    files = ('/original.py', '/scan_interlock.py', '/interlock_node.py', '/replay.py')
    out['fixture_sha256'] = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in files}
    out['input_sha256'] = {str(k): v for k,v in original.INPUTS.items()}
    if out['fixture_sha256']['/original.py'] != 'd6790bedba299720f7fe0902ea03be4b9530e3171e189ffca44376a575b30a2c':
        raise RuntimeError('011 fixture source changed')
    if out['fixture_sha256']['/scan_interlock.py'] != 'c7544dee67cff0057d23a97a08afba63338a6fec4aecad78b06d7b1a7ae255f8':
        raise RuntimeError('scan-quality core differs from the reviewed revision')
    rows = json.loads(Path('/scans.json').read_bytes())['rows']
    make_scan = original.make_scan

    def make_dated_scan(row, stamp, phase):
        if phase=='old_stamps':
            stamp.sec -= 2
        return make_scan(row, stamp, phase)

    original.make_scan = make_dated_scan
    rclpy.init()
    runner = Fixture(rows, out)
    processes = []
    try:
        for cmd in ([str(original.EXEC), '--ros-args', '--params-file', '/team.yaml',
                     '-r', '/cmd_vel:=/monitor_cmd'], [sys.executable, '-B', '/interlock_node.py']):
            processes.append(subprocess.Popen(cmd, stdout=sys.stderr, stderr=sys.stderr, start_new_session=True))
        runner.setup()
        runner.deliberate_rearm(False)
        runner.replay('startup', .85)
        runner.deliberate_rearm(True)
        for phase, seconds in [('baseline', 5.2), ('slow', 1.3), ('close', 1.3), ('recovered', 1.3),
                               ('all_invalid', 1.3)]:
            runner.replay(phase, seconds)
        runner.deliberate_rearm(False)
        runner.replay('await_rearm', 1.0)
        runner.deliberate_rearm(True)
        runner.replay('released', 1.0)
        runner.replay('old_stamps', 1.0)
        runner.deliberate_rearm(False)
        runner.replay('after_stale', 1.0)
        runner.deliberate_rearm(True)
        runner.replay('before_loss', 1.0)
        runner.replay('loss', 1.9)
        runner.deliberate_rearm(False)
        runner.replay('after_loss', 1.0)
        runner.deliberate_rearm(True)
        runner.replay('final_release', 1.0)
        runner.quiet()
        score(out)
    finally:
        for proc in reversed(processes):
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2)
        out['exit_codes'] = [p.returncode for p in processes]
        runner.node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    result = {'experiment':'EXP_STOP_INTERLOCK_012', 'events':[], 'graph_checks':[], 'passed':False}
    try:
        main(result)
    except Exception as exc:
        result['error'] = repr(exc)
    print(json.dumps(result, allow_nan=False))
    sys.exit(0 if result.get('passed') else 1)
