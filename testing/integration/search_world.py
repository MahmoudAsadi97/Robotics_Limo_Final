"""Synthetic LiDAR observations. Only the simulator knows the floor plan and object pose."""
import math
from types import SimpleNamespace as NS

import numpy as np

from search_course import FreeSpace, wrap

LAYOUTS = ('corner', 'junction', 'partition')
PLACEMENTS = ('hidden', 'visible', 'absent')


def grid(cells):
    origin = NS(position=NS(x=-3., y=-3.), orientation=NS(x=0., y=0., z=0., w=1.))
    return NS(header=NS(frame_id='map'), data=cells.ravel(),
              info=NS(resolution=.05, width=120, height=120, origin=origin))


def floor_plan(layout):
    if layout not in LAYOUTS:
        raise ValueError('Unknown simulation layout')
    cells = np.full((120, 120), 100, np.int8)
    if layout == 'corner':
        cells[49:70, 49:114] = 0
        cells[49:115, 77:114] = 0
        return cells, (1.25, 1.35)
    if layout == 'junction':
        cells[48:72, 47:98] = 0
        cells[8:112, 78:98] = 0
        return cells, (1.40, -1.60)
    # Room with a partition straight ahead. The open aisle is on the left.
    cells[49:107, 48:113] = 0
    cells[49:76, 75:80] = 100
    return cells, (1.60, .30)


class World:
    def __init__(self, layout, placement):
        if placement not in PLACEMENTS:
            raise ValueError('Unknown target placement')
        self.layout = layout
        self.truth, hidden = floor_plan(layout)
        self.point = {'hidden': hidden, 'visible': (.67, 0.) if layout=='partition' else (1.8, 0.),
                      'absent': None}[placement]
        self.map = grid(np.full_like(self.truth, -1))
        self.known = FreeSpace(self.map)
        angles = np.arange(720)*math.pi/360
        radii = np.arange(0., 2.21, .02)
        self.beams = np.stack([np.outer(np.cos(angles), radii), np.outer(np.sin(angles), radii)])

    def scan(self, pose):
        # Trace dense rays from an ideal known pose. Include the first wall, never cells beyond it.
        x, y = pose[:2]
        col = np.floor((x+3+self.beams[0])/.05).astype(int).clip(0,119)
        row = np.floor((y+3+self.beams[1])/.05).astype(int).clip(0,119)
        hits = self.truth[row,col] != 0
        visible = np.ones_like(hits)
        visible[:,1:] = ~np.maximum.accumulate(hits[:,:-1],axis=1)
        ix = row[visible], col[visible]
        self.known.cells[ix] = self.truth[ix]

    def visible(self, pose):
        if self.point is None:
            return False
        x,y,yaw = pose
        dx,dy = self.point[0]-x,self.point[1]-y
        if abs(wrap(math.atan2(dy,dx)-yaw)) > math.radians(31):
            return False
        for t in np.linspace(0,1,160):
            col,row = self.known.index((x+t*dx,y+t*dy))
            if self.truth[row,col]:
                return False
        return True
