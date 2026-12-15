"""Network-disabled full Nav2 test. All sensor inputs and chassis responses are synthetic."""
import json
import math
import os
from pathlib import Path
import signal
import socket
import course_export
import course_telemetry
import struct
import subprocess
import sys
import time

import numpy as np
from geometry_msgs.msg import TransformStamped
from lifecycle_msgs.srv import ChangeState
from sensor_msgs.msg import LaserScan
from std_msgs.msg import Bool, String
from tf2_ros import StaticTransformBroadcaster

from chassis_nodes import commands
from final_course import wrap
from final_mission import Mission, ROUTE, log, rclpy
from search_course import SEARCH_TOPIC, FreeSpace


class Fixture:
    def __init__(self, mission):
        self.mission = mission
        self.corner = sys.argv[2] == "corner"
        self.viewer = socket.socket(socket.AF_UNIX)
        self.viewer.connect('/supervisor/telemetry')
        self.viewer.settimeout(.08)
        mission.supervised = True
        self.next_odom = 0
        node = mission.node
        course_telemetry.subscribe(node,self.transmit,map_source='/map_live')
        self.master, self.slave = os.openpty()
        alias = Path('/dev/fixture/tty_replay')
        alias.symlink_to(os.ttyname(self.slave))
        if alias.resolve().parent != Path('/dev/pts') or alias.stat().st_rdev != os.fstat(self.slave).st_rdev:
            raise RuntimeError('Expected private PTY')
        os.set_blocking(self.master, False)
        self.stream = bytearray()
        self.x = self.y = self.yaw = 0.
        self.speed = self.turn = 0
        self.last = self.last_packet = time.monotonic()
        self.started = False
        self.travel = 0.
        self.peak = 0
        self.scanner = node.create_publisher(LaserScan, '/scan', 1)
        self.stop = node.create_publisher(Bool, '/safety/estop', 1)
        self.observer = node.create_publisher(String, SEARCH_TOPIC, 1)
        self.static = StaticTransformBroadcaster(node)
        frames = []
        for child, z in [('base_footprint', -.15), ('laser_link', -.034), ('optical_test', .0)]:
            tf = TransformStamped()
            tf.header.frame_id = 'base_link'
            tf.child_frame_id = child
            tf.header.stamp = node.get_clock().now().to_msg()
            tf.transform.translation.z = z
            q = tf.transform.rotation
            q.w = 1.
            if child == 'optical_test':
                q.x, q.y, q.z, q.w = -.5, .5, -.5, .5
            frames.append(tf)
        self.static.sendTransform(frames)
        node.create_timer(.02, self.feedback)
        node.create_timer(.09, self.scan)
        node.create_timer(.06, self.observation)
        node.create_timer(.25, lambda: self.stop.publish(Bool(data=False)))

    def transmit(self, meta, body):
        if meta['topic']=='/odom':
            now = time.monotonic()
            if now<self.next_odom:
                return
            self.next_odom = now+.1
        data = json.dumps(meta,allow_nan=False).encode()
        self.viewer.sendall(struct.pack('!II',len(data),len(body))+data+bytes(body))

    def feedback(self):
        now = time.monotonic()
        try:
            self.stream.extend(os.read(self.master,4096))
        except BlockingIOError:
            pass
        while len(self.stream)>=14:
            raw = bytes(self.stream[:14])
            del self.stream[:14]
            if raw[:2] != b'\x55\x0e' or sum(raw[4:12])%256 != raw[-1]:
                raise RuntimeError('Invalid virtual driver frame')
            self.started = True
            if int.from_bytes(raw[2:4], 'big') == 0x111:
                self.last_packet = now
                self.speed, self.turn, side, steer = struct.unpack('>hhhh',raw[4:12])
                if not 0 <= self.speed <= 100 or abs(self.turn)>300 or side or steer:
                    raise RuntimeError('Motion outside guard limits')
                self.peak = max(self.peak, self.speed)
        if not self.started:
            return
        if now-self.last_packet > .25 and (self.speed or self.turn):
            raise RuntimeError('Lost simulated driver output')
        dt, self.last = now-self.last, now
        self.yaw = wrap(self.yaw+dt*self.turn/1000)
        step = dt*self.speed/1000
        self.x += step*math.cos(self.yaw)
        self.y += step*math.sin(self.yaw)
        self.travel += step
        gyro = round(math.degrees(self.turn/1000)*100)
        angle = round(math.degrees(self.yaw)*100)
        for key, values in ((0x211,(0,0,0,0)),(0x321,(0,0,981,0)),
                            (0x322,(0,0,gyro,0)),(0x323,(angle,0,0,0)),
                            (0x221,(self.speed,self.turn,0,0))):
            data = struct.pack('>hhhh',*values)
            packet = struct.pack('>HH8sBB',0x550e,key,data,0,sum(data)%256)
            if os.write(self.master, packet) != len(packet):
                raise RuntimeError('Short virtual write')

    def scan(self):
        msg = LaserScan()
        msg.header.frame_id = 'laser_link'
        msg.header.stamp = self.mission.node.get_clock().now().to_msg()
        msg.angle_min, msg.angle_max, msg.angle_increment = -math.pi, math.pi, math.pi/180
        msg.range_min, msg.range_max = .03, 8.
        angles = np.linspace(-math.pi, math.pi, 361)+self.yaw
        dx, dy = np.cos(angles), np.sin(angles)
        with np.errstate(divide='ignore'):
            ranges = np.minimum(np.where(dx>0, 3.2-self.x, -2.2-self.x)/dx,
                                np.where(dy>0, 2.4-self.y, -1.7-self.y)/dy)
            if self.corner:
                # L-shaped corridor. The wall in the upper left hides the target.
                left, back = (-.8-self.x)/dx, (-.8-self.y)/dy
                ranges = np.minimum(ranges,np.where(dx<0,left,np.inf))
                ranges = np.minimum(ranges,np.where(dy<0,back,np.inf))
                side, top = (.70-self.x)/dx, (.72-self.y)/dy
                ranges = np.minimum(ranges,np.where((side>0)&(self.y+dy*side>=.72),side,np.inf))
                ranges = np.minimum(ranges,np.where((top>0)&(self.x+dx*top<=.70),top,np.inf))
        msg.ranges = ranges.astype(float).tolist()
        self.scanner.publish(msg)
        header,body = course_export.packet('/scan',msg)
        self.viewer.sendall(header+bytes(body))

    def observation(self):
        # Initially outside the camera view. Use a fixed world point and current ideal chassis pose.
        dx, dy = .85-self.x, .85-self.y
        visible = True
        if self.corner:
            dx,dy = 1.25-self.x,1.45-self.y
            visible = self.x>=.70 or (dy>0 and self.x+dx*(.72-self.y)/dy>.70)
        forward = dx*math.cos(self.yaw)+dy*math.sin(self.yaw)
        right = dx*math.sin(self.yaw)-dy*math.cos(self.yaw)
        points = [[right,0.,forward]] if visible and forward>0 and abs(right)<forward*.45 else []
        stamp = self.mission.now()
        data = dict(frame='optical_test',stamp_ns=stamp,rgb_stamp_ns=stamp,
                    target=self.mission.requested,points=points,scores=[.72]*len(points))
        self.observer.publish(String(data=json.dumps(data)))


