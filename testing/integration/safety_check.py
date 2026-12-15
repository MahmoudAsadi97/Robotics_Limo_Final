"""Integration with installed Jazzy safety processes inside the private chassis fixture."""
import json
import math
import subprocess
import time
from geometry_msgs.msg import Twist
from lifecycle_msgs.srv import GetState, ChangeState
from lifecycle_msgs.msg import Transition
from sensor_msgs.msg import LaserScan


def exercise(node, publisher, packets, pump, route_ready, children):
    scan = node.create_publisher(LaserScan,'/scan',5)
    lifecycle = node.create_client(GetState,'/collision_monitor/get_state')
    mux,monitor = [],[]
    node.create_subscription(Twist,'/cmd_vel_mux',lambda m:mux.append(m.linear.x),10)
    node.create_subscription(Twist,'/cmd_vel',lambda m:monitor.append(m.linear.x),10)
    children.append(subprocess.Popen(['ros2','launch','limo_safety','safety.launch.py']))
    obstacle = False
    active = False

    def publish():
        msg = LaserScan()
        msg.header.frame_id = 'base_link'
        msg.header.stamp = node.get_clock().now().to_msg()
        msg.angle_min = -math.pi
        msg.angle_max = math.pi
        msg.angle_increment = math.pi/180
        msg.range_min, msg.range_max = .03, 8.
        msg.ranges = [.25 if obstacle and abs(i-180)<8 else 2. for i in range(361)]
        scan.publish(msg)
        if active:
            cmd = Twist()
            cmd.linear.x = .18
            publisher.publish(cmd)
    node.create_timer(.05,publish)
    def owners(topic):
        return sorted(i.node_name for i in node.get_publishers_info_by_topic(topic))
    def ready():
        subscribers = [i.node_name for i in node.get_subscriptions_info_by_topic('/cmd_vel_mux')]
        if 'cmd_vel_watchdog' not in subscribers or 'collision_monitor' not in subscribers:
            return False
        return (route_ready() and lifecycle.service_is_ready() and
                owners('/cmd_vel_mux')==['cmd_vel_watchdog','twist_mux'] and
                owners('/cmd_vel')==['collision_monitor'])
    pump(ready,limit=18)
    until = time.monotonic()+10
    while True:
        reply = lifecycle.call_async(GetState.Request())
        pump(reply.done,limit=2)
        if reply.result().current_state.id==3:
            break
        if time.monotonic()>until:
            raise RuntimeError('Collision monitor inactive')
        pause = time.monotonic()+.2
        pump(lambda:time.monotonic()>pause)
    settled = time.monotonic()+1.0
    pump(lambda:time.monotonic()>=settled)
    print('Collision monitor ACTIVE. Guard, mux and watchdog endpoints verified.')
    active = True
    zero = (0x111,bytes(8))
    def limited():
        return (mux and mux[-1]==.18 and monitor and monitor[-1]==.18 and
                packets[-1][1:]==(0x111,b'\x00\x64'+bytes(6)))
    pump(limited,limit=5)
    # Exercise a sustained stream so all ROS participants receive multiple commands.
    steady = time.monotonic()+2.
    pump(lambda:time.monotonic()>=steady and limited() and len(mux)>=20,limit=4)
    active = False
    start = time.monotonic()
    mux.clear()
    pump(lambda: mux and mux[-1]==0. and packets[-1][1:]==zero,limit=1.5)
    delay = time.monotonic()-start
    if not .35<delay<1.5:
        raise RuntimeError('Unexpected watchdog response')
    print('Watchdog zero and driver zero observed')
    active = True
    pump(limited,limit=4)
    obstacle = True
    monitor.clear()
    pump(lambda: monitor and monitor[-1]==0. and packets[-1][1:]==zero,limit=1.5)
    index = len(packets)
    count = len(mux)
    end = time.monotonic()+.6
    pump(lambda:time.monotonic()>=end)
    active = False
    if (not ready() or len(mux)<=count or not all(v==.18 for v in mux[count:])
            or len(packets)<=index or any(p[1:]!=zero for p in packets[index:])):
        raise RuntimeError('Obstacle stop failed to hold under continued demand')
    held = len(packets)-index
    # Keep TF available while the monitor drains and deactivates before launch teardown.
    until = time.monotonic()+.4
    pump(lambda:time.monotonic()>=until)
    change = node.create_client(ChangeState,'/collision_monitor/change_state')
    pump(change.service_is_ready,limit=3)
    req = ChangeState.Request()
    req.transition.id = Transition.TRANSITION_DEACTIVATE
    future = change.call_async(req)
    pump(future.done,limit=3)
    if not future.result().success:
        raise RuntimeError('Monitor failed to deactivate')
    print(json.dumps(dict(guard_limit_m_s=.10,watchdog_zero_s=delay,collision_stop=True,
                          held_zero_packets=held,physical_motion=False)))
