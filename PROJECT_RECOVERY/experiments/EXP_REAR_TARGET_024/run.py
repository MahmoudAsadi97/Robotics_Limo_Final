"""Guided stationary two-scene LiDAR check on limo003367. Python standard library."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
WIDTH = HERE.parent / 'EXP_SCAN_WIDTH_023'
ROOT = HERE.parents[2]


def save(path, data):
    with path.open('x') as out:
        json.dump(data, out, indent=2, allow_nan=False)
        out.write('\n')


def measure(path, distance_m):
    raw = path.read_bytes()
    data = json.loads(raw)
    if (data.get('experiment_id') != WIDTH.name or data.get('mode') != 'capture-approved'
            or data.get('physical_scan_passed') is not True or not data.get('rows')):
        raise ValueError('The scanner did not complete a full-width physical run.')
    hits, close, outside = [], [], []
    for row in data['rows']:
        if (row['frame_id'] != 'laser_link' or abs(math.degrees(row['angle_min']) + 180) > .01
                or abs(math.degrees(row['angle_max']) - 180) > .01):
            raise ValueError('Unexpected scan frame or field of view.')
        panel_rays = close_rays = other_close_rays = 0
        for i, value in enumerate(row['ranges_m']):
            if value is None or not row['range_min'] <= value <= row['range_max']:
                continue
            angle = row['angle_min'] + i * row['angle_increment']
            if abs(math.pi - abs(angle)) <= math.radians(10):
                # The tape measures perpendicular distance to the flat rear-facing plane.
                if abs(-value * math.cos(angle) - distance_m) <= .05:
                    panel_rays += 1
                if value <= .065:
                    close_rays += 1
            elif value <= .065:
                other_close_rays += 1
        hits.append(panel_rays)
        close.append(close_rays)
        outside.append(other_close_rays)
    return dict(scan_sha256=hashlib.sha256(raw).hexdigest(), scans=len(hits),
                panel_supported_fraction=sum(n >= 3 for n in hits) / len(hits),
                median_panel_rays=statistics.median(hits),
                rear_near_scans=sum(n > 0 for n in close),
                other_near_scans=sum(n > 0 for n in outside))


def capture(label):
    folder = Path(tempfile.mkdtemp(prefix='live-024-' + label + '-', dir=str(WIDTH)))
    print('Saving ' + label + ' scan to ' + str(folder), flush=True)
    with (folder / 'scan.json').open('x') as out, (folder / 'scan.stderr').open('x') as err:
        try:
            subprocess.run(['bash', str(WIDTH / 'run.sh'), 'capture-approved', str(folder)],
                           cwd=ROOT, stdout=out, stderr=err, check=True)
        finally:
            subprocess.run([sys.executable, '-B', str(WIDTH / 'close.py'), str(folder)],
                           cwd=ROOT, check=True)
    return folder


def run():
    print('Rear landmark test on limo003367. Two five-second scans with the wheels stationary.')
    print('Leave the robot in place. Remove the test box from directly behind it. '
          'Have a flat box at least 30 cm wide and a tape measure ready.')
    input('Step clear, then press Enter for the baseline (Ctrl-C cancels): ')
    folder = Path(tempfile.mkdtemp(prefix='run-', dir=str(HERE)))
    print('SESSION:', folder, flush=True)
    baseline = capture('baseline')
    save(folder / 'baseline.json', dict(attempt=str(baseline.relative_to(ROOT))))
    print('Center the box straight behind the robot, flat face toward the scanner, '
          'crossing the scanner height. Place the face about 50–70 cm from the scanner center.')
    while True:
        try:
            cm = float(input('Enter the measured scanner-center to near-face distance in cm: '))
            if 50 <= cm <= 70:
                break
        except ValueError:
            pass
        print('Measure a distance between 50 and 70 cm, or press Ctrl-C to cancel.')
    note = input('From beside the stationary robot, what is at scanner height immediately behind the sensor? [unsure]: ').strip() or 'unsure'
    input('Leave the box in place, step clear, then press Enter for the second scan: ')
    save(folder / 'setup.json', dict(distance_cm=cm, operator_observation=note))
    panel = capture('panel')
    save(folder / 'panel.json', dict(attempt=str(panel.relative_to(ROOT))))
    a = measure(baseline / 'scan.json', cm / 100)
    b = measure(panel / 'scan.json', cm / 100)
    changed = a['panel_supported_fraction'] <= .2 and b['panel_supported_fraction'] >= .8
    result = dict(completed_utc=datetime.now(timezone.utc).isoformat(), baseline=a, panel=b,
                  rear_landmark_change='observed' if changed else 'inconclusive',
                  near_return_identity='requires_independent_confirmation')
    save(folder / 'result.json', result)
    print('RESULT: rear landmark change ' + result['rear_landmark_change'])
    print('REAR CLOSE RETURNS: baseline {}/{} scans, panel {}/{} scans'.format(
        a['rear_near_scans'], a['scans'], b['rear_near_scans'], b['scans']))
    print('RESULT FILE:', folder / 'result.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay', type=Path, help='score one saved scan offline at 60 cm')
    args = parser.parse_args()
    try:
        if args.replay:
            print(json.dumps(measure(args.replay, .60), indent=2))
        else:
            run()
    except (KeyboardInterrupt, EOFError):
        sys.exit('Canceled. Any completed observations remain in the printed folders.')
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit('Test stopped: {}. See the printed attempt folder and scan.stderr.'.format(error))
