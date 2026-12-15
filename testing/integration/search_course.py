"""Bounded viewpoint search shared by the Nav2 client and device-free rehearsals."""
import math
import re
import time

import numpy as np

from final_course import HOME_ERROR, MAX_RADIUS, STANDOFF, YAW_ERROR, confirm, distance, wrap

LIVE_MAP = '/map_live'
MAP_MAX_AGE_NS = 6_000_000_000  # Three nominal two-second SLAM map periods.


def current_grid(stamp_ns, opened_ns, now_ns):
    return opened_ns < stamp_ns <= now_ns and now_ns-stamp_ns <= MAP_MAX_AGE_NS


STATIONARY_SECONDS = 10
MAX_TRAVEL = 8.
MAX_SEARCH_LEGS = 3
CLEARANCE = .30
MIN_SCORE = .30
SEARCH_TOPIC = '/mission/search_observations'


def target_from_instruction(text):
    """One named object. Return is implicit, even when omitted from the request."""
    value = ' '.join(text.lower().split()).rstrip('.')
    match = re.fullmatch(r'(?:find|approach|go (?:to|for)|navigate to|look for) '
                         r'(?:(?:the|a|an) )?([a-z0-9][a-z0-9 -]{0,47}?)'
                         r'(?: and (?:come back|return)(?: home| to (?:the )?starting point)?)?', value)
    if not match:
        raise ValueError('Use one instruction such as "go to the black box"')
    target = match.group(1).strip()
    if (not re.search('[a-z]', target) or target in ('a', 'an', 'the', 'it', 'home', 'object')
            or re.search(r'\b(and|or|then|except|not|stop|return|follow|turn|drive)\b', target)):
        raise ValueError('One unambiguous object description is required')
    return target


def validate_observation(obs, target):
    scores, points = obs.get('scores'), obs.get('points')
    if (obs.get('error') or obs.get('target') != target
            or not isinstance(obs.get('frame'), str) or not obs['frame']
            or type(obs.get('stamp_ns')) is not int or type(obs.get('rgb_stamp_ns')) is not int
            or not 0 <= obs['rgb_stamp_ns']-obs['stamp_ns'] <= 50000000
            or not isinstance(points, list) or not isinstance(scores, list) or len(scores) != len(points)
            or any(type(v) not in (int,float) or not MIN_SCORE <= v <= 1 for v in scores)
            or any(not isinstance(p, list) or len(p) != 3 or
                   any(type(v) not in (int,float) or not math.isfinite(v) for v in p)
                   or p[2] <= 0 for p in points)):
        raise ValueError('invalid or unbound search observation')


def offset(pose, angle, length):
    return (pose[0]+length*math.cos(angle), pose[1]+length*math.sin(angle), angle)


class FreeSpace:
    """Only known-free cells. Account for grid yaw and a padded footprint along each leg."""
    def __init__(self, grid):
        info = grid.info
        self.res = info.resolution
        self.w, self.h = info.width, info.height
        q, p = info.origin.orientation, info.origin.position
        if (grid.header.frame_id != 'map' or not .01 <= self.res <= .2
                or self.w <= 0 or self.h <= 0
                or not 0 < self.w*self.h == len(grid.data) <= 4194304
                or not np.isfinite([p.x, p.y, q.x, q.y, q.z, q.w]).all()
                or abs(q.x)+abs(q.y) > .001 or abs(q.w*q.w+q.z*q.z-1) > .001):
            raise ValueError('invalid search grid')
        self.x, self.y = p.x, p.y
        self.c, self.s = q.w*q.w-q.z*q.z, 2*q.z*q.w
        cells = np.asarray(grid.data).reshape(self.h, self.w)
        self.cells = cells
        self.pad = math.ceil(CLEARANCE/self.res)

    def index(self, point):
        dx, dy = point[0]-self.x, point[1]-self.y
        return (math.floor((dx*self.c+dy*self.s)/self.res),
                math.floor((dy*self.c-dx*self.s)/self.res))

    def clear(self, start, end, *, straight=False):
        # A purely forward leg never sweeps cells completely behind its
        # initial padded tail. Keep all occupied cells and all other unknowns.
        tail = straight and (straight_leg(start,end,tracking=True) or tuple(start)==tuple(end))
        if tail:
            c,s = math.cos(start[2]),math.sin(start[2])
            along_x = c*self.c+s*self.s
            along_y = s*self.c-c*self.s
            origin = (self.x-start[0])*c+(self.y-start[1])*s
            extent = .5*self.res*(abs(along_x)+abs(along_y))
        steps = max(1, math.ceil(2*distance(start, end)/self.res))
        p = self.pad
        for i in range(steps+1):
            t = i/steps
            x, y = self.index((start[0]*(1-t)+end[0]*t, start[1]*(1-t)+end[1]*t))
            if not p <= x < self.w-p or not p <= y < self.h-p:
                return False
            patch = self.cells[y-p:y+p+1, x-p:x+p+1]
            if not patch.any():
                continue
            if not tail or np.any((patch!=0)&(patch!=-1)):
                return False
            rows,cols = np.nonzero(patch)
            front = origin + extent + self.res*((cols+x-p+.5)*along_x+(rows+y-p+.5)*along_y)
            if np.any(front >= -.171):
                return False
        return True

    def coverage(self, pose):
        # Coarse ray sampling ranks views only. It never authorizes a path.
        visible, frontier = set(), set()
        for i in range(32):
            for j in range(1, 21):
                col, row = self.index(offset(pose, i*math.pi/16, j*.10))
                if not 0 <= col < self.w or not 0 <= row < self.h:
                    break
                key = (int(col*self.res*5), int(row*self.res*5))
                v = self.cells[row, col]
                if v < 0:
                    frontier.add(key)
                if v != 0:
                    break
                visible.add(key)
        return visible, frontier


