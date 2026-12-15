"""Publish a host-visible readiness marker on the first accepted stationary LiDAR scan."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys

OBSERVER_DIGEST = '6e504bdaebb4ff8d9262f7c1fd9cf10f2e6e5472b6822e1c1593f495bba3b923'
NAMESPACE = '/stationary_shadow_014'
TOPIC = NAMESPACE + '/scan'


def emit(label, payload):
    line = (label + ' ' + json.dumps(payload, separators=(',', ':'), allow_nan=False) + '\n').encode()
    view = memoryview(line)
    while view:
        view = view[os.write(2, view):]


def report_first(validate):
    def receive(shared, msg, node, result, state):
        previous = len(result['rows'])
        validate(shared, msg, node, result, state)
        if result['mode'] != 'capture-approved' or state['reason'] or len(result['rows']) == previous:
            return
        row = result['rows'][-1]
        if previous == 0:
            marker = {k: row[k] for k in ('stamp_ns', 'ros_now_ns', 'receipt_ns')}
            result['first_accepted_scan'] = marker
            emit('EXP_SHADOW_014_SCAN_READY', marker)
        emit('EXP_SHADOW_014_SCAN_ROW', row)
    return receive


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('fixture', 'capture-approved'))
    mode = parser.parse_args().mode
    result = dict(experiment_id='EXP_SHADOW_014', stream='scan', mode=mode, passed=False,
                  fixture_passed=None, physical_scan_passed=None, reason='startup_failure', rows=[],
                  begin_receipt_ns=None, end_receipt_ns=None, health=None, topic=TOPIC,
                  qos='sensor_data', clock='CLOCK_MONOTONIC', acquisition_window='[first valid receipt, +5s)',
                  graph=dict(nodes=[], topics={}, scan_publishers=[], unresolved_scan_publisher_snapshots=0),
                  range_units='metres', beam_angle_rad='angle_min + index * angle_increment (header frame)',
                  invalid_range_value=None, observer_009_sha256=OBSERVER_DIGEST)
    try:
        path = Path('/scan_observer_009.py')
        if hashlib.sha256(path.read_bytes()).hexdigest() != OBSERVER_DIGEST:
            raise ValueError('reviewed per-beam scanner observer has changed')
        beams = runpy.run_path(str(path))
        module = beams['observer']()
        module.NAMESPACE = NAMESPACE
        module.FQN = NAMESPACE + '/' + module.DRIVER
        module.TOPIC = TOPIC
        module.validate_profile_scan = report_first(module.validate_profile_scan)
        result['range_code_legend'] = beams['RANGE_CODES']
        module.run(mode, result)
    except Exception as exc:
        result.update(passed=False, error=type(exc).__name__ + ': ' + str(exc))
    print(json.dumps(result, allow_nan=False), flush=True)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
