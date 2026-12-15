#include <errno.h>
#include <fcntl.h>
#include <linux/videodev2.h>
#include <openssl/sha.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

enum { WIDTH = 320, HEIGHT = 240, FRAME_BYTES = WIDTH * HEIGHT * 2, BUFFERS = 3 };

static long long ns(clockid_t clock) {
    struct timespec t;
    clock_gettime(clock, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

static void stage(const char *name) {
    fprintf(stderr, "{\"stage\":\"%s\",\"monotonic_ns\":%lld}\n", name, ns(CLOCK_MONOTONIC));
    fflush(stderr);
}

static int control(int fd, unsigned long op, void *arg, const char *name) {
    stage(name);
    int rc;
    do { rc = ioctl(fd, op, arg); } while (rc < 0 && errno == EINTR);
    if (rc < 0) perror(name);
    return rc;
}

static int digest(const unsigned char *data, size_t size, char hex[65]) {
    unsigned char hash[SHA256_DIGEST_LENGTH];
    if (!SHA256(data, size, hash)) return -1;
    for (size_t i = 0; i < sizeof(hash); ++i) snprintf(hex + i * 2, 3, "%02x", hash[i]);
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    if (strcmp(argv[1], "check") == 0) {
        char hex[65];
        if (digest((const unsigned char *)"abc", 3, hex) ||
            strcmp(hex, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")) return 1;
        puts("{\"experiment\":\"EXP_RGB_004\",\"mode\":\"check\",\"frames_read\":0,\"native_sha256_check\":true}");
        return 0;
    }
    if (strcmp(argv[1], "capture-approved") != 0) return 2;
    stage("open_nonblocking");
    int fd = open("/dev/video0", O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) { perror("open"); return 1; }
    int rc = 1, started = 0;
    struct { void *base; size_t len; } map[BUFFERS] = {0};
    struct v4l2_capability cap = {0};
    enum v4l2_buf_type type = V4L2_BUF_TYPE_VIDEO_CAPTURE;
    struct v4l2_format fmt = {.type = type};
    struct v4l2_streamparm rate = {.type = type};
    struct v4l2_requestbuffers req = {.count = BUFFERS, .type = type, .memory = V4L2_MEMORY_MMAP};
    struct v4l2_buffer b = {.type = type, .memory = V4L2_MEMORY_MMAP};
    char hex[65];
    long long receipt = 0;

    if (control(fd, VIDIOC_QUERYCAP, &cap, "query_capabilities") < 0) goto cleanup;
    unsigned caps = cap.capabilities & V4L2_CAP_DEVICE_CAPS ? cap.device_caps : cap.capabilities;
    if (!(caps & V4L2_CAP_VIDEO_CAPTURE) || !(caps & V4L2_CAP_STREAMING)) {
        fputs("single-plane streaming capture unsupported\n", stderr); goto cleanup;
    }
    fmt.fmt.pix.width = WIDTH; fmt.fmt.pix.height = HEIGHT;
    fmt.fmt.pix.pixelformat = V4L2_PIX_FMT_YUYV; fmt.fmt.pix.field = V4L2_FIELD_ANY;
    if (control(fd, VIDIOC_S_FMT, &fmt, "set_format") < 0) goto cleanup;
    if (fmt.fmt.pix.width != WIDTH || fmt.fmt.pix.height != HEIGHT ||
        fmt.fmt.pix.pixelformat != V4L2_PIX_FMT_YUYV || fmt.fmt.pix.bytesperline != WIDTH * 2) {
        fprintf(stderr, "unexpected negotiated format: %u x %u, fourcc=0x%x, stride=%u\n",
            fmt.fmt.pix.width, fmt.fmt.pix.height, fmt.fmt.pix.pixelformat, fmt.fmt.pix.bytesperline);
        goto cleanup;
    }
    rate.parm.capture.timeperframe = (struct v4l2_fract){1, 15};
    if (control(fd, VIDIOC_S_PARM, &rate, "set_rate") < 0) goto cleanup;
    struct v4l2_fract period = rate.parm.capture.timeperframe;
    /* UVC frame intervals have 100 ns resolution. Accept one such tick around 1/15 s. */
    long long error = 15LL * period.numerator - period.denominator;
    if (!period.numerator || !period.denominator ||
        (error < 0 ? -error : error) * 10000000LL > 15LL * period.denominator) {
        fprintf(stderr,"unexpected negotiated interval: %u/%u\n",period.numerator, period.denominator);
        goto cleanup;
    }
    if (control(fd, VIDIOC_REQBUFS, &req, "request_buffers") < 0 || !req.count || req.count > BUFFERS) goto cleanup;
    for (unsigned i = 0; i < req.count; ++i) {
        b = (struct v4l2_buffer){.type = type, .memory = V4L2_MEMORY_MMAP, .index = i};
        if (control(fd, VIDIOC_QUERYBUF, &b, "query_buffer") < 0) goto cleanup;
        map[i].len = b.length;
        map[i].base = mmap(NULL, b.length, PROT_READ | PROT_WRITE, MAP_SHARED, fd, b.m.offset);
        if (map[i].base == MAP_FAILED) { perror("mmap"); goto cleanup; }
        if (control(fd, VIDIOC_QBUF, &b, "queue_buffer") < 0) goto cleanup;
    }
    if (control(fd, VIDIOC_STREAMON, &type, "stream_on") < 0) goto cleanup;
    started = 1;
    stage("poll_frame_max_4000ms");
    struct pollfd p = {.fd = fd, .events = POLLIN};
    int ready = poll(&p, 1, 4000);
    if (ready != 1 || !(p.revents & POLLIN) || p.revents & (POLLERR | POLLHUP | POLLNVAL)) {
        fprintf(stderr,"frame poll result=%d events=0x%x\n",ready,p.revents); goto cleanup;
    }
    b = (struct v4l2_buffer){.type = type, .memory = V4L2_MEMORY_MMAP};
    if (control(fd, VIDIOC_DQBUF, &b, "dequeue_one_frame") < 0) goto cleanup;
    receipt = ns(CLOCK_REALTIME);
    if (b.index >= req.count || b.bytesused != FRAME_BYTES || b.bytesused > map[b.index].len ||
        b.flags & V4L2_BUF_FLAG_ERROR) {
        fprintf(stderr,"invalid frame: index=%u bytes=%u flags=0x%x\n",b.index,b.bytesused,b.flags); goto cleanup;
    }
    if (digest(map[b.index].base, b.bytesused, hex)) goto cleanup;
    stage("frame_digest_completed");
    rc = 0;
cleanup:
    if (started && control(fd, VIDIOC_STREAMOFF, &type, "stream_off") < 0) rc = 1;
    for (size_t i = 0; i < BUFFERS; ++i)
        if (map[i].base && map[i].base != MAP_FAILED) munmap(map[i].base, map[i].len);
    if (close(fd)) { perror("close"); rc = 1; }
    stage("closed");
    if (rc == 0) printf("{\"experiment\":\"EXP_RGB_004\",\"mode\":\"capture-approved\","
        "\"frames_dequeued\":1,\"width\":%u,\"height\":%u,\"fourcc\":\"YUYV\",\"fps\":15,"
        "\"bytes\":%u,\"receipt_unix_ns\":%lld,\"sha256\":\"%s\"}\n", WIDTH, HEIGHT, b.bytesused, receipt, hex);
    return rc;
}
