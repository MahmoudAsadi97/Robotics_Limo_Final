"""Directional clearance on LM-003520. No velocity output or map mutation.

Straight travel needs a fresh registered depth image, a visible floor and both
flanks. A camera may corroborate a front gap only throughout the gap from the
nose out to the slow boundary. Any yaw needs the entire raw turn sweep too.
"""
from collections import deque
import math
import time

import numpy as np

from course_clearance import LIMITS, sector
from forward_clearance import FRONT_M, OPTICAL, SIDE_DEG, depth_check, scan_check
from sensor_tf import COLOR, LASER, LINKS

UNIT = 'LM-003520'
AGE_NS = int(LIMITS.max_age_s * 1e9)
SKEW_NS = int(LIMITS.max_rgb_scan_skew_s * 1e9)
INFO = '/camera/color/camera_info'
DEPTH = '/camera/depth/image_raw'
LASER_X = LINKS[LASER][1][0]
LASER_Z = LINKS[LASER][1][2] - LINKS['base_footprint'][1][2]
NOSE = .161
HALF = math.radians(LIMITS.front_half_angle_deg)
SPAN = math.radians(SIDE_DEG)
MAX_GAP = math.radians(LIMITS.max_unobserved_gap_deg)


def stamp(msg):
    s = msg.header.stamp
    return s.sec*10**9 + s.nanosec


def _rotation():
    x,y,z,w = OPTICAL[3:]
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])


ROTATION = _rotation()


def _supported(depth, k, left, right, near):
    """Project the whole laser-plane patch conservatively into the optical frame.

    Use a bounding pixel rectangle for the projected arc, including a one-pixel
    border. Require every pixel to see beyond the farthest optical Z. No filling
    holes, using adjacent time samples, or extending through the blind strip.
    """
    fx,fy,cx,cy = k
    theta = np.linspace(left, right, 2+math.ceil((right-left)/.001))
    c,s = np.cos(theta), np.sin(theta)
    inner = (NOSE-LASER_X)/c if near else np.full_like(c,LIMITS.stop_range_m)
    radii = np.vstack((inner, np.full_like(c,FRONT_M)))
    xyz = np.stack((LASER_X+radii*c, radii*s, np.full_like(radii,LASER_Z)),axis=-1)
    camera = (xyz.reshape(-1,3)-OPTICAL[:3]) @ ROTATION
    x,y,z = camera.T
    if np.min(z) <= 0:
        return False
    u,v = fx*x/z+cx, fy*y/z+cy
    x0,x1 = math.floor(u.min())-1, math.ceil(u.max())+1
    y0,y1 = math.floor(v.min())-1, math.ceil(v.max())+1
    if x0 < 0 or y0 < 0 or x1 >= depth.shape[1] or y1 >= depth.shape[0]:
        return False
    patch = depth[y0:y1+1,x0:x1+1]
    return bool(np.all(np.isfinite(patch) & (patch > z.max()+.02) & (patch <= 8.)))


def raw_check(scan):
    """Raw stops take priority over gaps. Never discount a near side return."""
    base = scan_check(scan)
    issue = base['stand_issue']
    if (issue or scan.header.frame_id != LASER or
            abs(scan.angle_min+math.pi) > .02 or abs(scan.angle_max-math.pi) > .02):
        return issue or 'incomplete_scan_geometry'
    return None


def _gaps(scan):
    ranges = np.asarray(scan.ranges, dtype=float)
    a = scan.angle_min + np.arange(len(ranges))*scan.angle_increment
    ok = ((np.abs(a)<=SPAN) & np.isfinite(ranges) &
          (ranges >= scan.range_min) & (ranges <= scan.range_max))
    rays = np.r_[-SPAN, a[ok], SPAN]
    # Keep gaps straddling a boundary intact. A virtual boundary isn't a ray.
    for i in np.flatnonzero(np.diff(rays) > MAX_GAP):
        yield rays[i], rays[i+1]


def blocked(reason):
    return dict(forward_issue=reason, turn_issue=reason, depth_issue=reason,
                front_gaps=0, side_gaps=0, far_supported=0, covered_gaps=0,
                valid_until_ns=0, skew_ms=None)


