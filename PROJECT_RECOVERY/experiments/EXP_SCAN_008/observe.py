#!/usr/bin/env python3
"""One classroom-profile scanner run inside the EXP_SCAN_008 isolated container."""
import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import tempfile

from sensor_health import summarize

NAMESPACE = '/stationary_scan_008'
DRIVER = 'ydlidar_ros2_driver_node'
FQN = NAMESPACE + '/' + DRIVER
TOPIC = NAMESPACE + '/scan'
PORT = '/dev/ydlidar'
STOCK_HASH = 'ece32a7a2373db8c99592c46d9d40e9a04469230078b349ff5b5996df642d085'
EXECUTABLE_HASH = '12e5deeb169b997b7ce0f2dbd46f61c43d4171a0b91d3b47e6be3d16a34ce509'
DRIVER_SOURCE_HASH = '69c5fe06f56a698a4b756f58cef1a51c501863dd6b0344de6b4251d4c71bca69'
SDK_ARCHIVE_HASH = 'b1909abf4073132824b89bf4cfeeea70714599568aabc8c546d65de9316def42'
OBSERVER_007_HASH = '083a454c4fb316d8daa5db3046a46362cf611e6de43991a73342a944c431effc'


def verify(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError('unexpected SHA-256 for ' + str(path))
    return data


def snapshot(node, graph):
    nodes = sorted(ns.rstrip('/') + '/' + name for name, ns in node.get_node_names_and_namespaces())
    topics = dict(node.get_topic_names_and_types())
    pubs = node.get_publishers_info_by_topic(TOPIC)
    graph['nodes'] = sorted(set(graph['nodes']).union(nodes))
    graph['topics'].update(topics)
    if set(nodes) - {FQN, NAMESPACE + '/scan_observer'} or len(set(nodes)) != len(nodes):
        raise ValueError('unexpected nodes in private graph')
    allowed = {TOPIC: 'sensor_msgs/msg/LaserScan', NAMESPACE + '/point_cloud': 'sensor_msgs/msg/PointCloud',
               '/rosout': 'rcl_interfaces/msg/Log', '/parameter_events': 'rcl_interfaces/msg/ParameterEvent'}
    if any(types != [allowed.get(name)] for name, types in topics.items()):
        raise ValueError('unexpected topic on private graph')
    if not pubs:
        return False
    if len(pubs) != 1 or pubs[0].topic_type != allowed[TOPIC]:
        raise ValueError('unexpected scan publisher count or type')
    endpoint = pubs[0]
    if (endpoint.node_namespace, endpoint.node_name) == ('_NODE_NAMESPACE_UNKNOWN_', '_NODE_NAME_UNKNOWN_'):
        # Fast DDS can discover the endpoint before its participant metadata or during removal.
        graph['unresolved_scan_publisher_snapshots'] += 1
        return False
    source = endpoint.node_namespace.rstrip('/') + '/' + endpoint.node_name
    graph['scan_publishers'] = sorted(set(graph['scan_publishers']).union([source]))
    if source != FQN:
        raise ValueError('unexpected scanner publisher: ' + source)
    return True


def shared_observer():
    # The original experiment stays reproducible. Load its observer in this process only
    # and direct its graph checks to the independent namespace for this experiment.
    source = Path('/scan_observer_007.py')
    verify(source, OBSERVER_007_HASH)
    spec = importlib.util.spec_from_file_location('stationary_scan_observer', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.NAMESPACE = NAMESPACE
    module.FQN = FQN
    module.OBSERVER = NAMESPACE + '/scan_observer'
    module.TOPIC = TOPIC
    module.snapshot = snapshot
    return module


def driver_command(folder, result):
    import yaml
    from ament_index_python.packages import get_package_prefix, get_package_share_directory

    stock = Path(get_package_share_directory('limo_lab'), 'config', 'ydlidar.yaml')
    source = Path('/opt/limo_ws/src/ydlidar_ros2_driver/src/ydlidar_ros2_driver_node.cpp')
    sdk = Path('/usr/local/lib/libydlidar_sdk.a')
    executable = Path(get_package_prefix('ydlidar_ros2_driver'), 'lib', 'ydlidar_ros2_driver', DRIVER)
    mapping = yaml.safe_load(verify(stock, STOCK_HASH))
    declarations = verify(source, DRIVER_SOURCE_HASH).decode('utf-8-sig')
    verify(executable, EXECUTABLE_HASH)
    verify(sdk, SDK_ARCHIVE_HASH)
    params = mapping[DRIVER]['ros__parameters']
    if list(mapping) != [DRIVER] or any('node->declare_parameter("' + key + '"' not in declarations
                                       for key in params):
        raise ValueError('classroom scanner YAML does not match installed driver parameters')
    if (params['port'], params['baudrate'], params['sample_rate'], params['isSingleChannel']) != (
            PORT, 230400, 4, False):
        raise ValueError('unexpected classroom scanner profile')
    original_reconnect = params['auto_reconnect']
    params['auto_reconnect'] = False
    target = folder / 'classroom-scan.yaml'
    target.write_text(yaml.safe_dump({FQN: mapping[DRIVER]}))
    result['config'] = dict(stock_file=str(stock), stock_sha256=STOCK_HASH, source_key=DRIVER,
                            effective_key=FQN, effective_parameters=params,
                            stock_auto_reconnect=original_reconnect, executable=str(executable),
                            executable_sha256=EXECUTABLE_HASH, driver_source_sha256=DRIVER_SOURCE_HASH,
                            sdk_archive_sha256=SDK_ARCHIVE_HASH, observer_007_sha256=OBSERVER_007_HASH,
                            scoped_sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    return [str(executable), '--ros-args', '-r', '__node:=' + DRIVER, '-r',
            '__ns:=' + NAMESPACE, '--params-file', str(target)]


def validate_profile_scan(shared, msg, node, result, state):
    before = len(result['rows'])
    shared.on_scan(msg, node, result, state)
    if state['reason'] or before == len(result['rows']):
        return
    params = result['config']['effective_parameters']
    tolerance = abs(msg.angle_increment) + 1e-5
    if not (msg.header.frame_id == params['frame_id']
            and abs(msg.angle_min - math.radians(params['angle_min'])) <= tolerance
            and abs(msg.angle_max - math.radians(params['angle_max'])) <= tolerance
            and math.isclose(msg.range_min, params['range_min'], abs_tol=1e-5)
            and math.isclose(msg.range_max, params['range_max'], abs_tol=1e-5)):
        state['reason'] = 'observed_frame_or_limits_differ_from_config'


def run(mode, result):
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from rclpy.signals import SignalHandlerOptions
    from sensor_msgs.msg import LaserScan

    if os.environ.get('ROS_DOMAIN_ID') != '94' or os.uname().nodename != 'limo-scan-observer':
        raise ValueError('private runner identity required')
    if os.path.exists(PORT) != (mode == 'capture-approved'):
        raise ValueError('scanner device state differs from requested mode')
    shared = shared_observer()
    state = {'reason': '', 'deadline': 0}
    rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
    node = None
    try:
        node = rclpy.create_node('scan_observer', namespace=NAMESPACE, enable_rosout=False,
                                 start_parameter_services=False, use_global_arguments=False)
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda number, frame: state.update(reason=signal.Signals(number).name))
        node.create_subscription(LaserScan, TOPIC, lambda m: validate_profile_scan(shared, m, node, result, state),
                                 qos_profile_sensor_data)
        shared.snapshot(node, result['graph'])
        with tempfile.TemporaryDirectory() as name, tempfile.TemporaryFile() as logs:
            command = driver_command(Path(name), result)
            if state['reason']:
                raise RuntimeError(state['reason'])
            proc = subprocess.Popen(command, stdout=logs, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                result['reason'] = shared.monitor(node, proc, result, state)
            finally:
                result['driver_exit_before_shutdown'] = proc.poll()
                result['stop_method'] = shared.stop_driver(proc)
                result['driver_exit_after_shutdown'] = proc.poll()
                logs.seek(0)
                console = logs.read(65536).decode('utf-8', errors='replace')
                print(console, file=sys.stderr, flush=True)
                result['missing_device_diagnostic'] = any('cannot bind' in line and PORT in line
                                                          and '230400' in line for line in console.splitlines())
                result['sdk_1_2_20_reported'] = 'SDK Version: 1.2.20' in console
        if result['rows']:
            begin = result['begin_receipt_ns'] or result['rows'][0]['receipt_ns']
            result['health'] = summarize(result['rows'], ['scan'], 0.5, 0.5, begin, result['end_receipt_ns'])
            result['median_in_range_returns'] = statistics.median(r['in_range'] for r in result['rows'])
        if mode == 'fixture':
            result['fixture_passed'] = bool(result['reason'] == 'driver_exited' and not result['rows']
                                            and result['missing_device_diagnostic'] and result['sdk_1_2_20_reported']
                                            and result['stop_method'] == 'already_exited')
            result['passed'] = result['fixture_passed']
        else:
            result['physical_scan_passed'] = bool(result['reason'] == 'duration_reached' and result['health']
                                                  and result['health']['passed'] and result['scan_publisher_verified']
                                                  and result['sdk_1_2_20_reported']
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
    result = dict(experiment_id='EXP_SCAN_008', mode=mode, passed=False, fixture_passed=None,
                  physical_scan_passed=None, reason='startup_failure', rows=[], begin_receipt_ns=None,
                  end_receipt_ns=None, health=None, topic=TOPIC, qos='sensor_data',
                  graph=dict(nodes=[], topics={}, scan_publishers=[], unresolved_scan_publisher_snapshots=0),
                  clock='CLOCK_MONOTONIC',
                  acquisition_window='[first valid receipt, +5s)')
    try:
        run(mode, result)
    except Exception as error:
        result.update(passed=False, error=type(error).__name__ + ': ' + str(error))
    print(json.dumps(result, allow_nan=False), flush=True)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
