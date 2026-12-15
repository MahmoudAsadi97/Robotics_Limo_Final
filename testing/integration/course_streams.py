"""Read-only, bounded ROS 2 sensor-stream inspection. Keeps only metadata in memory."""
import argparse
from collections import deque
import json
import math
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, Image, LaserScan
from std_msgs.msg import String

from final_vision import RGB, DEPTH, INFO, OBS, stamp

TOPICS = {'/scan': LaserScan, RGB: Image, DEPTH: Image, INFO: CameraInfo, OBS: String}
MAX_AGE_NS = 250_000_000
MAX_SKEW_NS = 50_000_000


def metadata(topic, msg):
    if topic == OBS:
        value = json.loads(msg.data)
        if not isinstance(value, dict):
            raise ValueError('invalid observation')
        if value.get('error'):
            raise ValueError(str(value['error']))
        stamp_ns, rgb_ns, frame = value['stamp_ns'], value['rgb_stamp_ns'], value['frame']
        if (type(stamp_ns) != int or type(rgb_ns) != int or not isinstance(frame, str)
                or not frame or not 0 <= rgb_ns - stamp_ns <= MAX_SKEW_NS):
            raise ValueError('invalid observation timing or optical frame')
        points = value['points']
        if not isinstance(points, list) or not all(isinstance(p, list) and len(p) == 3 and
                all(type(x) in (float, int) and math.isfinite(x) for x in p) and p[2] > 0 for p in points):
            raise ValueError('invalid optical points')
        return stamp_ns, frame, rgb_ns
    frame = msg.header.frame_id
    if topic == '/scan':
        if frame != 'laser_link' or not any(math.isfinite(x) and msg.range_min <= x <= msg.range_max for x in msg.ranges):
            raise ValueError('scan needs laser_link and a valid range')
    else:
        if not frame or (msg.width, msg.height) != (640, 480):
            raise ValueError(f'expected named 640x480 camera image or info, received {frame!r} {msg.width}x{msg.height}')
        if topic == INFO:
            if not all(math.isfinite(x) for x in msg.k) or min(msg.k[0], msg.k[4]) <= 0:
                raise ValueError('invalid camera calibration')
        else:
            formats = {'rgb8': 3, 'bgr8': 3} if topic == RGB else {'16UC1': 2, '32FC1': 4}
            if (msg.encoding not in formats or msg.step < msg.width * formats[msg.encoding]
                    or len(msg.data) != msg.step * msg.height):
                raise ValueError(f'invalid image layout: encoding={msg.encoding!r}, step={msg.step}, bytes={len(msg.data)}')
    return stamp(msg), frame, None


def emit(report):
    print(json.dumps(report, allow_nan=False), flush=True)


