#!/usr/bin/env python3
"""Record indexed beam ranges with the verified classroom scanner and bounded observer."""
import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys

BASE_HASH = '07e80c75cb269c35296be6cc45af1c5edf5b8b95110cbf8050918662425b89af'
NAMESPACE = '/stationary_scan_009'
TOPIC = NAMESPACE + '/scan'
RANGE_CODES = {'v': 'finite_in_range', 'n': 'nan', '+': 'positive_infinity', '-': 'negative_infinity',
               'l': 'finite_below_minimum', 'h': 'finite_above_maximum', 'u': 'invalid_declared_range_limits'}


def indexed_ranges(msg):
    values = []
    codes = []
    valid_limits = math.isfinite(msg.range_min) and math.isfinite(msg.range_max) and 0 <= msg.range_min < msg.range_max
    for distance in msg.ranges:
        if math.isnan(distance):
            code = 'n'
        elif distance == math.inf:
            code = '+'
        elif distance == -math.inf:
            code = '-'
        elif not valid_limits:
            code = 'u'
        elif distance < msg.range_min:
            code = 'l'
        elif distance > msg.range_max:
            code = 'h'
        else:
            code = 'v'
        codes.append(code)
        values.append(float(distance) if code == 'v' else None)
    return values, ''.join(codes)


def record_ranges(validate_scan):
    def receive(shared, msg, node, result, state):
        previous_count = len(result['rows'])
        validate_scan(shared, msg, node, result, state)
        if len(result['rows']) == previous_count:
            return  # Includes samples at or after the half-open observation window.
        row = result['rows'][-1]
        row['ranges_m'], row['range_codes'] = indexed_ranges(msg)
        row['time_increment_s'] = msg.time_increment if math.isfinite(msg.time_increment) else None
        row['scan_time_s'] = msg.scan_time if math.isfinite(msg.scan_time) else None
        if not state['reason'] and (len(row['ranges_m']) != row['beams']
                                    or row['range_codes'].count('v') != row['in_range']):
            state['reason'] = 'per_beam_record_inconsistent'
    return receive


def observer():
    source = Path('/scan_observer_008.py')
    if hashlib.sha256(source.read_bytes()).hexdigest() != BASE_HASH:
        raise ValueError('unexpected classroom scanner observer hash')
    spec = importlib.util.spec_from_file_location('classroom_scanner', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.NAMESPACE = NAMESPACE
    module.FQN = NAMESPACE + '/' + module.DRIVER
    module.TOPIC = TOPIC
    module.validate_profile_scan = record_ranges(module.validate_profile_scan)
    return module


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('fixture', 'capture-approved'))
    mode = parser.parse_args().mode
    result = dict(experiment_id='EXP_SCAN_009', mode=mode, passed=False, fixture_passed=None,
                  physical_scan_passed=None, reason='startup_failure', rows=[], begin_receipt_ns=None,
                  end_receipt_ns=None, health=None, topic=TOPIC, qos='sensor_data',
                  graph=dict(nodes=[], topics={}, scan_publishers=[], unresolved_scan_publisher_snapshots=0),
                  clock='CLOCK_MONOTONIC', acquisition_window='[first valid receipt, +5s)',
                  observer_008_sha256=BASE_HASH, range_code_legend=RANGE_CODES,
                  beam_angle_rad='angle_min + index * angle_increment (header frame)',
                  range_units='metres', invalid_range_value=None)
    try:
        observer().run(mode, result)
    except Exception as error:
        result.update(passed=False, error=type(error).__name__ + ': ' + str(error))
    print(json.dumps(result, allow_nan=False), flush=True)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
