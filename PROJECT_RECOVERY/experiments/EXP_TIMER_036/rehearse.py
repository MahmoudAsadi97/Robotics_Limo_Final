"""Measure the default viewer deadline using the isolated GPU worker and synthetic RGB only."""
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'testing/integration'))
import hallway as h


def synthetic(board, stack):
    assert board.quick
    worker = subprocess.Popen(['bash', str(h.HERE/'box_gpu.sh'), '--watch'],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    def feed():
        rgb = np.zeros((480,640,3), np.uint8)
        while not board.closed.wait(.1):
            board.frame = (h.clock(), time.time_ns(), rgb, None, None)
    def finish():
        measured = h.clock()
        worker.stdin.close()
        worker.wait(timeout=12)
        assert not board.errors and board.ready_at is not None
        elapsed = measured-board.ready_at
        print(json.dumps(dict(mode='synthetic RGB', startup_s=board.ready_at-start,
                              seconds_after_ready=elapsed,
                              has_result='vision' in board.channels, exit_code=worker.returncode)))
        assert 10 <= elapsed < 10.25 and 'vision' in board.channels and worker.returncode == 0
    stack.callback(finish)
    h.thread(feed)
    h.thread(h.guarded, board, 'Detector', h.detect, worker)
    return {}


if __name__ == '__main__':
    start = h.clock()
    # Keep this historical timer-only fixture isolated from the later course query.
    with patch.object(h, 'setup', synthetic), patch.object(h, 'MONITOR_SECONDS', 0, create=True), \
            patch.object(h.Board, 'check_if_due', create=True), \
            patch.object(sys, 'argv', ['viewer','--hallway','--port','18783']):
        h.main()
