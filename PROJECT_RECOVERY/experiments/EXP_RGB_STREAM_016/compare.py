"""Summarize previously closed runs. Only recorded JSON metadata is read."""
import json
from pathlib import Path
import statistics

HERE=Path(__file__).resolve().parent
rows=[]
for attempt in sorted(HERE.glob('live-*')):
    if not (attempt/'summary.json').is_file():
        continue
    summary=json.loads((attempt/'summary.json').read_text())
    trace=[json.loads(line) for line in (attempt/'stream.jsonl').read_text().splitlines()]
    start=next(r for r in trace if r['event']=='stream')
    frames=[r for r in trace if r['event']=='buffer']
    reports=[]
    for frame in frames:
        flags=frame['flags']
        is_soe=(flags & 0xe000)==0x2000 and (flags & 0x70000)==0x10000
        age=(frame['receive_monotonic_ns']-frame['timestamp_ns'])/1e6 if is_soe and frame['timestamp_ns']>0 else None
        reports.append(dict(sequence=frame['sequence'],age_ms=age,
                            kernel_error=bool(flags & 0x40),terminal_jpeg_markers=frame['jpeg_markers_ok']))
    fresh=[r for r in reports if not r['kernel_error'] and r['age_ms'] is not None and 0<=r['age_ms']<=70]
    passed = (summary['cleanup']['ok'] and summary['visible_device_release'] and len(fresh)>=2
              and len({r['sequence'] for r in fresh})==len(fresh))
    rows.append(dict(attempt=attempt.name,profile=summary['profile'],multiple_fresh_soe_buffers=passed,
                     finite_age_frames=len([r for r in reports if r['age_ms'] is not None]),
                     age_le_70ms=len(fresh),terminal_marker_and_age_le_70ms=sum(r['terminal_jpeg_markers'] for r in fresh),
                     receive_hz=summary['receive_hz'],median_age_ms=summary['source_age_ms']['median'],
                     first_source_age_ms=reports[0]['age_ms'] if reports else None,
                     second_receipt_from_streamon_return_ms=(frames[1]['receive_monotonic_ns']-start['ready_monotonic_ns'])/1e6 if len(frames)>1 else None,
                     usb_alternates=summary['alternate_settings'],urb_counter_delta=summary['urb_last']-summary['urb_first'],
                     buffers=reports))
print(json.dumps(dict(context='stationary metadata only; 70 ms is the existing 014 selection threshold',profiles=rows),indent=2,allow_nan=False))
