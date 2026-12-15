"""Audit only recorded real sensor streams. No graph, device, timer or driver startup."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'testing/integration'))
sys.path.insert(0,str(HERE.parent/'EXP_SCAN_GRID_062'))
from compare import LOGS
from sensor_msgs.msg import LaserScan
from route_runtime import Check
from types import SimpleNamespace as Record
from array import array
import json
import numpy as np
from collections import Counter
import math
from search_map import mapping_copy
from forward_clearance import scan_check

def window(path):
    history=[]
    for row in path.open():
        i=row.find('{"event": "beam_data"')
        if i<0: continue
        data=json.loads(row[i:])
        if data['startup']:continue
        sec,nsec=divmod(data['stamp_ns'],10**9)
        scan=LaserScan()
        scan.header.frame_id=data['frame_id']
        scan.header.stamp.sec=sec
        scan.header.stamp.nanosec=nsec
        for field in ('angle_min','angle_max','angle_increment','range_min','range_max'):
            setattr(scan,field,float(data[field]))
        scan.ranges=array('f',map(float,data.pop('ranges_m')))
        history.append(scan)
        history=history[-6:]
        yield history

def verify(paths):
    for path in paths:
        total=bad=outside=changed=0
        checks=Counter()
        probe=Record(removed=[],last_mapped=0)
        for samples in window(path):
            msg=samples[-1]
            checks[scan_check(msg)['issue']]+=1
            original=msg.ranges.tobytes()
            out,count=mapping_copy(samples)
            assert msg.ranges.tobytes()==original
            if len(samples)<6:
                assert not count and out is None
                continue
            assert out is not None and out.header==msg.header
            probe.evidence=Record(scans=samples)
            Check.verify_copy(probe,out)
            assert probe.removed[-1]==count
            total+=1
            a=np.asarray(msg.ranges)
            b=np.asarray(out.ranges)
            mask=(a!=b)&~(np.isnan(a)&np.isnan(b))
            assert mask.sum()==count and np.isnan(b[mask]).all()
            r=a[mask]
            theta=msg.angle_min+np.arange(len(a))*msg.angle_increment
            ang=theta[mask]
            bad+=int(np.sum(r>=.16))
            assert not bad
            assert np.all(np.abs(ang)>math.radians(120))
            assert np.all((r>=msg.range_min)&np.isfinite(r))
            assert np.all(np.abs(.103+r*np.cos(ang))<.141)
            assert np.all(np.abs(r*np.sin(ang))<.09)
            exterior=(a>=msg.range_min)&(a<=msg.range_max)&((np.abs(.103+a*np.cos(theta))>=.161)|(np.abs(a*np.sin(theta))>=.11))
            assert np.array_equal(a[exterior],b[exterior])
            outside+=int(exterior.sum())
            changed+=count
        print(path.name,total,changed,outside,bad,dict(checks))
if __name__=='__main__':
    print('log matched_scans removed preserved_external boundary_errors forward_checks')
    verify([Path('/evidence')/name for name in LOGS])
