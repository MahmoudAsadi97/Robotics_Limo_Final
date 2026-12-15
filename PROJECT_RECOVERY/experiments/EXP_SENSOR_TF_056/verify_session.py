"""Check the held-out sensor and dashboard logs from this stationary unit."""
import json
from pathlib import Path
from hashlib import sha256
root = Path.home()/'.local/state/limo-nav'
tf_log = root/'20261215-171851-limo-c6d9bb00b7a3.log'
live_log = root/'20261215-172016-limo-3209502fb2d5.log'


def get(path, key):
    rows = []
    for line in path.read_text().splitlines():
        if 'Traceback (most recent call last)' in line:
            raise ValueError('Traceback in '+str(path))
        idx = line.find('{"event": "'+key+'"')
        if idx>=0:
            rows.append(json.loads(line[idx:]))
    if not rows:
        raise ValueError('Missing '+key)
    return rows


def check(status):
    if (status['missing'] or status['publishers']!=['camera','limo_course_sensor_export']
            or set(status['successes'])!={'/scan','/camera/color/image_raw','/camera/color/camera_info','/camera/depth/image_raw'}
            or min(status['successes'].values())<8 or status['motion_authorized'] or status['absolute_mount_verified']):
        raise ValueError('Inconsistent sensor verification')
    return status['successes']


def verify():
    summary=get(tf_log,'tf_result')[-1]
    if (not summary['tf_connected'] or not summary['floor_consistent'] or summary['motion_authorized']
            or not get(tf_log,'tf_sensors_released')[-1]['checked']):
        raise ValueError('Missing physical checks')
    measurements = check(get(tf_log,'tf_validation')[-1])
    during = [check(row['mounts']) for row in get(live_log,'physical_inputs')]
    decision = get(live_log,'preflight_result')[-1]
    if (decision['motion_authorized'] or not decision['issues']
            or any('Missing base_link' in i or 'mount verification' in i for i in decision['issues'])):
        raise ValueError('Unexpected preflight result')
    return dict(tf_check=measurements,repeat=summary,dashboard_reports=len(during),
                dashboard_final=during[-1],other_blockers=decision['issues'],
                logs={p.name:sha256(p.read_bytes()).hexdigest() for p in (tf_log,live_log)})


if __name__=='__main__':
    print(json.dumps(verify(),indent=2))
