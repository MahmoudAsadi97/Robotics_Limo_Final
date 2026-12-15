"""Validate the existing camera-only boundary before compiling the descriptor-only probe."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

p=argparse.ArgumentParser();p.add_argument('mode', choices=['fixture','capture-approved']);p.add_argument('profile', choices=['vga30','vga15','qvga30']);args=p.parse_args()
original=Path('/original.py')
if hashlib.sha256(original.read_bytes()).hexdigest()!='787c5233002461b0d73171ecc3d9c494823bd2c82124aa194edcfefdba2c644d':
    raise ValueError('camera isolation guard changed')
live=args.mode=='capture-approved';runpy.run_path(str(original))['check_isolation'](live)
print(json.dumps(dict(isolation='verified',mode=args.mode,camera_visible=Path('/dev/video0').exists())),file=sys.stderr,flush=True)
cmd=['cc','-std=gnu11','-Wall','-Wextra','-Werror','-O1','/stream.c','-o','/tmp/stream']
if not live:
    cmd+=['/mock.c']+['-Wl,--wrap='+k for k in ('open','close','ioctl','mmap','munmap','poll','clock_gettime')]
subprocess.run(cmd,check=True)
if live: os.execv('/tmp/stream',['/tmp/stream',args.profile])
for case,expected in [('nominal',0),('one_buffer',0),('wrong_mode',1)]:
    out=subprocess.run(['/tmp/stream',args.profile],env=dict(os.environ,MOCK=case),capture_output=True,timeout=1)
    rows=[json.loads(line) for line in out.stdout.splitlines()];buffers=[r for r in rows if r['event']=='buffer'];end=rows[-1]
    if out.returncode!=expected or end['event']!='closed':raise ValueError(case)
    if case=='nominal' and (len(buffers)<40 or not all(r['sequence']==i and r['payload_candidate'] for i,r in enumerate(buffers))):raise ValueError(case)
    if case=='one_buffer' and len(buffers)!=1:raise ValueError(case)
    if case=='wrong_mode' and (buffers or end['reason']!='negotiation_mismatch'):raise ValueError(case)
    print(json.dumps(dict(case=case,profile=args.profile,observed=len(buffers),exit=out.returncode,close=end['reason'],passed=True)))
