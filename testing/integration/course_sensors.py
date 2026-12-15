"""Own the physical camera and scanner for one bounded ROS observation session."""
from contextlib import contextmanager, ExitStack
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent


@contextmanager
def sensor_lease(wait=0):
    directory = Path.home()/'.cache/limo-nav'
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (directory/'direct-sensors.lock').open('a') as lease:
        deadline = time.monotonic()+wait
        while True:
            try:
                fcntl.flock(lease,fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise RuntimeError('the sensor session is busy')
                time.sleep(.15)
        yield


def stop(process, sig):
    if process.poll() is not None:
        return
    process.send_signal(sig)
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=10)


def run():
    vision_args, bridge_args, export_args = [], [], []
    if len(sys.argv) != 1:
        if len(sys.argv) != 3 or sys.argv[1] != '--instruction':
            raise ValueError('Expected --instruction followed by one quoted request')
        from search_course import target_from_instruction
        target_from_instruction(sys.argv[2])
        vision_args = sys.argv[1:]
        bridge_args = ['--search']
        export_args = ['search']
    seconds = int(os.environ.get('LIMO_SENSOR_SECONDS', '120'))
    if not 20 <= seconds <= 600:
        raise ValueError('LIMO_SENSOR_SECONDS must be between 20 and 600')
    os.environ['LIMO_SENSOR_SECONDS'] = str(seconds)
    streams = str(HERE/'course_streams.py')
    for sig in (signal.SIGTERM,signal.SIGHUP):
        signal.signal(sig, lambda signum, _: sys.exit(128+signum))
    with ExitStack() as cleanup:
        cleanup.enter_context(sensor_lease(wait=20))
        subprocess.run([sys.executable,'-B',streams,*bridge_args,'--require-idle','--timeout','2'],check=True)
        relay_dir = cleanup.enter_context(tempfile.TemporaryDirectory(prefix='limo-sensor-relay-'))
        children = []

        def start(name, command, interrupt=signal.SIGTERM):
            process = subprocess.Popen(command, start_new_session=True)
            cleanup.callback(stop, process, interrupt)
            children.append((name, process))

        deadline = time.monotonic()+seconds
        start('sensor import', [sys.executable, '-B', str(HERE/'course_bridge_host.py'),
                                str(Path(relay_dir)/'sensors.sock'),*bridge_args])
        start('sensor export', ['bash', str(HERE/'course_export.sh'), relay_dir,*export_args])
        for script in ('course_scan.sh', 'course_camera.sh'):
            start(script, ['bash', str(HERE/script), 'run'])
        start('box observer', [sys.executable, '-B', str(HERE/'final_vision.py'),*vision_args], signal.SIGINT)
        monitor = subprocess.Popen([sys.executable,'-B',streams,*bridge_args,'--watch','--timeout',str(seconds),
                                    '--deadline',str(deadline)],start_new_session=True)
        cleanup.callback(stop,monitor,signal.SIGTERM)
        while monitor.poll() is None:
            for name,p in children:
                if p.poll() is not None:
                    raise RuntimeError(f'{name} exited with status {p.returncode}')
            if time.monotonic()>deadline+5:
                raise RuntimeError('sensor monitor failed to close by the session deadline')
            time.sleep(.2)
        if monitor.returncode:
            raise RuntimeError('sensor streams failed to reach or recover readiness before the session ended')


if __name__ == '__main__':
    try:
        run()
    except KeyboardInterrupt:
        print('Sensor session stopped locally.',file=sys.stderr)
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as error:
        sys.exit(str(error))
