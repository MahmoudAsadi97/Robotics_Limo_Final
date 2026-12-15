"""Bridge local sensor samples and the resulting box observations across ROS distributions."""
import array
from collections import deque
import json
import os
import select
import signal
import socket
import struct
import sys
import time

MAX_BODY = 4 * 1024 * 1024
MAX_HEADER = 32768
OBSERVATIONS = '/mission/box_observations'
MAX_OBSERVATION = 64 * 1024


def packet(topic, msg):
    from sensor_msgs.msg import CameraInfo, Image, LaserScan

    stamp = msg.header.stamp
    meta = dict(topic=topic, stamp_ns=stamp.sec * 10**9 + stamp.nanosec, frame=msg.header.frame_id)
    body = b''
    if isinstance(msg, Image):
        if msg.height * msg.step != len(msg.data) or len(msg.data) > MAX_BODY:
            raise ValueError('invalid image stride or payload length')
        meta.update(width=msg.width, height=msg.height, step=msg.step,
                    is_bigendian=msg.is_bigendian, encoding=msg.encoding)
        body = memoryview(msg.data).cast('B')
    elif isinstance(msg, CameraInfo):
        roi = msg.roi
        meta.update(width=msg.width, height=msg.height, distortion_model=msg.distortion_model,
                    k=list(msg.k), d=list(msg.d), r=list(msg.r), p=list(msg.p),
                    binning_x=msg.binning_x, binning_y=msg.binning_y,
                    roi=dict(x_offset=roi.x_offset, y_offset=roi.y_offset, width=roi.width,
                             height=roi.height, do_rectify=roi.do_rectify))
    elif isinstance(msg, LaserScan):
        if len(msg.ranges) > MAX_BODY // 4:
            raise ValueError('scan exceeds transport limit')
        for field in ('angle_min', 'angle_max', 'angle_increment', 'time_increment', 'scan_time',
                      'range_min', 'range_max'):
            meta[field] = getattr(msg, field)
        ranges = array.array('f', msg.ranges)
        if sys.byteorder != 'little':
            ranges.byteswap()
        body = memoryview(ranges).cast('B')
    else:
        raise ValueError('unsupported sensor message')
    header = json.dumps(meta, separators=(',', ':'), allow_nan=False).encode()
    if len(header) > MAX_HEADER:
        raise ValueError('sensor header exceeds transport limit')
    return struct.pack('!II', len(header), len(body)) + header, body


class CameraSampler:
    """Forward complete RGB, registered depth and calibration sets, newest first."""

    def __init__(self, send, wall_ns=time.time_ns, monotonic_ns=time.monotonic_ns,
                 *, minimum_interval_ns=125_000_000, by_capture=False):
        self.send = send
        self.minimum_interval_ns = minimum_interval_ns
        self.by_capture = by_capture
        self.wall_ns = wall_ns
        self.monotonic_ns = monotonic_ns
        self.rgb = '/camera/color/image_raw'
        self.depth = '/camera/depth/image_raw'
        self.info = '/camera/color/camera_info'
        self.history = {t: deque(maxlen=6) for t in (self.rgb, self.depth, self.info)}
        self.last_rgb = self.last_depth = -1
        self.next_send_ns = 0

    def receive(self, topic, message):
        stamp = message.header.stamp
        stamp_ns = stamp.sec * 10**9 + stamp.nanosec
        now = self.wall_ns()
        oldest = now - 250_000_000
        if not oldest <= stamp_ns <= now:
            return
        if self.last_rgb > now or self.last_depth > now:
            # UTC stepped back. Drop samples from the previous clock interval.
            for history in self.history.values():
                history.clear()
            self.last_rgb = self.last_depth = -1
        self.history[topic].append((stamp_ns, message))
        tick = self.monotonic_ns()
        if tick < self.next_send_ns:
            return
        depths = [v for v in self.history[self.depth] if oldest <= v[0] <= now and v[0] > self.last_depth]
        infos = [v for v in self.history[self.info] if oldest <= v[0] <= now]
        if not depths or not infos:
            return
        colors = sorted(self.history[self.rgb], key=lambda v: v[0], reverse=True)
        for color_stamp, color in colors:
            if color_stamp <= self.last_rgb or not oldest <= color_stamp <= now:
                continue
            # For the 30 Hz live stream, select on acquisition times. Starting
            # a new period on a late DDS callback can skip a whole camera cycle.
            if (self.by_capture and self.last_rgb >= 0
                    and color_stamp-self.last_rgb < self.minimum_interval_ns):
                continue
            depth_stamp, depth = min(depths, key=lambda v: abs(v[0]-color_stamp))
            info_stamp, info = min(infos, key=lambda v: abs(v[0]-color_stamp))
            if max(abs(color_stamp-depth_stamp), abs(color_stamp-info_stamp)) > 50_000_000:
                continue
            if self.by_capture and abs(color_stamp-depth_stamp) > 20_000_000:
                # The next depth image is closer to this color exposure.
                continue
            self.last_rgb, self.last_depth = color_stamp, depth_stamp
            if not self.by_capture:
                self.next_send_ns = tick + self.minimum_interval_ns
            for name, msg in ((self.info, info), (self.depth, depth), (self.rgb, color)):
                self.send(name, msg)
            return


