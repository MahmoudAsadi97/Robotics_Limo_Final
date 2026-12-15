"""Cross-check a completed stationary run against its saved, pixel-free evidence."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from evaluate import GATE, evaluate


def read(d, file):
    return json.loads((d/file).read_text())


def verify(d):
    pre, post = [read(d,k+'.json') for k in ('precheck','postcheck')]
    result, scan, bundle, decision = [read(d,k+'.json') for k in ('completion','scan','bundle','decision')]
    receipt = read(d,'transfer.json')
    camera, action = bundle['camera'], bundle['inference']
    reference = evaluate(**bundle)
    archived=d/'source-at-run'/'evaluate.py'
    if archived.exists():
        pins=read(d,'local-sources.json')
        source=archived.read_bytes()
        assert hashlib.sha256(source).hexdigest()==pins['PROJECT_RECOVERY/experiments/EXP_SHADOW_014/evaluate.py']
        namespace={'__file__':str(Path(__file__).with_name('evaluate.py')), '__name__':'archived_shadow_evaluation'}
        exec(compile(source,str(archived),'exec'),namespace)
        assert namespace['evaluate'](**bundle)==decision
    assert pre['passed'] and post['passed'] and pre['boot_id'] == post['boot_id']
    assert result['completed'] and result['component_exits'] == {'policy':0,'scan':0,'camera':0}
    assert camera['origin']=='v4l2_dequeue' and camera['experiment']==action['experiment']=='EXP_SHADOW_014'
    assert camera['mode']==action['mode']=='capture-approved'
    assert camera['rgb_bytes']==receipt['bytes']==921600
    assert receipt['independent_rgb_sha256']==action['input_rgb_sha256']==camera['rgb8_sha256']
    assert scan['passed'] and scan['physical_scan_passed'] and len(scan['rows'])==result['total_scans']
    assert len(action['actions'])==24 and all(len(p)==2 and all(math.isfinite(x) for x in p) for p in action['actions'])
    rows=bundle['scan']['rows']
    assert len(rows)==result['snapshot_scans'] and len(rows)<=len(scan['rows'])
    for row, original in zip(rows, scan['rows']):
        assert row['receipt_ns'] <= row['host_delivery_monotonic_ns'] <= bundle['decision_monotonic_ns']
        assert original=={k:v for k,v in row.items() if k!='host_delivery_monotonic_ns'}
    assert reference['policy']['frame_bound_policy_valid'] and reference['publications']==0
    assert reference['report_decision']=='stop' and reference['evaluated_m_s']==reference['evaluated_rad_s']==0.
    # The first revision did not emit this additional provenance bit.
    if 'matching_experiment_and_mode' not in decision['policy']:
        assert reference['policy'].pop('matching_experiment_and_mode') is True
    assert reference==decision
    before=action['policy_started_monotonic_ns']
    after=action['policy_finished_monotonic_ns']
    timestamp=camera['v4l2_timestamp_ns']
    soa=decision['nearest_source_pair']
    source_ms=soa['scan_minus_camera_source_midpoint_ns']/1e6 if soa else None
    scan_age=[x/1e6 for x in soa['scan_age_at_decision_bounds_ns']] if soa else None
    # Exercise the existing project gate with the recorded values and the actual unknown
    # authority/stop state. This is a read-only replay on top of the live diagnostic.
    offset=reference['clock_bridge']['offset_mid_ns']
    chosen=rows[soa['row_index']] if soa else None
    gate=GATE['ReplayGate'](GATE['Limits'](**reference['thresholds']))
    stopped=gate.evaluate(now_ns=bundle['decision_monotonic_ns']+offset,
          camera_ns=timestamp+offset, policy_ns=timestamp+offset, scan=chosen, prompt=action['prompt'],
          candidates=None, actions=action['actions'], exclusive_source=None, emergency_stop=None)
    assert stopped['decision']=='stop' and stopped['evaluated_m_s']==stopped['evaluated_rad_s']==0.
    return dict(directory=d.name,total_scans=len(scan['rows']),available_scans=len(rows),replay_gate=stopped,
                camera_sequence=camera['v4l2_sequence'],camera_dequeue_age_ms=(camera['receipt_monotonic_before_ns']-timestamp)/1e6,
                inference_ms=(after-before)/1e6,frame_age_at_decision_ms=(bundle['decision_monotonic_ns']-timestamp)/1e6,
                scan_minus_frame_ms=source_ms,scan_age_at_decision_ms=scan_age,
                time_limits_met=decision['numeric_time_checks_passed'],vetoes=reference['vetoes'],
                output_pairs=len(action['actions']),publications=reference['publications'],
                decision_sha256=hashlib.sha256((d/'decision.json').read_bytes()).hexdigest())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('attempt',type=Path,nargs='+')
    print(json.dumps([verify(p) for p in parser.parse_args().attempt],indent=2))
