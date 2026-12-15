"""One-way sensor feed into the network-disabled navigation container."""
import json
import multiprocessing
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import threading

import chassis_feedback
import course_export


def listen(unit,folder,seconds,uart,done):
    # Serial reception must never wait for the RGB-D socket or OpenCV work.
    uart.settimeout(.2)
    def forward(key,body):
        if key == 0x211 and (body[6] or any(body[4:6])):
            raise RuntimeError('Chassis changed mode or reported an error')
        if key == 0x221 and any(body[:6]):
            raise RuntimeError('Unexpected wheel motion')
        if key in (0x211,0x221,0x321,0x322,0x323):
            data = struct.pack('>HH8sBB',0x550e,key,body,0,sum(body)%256)
            uart.sendall(data)

    with (folder/'feedback.jsonl').open('x') as out:
        summary = chassis_feedback.capture(Path(unit['base']),seconds,out,forward,done)
    print(json.dumps(dict(event='passive_uart',**summary)),flush=True)
    if (not summary['feedback_complete'] or not summary['stationary_velocity']
            or not summary['wheel_counters_constant'] or summary['counts'].get('invalid')
            or summary['max_motion_gap_s']>.25):
        raise ValueError('Invalid stationary feedback')


def attach(board, stack):
    from hallway import HERE, guarded, relay, thread, clock
    unit = chassis_feedback.preflight()
    directory = stack.enter_context(tempfile.TemporaryDirectory(prefix='limo-passive-'))
    from sensor_tf import checked_unit
    (Path(directory)/'sensor_unit').write_text(checked_unit(unit['label']))
    server = stack.enter_context(socket.socket(socket.AF_UNIX))
    server.bind(directory+'/telemetry')
    server.listen(1)
    server.settimeout(15)
    serial = stack.enter_context(socket.socket(socket.AF_UNIX))
    serial.bind(directory+'/feedback')
    serial.listen(1)
    serial.settimeout(8)
    proc = subprocess.Popen(['bash',str(HERE/'navigation_test.sh'),board.target,'passive'],
                            start_new_session=True, env=dict(os.environ,LIMO_BENCH=directory))
    def cleanup():
        if proc.poll() is None:
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=6)
        if proc.returncode:
            raise RuntimeError(f'Passive mapping exited {proc.returncode}')
    stack.callback(cleanup)
    sock, _ = server.accept()
    stack.enter_context(sock)
    sock.settimeout(3)
    lock = threading.Lock()
    uart, _ = serial.accept()
    stack.enter_context(uart)
    context = multiprocessing.get_context('spawn')
    done = context.Event()

    def send(data):
        with lock:
            if not done.is_set():
                sock.sendall(data)

    def scan(msg):
        header, body = course_export.packet('/scan',msg)
        send(header+bytes(body))

    def depth(image,info):
        for topic,msg in (('/camera/color/camera_info',info),('/camera/depth/image_raw',image)):
            header,body = course_export.packet(topic,msg)
            send(header+bytes(body))

    def observation(obs):
        data = json.dumps(obs,allow_nan=False).encode()
        send(struct.pack('!II',len(data),0)+data)

    board.depth_sink = depth
    board.scan_sink = scan
    board.observation_sink = observation
    thread(guarded,board,'Mapping',relay,sock)
    worker = context.Process(target=listen,args=(unit,board.folder,
                             max(1,board.until-clock()+3),uart,done))
    worker.start()
    def supervise():
        worker.join()
        if not done.is_set() or worker.exitcode:
            board.error('Wheel feedback','Passive serial process failed')
            board.closed.set()
    watch = thread(supervise)

    def finish():
        board.closed.set()
        board.depth_sink = None
        board.scan_sink = None
        board.observation_sink = None
        done.set()
        with lock:
            sock.shutdown(socket.SHUT_WR)
        watch.join(timeout=4)
        if watch.is_alive() or worker.exitcode:
            raise RuntimeError('Passive serial acquisition failed')
    stack.callback(finish)
    return proc
