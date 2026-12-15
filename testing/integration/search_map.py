"""LM-003520 mapping copies and stationary start classification. Raw inputs stay intact."""
from collections import Counter, deque
import copy
import math

import numpy as np

from search_course import FreeSpace, current_grid, wrap
import sensor_tf

UNIT = 'LM-003520'
BODY = (.161, .110)
LASER_X = .103
BODY_SCAN = '/mapping/body_scan'
VIRTUAL = '/nav/virtual_map'
SAMPLE_NS = 250_000_000
# LaserScan ranges are float32. Keep a measurement exactly at the 16 cm
# classification boundary even after converting the array to double.
SELF_LIMIT = float(np.float32(.16))


def stamp(msg):
    s = msg.header.stamp
    return s.sec*10**9 + s.nanosec


def window(space, home):
    x, y = space.index(home)
    p = space.pad
    cells = space.cells[max(0,y-p):y+p+1,max(0,x-p):x+p+1]
    if not (0 <= x < space.w and 0 <= y < space.h):
        raise ValueError('Start outside live search map')
    return dict(center=int(space.cells[y,x]), occupied=int((cells > 0).sum()),
                free=int((cells == 0).sum()), unknown=(2*p+1)**2-int((cells >= 0).sum()))


def rear_endpoints(scan):
    """Preserve every valid endpoint. Only short rear beams can support a self-hit."""
    r = np.asarray(scan.ranges, dtype=float)
    a = scan.angle_min + np.arange(r.size)*scan.angle_increment
    if (scan.header.frame_id != 'laser_link' or r.size < 2 or scan.angle_increment <= 0
            or not math.isfinite(scan.range_max)
            or not 0 < scan.range_min < .16 < scan.range_max or not np.isfinite(a).all()
            or not math.isclose(a[-1], scan.angle_max, abs_tol=.002)
            or abs(a[0]+math.pi) > .02 or abs(a[-1]-math.pi) > .02):
        raise ValueError('Unexpected laser geometry')
    near = np.isfinite(r) & (r > 0) & (r <= .40)
    r, a = r[near], a[near]
    x, y = LASER_X + r*np.cos(a), r*np.sin(a)
    match = ((np.abs(a) > math.radians(120)) & (r >= scan.range_min) & (r < SELF_LIMIT)
             & (np.abs(x) < BODY[0]-.02) & (np.abs(y) < BODY[1]-.02))
    return np.flatnonzero(near), np.column_stack((x, y, match))


def mapping_copy(scans):
    """Keep unknown beams unknown. Compare repeated endpoints in the body frame."""
    if len(scans) != 6 or any(not 0 < stamp(b)-stamp(a) <= SAMPLE_NS
                              for a,b in zip(scans,scans[1:])):
        return None, 0
    supports = []
    for msg in scans:
        indices, points = rear_endpoints(msg)
        supports.append(points[points[:,2] == 1,:2])
    out = copy.deepcopy(scans[-1])
    removed = 0
    # One vote per distinct sweep, independent of angular grid size.
    current = supports[-1]
    votes = np.zeros(len(current),dtype=int)
    for history in supports:
        delta = current[:,None,:]-history[None,:,:]
        votes += np.any(np.sum(delta**2,axis=2) < .02**2,axis=1)
    for slot in indices[points[:,2]==1][votes>=3]:
        out.ranges[int(slot)] = float('nan')
        removed += 1
    return out, removed


def classify(live, slam, virtual, home, sweeps, low):
    """Classify a copy. All cells outside the strict interior keep their original values."""
    grid, source, walls = map(FreeSpace, (live, slam, virtual))
    for other in (source, walls):
        offset = (np.array([grid.x,grid.y]) - [other.x,other.y])/grid.res
        if (abs(grid.res-.05) > 1e-6 or abs(other.res-grid.res) > 1e-7
                or any(abs(g.s) > 1e-7 or abs(g.c-1) > 1e-7 for g in (grid,other))
                or not np.allclose(offset, np.rint(offset), atol=1e-5, rtol=0)):
            raise ValueError('Misaligned or rotated map layers')
    c, s = math.cos(home[2]), math.sin(home[2])
    def index(x, y):
        return grid.index((home[0]+c*x-s*y, home[1]+s*x+c*y))
    counts = Counter()
    veto = {index(x,y) for x,y in low}
    for hits in sweeps:
        seen = set()
        for x,y,match in hits:
            (seen if match else veto).add(index(x,y))
        counts.update(seen)  # each sweep counts at most once per cell
    corrected = []
    out = None
    half = .5*grid.res*(abs(c)+abs(s))
    for (i,j), votes in sorted(counts.items()):
        if (votes < 3 or (i,j) in veto or not 0 <= i < grid.w or not 0 <= j < grid.h
                or grid.cells[j,i] != 100):
            continue
        x, y = grid.x+(i+.5)*grid.res, grid.y+(j+.5)*grid.res
        dx, dy = x-home[0], y-home[1]
        # All four cell corners must lie within the unpadded rectangle.
        if (abs(c*dx+s*dy)+half >= BODY[0] or abs(c*dy-s*dx)+half >= BODY[1]):
            continue
        def value(layer):
            u,v = layer.index((x,y))
            return layer.cells[v,u] if 0 <= u < layer.w and 0 <= v < layer.h else None
        if value(source) != 100 or value(walls) != -1:
            continue
        if out is None:
            out = copy.deepcopy(live)
        out.data[j*grid.w+i] = 0
        corrected.append([i,j])
    return out if out is not None else live, corrected, [[i,j,n] for (i,j),n in sorted(counts.items())]


