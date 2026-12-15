"""One foreground session, one private timestamped troubleshooting log."""
import argparse
import datetime
import fcntl
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HOME = Path.home()/'.local/state/limo-nav'
STATE = HOME/'active.json'
LATEST = HOME/'latest.log'


def identity(pid):
    return Path('/proc',str(pid),'stat').read_text().split()[21]


def current():
    try:
        info = json.loads(STATE.read_text())
        if identity(info['pid']) == info['birth']:
            return info
    except (OSError,ValueError,KeyError):
        pass
    return None


def physical_report(path):
    """Summarize only this run's measured events. Never infer success from process exit."""
    events = {}
    with path.open() as stream:
        for line in stream:
            pos = line.find('{"event":')
            if pos<0:
                continue
            try:
                event = json.loads(line[pos:])
            except json.JSONDecodeError:
                continue
            events[event['event']] = event
    result = events.get('preflight_result',{})
    summary = events.get('scan_clearance',{})
    rear = summary.get('sectors',{}).get('rear',{})
    if 'physical_driver_start' in events:
        yield 'Physical driver startup attempted. Check the final wheel feedback.'
    elif 'attended_approval' in events:
        yield 'Approval recorded. Chassis startup status unknown.'
    elif 'preflight_result' in events:
        yield 'Preflight blocked before drive startup.' if result['issues'] else 'Sensor check complete.'
    else:
        yield 'Preflight incomplete. Inspect the first error in the session log.'
    for issue in result.get('issues',[]):
        yield '  • '+issue
    if result.get('forward_checks'):
        for label,key in [('Forward with depth','forward_checks'),('Turns','turn_checks')]:
            decisions=result.get(key,{})
            passed=decisions.get('clear',0)
            detail=', '.join(f"{n} {reason.replace('_',' ')}" for reason,n in
                              decisions.items() if reason!='clear')
            yield f"  {label} · {passed} of {sum(decisions.values())} clear"+(' · '+detail if detail else '')
        gaps=result.get('direction_counts',{})
        if gaps.get('front_gaps'):
            yield (f"  Camera verified {gaps.get('covered_gaps',0)} of {gaps['front_gaps']} front gaps "
                   "from the nose to the slow boundary.")
        if gaps.get('scans_with_side_gaps'):
            yield f"  Side coverage incomplete on {gaps['scans_with_side_gaps']} scans."
    if 'operator_handoff' in events:
        handoff=events['operator_handoff']
        yield '  Operator handoff · '+str(handoff.get('phase','turn'))+' · '+str(handoff.get('reason'))
    if rear:
        yield f"  Rear minimum {rear['per_scan_min_m_span']} m. Forward coverage gaps in "+str(
            summary['scans_with_gaps'].get('front',0))+' of '+str(summary['scans_received'])+' scans.'
    if 'camera_filter' in result:
        filters=result['camera_filter']
        yield f"  Camera frames {filters.get('evaluated',0)}. Met mission score {filters.get('met_score',0)}. With depth points {filters.get('with_depth_points',0)}."
    if result.get('max_camera_age_s') is not None:
        yield (f"  Camera age peaked at {result['max_camera_age_s']*1000:.0f} ms. "
               f"Over 250 ms on {result['stale_camera_polls']} of {result['camera_polls']} checks. "
               f"Late warmup frames {result['warmup_stale_frames']}.")
    if 'detector_summary' in events:
        stats=events['detector_summary']
        yield f"  Peak target score {stats['peak_score']}. Median surface range in metres {stats['median_surface_m']}."
    for key in ('physical_fault','live_failure','live_cancelled','final_wheel_feedback','mission_finished','live_complete'):
        if key in events:
            yield '  '+key+' '+str(events[key].get('detail',events[key].get('error',events[key])))