def length(path):
    return sum(distance(a, b) for a, b in zip(path, path[1:]))


def fits(robot, meters, extra_seconds=0):
    # Reserve time for turning and settling. Actual odometry and the live deadline
    # are checked separately throughout every ROS action.
    return (robot.travel+meters+.25 <= MAX_TRAVEL
            and robot.deadline-time.monotonic() >= 12*meters+15+extra_seconds)


def search_grid(robot):
    """Request a fresh, pose-specific view when the unit supports one."""
    view = getattr(robot, 'search_view', None)
    return view(robot.map) if view is not None else robot.map


def turn_issue(robot):
    check = getattr(robot, 'turn_issue', None)
    return check() if check else None


def corridor(robot, space, start, end):
    return space.clear(start,end,straight=getattr(robot,'directional_map',False) is True)


def straight_leg(start, goal, *, tracking=False):
    # Returning to a previous pose still requires a forward-facing approach.
    dx,dy = goal[0]-start[0],goal[1]-start[1]
    c,s = math.cos(start[2]),math.sin(start[2])
    # Map refreshes see small localization changes. Bound those by the 1 cm
    # footprint padding and the existing alignment tolerance. Dispatch is
    # stricter and any actual angular velocity still needs a full turn check.
    lateral,heading = (.01,.04) if tracking else (1e-6,1e-6)
    return (dx*c+dy*s > 0. and abs(dy*c-dx*s) < lateral
            and abs(wrap(goal[2]-start[2])) < heading)


def handoff(robot, phase, issue):
    robot.state('operator_handoff',phase=phase,reason=issue)
    raise RuntimeError(f'{phase} needs a turn. Stopped for operator handoff. {issue}')


def next_view(robot, trail):
    space = FreeSpace(search_grid(robot))
    seen = set()
    for pose in trail:
        free, edge = space.coverage(pose)
        seen.update(free | edge)
    current = robot.pose()
    choices = []
    angles = ([current[2]] if turn_issue(robot) else
              [wrap(trail[-1][2]+i*math.pi/4) for i in range(8)])
    for angle in angles:
        for step in (1.25, .85, .55):
            pose = offset(current, angle, step)
            if distance(trail[0], pose) > MAX_RADIUS-HOME_ERROR:
                continue
            if min(distance(pose, p) for p in trail) < .50:
                continue
            if not fits(robot, length(trail)+2*step, 36) or not corridor(robot,space,current,pose):
                continue
            free, edge = space.coverage(pose)
            gain = len(free-seen)+3*len(edge-seen)
            if gain:
                choices.append((gain, -abs(wrap(angle-trail[-1][2])), step, pose))
    return max(choices)[-1] if choices else None


def verify_pose(actual, goal):
    if (not all(math.isfinite(v) for v in actual) or distance(actual, goal) > HOME_ERROR
            or abs(wrap(actual[2]-goal[2])) > YAW_ERROR):
        raise ValueError(f'measured pose outside tolerance: {actual} vs {goal}')


def recheck(robot, point):
    frames = robot.observe()
    if any(len(frame) != 1 for frame in frames):
        raise ValueError('target lost or ambiguous')
    confirm(frames, point)


def move(robot, goal, home, phase):
    here = robot.pose()
    issue = turn_issue(robot)
    if issue and not straight_leg(here,goal):
        handoff(robot,phase,issue)
    if not fits(robot, distance(here, goal)):
        raise RuntimeError('motion budget exhausted')
    # Dispatch only through the same raw corridor that on_map checks in motion.
    if distance(home, goal) > MAX_RADIUS or not corridor(robot,FreeSpace(robot.map),here,goal):
        raise ValueError('route blocked or unknown')
    robot.state(phase, goal=goal)
    robot.navigate(goal, watch_target=phase == 'approaching')
    verify_pose(robot.pose(), goal)


