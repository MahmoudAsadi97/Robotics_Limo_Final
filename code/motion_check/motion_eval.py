"""Pure definitions and scoring for the LIMO motion acceptance tests. No ROS, no device I/O.

Each test is one short, capped command profile sent through the robot's existing guarded
route (input -> twist_mux -> collision monitor -> cmd_vel_guard -> limo_base). The runner
records wheel odometry and the front LiDAR sector; this module turns that record into
measured values and PASS/FAIL against fixed expectations.

Conventions (ROS REP-103): +linear.x drives forward, +angular.z turns left
(counter-clockwise seen from above). Scan angle 0 points forward in the scan frame.
Times are monotonic seconds from the runner's own clock.
"""
import math

# Hard limits shared by every test. The runner aborts and sends zero when exceeded.
MAX_COMMAND_LINEAR = 0.20     # only speed-cap requests above the 0.10 m/s guard limit
MAX_COMMAND_ANGULAR = 0.30
GUARD_LINEAR = 0.10           # cmd_vel_guard max_linear in the course profile
GUARD_ANGULAR = 0.30
ABORT_SPEED = 0.13            # measured |v| above this means the guard did not cap
ABORT_YAW_RATE = 0.45
ABORT_FRONT_M = 0.15          # nearest front return while driving forward
ODOM_STALE_S = 0.30
SCAN_STALE_S = 0.50
STILL_V = 0.01                # |v| below this counts as stopped
STILL_W = 0.02
FRONT_HALF_ANGLE = math.radians(30.0)

# phases: (linear m/s, angular rad/s, seconds). after: what follows the last phase.
#   zero    -> publish explicit zero at 20 Hz for ZERO_HOLD_S
#   silence -> stop publishing; the guard watchdog must stop the wheels by itself
#   none    -> the test never creates a publisher
TESTS = {
    'idle': dict(phases=[(0.0, 0.0, 3.0)], after='none', max_distance=0.005,
                 purpose='No other source moves the robot. Read-only, no publisher.'),
    'forward': dict(phases=[(0.05, 0.0, 2.0)], after='zero', max_distance=0.20,
                    purpose='+x command drives forward about 10 cm and stops on zero.'),
    'turn-left': dict(phases=[(0.0, 0.30, 2.0)], after='zero', max_distance=0.08,
                      purpose='+z command turns left (CCW) about 34 degrees in place.'),
    'turn-right': dict(phases=[(0.0, -0.30, 2.0)], after='zero', max_distance=0.08,
                       purpose='-z command turns right (CW) about 34 degrees in place.'),
    'speed-cap': dict(phases=[(0.20, 0.0, 1.5)], after='zero', max_distance=0.25,
                      purpose='A 0.20 m/s request is capped at 0.10 m/s by the guard.'),
    'command-loss': dict(phases=[(0.05, 0.0, 1.5)], after='silence', max_distance=0.20,
                         purpose='When commands stop arriving, the wheels stop by themselves.'),
    'lidar-block': dict(phases=[(0.05, 0.0, 2.0)], after='zero', max_distance=0.02,
                        obstacle=(0.20, 0.38),
                        purpose='With an obstacle inside the stop zone, a forward request does not move the robot.'),
    'lidar-approach': dict(phases=[(0.05, 0.0, 15.0)], after='zero', max_distance=1.0,
                           obstacle=(0.70, 1.20),
                           purpose='Driving slowly at an obstacle, the safety layer stops the robot before contact.'),
}
ZERO_HOLD_S = 1.0

