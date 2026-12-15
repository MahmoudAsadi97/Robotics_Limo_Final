"""One operator-attended, wheels-clear stand check. Never a floor mission."""
from contextlib import ExitStack
from http.server import ThreadingHTTPServer
import hashlib
import json
import os
from pathlib import Path
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import termios
import threading
import time

import chassis_feedback
import course_export
import hallway as h
import link_check
from live import check_overlay, log, read_chassis
from live_drive import terminal
import mission_stop
import robot_profile
import sensor_tf

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[1]
BASE=Path('/home/student/limo-stand.tCPlkV3z/limo_stand_base')
DIGEST='7490eb74601e65fb280ff817f4e6105a1c881c849805604133c167e2b57df636'


def confirm():
    terminal()
    termios.tcflush(0,termios.TCIFLUSH)
    print('LM-003520 • SUPPORTED WHEELS ONLY • no floor use. Wall cable disconnected.\n'
          'All wheels must be clear of the stand and all people clear of the wheels.\n'
          'One 0.05 m/s forward wheel request for 0.32 s, driver ceiling 0.40 s.\n'
          'Stay beside the robot. Touch its screen or press Ctrl+C to cancel. No retry.\n'
          'Do you approve this specific physical robot test, and are you physically present and ready to supervise it?\n'
          'With the chassis secured and all four wheels clear, type WHEELS CLEAR within 45 s.',flush=True)
    if not select.select([0],[],[],45.)[0] or sys.stdin.readline().strip()!='WHEELS CLEAR':
        raise RuntimeError('No stand approval. Driver closed.')
    terminal()
    log('stand_approval',unit='LM-003520',forward_m_s=.05,request_s=.32,
        ceiling_s=.4,stand_only=True,time_ns=time.time_ns())
    return time.monotonic()+65


def check_passive(unit,folder):
    read_chassis(unit,folder)
    states=[]
    for line in (folder/'feedback.jsonl').read_text().splitlines():
        _,key,data=json.loads(line)
        if key==0x211:
            msg=bytes.fromhex(data)
            if len(msg)!=8 or msg[:2]!=bytes(2) or msg[4:7]!=bytes(3):
                raise RuntimeError('Controller must be healthy in idle mode before takeover')
            states.append(data)
    if len(states)<8:
        raise RuntimeError('Insufficient passive controller evidence')
    log('passive_controller',reports=len(states),last=states[-1])


def verify_serials(unit,lines):
    profile=sensor_tf.profile(unit['label'])
    for item in ('Serial: '+profile['lidar_serial'],'Serial number: '+profile['camera_serial']):
        if not any(row.endswith(item) for row in lines):
            raise RuntimeError('Hardware serial not verified '+item)


def runtime(unit,controls,overlay,powered):
    touch=robot_profile.touch_env(unit)
    name=os.environ['LIMO_PROJECT']+'-stand'
    argv=['docker','run','--name',name,'--label','limo.wheel_session='+os.environ['LIMO_PROJECT'],
          '--init','--rm','--pull','never','--runtime','runc','--network','none','--ipc','private',
          '--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
          '--user',f'{os.getuid()}:{os.getgid()}','--group-add',touch['LIMO_TOUCH_GID'],
          '--device',touch['LIMO_TOUCH']+':/dev/limo-touch:r',
          '--cpus','4','--pids-limit','390','--memory','1900m',
          '--tmpfs','/tmp:rw,noexec,nosuid,nodev,size=96m']
    mounts=[(HERE,'/project/testing/integration'),(PROJECT/'testing/replay','/project/testing/replay'),
            (PROJECT/'PROJECT_RECOVERY/config/safety.example.json','/project/PROJECT_RECOVERY/config/safety.example.json'),
            (controls,'/supervisor'),(overlay,'/course')]
    if powered:
        if hashlib.sha256(BASE.read_bytes()).hexdigest()!=DIGEST:
            raise RuntimeError('Stand binary mismatch')
        port=Path(unit['base'])
        argv.extend(['--group-add',str(port.stat().st_gid),'--device',f'{port}:{port}:rw'])
        mounts.append((BASE,'/stand/limo_stand_base'))
    for src,dst in mounts:
        argv.extend(['--mount',f'type=bind,src={src},dst={dst},readonly'])
    for item in ('HOME=/tmp','ROS_LOG_DIR=/tmp/roslog','PYTHONDONTWRITEBYTECODE=1',
            'OPENBLAS_NUM_THREADS=1','ROS_DOMAIN_ID=95','ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST',
            'LIMO_STOP_SOURCE=limo_touch_stop','LIMO_STAND_PANEL=1','FASTDDS_BUILTIN_TRANSPORTS=UDPv4'):
        argv.extend(['--env',item])
    return argv+['--entrypoint','/usr/bin/timeout',unit['image'],'-s','INT','-k','5','60',
        '/bin/bash','-ec','source /opt/ros/jazzy/setup.bash; source /opt/limo_ws/install/local_setup.bash; '
        'source /course/install/local_setup.bash; exec python3 -Bu /project/testing/integration/wheel_runtime.py '
        +('wheel-test' if powered else 'wheel-check')]


