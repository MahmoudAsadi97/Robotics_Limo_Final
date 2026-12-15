"""Private PTY tests with no ROS or physical devices."""
import io
import os
from pathlib import Path
import select
import struct
import termios
import threading
import time
import unittest

import chassis_feedback as feedback


def packet(key, data=bytes(8)):
    return struct.pack('>HH8sBB',0x550e,key,data,0,sum(data)%256)


class ReceiverTests(unittest.TestCase):
    def test_fragment_and_recovery(self):
        bad = packet(0x211)[:-1]+b'\x01'
        buf = bytearray(b'noise'+bad+packet(0x221)[:3])
        self.assertEqual(list(feedback.frames(buf)),[(None,None)])
        buf.extend(packet(0x221)[3:])
        self.assertEqual(list(feedback.frames(buf)),[(0x221,bytes(8))])

    def exercise(self, data):
        master,slave = os.openpty()
        try:
            path = Path(os.ttyname(slave))
            original = termios.tcgetattr(slave)
            def inject():
                for _ in range(50):
                    if termios.tcgetattr(slave)[3]==0:
                        os.write(master,data)
                        break
                    time.sleep(.002)
            worker = threading.Thread(target=inject)
            worker.start()
            result = feedback.capture(path,.2,io.StringIO())
            worker.join()
            self.assertEqual(termios.tcgetattr(slave),original)
            self.assertFalse(select.select([master],[],[],.01)[0])
            return result
        finally:
            os.close(slave)
            os.close(master)

    def test_still(self):
        result = self.exercise(b''.join(packet(k) for k in (0x211,0x221,0x311,0x321,0x322,0x323))*3)
        self.assertTrue(result['feedback_complete'])
        self.assertTrue(result['wheel_counters_constant'])
        self.assertTrue(result['stationary_velocity'])
        self.assertFalse(result['motion_authorized'])

    def test_motion_and_missing(self):
        result = self.exercise(packet(0x221,struct.pack('>hhhh',100,0,0,0)))
        self.assertFalse(result['feedback_complete'])
        self.assertFalse(result['stationary_velocity'])
