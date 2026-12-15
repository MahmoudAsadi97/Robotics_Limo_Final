"""Real sensor shadow run. Driver writes end at a PTY, only telemetry goes back."""
import json
import os
from pathlib import Path
import signal
import socket
import struct
import subprocess
import threading
import time
import sys
from std_msgs.msg import String
from search_course import SEARCH_TOPIC

import sensor_tf
from sensor_msgs.msg import LaserScan, Image, CameraInfo, PointCloud2
from tf2_ros import StaticTransformBroadcaster

import course_bridge_host as bridge
import course_telemetry
from chassis_nodes import commands
from final_mission import Mission, log, rclpy


def main():
    if (not Path('/.dockerenv').exists() or os.getuid()==0 or os.listdir('/sys/class/net')!=['lo']
            or any(Path('/dev').glob('tty[A-Z]*')) or os.getenv('ROS_DOMAIN_ID')!='98'):
        raise RuntimeError('Private navigation container required')
    log('passive_mapping', motor_access=False, calibrated=False)
    master,slave = os.openpty()
    alias = Path('/dev/fixture/tty_replay')
    alias.symlink_to(os.ttyname(slave))
    if alias.resolve().parent != Path('/dev/pts') or alias.stat().st_rdev != os.fstat(slave).st_rdev:
        raise RuntimeError('Private PTY required')
    os.set_blocking(master,False)
    rclpy.init(args=[])
    monitor = Mission('find '+sys.argv[1])
    node = monitor.node
    fixed = StaticTransformBroadcaster(node)
    # This isolated graph receives sensor messages but no driver /tf_static.
    # Reconstruct the verified driver chain once, using the same profile.
    mounts = sensor_tf.profile(Path('/supervisor/sensor_unit').read_text())
    edges = dict(sensor_tf.LINKS, camera_link=('base_footprint',mounts['camera_link']))
    edges.update({child:(row[0],row[1:]) for child,row in mounts['driver'].items()})
    fixed.sendTransform([sensor_tf.message(node,parent,child,values)
                         for child,(parent,values) in edges.items()])
    observer = node.create_publisher(String,SEARCH_TOPIC,1)
    scanner = node.create_publisher(LaserScan,'/scan',1)
    info = node.create_publisher(CameraInfo,bridge.INFO,1)
    depth = node.create_publisher(Image,bridge.DEPTH,1)
    sock = socket.socket(socket.AF_UNIX)
    sock.connect('/supervisor/telemetry')
    sock.settimeout(3)
    serial = socket.socket(socket.AF_UNIX)
    serial.connect('/supervisor/feedback')
    serial.settimeout(5)
    end = threading.Event()
    failures = []
    counts = dict(odom=0, maps=0, scans=0, zero_commands=0, observations=0, depth_clouds=0)
    def cloud(msg):
        counts['depth_clouds']+=1
    node.create_subscription(PointCloud2,'/depth/low_obstacles',cloud,1)
    def serial_feed():
        try:
            while not end.is_set():
                packet=bridge.receive(serial,14)
                serial.settimeout(.5)
                if os.write(master,packet)!=14:
                    raise ValueError('PTY overflow')
        except Exception as error:
            if not end.is_set():
                failures.append(str(error))
                end.set()

    def feed():
        try:
            while not end.is_set():
                size,n = bridge.PREFIX.unpack(bridge.receive(sock,8))
                if 0<size<=bridge.MAX_HEADER and n==0:
                    data = bridge.receive(sock,size).decode()
                    meta = json.loads(data)
                    if meta.get('topic')==bridge.INFO:
                        info.publish(bridge.decode(meta,b'')[1])
                        continue
                    if not counts['observations']:
                        log('optical_frame',frame=json.loads(data)['frame'])
                    observer.publish(String(data=data))
                    counts['observations']+=1
                elif 0<size<=bridge.MAX_HEADER and 0<n<=bridge.MAX_BODY:
                    meta = json.loads(bridge.receive(sock,size))
                    if meta['topic']==bridge.DEPTH:
                        depth.publish(bridge.decode(meta,bridge.receive(sock,n))[1])
                        continue
                    if meta['topic'] != '/scan':
                        raise ValueError('Unexpected input')
                    _,msg = bridge.decode(meta,bridge.receive(sock,n))
                    scanner.publish(msg)
                    counts['scans']+=1
                else:
                    raise ValueError('Malformed sensor feed')
        except EOFError:
            pass
        except Exception as error:
            failures.append(str(error))
        finally:
            end.set()

    last = 0.
    def transmit(meta,body):
        nonlocal last
        if end.is_set():
            return
        if meta['topic']=='/odom':
            counts['odom']+=1
            if time.monotonic()-last<.1:
                return
            last=time.monotonic()
        if meta['topic']=='/map' and len(body):
            counts['maps']+=1
        data = json.dumps(meta,allow_nan=False).encode()
        sock.sendall(struct.pack('!II',len(data),len(body))+data+bytes(body))
    course_telemetry.subscribe(node,transmit,map_source='/map_live')
    guard,base = commands('fixture/tty_replay','/course/guard.yaml')
    children = []
    verified = False
    start = time.monotonic()
    report = start
    stream = bytearray()
    try:
        children.append(subprocess.Popen(base))
        # Wait for the driver to put the PTY into raw mode.
        while not stream and time.monotonic()-start<2:
            try:
                stream.extend(os.read(master,4096))
            except BlockingIOError:
                time.sleep(.01)
        if not stream:
            raise RuntimeError('No virtual driver handshake')
        threading.Thread(target=serial_feed,daemon=True).start()
        threading.Thread(target=feed,daemon=True).start()
        children.append(subprocess.Popen(guard))
        children.append(subprocess.Popen(['ros2','launch','/project/testing/integration/final_navigation.launch.py'],
                                         env=dict(os.environ,LIMO_ROBOT_LABEL=mounts['unit'],
                                                  LIMO_REGISTERED_DEPTH='color')))
        while not end.is_set():
            if any(child.poll() is not None for child in children):
                raise RuntimeError('Unexpected process exit')
            rclpy.spin_once(node,timeout_sec=.01)
            try:
                stream.extend(os.read(master,4096))
            except BlockingIOError:
                pass
            while len(stream)>=14:
                raw = bytes(stream[:14])
                del stream[:14]
                if raw[:2]!=b'\x55\x0e' or sum(raw[4:12])%256!=raw[-1]:
                    raise RuntimeError('Malformed virtual driver output')
                if raw[2:4]==b'\x01\x11':
                    if any(raw[4:12]):
                        raise RuntimeError('Unexpected nonzero output on virtual serial port')
                    counts['zero_commands']+=1
            monitor.check_route()
            if time.monotonic()>=report:
                issues=monitor.issues()
                # A passive observation passes only when the real feedback, map,
                # camera and safety graph coincide. No permission to move follows.
                live = (min(counts.values()) > 0 and not set(issues).difference({
                    'lidar_stop','turn_sweep_unobserved',
                    'local stop status unknown or a stop/pause is active'}))
                issues.append('camera aligned to LiDAR, absolute chassis mount unverified')
                verified |= live
                log('passive_status',**counts,stack_observed=live,physical_ready=False,issues=issues)
                report=time.monotonic()+1
        log('passive_result',**counts,stack_observed=verified,failures=failures,physical_motion=False)
        if failures or not verified or min(counts.values())==0:
            raise RuntimeError('Incomplete real sensor mapping session')
    finally:
        end.set()
        from lifecycle_msgs.srv import ChangeState
        change = node.create_client(ChangeState,'/collision_monitor/change_state')
        if change.service_is_ready():
            req=ChangeState.Request()
            req.transition.id=4
            rclpy.spin_until_future_complete(node,change.call_async(req),timeout_sec=2.)
        for child in reversed(children):
            child.send_signal(signal.SIGINT)
            try:
                child.wait(timeout=7)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        node.destroy_node()
        rclpy.shutdown()


if __name__=='__main__':
    main()
