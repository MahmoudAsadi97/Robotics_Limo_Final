/* Link-time V4L2 fixture. Every operation targeting the camera is intercepted. */
#include <assert.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

static const int fixture_fd = 71;
static int opens, streaming, reads, disposed, queued;
static unsigned char pixels[320 * 240 * 2];

static int scenario(const char *name) {
    return strcmp(getenv("SCENARIO"), name) == 0;
}

int __wrap_open(const char *path, int flags, ...) {
    (void)flags;
    assert(strcmp(path, "/dev/video0") == 0 && opens++ == 0);
    return fixture_fd;
}

int __wrap_ioctl(int fd, unsigned long op, ...) {
    va_list args;
    va_start(args, op);
    void *arg = va_arg(args, void *);
    va_end(args);
    assert(fd == fixture_fd);

    switch (op) {
    case VIDIOC_QUERYCAP:
        ((struct v4l2_capability *)arg)->capabilities = V4L2_CAP_VIDEO_CAPTURE | V4L2_CAP_STREAMING;
        break;
    case VIDIOC_S_FMT: {
        struct v4l2_format *f = arg;
        assert(f->fmt.pix.width == 320 && f->fmt.pix.height == 240);
        assert(f->fmt.pix.pixelformat == V4L2_PIX_FMT_YUYV);
        f->fmt.pix.bytesperline = 640;
        break;
    }
    case VIDIOC_S_PARM: {
        struct v4l2_fract *period = &((struct v4l2_streamparm *)arg)->parm.capture.timeperframe;
        assert(period->numerator == 1 && period->denominator == 15);
        if (scenario("lower_tick")) *period = (struct v4l2_fract){666666, 10000000};
        if (scenario("upper_tick")) *period = (struct v4l2_fract){666667, 10000000};
        if (scenario("outside_tolerance")) *period = (struct v4l2_fract){666668, 10000000};
        break;
    }
    case VIDIOC_REQBUFS: assert(((struct v4l2_requestbuffers *)arg)->count == 3); break;
    case VIDIOC_QUERYBUF: ((struct v4l2_buffer *)arg)->length = sizeof(pixels); break;
    case VIDIOC_QBUF: ++queued; break;
    case VIDIOC_STREAMON: assert(queued == 3 && !streaming); streaming = 1; break;
    case VIDIOC_DQBUF: {
        struct v4l2_buffer *b = arg;
        assert(streaming && ++reads == 1);
        b->index = 2;
        b->bytesused = sizeof(pixels) - (scenario("short_frame") ? 1 : 0);
        break;
    }
    case VIDIOC_STREAMOFF: assert(streaming); streaming = 0; break;
    default: abort();
    }
    return 0;
}

void *__wrap_mmap(void *address, size_t length, int prot, int flags, int fd, off_t off) {
    (void)address; (void)prot; (void)flags; (void)off;
    assert(fd == fixture_fd && length == sizeof(pixels));
    return pixels;
}

int __wrap_munmap(void *address, size_t length) {
    assert(address == pixels && length == sizeof(pixels));
    ++disposed;
    return 0;
}

int __wrap_poll(struct pollfd *p, nfds_t n, int timeout) {
    assert(n == 1 && timeout == 4000 && p->fd == fixture_fd && streaming);
    if (scenario("poll_timeout")) return 0;
    p->revents = POLLIN;
    return 1;
}

int __wrap_close(int fd) {
    assert(fd == fixture_fd && opens == 1 && !streaming);
    int before_buffers = scenario("outside_tolerance");
    assert(disposed == (before_buffers ? 0 : 3));
    assert(reads == (before_buffers || scenario("poll_timeout") ? 0 : 1));
    return 0;
}
