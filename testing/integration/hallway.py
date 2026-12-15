"""Loopback-only perception dashboard. Read-only telemetry, no navigation client."""
import argparse
from collections import Counter
import mission_stop
import robot_profile
import base64
from contextlib import ExitStack
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import runpy
import select
import signal
import socket
import struct
import subprocess
import tempfile
import threading
import time

import cv2
import numpy as np

from course_clearance import LIMITS, ScanClearance
from course_sensors import sensor_lease, stop
from final_vision import RGB, DEPTH, INFO, pixels, stamp
from inspect_scene import check, EXP
from nearest_box import rank
from scene_probe import prompts
from view_grid import GridPlan
from search_course import MIN_SCORE, STATIONARY_SECONDS, target_from_instruction

HERE = Path(__file__).resolve().parent
DEFAULT = 'black box'
clock = time.monotonic
MONITOR_SECONDS = 180
STARTUP_LIMIT = 120


def queries(text):
    if not isinstance(text, str) or not text.isascii() or not text.isprintable():
        raise ValueError('Enter an English object description')
    target = prompts([text])[0]
    if len(target) > 48 or not any(c.isalpha() for c in target):
        raise ValueError('Use a short object description')
    if target.lower() in ('black box', 'a black box'):
        return ['a black box', 'a black rectangular carrying case', 'a chair', 'a computer monitor']
    return [target]


def iou(a, b):
    x, y, u, v = a
    l, t, r, d = b
    inside = max(0, min(u, r)-max(x, l))*max(0, min(v, d)-max(y, t))
    return inside / ((u-x)*(v-y)+(r-l)*(d-t)-inside)


def candidates(rows, labels, depth, camera):
    kept = []
    for row in sorted(rows, key=lambda x: -x['score']):
        if row['query'] not in labels[:2]:
            continue
        box = row['xyxy']
        if any(iou(box, r['box']) > .45 for r in kept):
            continue
        clash = any(r['query'] in labels[2:] and r['score'] >= row['score']
                    and iou(box, r['xyxy']) > .45 for r in rows)
        kept.append(dict(box=box, label=row['query'], score=round(row['score'], 4), conflict=clash))
        if len(kept) == 8:
            break
    if depth is not None:
        estimates, _ = rank(kept, depth, camera)
        fx, _, cx, _ = camera
        for row, e in zip(kept, estimates):
            u = (row['box'][0]+row['box'][2])/2
            row['bearing'] = round(math.degrees(math.atan2(u-cx, fx)), 1)
            if e and e[2]-e[0] <= .20:
                row['range'] = round(e[1], 2)
    return kept


def picture(image, fmt='.jpg'):
    ok, raw = cv2.imencode(fmt, image, [cv2.IMWRITE_JPEG_QUALITY, 83] if fmt == '.jpg' else [])
    if not ok:
        raise ValueError('image encoding failed')
    return base64.b64encode(raw).decode('ascii')


def rgbd(color, depth, info):
    if any((m.width, m.height) != (640, 480) for m in (color, depth, info)):
        raise ValueError('Expected 640 × 480 registered camera streams')
    if not color.header.frame_id or any(m.header.frame_id != color.header.frame_id or
            abs(stamp(m)-stamp(color)) > 50000000 for m in (depth, info)):
        raise ValueError('Camera streams differ in frame or time')
    if color.encoding not in ('rgb8', 'bgr8') or depth.encoding not in ('16UC1', '32FC1'):
        raise ValueError('Unsupported RGB-D encoding')
    rgb = pixels(color, np.uint8, 3)
    if color.encoding == 'bgr8':
        rgb = cv2.cvtColor(rgb, cv2.COLOR_BGR2RGB)
    kind = ('>' if depth.is_bigendian else '<') + ('u2' if depth.encoding == '16UC1' else 'f4')
    z = pixels(depth, kind, 1).astype(np.float32)
    if depth.encoding == '16UC1':
        z *= .001
    intrinsics = (info.k[0], info.k[4], info.k[2], info.k[5])
    if not np.isfinite(intrinsics).all() or min(intrinsics[:2]) <= 0:
        raise ValueError('Missing camera calibration')
    return rgb, z, intrinsics


