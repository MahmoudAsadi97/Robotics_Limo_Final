"""Measure object visibility from completed local scans. No ROS or device I/O."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'EXP_LIDAR_MOUNT_053'))
from mount_report import HALF_LENGTH, HALF_WIDTH, LASER_X, STOP, digest, read_log, widest_gap


def median_profile(r, fraction=.5):
    return np.array([np.median(col[col>0]) if np.count_nonzero(col)>=len(col)*fraction else np.nan
                     for col in r.T])


def read(path):
    unit, a, r, counts = read_log(path)
    if counts['stale'] or len(r)<70:
        raise ValueError(f'Insufficient fresh samples in {path}')
    if not np.all(np.diff(a)>0) or not np.isclose(a[-1]-a[0],2*np.pi,atol=1e-5):
        raise ValueError('Need a full scanner grid')
    # Both ±180° slots describe the same direction. Count it once per sweep,
    # retaining the nearest nonzero return if both slots are populated.
    r[:,0] = np.where((r[:,0]>0)&(r[:,-1]>0), np.minimum(r[:,0],r[:,-1]),
                      np.maximum(r[:,0],r[:,-1]))
    return unit, a[:-1], r[:,:-1], counts


def stats(path, scan, reference, observed):
    unit, a, r, counts = scan
    x = r*np.cos(a)
    report = dict(unit=unit,log=path.name,sha256=digest(path),scans=len(r),
                  stale=counts['stale'],forward_gaps=counts['gap_counts'].get('front',0),
                  full_gaps=counts['gap_counts'].get('turn',0))
    for sign, side in [(1,'front'),(-1,'rear')]:
        k = sign*np.cos(a)>=np.cos(np.deg2rad(10))
        rr = r[:,k]
        xx = sign*x[:,k]
        info = dict(close_scans=int(np.any((rr>0)&(rr<=STOP),axis=1).sum()),
                    beyond_40cm_rays=int((rr>STOP).sum()),
                    beyond_40cm_scans=int(np.any(rr>STOP,axis=1).sum()),
                    three_beyond_40cm_scans=int(((rr>STOP).sum(axis=1)>=3).sum()))
        for key, dist in [('reference',reference),('measured',observed)]:
            hit = np.abs(xx-dist)<=.05
            info[key+'_scans'] = int((hit.sum(axis=1)>=3).sum())
            info[key+'_rays_median'] = float(np.median(hit.sum(axis=1)))
        report[side] = info
    gaps = [widest_gap(np.degrees(a[row>STOP])) for row in r]
    report['longest_arc_without_distant_return_median_deg'] = round(float(np.median(gaps)),2)
    # Measure the arc specifically at the rear seam. In a cluttered room
    # the largest arc can be elsewhere. A sweep with no distant ray anywhere
    # cannot establish the location of a rear shadow.
    rear_arcs = []
    for row in r:
        bearings = np.degrees(a[row>STOP])
        if bearings.size:
            rear_arcs.append(360. - np.ptp(bearings))
    near = (r>0)&(r<=STOP)
    inside = (np.abs(LASER_X+x)<=HALF_LENGTH)&(np.abs(r*np.sin(a))<=HALF_WIDTH)
    report['mount'] = dict(rear_arc_samples=len(rear_arcs),
            rear_arc_median_deg=round(float(np.median(rear_arcs)),2) if rear_arcs else None,
            near_rays=int(near.sum()),inside_nominal_outline=int((near&inside).sum()))
    return report


def object_face(scan):
    _, a, r, _ = scan
    mid = np.abs(np.degrees(a))<=10.
    x = r*np.cos(a)
    obs = x[:,mid]
    d = obs[obs>0]
    if not d.size:
        raise ValueError('Front reference has no measurements')
    center = float(np.median(d))
    # Describe the contiguous face intersecting the scanner centre. The
    # measured distance never replaces the operator-entered test distance.
    good = (np.abs(x-center)<=.025).mean(axis=0)>=.65
    i = np.flatnonzero(good & (np.abs(np.degrees(a))<30))
    runs = [g for g in np.split(i,np.flatnonzero(np.diff(i)>1)+1) if len(g)>=3
            and a[g[0]]<=0<=a[g[-1]]]
    if len(runs)!=1:
        raise ValueError('No single continuous front surface at zero degrees')
    run = runs[0]
    lower, upper = a[run[[0,-1]]]
    return dict(axial_median_m=round(center,4),angular_slots=len(run),
                bearing_limits_deg=np.round(np.degrees([lower,upper]),2).tolist(),
                apparent_span_m=round(float(center*(np.tan(upper)-np.tan(lower))),3))


def compare_profile(ref, other):
    if ref[0]!=other[0] or not np.array_equal(ref[1],other[1]):
        raise ValueError('Unit or angular grid changed')
    deg = np.degrees(ref[1])
    v = [median_profile(obs[2]) for obs in (ref,other)]
    change = np.abs(v[0]-v[1])
    summary = {}
    for key, mask in [('right',(-110<=deg)&(deg<=-55)),
                      ('left',(55<=deg)&(deg<=110)),('rear',np.abs(deg)>=140)]:
        delta = change[mask & np.isfinite(change)]
        summary[key] = dict(common_persistent_slots=len(delta),
                median_shift_mm=round(float(np.median(delta)*1000),1) if len(delta) else None,
                within_20mm=int((delta<=.020).sum()))
    return summary


def analyse(paths, reference):
    scans = {name:read(p) for name,p in paths.items()}
    f = scans['front']
    face = object_face(f)
    return dict(front_reported_m=reference,face=face,measurements={
            name:stats(paths[name],s,reference,face['axial_median_m']) for name,s in scans.items()},
            changes_from_front={name:compare_profile(f,s) for name,s in scans.items() if name!='front'},
            motion_authorized=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','front','rear','removed'):
        parser.add_argument('--'+name,type=Path,required=name=='front')
    parser.add_argument('--reference',type=float,default=.75)
    args = parser.parse_args()
    paths = {k:v for k,v in vars(args).items() if isinstance(v,Path)}
    print(json.dumps(analyse(paths,args.reference),indent=2,allow_nan=False))
