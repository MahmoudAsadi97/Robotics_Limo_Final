"""Summarize five seconds of native LiDAR returns in the scanner frame."""
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'testing/replay'))
from replay_gate import Limits, number, sector

LIMITS = Limits(**json.loads((ROOT / 'PROJECT_RECOVERY/config/safety.example.json').read_text()))
SECTOR_NAMES = ('front', 'front_left', 'left', 'rear_left', 'rear', 'rear_right', 'right', 'front_right')
SHORT_RETURN_M = .065
UNAVAILABLE = 'missing, misframed or stale LiDAR'


class RearVisibility:
    """Diagnostic only. A near reflection can hide space farther down the ray."""
    def __init__(self):
        self.full_scans = 0
        self.widths = []
        self.bands = {key: dict(near_scans=0, distant_rays=0, three_distant_scans=0)
                      for key in ('left', 'center', 'right')}

    def observe(self, beams):
        self.full_scans += 1
        # ±180° are one bearing. Keep its nearest valid reading in this
        # analysis only. Neither the raw message nor the gate input changes.
        seam = min((beams.pop(a) for a in (-180., 180.) if a in beams), default=None)
        if seam is not None:
            beams[-180.] = seam
        distant = []
        near = set()
        counts = Counter()
        for angle, distance in beams.items():
            far = distance > LIMITS.stop_range_m
            if far:
                distant.append(angle)
            if abs(angle) < 140:
                continue
            band = 'center' if abs(angle) >= 170 else ('left' if angle > 0 else 'right')
            if far:
                counts[band] += 1
            else:
                near.add(band)
        for band, row in self.bands.items():
            row['near_scans'] += int(band in near)
            row['distant_rays'] += counts[band]
            row['three_distant_scans'] += int(counts[band] >= 3)
        if not distant:
            return None
        # A distant endpoint lies directly on the seam, splitting the arc.
        start, end = (180., 180.) if -180. in distant else (max(distant), min(distant)+360.)
        self.widths.append(end-start)
        if end-start > LIMITS.max_unobserved_gap_deg:
            return tuple(round(v,2) for v in (end-start,start,end))
        return None

    def report(self):
        return dict(full_scans=self.full_scans, no_distant_scans=self.full_scans-len(self.widths),
                    beyond_m=LIMITS.stop_range_m, center_half_deg=10, outer_half_deg=40,
                    median_rear_arc_deg=round(median(self.widths),2) if self.widths else None,
                    bands={k:dict(v) for k,v in self.bands.items()})


