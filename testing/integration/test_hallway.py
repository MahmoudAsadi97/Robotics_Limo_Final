"""Synthetic ROS messages, in-memory sockets, no DDS or drivers."""
import json
import math
import socket
import struct
import unittest
from types import SimpleNamespace
import numpy as np
import hallway as h


class Display(unittest.TestCase):
    def setUp(self):
        self.board = h.Board('demo', 'black box', 300, None)

    def test_change_clears_old_detection(self):
        self.board.push('vision', dict(stamp=1), age=2)
        self.assertGreaterEqual(self.board.report()['channels']['vision']['age'], 2)
        self.board.set_target('blue bottle')
        self.assertNotIn('vision', self.board.report()['channels'])
        self.assertEqual(self.board.labels, ['blue bottle'])
        for bad in ['', 'x'*49, 'box\nchair', 34]:
            with self.assertRaises(ValueError):
                self.board.set_target(bad)

    def test_overlap_conflict_and_range(self):
        labels = h.queries('black box')
        rows = [dict(xyxy=[280, 100, 360, 220], query=q, score=s)
                for q, s in zip(labels, [.12, .09, .18, .07])]
        depth = np.full((480, 640), 2.)
        found, = h.candidates(rows, labels, depth, (520, 520, 320, 240))
        self.assertTrue(found['conflict'])
        self.assertAlmostEqual(found['range'], 2., delta=.08)
        self.assertEqual(found['bearing'], 0)
        depth[:] = 0
        self.assertNotIn('range', h.candidates(rows, labels, depth, (520, 520, 320, 240))[0])

    def test_log_preserves_raw_rows_and_measured_candidates(self):
        raw = dict(rows=[dict(query='box', score=.31, xyxy=[10, 4, 90, 51])], digest='abc')
        record = dict(stamp='123', ms=79, rows=[dict(range=3.83, bearing=-3.)], jpg='private')
        saved = json.loads(json.dumps(h.detection_log(record, raw, 1, ['box'], 140)))
        self.assertEqual(saved['rows'], raw['rows'])
        self.assertEqual(saved['candidates'], record['rows'])
        self.assertEqual(saved['frame_age_at_result_ms'], 140)
        self.assertNotIn('jpg', saved)

    def test_mapping_filter_is_independent_of_display_rounding(self):
        labels = h.queries('black box')
        obs = dict(points=[])
        rows = [dict(query=labels[1], score=.240), dict(query=labels[2], score=.81)]
        for score in (.240, .29999):
            rows[0]['score'] = score
            result = h.search_status(obs, rows, labels)
            self.assertEqual(result['minimum'], .30)
            self.assertFalse(result['score_met'])
            self.assertEqual(result['points'], 0)
        rows[0]['score'] = .30
        result = h.search_status(obs, rows, labels)
        self.assertTrue(result['score_met'])
        self.assertEqual(result['points'], 0)
        obs.update(error='candidate has unresolved surface depth')
        self.assertEqual(h.search_status(obs, rows, labels)['error'], obs['error'])
        status = h.search_status(dict(points=[[0,0,2.15]]), rows, labels)
        self.assertEqual(status['points'], 1)
        record = dict(stamp='123', ms=79, rows=[], search=status)
        saved = h.detection_log(record, dict(rows=rows, digest='abc'), 1, labels, 193)
        self.assertEqual(saved['search'], status)
        self.board.push('vision', record, .193)
        self.board.push('vision', dict(search=h.search_status(obs, rows, labels)), .251)
        self.assertEqual(self.board.search_frames, dict(evaluated=2, met_score=2, with_depth_points=1,
                                                       errors=1, over_age_at_publish=1))

    def test_scanner_coordinates(self):
        scan = SimpleNamespace(header=SimpleNamespace(frame_id='laser_link'),
                               ranges=[1., 2., math.nan, math.inf, 0.], range_min=.05,
                               range_max=12., angle_min=-math.pi/2, angle_increment=math.pi/2)
        self.assertEqual(h.lidar(scan), dict(points=[[1., 0.], [0., 2.]], front=2.))
        scan.ranges = [math.nan]
        self.assertIsNone(h.lidar(scan)['front'])

    def test_frame_pairing(self):
        def sample(t):
            return SimpleNamespace(width=640, height=480, header=SimpleNamespace(
                frame_id='optical', stamp=SimpleNamespace(sec=1, nanosec=t)))
        info, depth, color = sample(0), sample(0), sample(0)
        info.k = [500, 0, 320, 0, 500, 240, 0, 0, 1]
        color.encoding, color.step, color.data = 'rgb8', 1920, bytes(640*480*3)
        depth.encoding, depth.step, depth.data = '16UC1', 1280, b'\xe8\x03'*(640*480)
        depth.is_bigendian = 0
        self.assertAlmostEqual(h.rgbd(color, depth, info)[1][5, 5], 1)
        info.header.stamp.nanosec = 51000000
        with self.assertRaises(ValueError):
            h.rgbd(color, depth, info)

    def test_sensor_socket(self):
        try:
            from sensor_msgs.msg import CameraInfo, Image, LaserScan
            from nav_msgs.msg import OccupancyGrid, Odometry, Path
            from geometry_msgs.msg import PoseStamped
            import course_telemetry
            from course_export import packet
        except ModuleNotFoundError as e:
            self.skipTest(str(e))
        a, b = socket.socketpair()
        with a, b:
            def read():
                try:
                    h.relay(self.board, a)
                except EOFError:
                    pass
            worker = h.thread(read)
            b.settimeout(5)
            info = CameraInfo()
            info.k = [500., 0., 320., 0., 500., 240., 0., 0., 1.]
            depth, color = Image(), Image()
            depth.encoding, depth.step = '16UC1', 1280
            color.encoding, color.step = 'rgb8', 1920
            for topic, msg in [(h.INFO, info), (h.DEPTH, depth), (h.RGB, color)]:
                msg.header.frame_id = 'optical'
                msg.header.stamp.sec = int(h.time.time())
                msg.width, msg.height = 640, 480
                if isinstance(msg, Image):
                    msg.data.frombytes(bytes(msg.step*480))
                header, data = packet(topic, msg)
                b.sendall(header)
                b.sendall(data)
            grid, plan, odom = OccupancyGrid(), Path(), Odometry()
            grid.info.width = grid.info.height = 10
            grid.info.resolution = .1
            grid.info.origin.orientation.w = 1.
            grid.data.frombytes(bytes(100))
            grid.header.frame_id = plan.header.frame_id = 'map'
            plan.poses.append(PoseStamped())
            odom.header.frame_id = 'odom'
            for topic, msg in [('/map',grid), ('/plan',plan), ('/odom',odom)]:
                meta, data = course_telemetry.encode(topic, msg)
                raw = json.dumps(meta).encode()
                b.sendall(struct.pack('!II',len(raw),len(data))+raw)
                b.sendall(data)
            b.shutdown(socket.SHUT_WR)
            worker.join(2)
            result = self.board.report()
            self.assertFalse(result['errors'])
            self.assertTrue(result['channels']['preview']['jpg'])
            self.assertEqual(result['channels']['map']['plan'], 'blue line')
            self.assertEqual(result['channels']['odom']['frame'], 'odom')
            self.board.navigation('/plan', None)
            self.assertEqual(self.board.report()['channels']['map']['plan'], 'waiting for path')