def look(robot, trail):
    """Check current heading first, then seven new bearings around this viewpoint."""
    origin = robot.pose()
    for step in range(8):
        if not fits(robot, length(trail), 6):
            return None
        if step:
            issue = turn_issue(robot)
            if issue:
                robot.state('forward_view_only',reason=issue)
                return None
            robot.state('scanning', step=step, viewpoint=len(trail)-1)
            desired = wrap(origin[2]+step*math.pi/4)
            # Correct the previous settled yaw error instead of accumulating it.
            delta = wrap(desired-robot.pose()[2])
            if abs(delta-math.pi/4)>YAW_ERROR:
                raise ValueError('unexpected heading change before sweep')
            robot.spin(delta)
            verify_pose(robot.pose(), (*origin[:2],desired))
        frames = robot.observe()
        if len(frames) != 2:
            raise ValueError('expected two fresh settled frames')
        if not any(frames):
            continue
        if any(len(frame) != 1 for frame in frames):
            raise ValueError('ambiguous or intermittent target')
        a, b = frames[0][0], frames[1][0]
        if not np.isfinite([a, b]).all() or distance(a, b) > .20:
            raise ValueError('unstable target location')
        return ((a[0]+b[0])/2, (a[1]+b[1])/2)
    return None


def start_search(robot, instruction):
    """Called only after authorization and readiness, or inside a simulation."""
    target_from_instruction(instruction)
    origin = robot.pose()
    started = time.monotonic()
    shown = None
    while True:
        # Keep servicing the stop, vision, localization and guard subscriptions.
        # A fault ends this request. Never arm on a later recovery.
        robot.stationary_tick()
        verify_pose(robot.pose(), origin)
        elapsed = time.monotonic() - started
        remaining = math.ceil(STATIONARY_SECONDS - elapsed)
        if remaining <= 0:
            break
        if remaining != shown:
            robot.state('stationary_check', remaining_s=remaining)
            shown = remaining
    robot.state('stationary_complete', elapsed_s=elapsed)
    return run_search(robot, instruction)


def run_search(robot, instruction):
    """Only ordinary completion can enter return. Faults propagate to the stop latch."""
    target = target_from_instruction(instruction)
    home = robot.pose()
    if not corridor(robot,FreeSpace(search_grid(robot)),home,home):
        raise ValueError('insufficient known clearance at home')
    trail = [home]
    robot.state('home_saved', pose=home, target=target)
    outcome = 'not_found'
    for leg in range(MAX_SEARCH_LEGS+1):
        robot.state('searching', target=target, viewpoint=leg)
        point = look(robot, trail)
        if point is not None:
            here = robot.pose()
            if distance(point, home) > MAX_RADIUS:
                outcome = 'outside_course'
                break
            gap = distance(here, point)
            if gap < STANDOFF-.12:
                raise ValueError('target inside stand-off')
            direction = math.atan2(point[1]-here[1], point[0]-here[0])
            advance = max(0., gap-STANDOFF)
            if not fits(robot, length(trail)+2*advance, 18):
                outcome = 'insufficient_return_budget'
                break
            robot.state('confirming_target', target_xy=point)
            turn = wrap(direction-here[2])
            if abs(turn) > .04:
                issue = turn_issue(robot)
                if issue:
                    handoff(robot,'aligning_with_target',issue)
                robot.spin(turn)
                verify_pose(robot.pose(), (*here[:2], direction))
            elif turn_issue(robot):
                # With a nearly centered target, intersect the current heading
                # with the stand-off circle. Never request a steering correction.
                lateral = gap*math.sin(turn)
                if abs(lateral) >= STANDOFF:
                    handoff(robot,'aligning_with_target','target_off_axis')
                advance = max(0.,gap*math.cos(turn)-math.sqrt(STANDOFF**2-lateral**2))
                direction = here[2]
            recheck(robot, point)
            if not fits(robot, length(trail)+2*advance, 6):
                outcome = 'insufficient_return_budget'
                break
            if advance > .08:
                move(robot, offset(here, direction, advance), home, 'approaching')
            recheck(robot, point)
            arrival = robot.pose()
            if abs(distance(arrival, point)-STANDOFF) > .15:
                raise ValueError('missed stand-off')
            robot.state('target_reached', target=target, pose=arrival, range_m=distance(arrival, point))
            outcome = 'found'
            break
        if leg == MAX_SEARCH_LEGS:
            break
        goal = next_view(robot, trail)
        if goal is None:
            break
        move(robot, goal, home, 'exploring')
        trail.append(robot.pose())

    robot.state('search_complete', outcome=outcome)
    # Reverse measured viewpoints, checking each leg again against the current map.
    for index in reversed(range(len(trail))):
        pose = trail[index]
        here = robot.pose()
        if distance(here, pose) <= .03 and abs(wrap(here[2]-pose[2])) <= .04:
            continue
        if not fits(robot, distance(here, pose)+length(trail[:index+1])):
            raise RuntimeError('return budget exhausted')
        move(robot, pose, home, 'returning_home')
    final = robot.pose()
    verify_pose(final, home)
    robot.state('returned_home', outcome=outcome, pose=final, error_m=distance(final,home))
    return outcome
