"""Single-sample proximity diagnostics for LM-003520. No motion authorization.

The caller checks device identity, timestamps, synchronization and supervision.
The floor result is for a straight forward corridor only. The separate stand
result assumes independent physical support with every wheel off the floor.
Neither establishes rear clearance, turn clearance or absolute calibration.
"""
import math

import numpy as np

from course_clearance import LIMITS, number, sector
from sensor_tf import profile


FRONT_M = max(.60, LIMITS.slow_range_m)
SIDE_DEG = 120.
# Registered color intrinsics recorded in EXP_SENSOR_TF_056 at 640 x 480.
CAMERA_K = (488.6075, 488.6075, 316.0279, 212.4729)
OPTICAL = profile('LM-003520')['color_optical']


def scan_check(msg):
    """Keep the original forward sector veto. Never fill gaps or discard near hits."""
    out = dict(issue='invalid_scan', stand_issue='invalid_scan', front_m=None,
               left_m=None, right_m=None, front_gap_deg=None, front_count=0,
               left_count=0, right_count=0)
    try:
        scan = {k: getattr(msg, k) for k in ('angle_min', 'angle_max', 'angle_increment',
                                            'range_min', 'range_max')}
        scan.update(frame_id=msg.header.frame_id, ranges_m=list(msg.ranges))
    except (AttributeError, TypeError):
        return out
    front, veto = sector(scan, LIMITS, turning=False)
    if veto and veto not in ('front_unobserved', 'lidar_stop'):
        return dict(out, issue=veto, stand_issue=veto)
    half = math.radians(LIMITS.front_half_angle_deg)
    span = math.radians(SIDE_DEG)
    hits = {'front': [], 'left': [], 'right': []}
    above_min = True
    for i, r in enumerate(scan['ranges_m']):
        a = scan['angle_min'] + i * scan['angle_increment']
        if abs(a) > span or not number(r):
            continue
        if 0 < r < scan['range_min']:
            above_min = False
        if scan['range_min'] <= r <= scan['range_max']:
            area = 'front' if abs(a) <= half else ('left' if a > 0 else 'right')
            hits[area].append((a, r))

    for area, start, end in [('front', -half, half), ('left', half, span), ('right', -span, -half)]:
        rays = hits[area]
        angles = [start] + [a for a, _ in rays] + [end]
        out[area+'_gap_deg'] = round(math.degrees(max(b-a for a, b in zip(angles, angles[1:]))), 3)
        out[area+'_count'] = len(rays)
        out[area+'_m'] = min((r for _, r in rays), default=None)

    # Sector boundaries are not rays. Account for gaps that straddle ±30°.
    angles = [-span] + [a for area in ('right', 'front', 'left')
                        for a, _ in hits[area]] + [span]
    gap = math.degrees(max(b-a for a, b in zip(angles, angles[1:])))
    out['max_gap_deg'] = round(gap, 3)
    # A stand check only detects nearby objects. It still needs usable returns
    # across the front and both sides, even though no floor travel is possible.
    proximity = None
    if not above_min:
        proximity = 'return_below_sensor_minimum'
    elif front is not None and front <= FRONT_M + 1e-6:
        proximity = 'front_too_close'
    elif any(out[key] is not None and out[key] <= LIMITS.stop_range_m + 1e-6
             for key in ('left_m', 'right_m')):
        proximity = 'side_too_close'
    elif gap > 15.:
        proximity = 'incomplete_proximity_coverage'
    out['stand_issue'] = proximity
    out['issue'] = veto or proximity
    if not out['issue'] and gap > LIMITS.max_unobserved_gap_deg:
        out['issue'] = 'side_unobserved'
    return out


def depth_check(depth, k):
    """Check registered optical Z in metres. Never fit a new floor to an obstacle."""
    out = dict(issue='invalid_depth', stand_issue='invalid_depth', nearest_m=None,
               valid_fraction=0., floor_fraction=0.)
    if (not isinstance(depth, np.ndarray) or depth.shape != (480, 640)
            or depth.dtype != np.float32):
        return out
    try:
        k = np.asarray(k, dtype=float)
    except (TypeError, ValueError, OverflowError):
        return out
    if (k.shape != (4,) or not np.isfinite(k).all()
            or not np.allclose(k, CAMERA_K, atol=1., rtol=0.)):
        return dict(out, issue='unexpected_intrinsics', stand_issue='unexpected_intrinsics')

    valid = np.isfinite(depth) & (depth > 0) & (depth <= 8.)
    # A good global return rate can hide a blank stripe across the path.
    tiles = valid[120:408, 172:460].reshape(6, 48, 6, 48).mean(axis=(1, 3))
    out['valid_fraction'] = round(float(tiles.mean()), 4)
    out['min_tile_fraction'] = round(float(tiles.min()), 4)
    if valid.any():
        out['nearest_m'] = float(depth[valid].min())
    missing = 'depth_coverage_missing' if tiles.mean() < .60 or tiles.min() < .25 else None
    # Do not subtract a floor on the stand. The camera height has changed.
    close = out['nearest_m'] is not None and out['nearest_m'] <= FRONT_M + 1e-6
    out['stand_issue'] = 'depth_too_close' if close else missing

    # Project onto the fixed profile's vertical axis. Use the same 12 mm
    # residual band as tf_floor. A new plane, even if flat, is not clearance.
    fx, fy, cx, cy = k
    _, _, h, x, y, z, w = OPTICAL
    u = (np.arange(640, dtype=np.float32) - cx) / fx
    v = (np.arange(480, dtype=np.float32) - cy) / fy
    up = 2*(x*z-w*y)*u + 2*(y*z+w*x)*v[:, None] + (1-2*(x*x+y*y))
    height = h + up * np.where(valid, depth, 0.)
    floor = valid & (np.abs(height) <= .012)
    # Only the observed floor strip is checked. The nearest blind area and
    # image rows below the registration boundary provide no clearance evidence.
    roi = np.s_[352:400, 128:512]
    strip = floor[roi].reshape(2, 24, 8, 48).mean(axis=(1, 3))
    out['floor_fraction'] = round(float(strip.mean()), 4)
    out['min_floor_tile_fraction'] = round(float(strip.min()), 4)
    # Reject even narrow near returns above or below the expected floor.
    off_floor = valid & ~floor & (depth <= FRONT_M + .05)
    out['near_off_floor_pixels'] = int(off_floor.sum())
    if out['near_off_floor_pixels']:
        out['issue'] = 'near_depth_off_floor'
    elif missing:
        out['issue'] = missing
    elif (valid[roi] & ~floor[roi]).any():
        out['issue'] = 'inconsistent_floor_depth'
    elif strip.mean() < .60 or strip.min() < .35:
        out['issue'] = 'floor_coverage_missing'
    else:
        out['issue'] = None
    return out
