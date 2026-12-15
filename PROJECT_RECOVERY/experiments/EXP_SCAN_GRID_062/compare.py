"""Cross-check full-circle logs with different numbers of readings in each sweep."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import json
import math
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'testing/integration'))
from course_clearance import LIMITS, sector

LOGS = ('20261215-195548-limo-b77799285db6.log',
        '20261215-195845-limo-d60547dbe3a7.log',
        '20261215-195910-limo-09a1babd3abd.log')
ROOT = Path.home()/'.local/state/limo-nav'


def scan(path, fixed):
    events = defaultdict(list)
    text = path.read_text()
    assert 'Serial: 2025091100090234' in text and 'Scan Frequency: 10.00Hz' in text
    assert 'Traceback' not in text and 'no physical drive' in text
    for line in text.splitlines():
        start = line.find('{"event":')
        if start>=0:
            row = json.loads(line[start:])
            events[row['event']].append(row)
    owner, = events['scanner_ownership']
    release, = events['scanner_released']
    assert owner['label']=='LM-003520' and owner['network']=='none'
    assert all(owner[k]==v for k,v in release.items() if k!='event')
    result, = events['steady_scan']
    if path.name!=LOGS[0]:
        setup, = events['scan_profile']
        expected=json.loads((HERE.parent/'EXP_SCAN_WIDTH_023/fixture.json').read_text())['config']['effective_parameters']
        assert setup['parameters']==dict(expected,fixed_resolution=fixed)
    readings = [row for row in events['beam_data'] if not row['startup']]
    n = len(readings)
    assert n==result['scans'] and n>=100 and result['motion_authorized'] is False
    assert all(b['stamp_ns']>a['stamp_ns'] for a,b in zip(readings,readings[1:]))
    slots = Counter()
    arcs, gaps, rears, nearest, front, lateral = [], [], [], [], [], defaultdict(list)
    for row in readings:
        assert 0<=row['age_s']<=LIMITS.max_age_s
        values = list(map(float,row['ranges_m']))
        slots[len(values)]+=1
        assert sector(dict(row,ranges_m=values),LIMITS,True)[1]=='lidar_stop'
        assert abs(row['angle_min']+math.pi)<1e-5
        assert abs(row['angle_min']+row['angle_increment']*(len(values)-1)-math.pi)<1e-5
        # Both endpoints describe the same direction. Keep the nearer valid one
        # for counts. The unmodified ranges above determine the actual veto.
        valid = {}
        for i,r in enumerate(values):
            if row['range_min']<=r<=row['range_max']:
                a = math.degrees(row['angle_min']+i*row['angle_increment'])
                if abs(abs(a)-180)<.001:
                    a = -180.
                valid[a] = min(r,valid.get(a,r))
                if 30<abs(a)<110:
                    lateral[math.floor(a/5)].append(r)
        forward = sorted(a for a in valid if abs(a)<=30)
        front.extend(valid[a] for a in forward)
        width = max(v-u for u,v in zip([-30]+forward,forward+[30]))
        assert round(width,2)==row['gaps']['front'][0]
        gaps.append(width)
        far=[a for a,r in valid.items() if r>LIMITS.stop_range_m]
        arcs.append(360-(max(far)-min(far)))
        back=[r for a,r in valid.items() if abs(a)>=140]
        nearest.append(min(back))
        rears.append(sum(r>LIMITS.stop_range_m for r in back))
    assert n==result['gap_counts']['turn'] and max(nearest)<=LIMITS.stop_range_m
    assert min(front)>LIMITS.stop_range_m
    blocked=sum(g>LIMITS.max_unobserved_gap_deg for g in gaps)
    assert blocked==result['gap_counts']['front']
    assert round(median(arcs),2)==result['rear_visibility']['median_rear_arc_deg']
    assert (set(slots)=={430})==fixed
    summary=dict(log=path.name,slots=dict(slots),scans=n,stale=result['stale'],
                 rear_arc_deg=round(median(arcs),2),turn_veto=n,front_gap_count=blocked,
                 front_max_gap_median_deg=round(median(gaps),2),min_front_m=round(min(front),3),
                 rear_beyond_40cm=sum(rears),max_rear_beyond_40cm_per_scan=max(rears),
                 rear_nearest_mm=[round(1000*f(nearest)) for f in (min,max)])
    return summary,{k:median(v) for k,v in lateral.items() if len(v)>=n}


def compare():
    runs,profiles=zip(*(scan(ROOT/name,i!=1) for i,name in enumerate(LOGS)))
    keys=set.intersection(*(set(p) for p in profiles))
    spreads=[max(p[k] for p in profiles)-min(p[k] for p in profiles) for k in keys]
    return dict(captures=runs,common_side_bins=len(keys),side_median_spread_mm=round(1000*median(spreads),1),
                side_max_spread_mm=round(1000*max(spreads),1),motion_authorized=False)


if __name__=='__main__':
    print(json.dumps(compare(),indent=2))