def receive_observations(buffer):
    """Extract complete observation frames, retaining partial socket reads."""
    while len(buffer) >= 8:
        hlen, size = struct.unpack_from('!II', buffer)
        if not 0 < hlen <= MAX_HEADER or not 0 < size <= MAX_OBSERVATION:
            raise ValueError('invalid observation frame length')
        end = 8 + hlen + size
        if len(buffer) < end:
            break
        if json.loads(buffer[8:8+hlen]) != {'topic': OBSERVATIONS}:
            raise ValueError('unknown return channel')
        observation = buffer[8+hlen:end].decode('utf-8')
        del buffer[:end]
        yield observation


def main():
    import rclpy
    from rclpy.executors import ExternalShutdownException
    from rclpy.qos import QoSProfile, ReliabilityPolicy
    from sensor_msgs.msg import CameraInfo, Image, LaserScan
    global OBSERVATIONS
    if os.getenv('LIMO_EXPORT_MODE') in ('search','live'):
        OBSERVATIONS = '/mission/search_observations'
    from std_msgs.msg import String

    import course_telemetry

    topics = {
        '/camera/color/image_raw': Image,
        '/camera/depth/image_raw': Image,
        '/camera/color/camera_info': CameraInfo,
        '/scan': LaserScan,
    }

    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(1.)
    # The host receiver may still be starting once Docker has initialized.
    end = time.monotonic() + 10.
    with sock:
        while True:
            try:
                sock.connect('/io/sensors.sock')
                break
            except (FileNotFoundError, ConnectionRefusedError):
                if time.monotonic() >= end:
                    raise
                time.sleep(.1)
        mount_unit = os.getenv('LIMO_FRAME_CHECK')
        mode = os.getenv('LIMO_EXPORT_MODE', 'bridge')
        controlled_stop = bool(mount_unit) or mode == 'hallway'
        stopping = False
        if controlled_stop:
            # End the executor loop before shutting down the ROS context.
            # Otherwise SIGTERM can invalidate an in-progress wait set.
            from rclpy.signals import SignalHandlerOptions
            from rclpy.executors import SingleThreadedExecutor
            def request_stop(*unused):
                nonlocal stopping
                stopping = True
            signal.signal(signal.SIGTERM,request_stop)
            signal.signal(signal.SIGINT,request_stop)
            rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
        else:
            rclpy.init()
        node = rclpy.create_node('limo_course_sensor_export')
        incoming = bytearray()
        mounts = None
        if mode in ('bridge', 'search'):
            pub = node.create_publisher(String, OBSERVATIONS, 1)
        elif mode in ('hallway','live'):
            # Check ownership before opening hardware. The separate local stop
            # source and measured static transforms may already be present.
            reserved = (*topics, '/cmd_vel', '/odom')
            if mode == 'live':
                if os.environ.get('ROS_DOMAIN_ID')!='93':
                    raise RuntimeError('Live sensors require the course domain')
                reserved += ('/map','/map_live',OBSERVATIONS,'/cmd_vel_mux','/cmd_vel_safe',
                             '/cmd_vel_nav','/nav/nav2_cmd_vel','/mission/forward_limit_mm_s',
                             '/nav/teleop_cmd_vel','/nav/recovery_cmd_vel','/nav/vla_cmd_vel')
            until = time.monotonic() + 2.
            while not stopping and time.monotonic() < until:
                rclpy.spin_once(node, timeout_sec=.1)
                busy = [t for t in reserved if node.count_publishers(t)]
                if mount_unit:
                    busy.extend(t for t in ('/tf','/tf_static') if node.count_publishers(t))
                if busy or (mode=='live' and node.count_subscribers('/cmd_vel_safe')):
                    raise RuntimeError('Existing graph in use. No startup. '+str(busy))
            if mode=='live' and os.getenv('LIMO_LIVE_OBSERVATIONS')=='enabled':
                if node.count_subscribers(OBSERVATIONS):
                    raise RuntimeError('Another mission is listening on the course domain')
                pub = node.create_publisher(String, OBSERVATIONS, 1)

        def read_observations():
            if select.select([sock], [], [], 0.)[0]:
                chunk = sock.recv(65536)
                if not chunk:
                    raise ConnectionError('sensor observer disconnected')
                incoming.extend(chunk)
                for observation in receive_observations(incoming):
                    pub.publish(String(data=observation))

        def telemetry(meta, body):
            header = json.dumps(meta, separators=(',', ':'), allow_nan=False).encode()
            if len(header) > MAX_HEADER or len(body) > MAX_BODY:
                raise ValueError('dashboard packet exceeds transport limit')
            sock.sendall(struct.pack('!II', len(header), len(body)) + header)
            if body:
                sock.sendall(body)

        sent = dict.fromkeys(topics, 0)
        def report_counts():
            print(json.dumps(dict(event='exported_sensor_samples', totals=sent)), flush=True)

        def send(topic, message):
            if mounts:
                mounts.sample(topic,message)
            sent[topic] += 1
            header, data = packet(topic, message)
            sock.sendall(header)
            if data:
                sock.sendall(data)

        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        try:
            camera_qos = QoSProfile(depth=2, reliability=ReliabilityPolicy.RELIABLE)
            # One pair for every three 30 Hz captures at normal cadence.
            interval = 80_000_000 if mode=='live' else 125_000_000
            if mode=='hallway' and os.getenv('LIMO_STAND_FEED')=='1':
                # The stand has no GPU detector. Prefer every second 30 Hz
                # acquisition to keep registered depth and low clouds fresh.
                interval = 55_000_000
            sampler = CameraSampler(send, minimum_interval_ns=interval, by_capture=mode=='live')
            for topic, cls in topics.items():
                callback = send if topic == '/scan' else sampler.receive
                node.create_subscription(cls, topic, lambda m, t=topic, f=callback: f(t, m),
                                         qos if topic == '/scan' else camera_qos)
            grid_topic = '/map_live' if mode in ('search', 'observe','live') else '/map'
            course_telemetry.subscribe(node, telemetry, map_source=grid_topic)
            if mount_unit and mode in ('hallway','live'):
                from sensor_tf import MountCheck
                mounts = MountCheck(node,mount_unit)
                if mode == 'hallway':
                    node.create_timer(.2,lambda: telemetry(dict(topic='tf_status',**mounts.status()),b''))
            if mode in ('bridge', 'search') or (mode=='live' and os.getenv('LIMO_LIVE_OBSERVATIONS')=='enabled'):
                node.create_timer(.02, read_observations)
            if mode == 'live':
                from std_msgs.msg import Bool
                from tf2_ros import Buffer, TransformListener
                from rclpy.time import Time
                if mounts:
                    tf = mounts.tf
                else:
                    tf = Buffer()
                    listener = TransformListener(tf,node)
                stop = {'stamp_ns':0,'asserted':None,'latched':False}
                def stop_status(msg,info):
                    if msg.data:
                        stop['latched'] = True
                    stamp = info['source_timestamp']
                    if stop['stamp_ns'] < stamp <= time.time_ns():
                        if stop['stamp_ns'] and stamp-stop['stamp_ns']>=250_000_000:
                            stop['latched'] = True
                        stop.update(stamp_ns=stamp,asserted=msg.data)
                node.create_subscription(Bool,'/safety/estop',stop_status,1)
                def sources(name):
                    return [p.node_name for p in node.get_publishers_info_by_topic(name)]
                def report_live():
                    missing = [f for f in ('laser_link','camera_color_optical_frame','base_footprint')
                               if not tf.can_transform('base_link',f,Time())]
                    telemetry(dict(topic='live_status',stop=stop,stamp_ns=time.time_ns(),
                                   mounts=mounts.status() if mounts else None,
                                   stop_sources=sources('/safety/estop'),missing_tf=missing,
                                   sensors={t:sources(t) for t in topics},
                                   drive_sources={t:sources(t) for t in reserved[4:] if t!=OBSERVATIONS},
                                   drive_receivers=node.count_subscribers('/cmd_vel_safe')),b'')
                node.create_timer(.08,report_live)
            node.create_timer(10., report_counts)
            if mode in ('hallway','live'):
                header = b'{"topic":"idle"}'
                sock.sendall(struct.pack('!II', len(header), 0) + header)
            if controlled_stop:
                executor = SingleThreadedExecutor()
                executor.add_node(node)
                try:
                    while not stopping and rclpy.ok():
                        executor.spin_once(timeout_sec=.1)
                finally:
                    executor.shutdown()
            else:
                rclpy.spin(node)
        except (KeyboardInterrupt, ExternalShutdownException):
            pass
        finally:
            node.destroy_node()
            if rclpy.ok():
                rclpy.shutdown()


if __name__ == '__main__':
    main()
