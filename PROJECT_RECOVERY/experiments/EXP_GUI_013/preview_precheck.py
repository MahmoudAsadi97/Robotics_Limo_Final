"""Check the private single-frame preview scope and report release using host metadata only."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import stat
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EXP = 'EXP_GUI_013'
IMAGE = 'sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401'
SOURCE_FIXTURE = 'f990e5213f539eea6e196b906e0c9aeed524a982a91c30d7132d2af7e2ac0070'
HELPER = '3e4599888131bac46a61f300b72a24073c1b995e7279403e5383d48ff2795e40'
ATTESTATIONS = ('approved', 'present', 'local_preview', 'area_clear', 'local_stop_reachable')


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text())


def write_once(path, record):
    with path.open('x') as out:
        json.dump(record, out, indent=2)
        out.write('\n')
        out.flush()
        os.fsync(out.fileno())


def approval_record(live):
    path = live / 'approval.json'
    rec = read_json(path)
    require(rec.get('experiment') == EXP and rec.get('proposal_sha256') == sha(HERE / 'proposal.md'),
            'approval does not match this preview proposal')
    require(isinstance(rec.get('supervisor_reply'), str) and rec['supervisor_reply'].strip()
            and all(rec.get('lead_attestation', {}).get(k) is True for k in ATTESTATIONS),
            'current supervisor reply and preview scope attestations are required')
    return sha(path)


def verify_pins(pins):
    for key, pin in pins.items():
        p = (ROOT / key).resolve(strict=True)
        require(not Path(key).is_absolute() and ROOT in p.parents and sha(p) == pin,
                'rehearsed source changed: ' + key)


def verify_rehearsal():
    camera_fixture = HERE.parent / 'EXP_VLA_006/fixture/result.json'
    require(sha(camera_fixture) == SOURCE_FIXTURE, 'camera fixture provenance changed')
    old = read_json(camera_fixture)['source_sha256']
    camera_inputs = {k: v for k, v in old.items() if '/EXP_RGB_' in k or
                     ('/EXP_VLA_006/' in k and Path(k).name in
                      ('camera.sh', 'camera_prepare.py', 'frame_transfer.h', 'frame_transfer.patch', 'run_stages.py'))}
    verify_pins(camera_inputs)
    receipt, manifest = HERE / 'fixture/receipt.json', HERE / 'fixture/verification.json'
    rec = read_json(manifest)
    require(rec.get('passed') is True and rec.get('receipt_sha256') == sha(receipt),
            'current local GUI rehearsal and receipt verification are required')
    rehearsal = read_json(receipt)
    screen = rehearsal.get('viewer', {})
    rgb = '58406e162401bc70212af83b77cda0de8401ba733278c2894048168cc7eed675'
    require(rehearsal.get('experiment') == EXP and rehearsal.get('mode') == 'fixture'
            and rehearsal.get('passed') is True and rehearsal.get('camera', {}).get('rgb8_sha256') == rgb
            and screen.get('pixels_match') is True and screen.get('platform') == 'offscreen'
            and (screen.get('width'), screen.get('height')) == (640, 480)
            and screen.get('input_rgb_sha256') == screen.get('rendered_rgb_sha256') == rgb,
            'viewer fixture must show the exact synthetic camera frame')
    required = {str(p.relative_to(ROOT)) for p in (HERE/'preview.py', HERE/'preview_precheck.py', HERE/'viewer.py')}
    require(required.issubset(rec['source_sha256']), 'GUI rehearsal is missing runtime source pins')
    verify_pins(rec['source_sha256'])
    return dict(verification_sha256=sha(manifest), receipt_sha256=sha(receipt), camera_fixture_sha256=SOURCE_FIXTURE)


def ownership():
    common = HERE.parent / 'EXP_SCAN_007/host_precheck.py'
    require(sha(common) == HELPER, 'reviewed device ownership helpers changed')
    helpers = runpy.run_path(str(common))
    run = helpers['command']
    endpoint = Path('/dev/video0')
    meta = Path('/sys/class/video4linux/video0').resolve(strict=True)
    usb = next(p for p in meta.parents if (p/'idVendor').is_file() and (p/'idProduct').is_file())
    usb_node = Path('/dev/bus/usb') / f"{int((usb/'busnum').read_text()):03}" / f"{int((usb/'devnum').read_text()):03}"
    siblings = sorted(Path('/dev')/p.name for p in Path('/sys/class/video4linux').glob('video*')
                      if usb in p.resolve(strict=True).parents)
    targets = [p.resolve(strict=True) for p in [*siblings, usb_node, Path('/dev/ttyTHS0')]]
    owners = run('fuser', *(str(p) for p in targets), expected=(0, 1))
    conflicts = helpers['conflicting_containers'](targets)
    st = endpoint.stat()
    name = (meta/'name').read_text().strip()
    vendor = (usb/'idVendor').read_text().strip()
    product = (usb/'idProduct').read_text().strip()
    index = (meta/'index').read_text().strip()
    identity = (not endpoint.is_symlink() and stat.S_ISCHR(st.st_mode)
                and (os.major(st.st_rdev), os.minor(st.st_rdev)) == (81, 0)
                and (meta/'dev').read_text().strip() == '81:0' and index == '0'
                and (vendor, product) == ('2bc5', '0557') and name.startswith('Dabai DC1'))
    clear = owners.returncode == 1 and not owners.stdout.strip() and not owners.stderr.strip() and not conflicts
    return run, dict(identity_ok=identity, visible_owners_clear=clear, usb_vid_pid=[vendor, product],
                     camera_name=name, camera_index=index, usb_port=usb.name, targets=[str(p) for p in targets],
                     owner_pids=owners.stdout.strip(), owner_diagnostics=owners.stderr.strip(),
                     fuser_exit=owners.returncode, conflicting_containers=conflicts)


def precheck(live):
    approval = approval_record(live)
    rehearsal = verify_rehearsal()
    run, device = ownership()
    branch = run('git', 'branch', '--show-current').stdout.strip()
    origin = run('git', 'remote', 'get-url', 'origin').stdout.strip()
    head = run('git', 'rev-parse', 'HEAD').stdout.strip()
    host = os.uname().nodename
    image = run('docker', 'image', 'inspect', '--format', '{{.Id}}', IMAGE).stdout.strip()
    free = shutil.disk_usage(live).free
    names = ('limo_base', 'orbbec', 'ydlidar', 'collision_monit', 'controller_mana', 'nav2_controller',
             'cmd_vel_guard', 'teleop', 'twist_mux', 'v4l2_camera', 'usb_cam')
    matches = [line.strip() for line in run('ps', '-eo', 'pid=,comm=').stdout.splitlines()
               if any(n in line.lower() for n in names)]
    units = run('systemctl', 'list-units', '--type=service', '--state=running', '--no-legend', '--no-pager',
                'limo*', '*orbbec*', '*ydlidar*', '*teleop*', '*cmd*guard*', '*collision*').stdout.strip()
    checks = dict(approval=True, rehearsal=True, host=host == 'limo003367' and bool(os.getenv('SSH_CONNECTION') or os.getenv('SSH_CLIENT')),
                  workspace=Path(run('git', 'rev-parse', '--show-toplevel').stdout.strip()).resolve() == ROOT
                  and branch == 'Mahmoud_Dev' and origin == 'https://github.com/mahmoud-oscar-tofa/limo_nav.git',
                  image=image == IMAGE, disk=free > 2**20 and shutil.disk_usage('/dev/shm').free > 4 * 2**20,
                  camera=device['identity_ok'], owners=device['visible_owners_clear'], controllers=not matches and not units)
    return dict(experiment=EXP, passed=all(checks.values()), checks=checks, host=host, git_head=head, branch=branch,
                origin=origin, image=image, camera=device, matching_processes=matches, active_services=units,
                free_bytes=free, rehearsal=rehearsal, approval_sha256=approval)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('claim', 'postcheck'))
    parser.add_argument('live', type=Path)
    args = parser.parse_args()
    live = args.live.resolve(strict=True)
    require(live.parent == HERE and live.name.startswith('live-') and live.is_dir(), 'use the 013 live directory')
    marker = HERE / 'physical-attempt.json'
    if args.action == 'postcheck':
        require(read_json(marker)['live_directory'] == live.name, 'attempt identifier mismatch')
        dest = live / 'postcheck.json'
    else:
        require(not marker.exists() and not (live/'completion.json').exists(), 'attempt has already been claimed or closed')
        dest = live / 'host-precheck.json'
    try:
        if args.action == 'claim':
            report = precheck(live)
        else:
            _, device = ownership()
            report = dict(experiment=EXP, passed=device['identity_ok'] and device['visible_owners_clear'], camera=device)
    except Exception as exc:
        report = dict(experiment=EXP, passed=False, error=str(exc))
    report['checked_utc'] = datetime.now(timezone.utc).isoformat()
    write_once(dest, report)
    if args.action == 'claim' and report['passed']:
        write_once(marker, dict(experiment=EXP, live_directory=live.name, precheck_sha256=sha(dest),
                                approval_sha256=report['approval_sha256'], claimed_utc=report['checked_utc']))
    print(json.dumps({k:report[k] for k in ('passed','checks','error') if k in report}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
