# Synthetic terminal action retention

A conversion-only experiment on 11 December 2026 tested whether an observed stop remains accessible to the action head. Three independent synthetic MCAP files each contained 26 images, one constant instruction and periodic expert commands over 8.325 s. Image intervals were 333 ms and expert intervals were 83.25 ms. Four terminal image stamps on each trajectory had explicit zero linear and angular commands. Each group used a separate solid-color image. Neither those pixels nor those artificial commands represent a physical approach.

| Conversion mode | Retained image windows | Observed action pairs | Windows with an actual first-step zero command |
| --- | ---: | ---: | ---: |
| Full 24 pairs, format 1 | 9 | 216 | 0 |
| Observed prefixes, format 2 | 78 | 1,044 | 12 |

Both modes convert identical bags with the same three-way group assignment. The nine complete windows include some terminal zeroes in their later steps. They omit all 12 **first-step** zero examples. Format 2 adds the terminal images with their measured first commands. A separate unit fixture with four frames yielded lengths 4, 3, 2 and 1, including two recorded first-step zeroes. A discontinuity test placed fresh labels on both sides of a gap larger than the allowed age. The first segment's prefix ended before the gap even though both 333 ms grid ticks had fresh samples. These checks measure label retention; they do not measure learned stopping error or physical stopping distance.

Use a new private directory and the Python environment with Pillow and `mcap-ros2-support` specified in [dependencies](../DEPENDENCIES.md). From the repository root, the following prints the counts and creates two synthetic, reproducible dataset variants. The fixture includes a constant image within each trajectory, so held-out action errors from a training smoke test can only validate pipeline plumbing. Keep this data separate from real demonstrations.

```bash
export TAIL_FIXTURE_ROOT="$(mktemp -d)"
PYTHONPATH="code/demonstrations${PYTHONPATH:+:$PYTHONPATH}" python3 - <<'PY'
import csv
import json
import os
from pathlib import Path
from prepare import prepare
from test_prepare import TOPICS, write_fixture

root = Path(os.environ['TAIL_FIXTURE_ROOT'])
with (root / 'index.csv').open('x', newline='') as stream:
    index = csv.writer(stream)
    index.writerow(('trajectory_id', 'group_id', 'bag', 'instruction'))
    for i, color in enumerate(('red', 'green', 'blue')):
        name = f'tail{i}'
        prompt = 'Approach the cup.'
        bag = root / (name + '.mcap')
        write_fixture(bag, color, prompt, last_step=26, stop_from=22, commands_per_step=4)
        index.writerow((name, f'group{i}', bag.name, prompt))
for mode in ('full', 'masked'):
    out = root / mode
    manifest = prepare(root / 'index.csv', out, TOPICS, 100, 42, 'synthetic', masked_tails=mode == 'masked')
    rows = [window for trajectory in manifest['trajectories']
            for window in json.loads((out / trajectory['trajectory_id'] / 'windows.json').read_text())]
    print(mode, len(rows), sum(len(row['actions']) for row in rows),
          sum(row['actions'][0] == [0, 0] for row in rows))
PY
```

This session's private copy resides in `/home/student/.local/share/limo-synthetic-tail.lr773cfz`. The full manifest SHA-256 is `e9f9da952ad1581c6f3e22d4205ce5de9cc542920cd6cce7641a1192f6c3250e`. The observed-prefix manifest SHA-256 is `758770d52b51c5db453681c6f43c32668e8a078450cccbe41f40bf03ed2f8b90`. Use the sampling counts to check a regenerated fixture and record its actual artifact hashes and runtime versions.

A subsequent [two-epoch CPU training rehearsal](../experiments/EXP_MASKED_TRAIN_001/procedure.md) exercised the masked loss, validation-based checkpoint selection, independent held-out reload and per-step/stop-label statistics for this fixture.
