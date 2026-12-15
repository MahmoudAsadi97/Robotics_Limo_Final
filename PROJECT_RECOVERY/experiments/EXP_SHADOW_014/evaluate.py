"""Report-only evaluation of one frame, its actual action horizon and timely delivered scans."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / 'PROJECT_RECOVERY/config/safety.example.json'
REPLAY = ROOT / 'testing/replay/replay_gate.py'
GATE = runpy.run_path(str(REPLAY))
NS = 1_000_000_000
CAMERA_TICK_NS = 1000  # timeval from V4L2, integer microseconds
CHECKPOINT = '654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48'
ENGINE = 'a96727c4667b6ec8c1fc2c0f84d75ed788def1e5e6bb90e19ca1a282fe1d91d0'
TEXT = '020b4a47d81ed869a183ef3b78c382da3d894fcb18da5cd4477f05223a60cafa'


def timestamp(value):
    return type(value) is int and value > 0


def digest(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def bridge(samples):
    """Observed envelope of realtime-minus-monotonic; intervals include sampling latency and drift."""
    lows, highs = [], []
    for sample in samples:
        if not isinstance(sample, dict):
            return None
        a, t, b = [sample.get(k) for k in ('mono_before_ns', 'realtime_ns', 'mono_after_ns')]
        if not all(timestamp(v) for v in (a, t, b)) or a > b:
            return None
        lows.append(t - b)
        highs.append(t - a)
    if len(samples) < 2:
        return None
    low, high = min(lows), max(highs)
    return dict(sample_count=len(samples), offset_min_ns=low, offset_max_ns=high,
                observed_half_width_ns=(high - low + 1) // 2, offset_mid_ns=(low + high) // 2,
                first_sample_mono_ns=min(s['mono_before_ns'] for s in samples),
                last_sample_mono_ns=max(s['mono_after_ns'] for s in samples))


def camera_clock(camera):
    flags = camera.get('v4l2_flags')
    source = camera.get('v4l2_timestamp_ns')
    pre = camera.get('receipt_monotonic_before_ns')
    post = camera.get('receipt_monotonic_after_ns')
    real = camera.get('receipt_unix_ns')
    clock = camera.get('timestamp_clock')
    kind = camera.get('timestamp_source')
    available = all(timestamp(v) for v in (pre, post, real)) and pre <= post
    expected_source = {0: 'eof', 0x10000: 'soe'}.get(flags & 0x70000) if type(flags) is int else None
    mapped = (available and type(flags) is int and flags & 0xe000 == 0x2000 and clock == 'monotonic'
              and kind in ('eof', 'soe') and kind == expected_source and timestamp(source) and source <= pre)
    return available, mapped


def scan_snapshot(scan, decision, offset):
    eligible, rejected, future = [], 0, 0
    for index, row in enumerate(scan.get('rows', [])):
        if not isinstance(row, dict):
            rejected += 1
            continue
        src, rec, now, delivered = [row.get(k) for k in ('stamp_ns', 'receipt_ns', 'ros_now_ns', 'host_delivery_monotonic_ns')]
        if not all(timestamp(v) for v in (src, rec, now, delivered)) or rec > delivered or src > now:
            rejected += 1
            continue
        if delivered > decision:
            future += 1
            continue
        if offset and not (rec + offset['offset_min_ns'] - CAMERA_TICK_NS <= now
                           <= delivered + offset['offset_max_ns'] + CAMERA_TICK_NS):
            rejected += 1
            continue
        eligible.append((index, row))
    if any(b['stamp_ns'] <= a['stamp_ns'] or b['receipt_ns'] <= a['receipt_ns']
           for (_, a), (_, b) in zip(eligible, eligible[1:])):
        return [], rejected + len(eligible), future
    return eligible, rejected, future


def scan_details(entry):
    i, row = entry
    return dict(row_index=i, stamp_ns=row['stamp_ns'], receipt_ns=row['receipt_ns'],
                callback_ros_now_ns=row['ros_now_ns'], host_delivery_monotonic_ns=row['host_delivery_monotonic_ns'],
                frame_id=row.get('frame_id'), time_increment_s=row.get('time_increment_s'), scan_time_s=row.get('scan_time_s'))


def action_sector(row, inference, limits):
    actions = inference.get('actions')
    valid = (isinstance(actions, list) and len(actions) == 24 and inference.get('units') == ['m/s', 'rad/s']
             and all(isinstance(p, list) and len(p) == 2 and all(GATE['number'](v) for v in p) for p in actions))
    report = dict(horizon_valid=valid, first_pair=actions[0] if valid else None)
    if row is not None and valid:
        v, w = actions[0]
        turning = w != 0
        for key, rotate in [('straight_front_sector', False), ('requested_action_sector', turning)]:
            nearest, fault = GATE['sector'](row, limits, rotate)
            report[key] = dict(nearest_valid_range_m=nearest, reason=fault, sweep='full_circle' if rotate else 'front')
        report['reverse_unsupported'] = v < 0
    return report


def evaluate(camera, scan, inference, *, clock_samples, decision_monotonic_ns):
    """Use a snapshot of rows delivered by the true decision instant. Publish no commands."""
    if not timestamp(decision_monotonic_ns):
        raise ValueError('decision_monotonic_ns must be the recorded post-inference decision time')
    decision = decision_monotonic_ns
    config = json.loads(CONFIG.read_text())
    limits = GATE['Limits'](**config)
    age_limit, skew_limit = int(limits.max_age_s * NS), int(limits.max_rgb_scan_skew_s * NS)
    receipt_valid, source_valid = camera_clock(camera)
    samples = list(clock_samples)
    cpre, cpost = camera.get('receipt_monotonic_before_ns'), camera.get('receipt_monotonic_after_ns')
    if receipt_valid:
        samples.append(dict(mono_before_ns=cpre, mono_after_ns=cpost, realtime_ns=camera['receipt_unix_ns']))
    clock = bridge(samples)
    if clock:
        clock['usable'] = clock['offset_max_ns'] - clock['offset_min_ns'] <= skew_limit
        if source_valid and camera['v4l2_timestamp_ns'] < clock['first_sample_mono_ns']:
            clock['usable'] = False
    candidates, rejected, after = scan_snapshot(scan, decision, clock if clock and clock['usable'] else None)
    source, receipt = None, None
    front_row = None
    camera_time = camera.get('v4l2_timestamp_ns')
    if receipt_valid and candidates:
        near = min(candidates, key=lambda ir: abs((cpre+cpost)//2 - ir[1]['receipt_ns']))
        rns = near[1]['receipt_ns']
        receipt = dict(**scan_details(near), scan_minus_camera_receipt_bounds_ns=[rns - cpost, rns - cpre],
                       within_skew_limit=max(abs(rns-cpre), abs(rns-cpost)) <= skew_limit)
    provenance = (camera.get('origin') == 'v4l2_dequeue' and camera.get('mode') == 'capture-approved')
    if source_valid and clock and clock['usable'] and candidates:
        ol, oh, om = clock['offset_min_ns'], clock['offset_max_ns'], clock['offset_mid_ns']
        cam_utc = camera_time + om
        near = min(candidates, key=lambda ir: abs(ir[1]['stamp_ns'] - cam_utc))
        front_row = near[1]
        scan_src = front_row['stamp_ns']
        delta = [scan_src - (camera_time + oh + CAMERA_TICK_NS), scan_src - (camera_time + ol - CAMERA_TICK_NS)]
        scan_age = [decision - (scan_src - ol), decision - (scan_src - oh)]
        source = dict(**scan_details(near), camera_source_midpoint_unix_ns=cam_utc,
                      scan_minus_camera_source_bounds_ns=delta, scan_minus_camera_source_midpoint_ns=scan_src-cam_utc,
                      within_skew_limit=max(map(abs, delta)) <= skew_limit, scan_age_at_decision_bounds_ns=scan_age,
                      scan_fresh_at_decision=0 <= scan_age[0] <= scan_age[1] <= age_limit)
    camera_age = decision - camera_time if source_valid else None
    camera_fresh = camera_age is not None and CAMERA_TICK_NS <= camera_age <= age_limit-CAMERA_TICK_NS
    action = action_sector(front_row, inference, limits)
    rgb = camera.get('rgb8_sha256')
    correct_camera_format = (camera.get('width'), camera.get('height'), camera.get('rgb_encoding'), camera.get('rgb_bytes')) == (640, 480, 'RGB8', 921600)
    same_pixels = digest(rgb) and inference.get('input_rgb_sha256') == rgb
    mode = camera.get('mode')
    identity = (camera.get('experiment') == inference.get('experiment') == 'EXP_SHADOW_014'
                and mode == inference.get('mode') and ((mode == 'capture-approved' and provenance)
                or (mode == 'fixture' and camera.get('origin') == 'generated_fixture')))
    correct_model = (inference.get('checkpoint_sha256') == CHECKPOINT and inference.get('engine_sha256') == ENGINE
                     and inference.get('text_sha256') == TEXT and inference.get('input_shape') == [480, 640, 3])
    started, finished = (inference.get(k) for k in ('policy_started_monotonic_ns', 'policy_finished_monotonic_ns'))
    timing_valid = receipt_valid and timestamp(started) and timestamp(finished) and cpost <= started <= finished <= decision
    output_fresh = timing_valid and decision - finished <= age_limit
    binding = identity and same_pixels and correct_camera_format and correct_model and inference.get('prompt') == 'chair' and timing_valid and action['horizon_valid']
    gates = {'invalid_camera_source_clock': not source_valid, 'clock_bridge_uncertain': not clock or not clock['usable'],
             'no_causal_scan': not candidates, 'invalid_scan_timing': rejected > 0,
             'source_pair_unavailable_or_outside_50ms': not source or not source['within_skew_limit'],
             'camera_observation_stale_or_future': not camera_fresh,
             'scan_stale_or_future': not source or not source['scan_fresh_at_decision'],
             'policy_frame_or_timing_unverified': not binding, 'policy_output_stale_or_future': not output_fresh,
             'target_unverified': True,
             'drive_source_authority_unverified': True, 'emergency_stop_state_unknown': True}
    if front_row is not None and action['horizon_valid']:
        requested = action['requested_action_sector']['reason']
        if requested:
            gates[requested] = True
        if action['reverse_unsupported']:
            gates['reverse_unsupported'] = True
    policy = dict(prediction_matches_frame_sha256=same_pixels, expected_model=correct_model, matching_experiment_and_mode=identity,
                  frame_bound_policy_valid=binding, observed_camera_rgb_sha256=rgb, input_rgb_sha256=inference.get('input_rgb_sha256'),
                  policy_observation_source_monotonic_ns=camera_time if same_pixels and source_valid else None,
                  policy_started_monotonic_ns=started, policy_finished_monotonic_ns=finished,
                  output_age_at_decision_ns=decision-finished if timing_valid else None, output_fresh_at_decision=output_fresh,
                  input_age_at_decision_ns=camera_age, input_fresh_at_decision=camera_fresh)
    return dict(experiment='EXP_SHADOW_014', reported_only=True, physical_camera_origin=provenance,
                source_pair_basis='V4L2 buffer timestamp vs. first-ray ROS LaserScan header, using measured host clock offsets',
                receipt_pair_basis='host dequeue clock bracket vs. scanner subscriber monotonic callback',
                clock_uncertainty_scope='observed host clock offsets plus 1 µs V4L2 timestamp granularity; optical exposure and LiDAR hardware timing uncertainty unmeasured',
                thresholds=config, threshold_file_sha256=hashlib.sha256(CONFIG.read_bytes()).hexdigest(),
                decision_monotonic_ns=decision, clock_bridge=clock,
                camera_event=dict(clock=camera.get('timestamp_clock'), timestamp_source=camera.get('timestamp_source'),
                                  v4l2_flags=camera.get('v4l2_flags'), sequence=camera.get('v4l2_sequence'),
                                  source_monotonic_ns=camera_time if source_valid else None,
                                  dq_receipt_monotonic_before_ns=cpre, dq_receipt_monotonic_after_ns=cpost,
                                  dq_receipt_unix_ns=camera.get('receipt_unix_ns')),
                eligible_scan_rows=len(candidates), rejected_scan_rows=rejected, after_decision_rows=after,
                nearest_source_pair=source, nearest_receipt_pair=receipt, policy=policy, action=action,
                source_pair_within_limit=bool(source and source['within_skew_limit']),
                numeric_time_checks_passed=not any(gates[k] for k in ('invalid_camera_source_clock','clock_bridge_uncertain',
                    'no_causal_scan','invalid_scan_timing','source_pair_unavailable_or_outside_50ms',
                    'camera_observation_stale_or_future','scan_stale_or_future')),
                target={'prompt':inference.get('prompt'), 'assessment':'unverified', 'independent_observation':None},
                vetoes=[k for k, active in gates.items() if active], exclusive_drive_source=None, emergency_stop_state=None,
                report_decision='stop', evaluated_m_s=0.0, evaluated_rad_s=0.0, publications=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(**json.loads(args.bundle.read_text())), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
