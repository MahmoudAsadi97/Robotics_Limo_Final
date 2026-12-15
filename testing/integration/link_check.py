"""LM-003520 stationary safety communication. Host owns all serial reads."""
from contextlib import ExitStack
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

import chassis_feedback
import course_bridge_host as bridge
import hallway as h
import mission_stop
import robot_profile
import sensor_tf
from live import check_overlay, log
from tf_check import drain


def dashboard(port, key):
    # Exercise the session's actual loopback handlers. No external URL or target.
    endpoint, body, expected = {
        b'L': ('/speed','50',200), b'H': ('/speed','80',200),
        b'S': ('/stop','',200), b'R': ('/speed','50',409),
    }[key]
    client = HTTPConnection('127.0.0.1',port,timeout=1.)
    try:
        client.request('POST',endpoint,body,{'X-Limo':'viewer'})
        reply=client.getresponse()
        data=json.loads(reply.read())
        log('dashboard_check',path=endpoint,response=reply.status,body=data)
        if expected != reply.status:
            raise RuntimeError('Unexpected dashboard response')
    finally:
        client.close()


def stream(sock, destination, stop):
    while not stop.is_set():
        header=bridge.receive(sock,8)
        size,n=bridge.PREFIX.unpack(header)
        if not 0<size<=bridge.MAX_HEADER or not 0<=n<=bridge.MAX_BODY:
            raise ValueError('Malformed sensor packet')
        fields=bridge.receive(sock,size)
        payload=bridge.receive(sock,n)
        if destination and json.loads(fields)['topic'] in (bridge.SCAN,bridge.DEPTH,bridge.INFO):
            target=destination[0]
            target.sendall(header+fields)
            if n:
                target.sendall(payload)


def feedback(unit,path,uart,done):
    def forward(code,body):
        if code in (0x221,0x211,0x311):
            uart.sendall(struct.pack('!QH8s',time.time_ns(),code,body))
    with path.open('x') as raw:
        result=chassis_feedback.capture(Path(unit['base']),60.,raw,forward,done)
    log('link_wheels',**result)
    if (not done.is_set() or not result['feedback_complete'] or result['counts'].get('invalid')
            or not result['stationary_velocity'] or not result['wheel_counters_constant']
            or result['max_motion_gap_s']>.25 or result['error_codes']!=[0]
            or result['motion_modes']!=[0]):
        raise RuntimeError('Stationary chassis telemetry failed')


def listen(stack,folder,name):
    channel=stack.enter_context(socket.socket(socket.AF_UNIX))
    channel.bind(str(folder/name))
    channel.listen(1)
    channel.settimeout(.3)
    return channel


