"""Attended stationary LiDAR comparison. Only calls the existing scan-check mode."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

import numpy as np
from mount_report import digest, read_log

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/'testing/integration'))
import chassis_feedback
import robot_profile


def idle():
    """Ownership queries only. Repeat before every request to move the panel."""
    if os.getuid() == 0:
        raise RuntimeError('Run from the operator account')
    tools = runpy.run_path(str(HERE.parent/'EXP_SCAN_007/host_precheck.py'))
    command = tools['command']
    if (command('git', 'branch', '--show-current').stdout.strip() != 'Mahmoud_Dev' or
            command('git', 'remote', 'get-url', 'origin').stdout.strip() !=
            'https://github.com/mahmoud-oscar-tofa/limo_nav.git'):
        raise RuntimeError('Unexpected checkout')
    if tools['CONTROLLERS'].search(command('ps','-eo','comm=').stdout):
        raise RuntimeError('Robot services in use. Leave the robot and other sessions untouched.')
    unit = robot_profile.require('hallway')
    if chassis_feedback.preflight() != unit:
        raise RuntimeError('Unit changed')
    scan = tools['scanner_identity'](Path('/dev/ydlidar'))
    targets = [Path(scan[k]) for k in ('tty','usb_node')]
    owners = command('fuser', *map(str,targets), expected=(0,1))
    if (owners.returncode != 1 or owners.stdout or owners.stderr or
            tools['conflicting_containers'](targets)):
        raise RuntimeError('Scanner ownership unavailable. Leave the robot untouched.')
    return unit['label'], scan


def measure(log, distance):
    label, a, ranges, counts = read_log(log)
    if counts['stale'] or len(ranges) < 70:
        raise ValueError('Too few fresh scans for comparison')
    stats = {'label':label, 'log':str(log), 'sha256':digest(log), 'scans':len(ranges)}
    for side, sign in [('front',1),('rear',-1)]:
        axis = sign*np.cos(a)
        sector = axis >= np.cos(np.deg2rad(10.))
        # The rear sector crosses the angle seam. Avoid counting both copies
        # of the same direction as different beams of the reference panel.
        if side == 'rear':
            sector[0] = False
        forward = ranges[:,sector]*axis[sector]
        support = (np.abs(forward-distance) <= .05).sum(axis=1) >= 3
        close = ((ranges[:,sector] > 0) & (ranges[:,sector] <= .40)).any(axis=1)
        stats[side] = dict(panel_scans=int(support.sum()), close_scans=int(close.sum()),
                           support=float(support.mean()))
    return stats


def capture(name, identity, distance):
    if idle() != identity:
        raise RuntimeError('Device changed')
    print('Recording '+name+' with only the scanner connected to this check.', flush=True)
    job = subprocess.run([str(ROOT/'limo.sh'), 'scan-check'], cwd=ROOT, stdin=subprocess.DEVNULL,
                         text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    # Exit 2 is expected on a clearance veto. Require evidence that the full
    # recording and release completed before using any samples.
    if job.returncode not in (0,2) or not job.stdout.startswith('{"pid":'):
        raise RuntimeError(job.stdout[-500:] or 'Scanner check failed')
    session = json.loads(job.stdout.splitlines()[0])
    path = Path(session['log'])
    print('Capture log', path, flush=True)
    if session['mode'] != 'scan-check' or idle() != identity:
        raise RuntimeError('Session changed')
    result = measure(path, distance)
    if result['label'] != identity[0]:
        raise RuntimeError('Mismatched scanner log')
    return result


def compare(samples):
    if max(samples['baseline'][k]['support'] for k in ('front','rear')) > .20:
        return 'Background already at the reference distance. Inconclusive.'
    if samples['front']['front']['support'] < .80:
        return 'Front reference was unreliable. Inconclusive.'
    if samples['rear']['front']['support'] > .20 or samples['front']['rear']['support'] > .20:
        return 'Unexpected scene change. Inconclusive.'
    rear = samples['rear']['rear']
    if rear['support'] >= .80:
        return 'Rear reference detected. Wider coverage and short returns still need review.'
    if rear['support'] <= .20 and rear['close_scans'] >= .80*samples['rear']['scans']:
        return 'Front reference detected. Rear reference mostly absent with recurring close returns. Likely obstruction.'
    return 'Rear reference intermittent or missing. Inconclusive.'


def run():
    identity = idle()
    if not sys.stdin.isatty():
        raise RuntimeError('Use an attended terminal')
    os.umask(0o077)
    directory = Path.home()/'.local/state/limo-nav'
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='mount-',dir=directory))
    print('Comparison folder',root)
    print('Stationary scanner test only. Keep the chassis disabled and do not touch the sensor.')
    print('Use a flat, light panel at least 60 cm wide, upright from the floor and across the laser height.')
    print('Measure horizontally from the scanner centre. Use the same distance at both positions.')
    distance = int(input('Reference distance in centimetres (65 to 85) > '))/100.
    if not .65 <= distance <= .85:
        raise ValueError('Reference distance outside the test range')
    steps = [('baseline','Keep the reference panel out of the scan.'),
             ('front','Place the panel in front of the scanner, centred and square to the robot.'),
             ('rear','Move only the panel to the same distance behind the scanner, centred and square.')]
    samples = {}
    with (root/'comparison.jsonl').open('x') as out:
        def record(**fields):
            print(json.dumps(fields, allow_nan=False),file=out,flush=True)
        record(unit=identity[0],distance_m=distance,protocol=digest(Path(__file__)),motion_authorized=False)
        try:
            for name, setup in steps:
                if idle() != identity:
                    raise RuntimeError('Device changed')
                print(setup)
                if input('Step clear. Type READY when stationary with sole access, or Enter to cancel > ').strip() != 'READY':
                    raise RuntimeError('Operator canceled')
                samples[name] = capture(name,identity,distance)
                record(phase=name,**samples[name])
            result = compare(samples)
            record(result=result,motion_authorized=False)
            print(result)
            print('Diagnostic only. No changes were made to clearance checks.')
        except BaseException as exc:
            record(error=str(exc) or type(exc).__name__,completed=list(samples))
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--idle-only',action='store_true',help='Check device ownership without starting a capture')
    args = parser.parse_args()
    try:
        if args.idle_only:
            print(idle()[0], 'No conflicting device owner found at this instant.')
        else:
            run()
    except (KeyboardInterrupt, EOFError, ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc) or 'Comparison interrupted')
