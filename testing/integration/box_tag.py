"""Identity check for the removable ArUco 4x4/50 marker assigned to Mahmoud's box."""
import math
from pathlib import Path
import cv2
import numpy as np

TAG_ID = 26
DICT = cv2.aruco.Dictionary_get(cv2.aruco.DICT_4X4_50)


def identify(rgb, focal_px=None):
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    corners, ids, _ = cv2.aruco.detectMarkers(gray, DICT)
    matched = [] if ids is None else [p.reshape(4,2) for p,k in zip(corners,ids.ravel()) if k==TAG_ID]
    status = {0:'missing',1:'identified'}.get(len(matched),'ambiguous')
    report = dict(id=TAG_ID,status=status,seen_ids=[] if ids is None else ids.ravel().tolist())
    if len(matched)==1:
        points = matched[0]
        u,v = points.mean(axis=0).tolist()
        report.update(center_px=[u,v],corners_px=points.tolist())
        if focal_px is not None:
            # Used only in the synthetic fronto-parallel benchmark with a known camera.
            side_px = np.linalg.norm(np.roll(points,-1,axis=0)-points,axis=1).mean()
            forward = float(.08*focal_px/side_px)
            left = (rgb.shape[1]/2-u)*forward/focal_px
            report.update(range_m=math.hypot(forward,left),bearing_rad=math.atan2(left,forward))
    return report


def sheet():
    matrix = cv2.aruco.drawMarker(DICT,TAG_ID,6)
    cells = ''.join(f'<rect x="{c}" y="{r}" width="1" height="1"/>' for r,c in zip(*np.where(matrix==0)))
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" viewBox="0 0 100 100">\n'
            '<rect width="100" height="100" fill="white"/>\n'
            '<g transform="translate(10 10) scale(13.3333333333)" shape-rendering="crispEdges">'
            + cells + '</g>\n</svg>\n')


if __name__ == '__main__':
    print(sheet(),end='')
