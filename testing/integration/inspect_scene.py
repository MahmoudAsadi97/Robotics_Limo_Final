"""One stationary frame and an offline text-prompt probe. No ROS or motion client."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import time

from scene_probe import prompts, ENGINES, REVISION

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXP = ROOT / 'PROJECT_RECOVERY/experiments'
CAMERA = EXP / 'EXP_VLA_006'
FIXTURE = '58406e162401bc70212af83b77cda0de8401ba733278c2894048168cc7eed675'


def check(host):
    run, camera = runpy.run_path(str(EXP/'EXP_GUI_013/preview_precheck.py'))['ownership']()
    controllers = runpy.run_path(str(EXP/'EXP_SCAN_007/host_precheck.py'))['CONTROLLERS']
    services = run('systemctl', 'list-units', '--type=service', '--state=running', '--no-legend',
                   '--no-pager', 'limo*', '*orbbec*', '*ydlidar*', '*teleop*', '*cmd*guard*', '*collision*')
    checks = dict(camera=camera['identity_ok'], free=camera['visible_owners_clear'],
                  controllers_idle=not controllers.search(run('ps', '-eo', 'comm=').stdout),
                  services_idle=not services.stdout.strip(), host=host == os.uname().nodename,
                  branch=run('git', 'branch', '--show-current').stdout.strip() == 'Mahmoud_Dev',
                  origin=run('git', 'remote', 'get-url', 'origin').stdout.strip() ==
                  'https://github.com/mahmoud-oscar-tofa/limo_nav.git')
    return dict(passed=all(checks.values()), checks=checks, usb_port=camera['usb_port'],
                device=camera['camera_name'], utc=datetime.now(timezone.utc).isoformat())


def observe(args, folder, report):
    mode = 'capture-approved' if args.stationary_host else 'fixture'
    stages = runpy.run_path(str(CAMERA/'run_stages.py'))
    report.update(mode=mode, queries=prompts(args.objects), host=os.uname().nodename,
                  base=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                  sources={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                           (Path(__file__), HERE/'scene_probe.py', HERE/'box_gpu.sh', CAMERA/'camera.sh')})
    if args.stationary_host:
        report['authorization'] = 'Standing stationary observation, TEST_APPROVALS.md'
        report['before'] = check(args.stationary_host)
        if not report['before']['passed']:
            raise RuntimeError('stationary precheck failed')
    try:
        with (folder/'camera.txt').open('xb') as err:
            raw = subprocess.check_output(['bash', str(CAMERA/'camera.sh'), mode], stderr=err, timeout=16)
    finally:
        if args.stationary_host:
            report['after'] = check(args.stationary_host)
            if not report['after']['passed']:
                raise RuntimeError('release check failed')
    receipt = stages['camera_receipt']((folder/'camera.txt').read_bytes(), mode)
    digest = hashlib.sha256(raw).hexdigest()
    if (len(raw) != 640*480*3 or digest != receipt['rgb8_sha256']
            or (mode == 'fixture' and digest != FIXTURE)):
        raise ValueError('frame verification failed')
    start = time.monotonic()
    with (folder/'gpu.txt').open('xb') as err:
        output = subprocess.check_output(['bash', str(HERE/'box_gpu.sh'), '--scene', *report['queries']],
                                         input=raw, stderr=err, timeout=80)
    report['gpu_process_s'] = time.monotonic() - start
    result = json.loads(output)
    if (result['rgb_sha256'] != digest or result['queries'] != report['queries']
            or result['engine'] not in ENGINES or result['revision'] != REVISION):
        raise ValueError('detector receipt mismatch')
    report['result'] = result
    if args.preview:
        from PIL import Image, ImageDraw
        image = Image.frombytes('RGB', (640, 480), raw)
        draw = ImageDraw.Draw(image)
        for i, row in reversed(list(enumerate(result['proposals'], 1))):
            x, y, u, v = row['xyxy']
            draw.rectangle((x, y, u, v), outline='lime', width=2)
            label = f"{i} {row['query']} {row['score']:.2f}".encode('ascii', 'replace').decode()
            draw.text((x+2, y+2), label, fill='white', stroke_width=2, stroke_fill='black')
        image.save(folder/'preview.png')
    report['passed'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stationary-host', help='explicit host for one physical snapshot, default synthetic')
    parser.add_argument('--preview', action='store_true', help='keep a private PNG outside Git')
    parser.add_argument('objects', nargs='+')
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp(prefix='limo-scene-', dir=Path.home()))
    print(folder, flush=True)
    report = dict(passed=False, command_publications=0)
    try:
        observe(args, folder, report)
    finally:
        with (folder/'report.json').open('x') as out:
            json.dump(report, out, indent=2, allow_nan=False)
            out.write('\n')
    print(json.dumps(report['result'], indent=2))


if __name__ == '__main__':
    main()
