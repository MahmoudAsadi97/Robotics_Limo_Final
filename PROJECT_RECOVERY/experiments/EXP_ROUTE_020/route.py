"""Private ROS transport test against an anonymous PTY. Never accepts an external device path."""
import hashlib
import json
import os
from pathlib import Path
import pty
import signal
import stat
import subprocess
import sys
import time

import rclpy
from geometry_msgs.msg import Twist, TwistStamped
from limo_msgs.msg import LimoStatus
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan
from std_srvs.srv import Trigger
import fixture015 as prior
import original

DRIVER = Path('/opt/limo_ws/install/lib/limo_base/limo_base')
ALIAS = Path('/dev/fixture/tty_replay')
FINAL = '/fixture/private_base_twist'
PINS = {DRIVER: '8095ac10c0b140f029c86d79094b41d31aa84771e72c702dba1df4567ca0cf5e',
        Path('/scans.json'): original.INPUTS[Path('/scans.json')],
        Path('/opt/limo_ws/src/limo_ros2/limo_base/src/limo_driver.cpp'):'0b23bfbb368356f55150a9cbb1b2a80ae28ea925b979f3c5e9bd5a0b6b11d8ed'}
# Expected packets are literal oracles, independently decoded from the installed protocol.
# 0x55, length 0x0e, big-endian ID, 8 payload bytes, count byte, payload sum modulo 256.
CONFIG = bytes.fromhex('55 0e 04 21 01 00 00 00 00 00 00 00 00 01')
MOTION = bytes.fromhex('55 0e 01 11 00 64 ff ce 00 00 00 00 00 31')  # .100 m/s, -.050 rad/s
ZERO = bytes.fromhex('55 0e 01 11 00 00 00 00 00 00 00 00 00 00')
MODE = bytes.fromhex('55 0e 02 11 00 01 00 78 00 00 00 00 00 79')  # emulator-only status in four-diff mode


class WireOutput:
    def __init__(self, guard):
        self.publisher = guard.create_publisher(Twist, FINAL, 10)
        self.sent = []

    def publish(self, checked):
        # Called synchronously by the prior guard after its stamped checks, including zeros.
        self.sent.append((prior.ns(checked), prior.vector(checked), time.monotonic_ns()))
        self.publisher.publish(checked.twist)