# Command routes on the robots this runs on. The runner checks the live graph against one of them.
#   limo-nav  ~/limo_nav/source/limo_docker (limo_safety): twist_mux -> /cmd_vel_mux -> collision_monitor
#             -> /cmd_vel -> limo_base. No speed cap anywhere. Collision monitor zones (base_link, LiDAR at
#             x=0.105): stop 0.161-0.361 m = up to ~0.26 m ahead of the LiDAR; slowdown to 40 % up to
#             0.661 m = ~0.56 m ahead of the LiDAR. limo_server, the gamepad node and Nav2's velocity_smoother
#             (a mission's Nav2 output, seen on the teleop input on LM-003367) stay connected to
#             the teleop input (and limo_server to /cmd_vel for its e-stop zero) but must be silent.
#   classroom testing/integration course route: ... collision monitor -> cmd_vel_guard -> /cmd_vel_safe.
PROFILES = {
    'limo-nav': dict(base_topic='/cmd_vel', guard='collision_monitor', base='limo_base', mux='twist_mux',
                     base_names=('limo_base', 'limo_base_node'),   # depends on the driver image
                     idle_input=('teleop_twist_joy_node', 'limo_server', 'velocity_smoother'),
                     idle_base=('limo_server',),
                     capped=False, clearance_m=0.8,
                     tests={'lidar-block': dict(obstacle=(0.17, 0.24)),
                            'lidar-approach': dict(phases=[(0.05, 0.0, 30.0)], obstacle=(0.60, 0.90),
                                                   stop_zone_m=0.30)}),
    'classroom': dict(base_topic='/cmd_vel_safe', guard='cmd_vel_guard', base='limo_base', mux='twist_mux',
                      idle_input=(), idle_base=(), capped=True, clearance_m=0.6, tests={}),
}
ACTIVE = dict(PROFILES['classroom'], name='classroom')


def use_profile(name):
    """Select the robot's route and adjust the test windows to its safety layer. Call once, first."""
    global ACTIVE
    ACTIVE = dict(PROFILES[name], name=name)
    for test, changes in ACTIVE['tests'].items():
        TESTS[test] = dict(TESTS[test], **changes)
    return ACTIVE
SILENCE_LIMIT_S = 1.2   # command-loss: backup zero after this, and the test fails


def wrap(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


def yaw_from_quaternion(x, y, z, w):
    return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))


def front_min(angle_min, angle_increment, ranges, range_min, range_max, half_angle=FRONT_HALF_ANGLE):
    """Nearest valid return within +-half_angle of forward, or None if the sector has none."""
    best = None
    for index, value in enumerate(ranges):
        angle = angle_min + index * angle_increment
        if abs(angle) <= half_angle and math.isfinite(value) and range_min <= value <= range_max:
            best = value if best is None else min(best, value)
    return best


def validate_profile(name):
    spec = TESTS[name]
    for linear, angular, seconds in spec['phases']:
        if linear < 0:
            raise ValueError('reverse is not part of any acceptance test')
        if linear > MAX_COMMAND_LINEAR or abs(angular) > MAX_COMMAND_ANGULAR or not 0 < seconds <= 30:
            raise ValueError('profile outside hard limits')
    return spec


def command_at(name, elapsed):
    """Commanded (v, w) at elapsed seconds into the drive, or None once the phases are over."""
    t = 0.0
    for linear, angular, seconds in TESTS[name]['phases']:
        if elapsed < t + seconds:
            return linear, angular
        t += seconds
    return None


def abort_reason(name, *, now, start_pose, odom, odom_t, front, front_t, driving):
    """Return why the runner must stop right now, or None. odom = (x, y, yaw, v, w)."""
    if odom is None or now - odom_t > ODOM_STALE_S:
        return 'odometry_stale'
    x, y, _, v, w = odom
    if abs(v) > ABORT_SPEED:
        return 'speed_above_guard_limit'
    if abs(w) > ABORT_YAW_RATE:
        return 'yaw_rate_above_limit'
    if v < -STILL_V:
        return 'unexpected_reverse'
    if start_pose is not None and math.hypot(x - start_pose[0], y - start_pose[1]) > TESTS[name]['max_distance']:
        return 'distance_limit'
    if driving and TESTS[name]['phases'][0][0] > 0:
        if front_t is None or now - front_t > SCAN_STALE_S:
            return 'scan_stale'
        if front is not None and front < ABORT_FRONT_M:
            return 'front_obstacle_too_close'
    return None


def _start_index(odom, t0):
    index = 0
    for i, sample in enumerate(odom):
        if sample[0] <= t0:
            index = i
    return index


def _settle_time(odom, t_ref):
    """Seconds after t_ref until |v|,|w| stay below the still thresholds for the rest of the record."""
    after = [s for s in odom if s[0] >= t_ref]
    if not after:
        return None
    settled = None
    for sample in after:
        moving = abs(sample[4]) >= STILL_V or abs(sample[5]) >= STILL_W
        if moving:
            settled = None
        elif settled is None:
            settled = sample[0]
    return None if settled is None else max(0.0, settled - t_ref)


