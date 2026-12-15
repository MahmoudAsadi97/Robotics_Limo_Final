"""Correlate a freshly stamped intent with its one permitted, monitor-filtered response.

The producer must stamp at original intent/observation generation. A fresh wrapper around
old input is indistinguishable from an authentic new request. Call methods serially.
"""
from scan_interlock import ScanInterlock, ZERO, finite_number


def components(values):
    try:
        vector = tuple(values)
        if len(vector) == 6 and all(finite_number(value) for value in vector):
            return vector
    except (TypeError, ValueError, OverflowError):
        pass
    return None


class StampedScanInterlock:
    def __init__(self, *, max_age_s=0.25, expected_frame='laser_link'):
        self._scan = ScanInterlock(max_age_s=max_age_s, expected_frame=expected_frame)
        self._epoch_ns = 0
        self._last_source_ns = 0
        self._pending = None
        self._last_output = None
        self.reason = 'awaiting_scan'

    def on_scan(self, scan, **clock):
        ok = self._scan.on_scan(scan, **clock)
        if not ok:
            self._pending = self._last_output = None
        self.reason = self._scan.reason
        return ok

    def rearm(self, **clock):
        self._pending = self._last_output = None
        ok = self._scan.rearm(**clock)
        if ok:
            self._epoch_ns = clock['ros_now_ns']
        self.reason = self._scan.reason
        return ok

    def _active(self, clock):
        if self._scan.tick(**clock):
            return True
        self._pending = self._last_output = None
        self.reason = self._scan.reason
        return False

    def _reject(self, reason):
        self._pending = self._last_output = None
        self.reason = reason
        return None

    def _fresh_stamp(self, stamp_ns, now_ns):
        return (type(stamp_ns) is int and self._epoch_ns < stamp_ns <= now_ns
                and now_ns - stamp_ns <= self._scan.max_age_ns)

    def offer(self, stamp_ns, vector, **clock):
        """Return the request to send to the monitor. None means emit a full zero locally."""
        if not self._active(clock):
            return None
        values = components(vector)
        if values is None or values == ZERO:
            return self._reject('invalid_or_zero_request')
        if not self._fresh_stamp(stamp_ns, clock['ros_now_ns']) or stamp_ns <= self._last_source_ns:
            return self._reject('stale_future_or_replayed_request')
        self._last_source_ns = stamp_ns
        self._pending = stamp_ns, clock['monotonic_ns'], values
        self.reason = 'awaiting_monitor'
        return values

    def filtered(self, stamp_ns, vector, **clock):
        """Every response is single-use. The monitor may only attenuate individual axes."""
        if not self._active(clock):
            return ZERO
        values = components(vector)
        self._last_output = None
        pending, self._pending = self._pending, None
        if values is None or values == ZERO:
            self.reason = 'invalid_or_zero_monitor_result'
            return ZERO
        if (pending is None or stamp_ns != pending[0] or not self._fresh_stamp(stamp_ns, clock['ros_now_ns'])
                or clock['monotonic_ns'] - pending[1] > self._scan.max_age_ns):
            self.reason = 'uncorrelated_or_stale_monitor_result'
            return ZERO
        if any(abs(out) > abs(req) or out * req < 0 for out, req in zip(values, pending[2])):
            self.reason = 'monitor_result_exceeds_request'
            return ZERO
        self._last_output = pending[:2]
        self.reason = 'fresh_correlated_result'
        return values

    def tick(self, **clock):
        """False requests an explicit zero even when scans are healthy but commands fall silent."""
        if not self._active(clock) or self._last_output is None:
            return False
        stamp, first_receipt = self._last_output
        if (not self._fresh_stamp(stamp, clock['ros_now_ns'])
                or clock['monotonic_ns'] - first_receipt > self._scan.max_age_ns):
            self._last_output = None
            self.reason = 'command_silence'
            return False
        return True