def session(board,stack,unit,overlay,deadline):
    powered=deadline is not None
    root=board.controls
    (root/'sensor_unit').write_text(sensor_tf.checked_unit(unit['label']))
    servers={n:link_check.listen(stack,root,n) for n in ('telemetry','feedback','request')}
    outputs=[]
    def forward(topic,msg):
        target=next(iter(outputs),None)
        if target is not None:
            header,body=course_export.packet(topic,msg)
            target.sendall(header)
            if len(body):
                target.sendall(body)
    def depth(image,info):
        forward(h.INFO,info)
        forward(h.DEPTH,image)
    board.scan_sink=lambda m:forward('/scan',m)
    board.depth_sink=depth
    processes,source=h.open_sensors(board,stack)
    h.thread(h.guarded,board,'Telemetry',h.relay,source)
    stack.callback(board.closed.set)
    done=threading.Event()
    ready=threading.Event()
    errors=[]
    def watch():
        while not done.is_set():
            try:
                if powered:
                    terminal()
                    if time.monotonic()>=deadline:
                        raise TimeoutError('Stand approval expired')
                if (board.closed.is_set() or board.errors or (root/mission_stop.STOP).exists()
                        or any(p.poll() is not None for p in processes.values())):
                    raise RuntimeError('Supervisor stopped or sensor failed '+str(board.errors))
                (root/'heartbeat').touch()
                ready.set()
            except Exception as exc:
                errors.append(str(exc))
                (root/mission_stop.STOP).touch()
                break
            done.wait(.025)
    watcher=h.thread(watch)
    child=worker=None
    stop_uart=threading.Event()
    def feedback(uart):
        try:
            link_check.feedback(unit,board.folder/'feedback.jsonl',uart,stop_uart)
        except Exception as exc:
            errors.append(str(exc))
            (root/mission_stop.STOP).touch()
    try:
        if not ready.wait(1.) or chassis_feedback.preflight()!=unit:
            raise RuntimeError('Chassis changed or supervisor unavailable '+str(errors))
        child=subprocess.Popen(runtime(unit,root,overlay,powered),start_new_session=True)
        def accept(key):
            return link_check.accept(stack,servers[key],child)
        sensor=accept('telemetry')
        if not powered:
            worker=h.thread(feedback,accept('feedback'))
        control=accept('request')
        outputs.append(sensor)
        control.settimeout(.1)
        for key in ((b'A',b'G',b'P') if powered else (b'P',)):
            while not errors and child.poll() is None:
                try:
                    code=control.recv(1)
                    break
                except socket.timeout:
                    continue
            else:
                raise RuntimeError('Stand session interrupted '+str(errors))
            if key!=code or errors or (root/mission_stop.STOP).exists():
                raise RuntimeError('Stand session ended at '+key.decode()+'. Check wheel_fault.')
            if key==b'P':
                outputs.clear()
                stop_uart.set()
                if worker:
                    worker.join(1)
                    if worker.is_alive() or errors:
                        raise RuntimeError('Stationary feedback release failed '+str(errors))
            else:
                terminal()
                if time.monotonic()>=deadline:
                    raise RuntimeError('Stand approval expired')
                if key==b'A':
                    evidence=Path(os.environ['LIMO_CAPTURE_LOG']).read_text().splitlines()
                    verify_serials(unit,evidence)
                    if subprocess.run(['fuser',unit['base']],capture_output=True,timeout=1).returncode!=1:
                        raise RuntimeError('Unexpected controller owner before takeover')
                    (root/'approval.json').write_text(json.dumps(dict(unit=unit['label'],approved=True,
                        stamp_ns=time.time_ns(),driver_sha256=DIGEST)))
                    board.live=dict(phase='Stand driver startup',issues=[],stand=True,powered=powered)
                else:
                    evidence=Path(os.environ['LIMO_CAPTURE_LOG']).read_text()
                    if any(s in evidence for s in ('Stand permanently stopped:', 'Incomplete serial frame',
                            'Invalid frame! Check sum failed!', 'Robot to stop due to invalid source')):
                        raise RuntimeError('Driver or safety system not ready')
                    log('stand_pulse_authorized',one_shot=True)
                    board.live=dict(phase='Stand pulse and stop check',issues=[],stand=True,powered=powered)
            if errors or (root/mission_stop.STOP).exists():
                raise RuntimeError('Session stopped before acknowledgement')
            control.sendall(key)
        code=child.wait(timeout=12)
        if code==2 and not powered and not errors and '"event": "wheel_blocked"' in Path(
                os.environ['LIMO_CAPTURE_LOG']).read_text():
            return False
        if code!=0 or errors:
            raise RuntimeError('Stand shutdown failed '+str(errors))
        return True
    finally:
        (root/mission_stop.STOP).touch(exist_ok=True)
        done.set()
        watcher.join(1)
        outputs.clear()
        stop_uart.set()
        if worker:
            worker.join(1)
        if child and child.poll() is None:
            try:
                child.wait(timeout=7.)
            except subprocess.TimeoutExpired:
                h.stop(child,signal.SIGINT)
        board.closed.set()
        h.stop(processes['Telemetry'],signal.SIGTERM)
        if errors:
            log('wheel_host_fault',details=errors)


