"""Add kernel timestamp metadata to the frozen, single-buffer EXP_VLA_006 producer."""
import hashlib
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
previous = here.parent / 'EXP_VLA_006'
scratch = Path(sys.argv[1])
for name, expected in {'camera_prepare.py':'c2a1a875aa06fd28271fd31d3d446fb1210ca03ae80b83cedf2f18bf946aa03e',
                       'frame_transfer.patch':'507b6e4e2746d4e0d54671498bcc9461922cfc984371b20ad774bd9e9ffeefe7',
                       'frame_transfer.h':'56bd9f794ba9080d7ecc0a1246e08a6dc9ff3bcfd665a5c1e1dff4d8b1997052'}.items():
    if hashlib.sha256((previous / name).read_bytes()).hexdigest() != expected:
        raise ValueError('prior source changed: ' + name)
subprocess.run([sys.executable, '-B', str(previous/'camera_prepare.py'), str(scratch)], check=True)
path = scratch/'probe/native.c'
text = path.read_text()
changes = {
    '/* One process handles one frame.': (here/'camera_timing.h').read_text() + '\n/* One process handles one frame.',
    'receipt = ns(CLOCK_REALTIME);': 'if (sample_camera_time(&b)) goto cleanup;\n    receipt = timing.realtime_ns;',
    'return send_frame("fixture", bytes, ns(CLOCK_REALTIME), jpeg_sha, rgb_sha);':
        'if (sample_camera_time(NULL)) return 1;\n    return send_frame("fixture", bytes, timing.realtime_ns, jpeg_sha, rgb_sha);',
    '    size_t sent = 0;': '    report_camera_time(mode);\n    size_t sent = 0;',
    'EXP_VLA_006': 'EXP_SHADOW_014',
}
for old, new in changes.items():
    if text.count(old) != 1:
        raise ValueError('expected exactly one source anchor: ' + old)
    text = text.replace(old, new)
path.write_text(text)
