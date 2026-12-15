"""Private PTY test of the actual course driver and guard. No hardware option."""
import json
import math
import os
from pathlib import Path
import signal
import struct
import subprocess
import time

import rclpy
from chassis_nodes import commands
from tf2_msgs.msg import TFMessage
from sensor_msgs.msg import Imu
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry


def main():
    if (not Path('/.dockerenv').exists() or os.getuid() == 0
            or os.listdir('/sys/class/net') != ['lo']
            or any(Path('/dev').glob('tty[A-Z]*'))):
        raise RuntimeError('Requires isolated, unprivileged container without serial devices')
    master, slave = os.openpty()
    alias = Path('/dev/fixture/tty_replay')
    alias.symlink_to(os.ttyname(slave))
    if alias.resolve().parent != Path('/dev/pts') or alias.stat().st_rdev != os.fstat(slave).st_rdev:
        raise RuntimeError('Invalid private PTY')
    os.set_blocking(master, False)
    rclpy.init()
    node = rclpy.create_node('private_chassis_check')
    odom, packets, children = [], [], []
    node.create_subscription(Odometry, '/odom', odom.append, 20)
    transforms, imu, fused = [], [], []
    node.create_subscription(Odometry,'/odom_fused',fused.append,20)
    node.create_subscription(TFMessage,'/tf',lambda msg:transforms.extend(msg.transforms),20)
    node.create_subscription(Imu,'/imu',imu.append,20)
    publisher = node.create_publisher(Twist, '/nav/nav2_cmd_vel' if os.getenv('BENCH_MODE')=='safety' else '/cmd_vel', 1)
    stream = bytearray()

    def feedback(key, payload):
        frame = struct.pack('>HH8sBB', 0x550e, key, payload, 0, sum(payload)%256)
        if os.write(master, frame) != len(frame):
            raise RuntimeError('Short PTY write')

    def pump(until, speed=0, limit=7):
        end = time.monotonic()+limit
        next_frame = 0
        while time.monotonic() < end:
            if any(child.poll() is not None for child in children):
                raise RuntimeError('Driver or guard exited')
            if time.monotonic() >= next_frame and packets:
                feedback(0x211,bytes(8))
                feedback(0x321,bytes(8))
                feedback(0x322,bytes(8))
                feedback(0x323,bytes(8))
                # In the distance trial, ideal wheel feedback follows the latest driver packet.
                velocity = speed
                if speed is None:
                    stamp,key,data = packets[-1]
                    if key != 0x111 or time.monotonic()-stamp > .25:
                        raise RuntimeError('Missing fresh simulated velocity packet')
                    velocity,turn,side,steer = struct.unpack('>hhhh',data)
                    if not 0 <= velocity <= 100 or turn or side or steer:
                        raise RuntimeError('Invalid straight-line command')
                feedback(0x221,struct.pack('>hhhh',velocity,0,0,0))
                next_frame = time.monotonic()+.04
            rclpy.spin_once(node, timeout_sec=.005)
            try:
                stream.extend(os.read(master,4096))
            except BlockingIOError:
                pass
            while len(stream)>=14:
                raw = bytes(stream[:14])
                del stream[:14]
                if raw[:2]!=b'\x55\x0e' or sum(raw[4:12])%256 != raw[-1]:
                    raise RuntimeError('Malformed driver packet')
                packets.append((time.monotonic(),int.from_bytes(raw[2:4],'big'),raw[4:12]))
            if until():
                return
        raise TimeoutError(f'No expected response after {len(odom)} odometry messages and {len(packets)} packets')

    try:
        guard,base = commands('fixture/tty_replay','/guard.yaml')
        children.append(subprocess.Popen(base))
        pump(lambda:len(odom)>=3 and len(transforms)>=3 and len(imu)>=3)
        if any(m.twist.twist.linear.x or m.pose.pose.position.x for m in odom):
            raise RuntimeError('Unexpected stationary odometry')
        if any(t.header.frame_id!='odom' or t.child_frame_id!='base_link' or
               not math.isclose(t.transform.rotation.w,1.,abs_tol=.001) for t in transforms):
            raise RuntimeError('Incorrect stationary odometry transform')
        print(json.dumps(dict(odom_tf='odom -> base_link',transforms=len(transforms),
                              imu_samples=len(imu),imu_frame=imu[-1].header.frame_id)))
        children.append(subprocess.Popen(['/course/install/limo_mapping/lib/limo_mapping/gyro_odom']))
        pump(lambda:len(fused)>=3 and any(t.header.frame_id=='odom_fused' and
             t.child_frame_id=='odom' for t in transforms))
        if imu[-1].header.frame_id!='imu_link' or fused[-1].child_frame_id!='base_link':
            raise RuntimeError('Unexpected inertial or fused odometry frame')
        print(json.dumps(dict(chain='odom_fused -> odom -> base_link',fused_samples=len(fused))))
        children.append(subprocess.Popen(guard))
        def route_ready():
            pubs = [i.node_name for i in node.get_publishers_info_by_topic('/cmd_vel_safe')]
            subs = [i.node_name for i in node.get_subscriptions_info_by_topic('/cmd_vel_safe')]
            if '_NODE_NAME_UNKNOWN_' in pubs+subs:
                return False
            if (pubs and pubs != ['cmd_vel_guard']) or (subs and subs != ['limo_base']):
                raise RuntimeError(f'Unexpected final command route: {pubs} -> {subs}')
            if os.getenv('BENCH_MODE')=='safety':
                listeners = sorted(i.node_name for i in node.get_subscriptions_info_by_topic('/nav/nav2_cmd_vel'))
                return bool(pubs and subs and listeners==['intervention_logger','twist_mux'])
            return bool(pubs and subs and publisher.get_subscription_count()==1)

        # The local graph can discover endpoints later than the two participants.
        if os.getenv('BENCH_MODE') == 'safety':
            from safety_check import exercise
            exercise(node,publisher,packets,pump,route_ready,children)
            return
        pump(lambda:route_ready() and packets[-1][1:]==(0x111,bytes(8)))
        if os.getenv('BENCH_MODE') == 'four-metres':
            print('SIMULATION ONLY · virtual serial port · 4 m at 0.10 m/s')
            command = Twist()
            command.linear.x = .10
            start = time.monotonic()
            next_send = start
            milestone = 1
            def reached():
                nonlocal next_send, milestone
                now = time.monotonic()
                x = odom[-1].pose.pose.position.x
                if not math.isfinite(x) or x < 0:
                    raise RuntimeError('Invalid distance')
                if x >= milestone:
                    print(f'Simulated travel {x:.3f} m after {now-start:.2f} s')
                    milestone += 1
                if x >= 4:
                    return True
                if now >= next_send:
                    if not route_ready() or now-next_send > .25:
                        raise RuntimeError('Interrupted simulated command stream')
                    publisher.publish(command)
                    next_send = now+.05
                return False
            try:
                pump(reached,speed=None,limit=44)
            finally:
                publisher.publish(Twist())
            pump(lambda:packets[-1][1:]==(0x111,bytes(8)) and
                 odom[-1].twist.twist.linear.x==0.,speed=None,limit=1)
            final = odom[-1].pose.pose.position.x
            duration = time.monotonic()-start
            pump(lambda:abs(fused[-1].pose.pose.position.x-final)<.002,limit=1)
            if not (4 <= final <= 4.03 and 39 <= duration <= 44.5 and route_ready()):
                raise RuntimeError('Simulated distance, duration or route outside limits')
            print(json.dumps(dict(test='four-metres',simulated_m=final,elapsed_s=duration,
                                  odom_samples=len(odom),zero_feedback=True,hardware_verified=False)))
            return
        start = time.monotonic()
        command = Twist()
        command.linear.x = .18
        publisher.publish(command)
        pump(lambda:packets[-1][1:]==(0x111,struct.pack('>hhhh',100,0,0,0)))
        pump(lambda:packets[-1][1:]==(0x111,bytes(8)),speed=100,limit=1.2)
        delay = packets[-1][0]-start
        pump(lambda:odom[-1].twist.twist.linear.x==0.)
        x = odom[-1].pose.pose.position.x
        pump(lambda:abs(fused[-1].pose.pose.position.x-x)<.002,limit=1)
        if not route_ready():
            raise RuntimeError('Lost final command route')
        if not (.45 <= delay <= .8 and .025 <= x <= .085):
            raise RuntimeError(f'Unexpected timeout or displacement {delay}, {x}')
        if not all(m.header.frame_id=='odom' and m.child_frame_id=='base_link'
                   and math.isfinite(m.pose.pose.position.x) for m in odom):
            raise RuntimeError('Invalid odometry frames')
        if any(abs(struct.unpack('>h',data[:2])[0])>100 for _,key,data in packets if key==0x111):
            raise RuntimeError('Velocity limit exceeded')
        print(json.dumps(dict(test='isolated PTY',odom_samples=len(odom),simulated_x_m=x,
                              requested_m_s=.18,limited_m_s=.10,zero_packet_after_s=delay,
                              hardware_verified=False)))
    finally:
        for child in reversed(children):
            child.send_signal(signal.SIGINT)
            child.wait(timeout=3)
        node.destroy_node()
        rclpy.shutdown()
        os.close(master)
        os.close(slave)


if __name__ == '__main__':
    main()
