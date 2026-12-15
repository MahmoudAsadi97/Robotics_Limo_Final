"""Inspect dedicated sensor launch behavior without passing physical devices to the container."""
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import stat
import subprocess
import sys
import time

def inspect_isolation():
    status = Path('/proc/self/status').read_text().splitlines()
    caps = next(line for line in status if line.startswith('CapEff:')).split()[1]
    no_new_privs = next(line for line in status if line.startswith('NoNewPrivs:')).split()[1]
    interfaces = sorted(os.listdir('/sys/class/net'))
    devices = {}
    for d in Path('/dev').rglob('*'):
        if d.is_symlink():
            continue
        st = d.stat()
        if stat.S_ISBLK(st.st_mode):
            raise RuntimeError(f'unexpected block device {d}')
        if stat.S_ISCHR(st.st_mode):
            pair = (os.major(st.st_rdev), os.minor(st.st_rdev))
            if pair not in {(1, 3), (1, 5), (1, 7), (1, 8), (1, 9), (5, 0), (5, 2)}:
                raise RuntimeError(f'unexpected character device {d}: {pair}')
            devices[str(d)] = pair
    if not (platform.node() == 'sensor-launch-fixture' and os.geteuid() != 0
            and Path('/.dockerenv').exists() and os.statvfs('/').f_flag & os.ST_RDONLY
            and int(caps, 16) == 0 and no_new_privs == '1' and interfaces == ['lo']
            and not Path('/var/run/docker.sock').exists() and os.getenv('ROS_DOMAIN_ID') == '94'
            and os.getenv('ROS_AUTOMATIC_DISCOVERY_RANGE') == 'LOCALHOST'):
        raise RuntimeError('fixture isolation failed')
    return dict(interfaces=interfaces, devices=devices, effective_caps=caps, no_new_privileges=no_new_privs)

def main():
    report = dict(isolation=inspect_isolation(), sensor_drivers={}, authority='hardware-free fixture')
    from ament_index_python.packages import get_package_share_directory
    import rclpy
    from sensor_msgs.msg import Image, LaserScan
    from rclpy.qos import qos_profile_sensor_data
    root = Path(get_package_share_directory('limo_jazzy_bringup'))/'launch'
    processes = {}
    known_nodes = set()
    known_topics = set()
    executables = set()
    sample_counts = dict(rgb=0, depth=0, scan=0)
    rclpy.init()
    node = rclpy.create_node('fixture_introspection', start_parameter_services=False, enable_rosout=False)
    def count(role):
        def receive(msg):
            sample_counts[role] += 1
        return receive
    ns = 'stationary_fixture'
    for role, msg_type, topic in [('rgb', Image, 'limo_camera/color/image_raw'), ('depth', Image, 'limo_camera/depth/image_raw'), ('scan', LaserScan, 'scan')]:
        node.create_subscription(msg_type, f'/{ns}/{topic}', count(role), qos_profile_sensor_data)
    try:
        for which in ('camera', 'lidar'):
            launch_file = which + '.launch.py'
            args = ['ros2', 'launch', 'limo_jazzy_bringup', launch_file, f'namespace:={ns}']
            if which == 'camera':
                args.append('fps:=15')
            with Path('/tmp', which + '.log').open('w') as stream:
                processes[which] = subprocess.Popen(args, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
            report['sensor_drivers'][which] = dict(argv=args, launch_sha256=hashlib.sha256((root/launch_file).read_bytes()).hexdigest())
        stop = time.monotonic() + 8
        public_counts = {}
        while time.monotonic() < stop:
            rclpy.spin_once(node, timeout_sec=0.1)
            known_nodes.update(node.get_fully_qualified_node_names())
            for topic, topic_types in node.get_topic_names_and_types():
                known_topics.update((topic, t) for t in topic_types)
                public_counts[topic] = max(public_counts.get(topic, 0), node.count_publishers(topic))
            for p in Path('/proc').glob('[0-9]*/cmdline'):
                try:
                    args = p.read_bytes().strip(b'\0').split(b'\0')
                    if args:
                        executables.add(os.path.basename(os.fsdecode(args[0])))
                except (FileNotFoundError, ProcessLookupError, PermissionError):
                    pass
        report.update(nodes=sorted(known_nodes), topics=sorted(known_topics), max_publishers=public_counts,
                      process_executables=sorted(executables), received_samples=sample_counts)
    finally:
        for which, proc in processes.items():
            report['sensor_drivers'][which]['exit_before_shutdown'] = proc.poll()
            try:
                os.killpg(proc.pid, signal.SIGINT)
            except ProcessLookupError:
                pass
        for which, proc in processes.items():
            try:
                rc = proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                rc = proc.wait(timeout=2)
            report['sensor_drivers'][which]['exit_after_shutdown'] = rc
        node.destroy_node()
        rclpy.shutdown()
        for which in processes:
            print(f'[{which}]', file=sys.stderr)
            print(Path('/tmp', which + '.log').read_text(errors='replace'), file=sys.stderr)
    report['command_topics'] = sorted(topic for topic, type_name in known_topics
                                      if 'cmd_vel' in topic or type_name.startswith(('geometry_msgs/msg/Twist', 'ackermann_msgs/')))
    report['motion_nodes'] = sorted(n for n in known_nodes
                                     if any(s in n.lower() for s in ('limo_base', 'teleop', 'controller_manager', 'twist_mux')))
    print(json.dumps(report, indent=2))
    if report['command_topics'] or report['motion_nodes'] or any(sample_counts.values()):
        raise RuntimeError('unexpected command interface, chassis node or hardware data in fixture')

if __name__ == '__main__':
    main()
