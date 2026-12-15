"""Online mapping rehearsal with synthetic range data and ideal poses. No device or ROS interfaces."""
import base64
import math
import time
from search_world import World

import cv2
import numpy as np

from search_course import distance, start_search, target_from_instruction, wrap


def request(text):
    if not isinstance(text, str):
        raise ValueError('Enter an instruction')
    target = target_from_instruction(text)
    if len(target) > 40:
        raise ValueError('Use a shorter target name')
    return target


class Simulator:
    def __init__(self, target, render=None, layout='corner', placement='hidden'):
        self.target = target
        self.world = World(layout, placement)
        self.map, self.space = self.world.map, self.world.known
        self.point = self.world.point
        self.current = (0., 0., 0.)
        self.world.scan(self.current)
        self.last_seen = None
        self.travel = 0.
        self.deadline = time.monotonic()+180
        self.events = []
        self.path = [self.current]
        self.render = render
        self.phase = 'ready'
        self.outcome = None

    def pose(self):
        return self.current

    def state(self, phase, **details):
        self.phase = phase
        self.outcome = details.get('outcome', self.outcome)
        self.events.append(dict(event=phase, **details))
        if self.render:
            self.render(self, 1.6 if phase == 'target_reached' else .25)

    def stationary_tick(self):
        time.sleep(.025)

    def spin(self, angle):
        self.interpolate((*self.current[:2], wrap(self.current[2]+angle)))

    def navigate(self, goal, watch_target):
        self.interpolate(goal, watch_target)

    def interpolate(self, goal, watch_target=False):
        start = self.current
        angle = wrap(goal[2]-start[2])
        length = distance(goal, start)
        n = max(1, math.ceil(max(length/.07, abs(angle)/.17)))
        for i in range(1, n+1):
            t = i/n
            self.current = (start[0]+t*(goal[0]-start[0]), start[1]+t*(goal[1]-start[1]),
                            wrap(start[2]+t*angle))
            self.travel += length/n
            self.path.append(self.current)
            if length and (i == n or i%3 == 0):
                self.world.scan(self.current)
            if watch_target and not self.visible():
                raise RuntimeError('simulated target lost')
            if self.render:
                self.render(self, .10)

    def visible(self):
        return self.world.visible(self.current)

    def observe(self):
        if self.visible():
            self.last_seen = self.point
            return [[self.point], [self.point]]
        return [[], []]


def encode(image):
    return base64.b64encode(cv2.imencode('.jpg', image)[1]).decode()


def diagram(robot):
    # Draw only what has been measured, without a floor plan or an omniscient target marker.
    cells = robot.space.cells
    pixels = np.full((*cells.shape,3), (232,223,214), np.uint8)
    pixels[cells == 0] = (254,252,249)
    pixels[cells > 0] = (105,77,52)
    canvas = cv2.resize(pixels[::-1], (600,600), interpolation=cv2.INTER_NEAREST)
    def xy(p):
        return (round(300+100*p[0]), round(300-100*p[1]))
    for n in range(0,600,50):
        cv2.line(canvas, (n, 0), (n, 599), (218,209,196))
        cv2.line(canvas, (0, n), (599,n), (218,209,196))
    navy, blue, teal = (80, 52, 33), (213, 90, 20), (105, 121, 0)
    def label(text, pos, color=navy):
        cv2.putText(canvas, text, pos, cv2.FONT_HERSHEY_SIMPLEX, .52, color, 1, cv2.LINE_AA)
    x, y, yaw = robot.current
    rays = [xy(robot.current)]
    for a in np.linspace(yaw-.54, yaw+.54, 45):
        for d in np.arange(0., 2.4, .04):
            p = (x+d*math.cos(a), y+d*math.sin(a))
            u, v = robot.space.index(p)
            if not (0 <= u < 120 and 0 <= v < 120) or robot.space.cells[v, u]:
                break
        rays.append(xy(p))
    cv2.fillPoly(canvas, [np.int32(rays)], (250, 220, 187))
    label('SIMULATION', (460, 32))
    label('HOME', (275, 342))
    cv2.line(canvas,(30,560),(130,560), navy,3)
    label('1 m', (64, 548))
    cv2.circle(canvas, xy((0, 0)), 15, teal, 2)
    cv2.polylines(canvas, [np.int32([xy(p) for p in robot.path])], False, teal, 3)
    if robot.last_seen:
        u,v = xy(robot.last_seen)
        cv2.rectangle(canvas, (u-10,v-10), (u+10,v+10), (27,29,32), -1)
        label('In view' if robot.visible() else 'Last seen', (min(u+15,505),v-12), teal)
    cv2.circle(canvas, xy(robot.current), 11, blue, -1)
    cv2.arrowedLine(canvas, xy(robot.current), xy((x+.23*math.cos(yaw), y+.23*math.sin(yaw))), blue, 4)

    return encode(canvas)


class Restart(Exception):
    pass


def known_area(sim):
    return float(np.count_nonzero(sim.space.cells == 0)*sim.space.res**2)


def playback(board):
    board.worker = 'Simulation'
    sim = Simulator(request(board.target), layout=board.layout, placement=board.placement)
    board.push('simulation', dict(jpg=diagram(sim), phase='ready', distance=0., outcome=None, area=known_area(sim),
                                  visible=False, gap=None, steps=[]))
    generation = 1
    while not board.closed.wait(.1):
        with board.lock:
            if generation == board.generation:
                continue
            generation, text = board.generation, board.target
            layout, placement = board.layout, board.placement
            board.channels.clear()
            board.error('Simulation', None)
        def render(sim, delay):
            with board.lock:
                if board.closed.is_set() or generation != board.generation:
                    raise Restart
                x, y, yaw = sim.pose()
                board.push('simulation', dict(jpg=diagram(sim), phase=sim.phase, distance=sim.travel, area=known_area(sim),
                                              views=sum(e['event']=='exploring' for e in sim.events),
                                              outcome=sim.outcome, visible=sim.visible(),
                                              gap=distance(sim.point,sim.pose()) if sim.visible() else None,
                                              steps=sim.events[-24:]))
                board.push('odom', dict(x=x, y=y, yaw=yaw, frame='simulation'))
            board.closed.wait(delay)
        try:
            start_search(Simulator(request(text), render, layout, placement), text)
        except Restart:
            continue
        except (ValueError, RuntimeError) as error:
            board.error('Simulation', error)
