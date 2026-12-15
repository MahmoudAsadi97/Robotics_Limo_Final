"""Offline PNG comparison of a measured map and its stationary search check."""
import math

import cv2
import numpy as np


# OpenCV uses BGR, matching footprint_plot.py.
WHITE = (255, 255, 255)
INK = (61, 43, 21)
MUTED = (125, 102, 80)
RULE = (231, 222, 209)
BLUE = (218, 87, 25)
TEAL = (123, 123, 0)
FREE = (252, 251, 249)
UNKNOWN = (224, 214, 203)
OCCUPIED = (74, 34, 129)
SELF = (223, 242, 190)
AA = cv2.LINE_AA


def _start_box(panel, lo, hi):
    """Dash the outside edge of the cells checked by FreeSpace.clear()."""
    for pos in range(lo, hi, 19):
        end = min(hi, pos+11)
        for edge in (lo, hi):
            cv2.line(panel, (edge, pos), (edge, end), INK, 2, AA)
            cv2.line(panel, (pos, edge), (end, edge), INK, 2, AA)


def _self_tile(panel, x, y, pitch):
    """Use a separate pattern so a body return can never look like free floor."""
    tile = panel[y:y+pitch, x:x+pitch]
    tile[:] = SELF
    for i in range(0, pitch*2, 9):
        cv2.line(tile, (0, i), (i, 0), TEAL, 1, AA)


