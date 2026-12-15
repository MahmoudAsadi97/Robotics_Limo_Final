"""Generate an actual in-memory JPEG and replace every device syscall at link time."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
prior = here.parents[1] / 'EXP_RGB_004' / 'tests' / 'mock_camera.c'
assert hashlib.sha256(prior.read_bytes()).hexdigest() == '57117b0d3fc9a1c5831ca7656b3b700606b16510a4cea6e2a62edcfa92b6f5b9'
cases = {'exact': True, 'upper_tick': True, 'bad_magic': False, 'missing_eoi': False,
         'truncated': False, 'wrong_shape': False, 'foreign_tail': False, 'poll_timeout': False}
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    subprocess.run([sys.executable, '-B', str(here.parent/'prepare.py'), str(root)], check=True)
    native = root/'probe/native.c'
    mock = prior.read_text().replace('320 * 240 * 2','640 * 480 * 2')
    mock = mock.replace('int __wrap_open(', (here/'generate.h').read_text() + '\nint __wrap_open(')
    mock = mock.replace('f->fmt.pix.width == 320 && f->fmt.pix.height == 240','f->fmt.pix.width == 640 && f->fmt.pix.height == 480')
    mock = mock.replace('V4L2_PIX_FMT_YUYV','V4L2_PIX_FMT_MJPEG').replace('period->denominator == 15','period->denominator == 30')
    mock = mock.replace('666667, 10000000','333334, 10000000')
    mock = mock.replace('sizeof(pixels) - (scenario("short_frame") ? 1 : 0)','fixture_jpeg()')
    mocked = root/'mock.c'
    mocked.write_text(mock)
    binary = root/'unit'
    wrapped = ('open', 'ioctl', 'mmap', 'munmap', 'poll', 'close')
    subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-O1',str(native),str(mocked),
                    '-o',str(binary),'-lcrypto','-ljpeg',*['-Wl,--wrap='+name for name in wrapped]],check=True)
    results = {}
    for case, success in cases.items():
        p = subprocess.run([str(binary),'capture-approved'],env=dict(os.environ,SCENARIO=case),
                           capture_output=True,text=True,timeout=2)
        assert p.returncode == (0 if success else 1), (case,p.stderr)
        assert json.loads(p.stderr.splitlines()[-1])['stage'] == 'closed'
        if success:
            data=json.loads(p.stdout)
            assert data['frames_dequeued'] == 1 and data['fourcc'] == 'MJPG'
            assert data['rgb_bytes'] == 921600
            assert data['rgb8_sha256'] == hashlib.sha256(bytes(921600)).hexdigest()
        else:
            assert not p.stdout
        results[case] = p.returncode
    print(json.dumps(dict(context='link-time device syscall substitutes, generated JPEG in memory',
                          native_sha256=hashlib.sha256(native.read_bytes()).hexdigest(), exit_codes=results),indent=2))