def lidar(msg):
    if msg.header.frame_id != 'laser_link' or len(msg.ranges) > 16384:
        raise ValueError('Unexpected scanner frame or size')
    points, forward = [], []
    for i, d in enumerate(msg.ranges):
        if math.isfinite(d) and msg.range_min <= d <= msg.range_max and d > 0:
            a = msg.angle_min + i*msg.angle_increment
            points.append([round(-d*math.sin(a), 3), round(d*math.cos(a), 3)])
            if abs(a) <= math.pi/6:
                forward.append(d)
    return dict(points=points, front=round(min(forward), 2) if forward else None)


class Board:
    def __init__(self, mode, target, seconds, folder):
        self.lock = threading.RLock()
        self.depth_sink = None
        self.map_requested = False
        self.live = None
        self.scan_sink = None
        self.observation_sink = None
        self.stop_enabled = False
        self.controls = None
        self.quick = mode == 'hallway' and seconds == STATIONARY_SECONDS
        self.ready_at = None
        self.check_at = None
        self.readiness = None
        self.until = clock() + (STARTUP_LIMIT if self.quick else seconds)
        self.mode, self.folder = mode, folder
        self.channels = {}
        self.grid = GridPlan()
        self.frame = None
        self.last_preview = 0
        self.generation = 0
        self.errors = {}
        self.turn_checks = Counter()
        self.forward_checks = Counter()
        self.direction_counts = Counter()
        self.direction = None
        self.search_frames = Counter()
        self.clearance = ScanClearance()
        self.worker = 'Loading model'
        self.set_target(target)
        self.closed = threading.Event()

    def model_ready(self):
        with self.lock:
            now = clock()
            if self.closed.is_set() or now >= self.until:
                raise TimeoutError('Model ready after session deadline')
            if self.ready_at is not None:
                return
            self.ready_at = now
            self.worker = 'Ready'
            if self.quick:
                self.check_at = now + STATIONARY_SECONDS
                self.until = self.check_at + MONITOR_SECONDS
                print(f'Model ready. Starting {STATIONARY_SECONDS}-second stationary test.', flush=True)

    def check_if_due(self):
        with self.lock:
            if (self.check_at is None or clock() < self.check_at or self.closed.is_set()
                    or self.readiness is not None):
                return
            target = self.target
            self.readiness = dict(status='checking', target=target, issues=[])
        print('Stationary phase complete. Checking the separate navigation graph.', flush=True)
        thread(guarded, self, 'Readiness', navigation_status, target)

    def set_target(self, text):
        if self.mode == 'search_demo':
            from search_demo import request
            from search_world import LAYOUTS, PLACEMENTS
            layout, placement = 'corner', 'hidden'
            if isinstance(text, dict):
                layout, placement, text = text.get('layout'), text.get('placement'), text.get('instruction')
                if layout not in LAYOUTS or placement not in PLACEMENTS:
                    raise ValueError('Choose a room and a placement')
            if not isinstance(text, str) or len(text) > 64:
                raise ValueError('Use a shorter instruction')
            request(text)
        labels = queries(text) if self.mode != 'search_demo' else []
        with self.lock:
            if self.mode == 'search_demo':
                self.layout, self.placement = layout, placement
                self.channels.clear()
            self.target, self.labels = ' '.join(text.split()), labels
            self.generation += 1
            self.channels.pop('vision', None)

    def push(self, key, value, age=0):
        with self.lock:
            self.channels[key] = (clock()-age, value)
            if key == 'vision' and 'search' in value:
                status = value['search']
                self.search_frames['evaluated'] += 1
                self.search_frames['met_score'] += int(status['score_met'])
                self.search_frames['with_depth_points'] += int(status['points'] > 0)
                self.search_frames['errors'] += int(bool(status['error']))
                self.search_frames['over_age_at_publish'] += int(age > LIMITS.max_age_s)

    def report(self):
        with self.lock:
            now = clock()
            countdown = self.quick and self.readiness is None
            deadline = self.check_at if countdown else self.until
            return dict(mapping=self.map_requested,live=self.live,stop=mission_stop.status(self.controls) if self.stop_enabled else None,
                        limit=mission_stop.limit_status(self.controls) if self.stop_enabled else None,
                        mode=self.mode, host=os.uname().nodename, worker=self.worker,
                        target=self.target, generation=self.generation, errors=dict(self.errors),
                        seconds=None if deadline is None else max(0, math.ceil(deadline-now)),
                        stationary_check=countdown, readiness=self.readiness,
                        channels={
                            k: dict(v, age=round(now-t, 3)) for k, (t, v) in self.channels.items()})

    def navigation(self, topic, msg):
        key = topic.split('/')[-1]
        if msg is None:
            with self.lock:
                self.channels.pop(key, None)
            if key == 'map':
                self.grid.base = None
            if key == 'plan':
                self.grid.path = None
        elif key == 'odom':
            pos, q = msg.pose.pose.position, msg.pose.pose.orientation
            vel = msg.twist.twist
            yaw = math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))
            if not all(map(math.isfinite, (pos.x, pos.y, yaw, vel.linear.x, vel.angular.z))):
                raise ValueError('Invalid odometry')
            self.push(key, dict(x=pos.x, y=pos.y, yaw=yaw, frame=msg.header.frame_id,
                                v=vel.linear.x, w=vel.angular.z), source_age(msg))
        elif key == 'state':
            self.push(key, dict(name=msg.data[:90]))
        elif key == 'map':
            self.grid.set_grid(msg)
            self.map_time = clock()-source_age(msg)
        elif key == 'plan':
            self.grid.path = msg
            self.push(key, dict(count=len(msg.poses)), source_age(msg))
        if key in ('map', 'plan') and self.grid.base is not None:
            image, note = self.grid.render()
            self.push('map', dict(png=picture(image, '.png'), plan=note,
                                  resolution=self.grid.info.resolution), clock()-self.map_time)

    def error(self, source, value):
        with self.lock:
            if value:
                if self.errors.get(source) == str(value)[:180]:
                    return
                self.errors[source] = str(value)[:180]
                print(source, value, flush=True)
            else:
                self.errors.pop(source, None)


