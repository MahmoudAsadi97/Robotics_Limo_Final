"""Audit real LM-003520 mounting observations. This tool opens saved files only."""
from pathlib import Path
import json
import re
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'EXP_LIDAR_MOUNT_054'))
sys.path.insert(0, str(HERE.parents[2]/'testing/integration'))
from visibility import read, median_profile
from mount_report import digest, HALF_WIDTH, HALF_LENGTH, LASER_X, STOP
from course_clearance import ScanClearance, LIMITS, sector

FILES = (
    '20261214-221746-limo-0b805cf63056.log',
    '20261215-162940-limo-998cee333e73.log',
    '20261215-163202-limo-15f6a3da21bc.log',
    '20261215-164117-limo-e03ca48039bd.log',
    '20261215-170008-limo-9a304457a401.log',
)


def audit_capture(path, a, r, counts):
    observer = ScanClearance()
    ids = set()
    with path.open() as stream:
        for line in stream:
            found = re.search(r' Serial: (\d+)\s*$', line)
            if found:
                ids.add(found[1])
            start = line.find('{"event": "beam_data"')
            if start < 0:
                continue
            row = json.loads(line[start:])
            if row['startup']:
                continue
            row['ranges_m'] = list(map(float, row['ranges_m']))
            observer.observe(row, row['stamp_ns'])
            if observer.last_veto != sector(row, LIMITS, True)[1] or observer.last_veto != 'lidar_stop':
                raise ValueError('Recorded turn decision differs')
            if not all(observer.latest_gap[k] == tuple(row['gaps'][k]) for k in ('front','turn')):
                raise ValueError('Recorded gap differs')
    if ids != {'2025091100090234'} or observer.count != len(r) or counts['motion_authorized'] is not False:
        raise ValueError('Unexpected device, scan count or mode')
    report = observer.report(observer.last_stamp)
    view = report['rear_visibility']
    if (view['full_scans'] != len(r) or view['beyond_m'] != STOP
            or counts['gap_counts'] != report['scans_with_gaps']
            or ('rear_visibility' in counts and view != counts['rear_visibility'])):
        raise ValueError('Saved report differs')
    # Compare independently against the de-duplicated native range array.
    deg = np.degrees(a)
    for name, mask in [('left',(deg>=140)&(deg<170)), ('center',abs(deg)>=170),
                       ('right',(deg<=-140)&(deg>-170))]:
        bands = r[:,mask]
        q = (bands>STOP).sum(axis=1)
        if view['bands'][name] != dict(distant_rays=int(q.sum()), three_distant_scans=int((q>=3).sum()),
                                      near_scans=int(((bands>0)&(bands<=STOP)).any(axis=1).sum())):
            raise ValueError('Independent directional count mismatch')
    widths = [360.-np.ptp(deg[row>STOP]) for row in r if (row>STOP).any()]
    if round(float(np.median(widths)),2) != view['median_rear_arc_deg']:
        raise ValueError('Independent rear arc mismatch')
    return dict(log=path.name,sha256=digest(path),forward_gaps=counts['gap_counts']['front'],
                physical_summary_checked='rear_visibility' in counts, **view)


def analyse(root):
    data = []
    arrays = []
    a = None
    for name in FILES:
        path = root/name
        label, angles, r, counts = read(path)
        if label != 'LM-003520' or (a is not None and not np.array_equal(a,angles)):
            raise ValueError('Mixed unit or geometry')
        a = angles
        arrays.append(r)
        data.append(audit_capture(path, a, r, counts))
    r = np.concatenate(arrays)
    x = LASER_X+r*np.cos(a)
    y = r*np.sin(a)
    deg = np.degrees(a)
    rear = (abs(deg)>=140)&(r>0)
    inside = (abs(x)<=HALF_LENGTH)&(abs(y)<=HALF_WIDTH)
    inset = (abs(x)<=HALF_LENGTH-.02)&(abs(y)<=HALF_WIDTH-.02)
    # Spread of per-bearing medians, over all five completed sessions.
    # A bearing must recur in at least half the sweeps in each session.
    profiles = np.stack([median_profile(s) for s in arrays])
    stable = np.isfinite(profiles).all(axis=0)
    change = np.ptp(profiles,axis=0)*1000
    summary = {}
    for key, mask in [('rear',abs(deg)>=140),('front_and_sides',abs(deg)<=110)]:
        shifts = change[mask & stable]
        summary[key] = dict(common_bearings=len(shifts),
                            median_spread_mm=round(float(np.median(shifts)),2),
                            max_spread_mm=round(float(shifts.max()),2))
    result = dict(unit=label, scans=len(r), rear_half_angle_deg=40, rear_returns=int(rear.sum()),
                  in_nominal_outline=int((rear&inside).sum()),
                  inside_by_20mm=int((rear&inset).sum()),
                  scans_with_rear_point_inside_by_20mm=int((rear&inset).any(axis=1).sum()),
                  max_exterior_rear_rays_per_scan=int((rear&~inside).sum(axis=1).max()),
                  rear_rays_beyond_stop=int((rear&(r>STOP)).sum()), stop_m=STOP,
                  gate_and_gap_checks=len(r), spread=summary, captures=data, motion_authorized=False)
    return result, a, arrays


if __name__ == '__main__':
    print(json.dumps(analyse(Path.home()/'.local/state/limo-nav')[0], indent=2, allow_nan=False))
