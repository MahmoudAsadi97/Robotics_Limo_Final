#!/usr/bin/env python3
"""One direct YDLIDAR launch and one passive subscription inside the isolated runner."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import tempfile
import time

from sensor_health import NS, sample, summarize

NAMESPACE = '/stationary_scan_007'
DRIVER = 'ydlidar_ros2_driver_node'
FQN = NAMESPACE + '/' + DRIVER
OBSERVER = NAMESPACE + '/scan_observer'
TOPIC = NAMESPACE + '/scan'
SCAN_TYPE = 'sensor_msgs/msg/LaserScan'
PORT = '/dev/ydlidar'
STOCK_HASH = '3923e45c37b61e3749a36a03139ca0aa14fba262b74bb9d33c50ad61db7262c5'
WINDOW_NS = 5 * NS
GAP_NS = NS // 2
STARTUP_NS = 15 * NS


def driver_command(folder, result):
    import yaml
    from ament_index_python.packages import get_package_prefix, get_package_share_directory

    stock = Path(get_package_share_directory('limo_bringup'), 'param', 'ydlidar.yaml')
    data = stock.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != STOCK_HASH:
        raise ValueError('installed scanner configuration hash changed')
    mapping = yaml.safe_load(data)
    if list(mapping) != [DRIVER]:
        raise ValueError('unexpected stock scanner node key')
    params = mapping[DRIVER]['ros__parameters']
    if params['port'] != PORT or params['baudrate'] != 115200:
        raise ValueError('unexpected scanner port or baud')
    reconnect = params.get('auto_reconnect')
    params['auto_reconnect'] = False
    target = folder / 'scan.yaml'
    target.write_text(yaml.safe_dump({FQN: mapping[DRIVER]}))
    executable = Path(get_package_prefix('ydlidar_ros2_driver'), 'lib', 'ydlidar_ros2_driver', DRIVER)
    result['config'] = dict(stock_file=str(stock), stock_sha256=digest, source_key=DRIVER,
                            effective_key=FQN, effective_parameters=params,
                            stock_auto_reconnect=reconnect, executable=str(executable),
                            scoped_sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    return [str(executable), '--ros-args', '-r', '__node:=' + DRIVER, '-r',
            '__ns:=' + NAMESPACE, '--params-file', str(target)]


def snapshot(node, graph):
    nodes = sorted(ns.rstrip('/') + '/' + name for name, ns in node.get_node_names_and_namespaces())
    topics = dict(node.get_topic_names_and_types())
    pubs = node.get_publishers_info_by_topic(TOPIC)
    sources = sorted(p.node_namespace.rstrip('/') + '/' + p.node_name for p in pubs)
    graph['nodes'] = sorted(set(graph['nodes']).union(nodes))
    graph['topics'].update(topics)
    graph['scan_publishers'] = sorted(set(graph['scan_publishers']).union(sources))
    if set(nodes) - {FQN, OBSERVER} or len(set(nodes)) != len(nodes):
        raise ValueError('unexpected nodes in private graph')
    for name, types in topics.items():
        if ('cmd_vel' in name.lower() or any('twist' in t.lower() for t in types)
                or name not in {TOPIC, '/rosout', '/parameter_events', NAMESPACE + '/point_cloud'}):
            raise ValueError('unexpected topic on private graph: ' + name)
    if pubs and (sources != [FQN] or pubs[0].topic_type != SCAN_TYPE):
        raise ValueError('unexpected scanner publisher')
    return sources == [FQN]


def on_scan(msg, node, result, state):
    now = time.monotonic_ns()
    deadline = state['deadline']
    if state['reason'] or now >= deadline:
        return
    row = sample('scan', msg, now, node.get_clock().now().nanoseconds, 0, math.pi)
    for name in ('angle_min', 'angle_max', 'angle_increment', 'range_min', 'range_max'):
        value = float(getattr(msg, name))
        row[name] = value if math.isfinite(value) else None
    rows = result['rows']
    previous = rows[-1] if rows else None
    rows.append(row)
    age_ns = row['ros_now_ns'] - row['stamp_ns']
    if result['mode'] == 'fixture':
        state['reason'] = 'unexpected_fixture_scan'
    elif not row['payload_ok'] or row['beams'] < 2 or not (row['angle_max'] > row['angle_min'] and row['angle_increment'] > 0):
        state['reason'] = 'invalid_scan_geometry_or_returns'
    elif not row['frame_id'].strip() or (previous and previous['frame_id'] != row['frame_id']):
        state['reason'] = 'invalid_or_changed_frame'
    elif row['stamp_ns'] <= 0 or not 0 <= age_ns <= GAP_NS:
        state['reason'] = 'invalid_or_stale_stamp'
    elif previous and row['stamp_ns'] <= previous['stamp_ns']:
        state['reason'] = 'nonincreasing_stamp'
    elif previous and now - previous['receipt_ns'] > GAP_NS:
        state['reason'] = 'receipt_gap'
    elif previous and any(abs(row[k] - rows[0][k]) > max(abs(row['angle_increment']),
                                                           abs(rows[0]['angle_increment'])) + 1e-5
                          for k in ('angle_min', 'angle_max')):
        state['reason'] = 'changed_angular_bounds'
    elif len(rows) >= 3000:
        state['reason'] = 'sample_limit'
    elif not previous:
        result['begin_receipt_ns'] = now
        state['deadline'] = now + WINDOW_NS


def stop_driver(proc):
    for action, grace in ((signal.SIGINT, 1.8), (signal.SIGTERM, 0.8), (signal.SIGKILL, 0.7)):
        if proc.poll() is not None:
            return 'already_exited'
        proc.send_signal(action)
        try:
            proc.wait(timeout=grace)
            return action.name
        except subprocess.TimeoutExpired:
            continue
    raise RuntimeError('scanner process did not exit')


def monitor(node, proc, result, state):
    import rclpy

    launched = time.monotonic_ns()
    result['launch_monotonic_ns'] = launched
    state['deadline'] = launched + STARTUP_NS
    next_graph = launched
    publisher_matched = False
    while not state['reason']:
        now = time.monotonic_ns()
        rows = result['rows']
        if now >= state['deadline']:
            state['reason'] = 'duration_reached' if result['begin_receipt_ns'] else 'first_scan_timeout'
            break
        if rows and now - rows[-1]['receipt_ns'] > GAP_NS:
            state['reason'] = 'receipt_gap'
            break
        if proc.poll() is not None:
            state['reason'] = 'driver_exited'
            break
        if now >= next_graph:
            publisher_matched = snapshot(node, result['graph'])
            next_graph = now + NS // 10
        delay = min(0.04, max(0, state['deadline'] - time.monotonic_ns()) / NS)
        rclpy.spin_once(node, timeout_sec=delay)
    result['end_receipt_ns'] = (state['deadline'] if state['reason'] == 'duration_reached'
                                else time.monotonic_ns())
    result['scan_publisher_verified'] = publisher_matched
    return state['reason']


def run(mode, result):
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from rclpy.signals import SignalHandlerOptions
    from sensor_msgs.msg import LaserScan

    if os.environ.get('ROS_DOMAIN_ID') != '94' or os.uname().nodename != 'limo-scan-observer':
        raise ValueError('private runner identity required')
    if os.path.exists(PORT) != (mode == 'capture-approved'):
        raise ValueError('scanner device state differs from requested mode')
    state = {'reason': '', 'deadline': 0}
    rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
    node = None
    try:
        node = rclpy.create_node('scan_observer', namespace=NAMESPACE, enable_rosout=False,
                                 start_parameter_services=False, use_global_arguments=False)
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda number, frame: state.update(reason=signal.Signals(number).name))
        node.create_subscription(LaserScan, TOPIC, lambda msg: on_scan(msg, node, result, state),
                                 qos_profile_sensor_data)
        snapshot(node, result['graph'])
        with tempfile.TemporaryDirectory() as name, tempfile.TemporaryFile() as logs:
            command = driver_command(Path(name), result)
            if state['reason']:
                raise RuntimeError(state['reason'])
            proc = subprocess.Popen(command, stdout=logs, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                result['reason'] = monitor(node, proc, result, state)
            finally:
                result['driver_exit_before_shutdown'] = proc.poll()
                result['stop_method'] = stop_driver(proc)
                result['driver_exit_after_shutdown'] = proc.poll()
                logs.seek(0)
                console = logs.read(65536).decode('utf-8', errors='replace')
                print(console, file=sys.stderr, flush=True)
                result['missing_device_diagnostic'] = ('cannot bind to the specified serial port[/dev/ydlidar]'
                                                       in console and 'baudrate[115200]' in console)
        begin = result['begin_receipt_ns'] or result['launch_monotonic_ns']
        result['health'] = summarize(result['rows'], ['scan'], 0.5, 0.5, begin, result['end_receipt_ns'])
        if result['rows']:
            result['median_in_range_returns'] = statistics.median(r['in_range'] for r in result['rows'])
        if mode == 'fixture':
            result['fixture_passed'] = bool(result['reason'] == 'driver_exited' and not result['rows']
                                            and result['missing_device_diagnostic']
                                            and result['stop_method'] == 'already_exited')
            result['passed'] = result['fixture_passed']
        else:
            result['physical_scan_passed'] = bool(result['reason'] == 'duration_reached'
                                                  and result['health']['passed'] and result['scan_publisher_verified']
                                                  and result['driver_exit_before_shutdown'] is None
                                                  and result['stop_method'] == 'SIGINT'
                                                  and result['driver_exit_after_shutdown'] == 0)
            result['passed'] = result['physical_scan_passed']
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('fixture', 'capture-approved'))
    mode = parser.parse_args().mode
    result = dict(experiment_id='EXP_SCAN_007', mode=mode, passed=False, fixture_passed=None,
                  physical_scan_passed=None, reason='startup_failure', rows=[], begin_receipt_ns=None,
                  end_receipt_ns=None, topic=TOPIC, qos='sensor_data', graph=dict(nodes=[], topics={},
                  scan_publishers=[]), clock='CLOCK_MONOTONIC', acquisition_window='[first valid receipt, +5s)')
    try:
        run(mode, result)
    except Exception as error:
        result.update(passed=False, error=type(error).__name__ + ': ' + str(error))
    print(json.dumps(result, allow_nan=False), flush=True)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
