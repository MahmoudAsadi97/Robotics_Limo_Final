"""Cross-check stationary hardware evidence against the private capture logs."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'testing/integration'))
from sensor_tf import serial_issues

def read(path):
    lines=path.read_text().splitlines()
    events={}
    for line in lines:
        if ' {"event": ' in line:
            data=json.loads(line[line.index('{"event": '):])
            events.setdefault(data['event'],[]).append(data)
    assert not any('Traceback (most recent call last)' in line for line in lines)
    assert not any(k in events for k in ('attended_approval','physical_driver_start','mission_finished'))
    inventory,=events['physical_inventory']
    label=inventory['unit']['label']
    assert label=='LM-003520' and inventory['action']=='live-check' and not inventory['commissioned']
    assert not serial_issues(label,lines)
    folder,=[Path(line.split('Local session: ',1)[1]) for line in lines if 'Local session: ' in line]
    assert json.loads((folder/'release.json').read_text())['passed']
    assert json.loads((folder/'end.json').read_text())['live']['phase']=='Blocked before chassis startup'
    wheel,=events['wheel_feedback']
    assert all(wheel[k] for k in ('feedback_complete','stationary_velocity','wheel_counters_constant'))
    assert wheel['error_codes']==[0] and not wheel['motion_authorized']
    assert len(events['physical_inputs'])>=9
    for report in events['physical_inputs']:
        assert not report['mounts']['missing'] and report['stop_sources']==['limo_touch_stop']
        assert not report['mounts']['absolute_mount_verified']
    result,=events['preflight_result']
    assert not result['motion_authorized'] and set(result['turn_checks'])=={'lidar_stop'}
    assert result['turn_checks']['lidar_stop']==result['scan_gaps']['turn']
    print(path.name,folder.name,result['turn_checks']['lidar_stop'],result['scan_gaps'].get('front',0),
          result['camera_filter']['evaluated'],round(result['max_camera_age_s']*1000),
          str(result['stale_camera_polls'])+'/'+str(result['camera_polls']))

if __name__=='__main__':
    print('log capture turn_veto front_gaps evaluated max_age_ms stale_polls')
    for argument in sys.argv[1:]:
        read(Path(argument))
