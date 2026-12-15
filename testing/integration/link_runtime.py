"""Stationary Jazzy safety check. No base process or hardware command channel."""
from collections import Counter
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

import rclpy
from geometry_msgs.msg import Twist
from lifecycle_msgs.srv import GetState, ChangeState
from rcl_interfaces.srv import GetParameters
from rclpy.qos import DurabilityPolicy, QoSProfile
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import PointCloud2
from std_msgs.msg import Bool, UInt16

import mission_stop
import speed_gate
from chassis_nodes import commands
from link_sensors import Inputs, ROOT
from touch_stop import NODE

HERE=Path(__file__).parent
MISSION='limo_final_mission'
PATH={
    speed_gate.INPUT: ([MISSION],['course_speed_gate']),
    '/nav/nav2_cmd_vel': (['course_speed_gate'],['twist_mux']),
    '/cmd_vel_mux': (['twist_mux','cmd_vel_watchdog'],['collision_monitor','cmd_vel_watchdog']),
    '/cmd_vel': (['collision_monitor'],['cmd_vel_guard']),
    '/cmd_vel_safe': (['cmd_vel_guard'],[MISSION]),
    speed_gate.TOPIC: ([MISSION],['course_speed_gate']),
    speed_gate.APPLIED: (['course_speed_gate'],[MISSION]),
    '/safety/estop': ([NODE],['twist_mux','course_speed_gate',MISSION]),
    '/safety/remote_estop': ([MISSION],['twist_mux','course_speed_gate',MISSION]),
    '/depth/low_obstacles': (['depth_obstacles'],['collision_monitor',MISSION]),
    '/scan': ([MISSION],['collision_monitor']),
    '/camera/depth/image_raw': ([MISSION],['depth_obstacles']),
}
VOICES=('/nav/nav2_cmd_vel','/cmd_vel_mux','/cmd_vel','/cmd_vel_safe')


def log(event,**fields):
    print(json.dumps(dict(event=event,**fields),allow_nan=False),flush=True)


def route(node,driver=False):
    issues={}
    for topic,(writers,readers) in PATH.items():
        if driver and topic in ('/cmd_vel_safe','/safety/estop','/safety/remote_estop'):
            readers=sorted(readers+['limo_base'])
        seen=sorted(i.node_name for i in node.get_publishers_info_by_topic(topic))
        subs=sorted(i.node_name for i in node.get_subscriptions_info_by_topic(topic))
        if (seen!=sorted(writers) or any(subs.count(n)!=1 for n in readers)
                or topic=='/cmd_vel_safe' and subs!=readers):
            issues[topic]=[seen,subs]
    return issues


