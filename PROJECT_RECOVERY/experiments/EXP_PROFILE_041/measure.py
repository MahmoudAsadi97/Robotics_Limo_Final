"""Summarize local stationary logs without exporting imagery or timestamps of individual frames."""
import json
from pathlib import Path
import statistics
import sys

log = Path(sys.argv[1]).read_text(errors='replace')
folder = Path(sys.argv[2])
model,*frames = map(json.loads,(folder/'detections.jsonl').read_text().splitlines())
ages = [f['frame_age_at_result_ms'] for f in frames]
exports = [json.loads(line[line.index('{'):])['totals'] for line in log.splitlines()
           if '"exported_sensor_samples"' in line]
print(json.dumps(dict(model=model, frames=len(frames),
                      median_age_ms=statistics.median(ages), over_250ms=sum(a>250 for a in ages),
                      frames_with_candidate=sum(bool(f['candidates']) for f in frames),
                      score_031_by_prompt={q:sum(any(r["query"]==q and r["score"]>=.31 for r in f["rows"]) for f in frames) for q in frames[0]["prompts"][:2]},
                      last_periodic_totals=exports[-1], checksum_errors=log.count('Checksum error'),
                      release=json.loads((folder/'release.json').read_text())['passed'],
                      errors=json.loads((folder/'end.json').read_text())['errors']),indent=2))
