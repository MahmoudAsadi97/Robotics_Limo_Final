"""Read-only input bridge for the isolated, stationary safety graph.

The odom frame is anchored at the stationary base. Only observed, zero-motion
chassis packets can advance its timestamp. No command, serial or PTY interface.
"""
import json
from pathlib import Path
import socket
import struct
import threading
import time

from geometry_msgs.msg import TransformStamped
from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster

import course_bridge_host as bridge
import sensor_tf


ROOT = Path('/supervisor')
PACKET = struct.Struct('!QH8s')
SENSORS = {bridge.SCAN: 'scans', bridge.DEPTH: 'depth', bridge.INFO: 'camera_info'}
CHASSIS = {0x221: 'wheel_samples', 0x311: 'wheel_counters', 0x211: 'system_status'}
MAX_AGE_NS = 250_000_000
# The controller reports its system state at 2 Hz, not at the wheel rate.
AGES = {key: MAX_AGE_NS for key in (*SENSORS.values(), *CHASSIS.values(), 'odom_tf')}
AGES['system_status'] = 1_000_000_000


class Inputs:
    def __init__(self, node, *, stationary_feedback=True):
        self.node = node
        self.lock = threading.Lock()
        self.end = threading.Event()
        self.failure = None
        self.sockets = []
        self.threads = []
        self.counts = dict.fromkeys(AGES, 0)
        self.latest = {}
        self.counters = None
        self.fixed = StaticTransformBroadcaster(node)
        # A live driver owns odom and the serial port exclusively. Never
        # anchor a stationary transform when that driver is in the graph.
        self.odometry = TransformBroadcaster(node) if stationary_feedback else None
        self.pubs = {t: node.create_publisher(bridge.TOPICS[t], t, 1) for t in SENSORS}

    def start(self):
        if self.sockets or self.end.is_set():
            raise RuntimeError('Input bridge is single use')
        mounts = sensor_tf.profile((ROOT/'sensor_unit').read_text().strip())
        edges = dict(sensor_tf.LINKS, camera_link=('base_footprint', mounts['camera_link']))
        edges.update({child: (row[0], row[1:]) for child, row in mounts['driver'].items()})
        self.fixed.sendTransform([sensor_tf.message(self.node, parent, child, values)
                                  for child, (parent, values) in edges.items()])
        try:
            channels=[('telemetry', self._sensor)]
            if self.odometry is not None:
                channels.append(('feedback', self._wheel))
            for name, receive in channels:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sockets.append(sock)
                sock.settimeout(5.)
                sock.connect(str(ROOT/name))
                sock.settimeout(None)  # close() interrupts receive even during device startup
                thread = threading.Thread(target=self._read, args=(sock, receive),
                                          name=name, daemon=True)
                thread.start()
                self.threads.append(thread)
        except BaseException:
            self.close()
            raise

    def _read(self, sock, receive):
        try:
            while not self.end.is_set():
                receive(sock)
        except Exception as exc:
            with self.lock:
                if not self.end.is_set():
                    self.failure = (threading.current_thread().name, exc)
                    self.end.set()

    def _record(self, key, stamp):
        if not 0 <= time.time_ns()-stamp <= AGES[key]:
            raise ValueError(f'Stale or future {key} timestamp')
        if key in self.latest and stamp <= self.latest[key]:
            raise ValueError(f'Non-increasing {key} timestamp')
        self.latest[key] = stamp
        self.counts[key] += 1

    def _sensor(self, sock):
        size, n = bridge.PREFIX.unpack(bridge.receive(sock, bridge.PREFIX.size))
        if not 0 < size <= bridge.MAX_HEADER or n > bridge.MAX_BODY:
            raise ValueError('Malformed sensor payload size')
        meta = json.loads(bridge.receive(sock, size))
        if not isinstance(meta, dict) or meta.get('topic') not in SENSORS:
            raise ValueError('Unexpected safety input topic')
        topic, msg = bridge.decode(meta, bridge.receive(sock, n))
        expected = sensor_tf.LASER if topic == bridge.SCAN else sensor_tf.COLOR
        if msg.header.frame_id != expected:
            raise ValueError(f'Unexpected frame on {topic}')
        if topic != bridge.SCAN and (msg.width, msg.height) != (640, 480):
            raise ValueError('Unexpected registered camera dimensions')
        if topic == bridge.INFO and min(msg.k[0], msg.k[4]) <= 0:
            raise ValueError('Invalid camera intrinsics')
        if topic == bridge.DEPTH and msg.encoding not in ('16UC1', '32FC1'):
            raise ValueError('Unexpected registered depth encoding')
        with self.lock:
            if self.end.is_set():
                return
            self._record(SENSORS[topic], meta['stamp_ns'])
            self.pubs[topic].publish(msg)

    def _wheel(self, sock):
        stamp, code, body = PACKET.unpack(bridge.receive(sock, PACKET.size))
        if code not in CHASSIS:
            raise ValueError(f'Unexpected feedback identifier {code:#x}')
        with self.lock:
            if self.end.is_set():
                return
            self._check_wheel_age(time.time_ns())
            if code == 0x211:
                # LM-003520 at rest: normal state, idle control, no error, four-wheel mode.
                if body[:2] != bytes(2) or body[4:7] != bytes(3):
                    raise ValueError(f'Expected idle chassis. State {body[0]}, control mode {body[1]}, '
                                     f'motion mode {body[6]}, errors {body[4:6].hex()}')
            elif code == 0x311:
                if self.counters is not None and body != self.counters:
                    raise ValueError('Wheel counters changed')
                self.counters = body
            elif body[:6] != bytes(6):
                raise ValueError('Nonzero chassis velocity')
            self._record(CHASSIS[code], stamp)
            if (code != 0x221 or self.counts['wheel_counters'] < 2
                    or not self.counts['system_status']):
                return
            transform = TransformStamped()
            transform.header.frame_id = 'odom'
            transform.child_frame_id = 'base_link'
            transform.header.stamp.sec, transform.header.stamp.nanosec = divmod(stamp, 10**9)
            transform.transform.rotation.w = 1.
            self.odometry.sendTransform(transform)
            self._record('odom_tf', stamp)

    def _check_wheel_age(self, now):
        for key in CHASSIS.values():
            if key in self.latest and not 0 <= now-self.latest[key] <= AGES[key]:
                raise RuntimeError(f'Expired chassis input {key}')

    def check(self):
        with self.lock:
            if self.failure:
                name, exc = self.failure
                raise RuntimeError(f'{name} input failed: {exc}') from exc
            if (self.end.is_set() or len(self.threads) != (2 if self.odometry is not None else 1)
                    or not all(t.is_alive() for t in self.threads)):
                raise RuntimeError('Stationary input bridge is not running')
            self._check_wheel_age(time.time_ns())

    def _fresh(self, now):
        if self.odometry is None:
            return (not self.end.is_set() and all(k in self.latest and
                    0 <= now-self.latest[k] <= AGES[k] for k in SENSORS.values()))
        return (not self.end.is_set() and self.counts['wheel_counters'] >= 2
                and all(k in self.latest and 0 <= now-self.latest[k] <= age
                        for k, age in AGES.items()))

    def fresh(self):
        with self.lock:
            return self._fresh(time.time_ns())

    def status(self):
        with self.lock:
            now = time.time_ns()
            return dict(self.counts, fresh=self._fresh(now),
                        ages_ms={k: round((now-v)/1e6, 1) for k, v in self.latest.items()})

    def close(self):
        self.end.set()
        for sock in self.sockets:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()
        for worker in self.threads:
            worker.join(timeout=2.)
            if worker.is_alive():
                raise RuntimeError(f'{worker.name} input did not shut down')
