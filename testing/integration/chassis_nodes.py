"""Common ROS process definitions for the supervised course and private driver test."""
from pathlib import Path
import yaml


def commands(port, guard_file):
    if port not in ('ttyTHS0','fixture/tty_replay'):
        raise ValueError('Unreviewed base port')
    params = yaml.safe_load(Path(guard_file).read_text())['cmd_vel_guard']['ros__parameters']
    if params != dict(max_linear=.10,max_angular=.30,timeout=.50,rate=20.):
        raise ValueError('Unexpected course guard profile')
    guard = ['/opt/limo_ws/install/lib/limo_lab/cmd_vel_guard',
             '--ros-args','--params-file',str(guard_file)]
    base = ['/course/install/limo_base/lib/limo_base/limo_base',
            '--ros-args','-p','port_name:='+port,'-p','pub_odom_tf:=true',
            '-p','odom_frame:=odom','-p','base_frame:=base_link',
            '-r','/cmd_vel:=/cmd_vel_safe']
    return guard,base


if __name__ == '__main__':
    # Offline launch inspection only. Never execute the returned commands.
    import os
    guard,base = commands('ttyTHS0','/course/guard.yaml')
    for exe in (guard[0],base[0],'/course/install/limo_mapping/lib/limo_mapping/gyro_odom'):
        if not os.access(exe,os.X_OK):
            raise RuntimeError('Missing course executable '+exe)
    print('Inspected /cmd_vel -> cmd_vel_guard -> /cmd_vel_safe -> limo_base, odom TF enabled')
