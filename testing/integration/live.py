"""One physical session. live-check never imports the driver supervisor."""
from collections import Counter
from contextlib import ExitStack
from http.server import ThreadingHTTPServer
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
from statistics import median
import sys
import tempfile
import time

import chassis_feedback
import hallway as h
import mission_stop
import robot_profile
import directional_clearance
from search_course import target_from_instruction

HERE = Path(__file__).resolve().parent
LIMITS = h.LIMITS
OVERLAY = {
    'guard.yaml':'263985032685125169e7032ec9b95f63d2ef9881a3a4382e8ff8ea905feb10bb',
    'nav2.yaml':'956cff207aa2e5c94214bd9a8a103f20e47d370722f3a67d65aae09f50d8fb32',
    'install/limo_base/lib/limo_base/limo_base':'5d7d0a6e5d3e013ac5949458e2abd803e28d66f37889f8339d266a69aff2fa83',
}


def log(event, **fields):
    print(json.dumps(dict(event=event,**fields),allow_nan=False),flush=True)


def check_overlay():
    root = Path(os.environ['LIMO_STACK'])
    for item,digest in OVERLAY.items():
        if hashlib.sha256((root/item).read_bytes()).hexdigest()!=digest:
            raise RuntimeError('Course overlay changed. Inspect '+item)
    if not (root/'install/local_setup.bash').is_file():
        raise RuntimeError('Course overlay missing')
    return root


def detector_summary(path):
    scores,ranges,elapsed=[],[],[]
    with path.open() as stream:
        for line in stream:
            data=json.loads(line)
            if 'ms' in data:
                elapsed.append(data['ms'])
            if data.get('candidates'):
                best=data['candidates'][0]
                scores.append(best['score'])
                if 'range' in best:
                    ranges.append(best['range'])
    return dict(candidate_frames=len(scores),peak_score=max(scores,default=None),
                median_surface_m=median(ranges) if ranges else None,
                first_inference_ms=elapsed[0] if elapsed else None,
                subsequent_peak_ms=max(elapsed[1:],default=None))


def read_chassis(unit, folder):
    # This descriptor is read-only. No ROS base process or outgoing serial bytes.
    with (folder/'feedback.jsonl').open('x') as out:
        r = chassis_feedback.capture(Path(unit['base']),5.,out)
    log('wheel_feedback',**r)
    if r['control_modes']!=[0] or r['vehicle_states']!=[0]:
        raise RuntimeError('Expected idle chassis before startup. Check control_modes and vehicle_states in wheel_feedback.')
    if (r['motion_modes']!=[0] or r['error_codes']!=[0] or not r['feedback_complete']
            or not r['stationary_velocity'] or not r['wheel_counters_constant']
            or r['counts'].get('invalid') or r['max_motion_gap_s']>LIMITS.max_age_s):
        raise RuntimeError('Invalid or moving chassis feedback. Check wheel_feedback.')


def faults(board, preflight=True, data=None):
    if data is None:
        data = board.report()
    ch = data['channels']
    issues = list(data['errors'].values())
    if board.closed.is_set() or (board.controls/mission_stop.STOP).exists():
        issues.append('STOP requested')
    s = ch.get('scan')
    if not s or s['age']>LIMITS.max_age_s:
        issues.append('LiDAR missing or stale')
    elif board.direction is None and s['turn_issue']:
        issues.append(s['turn_issue'])
    if board.direction is not None:
        pair = ch.get('direction')
        if not pair or pair.get('forward_issue'):
            issues.append(pair['forward_issue'] if pair else 'Waiting for synchronized depth and LiDAR')
        elif not 0 <= pair['age'] < LIMITS.max_age_s:
            issues.append('Stale forward clearance')
    v = ch.get('vision')
    if not v or v['age']>LIMITS.max_age_s:
        issues.append('RGB-D result missing or older than 250 ms')
    elif not v.get('search') or v['search']['error']:
        issues.append('RGB-D processing unavailable')
    info = ch.get('safety')
    if not info or not 0 <= time.time_ns()-info['stamp_ns'] < 600_000_000:
        issues.append('Course telemetry missing or stale')
        return issues
    stop = info['stop']
    if (info['stop_sources']!=[board.stop_node] or stop['asserted'] is not False or stop['latched']
            or not 0 <= time.time_ns()-stop['stamp_ns'] < 250_000_000):
        issues.append('Local /safety/estop heartbeat missing, nonexclusive, stale or asserted')
    if info['missing_tf']:
        issues.append('Missing base_link transforms for '+', '.join(info['missing_tf']))
    mounts=info.get('mounts')
    if os.getenv('LIMO_FRAME_CHECK') and not mounts:
        issues.append('Missing mount report from the sensor relay')
    if mounts and (mounts['missing'] or set(mounts['latest_ns'])!=set(info['sensors'])):
        issues.append('Sensor mount verification incomplete')
    if mounts and preflight and 'limo_base' in mounts['publishers']:
        issues.append('Unexpected chassis broadcaster before handoff')
    if os.getenv('LIMO_LIVE_OBSERVATIONS')=='enabled' and (not mounts
            or mounts.get('absolute_mount_verified') is not True
            or mounts.get('mount_sha256')!=os.environ.get('LIMO_MOUNT_DIGEST')):
        issues.append('Live sensor calibration mismatch')
    if any(len(names)!=1 for names in info['sensors'].values()):
        issues.append('Expected one publisher per physical sensor')
    if preflight and (any(info['drive_sources'].values()) or info['drive_receivers']):
        issues.append('Course graph already in use')
    return issues


