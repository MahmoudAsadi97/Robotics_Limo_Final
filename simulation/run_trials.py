#!/usr/bin/env python3
"""Freeze and run the three-configuration comparison in simulation. Run on the host, simulation up.

    python3 simulation/run_trials.py plan ~/sim-work/trials.json --finetuned ~/sim-work/run-01/finetune/best.pth \
        --study ~/sim-work/study-01
    python3 simulation/run_trials.py run --study ~/sim-work/study-01     # resumable
    python3 simulation/run_trials.py control --study ~/sim-work/study-01 # same scenes, other object named

`plan` writes design.json, plan.json and an empty sheet with testing/evaluation/trial_planner.py BEFORE any
trial. `run` fills observations.csv, which testing/evaluation/score_approaches.py --plan scores.

One policy server fits in memory at a time, so trials run in blocks of 8 scenes: all three
configurations on the same 8 scenes, in an order that rotates from block to block.
"""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'testing' / 'evaluation'))
import trial_planner  # noqa: E402
from collect_demos import ENV  # noqa: E402

ASSETS = Path(os.environ.get('EDGE_ASSETS', str(Path.home() / 'limo-edge-artifacts.vaDkd2GH')))
IMAGE = 'dustynv/nanoowl:r35.4.1'
CONFIGS = [('pretrained', 'pretrained', 'fp32'), ('fine_tuned', 'finetuned', 'fp32'),
           ('edge_optimized', 'finetuned-fp16', 'amp-fp16')]
BLOCK = 8


