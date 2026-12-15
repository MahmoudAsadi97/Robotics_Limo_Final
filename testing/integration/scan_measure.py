"""Measure the actual YDLIDAR beam gaps on an idle unit. No motion interface."""
from collections import Counter
import json
import math
import os
from pathlib import Path
import runpy
import signal
from statistics import median
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent


def report(event, **fields):
    print(json.dumps(dict(event=event,**fields),allow_nan=False),flush=True)


def describe_rear(view):
    count = view['full_scans']
    if not count:
        return 'Rear visibility unknown. No full circular scans.'
    width = view['median_rear_arc_deg']
    if width is None:
        return 'Rear visibility unknown. No distant returns anywhere in the scans.'
    bands = view['bands']
    hits = ' / '.join(str(bands[name]['three_distant_scans']) for name in ('left','center','right'))
    return (f"Rear visibility · Median rear arc without readings beyond {view['beyond_m']:.2f} m "
            f"{width:.1f}° · Sweeps with at least three distant readings out of {count} "
            f"(left / center / right) {hits}. Unseen space remains unknown.")


def host(variable_grid=False):
    import chassis_feedback
    import robot_profile
    from course_sensors import sensor_lease, stop
    helpers=runpy.run_path(str(HERE.parents[1]/'PROJECT_RECOVERY/experiments/EXP_SCAN_007/host_precheck.py'))
    alias=Path('/dev/ydlidar')
    def inspect():
        unit=robot_profile.require('hallway')
        if chassis_feedback.preflight()!=unit:
            raise RuntimeError('Hardware ownership changed')
        if (helpers['command']('git','branch','--show-current').stdout.strip()!='Mahmoud_Dev' or
                helpers['command']('git','remote','get-url','origin').stdout.strip()!=
                'https://github.com/mahmoud-oscar-tofa/limo_nav.git'):
            raise RuntimeError('Unexpected checkout')
        if helpers['CONTROLLERS'].search(helpers['command']('ps','-eo','comm=').stdout):
            raise RuntimeError('Active robot process. Leave it untouched.')
        identity=helpers['scanner_identity'](alias)
        targets=[Path(identity[k]) for k in ('tty','usb_node')]
        owners=helpers['command']('fuser',*map(str,targets),expected=(0,1))
        if (owners.returncode!=1 or owners.stdout or owners.stderr or
                helpers['conflicting_containers'](targets)):
            raise RuntimeError('Scanner in use or ownership unknown')
        return dict(label=unit['label'],image=unit['image'],scanner=identity['tty'],usb=identity['usb_port'])

    def cancel(*unused):
        raise KeyboardInterrupt
    for sig in (signal.SIGHUP,signal.SIGTERM):
        signal.signal(sig,cancel)
    with sensor_lease():
        identity=inspect()
        report('scanner_ownership',**identity,authorization='standing stationary only',network='none')
        command=['bash',str(HERE/'course_scan.sh'),'scan-check']
        if variable_grid:
            command.append('--variable-grid')
        child=subprocess.Popen(command,start_new_session=True)
        try:
            return child.wait(timeout=45)
        finally:
            stop(child,signal.SIGTERM)
            if identity!=inspect():
                raise RuntimeError('Scanner identity changed during observation')
            report('scanner_released',**identity)


def measure(driver):
    from course_clearance import ScanClearance, LIMITS
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import LaserScan
    if (driver!='/opt/limo_ws/install/lib/ydlidar_ros2_driver/ydlidar_ros2_driver_node'
            or os.getuid()==0 or not Path('/.dockerenv').exists() or os.listdir('/sys/class/net')!=['lo']
            or not Path('/dev/ydlidar').is_char_device() or Path('/dev/ttyTHS0').exists()):
        raise RuntimeError('Expected scanner-only hardware container')
    rclpy.init(args=[])
    node=rclpy.create_node('limo_measure_scan',enable_rosout=False,start_parameter_services=False)
    first=None
    warmup=ScanClearance()
    steady=ScanClearance()
    invalid=Counter()
    bands=Counter()
    sizes=Counter()
    widths=[]
    last=0
    stale=0
    def receive(msg):
        nonlocal first,last,stale
        now=time.monotonic()
        if first is None:
            first=now
        stamp=msg.header.stamp.sec*10**9+msg.header.stamp.nanosec
        if stamp<=last:
            raise RuntimeError('Out-of-order scan')
        last=stamp
        scan={k:getattr(msg,k) for k in ('angle_min','angle_max','angle_increment','range_min','range_max')}
        scan.update(frame_id=msg.header.frame_id,ranges_m=list(msg.ranges))
        initial=now-first<2.
        observer=warmup if initial else steady
        observer.observe(scan,stamp)
        if not observer.latest_gap:
            raise RuntimeError('Invalid native scanner metadata')
        age=(time.time_ns()-stamp)*1e-9
        # The local log keeps each reported range, including the original invalid class.
        report('beam_data',stamp_ns=stamp,startup=initial,age_s=age,
               gaps=observer.latest_gap,**dict(scan,ranges_m=[r if math.isfinite(r) else str(r) for r in msg.ranges]))
        if initial:
            return
        stale+=int(not 0<=age<=LIMITS.max_age_s)
        sizes[len(msg.ranges)]+=1
        width,start,end=observer.latest_gap['front']
        widths.append(width)
        bands[5*round((start+end)/10)] += 1
        for i,r in enumerate(msg.ranges):
            if abs(math.degrees(msg.angle_min+i*msg.angle_increment))>LIMITS.front_half_angle_deg:
                continue
            if math.isfinite(r) and msg.range_min<=r<=msg.range_max:
                key='valid'
            elif not math.isfinite(r):
                key=str(r)
            else:
                key='zero' if r==0 else 'below_min' if r<msg.range_min else 'above_max'
            invalid[key]+=1

    node.create_subscription(LaserScan,'/scan',receive,qos_profile_sensor_data)
    child=subprocess.Popen([driver,'--ros-args','-r','__ns:=/','-r','__node:=ydlidar_ros2_driver_node',
                            '--params-file','/scan.yaml'])
    try:
        until=time.monotonic()+25
        while rclpy.ok() and time.monotonic()<until:
            if child.poll() is not None:
                raise RuntimeError('YDLIDAR driver exited')
            rclpy.spin_once(node,timeout_sec=.15)
            if first is not None and time.monotonic()-first>=12:
                break
        if not widths or time.monotonic()-first<12:
            raise RuntimeError('Incomplete scanner observation')
        result=steady.report(time.time_ns())
        report('steady_scan',startup_scans=warmup.count,scans=steady.count,stale=stale,
               slots_per_scan=dict(sorted(sizes.items())),
               front_gap_min_median_max_deg=[min(widths),median(widths),max(widths)],
               widest_front_center_counts_deg=dict(sorted(bands.items())),front_beams=dict(invalid),
               gap_counts=result['scans_with_gaps'],rear=result['sectors']['rear'],
               rear_visibility=result['rear_visibility'], motion_authorized=False)
        print(describe_rear(result['rear_visibility']), flush=True)
        return 2 if (stale or result['latest_turn_veto'] or any(steady.gaps.values())
                     or any(row['scans_at_stop_range'] for row in steady.sectors.values())) else 0
    finally:
        if child.poll() is None:
            child.send_signal(signal.SIGINT)
            child.wait(timeout=3)
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__=='__main__':
    if sys.argv[1:] in ([],['--variable-grid']):
        sys.exit(host(bool(sys.argv[1:])))
    sys.exit(measure(sys.argv[1]))