class StationaryTimer(unittest.TestCase):
    def test_ten_seconds_from_ready(self):
        from unittest.mock import patch
        with patch.object(h, 'clock', return_value=0.) as clock:
            board = h.Board('hallway', 'black box', 10, None)
            clock.return_value = 32.
            self.assertIsNone(board.report()['seconds'])
            board.model_ready()
            self.assertEqual(board.check_at, 42.)
            self.assertEqual(board.until, 42. + h.MONITOR_SECONDS)
            self.assertEqual(board.report()['seconds'], 10)
            clock.return_value = 41.9
            board.set_target('cup')
            board.model_ready()
            self.assertEqual(board.report()['seconds'], 1)
            clock.return_value = 42.
            self.assertEqual(board.report()['seconds'], 0)
            with patch.object(h, 'thread') as launch:
                board.check_if_due()
                board.check_if_due()
                launch.assert_called_once_with(h.guarded, board, 'Readiness', h.navigation_status, 'cup')
            self.assertFalse(board.closed.is_set())
            self.assertEqual(board.report()['seconds'], h.MONITOR_SECONDS)
            self.assertEqual(board.report()['readiness']['status'], 'checking')

    def test_failed_or_late_model_does_not_restart_timer(self):
        from unittest.mock import patch
        with patch.object(h, 'clock', return_value=0.) as clock:
            board = h.Board('hallway', 'black box', 10, None)
            clock.return_value = h.STARTUP_LIMIT
            with self.assertRaises(TimeoutError):
                board.model_ready()
            self.assertIsNone(board.ready_at)
            h.guarded(board, 'Detector', lambda board: board.model_ready())
            self.assertTrue(board.closed.is_set())
            self.assertEqual(board.worker, 'Offline')

    def test_long_sessions_keep_launch_deadline(self):
        from unittest.mock import patch
        for mode in ('hallway', 'observe'):
            with patch.object(h, 'clock', return_value=0.) as clock:
                board = h.Board(mode, 'black box', 300, None)
                clock.return_value = 50.
                board.model_ready()
                self.assertEqual(board.report()['seconds'], 250)

    def test_graph_snapshot_never_launches_mission(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        for code, issues, status in [(2,['missing map'],'blocked'),(0,[],'unarmed'),(1,[],'unavailable')]:
            with TemporaryDirectory() as folder, patch.object(h.subprocess, 'run') as call:
                board = h.Board('hallway','black box',10,Path(folder))
                record = dict(event='readiness', issues=issues, graph_ready=not issues)
                call.return_value = SimpleNamespace(returncode=code, stdout=json.dumps(record))
                h.navigation_status(board, 'black box')
                self.assertEqual(board.report()['readiness']['status'], status)
                self.assertEqual(call.call_args.args[0][2:], ['check','--instruction','find black box'])
                self.assertEqual(call.call_count, 1)
                self.assertFalse(board.closed.is_set())

    def test_shutdown_drains_remaining_packets(self):
        try:
            import course_bridge_host as bridge
            import course_telemetry
        except ModuleNotFoundError as e:
            self.skipTest(str(e))
        board = h.Board('hallway','black box',10,None)
        board.closed.set()
        a, b = socket.socketpair()
        with a, b:
            b.settimeout(1)
            packet = bridge.PREFIX.pack(2, 1024)+b'{}'+bytes(1024)
            def drain():
                with self.assertRaises(EOFError):
                    h.relay(board, a)
            worker = h.thread(drain)
            b.sendall(packet*1024)
            b.shutdown(socket.SHUT_WR)
            worker.join(2)
            self.assertFalse(worker.is_alive())
            self.assertFalse(board.channels)


class SceneRequests(unittest.TestCase):
    def test_environment_is_simulation_only(self):
        scene = dict(instruction='find a cup',layout='junction',placement='hidden')
        board = h.Board('search_demo','find blue bottle',300,None)
        board.push('simulation', {'phase':'ready'})
        board.set_target(scene)
        self.assertEqual((board.target,board.layout,board.placement),('find a cup','junction','hidden'))
        self.assertNotIn('simulation', board.channels)
        with self.assertRaises(ValueError):
            board.set_target(dict(scene,layout='unknown'))
        with self.assertRaises(ValueError):
            h.Board('hallway','black box',10,None).set_target(scene)