def set_phase(board,phase,issues):
    with board.lock:
        board.live = dict(phase=phase,issues=issues)
    log('live_phase',**board.live)


def supervise(board,processes):
    for name,p in processes.items():
        if p.poll() is not None:
            raise RuntimeError(name+' exited '+str(p.returncode))
    if board.closed.is_set() or (board.controls/mission_stop.STOP).exists():
        raise RuntimeError('Operator stop')
    if board.errors:
        raise RuntimeError(str(board.errors))
    if time.monotonic()>=board.until:
        raise TimeoutError('Live session deadline')
    (board.controls/'heartbeat').touch()


def assess(board, processes, unit):
    set_phase(board,'Waiting for fresh camera inference',[])
    # The first request loads the target embeddings. Record cold-start delays
    # separately. Only a fresh result can start the full uninterrupted check.
    while True:
        supervise(board,processes)
        if time.monotonic()-board.started>h.STARTUP_LIMIT:
            raise TimeoutError('Camera or model failed to deliver a fresh result')
        with board.lock:
            vision = board.report()['channels'].get('vision')
            if vision and 0 <= vision['age'] <= LIMITS.max_age_s:
                before = board.search_frames.copy()
                turns = board.turn_checks.copy()
                forward = board.forward_checks.copy()
                direction_counts = board.direction_counts.copy()
                gaps = board.clearance.gaps.copy()
                break
        time.sleep(.01)
    log('inference_ready',first_fresh_age_s=vision['age'],
        warmup_stale_frames=before['over_age_at_publish'],elapsed_s=round(time.monotonic()-board.started,3))
    start = time.monotonic()
    report = start
    counts = Counter()
    clear_since = None
    longest = 0.
    ages = []
    while time.monotonic()-start<10.:
        supervise(board,processes)
        now = time.monotonic()
        data = board.report()
        ch = data['channels']
        if ch.get('vision'):
            ages.append(ch['vision']['age'])
        problems = faults(board, data=data)
        counts.update(problems)
        if problems:
            clear_since = None
        elif clear_since is None:
            clear_since = now
        longest=max(longest,now-clear_since if clear_since is not None else 0.)
        if now>=report:
            diag=ch.get('safety',{})
            scan=ch.get('scan',{})
            log('physical_inputs',issues=problems,stop_sources=diag.get('stop_sources'),
                directional=ch.get('direction'),
                mounts=diag.get('mounts'),
                stop=diag.get('stop'),sensors=diag.get('sensors'),nearest_m=scan.get('nearest'),
                sector=scan.get('nearest_sector'),forward_gap_deg=scan.get('forward_gap'),
                camera_age_s=ch.get('vision',{}).get('age'))
            board.live=dict(phase='Physical sensor check',issues=problems)
            report=now+1.
        time.sleep(.02)
    issues=list(counts)
    with board.lock:
        recent = board.turn_checks-turns
        straight = board.forward_checks-forward
        evidence = board.direction_counts-direction_counts
        filtered = board.search_frames-before
        active_gaps = board.clearance.gaps-gaps
    if not filtered['evaluated'] or filtered['errors'] or filtered['over_age_at_publish']:
        issues.append('Missing, failed or stale inference during the ten-second check')
    if board.direction is not None:
        if not straight or any(k!='clear' for k in straight):
            issues.append('Forward clearance failed during the ten-second check')
    else:
        if not recent or any(k!='clear' for k in recent):
            issues.append('Full turn clearance failed')
        if active_gaps.get('turn'):
            issues.append('Angular coverage gaps exceed the configured limit')
    from sensor_tf import serial_issues
    with Path(os.environ['LIMO_CAPTURE_LOG']).open(errors='replace') as capture:
        identity_issues=serial_issues(unit['label'],capture.readlines())
    issues.extend(identity_issues)
    log('sensor_identity',unit=unit['label'],verified=not identity_issues,issues=identity_issues)
    calibration=robot_profile.commissioning(unit)
    if not calibration:
        issues.append('Measured command-loss stopping and mount calibration unverified')
    elif board.report()['channels'].get('safety',{}).get('stop_sources')!=[calibration['local_stop_node']]:
        issues.append('Unexpected local stop publisher')
    log('preflight_result',issues=issues,turn_checks=dict(recent),forward_checks=dict(straight),
        scan_gaps=dict(active_gaps),direction_counts=dict(evidence),
        longest_continuous_clear_s=round(longest,3),camera_filter=dict(filtered),
        max_camera_age_s=max(ages,default=None),stale_camera_polls=sum(a>LIMITS.max_age_s for a in ages),
        camera_polls=len(ages),warmup_stale_frames=before['over_age_at_publish'],
        motion_authorized=False)
    return issues


