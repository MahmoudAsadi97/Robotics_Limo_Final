"""Exercise the actual warm selection loop with a virtual monotonic clock and buffer queue."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


HERE = Path(__file__).resolve().parent
MOCK = r'''
#include <errno.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

static const char *scenario;
static long long now = 10000000000LL;
static unsigned n, requeued;
static struct { long long buffer_ns, mono_before_ns, mono_after_ns; } timing;
static int read_clock(clockid_t c, long long *v) { (void)c; *v = now; return 0; }
static int mock_poll(struct pollfd *p, nfds_t fds, int timeout) {
    (void)fds;
    int step = strcmp(scenario,"deadline") == 0 ? 488 : 33;
    if (step > timeout) { now += timeout * 1000000LL; return 0; }
    now += step * 1000000LL; p->revents = POLLIN; return 1;
}
static int mock_dequeue(int fd, unsigned long op, struct v4l2_buffer *b) {
    (void)fd; (void)op; ++n;
    b->index=0; b->sequence=n-1; b->bytesused=50;
    b->flags=V4L2_BUF_FLAG_TIMESTAMP_MONOTONIC | V4L2_BUF_FLAG_TSTAMP_SRC_SOE;
    if (!strcmp(scenario,"mixed") && n==2) b->flags=V4L2_BUF_FLAG_TIMESTAMP_COPY;
    if (!strcmp(scenario,"mixed") && n==3) b->flags=V4L2_BUF_FLAG_TIMESTAMP_MONOTONIC;
    if (!strcmp(scenario,"mixed") && n==4) b->flags|=V4L2_BUF_FLAG_ERROR;
    if (!strcmp(scenario,"index")) b->index=3;
    return 0;
}
static int sample_camera_time(const struct v4l2_buffer *b) {
    (void)b;
    long long age = 260000000LL;
    if (!strcmp(scenario,"startup")) age=5000000LL;
    if (!strcmp(scenario,"mixed")) age=n==5 ? -1000000LL : n==6 ? 71000000LL : 70000000LL;
    timing.buffer_ns=now-age; timing.mono_before_ns=now; timing.mono_after_ns=now;
    return 0;
}
static int control(int fd, unsigned long op, void *arg, const char *name) {
    (void)fd; (void)arg; (void)name;
    if (op != VIDIOC_QBUF) return -1;
    ++requeued; return 0;
}
#define poll mock_poll
#define ioctl mock_dequeue
#include "camera_warm.h"
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    scenario=argv[1];
    struct warm_mapping m[]={{NULL,100}};
    struct v4l2_buffer b;
    int failed=warm_dequeue(-1,V4L2_BUF_TYPE_VIDEO_CAPTURE,m,1,&b);
    printf("{\"selected\":%s,\"dequeued\":%u,\"requeued\":%u,\"elapsed_ms\":%lld}\n",
           failed ? "false":"true",n,requeued,(now-10000000000LL)/1000000LL);
    return 0;
}
'''


class WarmSelection(unittest.TestCase):
    def test_virtual_queue(self):
        cases = {
            # success, dequeues, requeues, elapsed virtual milliseconds
            'startup': (True, 2, 1, 66),
            'mixed': (True, 7, 6, 231),
            'stale': (False, 40, 40, 1320),
            'deadline': (False, 4, 4, 2000),
            'index': (False, 1, 0, 33),
        }
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)
            (path/'mock.c').write_text(MOCK)
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-I', str(HERE),
                            str(path/'mock.c'), '-o', str(path/'mock')], check=True)
            for case, expected in cases.items():
                with self.subTest(case=case):
                    process = subprocess.run([str(path/'mock'), case], check=True, capture_output=True, text=True)
                    result = json.loads(process.stdout)
                    self.assertEqual(tuple(result[k] for k in ('selected','dequeued','requeued','elapsed_ms')), expected)
                    rows = [json.loads(s) for s in process.stderr.splitlines() if s.startswith('{')]
                    self.assertEqual(sum(r['selected'] for r in rows), int(expected[0]))


if __name__ == '__main__':
    unittest.main()