def navigation_status(board, target):
    """One read-only snapshot on the course domain. No mission or motor startup."""
    try:
        text = 'find ' + target
        target_from_instruction(text)
        result = subprocess.run(['bash', str(HERE/'final_test.sh'), 'check', '--instruction', text],
                                env=dict(os.environ, LIMO_COURSE_DOMAIN='93'), timeout=20,
                                capture_output=True, text=True)
        record = json.loads(result.stdout.strip().splitlines()[-1])
        issues = record['issues']
        if (record.get('event') != 'readiness' or not isinstance(issues, list)
                or record.get('graph_ready') is not (not issues)
                or result.returncode != (2 if issues else 0)):
            raise ValueError('inconsistent readiness response')
        status = 'blocked' if issues else 'unarmed'
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.TimeoutExpired) as exc:
        status, issues = 'unavailable', ['Readiness check failed. ' + str(exc)[:120]]
    report = dict(status=status, issues=issues, target=target, checked_at=time.time())
    with board.lock:
        board.readiness = report
    print(json.dumps(report), flush=True)
    (board.folder/'readiness.json').write_text(json.dumps(report))


def source_age(msg):
    age = (time.time_ns()-stamp(msg))/1e9
    if age < -.05:
        raise ValueError('Source timestamp is in the future')
    return max(0, age)


