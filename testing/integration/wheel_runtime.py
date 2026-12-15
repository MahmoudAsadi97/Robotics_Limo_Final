"""One attended LM-003520 stand trial. No navigation or floor travel."""
from collections import deque
import gc
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

import numpy as np
from limo_msgs.msg import LimoStatus
from nav_msgs.msg import Odometry
from sensor_msgs.msg import LaserScan, Image, CameraInfo
from std_msgs.msg import Int32MultiArray

import forward_clearance
from link_runtime import (MISSION, NODE, ROOT, VOICES, Inputs, Probe, SignalHandlerOptions,
                          Bool, Twist, UInt16, commands, log, mission_stop, rclpy, route)

SPEED=.05
PULSE=.32  # 16 mm nominal unloaded wheel travel. Driver has a separate 400 ms ceiling.
DRIVER=Path('/stand/limo_stand_base')


def stamp(msg):
    s=msg.header.stamp
    return s.sec*10**9+s.nanosec


class Stand(Probe):
    def __init__(self,node,inputs,request,powered):
        super().__init__(node,inputs,request)
        self.powered=powered
        self.base=None
        self.stop_now=False
        self.checking=False
        self.monitoring=False
        self.clearance_faults={}
        self.peak_ms={}
        self.laser=self.depth=None
        self.intrinsics=None
        self.status=None
        self.odom=deque(maxlen=400)
        self.wheels=deque(maxlen=400)
        self.t0=self.cutoff=None
        self.stopped_at=None
        self.effort=[]
        self.first_zero=None
        self.routed=set()
        self.next_route=0.
        node.create_subscription(LaserScan,'/scan',self.scan,1)
        node.create_subscription(CameraInfo,'/camera/color/camera_info',self.info,1)
        node.create_subscription(Image,'/camera/depth/image_raw',self.image,1)
        node.create_subscription(Odometry,'/odom',self.motion,5)
        node.create_subscription(Int32MultiArray,'/stand/wheels',self.encoder,5)
        node.create_subscription(LimoStatus,'/limo_status',self.state,2)

    def seen(self,key,ts):
        delay=round((time.time_ns()-ts)/1e6,1)
        self.peak_ms[key]=max(delay,self.peak_ms.get(key,0.))
        if key in ('encoder','state','odom') and ts<=self.last.get(key,0):
            raise RuntimeError(f'Non-increasing {key} stamp {ts} after {self.last.get(key)}')
        super().seen(key,ts)

    def scan(self,msg):
        self.laser=forward_clearance.scan_check(msg)
        self.seen('scan',stamp(msg))
        self.proximity(self.laser)

    def info(self,msg):
        self.intrinsics=(msg.k[0],msg.k[4],msg.k[2],msg.k[5])
        self.seen('info',stamp(msg))

    def image(self,msg):
        if self.intrinsics is None:
            return
        if msg.encoding!='16UC1' or msg.is_bigendian or msg.step!=1280:
            raise RuntimeError('Unexpected depth stream')
        depth=np.frombuffer(msg.data,dtype='<u2').reshape((480,640)).astype(np.float32)
        depth *= .001
        self.depth=forward_clearance.depth_check(depth,self.intrinsics)
        self.seen('depth',stamp(msg))
        self.proximity(self.depth)

    def proximity(self,report):
        if self.monitoring and report and report['stand_issue']:
            # The read-only container has no driver or serial device. Finish
            # collecting timing evidence there, but never pass a failed check.
            if self.powered:
                raise RuntimeError('Stand clearance lost. '+str(report))
            self.clearance_faults.setdefault(report['stand_issue'],report)

    def state(self,msg):
        self.seen('state',stamp(msg))
        state=(msg.vehicle_state,msg.control_mode,msg.motion_mode,msg.error_code)
        if self.status!=state:
            log('wheel_mode',status=state,battery_v=msg.battery_voltage)
        if state!=(0,1,0,0) and (self.status==(0,1,0,0) or self.checking or state!=(0,0,0,0)):
            raise RuntimeError('Unexpected controller status '+str(state))
        self.status=state

    def motion(self,msg):
        self.seen('odom',stamp(msg))
        v=msg.twist.twist
        values=(v.linear.x,v.linear.y,v.angular.z)
        if (msg.header.frame_id!='odom' or msg.child_frame_id!='base_link'
                or not all(math.isfinite(a) for a in values)
                or not -.003<=values[0]<=.065 or abs(values[1])>.005 or abs(values[2])>.12):
            raise RuntimeError('Unexpected motion '+str(values))
        self.odom.append((stamp(msg),*values))
        if self.t0 is None and any(values):
            raise RuntimeError('Motion before pulse')

    def encoder(self,msg,meta):
        ts=meta['source_timestamp']
        self.seen('encoder',ts)
        pair=tuple(msg.data)
        if len(pair)!=2:
            raise RuntimeError('Invalid wheel counter shape')
        if self.t0 is None and self.wheels and self.wheels[-1][1:]!=pair:
            raise RuntimeError('Wheel movement before pulse')
        self.wheels.append((ts,*pair))

    def track(self,topic):
        def receive(msg,info):
            ts=info['source_timestamp']
            self.seen(topic,ts)
            x=msg.linear.x
            if (not 0<=x<=SPEED+.000001 or
                    any((msg.linear.y,msg.linear.z,msg.angular.x,msg.angular.y,msg.angular.z))):
                raise RuntimeError('Unexpected velocity on '+topic)
            if x:
                if self.t0 is None or ts<self.t0 or ts>self.t0+400_000_000:
                    raise RuntimeError('Velocity outside one-shot window')
                self.routed.add(topic)
                if topic=='/cmd_vel_safe':
                    if self.first_zero is not None:
                        raise RuntimeError('Guard tried to restart')
                    self.effort.append((ts,x))
            elif topic=='/cmd_vel_safe' and self.effort and self.first_zero is None:
                self.first_zero=ts
                self.finish_pulse()
        return receive

    def current(self):
        self.supervise()
        now=time.time_ns()
        keys=['scan','depth','info','cloud','local_stop','/cmd_vel_safe']
        if self.cap is not None:
            keys.append('cap_50')
        missing=[s for s in keys if not 0<=now-self.last.get(s,0)<250_000_000]
        if self.base:
            missing += [s for s in ('odom','encoder') if not 0<=now-self.last.get(s,0)<100_000_000]
            if self.status!=(0,1,0,0) or not 0<=now-self.last.get('state',0)<750_000_000:
                missing.append('controller mode')
        if missing or not self.inputs.fresh():
            raise RuntimeError('Missing or stale '+str(missing)+' '+str(self.inputs.status()))
        for report in (self.laser,self.depth):
            if report is None:
                raise RuntimeError('Stand clearance unavailable '+str(report))
            self.proximity(report)
        if time.monotonic()>=self.next_route:
            self.next_route=time.monotonic()+.1
            issues=route(self.node,driver=bool(self.base))
            if self.base:
                for t in ('/odom','/limo_status','/stand/wheels'):
                    if [v.node_name for v in self.node.get_publishers_info_by_topic(t)]!=['limo_base']:
                        issues[t]='base ownership'
            if issues:
                raise RuntimeError('Command route changed '+str(issues))

    def finish_pulse(self):
        if self.t0 is not None and self.stopped_at is None:
            self.stopped_at=time.time_ns()
            self.zero.publish(Twist())

    def supervise(self):
        heartbeat=(ROOT/'heartbeat').stat().st_mtime_ns
        if ((ROOT/mission_stop.STOP).exists() or self.local_latched or self.remote_latched
                or not 0<=time.time_ns()-heartbeat<250_000_000):
            raise RuntimeError('Stop requested or terminal heartbeat lost')

    def publish(self):
        if self.stop_now:
            return
        self.supervise()
        if self.checking:
            self.current()
        elif self.monitoring and (not self.inputs.fresh() or
                time.time_ns()-self.last.get('local_stop',0)>=250_000_000):
            raise RuntimeError('Lost sensor or panel during takeover')
        if self.cap is not None:
            self.limit.publish(UInt16(data=50))
            velocity=Twist()
            if self.t0 is not None and self.stopped_at is None:
                if time.monotonic()>=self.cutoff:
                    self.finish_pulse()
                elif self.powered and self.base and self.checking:
                    velocity.linear.x=SPEED
            self.zero.publish(velocity)

    def stable(self,seconds):
        self.monitoring=True
        self.checking=True
        self.current()
        until=time.monotonic()+seconds
        self.wait(lambda:time.monotonic()>=until,seconds+1,'continuous stand observations')
        self.current()

    def run(self):
        # Finish collection of startup objects before the bounded camera /
        # control interval. Newly allocated cycles are still collected.
        gc.collect()
        gc.freeze()
        self.start_services(stand=True)
        self.wait(lambda:self.inputs.fresh() and min(self.counts[t] for t in
                  ('scan','depth','cloud','info','local_stop','/cmd_vel_safe'))>=8
                  and not route(self.node),12,'real sensor and guard startup')
        log('wheel_clearance',laser=self.laser,depth=self.depth,mode='stand only')
        self.stable(.6)
        if not self.confirm_settings():
            raise RuntimeError('Inactive collision monitor')
        if self.powered:
            self.control(b'A')
            self.current()
            self.launch_driver()
        self.cap=50
        self.checking=False
        self.wait(lambda: self.counts['cap_50']>=5 and min(self.counts[t] for t in VOICES)>=4,
                  1.5,'zero commands through the safety stack')
        self.stable(.5)
        if not self.confirm_settings():
            raise RuntimeError('Monitor lost before test')
        self.current()
        log('wheel_link',laser=self.laser,depth=self.depth,inputs=self.inputs.status(),
            driver=self.powered,monitor='active',watchdog_s=.5,cap_mm_s=50)
        if self.powered:
            self.control(b'G')
            self.current()
            self.pulse()
        else:
            self.stable(1.)
            log('wheel_timing',peak_ms=self.peak_ms,counts=self.counts,motor_access=False)
            if self.clearance_faults:
                log('wheel_blocked',faults=self.clearance_faults)
            else:
                log('wheel_check_passed',motor_access=False,counts=self.counts)
        self.checking=False
        self.finish_pulse()
        self.monitoring=False
        self.control(b'P')

    def launch_driver(self):
        approved=json.loads((ROOT/'approval.json').read_text())
        if (approved.get('unit')!='LM-003520' or approved.get('approved') is not True
                or not 0<=time.time_ns()-approved['stamp_ns']<2_000_000_000
                or hashlib.sha256(DRIVER.read_bytes()).hexdigest()!=approved['driver_sha256']):
            raise RuntimeError('No fresh verified stand approval')
        _,base=commands('ttyTHS0','/course/guard.yaml')
        base[0]=str(DRIVER)
        self.checking=False
        log('wheel_driver_start',unit=approved['unit'],binary=approved['driver_sha256'])
        self.supervise()
        self.base=subprocess.Popen(base,env=dict(os.environ,LIMO_WHEEL_STAND='LM-003520'))
        self.children.append(self.base)
        self.wait(lambda:self.status==(0,1,0,0) and len(self.odom)>=60 and
                  len(self.wheels)>=60 and not route(self.node,True),6,'controller takeover and idle feedback')
        self.stable(.6)

    def pulse(self):
        baseline=self.wheels[-1][1:]
        self.t0=time.time_ns()
        self.cutoff=time.monotonic()+PULSE
        self.publish()
        self.wait(lambda:time.monotonic()>=self.cutoff,.5,'single wheel pulse')
        self.finish_pulse()
        self.stable(1.2)
        stop=self.first_zero
        samples=[row for row in self.odom if row[0]>=self.t0]
        counters=[row for row in self.wheels if row[0]>=self.t0]
        log('wheel_trace',start_ns=self.t0,zero_request_ns=self.stopped_at,guard_positive=self.effort,
            guard_zero_ns=stop,baseline=baseline,odom=samples,counters=counters)
        if (not stop or set(VOICES)!=self.routed or not samples or not counters or
                len(self.effort)<4 or not 200_000_000<=stop-self.effort[0][0]<=400_000_000 or
                max(t[1] for t in samples)<.005 or
                any(not any(t[i]!=baseline[i-1] for t in counters) for i in [1,2])):
            raise RuntimeError('Missing forward velocity or encoder response. No retry.')
        still=[row for row in samples if row[0]>=stop+500_000_000]
        quiet=[row for row in counters if row[0]>=stop+500_000_000]
        if (len(still)<20 or len(quiet)<20 or any(any(r[1:]) for r in still) or
                len(set(r[1:] for r in quiet))!=1 or any(b[0]-a[0]>100_000_000
                for rows in (samples,counters) for a,b in zip(rows,rows[1:]))):
            raise RuntimeError('Wheel stop or continuous feedback unconfirmed')
        last_change=max([stop]+[r[0] for r in samples if any(r[1:])]+
                        [b[0] for a,b in zip(counters,counters[1:]) if a[1:]!=b[1:]])
        log('wheel_result',peak_m_s=max(t[1] for t in samples),stop_observed=True,
            last_activity_after_guard_zero_ms=round((last_change-stop)/1e6,1),
            stationary_samples=len(still),command_loss_measured=False,floor_motion_verified=False)

    def halt(self):
        self.stop_now=True
        self.monitoring=self.checking=False
        self.finish_pulse()
        self.stop_requested=self.stopping_panel=True
        self.stop.publish(Bool(data=True))
        self.zero.publish(Twist())
        self.limit.publish(UInt16(data=0))
    def close(self):
        try:
            self.halt()
            if not self.base:
                return
            end=time.monotonic()+1.
            while time.monotonic()<end:
                self.stop.publish(Bool(data=True))
                try:
                    rclpy.spin_once(self.node,timeout_sec=.02)
                except Exception as exc:
                    log('wheel_shutdown_fault',fault=str(exc))
                    raise
            if self.base.poll() is None:
                self.base.send_signal(signal.SIGINT)
                self.base.wait(timeout=4)
            log('wheel_driver_closed',code=self.base.returncode,last_odometry=list(self.odom)[-3:],
                last_counters=list(self.wheels)[-3:])
            if self.base.returncode or not self.odom or not self.wheels or any(self.odom[-1][1:]):
                raise RuntimeError('Clean driver stop unconfirmed')
        finally:
            super().close()


