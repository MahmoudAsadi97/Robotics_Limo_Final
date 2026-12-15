"""Compare a recorded scan-check log and the installed LIMO chassis drawing.

Read-only analysis. No robot interface. Never produces sensor filters, calibration
parameters or a motion decision. All coordinates in the drawing are nominal.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

MESH = "783f77ea8f68eeb9c1e55884e39a13467bcfcb585174261ef07d1bdf9eb81b36"
MODEL = "42b1f5056d3efe95aec24cf309fe082343fef001b674f56d582b69d2f6629260"
# Dimensions in metres from the pinned four-wheel model and footprint.
LASER_X = .103
PLANE = .150 - .034
HALF_LENGTH, HALF_WIDTH = .161, .110
STOP = .40
MIN_SPEC = .05  # Manufacturer range specification. Retain all closer readings.


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def sections(directory):
    """Horizontal CAD cross-section at the nominal optical height, in metres."""
    mesh = directory / 'limo_base.dae'
    if digest(mesh) != MESH or digest(directory / 'limo_four_diff.xacro') != MODEL:
        raise ValueError('Unreviewed CAD or mounting definition')
    # The pinned file contains metre coordinates, Z-up and identity node poses.
    c, s = math.cos(1.57), math.sin(1.57)
    rotation = np.array([[c, -s], [s, c]])
    result = {}
    for _, geom in ET.iterparse(str(mesh)):
        if not geom.tag.endswith('}geometry'):
            continue
        model = geom.find('{*}mesh')
        vertices = np.fromstring(model.find('{*}source/{*}float_array').text, sep=' ').reshape(-1, 3)
        if vertices[:, 2].min() <= PLANE < vertices[:, 2].max():
            tri = model.find('{*}triangles')
            stride = len(tri.findall('{*}input'))
            index = np.fromstring(tri.find('{*}p').text, dtype=int, sep=' ').reshape(-1, stride)[:, 0]
            vertices[:, :2] = vertices[:, :2] @ rotation.T
            vertices[:, 2] -= PLANE
            faces = vertices[index].reshape(-1, 3, 3)
            other = np.roll(faces, 1, axis=1)
            cross = (faces[:, :, 2] > 0) != (other[:, :, 2] > 0)
            a, b = faces[cross], other[cross]
            points = a[:, :2] + (b[:, :2]-a[:, :2]) * a[:, 2:] / (a[:, 2:]-b[:, 2:])
            if len(points):
                result[geom.get('id')] = points.reshape(-1, 2, 2)
        geom.clear()
    return result


def read_log(path):
    rows = []
    identity = released = counts = None
    with path.open() as stream:
        for line in stream:
            i = line.find('{"event":')
            if i < 0:
                continue
            data = json.loads(line[i:])
            if data['event'] == 'scanner_ownership':
                if identity is not None:
                    raise ValueError('Use one session per log')
                identity = data
            elif data['event'] == 'beam_data' and not data['startup']:
                rows.append(data)
            elif data['event'] == 'steady_scan':
                counts = data
            elif data['event'] == 'scanner_released':
                released = data
    if not (identity and released and counts and len(rows) == counts['scans'] and rows):
        raise ValueError('Missing capture, summary or device release')
    if any(identity[k] != released[k] for k in ('label', 'image', 'scanner', 'usb')):
        raise ValueError('Scanner identity changed')
    keys = ('frame_id', 'angle_min', 'angle_increment', 'angle_max', 'range_min', 'range_max')
    first = rows[0]
    if first['frame_id'] != 'laser_link' or any(row[k] != first[k] for row in rows for k in keys):
        raise ValueError('Inconsistent scanner geometry')
    if any(a['stamp_ns'] >= b['stamp_ns'] for a, b in zip(rows, rows[1:])):
        raise ValueError('Scan timestamps out of order')
    d = np.array([r['ranges_m'] for r in rows], dtype=float)
    a = first['angle_min'] + np.arange(d.shape[1])*first['angle_increment']
    if not np.allclose(a[[0, -1]], [-math.pi, math.pi], rtol=0, atol=1e-5):
        raise ValueError('Use a full angular scan-check capture')
    valid = np.isfinite(d) & (d >= first['range_min']) & (d <= first['range_max'])
    return identity['label'], a, np.where(valid, d, 0), counts


def widest_gap(deg):
    """Join the two ends of the scanner grid at the rear before measuring."""
    if len(deg) < 2:
        return 360.
    ordered = np.sort(deg % 360.)
    return max(np.diff(np.r_[ordered, ordered[0]+360.]))


def report(path, pieces, output):
    label, a, d, counts = read_log(path)
    deg = np.degrees(a)
    x = LASER_X + d*np.cos(a)
    y = d*np.sin(a)
    near = (d > 0) & (d <= STOP)
    below = near & (d < MIN_SPEC)
    inside = (np.abs(x) <= HALF_LENGTH) & (np.abs(y) <= HALF_WIDTH)
    # This continuous face is in the pinned drawing. Keep measured points on
    # either side of it, including readings that disagree with the drawing.
    face = pieces['geometry93'].reshape(-1, 2)
    extent = np.degrees(np.arctan2(face[:, 1], LASER_X-face[:, 0]))
    from_rear = np.degrees(np.arctan2(np.sin(a), -np.cos(a)))
    in_arc = (from_rear >= min(extent)) & (from_rear <= max(extent))
    far = d > STOP
    rear = np.abs(from_rear) <= 10
    gaps = [widest_gap(deg[mask]) for mask in far]
    raw_gaps = [widest_gap(deg[row > 0]) for row in d]
    # Profile used only to compare scenes. The gap beyond 40 cm is different
    # from the safety gate's gap between all valid measurements.
    stats = dict(label=label, input_sha256=digest(path), scans=len(d), slots_per_scan=len(a),
                 scan_stale=counts['stale'], nominal_height_mm=round(PLANE*1000),
                 near=int(near.sum()), inside_outline=int((near & inside).sum()),
                 below_spec=int(below.sum()), near_inside_drawn_arc=int((near & in_arc).sum()),
                 far_inside_drawn_arc=int((far & in_arc).sum()),
                 drawn_face_rear_arc_deg=np.round([min(extent), max(extent)], 2).tolist(),
                 drawn_face_offset_mm=round(1000*(LASER_X-np.mean(face[:, 0])), 2),
                 median_full_gap_deg=round(float(np.median(raw_gaps)), 2),
                 beyond_40cm_gap_deg_min_median_max=np.round(np.percentile(gaps, [0, 50, 100]), 2).tolist(),
                 rear_10deg_scans_over_40cm=int(np.any(far[:, rear], axis=1).sum()),
                 rear_10deg_scans_three_over_40cm=int(((far[:, rear]).sum(axis=1) >= 3).sum()),
                 rear_10deg_scans_with_close_return=int(near[:, rear].any(axis=1).sum()),
                 forward_gap_deg=counts['front_gap_min_median_max_deg'],
                 clustered_returns=[], nominal_geometry_only=True)
    for lo, hi in [(-179.5, -175), (-170, -160), (-145, -138), (138, 145), (167, 170)]:
        hit = near & (deg >= lo) & (deg <= hi)
        stats['clustered_returns'].append(dict(degrees=[lo, hi], scans=int(hit.any(axis=1).sum()),
                median_mm=round(float(np.median(d[hit])*1000), 1) if hit.any() else None))
    plot(output, pieces, x, y, d, near, below, deg, stats)
    print(json.dumps(stats, indent=2, allow_nan=False))


def plot(output, pieces, x, y, d, near, below, deg, stats):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.patches import Rectangle
    navy, blue, teal, amber, grey, red = '#142e4b', '#164fbd', '#047c7d', '#c66109', '#47647d', '#b52e48'
    fig = plt.figure(figsize=(12, 7.3), facecolor='white')
    fig.text(.052,.93,f"{stats['label']}    /    LiDAR   •   {len(d)} settled scans    /    360° requested",
             color=blue,weight='bold',size=11)
    fig.text(.052,.862,'What is the scanner seeing behind itself?',color=navy,weight='bold',size=23)
    ax = fig.add_axes([.055,.142,.345,.635])
    ax.set_aspect('equal')
    ax.add_patch(Rectangle((-110,-161),220,322,facecolor='#f6f9fc',edgecolor='#7593af',ls='--'))
    for key, seg in pieces.items():
        color = blue if key == 'geometry93' else '#849fb6'
        ax.add_collection(LineCollection(np.stack([-seg[:,:,1],seg[:,:,0]],axis=-1)*1000,
                                        colors=color,linewidths=2.2 if key=='geometry93' else .85))
    for mask, color in [(near & ~below, amber), (below, red)]:
        ax.scatter(-y[mask]*1000,x[mask]*1000,s=6,color=color,alpha=.60,linewidths=0,zorder=4)
    ax.scatter([0],[LASER_X*1000],s=55,color=navy,zorder=5)
    ax.text(0,177,'FRONT ↑',ha='center',color=navy,weight='bold')
    ax.text(0,-187,'REAR',ha='center',color=navy,weight='bold')
    ax.set_xlim(-130,130)
    ax.set_ylim(-191,192)
    ax.axis('off')
    fig.text(.075,.097,'Top view at nominal scanner height',color=grey,size=10)
    fig.text(.414,.746,'Where the close readings land',color=navy,weight='bold',size=15)
    fig.text(.414,.691,f"{stats['inside_outline']:,} of {stats['near']:,} readings within 40 cm fall inside the nominal outline.",color=grey,size=11)
    fig.text(.414,.635,'●   5–40 cm',color=amber,weight='bold')
    fig.text(.555,.635,'●   Under 5 cm',color=red,weight='bold')
    fig.text(.717,.635,'━   Rear surface in CAD',color=blue,weight='bold')
    fig.text(.414,.555,'How often each direction returned a distance',color=navy,weight='bold',size=14)
    points = fig.add_axes([.415,.293,.534,.207])
    bins = np.arange(-180,181,5)
    bearing = np.clip(deg,-180,180)
    n = np.histogram(bearing,bins)[0]*len(d)
    fraction = lambda m: 100*np.histogram(bearing,bins,weights=m.sum(axis=0))[0]/n
    close = fraction(near)
    points.bar(bins[:-1]+2.5,np.full(len(close),100),color='#e4edf4',width=4.8)
    points.bar(bins[:-1]+2.5,close,color=amber,width=4.8)
    points.bar(bins[:-1]+2.5,fraction(d>STOP),bottom=close,color=teal,width=4.8)
    points.set_xlim(-180,180)
    points.set_ylim(0,100)
    points.set_xticks([-180,-90,0,90,180])
    points.set_xticklabels(['Rear','Right','Front','Left','Rear'])
    points.set_yticks([0,50,100])
    points.set_yticklabels(['0%','50%','100%'])
    for spine in points.spines.values():
        spine.set_visible(False)
    points.tick_params(length=0,pad=6,colors=grey)
    fig.text(.414,.213,'■   Within 40 cm',color=amber,weight='bold')
    fig.text(.588,.213,'■   Beyond 40 cm',color=teal,weight='bold')
    fig.text(.764,.213,'■   Missing range',color='#7089a1',weight='bold')
    fig.text(.414,.134,'Median arc without a return beyond 40 cm',color=navy,weight='bold',size=11)
    fig.text(.837,.134,f"{stats['beyond_40cm_gap_deg_min_median_max'][1]:.1f}°",color=navy,weight='bold',size=15)
    fig.text(.414,.078,'The drawing is a reference. Actual mounting and rear visibility remain unverified.',
             color=grey,size=10)
    with output.open('xb') as stream:
        fig.savefig(stream,format='png',dpi=119)
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log',type=Path)
    parser.add_argument('cad',type=Path)
    parser.add_argument('output_png',type=Path)
    args = parser.parse_args()
    report(args.log, sections(args.cad), args.output_png)
