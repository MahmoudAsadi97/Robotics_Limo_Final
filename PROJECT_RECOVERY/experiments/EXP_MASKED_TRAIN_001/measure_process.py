"""Run one fixed offline entry in this container and report its peak RSS to stderr."""
import json
import os
import resource
import runpy
import sys
import time

os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[:2])
sys.argv = sys.argv[1:]
start = time.monotonic()
try:
    runpy.run_path(sys.argv[0], run_name='__main__')
finally:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    record = dict(affinity=sorted(os.sched_getaffinity(0)), peak_process_rss_kib=usage.ru_maxrss,
                  user_cpu_s=usage.ru_utime, system_cpu_s=usage.ru_stime, elapsed_s=time.monotonic() - start)
    print(json.dumps(record), file=sys.stderr, flush=True)
