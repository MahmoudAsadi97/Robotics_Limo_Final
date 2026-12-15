"""Verify scanner identity and container boundaries before running the stationary observer."""
import json
import os
from pathlib import Path
import re
import runpy
import stat
import sys

SCANNER = Path('/dev/ydlidar')
PSEUDO = {(1, 3), (1, 5), (1, 7), (1, 8), (1, 9), (5, 0), (5, 2)}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def serial_identity(dev):
    s = dev.stat()
    major, minor = os.major(s.st_rdev), os.minor(s.st_rdev)
    require(stat.S_ISCHR(s.st_mode) and major == 188, 'expected USB-serial char device')
    tty = Path(f'/sys/dev/char/{major}:{minor}').resolve(strict=True)
    require(re.fullmatch(r'ttyUSB[0-9]+', tty.name), 'unexpected serial endpoint')
    require((tty / 'device/driver').resolve(strict=True).name == 'cp210x', 'expected CP210x driver')
    usb = next((p for p in tty.parents if (p / 'idVendor').is_file() and (p / 'idProduct').is_file()), None)
    require(usb and (usb / 'idVendor').read_text().strip() == '10c4'
            and (usb / 'idProduct').read_text().strip() == 'ea60', 'unexpected USB VID/PID')
    return tty.name, (major, minor), usb.name


def resolve_host_alias():
    require(SCANNER.is_symlink(), 'the expected LiDAR alias is missing')
    source = SCANNER.resolve(strict=True)
    name, _, _ = serial_identity(source)
    require(source == Path('/dev') / name, 'alias differs from the kernel serial device')
    return str(source)


def inspect(live):
    require(Path('/.dockerenv').exists() and os.geteuid() and os.uname().nodename == 'limo-scan-observer',
            'expected the nonroot sensor-only container')
    require(os.statvfs('/').f_flag & os.ST_RDONLY, 'writable root')
    require(set(os.listdir('/sys/class/net')) == {'lo'}, 'unexpected network')
    require(os.getenv('ROS_DOMAIN_ID') == '94' and os.getenv('ROS_AUTOMATIC_DISCOVERY_RANGE') == 'LOCALHOST',
            'unexpected ROS discovery settings')
    status = dict(l.split(':', 1) for l in Path('/proc/self/status').read_text().splitlines() if ':' in l)
    require(status['NoNewPrivs'].strip() == '1' and int(status['CapBnd'], 16) == 0, 'unexpected privileges')
    pid1 = Path('/proc/1/cmdline').read_bytes().split(b'\0')
    prefix = [b'/sbin/docker-init', b'--', b'/usr/bin/timeout', b'-s', b'TERM', b'-k', b'2', b'28']
    require(pid1[:len(prefix)] == prefix, 'missing private PID namespace or driver deadline')
    require(all(not Path(p).exists() for p in ('/run/docker.sock', '/var/run/docker.sock', '/dev/bus/usb')),
            'host socket or USB bus is exposed')
    require(SCANNER.exists() == live, 'unexpected scanner visibility')
    identity = None
    if live:
        name, devno, usb = serial_identity(SCANNER)
        require(not SCANNER.is_symlink() and os.getenv('SCAN_SOURCE_TTY') == name and
                os.getenv('SCAN_SOURCE_DEV') == f'{devno[0]:x}:{devno[1]:x}', 'host and inner scanner differ')
        identity = dict(tty=name, device=devno, vid_pid='10c4:ea60', usb_port=usb)
    for entry in Path('/dev').rglob('*'):
        try:
            s = entry.stat()
        except FileNotFoundError:
            continue
        require(not stat.S_ISBLK(s.st_mode) and not stat.S_ISSOCK(s.st_mode), 'unexpected device or socket ' + str(entry))
        if stat.S_ISCHR(s.st_mode):
            dev = (os.major(s.st_rdev), os.minor(s.st_rdev))
            require(dev in PSEUDO or (live and entry == SCANNER and dev == devno),
                    'unexpected character device ' + str(entry))
    return dict(isolation='verified', mode='capture-approved' if live else 'fixture', scanner=identity,
                effective_uid=os.geteuid(), local_deadline_s=30)


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'resolve':
        print(resolve_host_alias())
    else:
        require(mode in ('fixture', 'capture-approved'), 'unknown experiment mode')
        print(json.dumps(inspect(mode == 'capture-approved')), file=sys.stderr, flush=True)
        sys.argv = ['/observe.py', mode]
        runpy.run_path('/observe.py', run_name='__main__')
