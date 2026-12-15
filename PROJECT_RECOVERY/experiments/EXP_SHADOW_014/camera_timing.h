/* Preserve the kernel buffer clock and its flags alongside an immediate host clock pair. */
struct camera_timing {
    long long buffer_ns, realtime_ns, mono_before_ns, mono_after_ns;
    unsigned int flags, sequence;
};
static struct camera_timing timing;

static int read_clock(clockid_t clock, long long *output) {
    struct timespec t;
    if (clock_gettime(clock, &t)) { perror("clock_gettime"); return 1; }
    *output = t.tv_sec * 1000000000LL + t.tv_nsec;
    return 0;
}

static int sample_camera_time(const struct v4l2_buffer *b) {
    if (read_clock(CLOCK_MONOTONIC, &timing.mono_before_ns) ||
        read_clock(CLOCK_REALTIME, &timing.realtime_ns) ||
        read_clock(CLOCK_MONOTONIC, &timing.mono_after_ns)) return 1;
    if (b) {
        timing.flags = b->flags;
        timing.sequence = b->sequence;
        timing.buffer_ns = -1;
        if (b->timestamp.tv_sec >= 0 && b->timestamp.tv_sec <= (INT64_MAX - 999999000LL) / 1000000000LL &&
            b->timestamp.tv_usec >= 0 && b->timestamp.tv_usec < 1000000)
            timing.buffer_ns = b->timestamp.tv_sec * 1000000000LL + b->timestamp.tv_usec * 1000LL;
    } else {
        /* The generated fixture has no V4L2 device or kernel buffer. */
        timing.flags = V4L2_BUF_FLAG_TIMESTAMP_MONOTONIC | V4L2_BUF_FLAG_TSTAMP_SRC_SOE;
        timing.sequence = 0;
        timing.buffer_ns = timing.mono_before_ns / 1000 * 1000;
    }
    return 0;
}

static void report_camera_time(const char *mode) {
    const unsigned int clock = timing.flags & V4L2_BUF_FLAG_TIMESTAMP_MASK;
    const unsigned int source = timing.flags & V4L2_BUF_FLAG_TSTAMP_SRC_MASK;
    const char *clock_name = clock == V4L2_BUF_FLAG_TIMESTAMP_MONOTONIC ? "monotonic" :
                             clock == V4L2_BUF_FLAG_TIMESTAMP_COPY ? "copy" : "unknown";
    const char *source_name = source == V4L2_BUF_FLAG_TSTAMP_SRC_SOE ? "soe" :
                              source == V4L2_BUF_FLAG_TSTAMP_SRC_EOF ? "eof" : "unknown";
    fprintf(stderr, "{\"event\":\"camera_timing\",\"experiment\":\"EXP_SHADOW_014\",\"mode\":\"%s\","
            "\"origin\":\"%s\",\"v4l2_timestamp_ns\":%lld,\"v4l2_flags\":%u,\"v4l2_sequence\":%u,"
            "\"timestamp_clock\":\"%s\",\"timestamp_source\":\"%s\",\"timestamp_quantum_ns\":1000,"
            "\"receipt_monotonic_before_ns\":%lld,\"receipt_unix_ns\":%lld,\"receipt_monotonic_after_ns\":%lld}\n",
            mode, strcmp(mode, "fixture") == 0 ? "generated_fixture" : "v4l2_dequeue",
            timing.buffer_ns, timing.flags, timing.sequence, clock_name, source_name,
            timing.mono_before_ns, timing.realtime_ns, timing.mono_after_ns);
}
