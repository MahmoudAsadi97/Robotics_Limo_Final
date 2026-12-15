"""Freeze a three-configuration, paired visible-object trial plan and blank outcome sheet."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re

ROLES = ('pretrained', 'fine_tuned', 'edge_optimized')
FIELDS = ('pair_id config expected_object first_object elapsed_s time_limit_s collision '
          'takeover interventions travelled_m end_reason').split()
PLAN_FIELDS = FIELDS + ['plan_sha256', 'condition_id', 'arrival_radius_m', 'checkpoint_sha256', 'deployment_sha256', 'attempted']
OUTCOMES = ['first_object', 'elapsed_s', 'collision', 'takeover', 'interventions', 'travelled_m', 'end_reason']


def canonical_hash(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', value) is not None


def text_value(value):
    return isinstance(value, str) and bool(value) and value == value.strip() and value.isprintable()


def finite_number(value):
    return type(value) in (float, int) and math.isfinite(value)


def create(design, seed):
    if type(seed) is not int or not isinstance(design, dict) or set(design) != {'conditions', 'configurations'}:
        raise ValueError('supply conditions, configurations and an integer seed')
    configs = design['configurations']
    if not isinstance(configs, dict) or set(configs) != set(ROLES):
        raise ValueError('three configurations required: ' + ', '.join(ROLES))
    names = []
    for role in ROLES:
        c = configs[role]
        if not isinstance(c, dict) or set(c) != {'id', 'runtime', 'precision', 'checkpoint_sha256', 'deployment_sha256'}:
            raise ValueError('incomplete configuration identity for ' + role)
        if not identifier(c['id']) or c['id'] in names or not all(text_value(c[k]) for k in ('runtime', 'precision')):
            raise ValueError('invalid or duplicate configuration identity')
        for k in ('checkpoint_sha256', 'deployment_sha256'):
            if not isinstance(c[k], str) or not re.fullmatch('[a-f0-9]{64}', c[k]):
                raise ValueError('expected lowercase SHA-256 for ' + k)
        if role != 'edge_optimized' and c['precision'].upper() != 'FP32':
            raise ValueError('pretrained and fine-tuned references must use FP32')
        names.append(c['id'])
    pre, tuned, edge = [configs[k] for k in ROLES]
    if pre['checkpoint_sha256'] == tuned['checkpoint_sha256'] or edge['checkpoint_sha256'] != tuned['checkpoint_sha256']:
        raise ValueError('optimized deployment must use the fine-tuned source checkpoint, distinct from pretrained')
    if tuned['deployment_sha256'] == edge['deployment_sha256']:
        raise ValueError('identify the optimized deployment with its own artifact or configuration digest')

    by_id, blocks = {}, []
    conditions = design['conditions']
    if not isinstance(conditions, list) or not conditions:
        raise ValueError('declare at least one held-out condition')
    for c in conditions:
        if not isinstance(c, dict) or set(c) != {
            'id', 'layout', 'start_frame', 'start_pose', 'prompt', 'target', 'radius_m', 'time_limit_s', 'repeats'
        }:
            raise ValueError('incomplete condition declaration')
        if not identifier(c['id']) or c['id'] in by_id:
            raise ValueError('invalid or duplicate condition ID')
        if not all(text_value(c[k]) for k in ('layout', 'start_frame', 'prompt', 'target')) or c['target'] == 'NONE':
            raise ValueError('supply a layout, coordinate frame, prompt and actual target instance')
        pose = c['start_pose']
        if not isinstance(pose, list) or len(pose) != 3 or not all(finite_number(v) for v in pose):
            raise ValueError('start_pose must be finite [x_m, y_m, yaw_rad]')
        if not all(finite_number(c[k]) and c[k] > 0 for k in ('radius_m', 'time_limit_s')):
            raise ValueError('require positive finite radius and time limit')
        if type(c['repeats']) is not int or c['repeats'] < 1:
            raise ValueError('repeats must be a positive integer')
        by_id[c['id']] = c
        blocks.extend((c['id'], repeat) for repeat in range(1, c['repeats'] + 1))

    if len({c['radius_m'] for c in conditions}) != 1:
        raise ValueError('use one arrival radius for a pooled study')

    # Hash ordering makes the sequence independent of input row order and Python RNG versions.
    blocks.sort(key=lambda block: canonical_hash([seed, 'block', *block]))
    schedule = []
    for i, (condition, repeat) in enumerate(blocks):
        within = i % 6
        if within == 0:
            cycle = i // 6
            basis = sorted(names, key=lambda n: canonical_hash([seed, cycle, 'basis', n]))
            orders = []
            for direction, base in enumerate((basis, basis[::-1])):
                rows = [base[j:] + base[:j] for j in range(3)]
                orders.extend(sorted(rows, key=lambda r: canonical_hash([seed, cycle, direction, r])))
        pair = '{}__r{}'.format(condition, repeat)
        for position, config in enumerate(orders[within], start=1):
            schedule.append(dict(pair_id=pair, condition_id=condition, repeat=repeat, config=config, position=position))
    return dict(format_version=1, seed=seed, design=design, design_sha256=canonical_hash(design), schedule=schedule)


def read_plan(path):
    plan = json.loads(path.read_text())
    if plan != create(plan['design'], plan['seed']):
        raise ValueError('plan is inconsistent with its frozen design, schedule or seed')
    return plan


def planned_rows(plan):
    conditions = {c['id']: c for c in plan['design']['conditions']}
    configs = {c['id']: c for c in plan['design']['configurations'].values()}
    plan_sha = canonical_hash(plan)
    for scheduled in plan['schedule']:
        c, model = conditions[scheduled['condition_id']], configs[scheduled['config']]
        yield dict(plan_sha256=plan_sha, pair_id=scheduled['pair_id'], config=model['id'], expected_object=c['target'],
                   time_limit_s=c['time_limit_s'], arrival_radius_m=c['radius_m'], condition_id=c['id'],
                   checkpoint_sha256=model['checkpoint_sha256'], deployment_sha256=model['deployment_sha256'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('design', type=Path)
    parser.add_argument('plan', type=Path)
    parser.add_argument('sheet', type=Path)
    parser.add_argument('--seed', type=int, required=True)
    args = parser.parse_args()
    try:
        if args.plan.resolve() == args.sheet.resolve() or args.plan.exists() or args.sheet.exists():
            raise ValueError('plan and sheet require distinct new destinations')
        plan = create(json.loads(args.design.read_text()), args.seed)
        with args.plan.open('x') as out:
            json.dump(plan, out, indent=2, allow_nan=False)
            out.write('\n')
        with args.sheet.open('x', newline='') as out:
            writer = csv.DictWriter(out, PLAN_FIELDS)
            writer.writeheader()
            writer.writerows(planned_rows(plan))
    except (ValueError, KeyError, OSError, csv.Error) as exc:
        parser.exit(2, 'Plan error: {}\n'.format(exc))
