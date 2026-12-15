"""One-way touchscreen software stop. Independent hardware stopping is still required."""
from contextlib import ExitStack
import fcntl
import json
import os
import signal
import stat
import struct
import sys
import threading
import time

import rclpy
from rclpy.clock import Clock, ClockType
from rclpy.duration import Duration
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import Bool


DEVICE = '/dev/limo-touch'
NODE = 'limo_touch_stop'
EV_SYN, SYN_DROPPED, EV_KEY, BTN_TOUCH = 0, 3, 1, 0x14A
EVENT = struct.Struct('@llHH4x')  # Linux input_event, skip value including all coordinates
MAX_GAP = 0.20


def _query(fd, number, size):
    # Linux arm64 _IOC(_IOC_READ, 'E', number, size).
    return fcntl.ioctl(fd, (2 << 30) | (size << 16) | (ord('E') << 8) | number, bytes(size))


def _touch_bit(fd, number):
    bits = _query(fd, number, 96)  # KEY_MAX = 0x2ff
    return bool(bits[BTN_TOUCH // 8] & (1 << (BTN_TOUCH % 8)))


def _open(stack):
    fd = os.open(DEVICE, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    stack.callback(os.close, fd)
    if not stat.S_ISCHR(os.fstat(fd).st_mode):
        raise OSError('Expected an evdev character device')
    bus, vendor, product, _ = struct.unpack('@HHHH', _query(fd, 0x02, 8))
    name = _query(fd, 0x06, 256).split(b'\0', 1)[0]
    if (bus, vendor, product) != (3, 0x0484, 0x5750) or name != b'QDtech MPI7003':
        raise OSError('Unexpected touchscreen ID or name')
    if not _touch_bit(fd, 0x20 + EV_KEY):
        raise OSError('Missing BTN_TOUCH capability')
    return fd


def _check_events(fd):
    for _ in range(32):
        try:
            data = os.read(fd, 32 * EVENT.size)
        except BlockingIOError:
            return
        if not data or len(data) % EVENT.size:
            raise OSError('Incomplete touchscreen event stream')
        for _, _, kind, code in EVENT.iter_unpack(data):
            if (kind, code) == (EV_SYN, SYN_DROPPED):
                raise OSError('Touchscreen event queue overrun')
            if (kind, code) == (EV_KEY, BTN_TOUCH):
                raise OSError('Touch contact changed')  # Also catch release during startup.
    raise OSError('Touchscreen event backlog')


class TouchStop:
    """Supply a dedicated limo_touch_stop node. A latch lasts for the entire session."""

    def __init__(self, node):
        self.node = node
        self.latched = self.closed = False
        self.reason = ''
        self.lock = threading.Lock()
        self.inputs = ExitStack()
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                         durability=DurabilityPolicy.VOLATILE)
        self.pub = node.create_publisher(Bool, '/safety/estop', qos)
        self.started = False
        self.max_gap=self.max_write=0.
        self.readers=3 if os.getenv('LIMO_STAND_PANEL')=='1' else 0
        self.ready_since = self.last = time.monotonic()
        try:
            # EVIOCGKEY can flush queued key events on its own evdev client.
            # A second open (not dup) keeps every tap on the event client.
            self.events = _open(self.inputs)
            self.state = _open(self.inputs)
            if not os.path.samestat(os.fstat(self.events), os.fstat(self.state)):
                raise OSError('Touchscreen changed while opening')
        except OSError as exc:
            self.latched, self.reason = True, str(exc)
            self.inputs.close()
        try:
            self.timer = node.create_timer(0.05, self.poll, clock=Clock(clock_type=ClockType.STEADY_TIME))
            self.poll()
        except BaseException:
            self.inputs.close()
            raise

    def poll(self):
        with self.lock:
            if self.closed:
                return
            if not self.latched:
                try:
                    if _touch_bit(self.state, 0x18):  # EVIOCGKEY
                        raise OSError('Touch contact active')
                    _check_events(self.events)
                    now = time.monotonic()
                    if self.started:
                        self.max_gap=max(self.max_gap,now-self.last)
                    if now - self.last >= MAX_GAP:
                        if self.started:
                            raise OSError(f'Touchscreen polling delayed by {now-self.last:.3f} s')
                        self.ready_since = now
                    self.last = now
                    if not self.started and self.readers and self.pub.get_subscription_count()<self.readers:
                        # Do not publish a clear before the monitor, mux and gate
                        # have all discovered this source. Still detect every tap.
                        self.ready_since=now
                        return
                    # ROS discovery may block timer creation. Withhold the first
                    # clear until a continuous run of timely hardware polls.
                    # Contact, disconnect and queue loss latch even at startup.
                    if now-self.ready_since < .6:
                        return
                    self.started = True
                except OSError as exc:
                    self.latched, self.reason = True, str(exc)
            before=time.monotonic()
            self.pub.publish(Bool(data=self.latched))
            self.max_write=max(self.max_write,time.monotonic()-before)
            if self.latched:
                self.node.get_logger().error('Touch stop latched. ' + self.reason, once=True)

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.latched = self.closed = True
            self.reason = self.reason or 'Touchscreen stop source shutting down'
            try:
                self.pub.publish(Bool(data=True))
            finally:
                self.inputs.close()
                self.timer.cancel()


def verify_contact(source,done):
    """Verify a press and release via actual evdev and the ROS stop topic."""
    seen=[]
    def observe(msg,info):
        if not 0<=time.time_ns()-info['source_timestamp']<250_000_000:
            raise RuntimeError('Stale panel heartbeat')
        if not msg.data and seen and seen[-1]:
            raise RuntimeError('Latch lost after contact')
        seen.append(msg.data)
    node=source.node
    node.create_subscription(Bool,'/safety/estop',observe,5)
    deadline=time.monotonic()+115
    ready=False
    released=None
    while not done.is_set() and time.monotonic()<deadline:
        rclpy.spin_once(node,timeout_sec=.05)
        if source.latched:
            if not ready or source.reason not in ('Touch contact active','Touch contact changed'):
                raise RuntimeError('Panel stopped without a verified tap. '+source.reason)
            if _touch_bit(source.state,0x18):
                released=None
            elif released is None:
                released=time.monotonic()
            elif time.monotonic()-released>=.6 and seen[-10:]==[True]*10:
                print(json.dumps(dict(event='touch_verified',contact=True,released=True,
                    latched=True,stop_heartbeats=seen.count(True),motor_access=False)),flush=True)
                return
        elif not ready and len(seen)>=10:
            ready=True
            print('Ready. Tap a blank area of the robot touchscreen once, then release.',flush=True)
    raise TimeoutError('No verified panel contact and release. No motion requested.')


def main():
    # Keep DDS alive through the final stop on normal termination, SIGINT and SIGTERM.
    done = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: done.set())
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node(NODE, use_global_arguments=False)
    try:
        if len(sys.argv)>1 and (sys.argv[1:]!=['--verify-contact'] or
                os.getenv('ROS_DOMAIN_ID')!='95' or os.listdir('/sys/class/net')!=['lo']):
            raise RuntimeError('Contact verification requires the isolated session')
        # Never clear a pre-existing lock or join an active motor graph.
        domain=os.getenv('ROS_DOMAIN_ID')
        if domain=='93' and os.getenv('ROS_LOCALHOST_ONLY')=='1':
            deadline=time.monotonic()+2.
            while time.monotonic()<deadline and not done.is_set():
                rclpy.spin_once(node, timeout_sec=.05)
                if any(node.count_publishers(t) for t in
                       ('/safety/estop','/cmd_vel','/cmd_vel_mux','/cmd_vel_safe','/odom')):
                    raise RuntimeError('Stop source or command graph already active')
            readers=node.get_subscriptions_info_by_topic('/safety/estop')
            if [r.node_name for r in readers]!=['limo_course_sensor_export'] or done.is_set():
                raise RuntimeError('Expected only the session sensor supervisor')
        elif domain=='95' and os.listdir('/sys/class/net')==['lo']:
            rclpy.spin_once(node, timeout_sec=0.05)
        else:
            raise RuntimeError('Use the managed robot session')
        source = TouchStop(node)
        try:
            if len(sys.argv)>1:
                return verify_contact(source,done)
            # Keep the executor attached. Reattaching every poll can stall
            # the input loop during DDS discovery on the Jetson.
            executor=rclpy.get_global_executor()
            executor.add_node(node)
            try:
                while not done.is_set() and rclpy.ok():
                    executor.spin_once(timeout_sec=0.05)
            finally:
                executor.remove_node(node)
        finally:
            source.close()
            if source.readers:
                print(json.dumps(dict(event='panel_timing',max_gap_ms=round(source.max_gap*1000,1),
                         max_write_ms=round(source.max_write*1000,1))),flush=True)
            # Keep the writer present while subscribers process the last
            # stop, before DDS tears down discovery for this participant.
            for _ in range(6):
                time.sleep(.05)
                source.pub.publish(Bool(data=True))
            source.pub.wait_for_all_acked(Duration(seconds=0.2))
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
