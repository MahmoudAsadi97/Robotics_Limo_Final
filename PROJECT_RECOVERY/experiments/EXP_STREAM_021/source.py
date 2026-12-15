"""Assemble 021 from explicitly pinned components, without modifying their original records."""
import hashlib
from pathlib import Path
import textwrap

HERE = Path(__file__).resolve().parent
EXP = HERE.name
SHADOW = HERE.parent/'EXP_SHADOW_014'
STREAM = HERE.parent/'EXP_RGB_STREAM_016'
PINS = {
 'EXP_SHADOW_014/policy.py':'5b854af2ff370f88092a8754a07813bb407357bb4f50cc51b1bec2e9af9be88e',
 'EXP_SHADOW_014/policy.sh':'35dc9f6a6a6b1c3d735170fb5eeb6319d348feb72f845adaee08a05c30b72a66',
 'EXP_SHADOW_014/evaluate.py':'74ab99ddaa9da294ec86786ce0d279d59efa04a8debaa3c102bc7880e442ba36',
 'EXP_SHADOW_014/scan.py':'d27bd34c2b2c07213e3e607ed4d1ff63eb45b48445804d1269666ebd82e24f7b',
 'EXP_SHADOW_014/scan.sh':'403fe6ab0c7ae23021f3899eb17e7a9fb8efb21b8780b7f1dbc6e9e45f93b57b',
 'EXP_SHADOW_014/scan_claim.py':'2475ab9701742d283385674c841efcf968852ed67a8db3179c757c01f1d67477',
 'EXP_SHADOW_014/run.py':'511d3c1054ee70dfed25f5a3c20982bebf006bca66aeb0f0b737bbf0bdb03c24',
 'EXP_TARGET_019/detector.sh':'2d8f95674b8cd35743f7a9d6efc144f36360c23884873d0768a4437585e42589',
 'EXP_TARGET_019/detect.py':'05e737731dbf02168c5b672463d89980885419476ff1ca8f6a37c41f774f2a0c',
 'EXP_RGB_STREAM_016/stream.c':'b12418315697e1837179f10b9cbd861a8dc40137e1714db1da60fe80ba6e2f75',
 'EXP_RGB_STREAM_016/mock.c':'c6047d897f36fb51ec60e317ae21d06e8590cf30a7e7c989cd098ca8b335d3f1',
 'EXP_RGB_005/jpeg_decode.h':'83527de59f3532a377a2a7517e3e15f55f04e7c7cf8559a964790065ba613f9e',
 'EXP_RGB_003/capture.py':'787c5233002461b0d73171ecc3d9c494823bd2c82124aa194edcfefdba2c644d',
 'EXP_VLA_006/frame_transfer.h':'56bd9f794ba9080d7ecc0a1246e08a6dc9ff3bcfd665a5c1e1dff4d8b1997052',
}
def source(relative):
    raw = (HERE.parent/relative).read_bytes()
    if hashlib.sha256(raw).hexdigest() != PINS[relative]:
        raise ValueError(f'Pinned upstream changed: {relative}')
    return raw.decode()

def named(relative):
    return source('EXP_SHADOW_014/'+relative).replace('EXP_SHADOW_014', EXP)

def replace_one(data, old, new):
    if data.count(old) != 1:
        raise ValueError('Missing unique source anchor: ' + old)
    return data.replace(old, new)

def evaluate(**bundle):
    return evaluator(**bundle)

namespace = {'__file__':str(HERE/'evaluate.py'), '__name__':'stream_evaluate'}
exec(compile(named('evaluate.py'), str(SHADOW/'evaluate.py'), 'exec'),namespace)
evaluator = namespace['evaluate']

def build(directory):
    for name in PINS:
        source(name)
    c = source('EXP_RGB_STREAM_016/stream.c')
    c = c.replace('5200000000LL','2800000000LL').replace('req.count<2','req.count!=BUFS')
    c = c.replace('int main(', '#include "camera_packet.h"\nint main(').replace('    printf(', '    fprintf(stderr,')
    c = c[:c.index('        int marker=')] + c[c.index('        long long source=-1;'):]
    c = c[:c.index('        int valid=')] + '        if (sample(fd,&b,data,mono,wall,after,source)) {why="requeue_or_pipe";goto cleanup;}\n' + c[c.index('        ++count;'):]
    (directory/'stream.c').write_text(c)
    (directory/'camera_packet.h').write_bytes((HERE/'camera_packet.h').read_bytes())
    decode=source('EXP_RGB_005/jpeg_decode.h').replace('char hex[65])','char hex[65], unsigned char *rgb)')
    start=decode.index('    unsigned char *rgb =')
    decode=decode[:start]+decode[decode.index('    while (d->jpeg.output_scanline',start):]
    (directory/'rgb_decode.h').write_text(decode)
    mock=source('EXP_RGB_STREAM_016/mock.c')
    mock=mock.replace('static unsigned char pixels[4][8]; static long long mono=10000000000LL;', '''#include <stdio.h>
#include <jpeglib.h>
#define WIDTH 640
#define HEIGHT 480
static unsigned char *encoded; static unsigned long bytes; static long long mono;
static void generate(void) {'''+source('EXP_VLA_006/frame_transfer.h').split('static int fixture_frame(void) {')[1].split('    char jpeg_sha')[0].replace('    unsigned char *encoded = NULL;','').replace('    unsigned long bytes = 0;','')+'}')
    mock=mock[:mock.index('int __wrap_clock_gettime')] + mock[mock.index('int __wrap_open'):]
    mock=mock.replace('b->length=8;b->m.offset=8*b->index','if(!encoded) generate();b->length=bytes;b->m.offset=0').replace('b->bytesused=8','b->bytesused=bytes')
    start=mock.index('assert(fd==71&&l==8)');end=mock.index('int __wrap_poll',start)
    mock=mock[:start]+'(void)off;assert(fd==71 && l==bytes);return encoded;}\nint __wrap_munmap(void *a,size_t n){assert(a==encoded && n==bytes);return 0;}\n'+mock[end:]
    mock=mock.replace('mono+=1000000000/rate.parm.capture.timeperframe.denominator;', 'usleep(33000);struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);mono=t.tv_sec*1000000000LL+t.tv_nsec;')
    (directory/'mock.c').write_text(mock)
    policy=named('policy.py')
    start=policy.index("    payload = sys.stdin.buffer.read")
    end=policy.index("\n\nif __name__",start)
    body=policy[start:end].replace('    received =','    if not payload: return\n    received =').replace("    return dict(event='policy_prediction'", "    yield dict(sample=index+1, event='policy_prediction'")
    policy=policy[:start]+'    for index in range(8):\n'+textwrap.indent(body,'    ')+policy[end:]
    policy=policy.replace('        print(json.dumps(main(mode), allow_nan=False), file=result, flush=True)','        for prediction in main(mode):\n            print(json.dumps(prediction, allow_nan=False), file=result, flush=True)')
    (directory/'policy.py').write_text(policy)
    (directory/'scan.py').write_text(named('scan.py').replace('stationary_shadow_014','stationary_stream_021'))
    for stem, mounted in [('scan','scan.py'),('policy','policy.py')]:
        script=source('EXP_SHADOW_014/'+stem+'.sh')
        script=replace_one(script,'here=$(cd -- "$(dirname -- "$0")" && pwd -P)', 'here="$EXP021_HOME"')
        script=replace_one(script,'src=$here/'+mounted, 'src=$EXP021_STAGE/'+mounted)
        (directory/(stem+'.sh')).write_text(script)
