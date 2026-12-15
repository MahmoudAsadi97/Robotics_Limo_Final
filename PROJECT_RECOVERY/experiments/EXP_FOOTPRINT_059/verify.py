"""Recount cells from a saved 059 measurement and cross-check its combined session log."""
import json
from pathlib import Path
import sys
import numpy as np


def check(log):
    lines=log.read_text().splitlines()
    events=[json.loads(line.split(' ',1)[1]) for line in lines if line.split(' ',1)[-1].startswith('{"event":')]
    def last(key):
        return next(e for e in reversed(events) if e['event']==key)
    result=last('route_result')
    shutdown=[e['codes'] for e in events if e['event']=='route_shutdown']
    if shutdown or log.name.startswith('20261215-182832-'):
        assert shutdown==[[0]*5], shutdown
    wheels=last('link_wheels')
    assert result['devices_released'] and result['stationary'] and not result['mission_authorized']
    assert wheels['feedback_complete'] and wheels['stationary_velocity'] and wheels['wheel_counters_constant']
    assert not wheels['error_codes'] or wheels['error_codes']==[0]
    assert not any('Traceback (most recent call last)' in line for line in lines)
    data=json.loads(Path(result['report']).with_name('route.json').read_text())
    assert data['motor_access'] is False and data['unit']=='LM-003520'
    report=data['footprint_check']
    stages=report['stages']
    assert stages[-1]['static_clearing'] and stages[-1]['obstacle_clearing']
    assert np.allclose(np.abs(report['footprint']),[.171,.12],atol=1e-5)
    assert np.allclose(np.abs(report['body']),[.161,.11],atol=1e-5)
    base=np.array(stages[0]['cells'])
    res=report['resolution']
    ox,oy=report['origin']
    j,i=np.indices(base.shape)
    outside=((ox+(i+1)*res<-.171)|(ox+i*res>.171)|
             (oy+(j+1)*res<-.12)|(oy+j*res>.12))
    for stage in stages:
        cells=np.asarray(stage['cells'])
        assert cells[int(-oy/res),int(-ox/res)]==stage['center']
        original=outside&(base==100)
        assert np.count_nonzero(original&(cells==100))==stage['retained_outside']
        assert np.count_nonzero(original&(cells!=100))==stage['lost_outside']
        assert np.count_nonzero(outside&(base==-1)&(cells==0))==stage['unknown_outside_to_free']
    assert [s['center'] for s in stages]==[e['center'] for e in events if e['event']=='footprint_stage']
    print(log.name, [s['center'] for s in stages], 'exterior losses', stages[-1]['lost_outside'],
          'boundary losses',stages[-1]['lost_boundary'],'both plans',result['round_trip_planned'])


if __name__=='__main__':
    for name in sys.argv[1:]:
        check(Path(name))