def command(args, project):
    if args.action=='route-check':
        return ['bash','-ec','source /opt/ros/foxy/setup.bash; exec /usr/bin/python3 -Bu "$@"',
                'planning',str(HERE/'route_check.py')]
    if args.action in ('wheel-check','wheel-test'):
        return ['bash','-ec','source /opt/ros/foxy/setup.bash; exec /usr/bin/python3 -Bu "$@"',
                'stand',str(HERE/'wheel_stand.py'),args.action,str(args.port)]
    if args.action=='touch-check':
        return ['bash',str(HERE/'compose_service.sh'),'touch-check',project+'-panel',
                '-s','INT','-k','3','125','/bin/bash','-ec',
                'source /opt/ros/jazzy/setup.bash; exec python3 -Bu /touch_stop.py --verify-contact']
    if args.action in ('tf-check','safety-check'):
        return ['bash','-ec','source /opt/ros/foxy/setup.bash; exec /usr/bin/python3 -Bu "$@"',
                'sensors',str(HERE/('tf_check.py' if args.action=='tf-check' else 'link_check.py'))]
    if args.action=='scan-check':
        return ['/usr/bin/python3','-B',str(HERE/'scan_measure.py')] + (
            ['--variable-grid'] if args.variable_grid else [])
    if args.action in ('live-check','live'):
        return ['bash','-ec','source /opt/ros/foxy/setup.bash; exec /usr/bin/python3 -Bu "$@"',
                'physical',str(HERE/'live.py'),args.action,args.target,str(args.port)]
    if args.action in ('start','mapping'):
        return ['bash',str(HERE/'hallway.sh'),'--hallway','--target',args.target,
                '--seconds',str(args.seconds),'--port',str(args.port)] + (['--passive-map'] if args.action=='mapping' else [])
    if args.action == 'demo':
        return ['bash',str(HERE/'hallway.sh'),'--search-demo','--seconds',str(args.seconds),
                '--port',str(args.port)]
    if args.action == 'safety-test':
        return ['bash',str(HERE/'compose_service.sh'),'safety-test',project+'-bench']
    if args.action == 'navigation-test':
        return ['bash','-ec','source /opt/ros/foxy/setup.bash; exec /usr/bin/python3 -Bu "$@"',
                'bench',str(HERE/'navigation_view.py'),args.target,str(args.port),args.layout]
    if args.action == 'rehearse':
        return ['bash',str(HERE/'compose_service.sh'),'rehearsal',project+'-simulation',
                '-k','3','150','/bin/bash','-ec',
                'source /opt/ros/jazzy/setup.bash; exec python3 -B /project/testing/integration/final_fixture.py rehearse-search "$@"',
                'simulation','find '+args.target,args.layout]
    if args.action == 'check':
        return ['bash',str(HERE/'final_test.sh'),'check','--instruction','find '+args.target]
    if args.action == 'inspect':
        return ['bash',str(HERE/'final_stack.sh'),str(args.stack),'inspect']
    raise ValueError('Unknown session type')


