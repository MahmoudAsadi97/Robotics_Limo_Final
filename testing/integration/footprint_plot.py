"""Offline comparison of measured Nav2 occupancy costs around the robot."""
import math

import cv2
import numpy as np


# BGR palette. Keep inflated costs visually separate from occupied cells.
WHITE = (255, 255, 255)
INK = (61, 43, 21)
MUTED = (125, 102, 80)
RULE = (231, 222, 209)
BLUE = (218, 87, 25)
TEAL = (123, 123, 0)
FREE = (252, 251, 249)
UNKNOWN = (224, 214, 203)
INFLATED = (70, 193, 252)
INSCRIBED = (37, 117, 226)
OCCUPIED = (74, 34, 129)
AA = cv2.LINE_AA


def _status(value):
    if not -1 <= value <= 100:
        raise ValueError('Unexpected center cost')
    return {-1: ('Unknown', MUTED), 0: ('Free', TEAL), 99: ('Inscribed', (20, 77, 165)),
            100: ('Occupied', OCCUPIED)}.get(value, ('Inflated', (14, 99, 145)))


def save(report, path):
    """Write a PNG with identical cropping, cell scale and pose in each panel."""
    stages = report['stages']
    res = float(report['resolution'])
    ox, oy = report['origin']
    footprint = np.asarray(report['footprint'], dtype=float)
    if (not stages or not math.isfinite(res) or res <= 0 or footprint.ndim != 2
            or footprint.shape[1] != 2 or len(footprint) < 3 or not np.isfinite(footprint).all()):
        raise ValueError('Invalid crop or footprint')
    rows, cols = np.asarray(stages[0]['cells']).shape
    if not (0 <= -ox < cols*res and 0 <= -oy < rows*res):
        raise ValueError('Robot reference point outside crop')

    # Integer enlargement preserves the exact boundaries of every cost cell.
    pitch = max(1, round(480/cols))
    w, h = cols*pitch, rows*pitch
    margin, gutter, top = 48, 34, 271
    panels = len(stages)*w + (len(stages)-1)*gutter
    width = max(1040, panels+2*margin)
    first = (width-panels)//2
    bottom = top+h
    height = bottom+165
    image = np.full((height, width, 3), 255, np.uint8)

    def label(value, x, y, size=.62, color=INK, stroke=1, right=False):
        text = str(value).encode('ascii', 'replace').decode()
        font = cv2.FONT_HERSHEY_SIMPLEX
        if right:
            x -= cv2.getTextSize(text, font, size, stroke)[0][0]
        cv2.putText(image, text, (x, y), font, size, color, stroke, AA)

    def rule(y):
        cv2.line(image, (margin, y), (width-margin, y), RULE, 1, AA)

    label('LIMO NAV', margin, 48, .82, BLUE, 2)
    label(report['unit'], margin+164, 48, .67, MUTED)
    label('STATIONARY MEASUREMENT', width-margin, 48, .63, TEAL, 2, True)
    rule(71)
    label('Robot footprint and Nav2 costs', margin, 124, 1.09, INK, 2)
    label('Forward', width-margin-100, 122, .69, INK, 2, True)
    cv2.arrowedLine(image, (width-margin-79, 114), (width-margin-3, 114),
                    BLUE, 3, AA, tipLength=.2)

    colors = np.empty((102, 3), np.uint8)
    colors[0] = FREE
    colors[1:99] = np.linspace((168, 235, 255), INFLATED, 98)
    colors[99], colors[100], colors[101] = INSCRIBED, OCCUPIED, UNKNOWN
    # The origin denotes an edge. Pixel centres start half a pixel inside it.
    # Reverse ROS row order to show the positive Y axis pointing upward.
    anchor = np.array([-ox*pitch/res, h+oy*pitch/res]) - .5
    polygon = np.rint(anchor + footprint*[pitch/res, -pitch/res]).astype(np.int32)
    center = tuple(map(int, np.rint(anchor)))
    for i, stage in enumerate(stages):
        cells = np.asarray(stage['cells'])
        if (cells.shape != (rows, cols) or cells.dtype.kind not in 'iu'
                or cells.min() < -1 or cells.max() > 100):
            raise ValueError('Expected equally sized integer costmap crops')
        left = first+i*(w+gutter)
        name, color = _status(stage['center'])
        label(stage['name'], left, 177, .80, INK, 2)
        label('Center cost', left, 214, .60, MUTED)
        label(f"{stage['center']}   {name}", left+w, 214, .65, color, 2, True)
        if 'outbound_m' in stage:
            lengths=['No path' if stage[key] is None else f'{stage[key]:.2f} m'
                     for key in ('outbound_m','return_m')]
            label('Out   '+lengths[0], left, 247, .57, INK)
            label('Return   '+lengths[1], left+w, 247, .57, INK, right=True)
        panel = image[top:bottom, left:left+w]
        cv2.resize(colors[cells[::-1]], (w, h), dst=panel, interpolation=cv2.INTER_NEAREST)

        # Draw half-metre guides on free space only. Never fill the footprint.
        grid = np.zeros((h, w), np.uint8)
        for axis, length in enumerate((w, h)):
            step = .5*pitch/res
            for tick in range(-math.ceil(length/step), math.ceil(length/step)+1):
                position = int(round(anchor[axis] + tick*step))
                if 0 <= position < length:
                    if axis == 0:
                        grid[:, position] = 1
                    else:
                        grid[position, :] = 1
        panel[(grid != 0) & np.all(panel == FREE, axis=2)] = RULE
        cv2.rectangle(panel, (0, 0), (w-1, h-1), RULE, 1)
        cv2.polylines(panel, [polygon], True, WHITE, 4, AA)
        cv2.polylines(panel, [polygon], True, BLUE, 2, AA)
        # Hollow marker keeps the measured center cell visible.
        radius = max(5, round(.7*pitch))
        cv2.circle(panel, center, radius, WHITE, 4, AA)
        cv2.circle(panel, center, radius, BLUE, 2, AA)

    # A shared metric scale and legend apply to every stage.
    y = bottom+40
    end = margin+round(.5*pitch/res)
    cv2.line(image, (margin, y), (end, y), INK, 2, AA)
    for x in (margin, end):
        cv2.line(image, (x, y-6), (x, y+6), INK, 2, AA)
    label('0.5 m', end+15, y+6, .58)
    label(f'{w*res/pitch:g} x {h*res/pitch:g} m per view    /    {100*res:g} cm per cell',
          width-margin, y+6, .58, MUTED, right=True)
    rule(bottom+75)
    legend = [('Free', FREE), ('Unknown', UNKNOWN), ('Inflated 1-98', INFLATED),
              ('Inscribed 99', INSCRIBED), ('Occupied 100', OCCUPIED),
              ('Footprint', None), ('Center', None)]
    sizes = [cv2.getTextSize(t, cv2.FONT_HERSHEY_SIMPLEX, .53, 1)[0][0]+37 for t, _ in legend]
    gap = (width-2*margin-sum(sizes))/(len(legend)-1)
    y = bottom+118
    pos = float(margin)
    for (name, color), size in zip(legend, sizes):
        x = round(pos)
        if name == 'Center':
            cv2.circle(image, (x+12, y), 8, BLUE, 2, AA)
        elif name == 'Footprint':
            cv2.rectangle(image, (x, y-8), (x+24, y+8), BLUE, 2, AA)
        else:
            cv2.rectangle(image, (x, y-10), (x+24, y+10), color, -1)
            if color == FREE:
                cv2.rectangle(image, (x, y-10), (x+24, y+10), RULE, 1)
        label(name, x+35, y+6, .53)
        pos += size+gap
    if not cv2.imwrite(str(path), image):
        raise OSError(f'Could not write footprint report to {path}')
