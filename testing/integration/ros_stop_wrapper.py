"""Handle normal Ctrl+C in the two vendor entry points that leave it uncaught."""
from pathlib import Path
import runpy
import sys

if __name__ == '__main__':
    sys.argv.pop(0)
    script=Path(sys.argv[0])
    if script.parent!=Path('/course/install/limo_safety/lib/limo_safety') or script.name not in (
            'cmd_vel_watchdog','intervention_logger'):
        raise ValueError('Unexpected ROS executable '+str(script))
    try:
        runpy.run_path(str(script),run_name='__main__')
    except KeyboardInterrupt:
        print(script.name+' stopped by interrupt',flush=True)