def accept(stack,server,child):
    until=time.monotonic()+27
    while True:
        try:
            sock=stack.enter_context(server.accept()[0])
            break
        except socket.timeout:
            if child.poll() is not None or time.monotonic()>until:
                raise RuntimeError('Safety process unavailable. Check link_diagnostic.')
    if struct.unpack('3i',sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=os.getuid():
        raise RuntimeError('Unexpected container peer')
    sock.settimeout(.3)
    return sock


def verify(board,stack,unit):
    root=board.controls
    (root/'sensor_unit').write_text(sensor_tf.checked_unit(unit['label']))
    (root/mission_stop.CAP).write_text('50')
    board.stop_enabled=True
    http=stack.enter_context(ThreadingHTTPServer(('127.0.0.1',0),h.Handler))
    http.board=board
    h.thread(http.serve_forever)
    stack.callback(http.shutdown)
    servers=[listen(stack,root,n) for n in ('telemetry','feedback','request')]
    processes,source=h.open_sensors(board,stack)
    done=threading.Event()
    failures=[]
    targets=[]
    def record(fn,*args):
        try:
            fn(*args)
        except Exception as exc:
            failures.append(repr(exc))
    reader=h.thread(record,stream,source,targets,done)
    worker=child=discard=None
    try:
        child=subprocess.Popen(['bash',str(h.HERE/'compose_service.sh'),'safety-link',
                    os.environ['LIMO_PROJECT']+'-link'],start_new_session=True,
                    env=dict(os.environ,LIMO_LINK=str(root),**robot_profile.touch_env(unit)))
        sensor,uart,requests=[accept(stack,s,child) for s in servers]
        worker=h.thread(record,feedback,unit,board.folder/'feedback.jsonl',uart,done)
        targets.append(sensor)
        end=time.monotonic()+40.
        for key in (b'L',b'H',b'S',b'R',b'P'):
            while True:
                if failures or child.poll() is not None or any(p.poll() is not None for p in processes.values()):
                    raise RuntimeError(f'Stationary worker exited. {failures} container={child.poll()}')
                if time.monotonic()>end:
                    raise TimeoutError('No safety result at '+key.decode())
                (root/'heartbeat').touch()
                try:
                    code=requests.recv(1)
                except socket.timeout:
                    continue
                if code!=key:
                    raise ValueError(f'Safety sequence interrupted at {key!r}, received {code!r}')
                if key!=b'P':
                    dashboard(http.server_port,key)
                else:
                    # Stop both transmitters before permitting the ROS side to close.
                    done.set()
                    worker.join(1)
                    reader.join(1)
                    if failures or worker.is_alive() or reader.is_alive():
                        raise RuntimeError('Input bridge failure '+str(failures))
                    # ROS teardown can exceed the camera writer's one-second
                    # deadline. Keep draining immediately after forwarding ends.
                    discard=h.thread(drain,source)
                requests.sendall(key)
                break
        if child.wait(timeout=14)!=0:
            raise RuntimeError('Safety process teardown failed')
    finally:
        done.set()
        if worker:
            worker.join(1)
        reader.join(1)
        if discard is None and not reader.is_alive():
            discard=h.thread(drain,source)
        if child and child.poll() is None:
            try:
                child.wait(timeout=6)
            except subprocess.TimeoutExpired:
                h.stop(child,signal.SIGTERM)
        h.stop(processes['Telemetry'],signal.SIGTERM)
        if discard:
            discard.join(2)
        if failures:
            log('link_input_errors',errors=failures)


def run():
    if os.getuid()==0 or not os.getenv('LIMO_PROJECT'):
        raise RuntimeError('Use ./limo.sh safety-check')
    unit=chassis_feedback.preflight()
    check_overlay()
    robot_profile.touch_env(unit)
    os.environ['LIMO_SENSOR_SECONDS']='90'
    folder=Path(tempfile.mkdtemp(prefix='link-',dir=Path.home()/'.local/state/limo-nav'))
    print('Local session:',folder,flush=True)
    log('link_start',unit=unit['label'],motor_access=False,uart='read-only',sensor_domain=94,
        isolated_domain=95,operator_input='onboard touchscreen contact')
    board=h.Board('hallway','black box',90,folder)
    with ExitStack() as stack:
        board.controls=Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='limo-link-')))
        verify(board,stack,unit)
    if chassis_feedback.preflight()!=unit or not json.loads((folder/'release.json').read_text())['passed']:
        raise RuntimeError('Hardware release check failed')
    capture=Path(os.environ['LIMO_CAPTURE_LOG']).read_text().splitlines()
    mounts=sensor_tf.profile(unit['label'])
    for item in ('Serial: '+mounts['lidar_serial'],'Serial number: '+mounts['camera_serial']):
        if not any(row.endswith(item) for row in capture):
            raise RuntimeError('Missing or changed device '+item)
    for row in capture:
        if any(fault in row for fault in ('Traceback (most recent call last)', 'Failed to get "',
                'Robot to stop due to invalid source','process has died')):
            raise RuntimeError('Safety communication fault. '+row)
    log('link_result',communication_verified=True,devices_released=True,
        drive_enabled=False,physical_stop_measured=False)


if __name__=='__main__':
    def cancel(*unused):
        signal.signal(signal.SIGTERM,signal.SIG_IGN)
        raise KeyboardInterrupt
    for sig in (signal.SIGTERM,signal.SIGHUP):
        signal.signal(sig,cancel)
    try:
        run()
    except KeyboardInterrupt:
        log('link_cancelled')
        sys.exit(130)
    except Exception as exc:
        log('link_failure',reason=str(exc))
        raise
