"""Verify scanner ownership before consuming the new shadow experiment's one scanner launch."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
HELPER_DIGEST = '3e4599888131bac46a61f300b72a24073c1b995e7279403e5383d48ff2795e40'


def main(folder):
    live = Path(folder).resolve(strict=True)
    if live.parent != HERE or not live.is_dir() or not live.name.startswith('live-'):
        raise ValueError('select the existing EXP_SHADOW_014 attempt directory')
    record = (live / 'approval.json').read_bytes()
    if json.loads(record).get('experiment') != 'EXP_SHADOW_014':
        raise ValueError('current shadow experiment approval record required')
    if os.uname().nodename != 'limo003367':
        raise ValueError('incorrect robot')
    helper = HERE.parent / 'EXP_SCAN_007/host_precheck.py'
    if hashlib.sha256(helper.read_bytes()).hexdigest() != HELPER_DIGEST:
        raise ValueError('scanner metadata checks changed')
    common = runpy.run_path(str(helper))
    scanner = common['scanner_identity'](Path('/dev/ydlidar'))
    if (scanner['usb_port'], scanner['driver'], scanner['usb_vid'], scanner['usb_pid']) != (
            '1-2.4', 'cp210x', '10c4', 'ea60'):
        raise ValueError('unexpected scanner metadata')
    targets = [Path(p).resolve(strict=True) for p in (scanner['tty'], scanner['usb_node'], '/dev/ttyTHS0')]
    owners = common['command']('fuser', *(str(p) for p in targets), expected=(0, 1))
    if owners.returncode != 1 or owners.stdout.strip() or owners.stderr.strip() or common['conflicting_containers'](targets):
        raise ValueError('scanner or base driver already owned')
    with (live / 'scan-claim.json').open('x') as out:
        json.dump(dict(experiment='EXP_SHADOW_014', stream='scan', scanner=scanner,
                       approval_sha256=hashlib.sha256(record).hexdigest(),
                       claimed_utc=datetime.now(timezone.utc).isoformat()), out, indent=2)
        out.write('\n')
        out.flush()
        os.fsync(out.fileno())


if __name__ == '__main__':
    try:
        main(sys.argv[1])
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
