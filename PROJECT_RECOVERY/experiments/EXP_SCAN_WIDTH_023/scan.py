"""Run the pinned per-beam observer with a temporary full-width driver profile."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import yaml


def main(mode):
    source = Path('/scan_observer_009.py')
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != '6e504bdaebb4ff8d9262f7c1fd9cf10f2e6e5472b6822e1c1593f495bba3b923':
        raise ValueError('unexpected beam observer')
    spec = importlib.util.spec_from_file_location('beam_observer', source)
    beams = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(beams)
    module = beams.observer()
    module.NAMESPACE = '/stationary_width_023'
    module.FQN = module.NAMESPACE + '/' + module.DRIVER
    module.TOPIC = module.NAMESPACE + '/scan'
    stock_command = module.driver_command

    def wide_command(folder, result):
        command = stock_command(folder, result)
        profile = Path(command[-1])
        config = result['config']
        params = config['effective_parameters']
        if (params['angle_min'], params['angle_max']) != (-110, 110):
            raise ValueError('unexpected stock field of view')
        params.update(angle_min=-180.0, angle_max=180.0)
        profile.write_text(yaml.safe_dump({module.FQN: {'ros__parameters': params}}))
        config['scoped_sha256'] = hashlib.sha256(profile.read_bytes()).hexdigest()
        return command

    module.driver_command = wide_command
    result = dict(experiment_id='EXP_SCAN_WIDTH_023', mode=mode, passed=False, fixture_passed=None,
                  physical_scan_passed=None, reason='startup_failure', rows=[], begin_receipt_ns=None,
                  end_receipt_ns=None, health=None, topic=module.TOPIC, qos='sensor_data',
                  range_code_legend=beams.RANGE_CODES, graph=dict(nodes=[], topics={},
                  scan_publishers=[], unresolved_scan_publisher_snapshots=0))
    try:
        module.run(mode, result)
    except Exception as exc:
        result.update(passed=False, error=str(exc))
    print(json.dumps(result, allow_nan=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
