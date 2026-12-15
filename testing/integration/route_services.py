"""Real stationary sensor data -> online SLAM -> global Nav2 path. No controller."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

import yaml


SLAM = Path('/course/install/limo_mapping/share/limo_mapping/config/mapping.yaml')
NAV = Path('/course/nav2.yaml')
TOOLS = '/course/install/limo_nav2/lib/limo_nav2'
ROS = '/opt/ros/jazzy/lib'


def _private_guest():
    if (os.getuid() == 0 or not Path('/.dockerenv').exists() or
            os.listdir('/sys/class/net') != ['lo'] or any(Path('/dev').glob('tty[A-Z]*'))):
        raise RuntimeError('Require isolated unprivileged planner guest without serial devices')


def _planner_config():
    slam = yaml.safe_load(SLAM.read_text())['slam_toolbox']['ros__parameters']
    nav = yaml.safe_load(NAV.read_text())
    cost = nav['global_costmap']['global_costmap']['ros__parameters']
    planner = nav['planner_server']['ros__parameters']
    if (slam['mode'] != 'mapping' or slam.get('map_file_name') or
            slam['base_frame'] != 'base_footprint' or slam['scan_topic'] != '/scan' or
            cost['static_layer']['map_topic'] != '/map_live' or
            cost['track_unknown_space'] is not True or
            planner['GridBased']['allow_unknown'] is not False):
        raise RuntimeError('Expected online course mapping and known-space planning')
    planner['GridBased']['tolerance'] = 0.0
    # Keep direct sensor hits. Only Nav2's published footprint can clear
    # either layer here. The comparison starts with both switches off.
    clear = os.environ.get('LIMO_COMPARE_FOOTPRINT') != '1'
    cost['static_layer']['footprint_clearing_enabled'] = clear
    layer = cost['obstacle_layer']
    layer['observation_sources'] = 'scan depth'
    layer['footprint_clearing_enabled'] = clear
    for source in ('scan', 'depth'):
        layer[source].update(clearing=False, marking=True, inf_is_valid=False)
    for source in ('scan_clearing', 'depth_floor'):
        layer.pop(source)
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as out:
        yaml.safe_dump({key: nav[key] for key in ('global_costmap', 'planner_server')}, out)
    return out.name


def start(*, front_map=False, body_map=False, filtered=False):
    """Return five long-lived child processes. Caller supplies sensors and TF and owns shutdown."""
    _private_guest()
    helper = [sys.executable, '-Bu', str(Path(__file__).resolve())]
    nav_args = ['--ros-args', '--params-file', str(NAV)]
    commands = [
        [ROS + '/slam_toolbox/async_slam_toolbox_node', '--ros-args', '--params-file',
         str(SLAM), '-p', 'odom_frame:=odom', '-p', 'use_sim_time:=false',
         *(['-p','scan_topic:=/mapping/body_scan'] if body_map or filtered else []),
         *(['-p','scan_topic:=/mapping/front_scan'] if front_map else [])],
        [*helper, 'footprint_map' if filtered else 'map', *nav_args],
        [*helper, 'depth', *nav_args, '-p', 'rate:=10.0',
         '-r', '/camera/depth/camera_info:=/camera/color/camera_info'],
        [ROS + '/nav2_planner/planner_server', '--ros-args', '--params-file', _planner_config()],
        [*helper, 'activate', '--ros-args', '-p', 'node_names:=[slam_toolbox, planner_server]',
         '-p', 'call_timeout:=10.0'],
    ]
    children = []
    try:
        for cmd in commands:
            children.append(subprocess.Popen(cmd))
        return children
    except BaseException:
        for child in reversed(children):
            child.send_signal(signal.SIGINT)
        for child in children:
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        raise


def _serve():
    _private_guest()
    import rclpy
    from rclpy.executors import ExternalShutdownException
    from rclpy.signals import SignalHandlerOptions
    role = sys.argv[1]
    # Finish a pending callback before destroying the ROS context. The
    # default signal handler can invalidate the wait set during spin_once.
    stopping = False
    def request_shutdown(*unused):
        nonlocal stopping
        stopping = True
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, request_shutdown)
    rclpy.init(args=[sys.argv[0], *sys.argv[2:]],signal_handler_options=SignalHandlerOptions.NO)
    node = None
    try:
        if role in ('map', 'footprint_map'):
            from room_map import create_map
            node = create_map(filter_body=role=='footprint_map')
        elif role == 'depth':
            sys.path.insert(0, TOOLS)
            from depth_obstacles import DepthObstacles
            node = DepthObstacles()
        elif role == 'activate':
            from limo_mapping.activate import Activator
            node = Activator()
            # Planner activation waits for map -> odom. Activate SLAM first.
            for name in ('slam_toolbox', 'planner_server'):
                node.names = [name]
                node.run()
        else:
            raise ValueError('Invalid planner helper role')
        while not stopping and rclpy.ok():
            rclpy.spin_once(node, timeout_sec=.05)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    _serve()