def run(action,port):
    if (action not in ('wheel-check','wheel-test') or not 1024<=port<=65535
            or os.getuid()==0 or not os.getenv('LIMO_PROJECT')):
        raise RuntimeError('Use the managed wheel session')
    unit=chassis_feedback.preflight()
    robot_profile.physical_config(unit)
    robot_profile.touch_env(unit)
    overlay=check_overlay()
    h.preflight(unit['host'])
    if shutil.disk_usage(Path.home()).free < 256*1024**2:
        raise RuntimeError('Insufficient space for safety log')
    powered=action=='wheel-test'
    if powered and (not BASE.is_file() or hashlib.sha256(BASE.read_bytes()).hexdigest()!=DIGEST):
        raise RuntimeError('No verified stand-specific build')
    deadline=confirm() if powered else None
    folder=Path(tempfile.mkdtemp(prefix='wheel-',dir=Path.home()/'.local/state/limo-nav'))
    print('Local session:',folder,flush=True)
    os.environ['LIMO_SENSOR_SECONDS']='95'
    os.environ['LIMO_STAND_FEED']='1'
    board=h.Board('hallway','wheel check',95,folder)
    board.worker='Stand camera'
    board.stop_enabled=True
    board.live=dict(phase='Wheels clear · sensor check',issues=[],stand=True,powered=powered)
    with ExitStack() as stack:
        board.controls=Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='limo-stand-')))
        http=stack.enter_context(ThreadingHTTPServer(('127.0.0.1',port),h.Handler))
        http.board=board
        h.thread(http.serve_forever)
        stack.callback(http.shutdown)
        print(f'Stand dashboard http://127.0.0.1:{port}/',flush=True)
        if powered:
            check_passive(unit,folder)
        result=session(board,stack,unit,overlay,deadline)
    if chassis_feedback.preflight()!=unit or not json.loads((folder/'release.json').read_text())['passed']:
        raise RuntimeError('Hardware release check failed')
    lines=Path(os.environ['LIMO_CAPTURE_LOG']).read_text().splitlines()
    verify_serials(unit,lines)
    if powered:
        latches=[row for row in lines if 'Stand permanently stopped:' in row]
        if len(latches)!=1 or 'Stand permanently stopped: zero after start' not in latches[0]:
            raise RuntimeError('Normal wheel stop unconfirmed '+str(latches))
    for row in lines:
        if any(f in row for f in ('Traceback (most recent call last)','Failed to get "',
                'Incomplete serial frame','Invalid frame! Check sum failed!',
                'Robot to stop due to invalid source','process has died','wheel_shutdown_fault')):
            raise RuntimeError('Stand data fault '+row)
    log('wheel_session_closed',devices_released=True,powered=powered,checks_passed=result,
        mission_authorized=False)
    if not result:
        raise SystemExit(2)


if __name__=='__main__':
    def cancel(*unused):
        for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP,signal.SIGTSTP):
            signal.signal(sig,signal.SIG_IGN)
        raise KeyboardInterrupt
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP,signal.SIGTSTP):
        signal.signal(sig,cancel)
    try:
        run(sys.argv[1],int(sys.argv[2]))
    except KeyboardInterrupt:
        log('wheel_cancelled',retry=False)
        sys.exit(130)
    except Exception as exc:
        log('wheel_failure',error=str(exc),retry=False)
        raise
