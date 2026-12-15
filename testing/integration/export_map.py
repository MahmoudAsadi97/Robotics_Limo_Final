"""Export a rehearsal's occupancy grid to Nav2 trinary PGM/YAML in a new directory."""
import argparse
import json
import math
from pathlib import Path


def export(report, folder):
    w, h = report['width'], report['height']
    runs = report['cells_rle']
    if (min(w,h) <= 0 or not math.isfinite(report['resolution_m']) or report['resolution_m'] <= 0
            or sum(n for _,n in runs) != w*h or any(v not in (-1,0,100) or n <= 0 for v,n in runs)):
        raise ValueError('invalid trinary map geometry')
    shades = {-1:205, 0:254, 100:0}
    cells = b''.join(bytes([shades[v]]) * n for v,n in runs)
    pixels = b''.join(cells[y*w:(y+1)*w] for y in reversed(range(h)))
    x,y = report['origin_xy']
    yaml = ('image: room.pgm\nmode: trinary\nresolution: {}\norigin: [{}, {}, 0.0]\n'
            'negate: 0\noccupied_thresh: 0.65\nfree_thresh: 0.196\n').format(report['resolution_m'], x, y)
    folder.mkdir()
    (folder/'room.pgm').write_bytes('P5\n{} {}\n255\n'.format(w,h).encode('ascii') + pixels)
    (folder/'room.yaml').write_text(yaml)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('new_directory', type=Path)
    args = parser.parse_args()
    export(json.loads(args.report.read_text()), args.new_directory)
