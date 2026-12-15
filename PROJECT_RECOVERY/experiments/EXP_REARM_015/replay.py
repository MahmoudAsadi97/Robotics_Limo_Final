"""Private-DDS stamped source and result delay injection around the installed Nav2 monitor."""
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import sys
import time

import rclpy
from builtin_interfaces.msg import Time
from geometry_msgs.msg import TransformStamped, TwistStamped
from lifecycle_msgs.srv import ChangeState, GetState
from rclpy.clock import Clock, ClockType
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan
from std_srvs.srv import Trigger
from tf2_ros import StaticTransformBroadcaster
import original
from stamped_scan_interlock import StampedScanInterlock, ZERO


TOPICS = dict(request='/fixture/intent', to_monitor='/fixture/monitor_in', raw='/fixture/monitor_out',
              delivered='/fixture/monitor_delivered', final='/fixture/guarded')
SCENE = 'clear'


def ns(msg):
    return msg.header.stamp.sec * 10**9 + msg.header.stamp.nanosec


def message(stamp, vector):
    msg = TwistStamped()
    msg.header.stamp = Time(sec=stamp // 10**9, nanosec=stamp % 10**9)
    msg.header.frame_id = 'base_link'
    msg.twist.linear.x, msg.twist.linear.y, msg.twist.linear.z = vector[:3]
    msg.twist.angular.x, msg.twist.angular.y, msg.twist.angular.z = vector[3:]
    return msg


def vector(msg):
    v, w = msg.twist.linear, msg.twist.angular
    return v.x, v.y, v.z, w.x, w.y, w.z


class Guard(Node):
    def __init__(self):
        super().__init__('stamped_guard', start_parameter_services=False)
        self.core = StampedScanInterlock()
        self.to_monitor = self.create_publisher(TwistStamped, TOPICS['to_monitor'], 10)
        self.final = self.create_publisher(TwistStamped, TOPICS['final'], 10)
        self.create_subscription(TwistStamped, TOPICS['request'], self.offer, 10)
        self.create_subscription(TwistStamped, TOPICS['delivered'], self.filtered, 10)
        self.create_subscription(LaserScan, '/scan', self.scan, qos_profile_sensor_data)
        self.create_service(Trigger, '/fixture/rearm', self.rearm)
        self.create_timer(.025, self.tick, clock=Clock(clock_type=ClockType.STEADY_TIME))

    def clocks(self):
        return dict(ros_now_ns=self.get_clock().now().nanoseconds, monotonic_ns=time.monotonic_ns())

    def offer(self, msg):
        allowed = self.core.offer(ns(msg), vector(msg) if msg.header.frame_id == 'base_link' else None, **self.clocks())
        if allowed is None:
            self.final.publish(message(ns(msg), ZERO))
        else:
            self.to_monitor.publish(msg)

    def filtered(self, msg):
        output = self.core.filtered(ns(msg), vector(msg) if msg.header.frame_id == 'base_link' else None, **self.clocks())
        self.final.publish(message(ns(msg), output))

    def scan(self, msg):
        if not self.core.on_scan(msg, **self.clocks()):
            self.final.publish(message(0, ZERO))

    def tick(self):
        if not self.core.tick(**self.clocks()):
            self.final.publish(message(0, ZERO))

    def rearm(self, request, response):
        response.success = self.core.rearm(**self.clocks())
        response.message = self.core.reason
        return response


class Harness(Node):
    def __init__(self, executor, rows):
        super().__init__('rearm_replay', start_parameter_services=False)
        self.executor_for_test = executor
        self.rows = rows
        self.phase = SCENE
        self.hold = False
        self.raw, self.final = [], []
        self.next_scan = 0
        self.scan_index = 0
        self.scan_pub = self.create_publisher(LaserScan, '/scan', qos_profile_sensor_data)
        self.intent = self.create_publisher(TwistStamped, TOPICS['request'], 10)
        self.relay = self.create_publisher(TwistStamped, TOPICS['delivered'], 10)
        self.create_subscription(TwistStamped, TOPICS['final'], self.final.append, 10)
        self.create_subscription(TwistStamped, TOPICS['raw'], self.monitor_output, 10)
        self.tf = StaticTransformBroadcaster(self)

    def monitor_output(self, msg):
        self.raw.append(msg)
        if not self.hold:
            self.relay.publish(msg)

    def spin_until(self, predicate, timeout=2.):
        end = time.monotonic() + timeout
        while not predicate() and time.monotonic() < end:
            if time.monotonic() >= self.next_scan:
                self.scan_pub.publish(original.make_scan(self.rows[self.scan_index % len(self.rows)],
                                       self.get_clock().now().to_msg(), self.phase))
                self.scan_index += 1
                self.next_scan = time.monotonic() + .05
            self.executor_for_test.spin_once(timeout_sec=.005)
        if not predicate():
            raise TimeoutError('DDS wait expired')

    def for_seconds(self, seconds):
        end = time.monotonic() + seconds
        self.spin_until(lambda: time.monotonic() >= end, seconds + .2)

    def call(self, kind, name, request):
        client = self.create_client(kind, name)
        try:
            self.spin_until(client.service_is_ready, 5.)
            fut = client.call_async(request)
            self.spin_until(fut.done, 4.)
            return fut.result()
        finally:
            self.destroy_client(client)

    def rearm(self, expected=True):
        res = self.call(Trigger, '/fixture/rearm', Trigger.Request())
        if res.success != expected:
            raise ValueError(f'rearm returned {res.success}: {res.message}')

    def graph(self):
        return {key: dict(pub=[p.node_name for p in self.get_publishers_info_by_topic(topic)],
                          sub=[p.node_name for p in self.get_subscriptions_info_by_topic(topic)])
                for key, topic in TOPICS.items()}

    def setup(self):
        transforms = []
        for parent, child, x, z in [('odom', 'base_link', 0., 0.), ('base_link', 'laser_link', .103, -.034)]:
            tr = TransformStamped(); tr.header.stamp=self.get_clock().now().to_msg()
            tr.header.frame_id, tr.child_frame_id = parent, child
            tr.transform.translation.x, tr.transform.translation.z = x, z
            tr.transform.rotation.w = 1.
            transforms.append(tr)
        self.tf.sendTransform(transforms)
        for step in (1, 3):
            req = ChangeState.Request(); req.transition.id = step
            if not self.call(ChangeState, '/collision_monitor/change_state', req).success:
                raise ValueError('monitor lifecycle transition failed')
        if self.call(GetState, '/collision_monitor/get_state', GetState.Request()).current_state.label != 'active':
            raise ValueError('Nav2 monitor did not activate')
        pairs = [('rearm_replay','stamped_guard'), ('stamped_guard','collision_monitor'),
                 ('collision_monitor','rearm_replay'), ('rearm_replay','stamped_guard'), ('stamped_guard','rearm_replay')]
        expected = {key: dict(pub=[tx], sub=[rx]) for key,(tx,rx) in zip(TOPICS,pairs)}
        self.spin_until(lambda: self.graph() == expected, 5.)
        self.for_seconds(.3)
        self.rearm()
        return expected

    def check(self, out, name, stamp, speed, *, source='request', held=None):
        before, raw_before = len(self.final), len(self.raw)
        if source == 'request':
            self.intent.publish(message(stamp, (.10,0.,0.,0.,0.,0.)))
        else:
            self.relay.publish(held)
        self.spin_until(lambda: any(ns(m) == stamp for m in self.final[before:]))
        matches = [vector(m) for m in self.final[before:] if ns(m) == stamp]
        actual = matches[-1]
        out['cases'].append(dict(name=name, original_stamp_ns=stamp, expected_m_s=speed, received=actual,
                                 monitor_responses=len(self.raw)-raw_before, passed=abs(actual[0]-speed)<1e-6 and not any(actual[1:])))
        if not out['cases'][-1]['passed']:
            raise ValueError('wrong velocity for ' + name)


def exercise(h, out):
    out['graph'] = h.setup()
    now = lambda: h.get_clock().now().nanoseconds
    h.check(out, 'fresh_forward', now(), .10)
    h.phase = 'slow'; h.for_seconds(.15); h.check(out, 'nav2_slowdown', now(), .04)
    h.phase = 'close'; h.for_seconds(.15); h.check(out, 'nav2_stop', now(), 0.)
    h.phase = 'clear'; h.for_seconds(.15)
    h.hold = True
    stamp = now(); h.intent.publish(message(stamp, (.10,0.,0.,0.,0.,0.)))
    h.spin_until(lambda: bool(h.raw) and ns(h.raw[-1]) == stamp)
    held = h.raw[-1]
    if vector(held)[0] <= 0:
        raise ValueError('delay injection requires an actual nonzero Nav2 result')
    h.phase = 'all_invalid'; h.for_seconds(.07); h.rearm(False)
    before_rearm = now(); h.phase = 'clear'; h.for_seconds(.07); h.rearm(); h.hold = False
    h.check(out, 'pre_fault_nav2_output_delivered_after_rearm', stamp, 0., source='held', held=held)
    h.check(out, 'pre_rearm_intent_delivered_after_rearm', before_rearm, 0.)
    fresh = now(); h.check(out, 'fresh_after_explicit_rearm', fresh, .10)
    h.check(out, 'duplicate_nav2_result', fresh, 0., source='held', held=h.raw[-1]); h.check(out, 'replayed_source', fresh, 0.)
    h.check(out, 'future_source', now()+1_000_000_000, 0.)
    h.check(out, 'fresh_after_rejections', now(), .10)
    last = len(h.final); start=time.monotonic();h.for_seconds(.4)
    zeros = [m for m in h.final[last:] if vector(m) == ZERO]
    out['silence'] = dict(window_s=time.monotonic()-start, fresh_scans_continued=True, zero_messages=len(zeros),
                          nonzero_messages=sum(vector(m)!=ZERO for m in h.final[last:]))
    if not zeros or out['silence']['nonzero_messages'] or h.graph()!=out['graph']:
        raise ValueError('command-silence or final ownership check failed')
    h.check(out, 'fresh_after_command_timeout', now(), .10)


def main():
    original.guard()
    files = ['/original.py','/replay.py','/scan_interlock.py','/stamped_scan_interlock.py']
    out = dict(experiment='EXP_REARM_015', mode='hardware_free_private_dds', passed=False,cases=[],
               source_sha256={p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in files},
               inputs={str(p):h for p,h in original.INPUTS.items()})
    rclpy.init(); executor=SingleThreadedExecutor(); guard=Guard(); h=Harness(executor,json.loads(Path('/scans.json').read_bytes())['rows'])
    executor.add_node(guard); executor.add_node(h)
    proc=subprocess.Popen([str(original.EXEC),'--ros-args','--params-file','/team.yaml','-p','enable_stamped_cmd_vel:=true',
                          '-r','/cmd_vel_mux:='+TOPICS['to_monitor'],'-r','/cmd_vel:='+TOPICS['raw']],stdout=sys.stderr,stderr=sys.stderr)
    try:
        exercise(h,out);out['passed']=True
    except Exception as exc:
        out['error']=type(exc).__name__+': '+str(exc)
        out['last_monitor_returns']=[{'stamp_ns':ns(m),'speed':m.twist.linear.x,'frame_id':m.header.frame_id} for m in h.raw[-4:]]
        out['guard_reason']=guard.core.reason
    finally:
        proc.send_signal(signal.SIGINT)
        try:proc.wait(timeout=4)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
        out['monitor_returncode']=proc.returncode
        executor.shutdown();h.destroy_node();guard.destroy_node();rclpy.shutdown()
    print(json.dumps(out,indent=2,allow_nan=False))
    return 0 if out['passed'] and out['monitor_returncode']==0 else 1


if __name__ == '__main__':
    sys.exit(main())
