"""Score recorded LaserScan rows against the stationary front-box and left-wall geometry."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median


def percentile(values, fraction):
    ordered = sorted(values)
    return ordered[math.ceil(fraction * len(ordered)) - 1]


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def rays(row):
    limits = [row.get(k) for k in ('angle_min', 'angle_max', 'angle_increment', 'range_min', 'range_max')]
    if row.get('frame_id') != 'laser_link' or not all(number(v) for v in limits):
        raise ValueError('unexpected_frame_or_geometry')
    start, end, inc, low, high = limits
    ranges = row.get('ranges_m')
    if (not isinstance(ranges, list) or len(ranges) < 2 or not (inc > 0 and end > start and 0 <= low < high)
            or abs(start + (len(ranges) - 1) * inc - end) > inc + 1e-5
            or row.get('beams', len(ranges)) != len(ranges)):
        raise ValueError('inconsistent_geometry')
    if any(v is not None and (not number(v) or not low <= v <= high) for v in ranges):
        raise ValueError('invalid_range_encoding')
    return [(math.degrees(start + i * inc), r) for i, r in enumerate(ranges)]


def fit_line(samples, expected_normal):
    points = [(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a, r in samples]
    cx = sum(x for x, _ in points) / len(points)
    cy = sum(y for _, y in points) / len(points)
    xx = sum((x - cx) ** 2 for x, _ in points)
    yy = sum((y - cy) ** 2 for _, y in points)
    xy = sum((x - cx) * (y - cy) for x, y in points)
    normal = 0.5 * math.atan2(2 * xy, xx - yy) + math.pi / 2
    nx, ny = math.cos(normal), math.sin(normal)
    distance = cx * nx + cy * ny
    if distance < 0:
        nx, ny, distance = -nx, -ny, -distance
        normal += math.pi
    errors = [abs(x * nx + y * ny - distance) for x, y in points]
    angle_error = abs(math.remainder(math.degrees(normal) - expected_normal, 360))
    return distance, math.degrees(normal), angle_error, percentile(errors, 0.9)


def reject(reason):
    return {'supported': False, 'reason': reason}


def contiguous(beam, center, matches):
    lo = hi = center
    while lo > 0 and matches(*beam[lo - 1]):
        lo -= 1
    while hi + 1 < len(beam) and matches(*beam[hi + 1]):
        hi += 1
    return lo, hi


def front_box(beam):
    def forward(a, r):
        return r * math.cos(math.radians(a))

    center = min(range(len(beam)), key=lambda i: abs(beam[i][0]))
    seed = [forward(a, r) for a, r in beam if abs(a) <= 8 and r is not None]
    if len(seed) < 5 or abs(beam[center][0]) > 1.5:
        return reject('front_seed_unknown')
    # The median of central returns anchors the connected candidate plane.
    near_axis = [forward(a, r) for a, r in beam if abs(a) <= 3 and r is not None]
    if not near_axis:
        return reject('front_center_unknown')
    anchor = median(near_axis)
    tolerance = max(0.025, 0.035 * anchor)

    def near(a, r):
        return r is not None and abs(a) <= 50 and abs(forward(a, r) - anchor) <= tolerance

    if not near(*beam[center]):
        return reject('front_center_unknown')
    lo, hi = contiguous(beam, center, near)
    face = beam[lo:hi + 1]
    inner = [a for a, _ in face if abs(a) <= 8]
    if len(inner) < 5 or min(inner) >= 0 or max(inner) <= 0:
        return reject('insufficient_front_face')
    a0, a1 = face[0][0], face[-1][0]
    if not (8 <= a1 - a0 <= 80 and abs((a1 + a0) / 2) <= 8):
        return reject('front_edges_too_wide_narrow_or_offset')
    distance, _, angle_error, residual = fit_line(face, 0)
    if angle_error > 12 or residual > max(0.025, 0.03 * distance):
        return reject('front_face_slanted_or_irregular')
    # A missing flank is unknown. A near-to-far transition must be visible on each side.
    contrast = max(0.10, 0.15 * anchor)
    for edge, step in ((lo, -1), (hi, 1)):
        count = 0
        for i in range(edge + step, -1 if step < 0 else len(beam), step):
            a, r = beam[i]
            if abs(a - beam[edge][0]) > 8:
                break
            if r is None:
                count = 0
                continue
            if forward(a, r) - anchor < contrast:
                break
            count += 1
            if count == 3:
                break
        if count < 3:
            return reject('front_flank_contrast_unverified')
    return dict(supported=True, distance_m=distance, normal_error_deg=angle_error,
                edge_angles_deg=[a0, a1], face_beams=len(face), residual_p90_m=residual)


def left_wall(beam):
    center = min(range(len(beam)), key=lambda i: abs(beam[i][0] - 90))
    if abs(beam[center][0] - 90) > 1.5 or beam[center][1] is None:
        return reject('left_center_unknown')
    lo, hi = contiguous(beam, center, lambda a, r: abs(a - 90) <= 15 and r is not None)
    wall = beam[lo:hi + 1]
    central = [a for a, _ in wall if abs(a - 90) <= 8]
    if (len(wall) < 12 or wall[-1][0] - wall[0][0] < 20 or not central
            or min(central) >= 90 or max(central) <= 90):
        return reject('insufficient_left_wall_span')
    distance, normal, angle_error, residual = fit_line(wall, 90)
    if angle_error > 12 or residual > max(0.025, 0.03 * distance):
        return reject('left_wall_slanted_or_irregular')
    # A circular perimeter can look planar within a few centimetres on a narrow arc.
    # Test the observed radial shape against the fitted plane and a constant-radius alternative.
    mean_range = sum(r for _, r in wall) / len(wall)
    constant_sse = sum((r - mean_range) ** 2 for _, r in wall)
    plane_sse = sum((r - distance / math.cos(math.radians(a - normal))) ** 2 for a, r in wall)
    if constant_sse <= 1e-12 or plane_sse > 0.75 ** 2 * constant_sse:
        return reject('left_line_indistinguishable_from_constant_radius')
    return dict(supported=True, distance_m=distance, normal_error_deg=angle_error,
                arc_deg=[wall[0][0], wall[-1][0]], wall_beams=len(wall), residual_p90_m=residual)


def summarize(outcomes, reference):
    distances = [out['distance_m'] for out in outcomes if out['supported']]
    d = median(distances) if distances else None
    deviations = [abs(v - d) for v in distances]
    stable_count = sum(v <= max(0.05, 0.08 * d) for v in deviations)
    supported = stable_count >= 3 and stable_count >= 0.8 * len(outcomes)
    comparison = None
    if reference is not None and d is not None:
        error = abs(d - reference)
        tolerance = max(0.05, 0.10 * reference)
        comparison = dict(reference_m=reference, signed_error_m=d - reference, error_m=error, tolerance_m=tolerance,
                          within_tolerance=error <= tolerance, supported=supported)
    return dict(supported=supported, observations=len(distances), stable_observations=stable_count,
                median_distance_m=d, reference_m=reference, comparison=comparison,
                reasons=dict(Counter(out['reason'] for out in outcomes if not out['supported'])))


def score(rows, front_reference=None, left_reference=None):
    for ref in (front_reference, left_reference):
        if ref is not None and (not number(ref) or ref <= 0):
            raise ValueError('reference must be a positive finite distance in metres')
    front, left = [], []
    for row in rows:
        try:
            beam = rays(row)
        except (ValueError, AttributeError) as exc:
            f = l = reject(str(exc))
        else:
            f, l = front_box(beam), left_wall(beam)
        front.append(f)
        left.append(l)
    fsum, lsum = summarize(front, front_reference), summarize(left, left_reference)
    stable_joint = 0
    for f, l in zip(front, left):
        if all(o['supported'] and abs(o['distance_m'] - s['median_distance_m']) <= max(0.05, 0.08 * s['median_distance_m'])
               for o, s in ((f, fsum), (l, lsum))):
            stable_joint += 1
    geometry_ok = stable_joint >= 3 and stable_joint >= 0.8 * len(rows)
    comparisons = [s['comparison'] for s in (fsum, lsum) if s['comparison'] is not None and s['supported']]
    if not geometry_ok:
        status = 'geometry_inconclusive'
    elif any(not c['within_tolerance'] for c in comparisons):
        status = 'geometry_consistent_reference_mismatch'
    elif len(comparisons) == 2:
        status = 'geometry_consistent_both_references_within_tolerance'
    elif comparisons:
        status = 'geometry_consistent_one_reference_within_tolerance'
    else:
        status = 'geometry_consistent_without_independent_metric_reference'
    return dict(status=status, rows=len(rows), stable_joint_rows=stable_joint, front_box=fsum, left_wall=lsum,
                geometry_consistent=geometry_ok, per_scan=[dict(front_box=f, left_wall=l) for f, l in zip(front, left)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('result', type=Path)
    parser.add_argument('--front-m', type=float, help='independent LiDAR-center distance to front box face, metres')
    parser.add_argument('--left-m', type=float, help='independent perpendicular LiDAR-center distance to left wall, metres')
    options = parser.parse_args()
    result = json.loads(options.result.read_text())
    if (result.get('experiment_id') != 'EXP_SCAN_009' or result.get('mode') != 'capture-approved'
            or result.get('physical_scan_passed') is not True):
        parser.error('expected a completed EXP_SCAN_009 physical scan stream with passing acquisition checks')
    print(json.dumps(score(result['rows'], options.front_m, options.left_m), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
