"""Verify the frozen eight-second, camera-only isolation before running the native producer."""
import os
from pathlib import Path
import runpy
import subprocess
import sys

live = sys.argv[1] == 'capture-approved'
runpy.run_path('/original.py')['check_isolation'](live)
command = ['cc', '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror', '/src/stream.c', '-o', '/tmp/stream']
if not live:
    command += ['/src/mock.c'] + ['-Wl,--wrap='+func for func in ('open','close','ioctl','mmap','munmap','poll')]
    os.environ['MOCK'] = 'nominal'
subprocess.run(command + ['-ljpeg','-lcrypto'], check=True)
os.execv('/tmp/stream', ['/tmp/stream','vga30'])