def inspect(node, timeout, idle, watch=False, deadline=None):
    started = time.monotonic()
    until = started + timeout if deadline is None else min(deadline, started + timeout)
    pubs = {topic: 0 for topic in TOPICS}
    if idle:
        while rclpy.ok() and time.monotonic() < until:
            rclpy.spin_once(node, timeout_sec=.1)
            for topic in pubs:
                pubs[topic] = max(pubs[topic], node.count_publishers(topic))
        ready = rclpy.ok() and not any(pubs.values())
        return ready, {'event': 'sensor_publishers_idle', 'idle': ready, 'maximum_publishers_seen': pubs}

    # Keep only stamp/frame tuples. Two seconds of a 30 Hz stream also cover short DDS bursts.
    recent = {topic: deque(maxlen=64) for topic in TOPICS}
    counts = dict.fromkeys(TOPICS, 0)
    errors = {}

    def receive(topic, msg):
        counts[topic] += 1
        try:
            recent[topic].append(metadata(topic, msg))
            errors.pop(topic, None)
        except (ValueError, KeyError, TypeError) as exc:
            recent[topic].clear()
            errors[topic] = str(exc)

    for topic, cls in TOPICS.items():
        node.create_subscription(cls, topic, lambda m, t=topic: receive(t, m), qos_profile_sensor_data)

    def fresh(topic):
        return bool(recent[topic]) and 0 <= now - recent[topic][-1][0] <= MAX_AGE_NS

    window_start = started
    previous_counts = counts.copy()
    previous_aligned = aligned_count = 0
    last_aligned_source = last_good_source = -1
    consecutive_pairs = 0
    last_good_time = None
    state = 'starting'
    ready_now = False
    matches = {}

    def report(event):
        nonlocal window_start, previous_aligned
        elapsed = max(time.monotonic() - window_start, 1e-9)
        streams = {}
        for topic in TOPICS:
            n = counts[topic] - previous_counts[topic]
            sample = recent[topic][-1] if recent[topic] else None
            streams[topic] = {'messages': n, 'total_messages': counts[topic], 'receipt_hz': round(n / elapsed, 2),
                             'age_ms': round((now-sample[0])/1e6, 1) if sample else None,
                             'fresh': fresh(topic), 'publishers': node.count_publishers(topic)}
            if sample:
                streams[topic]['frame'] = sample[1]
            if topic in errors:
                streams[topic]['error'] = errors[topic]
        result = {'event': event, 'state': state, 'streams_ready': ready_now, 'window_s': round(elapsed, 2),
                  'aligned_rgbd_observation': bool(matches) and all(matches.values()),
                  'matching_inputs_for_observation': matches.copy(), 'distinct_aligned_observations': aligned_count,
                  'aligned_observations_in_window': aligned_count - previous_aligned,
                  'seconds_since_jointly_fresh': round(time.monotonic()-last_good_time, 2) if last_good_time is not None else None,
                  'streams': streams, 'scope': 'stationary sensor streams and detector delivery only'}
        previous_counts.update(counts)
        previous_aligned = aligned_count
        window_start += elapsed
        return result

    now = node.get_clock().now().nanoseconds
    while rclpy.ok() and time.monotonic() < until:
        rclpy.spin_once(node, timeout_sec=.05)
        now = node.get_clock().now().nanoseconds
        tick = time.monotonic()
        matches.clear()
        if all(fresh(t) for t in (RGB, DEPTH, INFO, OBS)):
            source_ns, frame, rgb_ns = recent[OBS][-1]
            matches[RGB] = any(ts == rgb_ns and f == frame for ts, f, _ in recent[RGB])
            matches[DEPTH] = any(f == frame and abs(ts-rgb_ns) <= MAX_SKEW_NS and min(ts,rgb_ns) == source_ns
                                 for ts, f, _ in recent[DEPTH])
            matches[INFO] = any(f == frame and abs(ts-rgb_ns) <= MAX_SKEW_NS for ts, f, _ in recent[INFO])
            if all(matches.values()) and rgb_ns > last_aligned_source:
                aligned_count += 1
                last_aligned_source = rgb_ns
        paired = bool(matches) and all(matches.values())
        ready_now = paired and fresh('/scan') and len({m[0] for m in recent['/scan']}) >= 2
        event = None
        if ready_now:
            if rgb_ns > last_good_source:
                last_good_source = rgb_ns
                consecutive_pairs += 1
            if consecutive_pairs >= 2:
                last_good_time = tick
                if state != 'ready':
                    event = 'sensor_streams_recovered' if state == 'degraded' else 'sensor_streams_ready'
                    state = 'ready'
        ready_now = ready_now and consecutive_pairs >= 2
        if state == 'ready' and tick - last_good_time >= 2:
            state = 'degraded'
            consecutive_pairs = 0
            event = 'sensor_streams_lost'
        if not watch and state == 'ready':
            break
        if watch and (event or tick - window_start >= 10):
            emit(report(event or 'sensor_streams_interval'))

    ok = state == 'ready' and rclpy.ok()
    result = report('sensor_session_end' if watch else 'sensor_streams')
    result['passed'] = ok
    return ok, result


def main():
    global OBS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--search', action='store_true')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--require-idle', action='store_true', help='check only for conflicting publishers')
    mode.add_argument('--watch', action='store_true', help='retain subscriptions throughout the interval, report ten-second windows and changes in stream health')
    parser.add_argument('--timeout', type=float, default=30, help='maximum observation duration in seconds')
    parser.add_argument('--deadline', type=float, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.search:
        from search_course import SEARCH_TOPIC
        TOPICS[SEARCH_TOPIC] = TOPICS.pop(OBS)
        OBS = SEARCH_TOPIC
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error('timeout must be positive finite seconds')
    if args.deadline is not None and not math.isfinite(args.deadline):
        parser.error('deadline must be finite')
    rclpy.init(args=[])
    node = rclpy.create_node('limo_course_stream_inspector')
    try:
        ready, summary = inspect(node, args.timeout, args.require_idle, args.watch, args.deadline)
        emit(summary)
        return 0 if ready else 2
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    raise SystemExit(main())
