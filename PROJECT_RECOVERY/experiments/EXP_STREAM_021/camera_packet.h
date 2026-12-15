/* Framed stdout is connected only to the local, memory-only RGB consumer. */
#define WIDTH 640
#define HEIGHT 480
#include <openssl/sha.h>
static unsigned char rgb[WIDTH * HEIGHT * 3];
static int digest(const unsigned char *data, size_t size, char out[65]) {
    unsigned char hash[SHA256_DIGEST_LENGTH];
    if (!SHA256(data, size, hash)) return -1;
    for (unsigned int i = 0; i < sizeof(hash); ++i) snprintf(out + 2*i, 3, "%02x", hash[i]);
    return 0;
}
#include "rgb_decode.h"
static unsigned int selected;
static long long last_source;
static int sample(int fd, const struct v4l2_buffer *b, const unsigned char *data,
                  long long mono, long long wall, long long after, long long source) {
    char sha[65] = "";
    const char *why;
    if (!b->sequence) why = "startup";
    else if (b->flags & V4L2_BUF_FLAG_ERROR) why = "error_flag";
    else if ((b->flags & V4L2_BUF_FLAG_TIMESTAMP_MASK) != V4L2_BUF_FLAG_TIMESTAMP_MONOTONIC ||
             (b->flags & V4L2_BUF_FLAG_TSTAMP_SRC_MASK) != V4L2_BUF_FLAG_TSTAMP_SRC_SOE) why = "unusable_clock";
    else if (source <= 0 || source > mono || mono-source > 70000000) why = "source_age";
    else if (selected == 8) why = "sample_limit";
    else if (last_source && source-last_source < 300000000) why = "sampling_interval";
    else if (rgb_digest(data, b->bytesused, sha, rgb)) why = "incomplete_or_invalid_jpeg";
    else why = "selected";
    if (queue(fd, b->index)<0) return 1;
    fprintf(stderr, "{\"event\":\"buffer\",\"sequence\":%u,\"flags\":%u,\"bytes\":%u,\"source_ns\":%lld,"
                    "\"receive_ns\":%lld,\"reason\":\"%s\"}\n", b->sequence,b->flags,b->bytesused,source,mono,why);
    if (strcmp(why, "selected")) return 0;
    ++selected;
    last_source=source;
    if (fprintf(stdout, "{\"event\":\"rgb_packet\",\"sample\":%u,\"v4l2_sequence\":%u,\"v4l2_flags\":%u,"
              "\"v4l2_timestamp_ns\":%lld,\"receipt_monotonic_before_ns\":%lld,\"receipt_unix_ns\":%lld,"
              "\"receipt_monotonic_after_ns\":%lld,\"rgb8_sha256\":\"%s\",\"rgb_bytes\":%zu}\n",
              selected,b->sequence,b->flags,source,mono,wall,after,sha,sizeof(rgb))<0) return 1;
    return fwrite(rgb,1,sizeof(rgb),stdout)!=sizeof(rgb) || fflush(stdout)!=0;
}
