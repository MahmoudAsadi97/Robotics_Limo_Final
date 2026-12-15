"""Run only the generated RGB fixture and real model. Emit JSON metadata without saving pixels."""
import json
from pathlib import Path
from queue import Queue
import subprocess
import sys
import threading
import time

here = Path(__file__).resolve().parents[1]
started = time.monotonic()
policy = subprocess.Popen(['bash', str(here/'policy.sh'), 'fixture'], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
marker = Queue()


def consume_trace():
    for line in policy.stderr:
        sys.stderr.buffer.write(line)
        if line.startswith(b'{'):
            record = json.loads(line)
            if record.get('event') == 'policy_ready':
                marker.put(record)
    marker.put(None)


thread = threading.Thread(target=consume_trace, daemon=True)
thread.start()
try:
    ready = marker.get(timeout=55)
    if ready is None:
        raise RuntimeError('policy exited before readiness')
    startup_s = time.monotonic() - started
    capture = subprocess.run(['bash', str(here/'camera.sh'), 'fixture'], stdout=policy.stdin,
                             stderr=subprocess.PIPE, check=True, timeout=14)
    sys.stderr.buffer.write(capture.stderr)
    timings = [json.loads(line) for line in capture.stderr.splitlines() if line.startswith(b'{')]
    timing = next(r for r in timings if r.get('event') == 'camera_timing')
    camera = next(r for r in timings if 'rgb8_sha256' in r)
    # The GPU container has its own hard deadline. Keep the parent writer open to prove
    # that the prediction depends only on one complete frame, not end-of-file.
    output = json.loads(policy.stdout.readline())
    if (camera['mode'] != 'fixture' or timing['origin'] != 'generated_fixture' or output['mode'] != 'fixture'
            or output['input_rgb_sha256'] != camera['rgb8_sha256'] or len(output['actions']) != 24):
        raise RuntimeError('fixture input or output association failed')
    policy.stdin.close()
    if policy.wait(timeout=12):
        raise RuntimeError('policy failed during shutdown')
    print(json.dumps(dict(camera=camera, timing=timing, ready=ready, prediction=output,
                          policy_process_to_ready_s=startup_s, prediction_arrived_before_eof=True,
                          generated_source_to_prediction_complete_ms=(output['policy_finished_monotonic_ns']
                                                                      - timing['v4l2_timestamp_ns'])/1e6), indent=2))
finally:
    if not policy.stdin.closed:
        policy.stdin.close()
    policy.wait(timeout=75)
    thread.join(timeout=3)
