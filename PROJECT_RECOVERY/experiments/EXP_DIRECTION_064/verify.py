"""Check two real, stationary LM-003520 recordings without ROS or hardware.

The archives retain the beam grid and header times but omit the range bounds,
CameraInfo times and delivery times. Use bounds from the matching fixed scan
and acquisition-time proxies for the two missing times. This checks geometry
and measured depth/scan skew only. It cannot verify live latency or motion.
"""
from array import array
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace as Record

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'testing/integration'))
import sensor_tf

ROOT = Path.home() / '.local/state/limo-nav'
UNIT = 'LM-003520'
FIXED = '20261215-195548-limo-b77799285db6.log'
CAPTURES = (
    ('case', 'sensor-tf-4yr7ebaj', '20261215-171851-limo-c6d9bb00b7a3.log',
     'fa34eb2b95146b8f93a7bf7284ac5d860a87e22fad224dca324b690ef5e79812'),
    ('hallway', 'sensor-tf-qjj36x99', '20261215-180555-limo-17026a6dbb35.log',
     '225f0944a332aa55d4770345cb7fb7e0f59102a1d22387d443c18e6fc03af539'),
)


def read_log(name):
    lines = (ROOT / name).read_text().splitlines()
    events = defaultdict(list)
    for line in lines:
        assert 'Traceback' not in line
        i = line.find('{"event": "')
        if i >= 0:
            row = json.loads(line[i:])
            events[row['event']].append(row)
    assert lines[-1].endswith('no physical drive')
    return lines, events


def geometry():
    lines, events = read_log(FIXED)
    assert events['scanner_ownership'][0]['label'] == events['scanner_released'][0]['label'] == UNIT
    assert {s.split('Serial: ')[-1] for s in lines if 'Serial: ' in s} == {
        sensor_tf.profile(UNIT)['lidar_serial']}
    fields = ('angle_min', 'angle_max', 'angle_increment', 'range_min', 'range_max')
    sweeps = [s for s in events['beam_data'] if not s['startup']]
    assert len(sweeps) == events['steady_scan'][0]['scans'] == 101
    params = {k: sweeps[0][k] for k in fields}
    for s in sweeps:
        assert s['frame_id'] == sensor_tf.LASER and len(s['ranges_m']) == 430
        assert all(s[k] == params[k] for k in fields)
    assert abs(params['angle_min'] + 429*params['angle_increment'] - params['angle_max']) < 1e-6
    return params


def paired(folder, logfile, digest, params):
    path = ROOT / folder / 'depth_scan.npz'
    assert sha256(path.read_bytes()).hexdigest() == digest
    lines, events = read_log(logfile)
    assert not sensor_tf.serial_issues(UNIT, lines) and 'Exit 0' in lines[-1]
    session, = events['tf_session']
    assert session['unit'] == UNIT and Path(session['folder']) == path.parent
    assert events['tf_sensors_released'][0]['checked'] and not session['motion_authorized']
    result, = events['tf_result']
    status, = events['tf_validation']
    assert result['tf_connected'] and result['floor_consistent'] and not result['motion_authorized']
    assert not status['missing'] and min(status['successes'].values()) >= 8
    camera, = events['tf_camera']
    scanner, = events['tf_scan']
    assert camera['frame'] == sensor_tf.COLOR and scanner['frame'] == sensor_tf.LASER
    with np.load(path, allow_pickle=False) as data:
        z, k, scans, dt, st = (data[key] for key in ('z', 'k', 'scans', 'dt', 'st'))
        assert z.shape == (12, 480, 640) and z.dtype == np.float32
        assert np.array_equal(k, camera['k']) and len(k) == 4
        assert np.array_equal(data['angles'], scanner['angles'])
        assert scanner['angles'] == [params['angle_min'], params['angle_increment']]
        assert scans.shape == (len(st), 430) and len(dt) == len(z)
        assert np.all(np.diff(dt) > 0) and np.all(np.diff(st) > 0)
        assert status['latest_ns']['/camera/depth/image_raw'] == dt[-1]
        assert status['latest_ns']['/scan'] in st
        indices = np.abs(st[None, :] - dt[:, None]).argmin(axis=1)
        assert np.all(np.diff(indices) > 0)
        for depth, t, i in zip(z, dt, indices):
            depth_ns, scan_ns = int(t), int(st[i])
            assert abs(depth_ns - scan_ns) <= 50_000_000
            sec, nanosec = divmod(scan_ns, 1_000_000_000)
            header = Record(frame_id=scanner['frame'], stamp=Record(sec=sec, nanosec=nanosec))
            scan = Record(header=header, ranges=array('f', scans[i]), **params)
            assert np.array_equal(scans[i], scan.ranges)
            yield scan, depth, tuple(k), depth_ns, scan_ns


def verify():
    from directional_clearance import evaluate
    params = geometry()
    print('Recorded only. Range limits from 19:55 fixed scan. Info time approximated by depth time.'
          ' Evaluation time set to the later sensor stamp.')
    for name, folder, logfile, digest in CAPTURES:
        issues = {key: Counter() for key in ('forward_issue', 'turn_issue', 'depth_issue')}
        totals = Counter()
        skew = []
        for scan, depth, k, dt, st in paired(folder, logfile, digest, params):
            before, image = deepcopy(scan), depth.tobytes()
            report = evaluate(scan, depth, k, dt, dt, max(dt, st))
            assert scan == before and depth.tobytes() == image
            assert report['turn_issue'], 'Turn cleared despite rear blind area'
            if report['side_gaps']:
                assert report['forward_issue'], 'Unresolved side gap accepted'
            for key, counts in issues.items():
                counts[report[key] or 'clear'] += 1
            for key in ('front_gaps', 'far_supported', 'covered_gaps', 'side_gaps'):
                totals[key] += int(report[key])
            skew.append(abs(dt - st))
        assert len(skew) == 12 and totals['side_gaps'] > 0
        print(json.dumps(dict(scene=name, pairs=len(skew), max_skew_ms=round(max(skew)/1e6, 3),
                              **issues, **totals), sort_keys=True))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without Python optimization to keep evidence checks enabled')
    verify()
