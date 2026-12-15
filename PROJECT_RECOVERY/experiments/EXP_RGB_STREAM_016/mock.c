/* Link-time fake V4L2 endpoints for the isolated container fixture. */
#include <assert.h>
#include <errno.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
static unsigned char pixels[4][8]; static long long mono=10000000000LL;
static unsigned int frame,queued,streaming; static struct v4l2_format fmt; static struct v4l2_streamparm rate;
static int scenario(const char *s){return strcmp(getenv("MOCK"),s)==0;}
int __wrap_clock_gettime(clockid_t id,struct timespec *t){long long n=mono+(id==CLOCK_REALTIME?1700000000000000000LL:0);t->tv_sec=n/1000000000;t->tv_nsec=n%1000000000;return 0;}
int __wrap_open(const char *p,int flags,...){(void)flags;assert(strcmp(p,"/dev/video0")==0);return 71;}
int __wrap_ioctl(int fd,unsigned long op,...){assert(fd==71);va_list v;va_start(v,op);void *a=va_arg(v,void*);va_end(v);
    struct v4l2_buffer *b=a;
    switch(op){case VIDIOC_QUERYCAP:((struct v4l2_capability*)a)->capabilities=V4L2_CAP_VIDEO_CAPTURE|V4L2_CAP_STREAMING;break;
    case VIDIOC_S_FMT:fmt=*(struct v4l2_format*)a;break;case VIDIOC_G_FMT:*(struct v4l2_format*)a=fmt;break;
    case VIDIOC_S_PARM:rate=*(struct v4l2_streamparm*)a;break;case VIDIOC_G_PARM:*(struct v4l2_streamparm*)a=rate;if(scenario("wrong_mode")) ((struct v4l2_streamparm*)a)->parm.capture.timeperframe.denominator=1;break;
    case VIDIOC_REQBUFS:assert(((struct v4l2_requestbuffers*)a)->count==4);break;
    case VIDIOC_QUERYBUF:b->length=8;b->m.offset=8*b->index;break;
    case VIDIOC_QBUF:assert(queued<4);++queued;break;
    case VIDIOC_STREAMON:assert(queued==4);streaming=1;break;
    case VIDIOC_DQBUF:assert(streaming&&queued==4);--queued;b->index=frame%4;b->bytesused=8;b->sequence=frame++;b->flags=V4L2_BUF_FLAG_TIMESTAMP_MONOTONIC|V4L2_BUF_FLAG_TSTAMP_SRC_SOE;b->timestamp.tv_sec=(mono-20000000)/1000000000;b->timestamp.tv_usec=(mono-20000000)%1000000000/1000;break;
    case VIDIOC_STREAMOFF:assert(streaming);streaming=0;break;default:abort();}return 0;}
void *__wrap_mmap(void *a,size_t l,int prot,int flag,int fd,off_t off){(void)a;(void)prot;(void)flag;assert(fd==71&&l==8);unsigned char *p=pixels[off/8];p[0]=255;p[1]=216;p[6]=255;p[7]=217;return p;}
int __wrap_munmap(void *a,size_t n){(void)a;assert(n==8);return 0;}
int __wrap_poll(struct pollfd *p,nfds_t n,int ms){assert(n==1&&p->fd==71&&streaming);if(scenario("one_buffer")&&frame){mono+=(long long)ms*1000000;return 0;}mono+=1000000000/rate.parm.capture.timeperframe.denominator;p->revents=POLLIN;return 1;}
int __wrap_close(int fd){assert(fd==71&&!streaming);return 0;}
