"""Assemble the bounded warm selector on the frozen 014 RGB capture and cleanup path."""
import hashlib
from pathlib import Path
import subprocess
import sys


here = Path(__file__).resolve().parent
scratch = Path(sys.argv[1])
subprocess.run([sys.executable, '-B', str(here / 'camera_prepare.py'), str(scratch)], check=True)
native = scratch / 'probe/native.c'
raw = native.read_bytes()
if hashlib.sha256(raw).hexdigest() != 'd78309e3ec02e0afd1ca26dee3573de3d071a4d6de540e0cbdc4d5cbedfdc6b8':
    raise ValueError('verified 014 camera source changed')
text = raw.decode()
old_start = text.index('    stage("poll_frame_max_4000ms");')
old_end = text.index('    if (digest(map[b.index].base, b.bytesused, hex))', old_start)
text = (text[:old_start] + '    stage("select_recent_monotonic_soe");\n'
        '    if (warm_dequeue(fd, type, map, req.count, &b)) goto cleanup;\n'
        '    receipt = timing.realtime_ns;\n' + text[old_end:])
text = text.replace('struct { void *base; size_t len; } map[BUFFERS]', 'struct warm_mapping map[BUFFERS]')
text = text.replace('int main(int argc, char **argv)', (here / 'camera_warm.h').read_text()
                    + '\nint main(int argc, char **argv)')
# Mirror the independently measured VGA30 streaming client's four clean queue entries.
# QUERYBUF supplies the mapping offset and size; only type, memory and index go back to QBUF.
old_queue = '        if (control(fd, VIDIOC_QBUF, &b, "queue_buffer") < 0) goto cleanup;'
old_count = 'BUFFERS = 3'
if text.count(old_queue) != 1 or text.count(old_count) != 1:
    raise ValueError('initial camera queue no longer matches the rehearsed source')
text=text.replace(old_count, 'BUFFERS = 4').replace(old_queue,
    '        struct v4l2_buffer q = {.type = type, .memory = V4L2_MEMORY_MMAP, .index = i};\n'
    '        if (control(fd, VIDIOC_QBUF, &q, "queue_buffer") < 0) goto cleanup;')
native.write_text(text)
