"""Estimate local camera-to-scanner pose from two real stationary captures on LM-003520."""
import json
from pathlib import Path
import sys
import numpy as np
from scipy.spatial.transform import Rotation
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'testing/integration'))
from tf_floor import fit_floor

ROOT = Path.home()/'.local/state/limo-nav'
SESSIONS = [('sensor-tf-6matj7wh','20261215-171145-limo-d6dcfeabcc68.log'),
            ('sensor-tf-b39r1o23','20261215-171319-limo-c372e0fabb28.log')]


def load(folder,log):
    content = (ROOT/log).read_text()
    if 'Serial number: CC136530318' not in content or 'Serial: 2025091100090234' not in content:
        raise ValueError('Sensor identity changed')
    transforms = {}
    for line in content.splitlines():
        if '{"event": "driver_mount"' in line:
            row = json.loads(line[line.index('{'):])
            transforms[row['child']] = row['pose']
    return np.load(ROOT/folder/'depth_scan.npz'), transforms


def floor_basis(n):
    up = np.array(n)/np.linalg.norm(n)
    right = np.cross([0.,0.,1.],up)
    right /= np.linalg.norm(right)
    return np.stack((np.cross(up,right),-right,up))


def band(frame,k,R,origin):
    v,u = np.mgrid[100:420:2,0:640:2]
    z = frame[v,u].astype(float)
    fx,fy,cx,cy = k
    p = np.stack(((u-cx)*z/fx,(v-cy)*z/fy,z),axis=-1)@R.T+origin
    return p[(np.abs(p[:,:,2]-.116)<.02)&(z>.3)&(z<2.5),:2]


def paired(data,R,t):
    start,inc = data['angles']
    for z,stamp in zip(data['z'],data['dt']):
        j = np.argmin(abs(data['st']-stamp))
        if abs(data['st'][j]-stamp)>50e6:
            continue
        r = data['scans'][j]
        a = start+inc*np.arange(len(r))
        ok = np.isfinite(r)&(r>.25)&(r<3)&(abs(a)<1.25)
        laser = np.stack((np.cos(a[ok]),np.sin(a[ok])),axis=1)*r[ok,None]
        yield band(z,data['k'],R,t),laser


def wall(points):
    x,y = points.T
    keep = (x>.65)&(x<1.6)&(y<-.34)&(y>-.5)
    for _ in range(3):
        if keep.sum()<9 or np.ptp(x[keep])<.45:
            raise ValueError('Missing common wall')
        slope,b = np.polyfit(x[keep],y[keep],1)
        keep &= abs(y-slope*x-b)<.016
    return slope,b


def front(points):
    x,y = points.T
    keep = (x>.65)&(x<1.)&(abs(y)<.165)
    if np.sum(keep)<10 or np.ptp(y[keep])<.20:
        raise ValueError('No common case face')
    return np.median(x[keep])


def fit():
    records = [load(*s) for s in SESSIONS]
    frames = records[0][1]
    if frames!=records[1][1]:
        raise ValueError('Changed camera internal geometry')
    floors = [fit_floor(z,p['k']) for p,_ in records for z in p['z']]
    height = np.median([r['height_m'] for r in floors])
    R = floor_basis(np.median([r['up_optical'] for r in floors],axis=0))
    pairs = [list(paired(p,R,[0,0,height])) for p,_ in records]
    if min(map(len,pairs))<6:
        raise ValueError('Insufficient synchronized data')
    angles = [np.arctan(wall(l)[0])-np.arctan(wall(c)[0]) for ps in pairs for c,l in ps]
    yaw = np.median(angles)
    rot = Rotation.from_euler('z',yaw).as_dcm()
    dx = [front(l)-front(c@rot[:2,:2].T) for c,l in pairs[1]]
    dy = []
    for ps in pairs:
        for c,l in ps:
            slope,intercept = wall(l)
            cx,cy = (c@rot[:2,:2].T).T
            select = (cx>.7)&(cx<1.4)&(cy<-.35)&(cy>-.50)
            dy.append(np.median(slope*(cx[select]+np.median(dx))+intercept-cy[select]))
    t = np.array([.103+np.median(dx),np.median(dy),height])
    R = rot@R
    # Invert the measured driver chain. Preserve the baseline between the two lenses.
    child = 'camera_color_optical_frame'
    expected = ['camera_color_frame','camera_depth_frame','camera_link']
    camera_R, camera_t = R,t
    for parent in expected:
        p = frames[child]
        if p[0]!=parent:
            raise ValueError('Unexpected driver tree')
        camera_R = camera_R@Rotation.from_quat(p[4:]).as_dcm().T
        camera_t = camera_t-camera_R@p[1:4]
        child = parent
    return dict(unit='LM-003520',camera_serial='CC136530318',lidar_serial='2025091100090234',
                source='floor, wall and case relative to nominal LiDAR mount',
                floor_samples=len(floors),pair_counts=list(map(len,pairs)),
                yaw_deg=np.degrees(yaw),yaw_span_deg=np.degrees([min(angles),max(angles)]).tolist(),
                dx_span=[min(dx),max(dx)],dy_span=[min(dy),max(dy)],
                camera_link=[*camera_t,*Rotation.from_dcm(camera_R).as_quat()],
                color_optical=[*t,*Rotation.from_dcm(R).as_quat()],
                driver=frames)


if __name__=='__main__':
    print(json.dumps(fit(),indent=2,allow_nan=False))
