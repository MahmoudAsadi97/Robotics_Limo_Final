"""Read-only host checks and single-use admission for the stationary classroom-profile scan."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREVIOUS = HERE.parent / 'EXP_SCAN_007'
EXPERIMENT = 'EXP_SCAN_008'
ROBOT = 'limo003367'
IMAGE = 'sha256:ba683c62c16e853ba6bd3fce0d8a1d0bbda43ef8a0ee53dab5e98bc6bef1a4fa'
PROFILE = 'ece32a7a2373db8c99592c46d9d40e9a04469230078b349ff5b5996df642d085'
DRIVER = '12e5deeb169b997b7ce0f2dbd46f61c43d4171a0b91d3b47e6be3d16a34ce509'
COMMON = '3e4599888131bac46a61f300b72a24073c1b995e7279403e5383d48ff2795e40'
SUGGESTED_REPLY = 'Yes, I approve EXP_SCAN_008; I’m beside limo003367, the area is clear, and I can reach the local stop.'
ATTESTATIONS = ('approved', 'present', 'area_clear', 'local_stop_reachable')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text())


def check_approval(record, proposal_hash):
    require(record.get('experiment') == EXPERIMENT and record.get('proposal_sha256') == proposal_hash,
            'approval must identify this experiment and proposal revision')
    reply = record.get('supervisor_reply')
    require(isinstance(reply, str) and reply.strip(), 'actual supervisor reply is missing')
    attestation = record.get('lead_attestation', {})
    require(reply == SUGGESTED_REPLY or all(attestation.get(k) is True for k in ATTESTATIONS),
            'current approval and supervision must be explicitly confirmed')


def check_fixture():
    verification = HERE / 'fixture/verification.json'
    manifest = read_json(verification)
    pins = manifest['source_sha256']
    inputs = [HERE / name for name in ('run.sh', 'observe.py', 'host_precheck.py')]
    inputs.extend(PREVIOUS / name for name in ('observe.py', 'isolation.py', 'host_precheck.py'))
    inputs.append(ROOT / 'PROJECT_RECOVERY/scripts/sensor_health.py')
    require(manifest.get('passed') is True and all(str(p.relative_to(ROOT)) in pins for p in inputs),
            'hardware-free rehearsal has not verified every required input')
    for key, pin in pins.items():
        path = (ROOT / key).resolve(strict=True)
        require(not Path(key).is_absolute() and ROOT in path.parents and sha(path) == pin,
                'rehearsed source changed: ' + key)
    output = HERE / 'fixture/stdout.json'
    fixture = read_json(output)
    config = fixture['config']
    params = config['effective_parameters']
    require(fixture.get('experiment_id') == EXPERIMENT and fixture.get('mode') == 'fixture'
            and fixture.get('fixture_passed') is True and 'physical_scan_passed' in fixture
            and fixture['physical_scan_passed'] is None and fixture['rows'] == [],
            'fixture output must be a successful device-free rehearsal for this experiment')
    require(config.get('stock_sha256') == PROFILE and config.get('executable_sha256') == DRIVER
            and params.get('port') == '/dev/ydlidar' and params.get('baudrate') == 230400
            and params.get('auto_reconnect') is False, 'rehearsal has unexpected driver or serial profile')
    return {'verification_sha256': sha(verification), 'output_sha256': sha(output)}


def gather(live):
    require(not (HERE / 'physical-attempt.json').exists(), 'the single physical attempt has already been claimed')
    require(not (live / 'completion.json').exists(), 'attempt has already closed')
    proposal = sha(HERE / 'proposal.md')
    approval = live / 'approval.json'
    check_approval(read_json(approval), proposal)
    fixture = check_fixture()
    helpers = PREVIOUS / 'host_precheck.py'
    require(sha(helpers) == COMMON, 'reviewed scanner metadata helpers changed')
    shared = runpy.run_path(str(helpers))
    command = shared['command']
    scanner = shared['scanner_identity'](Path('/dev/ydlidar'))
    targets = [Path(p).resolve(strict=True) for p in (scanner['tty'], scanner['usb_node'], '/dev/ttyTHS0')]
    owners = command('fuser', *(str(p) for p in targets), expected=(0, 1))
    containers = shared['conflicting_containers'](targets)
    processes = command('ps', '-eo', 'pid=,comm=').stdout.splitlines()
    matches = [line.strip() for line in processes if shared['CONTROLLERS'].search(line)]
    active = command('systemctl', 'list-units', '--type=service', '--state=running', '--no-legend', '--no-pager',
                     'limo*', '*ydlidar*', '*teleop*', '*cmd*guard*', '*collision*').stdout.strip()
    top = Path(command('git', 'rev-parse', '--show-toplevel').stdout.strip()).resolve()
    branch = command('git', 'branch', '--show-current').stdout.strip()
    remote = command('git', 'remote', 'get-url', 'origin').stdout.strip()
    head = command('git', 'rev-parse', 'HEAD').stdout.strip()
    host = os.uname().nodename
    ssh = bool(os.environ.get('SSH_CONNECTION') or os.environ.get('SSH_CLIENT'))
    image = command('docker', 'image', 'inspect', '--format', '{{.Id}}', IMAGE).stdout.strip()
    free = shutil.disk_usage(live).free
    checks = dict(approval=True, rehearsal=True, host=host == ROBOT and ssh, image=image == IMAGE,
                  workspace=top == ROOT and branch == 'Mahmoud_Dev'
                  and remote == 'https://github.com/mahmoud-oscar-tofa/limo_nav.git', free_space=free > 1024**2,
                  scanner_identity=scanner['usb_port'] == '1-2.4' and scanner['driver'] == 'cp210x'
                  and scanner['usb_vid'] == '10c4' and scanner['usb_pid'] == 'ea60',
                  visible_owners=owners.returncode == 1 and not owners.stdout.strip() and not owners.stderr.strip(),
                  controllers=not matches and not active and not containers)
    return dict(passed=all(checks.values()), experiment=EXPERIMENT, checks=checks, host=host, ssh_session=ssh,
                git_root=str(top), branch=branch, git_head=head, remote=remote, image=image, scanner=scanner,
                free_bytes=free, owner_pids=owners.stdout.strip(), owner_diagnostics=owners.stderr.strip(),
                fuser_exit=owners.returncode, matching_processes=matches, active_services=active,
                conflicting_containers=containers, fixture=fixture, proposal_sha256=proposal,
                approval_sha256=sha(approval), checked_utc=datetime.now(timezone.utc).isoformat())


def save_exclusive(path, record):
    with path.open('x') as out:
        json.dump(record, out, indent=2)
        out.write('\n')
        out.flush()
        os.fsync(out.fileno())


def claim(live):
    report = live / 'host-precheck.json'
    previous = read_json(report)
    require(previous.get('passed') is True and previous.get('experiment') == EXPERIMENT,
            'this attempt requires a successful host precheck')
    current = gather(live)
    require(current['passed'], 'host precheck no longer passes: ' + str(current['checks']))
    fields = ('host', 'git_head', 'image', 'scanner', 'fixture', 'approval_sha256', 'proposal_sha256')
    require(all(current[key] == previous.get(key) for key in fields), 'host, approval or inputs changed since precheck')
    marker = dict(experiment=EXPERIMENT, live_directory=live.name, precheck_sha256=sha(report),
                  claimed_utc=current['checked_utc'], approval_sha256=current['approval_sha256'])
    save_exclusive(HERE / 'physical-attempt.json', marker)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('check', 'claim'))
    parser.add_argument('live', type=Path)
    args = parser.parse_args()
    live = args.live.resolve(strict=True)
    require(live.parent == HERE and live.is_dir() and live.name.startswith('live-'),
            'choose this experiment’s existing live directory')
    if args.action == 'claim':
        claim(live)
        return 0
    try:
        result = gather(live)
    except Exception as exc:
        result = {'passed': False, 'experiment': EXPERIMENT, 'error': str(exc)}
    save_exclusive(live / 'host-precheck.json', result)
    print(json.dumps({key: result[key] for key in ('passed', 'checks', 'error') if key in result}))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
