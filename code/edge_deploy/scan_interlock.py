"""Pure post-monitor scan-validity interlock. Serialize calls and publication in one executor.

The caller publishes a full zero on rejection and periodically while inhibited. Every monitor
command passes through filter_command. The interlock stores no commands. An unstamped Twist
queued before rearm can arrive after it; command age or provenance needs a separate check.
A finite front return demonstrates usable sensor data only. Clearance, other publishers and braking need
independent controls.
"""
import math
from numbers import Real

NS = 1_000_000_000
FRONT_HALF_ANGLE = math.radians(30.0)
ZERO = (0.0,) * 6


def finite_number(value):
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)


class ScanInterlock:
    def __init__(self, expected_frame='laser_link', max_age_s=0.25, min_front_returns=1):
        if not isinstance(expected_frame, str) or not expected_frame.strip():
            raise ValueError('expected_frame must identify the verified scanner frame')
        if not finite_number(max_age_s) or max_age_s * NS < 1:
            raise ValueError('max_age_s must be positive and representable in nanoseconds')
        if type(min_front_returns) is not int or min_front_returns < 1:
            raise ValueError('min_front_returns must be a positive integer')
        self.expected_frame = expected_frame
        self.max_age_ns = int(max_age_s * NS)
        self.min_front_returns = min_front_returns
        self.armed = False
        self.reason = 'awaiting_scan'
        self._source_ns = 0
        self._received_ns = None
        self._ros_ns = 0
        self._mono_ns = 0
        self._fault_ns = 0

    def _fault(self, reason, *, preserve_boundary=False):
        self.armed = False
        self._received_ns = None
        if not preserve_boundary:
            self._fault_ns = self._ros_ns
        self.reason = reason
        return False

    def _advance(self, ros_now_ns, monotonic_ns):
        if type(ros_now_ns) is not int or ros_now_ns <= 0 or type(monotonic_ns) is not int or monotonic_ns < 0:
            return self._fault('invalid_clock')
        if ros_now_ns < self._ros_ns or monotonic_ns < self._mono_ns:
            return self._fault('clock_regression')
        self._ros_ns, self._mono_ns = ros_now_ns, monotonic_ns
        if self._received_ns is not None:
            if ros_now_ns - self._source_ns > self.max_age_ns:
                return self._fault('scan_stale')
            if monotonic_ns - self._received_ns > self.max_age_ns:
                return self._fault('scan_receipt_timeout')
        return True

    def _payload_error(self, scan):
        if scan.header.frame_id != self.expected_frame:
            return 'wrong_frame'
        start, end, step = scan.angle_min, scan.angle_max, scan.angle_increment
        lower, upper = scan.range_min, scan.range_max
        if not all(finite_number(v) for v in (start, end, step, lower, upper)):
            return 'invalid_scan_geometry'
        values = scan.ranges
        last_center = start + (len(values) - 1) * step
        if (len(values) < 3 or not (0 < lower < upper and start < end and step > 0)
                or abs(last_center - end) > 0.51 * step + 1e-6):
            return 'invalid_scan_geometry'
        # Declared field of view must bracket both sector edges. Float roundoff is
        # negligible here. The last indexed center may be one bin inside the edge.
        roundoff = min(step, 1e-7)
        if (step > FRONT_HALF_ANGLE + roundoff or start > -FRONT_HALF_ANGLE + roundoff
                or end < FRONT_HALF_ANGLE - roundoff or last_center < FRONT_HALF_ANGLE - step):
            return 'front_sector_not_covered'
        supported = 0
        for index, value in enumerate(values):
            if not isinstance(value, Real) or isinstance(value, bool):
                return 'invalid_scan_payload'
            if lower <= value <= upper and abs(start + index * step) <= FRONT_HALF_ANGLE + 1e-7:
                supported += 1
        return None if supported >= self.min_front_returns else 'insufficient_front_returns'

    def on_scan(self, scan, *, ros_now_ns, monotonic_ns):
        """Return whether this newly received scan can support arming. Never arm on receipt."""
        if not self._advance(ros_now_ns, monotonic_ns):
            return False
        try:
            stamp = scan.header.stamp
            if type(stamp.sec) is not int or type(stamp.nanosec) is not int or not 0 <= stamp.nanosec < NS:
                return self._fault('invalid_source_stamp')
            source_ns = stamp.sec * NS + stamp.nanosec
            if source_ns <= 0 or not 0 <= ros_now_ns - source_ns <= self.max_age_ns:
                return self._fault('stale_or_future_source_stamp')
            if source_ns <= self._source_ns or source_ns <= self._fault_ns:
                # Queued scans from before a latched fault cannot move that fault's
                # time forward indefinitely. A regression against a cached good scan
                # is a new fault, including while waiting for explicit rearm.
                return self._fault('replayed_or_pre_fault_scan', preserve_boundary=self._received_ns is None)
            error = self._payload_error(scan)
        except (AttributeError, TypeError, ValueError, OverflowError):
            return self._fault('malformed_scan')
        if error:
            return self._fault(error)
        self._source_ns, self._received_ns = source_ns, monotonic_ns
        self.reason = 'armed' if self.armed else 'ready_for_rearm'
        return True

    def rearm(self, *, ros_now_ns, monotonic_ns):
        """Explicit authorization from the caller after a fresh scan. Emits no command."""
        if not self._advance(ros_now_ns, monotonic_ns) or self._received_ns is None:
            return False
        self.armed = True
        self.reason = 'armed'
        return True

    def tick(self, *, ros_now_ns, monotonic_ns):
        """Return true only while armed and fresh. Call periodically even without messages."""
        return self._advance(ros_now_ns, monotonic_ns) and self.armed

    def filter_command(self, components, *, ros_now_ns, monotonic_ns):
        """Filter one new (linear x,y,z, angular x,y,z) command. No command is retained."""
        if not self.tick(ros_now_ns=ros_now_ns, monotonic_ns=monotonic_ns):
            return ZERO
        try:
            values = tuple(components)
            if len(values) == 6 and all(finite_number(v) for v in values):
                return values
        except (TypeError, ValueError, OverflowError):
            pass
        self._fault('invalid_command')
        return ZERO