def evaluate(scan, depth, k, depth_ns, info_ns, now_ns):
    """Return observation evidence. Authorization and map checks are separate."""
    ts = (stamp(scan), depth_ns, info_ns)
    if min(ts) <= 0 or now_ns < max(ts) or now_ns-min(ts) >= AGE_NS:
        return blocked('stale_or_future_pair')
    if max(ts)-min(ts) > SKEW_NS:
        return blocked('unsynchronized_depth')
    report = blocked('invalid_scan')
    report.update(skew_ms=round((max(ts)-min(ts))/1e6,2), valid_until_ns=min(ts)+AGE_NS)
    raw = raw_check(scan)
    floor = depth_check(depth,k)
    report['depth_issue'] = floor['issue']
    if raw and raw not in ('front_too_close','side_too_close','incomplete_proximity_coverage'):
        report.update(forward_issue=raw, turn_issue=raw)
        return report
    fields = {key:getattr(scan,key) for key in
              ('angle_min','angle_max','angle_increment','range_min','range_max')}
    fields.update(frame_id=scan.header.frame_id,ranges_m=list(scan.ranges))
    _, turn = sector(fields, LIMITS, turning=True)
    if any(0 < r < scan.range_min for r in scan.ranges):
        turn = 'return_below_sensor_minimum'
    for left,right in _gaps(scan):
        if left < -HALF or right > HALF:
            report['side_gaps'] += 1
            continue
        report['front_gaps'] += 1
        if not floor['issue'] and _supported(depth,k,left,right,False):
            report['far_supported'] += 1
            if _supported(depth,k,left,right,True):
                report['covered_gaps'] += 1
    issue = raw or floor['issue']
    if not issue and report['covered_gaps'] < report['front_gaps']:
        issue = ('near_field_unobserved' if report['far_supported']==report['front_gaps']
                 else 'front_unobserved')
    if not issue and report['side_gaps']:
        issue = 'side_unobserved'
    report.update(forward_issue=issue, turn_issue=turn or issue)
    return report


def veto(report, linear, yaw, now_ns):
    """Classify the *actual* bounded velocity. Even a shallow arc sweeps corners."""
    if not math.isfinite(linear) or not math.isfinite(yaw) or linear < 0:
        return 'reverse_or_invalid_velocity'
    if linear == yaw == 0:
        return None
    if not report:
        return 'missing_directional_evidence'
    if not report.get('valid_until_ns'):
        return report.get('forward_issue') or 'invalid_directional_evidence'
    if not 0 < report['valid_until_ns']-now_ns <= AGE_NS:
        return 'stale_directional_evidence'
    key = 'turn_issue' if yaw else 'forward_issue'
    if key not in report or 'forward_issue' not in report:
        return 'incomplete_directional_evidence'
    return report[key] or report['forward_issue'] or report.get('depth_issue')


class Pairs:
    """One bounded history per process. Never reuse a previous verdict on new data."""
    def __init__(self):
        self.depths = deque(maxlen=8)
        self.infos = deque(maxlen=8)
        self.last = 0

    def depth(self,msg):
        self.depths.append(msg)

    def info(self,msg):
        self.infos.append(msg)

    def scan(self,msg):
        ts = stamp(msg)
        if ts <= self.last:
            return blocked('out_of_order_scan')
        self.last = ts
        if not self.depths or not self.infos:
            return blocked('waiting_for_depth')
        # A depth closest to the laser may be too far from the calibration.
        # Minimize the span of all three capture stamps together.
        candidates = ((d,i) for d in self.depths for i in self.infos)
        def span(pair):
            ds,cs = map(stamp,pair)
            return (max(ts,ds,cs)-min(ts,ds,cs),abs(ts-ds),-ds)
        d,i = min(candidates,key=span)
        if any(m.header.frame_id != COLOR or (m.width,m.height)!=(640,480) for m in (i,d)):
            return blocked('unregistered_depth')
        if (d.encoding not in ('16UC1','32FC1') or d.is_bigendian
                or d.step != (1280 if d.encoding=='16UC1' else 2560)
                or len(d.data) != d.height*d.step or len(i.k)!=9):
            return blocked('invalid_depth_layout')
        mm = d.encoding=='16UC1'
        z = np.frombuffer(d.data,dtype='<u2' if mm else '<f4').reshape(480,640)
        if mm:
            z = z.astype(np.float32)*.001
        k = (i.k[0],i.k[4],i.k[2],i.k[5])
        return evaluate(msg,z,k,stamp(d),stamp(i),time.time_ns())


class CommandClearance:
    """Direct raw subscriptions, separate from the dashboard and SLAM streams."""
    def __init__(self,node,on_update):
        from sensor_msgs.msg import CameraInfo, Image, LaserScan
        from rclpy.qos import qos_profile_sensor_data
        self.node = node
        self.pairs = Pairs()
        self.report = None
        self.deadline = 0
        self.on_update = on_update
        node.create_subscription(CameraInfo,INFO,self.pairs.info,qos_profile_sensor_data)
        node.create_subscription(Image,DEPTH,self.pairs.depth,qos_profile_sensor_data)
        node.create_subscription(LaserScan,'/scan',self.sample,qos_profile_sensor_data)

    def sample(self,msg):
        self.report = blocked('direction_check_failed')
        try:
            if any(self.node.count_publishers(t)!=1 for t in (INFO,DEPTH,'/scan')):
                self.report = blocked('sensor_source_conflict')
            else:
                self.report = self.pairs.scan(msg)
        finally:
            self.deadline = time.monotonic_ns()+self.report['valid_until_ns']-time.time_ns()
            self.on_update()

    def issue(self,linear,yaw):
        reason = veto(self.report,linear,yaw,time.time_ns())
        if (linear or yaw) and time.monotonic_ns() >= self.deadline:
            return reason or 'direction_timeout'
        return reason

