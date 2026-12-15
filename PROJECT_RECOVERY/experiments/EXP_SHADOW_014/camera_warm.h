/* One streaming lease. Only a selected, fresh kernel buffer reaches the existing JPEG decoder. */
enum { WARM_MAX_BUFFERS = 40, WARM_BUDGET_MS = 2000, WARM_MAX_AGE_MS = 70 };
struct warm_mapping { void *base; size_t len; };

static int warm_dequeue(int fd, enum v4l2_buf_type type, const struct warm_mapping *map,
                        unsigned count, struct v4l2_buffer *buffer) {
    long long now;
    if (read_clock(CLOCK_MONOTONIC, &now)) return 1;
    const long long deadline = now + WARM_BUDGET_MS * 1000000LL;
    unsigned seen = 0;
    while (seen < WARM_MAX_BUFFERS) {
        if (read_clock(CLOCK_MONOTONIC, &now)) return 1;
        if (now >= deadline) break;
        struct pollfd p = {.fd = fd, .events = POLLIN};
        const int timeout_ms = (int)((deadline - now + 999999LL) / 1000000LL);
        const int ready = poll(&p, 1, timeout_ms);
        if (ready < 0 && errno == EINTR) continue;
        if (!ready) break;
        if (ready < 0 || !(p.revents & POLLIN) || p.revents & (POLLERR | POLLHUP | POLLNVAL)) {
            fprintf(stderr, "warm frame poll failed: result=%d events=0x%x\n", ready, p.revents);
            return 1;
        }
        *buffer = (struct v4l2_buffer){.type = type, .memory = V4L2_MEMORY_MMAP};
        if (ioctl(fd, VIDIOC_DQBUF, buffer) < 0) {
            if (errno == EAGAIN || errno == EINTR) continue;
            perror("warm frame dequeue");
            return 1;
        }
        ++seen;
        if (sample_camera_time(buffer)) return 1;
        if (buffer->index >= count || buffer->bytesused > map[buffer->index].len) {
            fputs("invalid driver buffer index or size\n", stderr);
            return 1;
        }
        const unsigned int flags = buffer->flags;
        const int monotonic_soe = (flags & V4L2_BUF_FLAG_TIMESTAMP_MASK) == V4L2_BUF_FLAG_TIMESTAMP_MONOTONIC
                               && (flags & V4L2_BUF_FLAG_TSTAMP_SRC_MASK) == V4L2_BUF_FLAG_TSTAMP_SRC_SOE;
        const int time_valid = timing.buffer_ns > 0 && timing.buffer_ns <= timing.mono_before_ns
                            && timing.mono_after_ns >= timing.mono_before_ns;
        const long long age = time_valid ? timing.mono_after_ns - timing.buffer_ns : -1;
        const int selected = seen > 1 && buffer->bytesused && !(flags & V4L2_BUF_FLAG_ERROR)
                          && monotonic_soe && age >= 0 && age <= WARM_MAX_AGE_MS * 1000000LL
                          && timing.mono_after_ns < deadline;
        fprintf(stderr, "{\"event\":\"camera_warm_buffer\",\"ordinal\":%u,\"sequence\":%u,"
                        "\"flags\":%u,\"monotonic_soe\":%s,\"age_ns\":%lld,\"selected\":%s}\n",
                seen, buffer->sequence, flags, monotonic_soe ? "true" : "false",
                monotonic_soe ? age : -1, selected ? "true" : "false");
        if (selected) return 0;
        if (timing.mono_after_ns >= deadline) break;
        /* Recycle the discarded slot without consuming its bytes. */
        struct v4l2_buffer queue = {.type = type, .memory = V4L2_MEMORY_MMAP, .index = buffer->index};
        if (control(fd, VIDIOC_QBUF, &queue, "requeue_warm_buffer") < 0) return 1;
    }
    fprintf(stderr, "camera warm selection exhausted after %u dequeues\n", seen);
    return 1;
}