def main():
    out = dict(experiment='EXP_ROUTE_020', physical_access=False, passed=False, cases=[])
    original.INPUTS = PINS
    original.guard()  # inspect device whitelist before creating any pseudoterminal
    if os.path.lexists(ALIAS) or not ALIAS.parent.is_dir() or ALIAS.parent.stat().st_uid != os.getuid():
        raise ValueError('expected empty private PTY-alias directory')
    master, slave = pty.openpty()
    name = Path(os.ttyname(slave)).resolve(strict=True)
    if name.parent != Path('/dev/pts') or not name.name.isdecimal() or not stat.S_ISCHR(name.stat().st_mode):
        raise ValueError('unexpected anonymous PTY')
    ALIAS.symlink_to(name)
    if ALIAS.stat().st_rdev != os.fstat(slave).st_rdev:
        raise ValueError('driver alias does not identify private PTY slave')
    os.set_blocking(master, False)
    out['pty'] = dict(slave=str(name), alias=str(ALIAS), rdev=os.fstat(slave).st_rdev,
                      network_interfaces=os.listdir('/sys/class/net'), runtime='runc', gpu=False)
    out['inputs'] = {str(p):h for p,h in PINS.items()}
    out['sources'] = {p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in
                      ('/route.py','/fixture015.py','/original.py','/scan_interlock.py','/stamped_scan_interlock.py')}
    rclpy.init(); executor=SingleThreadedExecutor(); guard=prior.Guard()
    guard.destroy_publisher(guard.final)
    guard.final=WireOutput(guard)
    fixture=rclpy.create_node('private_serial_bench',start_parameter_services=False)
    executor.add_node(guard);executor.add_node(fixture)
    statuses=[]; outgoing=[]; raw=bytearray(); packets=[]
    fixture.create_subscription(LimoStatus,'/limo_status',statuses.append,10)
    fixture.create_subscription(TwistStamped,prior.TOPICS['to_monitor'],outgoing.append,10)
    scan_pub=fixture.create_publisher(LaserScan,'/scan',qos_profile_sensor_data)
    intents=fixture.create_publisher(TwistStamped,prior.TOPICS['request'],10)
    responses=fixture.create_publisher(TwistStamped,prior.TOPICS['delivered'],10)
    rearm=fixture.create_client(Trigger,'/fixture/rearm')
    row=json.loads(Path('/scans.json').read_bytes())['rows'][0]
    proc=subprocess.Popen([str(DRIVER),'--ros-args','-p','port_name:=fixture/tty_replay','-p','use_mcnamu:=false',
                           '-r','/cmd_vel:='+FINAL], stdout=sys.stderr,stderr=sys.stderr)
    scan_mode='clear'; next_scan=0

    def receive():
        try: data=os.read(master,65536)
        except BlockingIOError: return
        raw.extend(data)
        while len(raw)>=14:
            packet=bytes(raw[:14]); del raw[:14]
            if packet[:2]!=bytes((0x55,14)) or sum(packet[4:12])%256 != packet[13]:
                raise ValueError('malformed serial frame: '+packet.hex())
            packets.append((time.monotonic_ns(),packet))

    def pump(until, label, timeout=2.):
        nonlocal next_scan
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            receive()
            if until(): return
            if proc.poll() is not None: raise RuntimeError(f'driver exited {proc.returncode} during {label}')
            if time.monotonic()>=next_scan:
                scan_pub.publish(original.make_scan(row,fixture.get_clock().now().to_msg(),scan_mode))
                next_scan=time.monotonic()+.04
            executor.spin_once(timeout_sec=.003)
        raise TimeoutError(label)

    def graph():
        return dict(publishers=[p.node_name for p in fixture.get_publishers_info_by_topic(FINAL)],
                    subscribers=[p.node_name for p in fixture.get_subscriptions_info_by_topic(FINAL)])

    def check_case(label, expected, since_frame, since_publish, stamp=None):
        def sent():
            return [s for s in guard.final.sent[since_publish:] if stamp is None or s[0]==stamp]
        pump(lambda: bool(sent()) and any(v==expected and t>=sent()[0][2] for t,v in packets[since_frame:]),label)
        emits=sent(); when,received=next((t,v) for t,v in packets[since_frame:] if v==expected and t>=emits[0][2])
        if expected==ZERO and any(v==MOTION for t,v in packets[since_frame:] if t>=emits[0][2]):
            raise AssertionError('positive bytes followed rejected command')
        out['cases'].append(dict(name=label, checked_stamp_ns=emits[0][0], guard_components=emits[0][1],
                                 guard_publish_monotonic_ns=emits[0][2], observed_monotonic_ns=when, observed_hex=received.hex(), expected_hex=expected.hex()))

    def arm():
        fut=rearm.call_async(Trigger.Request());pump(fut.done,'rearm');assert fut.result().success, fut.result().message

    def positive(label):
        n=fixture.get_clock().now().nanoseconds; start=len(outgoing)
        intents.publish(prior.message(n,(.1,0.,0.,0.,0.,-.05)))
        pump(lambda:any(prior.ns(m)==n for m in outgoing[start:]),'checked intent')
        before, sent_before=len(packets),len(guard.final.sent)
        responses.publish(next(m for m in outgoing[start:] if prior.ns(m)==n))
        check_case(label,MOTION,before,sent_before,n)
        return n

    try:
        pump(lambda:any(v==CONFIG for _,v in packets),'configured mode',5.)
        expected=dict(publishers=['stamped_guard'],subscribers=['limo_base'])
        pump(lambda:graph()==expected and intents.get_subscription_count()==1 and responses.get_subscription_count()==1
                    and rearm.service_is_ready(),'private endpoint discovery',5.)
        for _ in range(3):
            os.write(master,MODE)
            try: pump(lambda:bool(statuses),'emulated mode telemetry',.4);break
            except TimeoutError: pass
        if not statuses or statuses[-1].motion_mode!=0 or statuses[-1].control_mode!=1:
            raise ValueError('bridge did not decode injected four-differential telemetry')
        out.update(graph_initial=graph(), configured_mode_frame=CONFIG.hex(),emulated_status_frame=MODE.hex(),
                   decoded_mode=statuses[-1].motion_mode,decoded_control=statuses[-1].control_mode)
        arm(); n=positive('fresh_checked_forward_and_negative_yaw')
        before,sent_before=len(packets),len(guard.final.sent)
        intents.publish(prior.message(n,(.1,0.,0.,0.,0.,-.05)))
        check_case('replayed_source_writes_zero',ZERO,before,sent_before,n)
        positive('fresh_recovery_writes_motion')
        before,sent_before=len(packets),len(guard.final.sent); scan_mode='all_invalid';next_scan=0
        check_case('invalid_scan_writes_zero',ZERO,before,sent_before)
        out['graph_final']=graph()
        assert out['graph_final']==expected
        assert all(c['observed_hex']==c['expected_hex'] for c in out['cases'])
        out['passed']=True
    except Exception as exc:
        out['error']=type(exc).__name__+': '+str(exc)
    finally:
        out['serial_before_shutdown']=[v.hex() for _,v in packets]
        before=len(packets)
        proc.send_signal(signal.SIGINT)
        try: proc.wait(timeout=2.)
        except subprocess.TimeoutExpired: proc.kill();proc.wait();out['driver_forced_exit']=True
        receive();out['driver_exit']=proc.returncode;out['extra_frames_read_during_shutdown']=[v.hex() for _,v in packets[before:]]
        executor.shutdown();fixture.destroy_node();guard.destroy_node();rclpy.shutdown()
        os.close(slave);os.close(master)
    print(json.dumps(out,indent=2,allow_nan=False))
    return 0 if out['passed'] else 1


if __name__=='__main__':
    sys.exit(main())