class StartEvidence:
    """Pair the live map with its virtual-wall layer and recheck scan-time robot poses."""
    def __init__(self, node, tf, unit, opened):
        from nav_msgs.msg import OccupancyGrid
        from rclpy.qos import DurabilityPolicy, QoSProfile
        self.node, self.tf, self.unit, self.opened = node, tf, unit, opened
        self.layers = {}
        self.scans = deque(maxlen=6)
        self.clouds = deque(maxlen=4)
        self.report = {}
        def receive(topic):
            def callback(msg):
                self.layers[topic] = msg
            return callback
        for topic in ('/map', VIRTUAL):
            node.create_subscription(OccupancyGrid, topic, receive(topic),
                                     QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))

    def observe(self, msg):
        if self.scans and stamp(msg) <= stamp(self.scans[-1]):
            self.scans.clear()
        self.scans.append(msg)

    def view(self, live, home, now, *, full_scan=True):
        from rclpy.time import Time
        from sensor_msgs_py import point_cloud2
        from tf2_ros import TransformException
        before = window(FreeSpace(live), home)
        self.report = dict(before=before, after=before, corrected=[], reason='', votes=[])
        def keep(reason):
            self.report['reason'] = reason
            return live
        if self.unit != UNIT or len(self.scans) < 3 or not self.clouds:
            return keep('Waiting for unit, scans and depth')
        if not full_scan:
            return live
        slam, walls = self.layers.get('/map'), self.layers.get(VIRTUAL)
        self.report.update(slam_stamp=stamp(slam) if slam else None,grid_stamp=stamp(live),
                           virtual_stamp=stamp(walls) if walls else None)
        if (slam is None or walls is None or abs(stamp(walls)-stamp(live)) > 50_000_000
                or not all(current_grid(stamp(m),self.opened,now) for m in (live,slam,walls))):
            return keep('Missing or unpaired SLAM and virtual maps')
        for topic, owner in (('/map','slam_toolbox'),('/map_live','live_map'),(VIRTUAL,'live_map'),
                             ('/depth/low_obstacles','depth_obstacles')):
            if [x.node_name for x in self.node.get_publishers_info_by_topic(topic)] != [owner]:
                return keep('Unexpected map or obstacle source '+topic)
        scans = list(self.scans)
        if (self.node.count_publishers('/scan') != 1
                or not 0 <= now-stamp(scans[-1]) <= SAMPLE_NS
                or not 0 <= now-stamp(self.clouds[-1]) <= SAMPLE_NS
                or stamp(scans[0]) <= self.opened or now-stamp(scans[0]) > 1_000_000_000
                or stamp(scans[-1])-stamp(scans[0]) < 100_000_000):
            return keep('Missing or stale range evidence')
        try:
            # Ask TF at the actual source times, including the SLAM snapshot.
            # Do not project a later, different pose onto old occupancy.
            mount = self.tf.lookup_transform('base_link','laser_link',Time())
            if not sensor_tf.same(sensor_tf.pose(mount), [LASER_X,0.,-.034,0.,0.,0.,1.]):
                return keep('Unexpected laser mount')
            for sample in (slam,live,*scans,*self.clouds):
                frame = self.tf.lookup_transform('map','base_link',Time.from_msg(sample.header.stamp))
                t,q = frame.transform.translation, frame.transform.rotation
                yaw = math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
                if (not math.dist(home[:2],(t.x,t.y)) < .001 or not abs(wrap(home[2]-yaw)) < .002):
                    return keep('Start pose changed')
            low = []
            for cloud in self.clouds:
                if cloud.header.frame_id != 'base_footprint':
                    return keep('Unexpected depth obstacle frame')
                if cloud.width*cloud.height:
                    xy = point_cloud2.read_points_numpy(cloud,field_names=('x','y')).reshape(-1,2)
                    if not np.isfinite(xy).all():
                        return keep('Invalid depth obstacle')
                    low.extend(xy[(np.abs(xy) < .3).all(axis=1)])
            sweeps = [rear_endpoints(scan)[1] for scan in scans]
            result, corrected, votes = classify(live,slam,walls,home,sweeps,low)
        except (ValueError,TransformException) as exc:
            return keep(str(exc))
        self.report.update(after=window(FreeSpace(result), home), corrected=corrected, votes=votes,
                           stamps=[stamp(scan) for scan in scans],low_near=len(low))
        return result
