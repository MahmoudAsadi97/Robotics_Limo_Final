"""One-way local stop request scoped to the current operator and supervised run."""
import os
from pathlib import Path
import stat
import tempfile
import time

PREFIX = 'limo-supervisor-v2-'
STOP = 'dashboard-stop'


def sessions(scope=None):
    result = []
    paths = [scope] if scope is not None else Path(tempfile.gettempdir()).glob(PREFIX+'*')
    for path in paths:
        try:
            meta = path.lstat()
            if (meta.st_uid == os.getuid() and stat.S_ISDIR(meta.st_mode)
                    and stat.S_IMODE(meta.st_mode) == 0o700
                    and 0 <= time.time()-(path/'heartbeat').stat().st_mtime <= .6):
                result.append(path)
        except OSError:
            continue
    return result


def status(scope=None):
    active = sessions(scope)
    if not active:
        return 'unavailable'
    return 'requested' if all((path/STOP).exists() for path in active) else 'available'


def request(scope=None):
    active = sessions(scope)
    if not active:
        raise RuntimeError('No supervised mission')
    for path in active:
        try:
            (path/STOP).touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            pass


CAP = 'forward-limit-mm-s'


def read_limit(folder):
    from speed_gate import valid
    value = int((folder/CAP).read_text())
    if not valid(value):
        raise ValueError('Invalid speed limit')
    return value


def limit_status(scope=None):
    active = sessions(scope)
    if len(active) != 1 or (active[0]/STOP).exists():
        return None
    try:
        return read_limit(active[0])
    except (OSError,ValueError):
        return None


def set_limit(value, scope=None):
    from speed_gate import valid
    if not valid(value):
        raise ValueError('Use 50 to 100 mm/s')
    active = sessions(scope)
    if len(active) != 1 or (active[0]/STOP).exists() or not (active[0]/CAP).is_file():
        raise RuntimeError('No unique speed-controlled session')
    root = active[0]
    with tempfile.NamedTemporaryFile(mode='w', dir=root, delete=False) as out:
        out.write(str(value))
    os.replace(out.name,root/CAP)