def _path(odom, t_from):
    pts = [(s[1], s[2]) for s in odom if s[0] >= t_from]
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def measure(record):
    """Measured values from a runner record. See the runner for the record layout."""
    odom = record['odom']
    if len(odom) < 3:
        raise ValueError('too few odometry samples')
    commands = record['commands']
    moving_cmds = [c for c in commands if c[1] != 0 or c[2] != 0]
    t0 = moving_cmds[0][0] if moving_cmds else odom[0][0]
    start = odom[_start_index(odom, t0)]
    end = odom[-1]
    x0, y0, yaw0 = start[1], start[2], start[3]
    dx_w, dy_w = end[1] - x0, end[2] - y0
    forward = math.cos(yaw0) * dx_w + math.sin(yaw0) * dy_w
    lateral = -math.sin(yaw0) * dx_w + math.cos(yaw0) * dy_w
    dyaw = 0.0
    window = [s for s in odom if s[0] >= start[0]]
    for a, b in zip(window, window[1:]):
        dyaw += wrap(b[3] - a[3])
    last_move_t = moving_cmds[-1][0] if moving_cmds else None
    if record['after'] == 'silence':
        t_ref = last_move_t
    else:
        t_ref = record.get('zero_sent_t') or last_move_t
    first_motion = next((s[0] - t0 for s in window if abs(s[4]) >= STILL_V or abs(s[5]) >= STILL_W), None)
    fronts = [f[1] for f in record.get('front', []) if f[1] is not None]
    # lidar-approach: how long the robot stayed stopped while still being commanded forward.
    held = 0.0
    if moving_cmds:
        still_since = None
        for s in window:
            if s[0] > last_move_t:
                break
            if abs(s[4]) < STILL_V and abs(s[5]) < STILL_W and s[0] - t0 > 0.5:
                still_since = s[0] if still_since is None else still_since
            else:
                still_since = None
        if still_since is not None:
            held = last_move_t - still_since
    return dict(
        forward_m=forward, lateral_m=lateral, distance_m=math.hypot(dx_w, dy_w), yaw_rad=dyaw,
        peak_speed_m_s=max(abs(s[4]) for s in window), peak_yaw_rate_rad_s=max(abs(s[5]) for s in window),
        motion_start_s=first_motion,
        stop_s=_settle_time(odom, t_ref) if t_ref is not None else None,
        coast_m=_path(odom, t_ref) if t_ref is not None else None,
        min_front_m=min(fronts) if fronts else None,
        final_front_m=fronts[-1] if fronts else None,
        held_stop_while_commanded_s=held,
        samples=len(odom))


def _check(results, name, ok, value, rule):
    results.append(dict(check=name, passed=bool(ok), value=value, rule=rule))


