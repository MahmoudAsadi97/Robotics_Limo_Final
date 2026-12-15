"""Geometry check on a new acquisition at the unchanged front-case placement."""
from fit_mount import ROOT, np, paired, front, wall, Rotation, Path, json
from hashlib import sha256

unit = json.loads((Path(__file__).resolve().parents[3]/'testing/integration/mounts/LM-003520.json').read_text())
path = ROOT/'sensor-tf-4yr7ebaj'/'depth_scan.npz'
pose = unit['color_optical']
rot = Rotation.from_quat(pose[3:]).as_dcm()
translation = np.array(pose[:3])-[.103,0,0]
err = []
with np.load(path) as data:
    for c,l in paired(data, rot, translation):
        ca,cb = wall(c)
        la,lb = wall(l)
        err.append([front(c),front(l),ca+cb,la+lb])
if len(err)<6:
    raise ValueError('Insufficient paired samples for independent validation')
a,b,c,d = np.asarray(err).T
print(json.dumps(dict(validation_file=str(path),sha256=sha256(path.read_bytes()).hexdigest(),
      same_placement=True,paired_observations=len(err),
      case_camera_m=float(np.median(a)),case_lidar_m=float(np.median(b)),
      case_median_absolute_difference_mm=float(np.median(abs(a-b))*1000),
      wall_at_one_metre_median_absolute_difference_mm=float(np.median(abs(c-d))*1000),
      absolute_mount_verified=False),indent=2,allow_nan=False))
