"""Rebind a copy of the stock sensor parameters to the fixture's exact ROS node."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys

fixture = runpy.run_path('/fixture.py')
fixture['inspect_isolation']()
if os.environ['LIMO_FIXTURE_PROFILE'] == 'scoped':
    from ament_index_python.packages import get_package_share_directory
    import yaml
    path = Path(get_package_share_directory('limo_bringup'), 'param', 'ydlidar.yaml')
    old = yaml.safe_load(path.read_text())
    if len(old) != 1:
        raise ValueError(f'Unexpected top-level parameter keys: {list(old)}')
    key, contents = next(iter(old.items()))
    if contents['ros__parameters']['baudrate'] != 115200 or contents['ros__parameters']['port'] != '/dev/ydlidar':
        raise ValueError('Stock YAML no longer matches study')
    qualified = '/stationary_fixture/ydlidar_ros2_driver_node'
    prefix = Path('/tmp/lidar_parameter_overlay')
    resource = prefix/'share/ament_index/resource_index/packages/limo_bringup'
    resource.parent.mkdir(parents=True)
    resource.touch()
    target = prefix/'share/limo_bringup/param/ydlidar.yaml'
    target.parent.mkdir(parents=True)
    target.write_text(yaml.safe_dump({qualified: contents}))
    os.environ['AMENT_PREFIX_PATH'] = str(prefix) + ':' + os.environ['AMENT_PREFIX_PATH']
    print(json.dumps(dict(source=str(path), original_key=key, effective_key=qualified,
                          original_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                          scoped_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                          design='re-key all installed original parameter values in a private tmpfs')),
          file=sys.stderr)
fixture['main']()
