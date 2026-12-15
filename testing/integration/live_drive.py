"""Attended host handoff. Imported only after a fully clear live sensor check."""
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import termios
import time

import chassis_feedback
import mission_stop
import robot_profile


def terminal():
    if not os.isatty(0) or os.tcgetpgrp(0)!=os.getpgrp() or os.getppid()==1:
        raise RuntimeError('Physical supervisor terminal lost or in background')


def runtime(unit,controls,overlay):
    here = Path(__file__).resolve().parent
    root = here.parents[1]
    port = Path(unit['base'])
    name = os.environ['LIMO_PROJECT']+'-physical'
    argv = ['docker','run','--name',name,'--rm','--init','--pull','never','--runtime','runc',
            '--label','limo.physical_session='+os.environ['LIMO_PROJECT'],
            '--network','host','--ipc','private','--read-only','--cap-drop','ALL',
            '--security-opt','no-new-privileges','--user',f'{os.getuid()}:{os.getgid()}',
            '--group-add',str(port.stat().st_gid),'--device',f'{port}:{port}:rw',
            '--cpus','4','--pids-limit','550','--memory','2800m',
            '--tmpfs','/tmp:rw,noexec,nosuid,nodev,size=160m']
    for src,dst in [(here,'/project/testing/integration'),(root/'testing/replay','/project/testing/replay'),
                    (root/'PROJECT_RECOVERY/config','/project/PROJECT_RECOVERY/config'),
                    (controls,'/supervisor'),(overlay,'/course')]:
        argv.extend(['--mount',f'type=bind,src={src},dst={dst},readonly'])
    for item in ('HOME=/tmp','ROS_LOG_DIR=/tmp/roslog','PYTHONDONTWRITEBYTECODE=1',
                 'LIMO_REGISTERED_DEPTH=color','LIMO_ROBOT_LABEL='+unit['label'],'OPENBLAS_NUM_THREADS=1',
                 'LIMO_STOP_SOURCE='+robot_profile.physical_config(unit)['local_stop_node'],
                 'FASTDDS_BUILTIN_TRANSPORTS=UDPv4','ROS_DOMAIN_ID=93','ROS_LOCALHOST_ONLY=1'):
        argv.extend(['--env',item])
    # Allow for service discovery, the 180 s mission and orderly teardown of
    # three children. The independent mission and heartbeat limits stay fixed.
    return argv+['--entrypoint','/usr/bin/timeout',unit['image'],'-s','INT','-k','8','285',
        '/bin/bash','-ec','source /opt/ros/jazzy/setup.bash; source /opt/limo_ws/install/local_setup.bash; '
        'source /course/install/local_setup.bash; exec python3 -Bu /project/testing/integration/live_runtime.py']


def attended_run(board,processes,unit):
    from live import log, check_overlay, faults, set_phase, supervise
    terminal()
    if unit!=robot_profile.require('live'):
        raise RuntimeError('Unit identity changed')
    record=robot_profile.commissioning(unit)
    if not record:
        raise RuntimeError('Missing physical commissioning evidence')
    controls=board.controls
    phase='Awaiting specific terminal approval'
    set_phase(board,phase,[])
    checks=board.forward_checks if board.direction is not None else board.turn_checks
    initial_checks=checks.copy()
    initial_frames=board.search_frames.copy()
    def watch(started=False):
        terminal()
        supervise(board,processes)
        reasons=faults(board,preflight=not started)
        if board.report()['channels'].get('safety',{}).get('stop_sources')!=[record['local_stop_node']]:
            reasons.append('Local stop source changed')
        if any(k!='clear' for k in checks-initial_checks):
            reasons.append('Latched scan veto')
        new_frames=board.search_frames-initial_frames
        if new_frames['over_age_at_publish'] or new_frames['errors']:
            reasons.append('Latched camera processing or freshness fault')
        if reasons:
            raise RuntimeError(', '.join(reasons))
    watch()
    termios.tcflush(0,termios.TCIFLUSH)
    print(f"{unit['label']} — attended physical mission from this stationary pose. "
          f"After graph startup and a 10 s hold, find {board.target}, approach to 0.65 m and attempt return. "
          "Forward travel only. Every turn needs full clearance. A blocked return needs operator handoff. "
          "At most three extra viewpoints, radius 3 m, total 8 m, 180 s. Start at 0.08 m/s, "
          "maximum 0.10 m/s and 0.30 rad/s. Keep people clear, maintain sight and have the independent "
          "stop ready. Dashboard STOP and Ctrl+C cancel. No automatic retry. "
          "Do you approve this specific physical robot test, and are you physically present and ready to supervise it? "
          "Type SUPERVISED RUN within 45 s only if approved and the entire area is clear.",flush=True)
    until=time.monotonic()+45
    while not select.select([0],[],[],.035)[0]:
        watch()
        if time.monotonic()>=until:
            raise TimeoutError('No approval received')
    if sys.stdin.readline().strip()!='SUPERVISED RUN' or time.monotonic()>=until:
        raise RuntimeError('Physical trial declined')
    if chassis_feedback.preflight()!=unit:
        raise RuntimeError('Chassis changed or occupied')
    if (robot_profile.commissioning(unit)!=record
            or record['mount_sha256']!=os.environ.get('LIMO_MOUNT_DIGEST')):
        raise RuntimeError('Commissioning evidence or sensor mount changed during approval')
    watch()
    spec=dict(unit=unit['label'],approved_ns=time.time_ns(),target=board.target,
              stop_node=record['local_stop_node'],approved=True)
    log('attended_approval',**spec)
    (controls/'approval.json').write_text(json.dumps(spec))
    (controls/mission_stop.CAP).write_text('80')
    command=runtime(unit,controls,check_overlay())
    watch()
    board.live=dict(phase='Physical startup',issues=[],active=True)
    child=None
    try:
        child=subprocess.Popen(command,start_new_session=True)
        while child.poll() is None:
            watch(started=True)
            time.sleep(.035)
        if child.returncode==3:
            log('live_returned_without_target',target=board.target)
            return 3
        if child.returncode:
            raise RuntimeError('Physical stack exited '+str(child.returncode)+'. Check physical_fault or mission outcome.')
        log('live_complete',target=board.target)
        return 0
    finally:
        (controls/mission_stop.STOP).touch(exist_ok=True)
        (controls/'heartbeat').unlink(missing_ok=True)
        if child is not None:
            try:
                child.wait(timeout=26)
            except subprocess.TimeoutExpired:
                child.send_signal(signal.SIGINT)
                child.wait(timeout=15)
            log('physical_session_closed',returncode=child.returncode,automatic_retry=False)
