#!/usr/bin/env python3
"""Score a finished study and write the publishable summary (numbers and one plot, no camera images).

    python3 simulation/summarize_study.py ~/sim-work/study-01 simulation/results/study-01
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]
LABELS = ('pretrained', 'finetuned', 'finetuned-fp16')


def p95(values):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]


def describe(values):
    return dict(n=len(values), mean=round(statistics.mean(values), 3), p95=round(p95(values), 3)) if values else None


def control(study, trials):
    """Same scenes, another object named. Does the choice of object follow the words or the scene?"""
    scenes = json.loads((study / 'control' / 'scenes.json').read_text())
    out, rows = {}, []
    for label in ('pretrained', 'finetuned'):
        original = {r['scene']['id']: r for r in trials[label]}
        counts = Counter()
        for scene in scenes:
            path = study / 'control' / f"{scene['id']}.{label}.json"
            if not path.exists():
                counts['missing'] += 1
                continue
            r, first = json.loads(path.read_text()), original[scene['id'][:-len('-swap')]]
            got = r['first_object']
            kind = ('named object' if got == scene['target'] else 'object named in the main study'
                    if got == scene['original_target'] else 'no object' if got == 'NONE' else 'third object')
            counts[kind] += 1
            success = r['end_reason'] == 'stop' and got == scene['target'] and not r['collision']
            counts['navigation success'] += success
            # correct under both sentences in the same scene: cannot be had by ignoring the words
            both = first['first_object'] == scene['original_target'] and got == scene['target']
            counts['right object under both instructions'] += both
            counts['same object under both instructions'] += first['first_object'] == got != 'NONE'
            counts['collisions'] += r['collision']
            rows.append(dict(scene=scene['id'], config=label, named=scene['target'], main_study_target=scene['original_target'],
                             first_object=got, end_reason=r['end_reason'], success=success, elapsed_s=r['elapsed_s']))
        out[label] = dict(scenes=len(scenes), **counts)
    return out, rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('study', type=Path)
    ap.add_argument('out', type=Path)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    score = json.loads(subprocess.check_output([sys.executable, str(REPO / 'testing/evaluation/score_approaches.py'),
                                                str(a.study / 'observations.csv'), '--plan', str(a.study / 'plan.json')],
                                               universal_newlines=True))
    (a.out / 'score.json').write_text(json.dumps(score, indent=1) + '\n')
    for name in ('plan.json', 'observations.csv'):
        shutil.copy(str(a.study / name), str(a.out / name))
    trials = {label: [json.loads(p.read_text()) for p in sorted((a.study / 'trials').glob(f'*.{label}.json'))] for label in LABELS}
    summary = {}
    for label, runs in trials.items():
        infer = [x for r in runs for x in r['infer_ms']]
        trip = [x for r in runs for x in r['round_trip_ms']]
        ticks = sum(r['bridge']['ticks'] for r in runs)
        seconds = sum(r['bridge']['duration_s'] for r in runs)
        good = [r for r in runs if r['end_reason'] == 'stop' and r['first_object'] == r['scene']['target'] and not r['collision']
                and r['elapsed_s'] <= r['scene']['time_limit_s']]
        reasons = Counter()
        for r in runs:
            reasons.update(r['bridge']['reasons'])
        summary[label] = dict(
            trials=len(runs), end_reasons=dict(Counter(r['end_reason'] for r in runs)),
            bridge_outcomes=dict(Counter(r['bridge_outcome'] for r in runs)),
            success_by_target={t: '%d/%d' % (sum(r['scene']['target'] == t for r in good), sum(r['scene']['target'] == t for r in runs))
                               for t in sorted({r['scene']['target'] for r in runs})},
            time_to_target_s=describe([r['elapsed_s'] for r in good]),
            inference_ms=describe(infer), round_trip_ms=describe(trip), control_hz=round(ticks / seconds, 2) if seconds else None,
            gpu_peak_mb=round(max(r['gpu_peak_mb'] or 0 for r in runs), 1) if runs else None,
            decision_reasons=dict(reasons), real_time_factor=describe([r['real_time_factor'] for r in runs]),
            lowest_real_time_factor=min((r['real_time_factor'] for r in runs), default=None))
    (a.out / 'summary.json').write_text(json.dumps(summary, indent=1) + '\n')
    plot(trials, a.out / 'trajectories.png')
    if (a.study / 'control' / 'scenes.json').exists():
        counts, rows = control(a.study, trials)
        (a.out / 'instruction_control.json').write_text(json.dumps(dict(counts=counts, trials=rows), indent=1) + '\n')
        print('instruction control', json.dumps(counts, indent=1))
    for label in LABELS:
        s, c = summary[label], score['by_config'][label]
        print(label, 'selection', c['target_selection'], 'success', c['navigation_success'], 'collision', c['collision_rate'],
              'interventions', c['interventions_per_trial'], s['end_reasons'], s['success_by_target'], s['inference_ms'], s['control_hz'])
    print(json.dumps(score['paired_comparisons'], indent=1))


def plot(trials, path):
    """Every path, drawn from the start pose: x ahead, y left, target marked."""
    import math
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 3, figsize=(13, 5), sharex=True, sharey=True)
    for ax, label in zip(axes, LABELS):
        won = 0
        for r in trials[label]:
            x0, y0, a0 = r['scene']['robot']
            def local(x, y):
                dx, dy = x - x0, y - y0
                return dx * math.cos(a0) + dy * math.sin(a0), -dx * math.sin(a0) + dy * math.cos(a0)
            ok = r['end_reason'] == 'stop' and r['first_object'] == r['scene']['target']
            won += ok
            points = [local(p[1], p[2]) for p in r['path']]
            ax.plot([-q[1] for q in points], [q[0] for q in points], color='#2a6fbb' if ok else '#d1495b',
                    linestyle='-' if ok else '--', linewidth=1.2, alpha=0.8)
            gx, gy = local(*r['scene']['objects'][r['scene']['target']][:2])
            ax.plot(-gy, gx, marker='o' if ok else 'x', color='#2a6fbb' if ok else '#d1495b', markersize=5)
        ax.set_title('%s: %d of %d reached the named object' % (label, won, len(trials[label])), fontsize=10)
        ax.set_xlabel('sideways from start (m), right is +')
        ax.grid(alpha=0.25)
        ax.set_aspect('equal')
    axes[0].set_ylabel('ahead of start (m)')
    fig.suptitle('Simulated trials. Solid blue: success, marker = target. Dashed red: failure, x = target', fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(str(path), dpi=110)


if __name__ == '__main__':
    main()