def run(args):
    with (HOME/'session.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('A session is active. Run ./limo.sh status')
        project = 'limo-'+secrets.token_hex(6)
        name = time.strftime('%Y%m%d-%H%M%S')+'-'+project+'.log'
        with (HOME/name).open('x',buffering=1) as log:
            link = HOME/(name+'.link')
            link.symlink_to(name)
            link.replace(LATEST)
            def record(line):
                stamp = datetime.datetime.now().astimezone().isoformat(timespec='milliseconds')
                log.write(stamp+' '+line.rstrip()+'\n')
                if args.action=='wheel-test' and '{"event": "wheel_trace"' in line:
                    return
                if args.action=='scan-check' and '{"event": "beam_data"' in line:
                    return
                try:
                    print(line.rstrip(),flush=True)
                except BrokenPipeError:
                    pass
            env = dict(os.environ,LIMO_PROJECT=project,LIMO_STACK=str(args.stack.resolve()),
                       LIMO_COURSE_DOMAIN='93',PYTHONUNBUFFERED='1')
            env.pop('LIMO_REAL_SENSORS',None)
            env.pop('LIMO_FRAME_CHECK',None)
            env.pop('LIMO_MOUNT_DIGEST',None)
            env.pop('LIMO_STAND_FEED',None)
            env.pop('LIMO_COMPARE_FOOTPRINT',None)
            env.pop('LIMO_COMPARE_BODY',None)
            if args.compare_body:
                env.pop('LIMO_COMPARE_FRONT',None)
                env['LIMO_COMPARE_BODY']='1'
            if args.compare_footprint:
                env.pop('LIMO_COMPARE_FRONT',None)
                env['LIMO_COMPARE_FOOTPRINT']='1'
            if args.action=='touch-check':
                import robot_profile
                env.update(robot_profile.touch_env(robot_profile.require('hallway')))
            if args.action in ('tf-check','safety-check','route-check','wheel-check','wheel-test','live-check','live'):
                env['LIMO_CAPTURE_LOG']=log.name
            details = dict(pid=os.getpid(),birth=identity(os.getpid()),mode=args.action,
                           host=os.uname().nodename,project=project,log=log.name)
            record(json.dumps(details))
            record('Revision '+subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip())
            child = None
            stopping = False
            def stop(*unused):
                nonlocal stopping
                if stopping and child:
                    return
                stopping = True
                if child and child.poll() is None:
                    child.terminate()
            for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP,signal.SIGTSTP):
                signal.signal(sig,stop)
            try:
                STATE.write_text(json.dumps(details))
                if args.action in ('safety-check','safety-test','navigation-test','mapping','live-check','live','route-check','wheel-check','wheel-test') and not (args.stack/'guard.yaml').is_file():
                    raise ValueError('Supply --stack with a prepared overlay')
                child = subprocess.Popen(command(args,project),env=env,stdin=None if args.action in ('live','wheel-test') else subprocess.DEVNULL,
                    stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',
                    start_new_session=args.action not in ('live','wheel-test'))
                if stopping:
                    child.terminate()
                stopped_cleanly = result = False
                folder = None
                for line in child.stdout:
                    record(line)
                    if line.startswith('Local session: '):
                        folder = Path(line.strip().split(': ',1)[1])
                    if line.startswith('{"guard_limit'):
                        result = json.loads(line).get('collision_stop') is True
                    if 'collision_monitor-' in line and 'process has finished cleanly' in line:
                        stopped_cleanly = True
                rc = child.wait()
                if folder:
                    for part in ('session','before','release','end'):
                        path = folder/(part+'.json')
                        if path.exists():
                            record(part+' '+path.read_text())
                            if part=='end' and json.loads(path.read_text())['errors']:
                                rc = rc or 1
                if args.action in ('start','mapping','live-check','live'):
                    detections = folder/'detections.jsonl' if folder else None
                    frames = 0
                    if detections and detections.exists():
                        with detections.open() as stream:
                            frames = sum(1 for line in stream if line.strip() and '"stamp"' in line)
                    record(f'Detector frames: {frames}')
                    if not frames and not stopping:
                        rc = rc or 1
                if args.action=='safety-test' and not (result and stopped_cleanly):
                    rc = rc or 1
                if args.action in ('live-check','live'):
                    for message in list(physical_report(Path(log.name))):
                        record(message)
                    record('Combined log '+log.name)
                suffix = 'see live phase and outcome above' if args.action in ('live','wheel-test') else 'no physical drive'
                record(f'Exit {rc} · stop requested={stopping} · {suffix}')
                return rc
            except Exception as error:
                record('Session error: '+str(error))
                return 1
            finally:
                if child and child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=35)
                    except subprocess.TimeoutExpired:
                        record('Session cleanup timed out. Check physical state locally.')
                if args.action in ('live','wheel-test','wheel-check'):
                    label,suffix=('physical','physical') if args.action=='live' else ('wheel','stand')
                    select=['docker','ps','-q','--filter','label=limo.'+label+'_session='+project,
                            '--filter','name=^/'+project+'-'+suffix+'$']
                    for cid in subprocess.check_output(select,text=True,timeout=5).split():
                        record('Stopping remaining physical session container '+cid)
                        subprocess.run(['docker','stop','-t','8',cid],stdout=log,stderr=log,timeout=15)
                    if subprocess.check_output(select,text=True,timeout=5).strip():
                        record('Physical container shutdown unconfirmed. Verify physical stop locally.')
                        raise RuntimeError('Physical session container still active')
                STATE.unlink(missing_ok=True)
                if args.action in ('start','mapping','safety-test','rehearse','navigation-test','live-check','live','tf-check','safety-check','touch-check','route-check','wheel-check','wheel-test'):
                    # Only this invocation's Compose one-offs, even after interrupted startup.
                    ids = subprocess.check_output(['docker','ps','-aq','--filter',
                        'label=com.docker.compose.project='+project],text=True).split()
                    for cid in ids:
                        record('Releasing remaining session container '+cid)
                        subprocess.run(['docker','stop','-t','5',cid],stdout=log,stderr=log)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['start','mapping','demo','status','logs','stop','safety-test','check','inspect','rehearse','navigation-test','live-check','live','scan-check','tf-check','safety-check','touch-check','route-check','wheel-check','wheel-test'])
    parser.add_argument('--target',default='black box')
    parser.add_argument('--layout',choices=['room','corner','junction','partition'])
    parser.add_argument('--port',type=int,default=8767)
    compare=parser.add_mutually_exclusive_group()
    compare.add_argument('--variable-grid',action='store_true',
                        help='Only for scan-check, compare driver sampling without a fixed grid size')
    compare.add_argument('--compare-body',action='store_true',
                        help='With route-check, test a mapping-only copy excluding repeated interior returns')
    compare.add_argument('--compare-footprint',action='store_true',
                        help='With route-check, measure the same costmap before and after footprint clearing')
    parser.add_argument('--seconds',type=int,help='Stationary mapping accepts 60–200 seconds, default 120')
    parser.add_argument('--stack',type=Path,default=Path.home()/'limo-map-params.JROG26XV')
    args = parser.parse_args()
    if args.variable_grid and args.action!='scan-check':
        parser.error('--variable-grid is only available for scan-check')
    if args.compare_footprint and args.action!='route-check':
        parser.error('--compare-footprint is only available for route-check')
    if args.compare_body and args.action!='route-check':
        parser.error('--compare-body is only available for route-check')
    if args.action in ('live','live-check','scan-check','tf-check','safety-check','touch-check','route-check','wheel-check','wheel-test') and (args.layout is not None or args.seconds is not None):
        parser.error('Real sensors use the actual room and fixed time limits. Omit --seconds and --layout.')
    if args.action in ('live','wheel-test') and not sys.stdin.isatty():
        parser.error('Live missions require an attended terminal')
    if args.layout is None:
        args.layout = 'room' if args.action=='navigation-test' else 'corner'
    if ((args.action=='navigation-test' and args.layout not in ('room','corner'))
            or (args.action=='rehearse' and args.layout=='room')):
        parser.error('Unsupported layout for this test')
    if args.seconds is None:
        args.seconds = 120 if args.action=='mapping' else 300
    if args.action == 'mapping' and not 60 <= args.seconds <= 200:
        parser.error('Stationary mapping supports 60–200 seconds. Omit --seconds for 120 seconds.')
    os.umask(0o077)
    HOME.mkdir(mode=0o700,parents=True,exist_ok=True)
    if args.action=='logs':
        if not LATEST.exists():
            raise SystemExit('No log yet')
        print(LATEST.resolve(),flush=True)
        with LATEST.open() as stream:
            if '"mode": "scan-check"' in stream.readline():
                for line in stream:
                    if '{"event": "beam_data"' not in line:
                        print(line.rstrip())
                return 0
        os.execlp('tail','tail','-n','80',*(['-F'] if current() else []),str(LATEST))
    if args.action in ('status','stop'):
        info = current()
        if info is None:
            print('No active session. Last log:',LATEST.resolve())
        elif args.action=='stop':
            os.kill(info['pid'],signal.SIGTERM)
            print('Viewer/test shutdown requested. This is not a chassis stop.')
        else:
            print(json.dumps(info,indent=2))
            subprocess.run(['docker','ps','--filter','label=com.docker.compose.project='+info['project'],
                            '--format','{{.Names}}  {{.Status}}'])
        return 0
    return run(args)


if __name__=='__main__':
    sys.exit(main())