def save(result, path):
    """Render the reported correction indices without altering the source grid."""
    grid, check = result['grid'], result['search_check']
    ox, oy, yaw = grid['origin']
    hx, hy, heading = result['home']
    res = grid['resolution']
    if not math.isclose(res, .05, abs_tol=1e-6) or abs(yaw) > .0001 or abs(heading) > .0001:
        raise ValueError('Expected stationary, axis-aligned 5 cm grid')
    cells = np.asarray(grid['cells']).reshape(grid['height'], grid['width'])
    gx, gy = (hx-ox)/res, (hy-oy)/res
    col, row = math.floor(gx), math.floor(gy)
    pad = math.ceil(.30/res)
    radius, pitch = pad+4, 29
    n = 2*radius+1
    x0, y0 = col-radius, row-radius
    if not (0 <= col < grid['width'] and 0 <= row < grid['height']):
        raise ValueError('Start outside map')
    # Keep out-of-bounds pixels unknown. ROS row zero is at the bottom.
    crop = np.pad(cells.astype(np.int16), radius, constant_values=-1)[row:row+n, col:col+n]
    corrected = set(map(tuple, check['corrected']))
    for u, v in corrected:
        if (abs(u-col) > pad or abs(v-row) > pad or not 0 <= u < grid['width']
                or not 0 <= v < grid['height'] or cells[v, u] <= 0):
            raise ValueError('Expected only occupied start cells in the self-return list')

    w, margin, gap, top = n*pitch, 48, 48, 259
    width, bottom = 2*w+2*margin+gap, top+w
    image = np.full((bottom+178, width, 3), 255, np.uint8)
    font = cv2.FONT_HERSHEY_SIMPLEX

    def label(text, x, y, size=.62, color=INK, stroke=1, right=False):
        if right:
            x -= cv2.getTextSize(text, font, size, stroke)[0][0]
        cv2.putText(image, text, (x, y), font, size, color, stroke, AA)

    def rule(y):
        cv2.line(image, (margin, y), (width-margin, y), RULE, 1, AA)

    label('LIMO NAV', margin, 48, .82, BLUE, 2)
    label(result['unit'], margin+164, 48, .67, MUTED)
    label('STATIONARY DIAGNOSTIC ONLY', width-margin, 48, .63, TEAL, 2, True)
    rule(71)
    label('Search clearance at the start', margin, 124, 1.09, INK, 2)
    label('Forward', width-margin-100, 122, .69, INK, 2, True)
    cv2.arrowedLine(image, (width-margin-79, 114), (width-margin-3, 114),
                    BLUE, 3, AA, tipLength=.2)

    # The reference point need not lie at the center of the start cell.
    anchor = np.array([gx-x0, n-(gy-y0)])*pitch - .5
    body = np.array([[-.161, -.110], [.161, -.110], [.161, .110], [-.161, .110]])
    polygon = np.rint(anchor + body*[pitch/res, -pitch/res]).astype(np.int32)
    center = tuple(map(int, np.rint(anchor)))
    for i, (name, counts) in enumerate((('/map_live', check['before']),
                                        ('Derived search grid', check['after']))):
        left = margin+i*(w+gap)
        excluded = len(corrected) if i else 0
        # The derived check counts body returns as traversable. Report these
        # separately from free measurements so the legend and counts agree.
        free = counts['free']-excluded
        if i and (col, row) in corrected:
            status, ink = 'Self return', TEAL
        elif counts['center'] < 0:
            status, ink = 'Unknown', MUTED
        elif counts['center'] > 0:
            status, ink = 'Occupied', OCCUPIED
        else:
            status, ink = 'Free', TEAL
        label(name, left, 184, .79, INK, 2)
        label('Center   '+status, left+w, 184, .63, ink, 2, True)
        label(f"Free {free}     Unknown {counts['unknown']}     Occupied {counts['occupied']}",
              left, 228, .57, MUTED)
        if excluded:
            label(f'Self returns {excluded}', left+w, 228, .57, TEAL, 1, True)

        panel = image[top:bottom, left:left+w]
        colors = np.full((n, n, 3), FREE, np.uint8)
        colors[crop < 0], colors[crop > 0] = UNKNOWN, OCCUPIED
        cv2.resize(colors[::-1].copy(), (w, w), dst=panel, interpolation=cv2.INTER_NEAREST)
        if i:
            for u, v in corrected:
                _self_tile(panel, (u-x0)*pitch, (n-1-v+y0)*pitch, pitch)
        # Keep individual 5 cm cells visible, including touching hits.
        panel[::pitch] = RULE
        panel[:, ::pitch] = RULE
        cv2.rectangle(panel, (0, 0), (w-1, w-1), RULE, 1)
        inset = (radius-pad)*pitch
        _start_box(panel, inset, w-inset)
        cv2.polylines(panel, [polygon], True, WHITE, 5, AA)
        cv2.polylines(panel, [polygon], True, BLUE, 3, AA)
        cv2.circle(panel, center, 7, WHITE, 5, AA)
        cv2.circle(panel, center, 7, BLUE, 3, AA)

    y = bottom+39
    label(f'Start check    {2*pad+1} x {2*pad+1} cells    /    +/-30 cm from the center cell',
          margin, y, .58, MUTED)
    label('5 cm per cell', width-margin, y, .58, MUTED, right=True)
    rule(bottom+62)
    legend = [('Free', FREE), ('Unknown', UNKNOWN), ('Occupied', OCCUPIED),
              ('Self return', SELF), ('Body 322 x 220 mm', BLUE), ('Start check', INK)]
    sizes = [cv2.getTextSize(t, font, .58, 1)[0][0]+43 for t, _ in legend]
    spacing = (width-2*margin-sum(sizes))/(len(legend)-1)
    pos = float(margin)
    y = bottom+100
    for (name, color), size in zip(legend, sizes):
        x = round(pos)
        if color == SELF:
            _self_tile(image, x, y-12, 24)
        elif color == BLUE:
            cv2.rectangle(image, (x, y-9), (x+27, y+9), BLUE, 2, AA)
        elif color == INK:
            for dx in (0, 18):
                cv2.line(image, (x+dx, y), (x+dx+10, y), INK, 2, AA)
        else:
            cv2.rectangle(image, (x, y-10), (x+25, y+10), color, -1)
            if color == FREE:
                cv2.rectangle(image, (x, y-10), (x+25, y+10), RULE, 1)
        label(name, x+40, y+6, .58)
        pos += size+spacing
    label('The search check excludes self returns inside the robot body. Unknown cells remain unknown.',
          margin, bottom+154, .56, MUTED)
    if not cv2.imwrite(str(path), image):
        raise OSError(f'Could not write search report to {path}')
