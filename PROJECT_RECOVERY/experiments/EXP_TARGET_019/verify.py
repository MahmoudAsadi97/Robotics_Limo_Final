"""Recompute the evidence cross-checks from saved logs without any device access."""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
read=lambda p: json.loads(p.read_text())


def verify(run):
    result = read(run/'result.json')
    detector, policy = (read(run/name) for name in ('detector.json','policy.json'))
    rows=[]
    for line in (run/'camera.stderr').read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    camera, = [r for r in rows if isinstance(r,dict) and 'rgb8_sha256' in r]
    timing, = [r for r in rows if isinstance(r,dict) and r.get('event')=='camera_timing']
    assert result['passed'] and camera == result['camera'] and timing == result['time_source']
    assert camera['rgb8_sha256']==detector['input_rgb_sha256']==policy['input_rgb_sha256']==result['rgb_sha256']
    assert camera['rgb_bytes']==640*480*3 and len(policy['actions'])==24
    assert policy['checkpoint_sha256']=='654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48'
    assert detector['model_sha256']=='43449de95b7c7ccf81203966c61f482c57e9c3e40982603af84bd728e08be5bc'
    assert detector['output']['class_id']==56 and detector['output']['primary_threshold']==0.50
    for threshold, count in result['class_counts'].items():
        assert sum(b['score']>=float(threshold) for b in detector['output']['boxes_at_or_above_020'])==count
    for event, value in result['event_monotonic_ns'].items():
        assert (value-timing['v4l2_timestamp_ns'])/1e6==result['source_to_event_ms'][event]
    for path, digest in read(run/'source-sha256.json').items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest
    if result['mode']=='capture-approved':
        assert read(run/'precheck.json')['passed'] and read(run/'postcheck.json')['passed']
        assert read(HERE/'physical-attempt.json')['run']==run.name and timing['origin']=='v4l2_dequeue'
        assert (HERE/'fixture/source-sha256.json').read_bytes()==(run/'source-sha256.json').read_bytes()
    print(run.name, 'verified')


if __name__=='__main__':
    for name in sys.argv[1:]:
        verify(HERE/name)