def main():
    powered=sys.argv[1:]==['wheel-test']
    if (sys.argv[1:] not in (['wheel-test'],['wheel-check']) or not Path('/.dockerenv').exists()
            or os.getuid()==0 or os.listdir('/sys/class/net')!=['lo'] or os.getenv('ROS_DOMAIN_ID')!='95'
            or os.getenv('LIMO_STOP_SOURCE')!=NODE or Path('/dev/ttyTHS0').is_char_device()!=powered
            or DRIVER.is_file()!=powered):
        raise RuntimeError('Incorrect stand container or devices')
    rclpy.init(args=[],signal_handler_options=SignalHandlerOptions.NO)
    node=rclpy.create_node(MISSION)
    feeds=Inputs(node,stationary_feedback=not powered)
    try:
        with socket.socket(socket.AF_UNIX) as control:
            control.settimeout(.18)
            job=Stand(node,feeds,control,powered)
            try:
                job.run()
            except BaseException as exc:
                job.halt()
                log('wheel_fault',detail=repr(exc),counts=job.counts,laser=job.laser,depth=job.depth,
                    inputs=feeds.status(),peak_ms=job.peak_ms)
                raise
            finally:
                job.close()
            if job.clearance_faults:
                raise SystemExit(2)
    finally:
        feeds.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__=='__main__':
    main()
