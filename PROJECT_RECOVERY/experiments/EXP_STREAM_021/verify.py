"""Recalculate the ordered decisions, pairing and cadence from one completed 021 record."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

from source import evaluate


def verify(attempt):
    def read(name):
        return json.loads((attempt/name).read_bytes())
    summary=read('completion.json')
    assert summary['completed'] and not any(summary['exits'].values())
    if summary['mode']=='capture-approved':
        assert read('precheck.json')['passed'] and read('postcheck.json')['passed']
    raw_scan=read('scan.json')
    times=read('delivery.json')
    assert len(times)==len(raw_scan['rows'])==summary['scans']
    assert all(a<b for a,b in zip(times,times[1:]))
    rows=[dict(row,host_delivery_monotonic_ns=t) for row,t in zip(raw_scan['rows'],times)]
    packets=[json.loads(line) for line in (attempt/'camera.stderr').read_text().splitlines() if line.startswith('{')]
    buffers=[record for record in packets if record['event']=='buffer']
    assert packets[-1]['ok'] and packets[-1]['buffers_read']==len(buffers)
    selected=[r for r in buffers if r['reason']=='selected']
    outputs=[]
    for number,path in enumerate(sorted(attempt.glob('sample-*.json')),1):
        item=json.loads(path.read_bytes())
        c,p=item['camera'],item['inference']
        native=selected[number-1]
        assert item['sample']==number==p['sample']==c['sample']
        assert c['rgb8_sha256']==p['input_rgb_sha256']==item['transfer_sha256']
        assert native['sequence']==c['v4l2_sequence'] and native['source_ns']==c['v4l2_timestamp_ns']
        assert native['flags']==c['v4l2_flags'] and native['receive_ns']==c['receipt_monotonic_before_ns']
        assert len(p['actions'])==24 and all(len(pair)==2 and all(map(math.isfinite,pair)) for pair in p['actions'])
        for trial in item['evaluations']:
            now=trial['decision_monotonic_ns']
            causal=[row for row in rows if row['host_delivery_monotonic_ns']<=now]
            assert len(causal)==trial['available_scan_rows']
            d=evaluate(camera=c,inference=p,scan={'rows':causal},
                       clock_samples=item['clock_samples'][:trial['clock_sample_count']],decision_monotonic_ns=now)
            assert d['vetoes']==trial['vetoes'] and d['numeric_time_checks_passed']==trial['numeric_time_checks_passed']
        assert d==item['decision'] and d['policy']['frame_bound_policy_valid']
        assert d['report_decision']=='stop' and d['publications']==0 and d['evaluated_m_s']==d['evaluated_rad_s']==0
        pair=d['nearest_source_pair']
        outputs.append(dict(sample=number,sequence=c['v4l2_sequence'],camera_sha256=c['rgb8_sha256'],
              source_ns=c['v4l2_timestamp_ns'],decision_ns=now,available_scans=len(causal),
              timely=d['numeric_time_checks_passed'],timely_on_receipt=item['evaluations'][0]['numeric_time_checks_passed'],
              frame_age_ms=(now-c['v4l2_timestamp_ns'])/1e6,
              scan_age_bounds_ms=[x/1e6 for x in pair['scan_age_at_decision_bounds_ns']] if pair else None,
              scan_minus_frame_ms=pair['scan_minus_camera_source_midpoint_ns']/1e6 if pair else None,
              inference_ms=(p['policy_finished_monotonic_ns']-p['policy_started_monotonic_ns'])/1e6,
              vetoes=d['vetoes']))
    n=len(outputs)
    assert n==len(selected)==summary['decisions']
    assert len(outputs)>1 and sum(r['timely'] for r in outputs)==summary['timely_decisions']
    span=(outputs[-1]['decision_ns']-outputs[0]['decision_ns'])/1e9
    detector=read('detector.json')
    third=outputs[2]
    assert detector['sample']==3 and detector['result']['input_rgb_sha256']==third['camera_sha256']
    assert (detector['received_monotonic_ns']-third['source_ns'])/1e6==detector['age_on_host_ms']
    return dict(attempt=attempt.name,mode=summary['mode'],buffers=len(buffers),
                selection_counts=Counter(r['reason'] for r in buffers),accepted_scans=len(rows),
                decisions=outputs,decision_span_s=span,interval_rate_hz=(n-1)/span,
                sample3_detector_age_ms=detector['age_on_host_ms'],
                sample3_detector_after_decision_ms=(detector['received_monotonic_ns']-third['decision_ns'])/1e6,
                detector_chairs_at_050=detector['result']['output']['counts']['0.50'],
                command_publications=summary['publications'])

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('attempt',type=Path)
    print(json.dumps(verify(parser.parse_args().attempt),indent=2,allow_nan=False))
