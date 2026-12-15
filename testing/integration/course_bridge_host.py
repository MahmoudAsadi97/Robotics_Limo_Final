"""Publish selected Jazzy sensor samples in Foxy and return box observations over local IPC."""
import array
import json
import math
import os
from pathlib import Path
import select
import signal
import socket
import stat
import struct
import sys

import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, Image, LaserScan
from std_msgs.msg import String

import course_telemetry

RGB = '/camera/color/image_raw'
DEPTH = '/camera/depth/image_raw'
INFO = '/camera/color/camera_info'
SCAN = '/scan'
OBS = '/mission/box_observations'
TOPICS = {RGB: Image, DEPTH: Image, INFO: CameraInfo, SCAN: LaserScan}
MAX_BODY = 4 * 1024 * 1024
MAX_HEADER = 32768
PREFIX = struct.Struct('!II')


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('integer outside supported bounds')
    return value


def bounded_string(value, limit):
    if not isinstance(value, str) or not value or len(value) > limit or '\x00' in value:
        raise ValueError('invalid string field')
    return value


def numbers(values, size=None):
    if not isinstance(values, list) or len(values) > 64 or (size is not None and len(values) != size):
        raise ValueError('invalid calibration vector')
    result = [float(v) for v in values]
    if not all(math.isfinite(v) for v in result):
        raise ValueError('nonfinite calibration vector')
    return result


def decode(meta, body):
    topic = meta['topic']
    msg = TOPICS[topic]()
    seconds, nanos = divmod(integer(meta['stamp_ns'], 0, (2**31)*10**9-1), 10**9)
    msg.header.stamp.sec, msg.header.stamp.nanosec = seconds, nanos
    msg.header.frame_id = bounded_string(meta['frame'], 256)
    if topic != SCAN:
        msg.height = integer(meta['height'], 1, 8192)
        msg.width = integer(meta['width'], 1, 8192)
    if topic in (RGB, DEPTH):
        msg.encoding = bounded_string(meta['encoding'], 32)
        msg.is_bigendian = integer(meta['is_bigendian'], 0, 1)
        msg.step = integer(meta['step'], 1, MAX_BODY)
        if msg.height * msg.step != len(body):
            raise ValueError('image length differs from its declared stride')
        data = array.array('B')
        data.frombytes(body)
        msg.data = data
    elif topic == INFO:
        if body:
            raise ValueError('unexpected camera calibration payload')
        msg.distortion_model = str(meta['distortion_model'])
        msg.d = numbers(meta['d'])
        msg.k = numbers(meta['k'], 9)
        msg.r = numbers(meta['r'], 9)
        msg.p = numbers(meta['p'], 12)
        for key in ('binning_x', 'binning_y'):
            setattr(msg, key, integer(meta.get(key, 0), 0, 2**32-1))
        roi = meta.get('roi', {})
        for key in ('width', 'height', 'x_offset', 'y_offset'):
            setattr(msg.roi, key, integer(roi.get(key, 0), 0, 2**32-1))
        msg.roi.do_rectify = roi.get('do_rectify', False)
    else:
        if not body or len(body) % 4:
            raise ValueError('invalid scan range payload length')
        for key in ('angle_min', 'angle_max', 'angle_increment', 'time_increment', 'scan_time', 'range_min', 'range_max'):
            value = float(meta[key])
            if not math.isfinite(value):
                raise ValueError('nonfinite scan metadata')
            setattr(msg, key, value)
        data = array.array('f')
        data.frombytes(body)
        if sys.byteorder != 'little':
            data.byteswap()
        msg.ranges = data
    return topic, msg


def receive(sock, size):
    result = bytearray(size)
    view = memoryview(result)
    while view:
        count = sock.recv_into(view)
        if not count:
            raise EOFError('sensor exporter disconnected')
        view = view[count:]
    return result


def relay(sock, node):
    pubs = {topic: node.create_publisher(cls, topic, qos_profile_sensor_data) for topic, cls in TOPICS.items()}
    dashboard = course_telemetry.DashboardPublishers(node)
    obs_header = json.dumps({'topic': OBS}, separators=(',', ':')).encode()

    def observation(msg):
        body = msg.data.encode('utf-8')
        if 0 < len(body) <= 65536:
            sock.sendall(PREFIX.pack(len(obs_header), len(body)) + obs_header + body)

    node.create_subscription(String, OBS, observation, 1)
    sock.settimeout(2.0)
    while rclpy.ok():
        rclpy.spin_once(node, timeout_sec=0.)
        if not select.select([sock], [], [], .01)[0]:
            continue
        header_size, body_size = PREFIX.unpack(receive(sock, PREFIX.size))
        if not 0 < header_size <= MAX_HEADER or body_size > MAX_BODY:
            raise ValueError('sensor packet exceeds size limits')
        meta = json.loads(receive(sock, header_size))
        if not isinstance(meta, dict) or meta.get('topic') not in (*TOPICS, *course_telemetry.TOPICS):
            raise ValueError('unrecognized sensor topic')
        body = receive(sock, body_size)
        if meta['topic'] in course_telemetry.TOPICS:
            dashboard.receive(meta, body)
        else:
            topic, msg = decode(meta, body)
            pubs[topic].publish(msg)


def main():
    global OBS
    if sys.argv[2:] == ['--search']:
        OBS = '/mission/search_observations'
    elif len(sys.argv) != 2:
        raise SystemExit('Usage: course_bridge_host.py /path/to/private-dir/sensors.sock')
    if os.getenv('ROS_DOMAIN_ID') == '93':
        raise ValueError('Foxy observer must be separated from the Jazzy domain')
    for stop_signal in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(stop_signal, lambda signum, _: sys.exit(128 + signum))
    path = Path(sys.argv[1])
    folder = path.parent.stat()
    if path.name != 'sensors.sock' or folder.st_uid != os.getuid() or stat.S_IMODE(folder.st_mode) != 0o700:
        raise ValueError('expected a private, operator-owned relay directory')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.bind(str(path))
        try:
            server.listen(1)
            server.settimeout(20.)
            print('waiting for the Jazzy sensor exporter', flush=True)
            connection, _ = server.accept()
            with connection:
                uid = struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]
                if uid != os.getuid():
                    raise ValueError('unexpected relay peer')
                rclpy.init(args=[])
                node = rclpy.create_node('limo_course_sensor_bridge')
                try:
                    relay(connection, node)
                finally:
                    node.destroy_node()
                    if rclpy.ok():
                        rclpy.shutdown()
        finally:
            path.unlink()


if __name__ == '__main__':
    main()