def relay(board, sock):
    import course_bridge_host as bridge
    import course_telemetry as telemetry
    recent = {}
    # Drain in-flight packets while the drivers stop, until the exporter closes.
    while True:
        size, count = bridge.PREFIX.unpack(bridge.receive(sock, 8))
        if not 0 < size <= bridge.MAX_HEADER or count > bridge.MAX_BODY:
            raise ValueError('Oversized sensor packet')
        meta = json.loads(bridge.receive(sock, size))
        data = bridge.receive(sock, count)
        if board.closed.is_set():
            continue
        topic = meta['topic']
        try:
            if board.live is not None and topic=='live_status' and not count:
                board.push('safety',meta)
                continue
            if topic in telemetry.TOPICS:
                board.navigation(topic, None if meta.get('withdrawn') else telemetry.decode(meta, data))
            else:
                _, msg = bridge.decode(meta, data)
                if board.direction is not None:
                    if topic == DEPTH:
                        board.direction.depth(msg)
                    elif topic == INFO:
                        board.direction.info(msg)
                    elif topic == '/scan':
                        report = board.direction.scan(msg)
                        # The browser cannot represent nanosecond epoch integers.
                        # Report age from the oldest source and keep command
                        # enforcement separate on the robot.
                        end = report.pop('valid_until_ns')
                        age = LIMITS.max_age_s+(time.time_ns()-end)/1e9 if end else LIMITS.max_age_s
                        with board.lock:
                            board.forward_checks[report['forward_issue'] or 'clear'] += 1
                            board.direction_counts.update({key:report[key] for key in
                                ('front_gaps','covered_gaps','side_gaps','far_supported')})
                            if report['side_gaps']:
                                board.direction_counts['scans_with_side_gaps'] += 1
                            board.push('direction',report,age)
                if topic == '/scan':
                    scan = lidar(msg)
                    sink = board.scan_sink
                    if sink is not None:
                        sink(msg)
                    age = source_age(msg)
                    if board.mode == 'hallway':
                        fields = {k:getattr(msg,k) for k in ('angle_min','angle_max','angle_increment','range_min','range_max')}
                        board.clearance.observe(dict(fields,frame_id=msg.header.frame_id,
                                                     ranges_m=list(msg.ranges)),stamp(msg))
                        issue = board.clearance.last_veto
                        nearest = min((d for d in msg.ranges if msg.range_min<=d<=msg.range_max),
                                      default=None)
                        if age > LIMITS.max_age_s:
                            issue = 'stale_scan'
                        scan.update(turn_issue=issue,nearest=nearest,stop_range=LIMITS.stop_range_m,
                                    forward_gap=board.clearance.forward_gap,
                                    rear_arc=board.clearance.rear_arc,
                                    gap_limit=LIMITS.max_unobserved_gap_deg,
                                    nearest_sector=board.clearance.nearest_sector)
                        board.turn_checks[issue or 'clear'] += 1
                        if sum(board.turn_checks.values()) % 50 == 1:
                            print(json.dumps(dict(event='turn_clearance',counts=dict(board.turn_checks),
                                                  forward_gap_deg=scan['forward_gap'],
                                                  rear_arc_deg=scan['rear_arc'],
                                                  nearest_m=nearest,nearest_sector=scan['nearest_sector'])), flush=True)
                    board.push('scan', scan, age)
                elif topic == RGB:
                    rgb, depth, intrinsics = rgbd(msg, recent[DEPTH], recent[INFO])
                    if board.depth_sink is not None:
                        board.depth_sink(recent[DEPTH], recent[INFO])
                    age = source_age(msg)
                    if board.live is not None:
                        age = max(age, source_age(recent[DEPTH]))
                    board.frame = (clock()-age, stamp(msg), rgb, depth, intrinsics,
                                   msg.header.frame_id, stamp(recent[DEPTH]))
                    with board.lock:
                        if ('vision' not in board.channels or board.worker != 'Ready') and clock()-board.last_preview > .3:
                            board.last_preview = clock()
                            board.push('preview', dict(jpg=picture(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)),
                                                       rows=[], stamp=str(stamp(msg)), preview=True), age)
                else:
                    recent[topic] = msg
            board.error(topic, None)
        except (ValueError, KeyError) as error:
            board.error(topic, error)


def search_status(obs, rows, labels):
    """Report the actual passive search filters before ROS timing and pose checks."""
    met = any(row['query'] in labels[:2] and MIN_SCORE <= row['score'] <= 1 for row in rows)
    return dict(minimum=MIN_SCORE, score_met=met, points=len(obs['points']), error=obs.get('error'))


def detection_log(record, result, generation, labels, frame_age_ms):
    # Keep the original raw rows contract for 032 readers. The UI rows carry depth.
    saved = dict(stamp=record['stamp'], generation=generation, prompts=labels,
                 ms=record['ms'], frame_age_at_result_ms=frame_age_ms,
                 rows=result['rows'], digest=result['digest'], candidates=record['rows'])
    if 'search' in record:
        saved['search'] = record['search']
    return saved


