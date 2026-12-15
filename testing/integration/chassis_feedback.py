"""Bounded stationary LIMO telemetry capture. No ROS, outgoing packets or drive mode."""
import collections
import fcntl
import json
import os
from pathlib import Path
import runpy
import select
import signal
import stat
import struct
import subprocess
import tempfile
import termios
import time

import robot_profile


def frames(buffer):
    while len(buffer) >= 14:
        if not buffer.startswith(b'\x55\x0e'):
            del buffer[0]
            continue
        if sum(buffer[4:12]) % 256 != buffer[13]:
            del buffer[0]
            yield None, None
            continue
        yield int.from_bytes(buffer[2:4], 'big'), bytes(buffer[4:12])
        del buffer[:14]


def receive(fd, duration, output, sink=None, closed=None):
    original = termios.tcgetattr(fd)
    config = termios.tcgetattr(fd)
    config[:6] = [0, 0, termios.CLOCAL | termios.CREAD | termios.CS8,
                  0, termios.B460800, termios.B460800]
    config[6][termios.VMIN] = 0
    config[6][termios.VTIME] = 0
    buf = bytearray()
    counts = collections.Counter()
    modes, errors, controls, states = set(), set(), set(), set()
    wheels = []
    motion = []
    times = []
    start = time.monotonic()
    try:
        termios.tcsetattr(fd,termios.TCSANOW,config)
        while time.monotonic()-start < duration and not (closed and closed.is_set()):
            if not select.select([fd],[],[],.05)[0]:
                continue
            data = os.read(fd,4096)
            if not data:
                raise RuntimeError('UART disconnected')
            now = time.monotonic()-start
            buf.extend(data)
            for key, body in frames(buf):
                counts[hex(key) if key else 'invalid'] += 1
                if key is None:
                    continue
                print(json.dumps([now,key,body.hex()]),file=output)
                if sink is not None:
                    sink(key,body)
                if key == 0x211:
                    states.add(body[0])
                    controls.add(body[1])
                    modes.add(body[6])
                    errors.add(int.from_bytes(body[4:6],'big'))
                elif key == 0x221:
                    motion.append(struct.unpack('>hhhh',body))
                    times.append(now)
                elif key == 0x311:
                    wheels.append(struct.unpack('>ii',body))
    finally:
        termios.tcsetattr(fd,termios.TCSANOW,original)
    if closed is not None and closed.is_set():
        duration = min(duration, time.monotonic()-start)
    gaps = [b-a for a,b in zip([0]+times,times+[duration])]
    still = bool(motion) and all(v[:3]==(0,0,0) for v in motion)
    return dict(duration_s=duration, counts=dict(counts), motion_modes=sorted(modes),
                control_modes=sorted(controls), vehicle_states=sorted(states),
                error_codes=sorted(errors), stationary_velocity=still,
                wheel_counters_constant=len(wheels)>1 and len(set(wheels))==1,
                max_motion_gap_s=round(max(gaps),4),
                feedback_complete=all(counts[hex(k)]>=2 for k in
                                      (0x211,0x221,0x311,0x321,0x322,0x323)),
                motion_authorized=False)


def capture(path,duration,output,sink=None,closed=None):
    if path.is_symlink() or not path.is_char_device():
        raise ValueError('Expected direct UART device')
    fd = os.open(path,os.O_RDONLY|os.O_NOCTTY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        if not stat.S_ISCHR(os.fstat(fd).st_mode) or os.fstat(fd).st_rdev != path.stat().st_rdev:
            raise RuntimeError('Device changed')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        fcntl.ioctl(fd,termios.TIOCEXCL)
        try:
            return receive(fd,duration,output,sink,closed)
        finally:
            fcntl.ioctl(fd,termios.TIOCNXCL)
    finally:
        os.close(fd)


def preflight():
    profile = robot_profile.local()
    path = Path(profile['base'])
    if not profile['launcher_modes'] or path!=Path('/dev/ttyTHS0'):
        raise RuntimeError('Unreviewed unit or port')
    device = path.stat()
    if (Path('/sys/class/tty')/path.name/'dev').read_text().strip() != (
            f'{os.major(device.st_rdev)}:{os.minor(device.st_rdev)}'):
        raise RuntimeError('Unexpected device identity')
    if path.name in Path('/proc/consoles').read_text():
        raise RuntimeError('UART in console use')
    owners = subprocess.run(['fuser',str(path)],capture_output=True,timeout=5)
    services = subprocess.check_output(['systemctl','list-units','--no-legend','--no-pager',
        '--type=service','--state=running','*limo*','*getty*THS0*'],timeout=5)
    helper = Path(__file__).resolve().parents[2]/'PROJECT_RECOVERY/experiments/EXP_SCAN_007/host_precheck.py'
    conflicts = runpy.run_path(str(helper))['conflicting_containers']([path])
    if (owners.returncode!=1 or owners.stdout or owners.stderr or services.strip()
            or conflicts):
        raise RuntimeError('Cannot establish idle base. Leave any existing sessions untouched.')
    return profile


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--listen',action='store_true',help='Receive for five seconds on the local UART')
    args = parser.parse_args()
    unit = preflight()
    print(json.dumps(unit))
    if args.listen:
        if not os.isatty(0):
            raise SystemExit('Run locally in an attended terminal')
        def interrupted(*unused):
            raise KeyboardInterrupt
        for sig in (signal.SIGHUP,signal.SIGTERM):
            signal.signal(sig,interrupted)
        folder = Path(tempfile.mkdtemp(prefix='limo-feedback-',dir=Path.home()))
        print('Local log:',folder,flush=True)
        (folder/'unit.json').write_text(json.dumps(unit))
        with (folder/'samples.jsonl').open('x') as out:
            result = capture(Path(unit['base']),5.,out)
        print(json.dumps(result,indent=2))
        (folder/'summary.json').write_text(json.dumps(result,indent=2))
        if (not result['feedback_complete'] or not result['stationary_velocity']
                or not result['wheel_counters_constant'] or result['error_codes'] != [0]
                or result['max_motion_gap_s']>.25 or result['counts'].get('invalid')):
            raise SystemExit('Feedback incomplete or inconsistent. Keep the chassis stationary.')
