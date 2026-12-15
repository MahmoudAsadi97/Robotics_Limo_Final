"""Host dashboard for a device-free navigation run. Private socket, no DDS on host."""
import argparse
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import threading
import time

import hallway
import mission_stop
from search_course import target_from_instruction


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('target')
    parser.add_argument('port',type=int)
    parser.add_argument('layout',choices=['room','corner'])
    args = parser.parse_args()
    target = target_from_instruction('find '+args.target)
    if not 1024 <= args.port <= 65535:
        parser.error('Invalid dashboard port')
    with tempfile.TemporaryDirectory(prefix='limo-private-nav-') as name, socket.socket(
            socket.AF_UNIX) as server, hallway.ThreadingHTTPServer(
            ('127.0.0.1',args.port), hallway.Handler) as http:
        root = Path(name)
        beat = root/'heartbeat'
        beat.touch()
        (root/mission_stop.CAP).write_text('80')
        server.bind(str(root/'telemetry'))
        server.listen(1)
        server.settimeout(.1)
        board = hallway.Board('bench',target,270,root)
        board.worker = 'Synthetic observations'
        board.controls = root
        board.stop_enabled = True
        http.board = board
        hallway.thread(http.serve_forever)
        print(f'Isolated simulation dashboard http://127.0.0.1:{args.port}/',flush=True)
        requested = threading.Event()
        for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
            signal.signal(sig,lambda *_:requested.set())
        child = subprocess.Popen(['bash',str(hallway.HERE/'navigation_test.sh'),target,args.layout],
                                 env=dict(os.environ,LIMO_BENCH=name),start_new_session=True)
        connection = None
        stopped = None
        try:
            while child.poll() is None:
                if requested.is_set() or time.monotonic()>board.until or board.errors:
                    (root/mission_stop.STOP).touch()
                if (root/mission_stop.STOP).exists():
                    stopped = stopped or time.monotonic()
                    if time.monotonic()-stopped>16:
                        raise TimeoutError('Simulation failed to close')
                os.utime(beat,None)
                if connection is None:
                    try:
                        connection,_ = server.accept()
                    except socket.timeout:
                        continue
                    hallway.thread(hallway.guarded,board,'Telemetry',hallway.relay,connection)
                time.sleep(.08)
            return child.returncode
        finally:
            board.closed.set()
            beat.unlink(missing_ok=True)
            if child.poll() is None:
                child.terminate()
            if connection:
                connection.close()
            http.shutdown()


if __name__ == '__main__':
    raise SystemExit(main())
