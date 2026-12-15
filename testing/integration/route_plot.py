"""Offline PNG report from a stationary ROS occupancy grid and same-frame plans."""
import math
import textwrap

import cv2
import numpy as np


# OpenCV uses BGR.
WHITE = (255, 255, 255)
INK = (61, 43, 21)
MUTED = (125, 102, 80)
RULE = (231, 222, 209)
UNKNOWN = (244, 240, 235)
WALL = (88, 68, 51)
BLUE = (218, 87, 25)
TEAL = (123, 123, 0)
AMBER = (17, 103, 189)
AA = cv2.LINE_AA


def _stroke(image, points, color, width, dashed=False):
    """Keep dash spacing independent of the planner's sample spacing."""
    phase = 0.
    for a, b in zip(points, points[1:]):
        length = math.dist(a, b)
        if not length:
            continue
        if not dashed:
            cv2.line(image, a, b, color, width, AA)
            continue
        at = 0.
        while at < length:
            span = min(length-at, (13 if phase < 13 else 25)-phase)
            if phase < 13:
                segment = [tuple(round(x + (y-x)*d/length) for x, y in zip(a, b))
                           for d in (at, at+span)]
                cv2.line(image, *segment, color, width, AA)
            at += span
            phase = (phase+span) % 25


def save(result, path):
    """Write a white 1600 x 1080 report. Coordinates are map metres, yaw radians."""
    grid = result['grid']
    w, h, res = grid['width'], grid['height'], grid['resolution']
    ox, oy, yaw = grid['origin']
    home, goal = result['home'], result['goal']
    outbound, back = result['outbound'], result['return_path']
    cells = np.asarray(grid['cells']).reshape(h, w)
    if (w <= 0 or h <= 0 or not math.isfinite(res) or res <= 0
            or not np.all((cells >= -1) & (cells <= 100))):
        raise ValueError('Invalid occupancy grid')
    image = np.full((1080, 1600, 3), 255, np.uint8)

    def label(value, x, y, scale=.63, color=INK, width=1, right=False):
        value = str(value).encode('ascii', 'replace').decode()
        font = cv2.FONT_HERSHEY_SIMPLEX
        if right:
            x -= cv2.getTextSize(value, font, scale, width)[0][0]
        cv2.putText(image, value, (x, y), font, scale, color, width, AA)

    def line(x1, y1, x2, y2, color=RULE):
        cv2.line(image, (x1, y1), (x2, y2), color, 1, AA)

    # Frame the observed cells, including their outer edges and all plan points.
    c, s = math.cos(yaw), math.sin(yaw)
    rotation = np.array([[c, -s], [s, c]])
    rows, cols = np.nonzero(cells >= 0)
    xs = (cols.min(), cols.max()+1) if cols.size else (0, w)
    ys = (rows.min(), rows.max()+1) if rows.size else (0, h)
    corners = np.array([(x, y) for x in xs for y in ys]) @ rotation.T * res + [ox, oy]
    points = [home[:2], *outbound, *back]
    if goal is not None:
        points.append(goal[:2])
    region = np.vstack([corners, points])
    if not np.isfinite(region).all():
        raise ValueError('Invalid map or route coordinates')
    center = (region.min(0) + region.max(0))/2
    left, top, width, height = 115, 188, 951, 796
    scale = min((width-80)/max(1., np.ptp(region[:, 0])),
                (height-80)/max(1., np.ptp(region[:, 1])))
    axis = np.array([scale, -scale])
    offset = np.array([width/2, height/2]) - center*axis

    def pixel(point):
        return tuple(map(int,np.rint(np.asarray(point[:2])*axis + offset + [left, top])))

    # ROS row zero starts at the grid origin. OpenCV samples integer pixel
    # centres, so the first cell is displaced by half a cell in each direction.
    matrix = axis[:, None] * rotation * res
    translation = offset + [ox, oy]*axis + matrix @ [.5, .5]
    ramp = np.linspace(WHITE, WALL, 101).astype(np.uint8)
    tile = ramp[cells.astype(int)]
    tile[cells < 0] = UNKNOWN
    plot = image[top:top+height, left:left+width]
    cv2.warpAffine(tile, np.column_stack((matrix, translation)), (width, height),
                   dst=plot, flags=cv2.INTER_NEAREST, borderValue=UNKNOWN)

    # Axis labels are in the map frame, even when the occupancy raster is rotated.
    step = 10.**math.floor(math.log10(95/scale))
    step *= next(m for m in (1, 2, 5, 10) if m*step*scale >= 95)
    lattice = plot.copy()
    for dim, size in enumerate((width, height)):
        low, high = sorted((-offset[dim]/axis[dim], (size-offset[dim])/axis[dim]))
        for i in range(math.ceil(low/step), math.floor(high/step)+1):
            pos = int(round(i*step*axis[dim] + offset[dim]))
            if dim == 0:
                cv2.line(lattice, (pos, 0), (pos, height), MUTED, 1)
                label(f'{i*step:g}', left+pos, top+height+28, .53, MUTED, right=True)
            else:
                cv2.line(lattice, (0, pos), (width, pos), MUTED, 1)
                label(f'{i*step:g}', left-15, top+pos+6, .53, MUTED, right=True)
    cv2.addWeighted(lattice, .21, plot, .79, 0, dst=plot)
    cv2.rectangle(image, (left, top), (left+width, top+height), RULE, 1)

    # A wider solid outbound stroke remains visible under a coincident return.
    for route, color, weight, dashed in ((outbound, BLUE, 10, False), (back, TEAL, 4, True)):
        pts = [pixel(p) for p in route]
        _stroke(image, pts, WHITE, weight+3, dashed)
        _stroke(image, pts, color, weight, dashed)
    for pose, color in ((goal, AMBER), (home, BLUE)):
        if pose is None:
            continue
        x, y = pixel(pose)
        cv2.circle(image, (x, y), 19, WHITE, -1, AA)
        cv2.circle(image, (x, y), 16, color, -1, AA)
        angle = pose[2]
        arrow = [(x+round(11*math.cos(angle+d)), y-round(11*math.sin(angle+d)))
                 for d in (0, 2.4, -2.4)]
        cv2.fillConvexPoly(image, np.array(arrow, np.int32), WHITE, AA)

    label('LIMO NAV', 52, 60, .82, BLUE, 2)
    label(result['unit'], 223, 60, .69, MUTED)
    label('STATIONARY PLANNING ONLY', 1542, 60, .68, TEAL, 2, True)
    line(52, 84, 1545, 84)
    title = ('Front scan comparison' if result.get('front_map') else
             'Footprint-filtered room map' if result.get('filtered_map') else
             'Interior return comparison' if result.get('body_map') else 'Live room map')
    label(title, 52, 143, 1.05, INK, 2)
    label(f'Map coordinates in metres   /   Grid spacing {step:g} m', 1066, 141,
          .58, MUTED, right=True)
    line(1102, 119, 1102, 1012)
    side = 1142
    label('Planned distances', side, 147, .87, INK, 2)
    for i, (name, route, color) in enumerate((('Outbound', outbound, BLUE), ('Return', back, TEAL))):
        y = 206 + 62*i
        _stroke(image, [(side, y-6), (side+62, y-6)], color, 5, bool(i))
        label(name, side+82, y)
        length = sum(map(math.dist, route, route[1:]))
        label(f'{length:.2f} m' if route else 'No plan', 1545, y, .67, color, 2, True)
    line(side, 305, 1545, 305)
    label('Map key', side, 358, .87, INK, 2)
    for i, (title, color) in enumerate((('Start pose', BLUE), ('Planner probe' if result.get('probe_only') else 'Goal pose', AMBER),
                                        ('Free', WHITE), ('Occupied', WALL), ('Unknown', UNKNOWN))):
        y = 409 + 46*i
        if i < 2:
            cv2.circle(image, (side+13, y-6), 11, color, -1, AA)
        else:
            cv2.rectangle(image, (side, y-18), (side+25, y+6), color, -1)
            cv2.rectangle(image, (side, y-18), (side+25, y+6), RULE, 1)
        label(title, side+50, y)
    label(f'{w} x {h} cells   /   {res:g} m per cell', side, 657, .56, MUTED)
    line(side, 696, 1545, 696)
    label('Planning result', side, 747, .85, INK, 2)
    reason = result.get('reason') or ('Both plans available.' if outbound and back
                                      else 'No complete round trip.')
    for i, row in enumerate(textwrap.wrap(reason, width=32, max_lines=3, placeholder='...')):
        label(row, side, 792+28*i, .57, MUTED)
    checks=result.get('origin_checks',{})
    for i, (name,key) in enumerate((('SLAM at start','/map'),('Nav2 at start','/global_costmap/costmap'))):
        if key in checks:
            value=checks[key]['center']
            category={-1:'Unknown',0:'Free',100:'Occupied'}.get(value,'Cost '+str(value))
            label(name,side,903+36*i,.57,MUTED)
            label(category,1545,903+36*i,.57,TEAL if value==0 else AMBER,2,True)
    if result.get('front_map'):
        label('SLAM 240 deg  /  Nav2 full scan',side,995,.55,MUTED)
    elif result.get('body_map'):
        label('SLAM filtered  /  Nav2 full scan',side,995,.55,MUTED)
    label('The robot remained stationary. Lines show proposed paths only.', 52, 1054, .60, MUTED)
    if not cv2.imwrite(str(path), image):
        raise OSError(f'Could not write route report to {path}')