def sha(path):
    digest = hashlib.sha256()
    with open(str(path), 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def plan(args):
    args.study.mkdir(parents=True)
    scenes = json.loads(args.scenes.read_text())
    image = subprocess.check_output(['docker', 'image', 'inspect', IMAGE, '--format', '{{.Id}}'],
                                    universal_newlines=True).strip()
    weights = dict(pretrained=ASSETS / 'lelan_finetuned.pth', finetuned=args.finetuned.resolve())
    digests = {k: sha(v) for k, v in weights.items()}
    files = ['code/vla_drive/policy_server.py', 'code/vla_drive/governor.py', 'code/vla_drive/vla_node.py',
             'code/edge_benchmark/lelan_baseline.py', 'PROJECT_RECOVERY/config/safety.example.json',
             'simulation/sim_trials.py', 'simulation/models/limo_pro/model.sdf', 'simulation/worlds/approach_arena.sdf']
    configurations, deployments = {}, {}
    for role, label, precision in CONFIGS:
        which = 'pretrained' if label == 'pretrained' else 'finetuned'
        manifest = dict(image=image, precision=precision, checkpoint_sha256=digests[which],
                        files={f: sha(REPO / f) for f in files})
        deployments[label] = dict(manifest, weights=str(weights[which]))
        configurations[role] = dict(id=label, runtime='PyTorch ' + IMAGE, precision='FP32' if precision == 'fp32' else 'AMP-FP16',
                                    checkpoint_sha256=digests[which], deployment_sha256=trial_planner.canonical_hash(manifest))
    conditions = [dict(id=s['id'], layout=json.dumps(s['objects'], sort_keys=True), start_frame='world',
                       start_pose=s['robot'], prompt=s['prompt'], target=s['target'], radius_m=s['radius_m'],
                       time_limit_s=s['time_limit_s'], repeats=1) for s in scenes]
    for name, data in (('scenes.json', scenes), ('deployments.json', deployments),
                       ('design.json', dict(conditions=conditions, configurations=configurations))):
        (args.study / name).write_text(json.dumps(data, indent=1) + '\n')
    subprocess.check_call([sys.executable, str(REPO / 'testing/evaluation/trial_planner.py'), str(args.study / 'design.json'),
                           str(args.study / 'plan.json'), str(args.study / 'sheet.csv'), '--seed', '42'])
    print('frozen:', trial_planner.canonical_hash(trial_planner.read_plan(args.study / 'plan.json')))


def stop_server():
    names = subprocess.check_output(['docker', 'ps', '--format', '{{.Names}}'], universal_newlines=True).split()
    for name in names:
        if name.startswith('vla-policy-'):
            subprocess.call(['docker', 'kill', name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)


def start_server(deployment, sockets, log):
    stop_server()
    path = sockets / 'policy.sock'
    if path.exists():
        path.unlink()
    weights = os.path.relpath(deployment['weights'], str(ASSETS.resolve()))
    env = dict(os.environ, ARTIFACTS=str(ASSETS), WEIGHTS=weights, CHECKPOINT_SHA256=deployment['checkpoint_sha256'],
               PRECISION=deployment['precision'], SOCKET_DIR=str(sockets))
    with log.open('w') as out:
        server = subprocess.Popen(['bash', str(REPO / 'code/vla_drive/run_policy_server.sh')], env=env, stdout=out,
                                  stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    for _ in range(90):
        if 'policy server ready' in log.read_text():
            return
        if server.poll() is not None:
            break
        time.sleep(2)
    raise SystemExit('policy server did not start:\n' + log.read_text()[-800:])


def run(args):
    study = args.study.resolve()
    frozen = trial_planner.read_plan(study / 'plan.json')
    deployments = json.loads((study / 'deployments.json').read_text())
    for label, d in deployments.items():     # what runs must still be what was frozen
        for name, digest in d['files'].items():
            if sha(REPO / name) != digest:
                raise SystemExit(f'{name} changed since the plan was frozen')
    scenes = {s['id']: s for s in json.loads((study / 'scenes.json').read_text())}
    order = []
    for row in frozen['schedule']:
        if row['condition_id'] not in order:
            order.append(row['condition_id'])
    results, sockets = study / 'trials', study / 'sock'
    results.mkdir(exist_ok=True)
    sockets.mkdir(exist_ok=True)
    labels = [c[1] for c in CONFIGS]
    for b in range(0, len(order), BLOCK):
        ids, turn = order[b:b + BLOCK], (b // BLOCK) % 3
        for label in labels[turn:] + labels[:turn]:
            if all((results / f'{i}.{label}.json').exists() for i in ids):
                continue
            start_server(deployments[label], sockets, study / f'server-{label}.log')
            (results / 'block.json').write_text(json.dumps([scenes[i] for i in ids]))
            code = subprocess.call(['bash', str(REPO / 'code/run_in_stack.sh'), 'simulation/sim_trials.py',
                                    '/out/block.json', '/out', label],
                                   env=dict(ENV, OUT=str(results), SOCKET_DIR=str(sockets)), stdin=subprocess.DEVNULL)
            stop_server()
            if code:
                raise SystemExit('block stopped early; run the same command again to continue')
    sheet(study, frozen)


def control(args):
    """Instruction control: the study's scenes with a distractor named, for the two FP32 models."""
    from scenarios import swapped
    study = args.study.resolve()
    deployments = json.loads((study / 'deployments.json').read_text())
    scenes = swapped(json.loads((study / 'scenes.json').read_text()))
    out, sockets = study / 'control', study / 'sock'
    out.mkdir(exist_ok=True)
    (out / 'scenes.json').write_text(json.dumps(scenes, indent=1) + '\n')
    for b in range(0, len(scenes), BLOCK):
        block = scenes[b:b + BLOCK]
        for label in ('pretrained', 'finetuned')[::1 if (b // BLOCK) % 2 == 0 else -1]:
            if all((out / f"{s['id']}.{label}.json").exists() for s in block):
                continue
            start_server(deployments[label], sockets, study / f'server-{label}.log')
            (out / 'block.json').write_text(json.dumps(block))
            code = subprocess.call(['bash', str(REPO / 'code/run_in_stack.sh'), 'simulation/sim_trials.py',
                                    '/out/block.json', '/out', label],
                                   env=dict(ENV, OUT=str(out), SOCKET_DIR=str(sockets)), stdin=subprocess.DEVNULL)
            stop_server()
            if code:
                raise SystemExit('block stopped early; run the same command again to continue')


def sheet(study, frozen):
    with (study / 'observations.csv').open('w', newline='') as out:
        writer = csv.DictWriter(out, trial_planner.PLAN_FIELDS)
        writer.writeheader()
        for row in trial_planner.planned_rows(frozen):
            path = study / 'trials' / f"{row['condition_id']}.{row['config']}.json"
            if path.exists():
                r = json.loads(path.read_text())
                row.update(attempted=1, first_object=r['first_object'], elapsed_s=r['elapsed_s'],
                           collision=int(r['collision']), takeover=0, interventions=r['interventions'],
                           travelled_m=r['travelled_m'], end_reason=r['end_reason'])
            writer.writerow(row)
    print('wrote', study / 'observations.csv')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd')
    a = sub.add_parser('plan')
    a.add_argument('scenes', type=Path)
    a.add_argument('--finetuned', type=Path, required=True)
    a.add_argument('--study', type=Path, required=True)
    a = sub.add_parser('run')
    a.add_argument('--study', type=Path, required=True)
    a = sub.add_parser('control')
    a.add_argument('--study', type=Path, required=True)
    args = p.parse_args()
    if not args.cmd:
        p.error('plan, run or control')
    dict(plan=plan, run=run, control=control)[args.cmd](args)
