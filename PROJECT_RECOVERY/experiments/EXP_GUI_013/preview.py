"""One private GUI frame from the verified Dabai capture or its hardware-free fixture."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import resource
import runpy
import subprocess
import sys
import time

from PIL import Image

HERE = Path(__file__).resolve().parent
CAMERA = HERE.parent / 'EXP_VLA_006'
FIXTURE_RGB = '58406e162401bc70212af83b77cda0de8401ba733278c2894048168cc7eed675'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['fixture', 'capture-approved'])
    parser.add_argument('evidence', type=Path)
    parser.add_argument('frame', type=Path)
    args = parser.parse_args()
    evidence = args.evidence.resolve(strict=True)
    frame_dir = args.frame.parent.resolve(strict=True)
    dest = frame_dir / args.frame.name
    live = args.mode == 'capture-approved'
    if evidence.parent != HERE or not (evidence.name.startswith('live-') if live else evidence.name == 'fixture'):
        parser.error('expected an existing private experiment evidence directory')
    if (frame_dir.parent != Path('/dev/shm') or frame_dir.stat().st_uid != os.getuid()
            or frame_dir.stat().st_mode & 0o077 or os.path.lexists(dest) or dest.suffix.lower() != '.png'):
        parser.error('use a new PNG in a private, owned display directory under /dev/shm')
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    gate = [sys.executable, '-B', str(HERE / 'preview_precheck.py')]
    if live:
        subprocess.run(gate + ['claim', str(evidence)], check=True)
    started = time.monotonic()
    report = dict(experiment='EXP_GUI_013', mode=args.mode, passed=False,
                  started_utc=datetime.now(timezone.utc).isoformat())
    try:
        cap = subprocess.run(['bash', str(CAMERA / 'camera.sh'), args.mode], capture_output=True, timeout=16)
        with (evidence / 'camera-trace.txt').open('xb') as trace:
            trace.write(cap.stderr)
        if cap.returncode or len(cap.stdout) != 640 * 480 * 3:
            raise RuntimeError('capture did not return one complete packed RGB frame')
        camera = runpy.run_path(str(CAMERA / 'run_stages.py'))['camera_receipt'](cap.stderr, args.mode)
        rgb_hash = hashlib.sha256(cap.stdout).hexdigest()
        if rgb_hash != camera['rgb8_sha256'] or (not live and rgb_hash != FIXTURE_RGB):
            raise ValueError('capture receipt and RGB pixels disagree')
        report['camera'] = camera
        viewer = subprocess.run([sys.executable, '-B', str(HERE / 'viewer.py'), str(dest)], input=cap.stdout,
                                capture_output=True, timeout=12)
        del cap
        if viewer.returncode:
            raise RuntimeError('GUI rendering failed: ' + viewer.stderr.decode(errors='replace')[-600:])
        report['viewer'] = json.loads(viewer.stdout)
        with Image.open(dest) as displayed:
            if displayed.size != (640, 480) or hashlib.sha256(displayed.convert('RGB').tobytes()).hexdigest() != rgb_hash:
                raise ValueError('displayed image differs from the capture')
        report['passed'] = True
    except Exception as exc:
        report['error'] = str(exc)
    finally:
        if live:
            post = subprocess.run(gate + ['postcheck', str(evidence)], capture_output=True, text=True, timeout=15)
            report['postcheck_exit'] = post.returncode
            if post.returncode:
                report.update(passed=False, postcheck_error=(post.stderr or post.stdout)[-500:])
        report['elapsed_s'] = time.monotonic() - started
        report['completed_utc'] = datetime.now(timezone.utc).isoformat()
        with (evidence / 'receipt.json').open('x') as out:
            print(json.dumps(report, indent=2), file=out)
    if not report['passed'] and dest.is_file():
        dest.unlink()
    print(json.dumps({key:report[key] for key in ('mode','passed','error','postcheck_error') if key in report}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
