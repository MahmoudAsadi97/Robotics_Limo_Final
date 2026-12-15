"""Convert named, same-image NanoOWL predictions into candidate regions for registered depth."""
import numpy as np
from search_course import MIN_SCORE


def labels(target):
    if target == 'black box':
        return ['a black box', 'a black rectangular carrying case', 'a chair', 'a computer monitor']
    return [target]


def overlap(a, b):
    x, y, u, v = a
    l, t, r, d = b
    inside = max(0, min(u, r)-max(x, l))*max(0, min(v, d)-max(y, t))
    return inside / ((u-x)*(v-y)+(r-l)*(d-t)-inside)


def regions(rgb, target, rows):
    names = labels(target)
    kept = []
    for row in sorted(rows, key=lambda x: -x['score']):
        if row['query'] not in names[:2] or not MIN_SCORE <= row['score'] <= 1:
            continue
        box = row['xyxy']
        x, y, u, v = box
        if not (0 <= x < u <= 640 and 0 <= y < v <= 480 and min(u-x, v-y) >= 12):
            raise ValueError('invalid target region')
        if target == 'black box':
            # Retain the course appearance and distractor vetoes, regardless of UI settings.
            dx, dy = .2*(u-x), .2*(v-y)
            crop = rgb[int(y+dy):int(v-dy), int(x+dx):int(u-dx)]
            dark = (crop[:,:,0] <= 85) & (crop[:,:,1] <= 85) & (crop[:,:,2] <= 85)
            if np.count_nonzero(dark)*2 < dark.size:
                continue
            if any(r['query'] in names[2:] and r['score'] >= row['score']
                   and overlap(box, r['xyxy']) > .5 for r in rows):
                continue
        if all(overlap(box, r['box']) <= .5 for r in kept):
            kept.append(dict(box=box, score=row['score']))
    return kept
