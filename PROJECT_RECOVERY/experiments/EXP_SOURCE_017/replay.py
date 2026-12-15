"""Offline replay of a real rejected source and fabricated favorable/negative controls."""
import copy
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SHADOW = HERE.parent / 'EXP_SHADOW_014'
sys.path.insert(0, str(ROOT / 'code/edge_deploy'))
sys.path.insert(0, str(SHADOW))
from lelan_stamped_source import bind_intent
from stamped_scan_interlock import StampedScanInterlock, ZERO
from test_evaluate import bundle as timing_fixture

COLD = SHADOW / 'live-20261211T120913Z-f3dsuns4/bundle.json'


def controls():
    sample = timing_fixture()
    sample['camera'].update(origin='generated_fixture', mode='fixture')
    sample['inference'].update(mode='fixture', actions=[[.25, 0.]] * 24)
    now = sample['decision_monotonic_ns']
    sample['clock_samples'][-1] = {k:v-1000 for k,v in sample['clock_samples'][-1].items()}
    target = dict(rgb_sha256=sample['camera']['rgb8_sha256'], candidates=[dict(name='chair')])
    authority = dict(checked_monotonic_ns=now, exclusive_source=True, emergency_stop=False)
    context = dict(now_monotonic_ns=now, target=target, authority=authority, expected_mode='fixture')
    return sample, context


def stamp(sec_ns):
    return SimpleNamespace(sec=sec_ns // 10**9, nanosec=sec_ns % 10**9)


def replay_015(sample, context, bound):
    proposal = bound['intent']
    original = proposal['original_v4l2_monotonic_ns']
    snap = sample['clock_samples'][0]
    offset = snap['realtime_ns'] - (snap['mono_before_ns'] + snap['mono_after_ns']) // 2
    c = lambda t: dict(ros_now_ns=t+offset, monotonic_ns=t)
    row = sample['scan']['rows'][0]
    scan = SimpleNamespace(header=SimpleNamespace(stamp=stamp(row['stamp_ns']), frame_id=row['frame_id']),
            ranges=row['ranges_m'], **{k: row[k] for k in ('angle_min','angle_max','angle_increment','range_min','range_max')})
    g = StampedScanInterlock(); received = row['receipt_ns']
    assert g.on_scan(scan, **c(received)); assert g.rearm(**c(received+1))
    now = context['now_monotonic_ns']; token = proposal['stamp_ns']
    allowed = g.offer(token, proposal['components'], **c(now))
    assert allowed is not None
    filtered = g.filtered(token, (.04, 0., 0., 0., 0., 0.), **c(now+1))
    assert filtered[0] == .04
    # Repeat with rearm strictly after source but before handoff. A send-time or
    # inference-finish stamp could cross this boundary and incorrectly look new.
    after = StampedScanInterlock(); assert after.on_scan(scan, **c(received))
    rearm_time = original + 70_000_000
    assert after.rearm(**c(rearm_time))
    old = after.offer(token, proposal['components'], **c(now))
    assert old is None
    return dict(first_arm_ros_ns=c(received+1)['ros_now_ns'], generated_source_ros_stamp_ns=token,
                delayed_arm_ros_ns=c(rearm_time)['ros_now_ns'], handoff_ros_ns=c(now)['ros_now_ns'],
                observed_source_stamp_crossed_later_arm=token > c(rearm_time)['ros_now_ns'], source_offer=allowed,
                synthetic_monitor_response=filtered, delayed_offer=old, delayed_stop_vector=ZERO)


def main():
    cold = json.loads(COLD.read_bytes())
    rejected = bind_intent(cold, now_monotonic_ns=cold['decision_monotonic_ns'])
    assert rejected['intent'] is None and 'observation_expired_or_future_at_handoff' in rejected['vetoes']
    assert 'target_unverified' in rejected['vetoes'] and 'drive_source_authority_unverified' in rejected['vetoes']
    sample, context = controls()
    accepted = bind_intent(sample, **context)
    assert not accepted['vetoes'] and accepted['intent']['components'][0] == .10
    assert accepted['intent']['stamp_ns'] == accepted['source_ros_bounds_ns'][0]
    integration = replay_015(sample, context, accepted)
    negatives = []

    def reject(name, expected, modify_sample=None, modify_context=None):
        data, state = copy.deepcopy(sample), copy.deepcopy(context)
        if modify_sample:
            modify_sample(data)
        if modify_context:
            modify_context(state)
        result = bind_intent(data, **state)
        assert result['intent'] is None and expected in result['vetoes'], (name,result)
        negatives.append(dict(case=name, matched_veto=expected))

    reject('unknown_v4l2_clock','invalid_camera_source_clock',lambda d:d['camera'].update(timestamp_clock='unknown'))
    reject('clock_step','clock_bridge_uncertain',lambda d:d['clock_samples'][0].update(realtime_ns=d['clock_samples'][0]['realtime_ns']+10**9))
    reject('frame_digest_mismatch','policy_frame_or_timing_unverified',lambda d:d['inference'].update(input_rgb_sha256='0'*64))
    reject('wrong_checkpoint','policy_frame_or_timing_unverified',lambda d:d['inference'].update(checkpoint_sha256='0'*64))
    reject('delayed_sender','observation_expired_or_future_at_handoff',modify_context=lambda c:c.update(now_monotonic_ns=c['now_monotonic_ns']+150_000_000))
    reject('wrong_target_frame','target_unverified',modify_context=lambda c:c['target'].update(rgb_sha256='b'*64))
    reject('absent_target','target_missing',modify_context=lambda c:c['target'].update(candidates=[]))
    reject('ambiguous_target','target_ambiguous',modify_context=lambda c:c['target']['candidates'].append(dict(name='chair')))
    reject('absent_authority','drive_source_authority_unverified',modify_context=lambda c:c.update(authority=None))
    reject('stale_authority','authority_snapshot_missing_stale_or_future',modify_context=lambda c:c['authority'].update(checked_monotonic_ns=1))
    reject('active_estop','emergency_stop_active_or_unknown',modify_context=lambda c:c['authority'].update(emergency_stop=True))
    reject('turn_blind_area','turn_sweep_unobserved',lambda d:d['inference'].update(actions=[[.1,.1]] * 24))
    reject('fixture_provenance_cannot_enter_physical_mode','wrong_mode_or_regressed_handoff_clock',modify_context=lambda c:c.update(expected_mode='capture-approved'))
    paths = [Path(__file__).resolve(), ROOT/'code/edge_deploy/lelan_stamped_source.py',ROOT/'code/edge_deploy/stamped_scan_interlock.py',
             ROOT/'code/edge_deploy/scan_interlock.py',ROOT/'testing/replay/replay_gate.py',SHADOW/'evaluate.py',SHADOW/'test_evaluate.py',
             ROOT/'PROJECT_RECOVERY/config/safety.example.json',COLD]
    out = dict(experiment='EXP_SOURCE_017', mode='file_only', passed=True, dds_publications=0,
               inputs={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
               actual_014_cold=rejected, synthetic_positive=accepted, synthetic_015_integration=integration, negative_controls=negatives)
    print(json.dumps(out,indent=2,allow_nan=False))


if __name__ == '__main__':
    main()
