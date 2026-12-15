"""Keep a local terminal-presence lease for a supervised, interactive Docker client."""
from mission_stop import PREFIX, CAP
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import tempfile
import time


def main():
    if not os.isatty(0):
        raise SystemExit('Physical run requires an attached terminal')
    poll = select.poll()
    poll.register(0,select.POLLHUP|select.POLLERR|select.POLLNVAL)
    with tempfile.TemporaryDirectory(prefix=PREFIX) as folder:
        lease=Path(folder,'heartbeat')
        lease.touch()
        Path(folder,CAP).write_text("80")
        argv=[a.replace('{supervisor_dir}',folder) for a in sys.argv[1:]]
        child=subprocess.Popen(argv)
        def interrupt(signum,frame):
            raise KeyboardInterrupt
        for signum in (signal.SIGHUP,signal.SIGTERM): signal.signal(signum,interrupt)
        try:
            while child.poll() is None:
                if poll.poll(0) or os.tcgetpgrp(0)!=os.getpgrp():
                    raise RuntimeError('operator terminal disconnected or backgrounded')
                os.utime(lease,None)
                time.sleep(.1)
            return child.returncode
        finally:
            lease.unlink(missing_ok=True)
            if child.poll() is None:
                try: child.wait(timeout=4)
                except subprocess.TimeoutExpired: child.terminate()


if __name__=='__main__':
    sys.exit(main())
