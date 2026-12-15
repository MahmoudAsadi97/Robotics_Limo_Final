/* One bounded UVC stream. Only buffer metadata and JPEG boundary-marker status leave the process. */
#include <errno.h>
#include <fcntl.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define BUFS 4
#define NS 1000000000LL
#define WINDOW_NS 5200000000LL
static int call(int fd, unsigned long op, void *arg) {
    int rc; do { rc = ioctl(fd, op, arg); } while (rc < 0 && errno == EINTR); return rc;
}
static long long nanos(clockid_t clock) {
    struct timespec value;
    if (clock_gettime(clock, &value) < 0) { perror("clock_gettime"); _exit(3); }
    return value.tv_sec * NS + value.tv_nsec;
}
static int queue(int fd, unsigned int i) {
    struct v4l2_buffer b = {.type=V4L2_BUF_TYPE_VIDEO_CAPTURE,.memory=V4L2_MEMORY_MMAP,.index=i};
    return call(fd, VIDIOC_QBUF, &b);
}
int main(int argc, char **argv) {
    unsigned int w, h, fps;
    if (argc != 2) return 2;
    if (!strcmp(argv[1], "vga30")) {w=640; h=480; fps=30;}
    else if (!strcmp(argv[1], "vga15")) {w=640; h=480; fps=15;}
    else if (!strcmp(argv[1], "qvga30")) {w=320; h=240; fps=30;}
    else return 2;
    setvbuf(stdout, NULL, _IOLBF, 0);
    int fd=open("/dev/video0", O_RDWR|O_NONBLOCK|O_CLOEXEC);
    if (fd < 0) {perror("video open"); return 1;}
    int started=0, ok=0; unsigned int count=0;
    void *buffers[BUFS]={0}; unsigned int lengths[BUFS]={0};
    enum v4l2_buf_type type=V4L2_BUF_TYPE_VIDEO_CAPTURE;
    struct v4l2_capability cap={0};
    struct v4l2_format fmt={.type=type};
    struct v4l2_streamparm rate={.type=type};
    struct v4l2_requestbuffers req={.type=type,.memory=V4L2_MEMORY_MMAP,.count=BUFS};
    const char *why="setup";
    if (call(fd,VIDIOC_QUERYCAP,&cap) < 0) goto cleanup;
    unsigned int caps=cap.capabilities&V4L2_CAP_DEVICE_CAPS ? cap.device_caps : cap.capabilities;
    if (!(caps & V4L2_CAP_VIDEO_CAPTURE) || !(caps & V4L2_CAP_STREAMING)) {why="capture_capability";goto cleanup;}
    fmt.fmt.pix.width=w; fmt.fmt.pix.height=h; fmt.fmt.pix.pixelformat=V4L2_PIX_FMT_MJPEG; fmt.fmt.pix.field=V4L2_FIELD_ANY;
    if (call(fd,VIDIOC_S_FMT,&fmt)<0 || call(fd,VIDIOC_G_FMT,&fmt)<0) {why="format_ioctl";goto cleanup;}
    rate.parm.capture.timeperframe=(struct v4l2_fract){1,fps};
    if (call(fd,VIDIOC_S_PARM,&rate)<0 || call(fd,VIDIOC_G_PARM,&rate)<0) {why="interval_ioctl";goto cleanup;}
    struct v4l2_fract t=rate.parm.capture.timeperframe;
    printf("{\"event\":\"profile\",\"requested\":[%u,%u,%u],\"width\":%u,\"height\":%u,\"fourcc_u32\":%u,\"interval\":[%u,%u],\"sizeimage\":%u}\n",w,h,fps,fmt.fmt.pix.width,fmt.fmt.pix.height,fmt.fmt.pix.pixelformat,t.numerator,t.denominator,fmt.fmt.pix.sizeimage);
    if (fmt.fmt.pix.width!=w || fmt.fmt.pix.height!=h || fmt.fmt.pix.pixelformat!=V4L2_PIX_FMT_MJPEG || !t.numerator || !t.denominator || llabs((long long)fps*t.numerator-t.denominator)*10000000LL>(long long)fps*t.denominator) {why="negotiation_mismatch";goto cleanup;}
    if (call(fd,VIDIOC_REQBUFS,&req)<0 || req.count<2 || req.count>BUFS) {why="request_buffers";goto cleanup;}
    for (unsigned int i=0;i<req.count;++i) {
        struct v4l2_buffer b={.type=type,.memory=V4L2_MEMORY_MMAP,.index=i};
        if(call(fd,VIDIOC_QUERYBUF,&b)<0 || b.length==0) {why="query_buffer";goto cleanup;}
        lengths[i]=b.length;buffers[i]=mmap(NULL,b.length,PROT_READ|PROT_WRITE,MAP_SHARED,fd,b.m.offset);
        if(buffers[i]==MAP_FAILED || queue(fd,i)<0) {why="map_or_queue";goto cleanup;}
    }
    long long stream_call=nanos(CLOCK_MONOTONIC);
    if(call(fd,VIDIOC_STREAMON,&type)<0) {why="stream_on";goto cleanup;}
    started=1;
    long long stream_ready=nanos(CLOCK_MONOTONIC), deadline=stream_ready+WINDOW_NS;
    printf("{\"event\":\"stream\",\"buffers\":%u,\"stream_on_call_ns\":%lld,\"ready_monotonic_ns\":%lld,\"deadline_monotonic_ns\":%lld}\n",req.count,stream_call,stream_ready,deadline);
    for(;;) {
        long long remaining=deadline-nanos(CLOCK_MONOTONIC);
        if(remaining<=0) break;
        struct pollfd p={.fd=fd,.events=POLLIN};
        int ready=poll(&p,1,(int)((remaining+999999)/1000000));
        if(ready<0 && errno==EINTR) continue;
        if(!ready) continue;
        if(ready<0 || (p.revents&(POLLHUP|POLLNVAL|POLLERR)) || !(p.revents&POLLIN)) {why="poll_fault";goto cleanup;}
        if(nanos(CLOCK_MONOTONIC)>=deadline) break;
        struct v4l2_buffer b={.type=type,.memory=V4L2_MEMORY_MMAP};
        if(call(fd,VIDIOC_DQBUF,&b)<0) {if(errno==EAGAIN) continue;why="dequeue";goto cleanup;}
        long long mono=nanos(CLOCK_MONOTONIC),wall=nanos(CLOCK_REALTIME),after=nanos(CLOCK_MONOTONIC);
        if(b.index>=req.count || b.bytesused>lengths[b.index]) {why="invalid_buffer_index_or_length";goto cleanup;}
        const unsigned char *data=buffers[b.index];
        int marker=b.bytesused>=4 && data[0]==0xff && data[1]==0xd8 && data[b.bytesused-2]==0xff && data[b.bytesused-1]==0xd9;
        long long source=-1;
        if(b.timestamp.tv_sec>=0 && b.timestamp.tv_sec<=(INT64_MAX-999999000)/NS && b.timestamp.tv_usec>=0 && b.timestamp.tv_usec<1000000)
            source=b.timestamp.tv_sec*NS+(long long)b.timestamp.tv_usec*1000;
        int valid=marker && !(b.flags&V4L2_BUF_FLAG_ERROR);
        if(queue(fd,b.index)<0) {why="requeue";goto cleanup;}
        printf("{\"event\":\"buffer\",\"sequence\":%u,\"flags\":%u,\"bytes\":%u,\"index\":%u,\"timestamp_ns\":%lld,\"receive_monotonic_ns\":%lld,\"receive_realtime_ns\":%lld,\"receive_monotonic_after_ns\":%lld,\"jpeg_markers_ok\":%s,\"payload_candidate\":%s}\n",b.sequence,b.flags,b.bytesused,b.index,source,mono,wall,after,marker?"true":"false",valid?"true":"false");
        ++count;
        if(count>240) {why="buffer_limit";goto cleanup;}
    }
    ok=1;why="window_complete";
cleanup:
    if(started && call(fd,VIDIOC_STREAMOFF,&type)<0) {ok=0;why="stream_off";}
    for(unsigned int i=0;i<BUFS;++i) if(buffers[i] && buffers[i]!=MAP_FAILED && munmap(buffers[i],lengths[i])<0) {ok=0;why="unmap";}
    if(close(fd)<0) {ok=0;why="close";}
    printf("{\"event\":\"closed\",\"ok\":%s,\"reason\":\"%s\",\"buffers_read\":%u,\"end_monotonic_ns\":%lld}\n",ok?"true":"false",why,count,nanos(CLOCK_MONOTONIC));
    return ok?0:1;
}
