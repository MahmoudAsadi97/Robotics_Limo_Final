"""Recognize potential black boxes in a saved image or one stationary Dabai capture."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
from PIL import Image, ImageOps
import numpy as np
from box_tag import identify

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1] / 'PROJECT_RECOVERY/experiments'


def camera_frame():
    inspect = runpy.run_path(str(EXP/'EXP_SCAN_WIDTH_023/scan_claim.py'))['inspect_host']
    check = inspect()
    if not check['passed']:
        raise RuntimeError('stationary precheck failed: ' + str(check['checks']))
    try:
        cap = subprocess.run(['bash', str(EXP/'EXP_VLA_006/camera.sh'), 'capture-approved'],
                             cwd=HERE.parents[1], capture_output=True, check=True, timeout=16)
        receipt = runpy.run_path(str(EXP/'EXP_VLA_006/run_stages.py'))['camera_receipt'](cap.stderr, 'capture-approved')
        raw = cap.stdout
        if len(raw) != 640*480*3 or hashlib.sha256(raw).hexdigest() != receipt['rgb8_sha256']:
            raise ValueError('incomplete frame or digest mismatch')
    finally:
        release = inspect()
        if not release['passed']:
            raise RuntimeError('stationary release check failed: ' + str(release['checks']))
    acquisition = dict(source='stationary_camera', before=check['checked_utc'], after=release['checked_utc'],
                       checks=check['checks'], released=release['passed'])
    return raw,acquisition


def observe(image=None, tag_only=False):
    if image is None:
        raw,acquisition=camera_frame()
    else:
        with Image.open(image) as im:
            raw = ImageOps.pad(ImageOps.exif_transpose(im).convert('RGB'),(640,480),color=(140,140,140)).tobytes()
        acquisition = dict(source='local_reference_image')
    tag = identify(np.frombuffer(raw, dtype=np.uint8).reshape((480,640,3)))
    if tag_only:
        return dict(acquisition=acquisition, rgb_sha256=hashlib.sha256(raw).hexdigest(),
                    box_identity=tag, command_publications=0)
    output = subprocess.run(['bash', str(HERE/'box_gpu.sh')], input=raw,
                            stdout=subprocess.PIPE, check=True, timeout=80)
    report = json.loads(output.stdout)
    if report['rgb_sha256'] != hashlib.sha256(raw).hexdigest():
        raise ValueError('detector frame mismatch')
    return dict(acquisition=acquisition, detector=report, box_identity=tag, command_publications=0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--image',type=Path)
    source.add_argument('--stationary-camera',action='store_true')
    parser.add_argument('--tag-only', action='store_true', help='only check the assigned box marker')
    args = parser.parse_args()
    print(json.dumps(observe(args.image, args.tag_only), indent=2, allow_nan=False))