def detect(board, process, slot=None):
    def receive(timeout):
        if not select.select([process.stdout], [], [], timeout)[0]:
            raise TimeoutError('No response from NanoOWL')
        line = process.stdout.readline()
        if not line:
            raise RuntimeError('NanoOWL exited. See terminal log')
        return json.loads(line)
    identity = receive(85)
    if not identity.get('ready') or bool(identity.get('frame_slot')) != (slot is not None):
        raise ValueError('Model handshake failed')
    board.model_ready()
    last = None
    with (board.folder/'detections.jsonl').open('x') as out:
        print(json.dumps(identity), file=out, flush=True)
        poll = .001 if board.live is not None else .015
        while not board.closed.wait(poll) and clock() < board.until:
            current = board.frame
            if current is None or current[1] == last or clock()-current[0] > .5:
                continue
            warmup = board.live is not None and last is None
            start, last, rgb, depth, k, optical_frame, depth_stamp = current
            with board.lock:
                generation, labels, target = board.generation, board.labels, board.target
            raw = rgb.tobytes()
            begin = clock()
            if slot is None:
                process.stdin.write(json.dumps(labels).encode()+b'\n'+raw)
            else:
                # Only one request can be outstanding. Keep its RGB bytes
                # unchanged until the detector returns its stamp and hash.
                if len(raw)!=640*480*3 or os.pwrite(slot.fileno(),raw,0)!=len(raw):
                    raise OSError('Incomplete RGB frame transfer')
                process.stdin.write(json.dumps(dict(labels=labels,stamp_ns=last)).encode()+b'\n')
            process.stdin.flush()
            sent_at=clock()
            # Encode this same frame while the GPU is busy. Keep it private
            # until its digest and proposals have been checked.
            digest = hashlib.sha256(raw).hexdigest()
            jpg = picture(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
            result = receive(8)
            if board.closed.is_set() or clock() >= board.until:
                break
            ms = round(1000*(clock()-begin))
            if digest != result['digest'] or (slot is not None and result.get('stamp_ns')!=last):
                raise ValueError('Frame checksum mismatch')
            sink = board.observation_sink
            if sink is not None:
                from final_vision import optical_points
                from search_perception import regions
                obs = dict(frame=optical_frame, stamp_ns=min(last,depth_stamp), rgb_stamp_ns=last,
                           target=target, points=[], scores=[])
                try:
                    matches = regions(rgb,target,result['rows'])
                    obs.update(points=optical_points(rgb,depth,k,matches),scores=[m['score'] for m in matches])
                except ValueError as error:
                    obs['error'] = str(error)
                sink(obs)
            rows = candidates(result['rows'], labels, depth, k)
            record = dict(stamp=str(last), rows=rows, ms=ms)
            if sink is not None:
                record['search'] = search_status(obs, result['rows'], labels)
            logged = detection_log(record, result, generation, labels, round(1000*(clock()-start)))
            if board.live is not None:
                logged.update(input_age_ms=round(1000*(begin-start)),
                              transfer_ms=round(1000*(sent_at-begin),2),
                              prediction_ms=result.get('prediction_ms'),
                              rgb_depth_skew_ms=round((last-depth_stamp)/1e6,2))
            print(json.dumps(logged, allow_nan=False), file=out, flush=True)
            record['jpg'] = jpg
            with board.lock:
                if generation == board.generation:
                    board.channels.pop('preview', None)
                    board.push('vision', record, clock()-start)
            # The first prediction builds text embeddings. Skip the frame
            # queued during that one-time load before starting live checks.
            if warmup and board.frame is not None:
                last = board.frame[1]


def guarded(board, name, operation, *args):
    try:
        operation(board, *args)
    except Exception as error:
        if not board.closed.is_set():
            board.error(name, error)
            if name == 'Detector':
                with board.lock:
                    board.worker = 'Offline'
                    board.channels.pop('vision', None)
                    if board.quick:
                        board.closed.set()


def preflight(host):
    robot_profile.require("hallway")
    status = check(host)
    h = runpy.run_path(str(EXP/'EXP_SCAN_007/host_precheck.py'))
    scan = h['scanner_identity'](Path('/dev/ydlidar'))
    targets = [Path(scan[x]) for x in ('tty', 'usb_node')]
    for port, pid in [('1-3.2', '0557'), ('1-3.4', '0657')]:
        p = Path('/sys/bus/usb/devices')/port
        if [(p/f).read_text().strip() for f in ('idVendor', 'idProduct')] != ['2bc5', pid]:
            raise RuntimeError('Unexpected camera identity')
        targets.append(Path('/dev/bus/usb/%03d/%03d' % (int((p/'busnum').read_text()), int((p/'devnum').read_text()))))
    owners = h['command']('fuser', *map(str, targets), expected=(0, 1))
    if (not status['passed'] or
            [scan[k] for k in ('usb_port', 'driver', 'usb_vid', 'usb_pid')] != ['1-2.4', 'cp210x', '10c4', 'ea60']
            or owners.returncode != 1 or owners.stdout.strip() or owners.stderr.strip()
            or h['conflicting_containers'](targets)):
        raise RuntimeError('Device identity, ownership or controller check failed: '+str(status))
    return status


def thread(fn, *args):
    t = threading.Thread(target=fn, args=args, daemon=True)
    t.start()
    return t


def driver(stack, script, *args):
    proc = subprocess.Popen(['bash', str(HERE/script), *args], start_new_session=True)
    stack.callback(stop, proc, signal.SIGTERM)
    return proc


def open_sensors(board, stack):
    """Reserve and start the real sensor relay separately from inference."""
    if board.mode == 'hallway':
        stack.enter_context(sensor_lease())
        def verify(stage):
            if stage == 'release':
                deadline = clock()+5
                while clock()<deadline and not all(Path('/sys/class/video4linux/video'+str(n)).exists()
                                                    for n in (0,1)):
                    time.sleep(.1)
            status = preflight(os.uname().nodename)
            (board.folder/(stage+'.json')).write_text(json.dumps(status))
        verify('before')
        stack.callback(verify, 'release')
    private = stack.enter_context(tempfile.TemporaryDirectory())
    server = stack.enter_context(socket.socket(socket.AF_UNIX))
    server.bind(private+'/sensors.sock')
    server.listen(1)
    server.settimeout(20)
    processes = {'Telemetry': driver(stack, 'course_export.sh', private, board.mode)}
    sock, _ = server.accept()
    stack.enter_context(sock)
    # Stop the writer before closing its socket. The earlier callback also covers failed accept.
    stack.callback(stop, processes['Telemetry'], signal.SIGTERM)
    if struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1] != os.getuid():
        raise ValueError('Unexpected peer')
    if board.mode == 'hallway':
        sock.settimeout(15)
        header = b'{"topic":"idle"}'
        from course_bridge_host import receive
        if receive(sock, 8+len(header)) != struct.pack('!II', len(header), 0)+header:
            raise RuntimeError('No idle domain confirmation')
        sock.settimeout(None)
        if board.live is not None:
            def forward(obs):
                if os.environ.get('LIMO_LIVE_OBSERVATIONS')!='enabled' or not board.live.get('active'):
                    return
                header=b'{"topic":"/mission/search_observations"}'
                body=json.dumps(obs,allow_nan=False).encode()
                if not 0 < len(body) <= 65536:
                    raise ValueError('Invalid real camera observation size')
                sock.sendall(struct.pack('!II',len(header),len(body))+header+body)
            board.observation_sink = forward
        processes['RGB-D'] = driver(stack, 'course_camera.sh', 'hallway')
        processes['LiDAR'] = driver(stack, 'course_scan.sh', 'hallway')
    return processes, sock