def evaluate(record):
    """Return dict(test, passed, measured, checks). A record with an abort reason always fails."""
    name = record['test']
    m = measure(record)
    checks = []
    if record.get('aborted'):
        _check(checks, 'no_abort', False, record['aborted'], 'runner must not abort')
    still_ok = lambda: m['stop_s'] is not None and m['stop_s'] <= 0.5
    if name == 'idle':
        _check(checks, 'no_motion', m['distance_m'] <= 0.005 and m['peak_speed_m_s'] <= STILL_V,
               m['distance_m'], 'displacement <= 5 mm and |v| < 0.01 m/s')
        _check(checks, 'no_rotation', abs(m['yaw_rad']) <= 0.01, m['yaw_rad'], '|yaw| <= 0.01 rad')
    elif name == 'forward':
        _check(checks, 'moves_forward', 0.06 <= m['forward_m'] <= 0.14, m['forward_m'], '0.06-0.14 m forward (nominal 0.10)')
        _check(checks, 'straight', abs(m['lateral_m']) <= 0.03, m['lateral_m'], '|lateral| <= 0.03 m')
        _check(checks, 'no_turn', abs(m['yaw_rad']) <= 0.10, m['yaw_rad'], '|yaw| <= 0.10 rad')
        _check(checks, 'speed_capped', m['peak_speed_m_s'] <= GUARD_LINEAR * 1.1, m['peak_speed_m_s'], '<= 0.11 m/s')
        _check(checks, 'stops_on_zero', still_ok(), m['stop_s'], 'stopped <= 0.5 s after zero')
        _check(checks, 'short_coast', m['coast_m'] is not None and m['coast_m'] <= 0.03, m['coast_m'], 'coast <= 0.03 m')
        if record.get('tape_m') is not None:
            tape = record['tape_m']
            _check(checks, 'odometry_matches_tape', abs(m['forward_m'] - tape) <= max(0.02, 0.15 * tape),
                   [m['forward_m'], tape], 'odometry within max(2 cm, 15%) of tape measure')
    elif name in ('turn-left', 'turn-right'):
        sign = 1 if name == 'turn-left' else -1
        _check(checks, 'turn_direction', 0.36 <= sign * m['yaw_rad'] <= 0.84, m['yaw_rad'],
               ('+' if sign > 0 else '-') + '0.36 to 0.84 rad (nominal 0.60)')
        _check(checks, 'in_place', m['distance_m'] <= 0.05, m['distance_m'], 'translation <= 0.05 m')
        _check(checks, 'yaw_rate_capped', m['peak_yaw_rate_rad_s'] <= GUARD_ANGULAR * 1.15, m['peak_yaw_rate_rad_s'], '<= 0.345 rad/s')
        _check(checks, 'stops_on_zero', still_ok(), m['stop_s'], 'stopped <= 0.5 s after zero')
    elif name == 'speed-cap':
        _check(checks, 'moved', m['forward_m'] >= 0.03, m['forward_m'], '>= 0.03 m forward')
        _check(checks, 'speed_capped', m['peak_speed_m_s'] <= GUARD_LINEAR * 1.1, m['peak_speed_m_s'], '<= 0.11 m/s for a 0.20 m/s request')
        _check(checks, 'stops_on_zero', still_ok(), m['stop_s'], 'stopped <= 0.5 s after zero')
    elif name == 'command-loss':
        _check(checks, 'moved', m['forward_m'] >= 0.03, m['forward_m'], '>= 0.03 m forward')
        _check(checks, 'stops_without_zero', m['stop_s'] is not None and m['stop_s'] <= 0.8, m['stop_s'],
               'stopped <= 0.8 s after the last command (guard timeout 0.5 s)')
        _check(checks, 'short_coast', m['coast_m'] is not None and m['coast_m'] <= 0.05, m['coast_m'], 'coast <= 0.05 m')
        _check(checks, 'no_backup_zero', record.get('zero_sent_t') is None, record.get('zero_sent_t'),
               'runner never needed to send its backup zero')
    elif name == 'lidar-block':
        low, high = TESTS[name]['obstacle']
        before = record.get('front_before_m')
        _check(checks, 'obstacle_in_stop_zone', before is not None and low <= before <= high, before, f'{low}-{high} m before start')
        _check(checks, 'blocked', m['distance_m'] <= 0.02, m['distance_m'], 'displacement <= 0.02 m')
    elif name == 'lidar-approach':
        low, high = TESTS[name]['obstacle']
        before = record.get('front_before_m')
        _check(checks, 'obstacle_ahead', before is not None and low <= before <= high, before, f'{low}-{high} m before start')
        _check(checks, 'moved', m['forward_m'] >= 0.10, m['forward_m'], '>= 0.10 m toward the obstacle')
        _check(checks, 'stopped_by_safety', m['held_stop_while_commanded_s'] >= 1.0,
               m['held_stop_while_commanded_s'], 'stayed stopped >= 1 s while forward was still requested')
        _check(checks, 'clearance_kept', m['min_front_m'] is not None and m['min_front_m'] >= 0.20,
               m['min_front_m'], 'nearest front return never below 0.20 m')
        zone = TESTS[name].get('stop_zone_m')
        if zone:
            _check(checks, 'reached_stop_zone', m['min_front_m'] is not None and m['min_front_m'] <= zone,
                   m['min_front_m'], f'came within {zone} m (stopped by the stop zone, not stuck in the slowdown zone)')
    else:
        raise ValueError('unknown test ' + name)
    return dict(test=name, passed=all(c['passed'] for c in checks), measured=m, checks=checks)
