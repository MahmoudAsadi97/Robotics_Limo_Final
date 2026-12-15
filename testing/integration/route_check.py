"""Fresh SLAM and planner-only round trip on the actual stationary LIMO."""
from contextlib import ExitStack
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
import link_check as link
from live import check_overlay, log
import robot_profile
import route_plot
import sensor_tf


def collect(stack,unit,board):
    folder=board.folder
    root=Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='limo-route-')))
    (root/'sensor_unit').write_text(sensor_tf.checked_unit(unit['label']))
    servers=[link.listen(stack,root,n) for n in ('telemetry','feedback','request')]
    sensors,source=h.open_sensors(board,stack)
    done=threading.Event()
    failures=[]
    targets=[]
    def record(fn,*args):
        try:
            fn(*args)
        except Exception as exc:
            failures.append(repr(exc))
    reader=h.thread(record,link.stream,source,targets,done)
    child=worker=discard=None
    try:
        child=subprocess.Popen(['bash',str(h.HERE/'compose_service.sh'),'route-link',
                       os.environ['LIMO_PROJECT']+'-route'],start_new_session=True,
                       env=dict(os.environ,LIMO_LINK=str(root)))
        sensor,uart,ctl=[link.accept(stack,s,child) for s in servers]
        worker=h.thread(record,link.feedback,unit,folder/'feedback.jsonl',uart,done)
        targets.append(sensor)
        end=time.monotonic()+44
        while time.monotonic()<end:
            if failures or child.poll() is not None or any(p.poll() is not None for p in sensors.values()):
                raise RuntimeError('Planner input or process failed '+str(failures))
            try:
                first=ctl.recv(1)
            except socket.timeout:
                continue
            if not first:
                raise RuntimeError('Planner closed before result. Inspect route_timeout or guest traceback.')
            ctl.settimeout(3)
            n,=struct.unpack('!I',first+bridge.receive(ctl,3))
            if not 0<n<=20_000_000:
                raise RuntimeError('Bad result size')
            data=bridge.receive(ctl,n)
            result=json.loads(data)
            if result['unit']!=unit['label'] or result['motor_access'] is not False:
                raise RuntimeError('Invalid planner identity')
            done.set()
            worker.join(1)
            reader.join(1)
            if failures or worker.is_alive() or reader.is_alive():
                raise RuntimeError('Planner input shutdown failed '+str(failures))
            discard=h.thread(link.drain,source)
            ctl.sendall(b'P')
            (folder/'route.json').write_bytes(data)
            if child.wait(timeout=15)!=0:
                raise RuntimeError('Planner did not exit cleanly')
            return result
        raise TimeoutError('No plan result')
    finally:
        done.set()
        if worker:
            worker.join(1)
        reader.join(1)
        if discard is None and not reader.is_alive():
            discard=h.thread(link.drain,source)
        if child and child.poll() is None:
            try:
                child.wait(timeout=4)
            except subprocess.TimeoutExpired:
                h.stop(child,signal.SIGTERM)
        h.stop(sensors['Telemetry'],signal.SIGTERM)
        if discard:
            discard.join(2)
        if failures:
            log('route_input_errors',errors=failures)


def run():
    if os.getuid()==0 or not os.getenv('LIMO_PROJECT'):
        raise RuntimeError('Use ./limo.sh route-check')
    unit=chassis_feedback.preflight()
    check_overlay()
    robot_profile.physical_config(unit)
    os.environ['LIMO_SENSOR_SECONDS']='95'
    folder=Path(tempfile.mkdtemp(prefix='route-',dir=Path.home()/'.local/state/limo-nav'))
    print('Local session:',folder,flush=True)
    log('route_start',unit=unit['label'],motor_access=False,uart='read-only',stored_map=False)
    board=h.Board('hallway','plan only',95,folder)
    with ExitStack() as stack:
        result=collect(stack,unit,board)
    if chassis_feedback.preflight()!=unit or not json.loads((folder/'release.json').read_text())['passed']:
        raise RuntimeError('Hardware release check failed')
    lines=Path(os.environ['LIMO_CAPTURE_LOG']).read_text().splitlines()
    issues=sensor_tf.serial_issues(unit['label'],lines)
    if issues:
        raise RuntimeError(', '.join(issues))
    route_plot.save(result,folder/'route.png')
    if result.get('filtered_map'):
        counts=result['removed_per_scan']
        log('footprint_filter',verified_scans=len(counts),removed_per_scan=[min(counts),max(counts)],
            raw_forward_checks=result['forward_checks'],motion_authorized=False)
    import search_plot
    search_plot.save(result,folder/'search.png')
    log('search_comparison',report=str(folder/'search.png'),**result['search_check'])
    if os.getenv('LIMO_COMPARE_FOOTPRINT')=='1':
        import footprint_plot
        report=result['footprint_check']
        footprint_plot.save(report,folder/'footprint.png')
        log('footprint_result',report=str(folder/'footprint.png'),
            centers=[s['center'] for s in report['stages']])
    if any('Traceback (most recent call last)' in row for row in lines):
        raise RuntimeError('Planner session contained a traceback. Inspect the combined log.')
    log('route_result',stationary=True,devices_released=True,mission_authorized=False,
        report=str(folder/'route.png'),reason=result['reason'],round_trip_planned=bool(
        result['outbound'] and result['return_path']),exploration_view_approved=False)
    return 2 if result['reason'] else 0


if __name__=='__main__':
    def cancel(*unused):
        signal.signal(signal.SIGTERM,signal.SIG_IGN)
        raise KeyboardInterrupt
    for sig in (signal.SIGTERM,signal.SIGHUP):
        signal.signal(sig,cancel)
    sys.exit(run())