def run(action,target,port):
    if action not in ('live-check','live') or not 1024<=port<=65535:
        raise ValueError('Invalid real session arguments')
    if os.getuid()==0 or not os.getenv('LIMO_PROJECT'):
        raise RuntimeError('Start from the user session launcher')
    target=target_from_instruction('find '+target)
    unit=chassis_feedback.preflight()
    profile=robot_profile.physical_config(unit)
    touch=robot_profile.touch_env(unit)
    check_overlay()
    free=shutil.disk_usage(Path.home()).free
    if free < 256*1024**2:
        raise RuntimeError('Insufficient free space for camera and session logs')
    folder=Path(tempfile.mkdtemp(prefix='limo-real-',dir=Path.home()))
    print('Local session:',folder,flush=True)
    log('physical_inventory',action=action,unit=unit,free_bytes=free,target=target,
        profile=profile,commissioned=bool(robot_profile.commissioning(unit)))
    board=h.Board('hallway',target,480 if action=='live' else 150,folder)
    if unit['label']==directional_clearance.UNIT:
        board.direction=directional_clearance.Pairs()
    board.stop_node=profile['local_stop_node']
    board.started=time.monotonic()
    board.live=dict(phase='Sensor startup',issues=[])
    os.environ.update(LIMO_SENSOR_SECONDS=str(int(board.until-time.monotonic())),
                      LIMO_REAL_SENSORS=str(profile['domain']))
    from sensor_tf import checked_unit
    os.environ['LIMO_FRAME_CHECK']=checked_unit(unit['label'])
    os.environ.pop('LIMO_MOUNT_DIGEST',None)
    record=robot_profile.commissioning(unit)
    # Uncommissioned launches can collect sensor evidence only. No observation
    # publisher or driver handoff can use an estimated mount profile.
    commissioned_live=action=='live' and record is not None
    os.environ['LIMO_LIVE_OBSERVATIONS']='enabled' if commissioned_live else 'disabled'
    if commissioned_live:
        os.environ['LIMO_MOUNT_DIGEST']=record['mount_sha256']
    h.cv2.setNumThreads(1)
    def interrupted(*unused):
        for sig in (signal.SIGINT,signal.SIGHUP,signal.SIGTERM,signal.SIGTSTP):
            signal.signal(sig,signal.SIG_IGN)
        raise KeyboardInterrupt
    for sig in (signal.SIGINT,signal.SIGHUP,signal.SIGTERM,signal.SIGTSTP):
        signal.signal(sig,interrupted)
    try:
        with ExitStack() as stack:
            controls=Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='limo-real-control-')))
            board.controls=controls
            (controls/'heartbeat').touch()
            board.stop_enabled=True
            http=stack.enter_context(ThreadingHTTPServer(('127.0.0.1',port),h.Handler))
            http.board=board
            h.thread(http.serve_forever)
            stack.callback(http.shutdown)
            print('Dashboard http://127.0.0.1:%d/ through SSH port forwarding'%port,flush=True)
            h.preflight(unit['host'])
            read_chassis(unit,folder)
            processes=h.setup(board,stack)
            panel=subprocess.Popen(['bash',str(HERE/'compose_service.sh'),'touch-stop',
                os.environ['LIMO_PROJECT']+'-touch','-s','INT','-k','3',os.environ['LIMO_SENSOR_SECONDS'],
                '/bin/bash','-ec','source /opt/ros/jazzy/setup.bash; exec python3 -Bu /touch_stop.py'],
                start_new_session=True,env=dict(os.environ,**touch))
            stack.callback(h.stop,panel,signal.SIGTERM)
            processes['Onboard touchscreen stop']=panel
            log('local_stop_source',node=board.stop_node,action='Touch the onboard panel to latch stop')
            stack.callback(board.closed.set)
            issues=assess(board,processes,unit)
            if issues:
                set_phase(board,'Blocked before chassis startup',issues)
                return 2
            if action=='live-check':
                set_phase(board,'Sensor check only',[])
                return 0
            if not commissioned_live or robot_profile.commissioning(unit)!=record:
                raise RuntimeError('Commissioning missing or changed during preflight')
            from live_drive import attended_run
            return attended_run(board,processes,unit)
    finally:
        board.closed.set()
        if (folder/'detections.jsonl').exists():
            try:
                log('detector_summary',**detector_summary(folder/'detections.jsonl'))
            except (ValueError,KeyError,OSError) as exc:
                log('incomplete_detector_log',detail=str(exc))
        if board.clearance.count:
            print(json.dumps(board.clearance.report(time.time_ns())),flush=True)
        (folder/'end.json').write_text(json.dumps(dict(ended=time.time(),errors=board.errors,
                live=board.live,turn_checks=board.turn_checks,forward_checks=board.forward_checks,
                camera_filter=board.search_frames)))


if __name__=='__main__':
    try:
        sys.exit(run(sys.argv[1],sys.argv[2],int(sys.argv[3])))
    except KeyboardInterrupt:
        log('live_cancelled',automatic_retry=False)
        sys.exit(130)
    except Exception as exc:
        log('live_failure',error=str(exc),automatic_retry=False)
        raise
