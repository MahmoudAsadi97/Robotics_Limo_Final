"""Metadata and isolated software-only linkage check. The container receives no devices."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess


HERE = Path(__file__).resolve().parent
IMAGE = 'sha256:75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401'
ASSETS = {
    '/usr/local/lib/libuvc.so.0': ('/uvclib/libuvc.so.0', '1feb5a6f487bb99e67633002b09f36134b3c350631968c2ccccf25b73f8cbbb1'),
    '/usr/local/include/libuvc/libuvc.h': ('/include/libuvc/libuvc.h', '23ba529637f503d1efbde53280abd0f2512d7c333944ae933111653e6217846f'),
    '/usr/local/include/libuvc/libuvc_config.h': ('/include/libuvc/libuvc_config.h', '08275ea42fb10d5e50a93f8286958e0f10e34fe9c49a80ec3b2432fb27a56b3f'),
}


def main():
    if not os.geteuid():
        raise ValueError('run as the nonroot operator')
    video = Path('/sys/class/video4linux/video0').resolve(strict=True)
    usb = next(p for p in video.parents if (p/'idVendor').is_file())
    fields = {k: (usb/k).read_text().strip() for k in ('idVendor','idProduct','product','busnum','devnum','speed')}
    if usb.name != '1-3.2' or (fields['idVendor'], fields['idProduct']) != ('2bc5','0557'):
        raise ValueError('this record is scoped to the known Dabai color interface')
    endpoint = Path('/dev/bus/usb') / f"{int(fields['busnum']):03}" / f"{int(fields['devnum']):03}"
    st = endpoint.stat()
    if not stat.S_ISCHR(st.st_mode):
        raise ValueError('unexpected endpoint file type')
    interfaces = {d.name: (d/'driver').resolve(strict=True).name for d in sorted(usb.glob('*:*'))}
    mounts = ['--mount', f'type=bind,src={HERE}/probe.c,dst=/probe.c,readonly']
    for source, (dest, expected) in ASSETS.items():
        path = Path(source).resolve(strict=True)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError('local library or headers changed: ' + source)
        mounts += ['--mount', f'type=bind,src={path},dst={dest},readonly']
    script = ('set -eu; cc -std=gnu11 -Wall -Wextra -Werror -I/include /probe.c /uvclib/libuvc.so.0 '
              '-lusb-1.0 -ldl -Wl,-rpath,/uvclib -o /tmp/probe; exec /tmp/probe')
    cmd = ['docker','run','--rm','--init','--pull','never','--runtime','runc','--network','none',
           '--ipc','private','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
           '--user', f'{os.geteuid()}:{os.getegid()}', '--pids-limit','32','--memory','180m',
           '--tmpfs','/tmp:rw,exec,nosuid,nodev,size=16m','--ulimit','core=0', *mounts,
           '--entrypoint','/usr/bin/timeout', IMAGE,'-k','1','8','/bin/sh','-c',script]
    fixture = json.loads(subprocess.check_output(cmd, timeout=15))
    print(json.dumps(dict(experiment='EXP_UVC_018', mode='preflight_only', image=IMAGE,
                          host=os.uname().nodename, color_usb=fields, sysfs_port=usb.name,
                          endpoint=str(endpoint), mode_bits=oct(stat.S_IMODE(st.st_mode)),
                          effective_uid=os.geteuid(), endpoint_read=os.access(endpoint, os.R_OK),
                          endpoint_write=os.access(endpoint, os.W_OK), kernel_drivers=interfaces,
                          libraries={s: v[1] for s,v in ASSETS.items()}, fixture=fixture), indent=2))


if __name__ == '__main__':
    main()
