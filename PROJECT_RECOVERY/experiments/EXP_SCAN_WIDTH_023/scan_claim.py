"""Reserve one stationary scanner start following a device-free rehearsal."""
import hashlib
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent


def inspect_host():
    shadow = HERE.parent / 'EXP_SHADOW_014'
    sys.path.insert(0, str(shadow))
    try:
        return runpy.run_path(str(shadow / 'run.py'))['inspect_host']()
    finally:
        sys.path.pop(0)


def claim(folder):
    folder = Path(folder).resolve(strict=True)
    if folder.parent != HERE or not folder.name.startswith('live-'):
        raise ValueError('select a new live attempt in this experiment')
    fixture = json.loads((HERE / 'fixture.json').read_text())
    if not fixture['fixture_passed'] or fixture['config']['effective_parameters']['angle_max'] != 180:
        raise ValueError('expected full-width device-free rehearsal')
    check = inspect_host()
    if not check['passed']:
        raise ValueError(str(check['checks']))
    record = dict(experiment=HERE.name, checks=check['checks'], checked_utc=check['checked_utc'],
                  host=check['host'], authorization='standing stationary instruction following EXP_GUI_013',
                  procedure_sha256=hashlib.sha256((HERE / 'procedure.md').read_bytes()).hexdigest())
    with (folder / 'precheck.json').open('x') as out:
        json.dump(record, out, indent=2)
        out.write('\n')


if __name__ == '__main__':
    claim(sys.argv[1])
