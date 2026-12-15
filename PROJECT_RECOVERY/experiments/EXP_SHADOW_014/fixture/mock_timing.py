"""Check timing metadata and fail-closed output with the archived link-time V4L2 stand-in."""
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parents[1]
# Importing the archived helper also runs its original CPU-only close/error tests.
with redirect_stdout(StringIO()):
    previous = runpy.run_path(str(here.parent/'EXP_VLA_006/frame_mock_test.py'))
mock = previous['mock_code']()
anchor = 'b->index = 2;'
if mock.count(anchor) != 1:
    raise ValueError('unexpected core mock')
mock = mock.replace(anchor, anchor + '''
        b->sequence=41; b->timestamp.tv_sec=31; b->timestamp.tv_usec=811223;
        b->flags = scenario("src_soe") ? V4L2_BUF_FLAG_TIMESTAMP_MONOTONIC | V4L2_BUF_FLAG_TSTAMP_SRC_SOE :
                   scenario("src_copy") ? V4L2_BUF_FLAG_TIMESTAMP_COPY : 0;
        if (scenario("bad_timeval")) b->timestamp.tv_usec=1000000;''')
results = {}
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    subprocess.run([sys.executable, '-B', str(here/'camera_prepare.py'), work], check=True)
    source, binary = root/'mock.c', root/'mock-probe'
    source.write_text(mock)
    wrappers = ('open', 'ioctl', 'mmap', 'munmap', 'poll', 'close', 'write')
    subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', '-O1', str(root/'probe/native.c'), str(source),
                    '-o', str(binary), '-lcrypto', '-ljpeg', *['-Wl,--wrap=' + name for name in wrappers]], check=True)
    cases = {'src_soe':('monotonic','soe',31811223000), 'src_copy':('copy','eof',31811223000),
             'unknown':('unknown','eof',31811223000), 'bad_timeval':('unknown','eof',-1),
             'poll_timeout':None, 'unmap_fail':None, 'close_fail':None, 'truncated':None}
    for name, expected in cases.items():
        run = subprocess.run([str(binary), 'capture-approved'], env=dict(os.environ, SCENARIO=name),
                             capture_output=True, timeout=4)
        records = [json.loads(line) for line in run.stderr.splitlines() if line.startswith(b'{')]
        if expected is None:
            if run.returncode == 0 or run.stdout or any(r.get('event')=='camera_timing' for r in records):
                raise AssertionError(name)
            results[name] = dict(exit=run.returncode, bytes=0, timing_received=False)
        else:
            timing = next(r for r in records if r.get('event')=='camera_timing')
            rec = records[-1]
            got = (timing['timestamp_clock'], timing['timestamp_source'], timing['v4l2_timestamp_ns'])
            closed = next(i for i, record in enumerate(records) if record.get('stage')=='closed')
            if (got != expected or run.returncode or timing['v4l2_sequence'] != 41 or closed >= records.index(timing)
                    or rec['receipt_unix_ns'] != timing['receipt_unix_ns'] or len(run.stdout) != 921600
                    or timing['receipt_monotonic_after_ns'] < timing['receipt_monotonic_before_ns']
                    or rec['rgb8_sha256'] != hashlib.sha256(run.stdout).hexdigest()):
                raise AssertionError(name)
            results[name] = dict(exit=run.returncode, bytes=len(run.stdout), clock=got[0], source=got[1],
                                 v4l2_timestamp_ns=got[2], v4l2_sequence=timing['v4l2_sequence'])
print(json.dumps(dict(context='CPU link-time fake V4L2 operations and generated JPEG', passed=True,
                      cases=results), indent=2))