class Probe:
    def __init__(self,node,inputs,request):
        self.node,self.inputs,self.request=node,inputs,request
        self.children=[]
        self.counts=Counter()
        self.last={}
        self.cap=None
        self.stop_requested=False
        self.local_latched=False
        self.remote_latched=False
        self.stopping_panel=False
        self.started=False
        self.active=False
        self.panel=None
        self.zero=node.create_publisher(Twist,speed_gate.INPUT,1)
        self.limit=node.create_publisher(UInt16,speed_gate.TOPIC,1)
        sticky=QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.stop=node.create_publisher(Bool,'/safety/remote_estop',sticky)
        node.create_subscription(Bool,'/safety/remote_estop',self.remote,sticky)
        node.create_subscription(Bool,'/safety/estop',self.local,5)
        node.create_subscription(UInt16,speed_gate.APPLIED,self.applied,5)
        node.create_subscription(PointCloud2,'/depth/low_obstacles',self.cloud,1)
        for t in VOICES:
            node.create_subscription(Twist,t,self.track(t),10)
        node.create_timer(.04,self.publish)
        self.lifecycle=node.create_client(GetState,'/collision_monitor/get_state')
        self.guard=node.create_client(GetParameters,'/cmd_vel_guard/get_parameters')
        self.watchdog=node.create_client(GetParameters,'/cmd_vel_watchdog/get_parameters')

    def seen(self,key,stamp):
        if not 0<=time.time_ns()-stamp<250_000_000:
            if not self.started:
                return
            raise RuntimeError(f'{key} sample age {(time.time_ns()-stamp)/1e6:.1f} ms')
        self.last[key]=stamp
        self.counts[key]+=1

    def track(self,topic):
        def receive(msg,info):
            if any((msg.linear.x,msg.linear.y,msg.linear.z,msg.angular.x,msg.angular.y,msg.angular.z)):
                raise RuntimeError('Nonzero output on '+topic)
            self.seen(topic,info['source_timestamp'])
        return receive

    def local(self,msg,info):
        self.seen('local_stop',info['source_timestamp'])
        if msg.data:
            self.local_latched=True
            if not self.stopping_panel:
                raise RuntimeError('Onboard touch stop asserted')
        elif self.local_latched:
            raise RuntimeError('Local stop released during check')

    def remote(self,msg,info):
        if not self.stop_requested or not msg.data:
            raise RuntimeError('Unexpected dashboard lock state')
        self.remote_latched=True
        self.seen('remote_stop',info['source_timestamp'])

    def applied(self,msg,info):
        if msg.data==0 and not self.stop_requested:
            raise RuntimeError('Speed gate latched early')
        self.seen('cap_'+str(msg.data),info['source_timestamp'])

    def cloud(self,msg):
        if msg.header.frame_id!='base_footprint':
            raise RuntimeError('Unexpected depth obstacle frame')
        self.seen('cloud',msg.header.stamp.sec*10**9+msg.header.stamp.nanosec)

    def publish(self):
        if (ROOT/mission_stop.STOP).exists():
            self.stop_requested=True
            self.stop.publish(Bool(data=True))
        elif self.cap is not None:
            self.limit.publish(UInt16(data=mission_stop.read_limit(ROOT)))
        if self.cap is not None:
            # The only Twist constructor in this service. Demand stays zero,
            # including while verifying that a latched gate ignores new input.
            self.zero.publish(Twist())

    def wait(self,test,limit,stage):
        deadline=time.monotonic()+limit
        while True:
            if self.started:
                self.inputs.check()
            for proc in self.children:
                if proc.poll() is not None and not (self.stopping_panel and proc is self.panel):
                    raise RuntimeError('Exited '+str(proc.args))
            rclpy.spin_once(self.node,timeout_sec=.01)
            if test():
                return
            if time.monotonic()>=deadline:
                log('link_timeout',stage=stage,route=route(self.node),counts=self.counts,
                    inputs=self.inputs.status())
                raise TimeoutError(stage)

    def confirm_settings(self):
        state=self.lifecycle.call_async(GetState.Request())
        guard=self.guard.call_async(GetParameters.Request(names=['max_linear','max_angular','timeout','rate']))
        watch=self.watchdog.call_async(GetParameters.Request(names=['timeout']))
        self.wait(lambda:all(f.done() for f in (state,guard,watch)),3,'parameter replies')
        values=guard.result().values+watch.result().values
        got=[v.double_value if v.type==3 else None for v in values]
        if got!=[.1,.3,.5,20.,.5]:
            raise RuntimeError('Unexpected guard or watchdog parameters '+str(got))
        self.active=state.result().current_state.id==3
        return self.active

    def control(self,key):
        self.request.sendall(key)
        if self.request.recv(1)!=key:
            raise RuntimeError('Session supervisor disconnected')

    def start_services(self, *, stand=False):
        guard,base=commands('ttyTHS0','/course/guard.yaml')
        if not os.access(base[0],os.X_OK) or '/cmd_vel:=/cmd_vel_safe' not in base:
            raise RuntimeError('Missing physical driver or guard route')
        for command in (
                guard, [sys.executable,'-Bu',str(HERE/'speed_gate.py')],
                ['ros2','launch','--launch-prefix',sys.executable+' -Bu '+str(HERE/'ros_stop_wrapper.py'),
                 '--launch-prefix-filter','.*(cmd_vel_watchdog|intervention_logger)$',
                 'limo_safety','safety.launch.py'],
                ['/course/install/limo_nav2/lib/limo_nav2/depth_obstacles.py','--ros-args',
                 '--params-file','/course/nav2.yaml','-p','rate:=30.0' if stand else 'rate:=10.0',
                 '-r','/camera/depth/camera_info:=/camera/color/camera_info']):
            self.children.append(subprocess.Popen(command))
        self.wait(lambda:all(c.service_is_ready() for c in (self.lifecycle,self.guard,self.watchdog))
                  and self.node.count_publishers('/depth/low_obstacles')==1,12,'service startup')
        until=time.monotonic()+7
        while not self.confirm_settings():
            if time.monotonic()>until:
                raise RuntimeError('Collision monitor failed to activate')
            retry=time.monotonic()+.2
            self.wait(lambda:time.monotonic()>=retry,1,'activation')
        self.panel=subprocess.Popen([sys.executable,'-Bu',str(HERE/'touch_stop.py')])
        self.children.append(self.panel)
        self.wait(lambda:self.counts['local_stop']>=5,5,'panel startup')
        self.inputs.start()
        self.request.connect(str(ROOT/'request'))
        self.started=True

    def run(self):
        self.start_services()
        # A first scan can predate wheel feedback. Build a full second of
        # measured stationary transforms before testing any command channel.
        self.wait(lambda:self.inputs.fresh() and self.inputs.status()['odom_tf']>=50 and
                  self.counts['local_stop']>=10 and
                  self.counts['cloud']>=3 and all(c.service_is_ready() for c in
                  (self.lifecycle,self.guard,self.watchdog)) and not route(self.node),21,'ROS connections')
        if not self.confirm_settings():
            raise RuntimeError('Collision monitor deactivated')
        log('link_active',local_source=NODE,monitor='active',guard_m_s=.1,guard_rad_s=.3,
            guard_timeout_s=.5,watchdog_timeout_s=.5,guard_hz=20,driver_started=False,
            inputs=self.inputs.status())
        for key,value in ((b'L',50),(b'H',80)):
            self.control(key)
            self.cap=value
            before=self.counts.copy()
            self.wait(lambda:self.counts['cap_'+str(value)]>=5 and
                      all(self.counts[t]-before[t]>=5 for t in VOICES),2,'zero route at '+str(value))
            if route(self.node) or not self.inputs.fresh():
                raise RuntimeError('Route changed or inputs stale')
            log('zero_route',applied_mm_s=value,counts=self.counts)
        self.control(b'S')
        self.wait(lambda:self.remote_latched and self.counts['cap_0'],1,'dashboard stop latch')
        self.control(b'R')
        # Gate.stop publishes a final zero before its cap=0 acknowledgement.
        # DDS can deliver these topics out of order. Check publication time
        # and drain that zero downstream before counting a quiet interval.
        drain_until=time.monotonic()+.15
        self.wait(lambda:time.monotonic()>=drain_until,1,'terminal zero')
        before=self.counts.copy()
        finish=time.monotonic()+.5
        self.wait(lambda:time.monotonic()>=finish,1,'hold stop')
        if self.last[VOICES[0]]>self.last['cap_0'] or any(self.counts[t]!=before[t] for t in VOICES[:3]):
            raise RuntimeError('Command route still active after stop acknowledgement')
        if (
                self.counts['/cmd_vel_safe']-before['/cmd_vel_safe']<5 or
                not self.inputs.fresh() or route(self.node) or not self.confirm_settings() or
                any(not 0<=time.time_ns()-self.last[t]<250_000_000 for t in ('cloud','local_stop'))):
            raise RuntimeError('Missing fresh guard zeros, active monitor, sensor data or stop signal')
        self.stopping_panel=True
        self.panel.send_signal(signal.SIGINT)
        self.wait(lambda:self.local_latched,1,'touch source shutdown stop')
        log('link_verified',counts=self.counts,inputs=self.inputs.status(),dashboard_latched=True,
            local_source_shutdown_latched=True,physical_tap_tested=False,watchdog_trip_tested=False)
        self.control(b'P')

    def close(self):
        self.started=False
        self.cap=None
        self.stopping_panel=True
        self.stop_requested=True
        self.stop.publish(Bool(data=True))
        change=self.node.create_client(ChangeState,'/collision_monitor/change_state')
        if self.active and change.service_is_ready():
            req=ChangeState.Request()
            req.transition.id=4
            rclpy.spin_until_future_complete(self.node,change.call_async(req),timeout_sec=1.)
        for child in reversed(self.children):
            if child.poll() is None:
                child.send_signal(signal.SIGINT)
        for child in self.children:
            try:
                child.wait(timeout=6)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                raise RuntimeError('Safety process did not stop cleanly')
        if self.panel is not None and self.panel.returncode:
            raise RuntimeError('Touch monitor shutdown failed')


def main():
    if (not Path('/.dockerenv').exists() or os.getuid()==0 or os.listdir('/sys/class/net')!=['lo']
            or any(Path('/dev').glob('tty[A-Z]*')) or os.getenv('ROS_DOMAIN_ID')!='95'):
        raise RuntimeError('Require network-disabled container without serial devices')
    rclpy.init(args=[],signal_handler_options=SignalHandlerOptions.NO)
    node=rclpy.create_node(MISSION)
    inputs=Inputs(node)
    try:
        with socket.socket(socket.AF_UNIX) as control:
            control.settimeout(1.)
            probe=Probe(node,inputs,control)
            try:
                probe.run()
            except Exception as exc:
                log('link_diagnostic',error=repr(exc),inputs=inputs.status(),counts=probe.counts,
                    route=route(node))
                raise
            finally:
                probe.close()
    finally:
        inputs.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__=='__main__':
    main()