def main():
    if (not Path('/.dockerenv').exists() or os.getuid()==0 or os.listdir('/sys/class/net')!=['lo']
            or any(Path('/dev').glob('tty[A-Z]*')) or os.getenv('ROS_DOMAIN_ID')!='98'):
        raise RuntimeError('Private navigation test container required')
    log('isolated_navigation', layout=sys.argv[2],synthetic_sensors=True, physical_motion=False)
    rclpy.init(args=[])
    mission = Mission('find '+sys.argv[1])
    sim = Fixture(mission)
    guard, base = commands('fixture/tty_replay','/course/guard.yaml')
    children = []
    try:
        for command in [base,guard,['ros2','launch','/project/testing/integration/final_navigation.launch.py']]:
            children.append(subprocess.Popen(command))
        until = time.monotonic()+65
        next_report = 0
        ready_since = None
        while True:
            mission.tick()
            if any(child.poll() is not None for child in children):
                raise RuntimeError('Navigation process exited')
            now = time.monotonic()
            if now<next_report:
                continue
            next_report = now+.2
            issues = mission.issues()
            if 'dashboard stop requested' in issues or 'operator terminal heartbeat lost' in issues:
                raise RuntimeError(issues)
            if not issues and not FreeSpace(mission.map).clear(mission.pose(),mission.pose()):
                issues.append('home clearance unknown')
            if issues != getattr(sim,"issues",None):
                log("readiness", issues=issues)
                sim.issues=issues
            if issues:
                ready_since = None
            elif ready_since is None:
                ready_since = now
            elif now-ready_since >= 3:
                break
            if now>until:
                for topic in ROUTE:
                    log('route',topic=topic, pubs=[i.node_name for i in mission.node.get_publishers_info_by_topic(topic)],
                        subs=[i.node_name for i in mission.node.get_subscriptions_info_by_topic(topic)])
                raise RuntimeError('Navigation readiness timed out')
        if mission.execute_approved() or sim.travel<.6 or math.hypot(sim.x,sim.y)>.12 or sim.speed or sim.turn:
            raise RuntimeError('Unverified virtual return')
        log('verified_virtual_return',travel_m=sim.travel,peak_mm_s=sim.peak,
            error_m=math.hypot(sim.x,sim.y),physical_motion=False)
    except Exception:
        now = mission.now()
        from final_mission import stamp, Time
        log('snapshot',views=[(now-v['stamp_ns'])/1e6 for v in list(mission.views)[-6:]],
            transforms=[(now-stamp(mission.tf.lookup_transform('map',f,Time())))/1e6
                        if mission.tf.can_transform('map',f,Time()) else None
                        for f in ('base_link','optical_test','odom','odom_fused')])
        raise
    finally:
        mission.armed=False
        change = mission.node.create_client(ChangeState,'/collision_monitor/change_state')
        if change.service_is_ready():
            req=ChangeState.Request()
            req.transition.id=4
            rclpy.spin_until_future_complete(mission.node,change.call_async(req),timeout_sec=2.)
        for child in reversed(children):
            child.send_signal(signal.SIGINT)
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        mission.node.destroy_node()
        rclpy.shutdown()


if __name__=='__main__':
    main()