def setup(board, stack):
    processes, sock = open_sensors(board, stack)
    thread(guarded, board, 'Telemetry', relay, sock)
    env=os.environ.copy()
    env.pop('LIMO_FRAME_SLOT',None)
    slot=None
    if board.live is not None and env.get('LIMO_PROJECT'):
        slot=stack.enter_context(tempfile.NamedTemporaryFile(dir='/dev/shm',prefix='limo-rgb-'))
        slot.truncate(640*480*3)
        env['LIMO_FRAME_SLOT']=slot.name
    gpu = subprocess.Popen(['bash', str(HERE/'box_gpu.sh'), '--watch'], stdin=subprocess.PIPE,env=env,
                           stdout=subprocess.PIPE, start_new_session=True)
    def finish():
        board.closed.set()
        try:
            gpu.stdin.close()
        except BrokenPipeError:
            pass
        try:
            gpu.wait(timeout=6)
        except subprocess.TimeoutExpired:
            stop(gpu, signal.SIGTERM)
    stack.callback(finish)
    thread(guarded, board, 'Detector', detect, gpu, slot)
    return processes


def demo(board):
    """Fixed synthetic display fixture, no Docker, devices or ROS."""
    board.worker = 'Synthetic'
    image = np.full((480, 640, 3), (232, 235, 239), np.uint8)
    for x in (0, 640):
        for y in (0, 480):
            cv2.line(image, (320, 176), (x, y), (185, 184, 181), 2)
    cv2.rectangle(image, (187, 102), (443, 244), (208, 211, 216), -1)
    cv2.rectangle(image, (270, 202), (377, 292), (43, 45, 50), -1)
    cv2.putText(image, 'SYNTHETIC SCENE', (16, 460), cv2.FONT_HERSHEY_SIMPLEX, .65, (80, 68, 61), 2)
    jpg = picture(image)
    points = [[s*1.65, i*.05] for s in (-1, 1) for i in range(-65, 98)]
    points += [[i*.03, 2.2] for i in range(-7, 8)]
    while not board.closed.wait(.18):
        with board.lock:
            rows = []
            if board.labels == queries(DEFAULT):
                rows.append(dict(box=[270, 202, 377, 292], score=.62, range=2.21,
                                 bearing=1, label='a black box', conflict=False))
            board.push('vision', dict(jpg=jpg, rows=rows, ms=73, stamp=str(time.time_ns())))
            board.push('scan', dict(points=points, front=2.2))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, body, mime='application/json', status=200):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def allowed(self):
        return self.headers.get('Host', '').split(':')[0].lower() in ('localhost', '127.0.0.1')

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path == '/':
            page = 'search_demo.html' if self.server.board.mode == 'search_demo' else 'hallway.html'
            self.send((HERE/page).read_bytes(), 'text/html; charset=utf-8')
        elif self.path == '/state':
            self.send(json.dumps(self.server.board.report(), allow_nan=False).encode())
        else:
            self.send_error(404)

    def do_POST(self):
        if not self.allowed() or self.headers.get('X-Limo') != 'viewer':
            return self.send_error(403)
        if self.path == '/stop' and self.server.board.stop_enabled:
            try:
                mission_stop.request(self.server.board.controls)
                return self.send(b'{"requested":true}')
            except (OSError, RuntimeError):
                return self.send(b'{"requested":false}', status=503)
        if self.path == '/speed' and self.server.board.stop_enabled:
            try:
                n = int(self.headers.get('Content-Length', 0))
                if not 0 < n <= 8:
                    raise ValueError('Invalid request length')
                value = json.loads(self.rfile.read(n))
                mission_stop.set_limit(value, self.server.board.controls)
                print(json.dumps(dict(event='requested_limit',mm_s=value)), flush=True)
                return self.send(json.dumps(dict(limit=value)).encode())
            except (OSError, RuntimeError, ValueError):
                return self.send(b'{"accepted":false}',status=409)
        if self.path != '/target' or self.server.board.stop_enabled or self.server.board.map_requested:
            return self.send_error(403)
        try:
            n = int(self.headers.get('Content-Length', 0))
            if not 0 < n <= 256:
                raise ValueError('Invalid request length')
            self.server.board.set_target(json.loads(self.rfile.read(n)))
            self.send(b'{}')
        except ValueError as exc:
            self.send(json.dumps(dict(error=str(exc))).encode(), status=400)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--search-demo', action='store_const', const='search_demo', dest='mode')
    mode.add_argument('--demo', action='store_const', const='demo', dest='mode')
    mode.add_argument('--hallway', action='store_const', const='hallway', dest='mode')
    mode.add_argument('--observe', action='store_const', const='observe', dest='mode')
    parser.add_argument('--seconds', type=int,
                        help='Hallway checks readiness after 10 seconds and monitors for 180 more. 60–600 counts from launch.')
    parser.add_argument('--target', default=DEFAULT)
    parser.add_argument('--port', type=int, default=8767)
    parser.add_argument('--mission-stop', action='store_true', help='Allow local supervised mission stop requests in observer mode')
    parser.add_argument('--passive-map',action='store_true')
    args = parser.parse_args()
    if args.passive_map:
        args.target = target_from_instruction('find '+args.target)
    if args.passive_map and (args.mode!='hallway' or not args.seconds or not 60<=args.seconds<=200):
        parser.error('Stationary mapping requires --hallway with 60 to 200 seconds')
    if args.mission_stop and args.mode != 'observe':
        parser.error('--mission-stop requires --observe')
    if args.seconds is None:
        args.seconds = STATIONARY_SECONDS if args.mode == 'hallway' else 300
    quick = args.mode == 'hallway' and args.seconds == STATIONARY_SECONDS
    if not quick and not 60 <= args.seconds <= 600:
        parser.error('Choose 60–600 seconds or use --hallway for the 10-second test')
    if not 1024 <= args.port <= 65535:
        parser.error('Choose a port from 1024 to 65535')
    # The sensor processes include startup time. The viewer closes them at the test deadline.
    os.environ['LIMO_SENSOR_SECONDS'] = str(STARTUP_LIMIT + STATIONARY_SECONDS + MONITOR_SECONDS + 5 if quick else args.seconds)
    if args.mode == 'search_demo' and args.target == DEFAULT:
        args.target = 'go to the black box'
    folder = Path(tempfile.mkdtemp(prefix='limo-hallway-', dir=Path.home()))
    board = Board(args.mode, args.target, args.seconds, folder)
    board.stop_enabled = args.mission_stop
    board.map_requested = args.passive_map
    cv2.setNumThreads(1)
    print('Local session:', folder, flush=True)
    (folder/'session.json').write_text(json.dumps(dict(vars(args), host=os.uname().nodename,
        monitor_seconds=MONITOR_SECONDS if quick else None, started=time.time(), timer_origin='model_ready' if quick else 'launch',
        command_publications=0, authorization='stop requests only' if args.mission_stop else 'stationary only',
        revision=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=HERE, text=True).strip())))
    def interrupt(*unused):
        raise KeyboardInterrupt
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, interrupt)
    try:
        with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as http, ExitStack() as stack:
            http.board = board
            thread(http.serve_forever)
            stack.callback(http.shutdown)
            print('Open http://127.0.0.1:%d/ through SSH port forwarding' % args.port, flush=True)
            processes = {}
            if args.mode == 'search_demo':
                from search_demo import playback
                thread(guarded, board, 'Simulation', playback)
            elif args.mode == 'demo':
                thread(demo, board)
            else:
                processes = setup(board, stack)
            while not board.closed.is_set() and clock() < board.until:
                if args.passive_map and 'Mapping' not in processes:
                    # Avoid competing GPU and ROS initialization loads during reception.
                    if board.ready_at is not None and clock()-board.ready_at>=2:
                        if board.until-clock()<25:
                            raise TimeoutError('Insufficient mapping time after model startup')
                        from passive_mapping import attach
                        processes['Mapping'] = attach(board,stack)
                    elif board.worker=='Offline' or board.until-clock()<25:
                        raise TimeoutError('Camera worker unavailable for mapping')
                for name, proc in list(processes.items()):
                    if proc.poll() is not None:
                        board.error(name, 'Process ended. Check the terminal')
                        del processes[name]
                        if quick or args.passive_map:
                            board.closed.set()
                board.check_if_due()
                board.closed.wait(max(0., min(.25, board.until-clock())))
            if quick and not board.closed.is_set():
                if board.ready_at is None:
                    board.error('Detector', 'Startup deadline exceeded')
                else:
                    print('Monitoring window complete. Releasing sensors.', flush=True)
                board.closed.set()
    except KeyboardInterrupt:
        print('Viewer stopped')
    finally:
        board.closed.set()
        if board.clearance.count:
            print(json.dumps(board.clearance.report(time.time_ns())),flush=True)
        if board.search_frames:
            print(json.dumps(dict(event='camera_filter_frames', minimum=MIN_SCORE,
                                  max_age_s=LIMITS.max_age_s, **board.search_frames)), flush=True)
        (folder/'end.json').write_text(json.dumps(dict(ended=time.time(), errors=board.errors, turn_checks=dict(board.turn_checks))))


if __name__ == '__main__':
    main()