class ScanClearance:
    def __init__(self):
        self.sectors = {
            name: dict(center_deg_ccw=(45*i+180) % 360-180, scans_observed=0, valid_returns=0,
                       scans_with_short_return=0, scans_at_stop_range=0, per_scan_min_m_span=None)
            for i, name in enumerate(SECTOR_NAMES)
        }
        self.count = 0
        self.first_stamp = None
        self.short_beams = {name: [] for name in SECTOR_NAMES}
        self.short_bin_scans = Counter()
        self.last_stamp = None
        self.last_veto = UNAVAILABLE
        self.nearest_sector = None
        self.forward_checks = Counter()
        self.gaps = Counter()
        self.widest = {}
        self.latest_gap = {}
        self.forward_gap = None
        self.rear_arc = None
        self.visibility = RearVisibility()

    def observe(self, scan, stamp_ns):
        if self.first_stamp is None:
            self.first_stamp = stamp_ns
        self.count += 1
        self.last_stamp = stamp_ns
        self.nearest_sector = None
        self.latest_gap = {}
        self.forward_gap = None
        self.rear_arc = None
        _, reason = sector(scan, LIMITS, turning=True)
        self.last_veto = reason
        if scan['frame_id'] != LIMITS.expected_scan_frame:
            self.last_veto = UNAVAILABLE
            return
        if reason == 'invalid_scan':
            return
        # A near return takes priority in sector(). Record coverage separately
        # so the first fault cannot hide blind angles. Never change the veto.
        _, front = sector(scan, LIMITS, turning=False)
        self.forward_checks[front or 'clear'] += 1
        observed = []
        beams = {}
        minima = {}
        short_beams = Counter()
        short_bins = set()
        for i, distance in enumerate(scan['ranges_m']):
            if not number(distance) or not scan['range_min'] <= distance <= scan['range_max']:
                continue
            rad = scan['angle_min'] + i*scan['angle_increment']
            if -math.pi <= rad <= math.pi:
                observed.append(rad)
            angle = math.degrees(rad)
            # LaserScan angles use float32. Normalize the seam for diagnostics.
            bearing = math.copysign(180., angle) if abs(abs(rad)-math.pi)<1e-5 else angle
            beams[bearing] = distance
            name = SECTOR_NAMES[int((angle+22.5) % 360 // 45)]
            minima[name] = min(distance, minima.get(name, math.inf))
            self.sectors[name]['valid_returns'] += 1
            if distance <= SHORT_RETURN_M:
                short_beams[name] += 1
                center = int((angle+5) % 360 // 10) * 10
                short_bins.add((center+180) % 360-180)
        self.nearest_sector = min(minima, key=minima.get, default=None)
        # Display only. The rear arc joins the two ends of the scanner grid.
        # Every close return is still passed unchanged to both sector checks.
        last_angle = scan['angle_min'] + (len(scan['ranges_m'])-1)*scan['angle_increment']
        if abs(scan['angle_min']+math.pi)<1e-5 and abs(last_angle-math.pi)<1e-5:
            self.rear_arc = self.visibility.observe(beams)
        for area,span in [('turn',math.pi),('front',math.radians(LIMITS.front_half_angle_deg))]:
            angles = [-span]+[a for a in observed if -span <= a <= span]+[span]
            gap,a,b = max((b-a,a,b) for a,b in zip(angles,angles[1:]))
            self.latest_gap[area] = tuple(round(math.degrees(x),2) for x in (gap,a,b))
            if area=='front' and gap > math.radians(LIMITS.max_unobserved_gap_deg):
                self.forward_gap = self.latest_gap[area]
            self.gaps[area] += int(gap > math.radians(LIMITS.max_unobserved_gap_deg))
            if area not in self.widest or gap > self.widest[area][0]:
                self.widest[area] = (gap,a,b)
        for name in SECTOR_NAMES:
            self.short_beams[name].append(short_beams[name])
        self.short_bin_scans.update(short_bins)
        for name, distance in minima.items():
            row = self.sectors[name]
            row['scans_observed'] += 1
            row['scans_with_short_return'] += int(distance <= SHORT_RETURN_M)
            row['scans_at_stop_range'] += int(distance <= LIMITS.stop_range_m)
            span = row['per_scan_min_m_span'] or [distance, distance]
            row['per_scan_min_m_span'] = [min(distance, span[0]), max(distance, span[1])]

    def report(self, now_ns):
        age = None if self.last_stamp is None else now_ns - self.last_stamp
        reason = self.last_veto if age is not None and 0 <= age <= int(LIMITS.max_age_s*1e9) else UNAVAILABLE
        sectors = {}
        for name, row in self.sectors.items():
            span = row['per_scan_min_m_span']
            counts = self.short_beams[name]
            sectors[name] = dict(row, per_scan_min_m_span=[round(v, 3) for v in span] if span else None,
                                 median_short_beams_per_scan=median(counts) if counts else None)
        return dict(event='scan_clearance', scope='LiDAR turn check only', frame=LIMITS.expected_scan_frame,
                    forward_checks=dict(self.forward_checks),scans_with_gaps=dict(self.gaps),
                    widest_gap_deg={k:dict(width=round(math.degrees(g),2),start=round(math.degrees(a),2),
                                           end=round(math.degrees(b),2)) for k,(g,a,b) in self.widest.items()},
                    scans_received=self.count, sector_width_deg=45, first_scan_stamp_ns=self.first_stamp,
                    latest_scan_stamp_ns=self.last_stamp,
                    latest_scan_age_ms=round(age / 1e6, 1) if age is not None else None,
                    latest_turn_veto=reason, stop_range_m=LIMITS.stop_range_m,
                    rear_visibility=self.visibility.report(),
                    diagnostic_short_range_m=SHORT_RETURN_M, sectors=sectors,
                    short_return_scans_by_10deg_center=dict(sorted(self.short_bin_scans.items())))


def main():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import LaserScan

    rclpy.init(args=[])
    node = rclpy.create_node('limo_readonly_turn_clearance', enable_rosout=False, start_parameter_services=False)
    observer = ScanClearance()

    def receive(msg):
        stamp = msg.header.stamp
        scan = {k: getattr(msg, k) for k in ('angle_min', 'angle_max', 'angle_increment', 'range_min', 'range_max')}
        scan.update(frame_id=msg.header.frame_id, ranges_m=list(msg.ranges))
        observer.observe(scan, stamp.sec*10**9 + stamp.nanosec)

    try:
        node.create_subscription(LaserScan, '/scan', receive, qos_profile_sensor_data)
        end = time.monotonic() + 5
        while rclpy.ok() and time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=max(0., min(.1, end-time.monotonic())))
        summary = observer.report(node.get_clock().now().nanoseconds)
        print(json.dumps(summary, indent=2, allow_nan=False))
        return 2 if summary['latest_turn_veto'] else 0
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    sys.exit(main())
