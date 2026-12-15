"""Stationary transform check. Only the LiDAR and RGB-D drivers access devices."""
from contextlib import ExitStack
import json
import math
import os
from pathlib import Path
import signal
import sys
import tempfile
import time
from types import SimpleNamespace

import numpy as np
import hallway as h
import course_bridge_host as bridge
from tf_floor import fit_floor
import sensor_tf


def log(event, **details):
    print(json.dumps(dict(event=event, **details),allow_nan=False),flush=True)


def drain(sock):
    """Keep reading during relay shutdown to avoid blocking sendall."""
    try:
        while sock.recv(256*1024):
            pass
    except OSError:
        pass


def collect(sock,processes):
    sock.settimeout(8)
    latest = {}
    status = {}
    depths, scans, depth_stamps, scan_stamps = [],[],[],[]
    end = time.monotonic()+26.
    while time.monotonic()<end:
        for name,p in processes.items():
            if p.poll() is not None:
                raise RuntimeError(name+' stopped before frame validation')
        size,n = bridge.PREFIX.unpack(bridge.receive(sock,8))
        if not 0<size<=bridge.MAX_HEADER or not 0<=n<=bridge.MAX_BODY:
            raise ValueError('Malformed sensor packet')
        meta = json.loads(bridge.receive(sock,size))
        data = bridge.receive(sock,n)
        if meta['topic']=='tf_status':
            status = meta
            continue
        if meta['topic'] not in bridge.TOPICS:
            continue
        topic,msg = bridge.decode(meta,data)
        ts = h.stamp(msg)
        if not 0<=time.time_ns()-ts<=250_000_000:
            continue
        if topic == bridge.SCAN:
            if msg.header.frame_id != 'laser_link':
                raise ValueError('Unexpected scanner frame')
            if not scans:
                angles = [msg.angle_min,msg.angle_increment]
                log('tf_scan',frame=msg.header.frame_id,angles=angles)
            scans.append(np.asarray(msg.ranges,dtype=float))
            scan_stamps.append(ts)
            if len(depths)>=12 and ts>=depth_stamps[-1]:
                log('tf_validation',**status)
                if (status.get('missing',True) or set(status['latest_ns'])!=set(bridge.TOPICS)
                        or min(status['successes'].values())<8
                        or any(not 0<=time.time_ns()-t<700_000_000 for t in status['latest_ns'].values())):
                    raise RuntimeError('Incomplete acquisition-time sensor transforms')
                return (np.array(depths),np.array(scans),k,depth_stamps,scan_stamps,angles)
            continue
        latest[topic] = msg
        if (topic!=h.RGB or h.DEPTH not in latest or h.INFO not in latest or not scans or
                len(depths)>=12 or (depth_stamps and ts-depth_stamps[-1]<300_000_000)):
            continue
        _,depth,k = h.rgbd(msg,latest[h.DEPTH],latest[h.INFO])
        if not depths:
            log('tf_camera',frame=msg.header.frame_id,k=k,distortion=list(latest[h.INFO].d))
        depths.append(depth)
        depth_stamps.append(h.stamp(latest[h.DEPTH]))
    raise RuntimeError('Missing fresh simultaneous scanner and camera observations')


def run():
    if os.getuid()==0 or not os.getenv('LIMO_PROJECT'):
        raise RuntimeError('Run ./limo.sh tf-check from the robot user account')
    def cancel(*unused):
        raise KeyboardInterrupt
    for sig in (signal.SIGTERM,signal.SIGHUP):
        signal.signal(sig,cancel)
    os.environ.update(LIMO_SENSOR_SECONDS='45')
    os.environ.pop('LIMO_REAL_SENSORS',None)
    unit = h.robot_profile.require('hallway')
    os.environ['LIMO_FRAME_CHECK']=sensor_tf.checked_unit(unit['label'])
    folder = Path(tempfile.mkdtemp(prefix='sensor-tf-',dir=Path.home()/'.local/state/limo-nav'))
    log('tf_session',unit=unit['label'],folder=str(folder),motion_authorized=False)
    board = SimpleNamespace(mode='hallway',folder=folder,live=None)
    with ExitStack() as stack:
        processes,sock = h.open_sensors(board,stack)
        try:
            samples = collect(sock,processes)
        finally:
            reader = h.thread(drain,sock)
            h.stop(processes['Telemetry'],signal.SIGTERM)
            reader.join(2)
    if not json.loads((folder/'release.json').read_text())['passed']:
        raise RuntimeError('Sensor release check failed')
    log('tf_sensors_released',checked=True)
    z,scans,k,dt,st,angles = samples
    np.savez(folder/'depth_scan.npz',z=z,scans=scans,k=k,dt=dt,st=st,angles=angles)
    config = sensor_tf.profile(unit['label'])
    capture = Path(os.environ['LIMO_CAPTURE_LOG']).read_text().splitlines()
    if any('Traceback (most recent call last)' in line for line in capture):
        raise RuntimeError('Sensor process exception. See the combined session log.')
    if (not any(line.endswith('Serial: '+config['lidar_serial']) for line in capture)
            or not any(line.endswith('Serial number: '+config['camera_serial']) for line in capture)):
        raise RuntimeError('Camera or scanner serial differs from the measured pair')
    fits = []
    for frame in z:
        try:
            fits.append(fit_floor(frame,k))
        except ValueError as exc:
            log('floor_unavailable',issue=str(exc))
    if len(fits)<len(z)*.75:
        raise RuntimeError('Insufficient floor observations to check the mount')
    height = float(np.median([r['height_m'] for r in fits]))
    up = np.median([r['up_optical'] for r in fits],axis=0)
    up /= np.linalg.norm(up)
    pose = config['color_optical']
    x,y,zq,w = pose[3:]
    expected = [2*(x*zq-y*w),2*(y*zq+x*w),1-2*(x*x+y*y)]
    tilt = math.degrees(math.acos(np.clip(np.dot(up,expected),-1.,1.)))
    log('optical_floor',fits=len(fits),sample=fits[-1],median_height_m=height,median_up=up.tolist())
    # Repeatability checks only. These tolerances do not certify a mount.
    consistent = abs(height-pose[2])<=.02 and tilt<=2.
    log('tf_result',tf_connected=True,floor_consistent=consistent,
        height_difference_mm=round((height-pose[2])*1000,2),tilt_difference_deg=round(tilt,3),
        absolute_mount_verified=False,motion_authorized=False)
    return 0 if consistent else 2


if __name__=='__main__':
    try:
        sys.exit(run())
    except KeyboardInterrupt:
        log('tf_cancelled')
        sys.exit(130)
    except Exception as exc:
        log('tf_failure',reason=str(exc))
        raise
