"""Cross-check saved LM-003520 reports, plus beam preservation on recorded scans."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace as Record

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'testing/integration'))
from search_map import mapping_copy

ROOT = Path.home()/'.local/state/limo-nav'


def validate(path):
    text=path.read_text()
    assert 'Traceback' not in text and 'Exit 2' in text
    events=[json.loads(line.split(' ',1)[1]) for line in text.splitlines()
            if line.split(' ',1)[-1].startswith('{"event":')]
    def event(kind):
        return next(e for e in events if e['event']==kind)
    assert event('route_shutdown')['codes']==[0]*5
    wheel=event('link_wheels')
    assert all(wheel[k] for k in ('feedback_complete','stationary_velocity','wheel_counters_constant'))
    assert wheel['error_codes']==[0] and not wheel['motion_authorized']
    result=event('route_result')
    assert result['devices_released'] and not result['mission_authorized']
    folder=Path(result['report']).parent
    data=json.loads((folder/'route.json').read_text())
    assert data['unit']=='LM-003520' and not data['motor_access'] and data['probe_only']
    g=data['grid']
    base=np.array(g['cells']).reshape(g['height'],g['width'])
    ox,oy,yaw=g['origin']
    assert yaw==0 and data['home']==[0,0,0]
    r=g['resolution']
    x,y=int(-ox/r),int(-oy/r)
    rows,cols=np.indices(base.shape)
    cx,cy=ox+r*(cols+.5),oy+r*(rows+.5)
    body=(abs(cx)+r/2<.161)&(abs(cy)+r/2<.11)
    start=(abs(cols-x)<=6)&(abs(rows-y)<=6)
    assert start.sum()==169
    a=data['search_check']
    b=data['search_recheck']
    if 'slam_stamp' in a:
        assert b['slam_stamp']>a['slam_stamp'] and b['grid_stamp']>a['grid_stamp']
    for sample in (a,b):
        assert sample['before']['unknown']==sample['after']['unknown']
        assert sample['before']['occupied']-sample['after']['occupied']==len(sample['corrected'])
        votes={(u,v):n for u,v,n in sample['votes']}
        for u,v in sample['corrected']:
            assert body[v,u] and votes[u,v]>=3
    cells=base.copy()
    for u,v in a['corrected']:
        assert cells[v,u]==100
        cells[v,u]=0
    assert np.array_equal(cells[~body],base[~body])
    assert np.array_equal(cells<0,base<0)
    for arr,key in [(base,'before'),(cells,'after')]:
        assert a[key]==dict(center=int(arr[y,x]),occupied=int((arr[start]>0).sum()),
                            unknown=int((arr[start]<0).sum()),free=int((arr[start]==0).sum()))
    assert np.count_nonzero(cells[start])>0
    if data.get('body_map'):
        assert data['removed_per_scan'] and not a['corrected']
    print(folder.name,a['before'],'->',a['after'], 'unknown wholly behind chassis',
          np.count_nonzero(start & (cells<0) & (cx+r/2<-.161)),'planned',result['round_trip_planned'])


def beam_check():
    sweeps=removed=outside=total=0
    for path in sorted(ROOT.glob('sensor-tf-*/depth_scan.npz')):
        with np.load(path) as capture:
            lo,inc=capture['angles']
            buf=[]
            for ns,row in zip(capture['st'],capture['scans']):
                sec,nanosec=divmod(int(ns),10**9)
                theta=lo+inc*np.arange(len(row))
                msg=Record(header=Record(stamp=Record(sec=sec,nanosec=nanosec),frame_id='laser_link'),
                        ranges=row.copy(),angle_min=lo,angle_increment=inc,angle_max=theta[-1],
                        range_min=.03,range_max=12.)
                buf.append(msg)
                out,count=mapping_copy(buf[-6:])
                assert row.tobytes()==msg.ranges.tobytes()
                if out is None:
                    continue
                diff=~np.isclose(row,out.ranges,equal_nan=True,rtol=0,atol=0)
                assert np.isnan(out.ranges[diff]).all() and int(diff.sum())==count
                x=.103+row*np.cos(theta)
                y=row*np.sin(theta)
                external=(row>0)&((abs(x)>=.161)|(abs(y)>=.11))
                assert not np.any(external&diff)
                assert np.all((abs(x[diff])<.141)&(abs(y[diff])<.090)&(abs(theta[diff])>2*np.pi/3))
                outside+=int(external.sum())
                sweeps+=1
                removed+=count
                total+=len(row)
    assert sweeps and outside and removed
    print(sweeps,'recorded scan windows,',total,'slots,',removed,'interior returns excluded from comparison,',outside,'exterior returns preserved')


if __name__=='__main__':
    for filename in sys.argv[1:]:
        validate(Path(filename))
    beam_check()
