"""Synthetic designs and outcomes exercise planning/scoring without creating physical trials."""

import copy
import csv
import json
from pathlib import Path
import tempfile
import unittest
from collections import Counter

from score_approaches import report
from trial_planner import create, planned_rows, PLAN_FIELDS, read_plan


def design():
    conditions = [dict(id='fixture-A', layout='fixture-layout-A', start_frame='map', start_pose=[0, 0, 0],
                       prompt='Approach the cup.', target='fixture-cup', radius_m=.3, time_limit_s=30, repeats=4),
                  dict(id='fixture-B', layout='fixture-layout-B', start_frame='map', start_pose=[1, 0, 1],
                       prompt='Approach the bottle.', target='fixture-bottle', radius_m=.3, time_limit_s=20, repeats=3)]
    configs = {role: dict(id='fixture-' + role, runtime='fixture', precision='FP16' if i == 2 else 'FP32',
                          checkpoint_sha256=('0' if i == 0 else '1') * 64, deployment_sha256=str(i + 2) * 64)
               for i, role in enumerate(('pretrained', 'fine_tuned', 'edge_optimized'))}
    return dict(conditions=conditions, configurations=configs)


class PlanTests(unittest.TestCase):
    def test_seeded_block_design_and_counterbalance(self):
        scheduled = create(design(), 17)['schedule']
        self.assertEqual(len(scheduled), 21)
        reverse = design()
        reverse['conditions'].reverse()
        self.assertEqual(scheduled, create(reverse, 17)['schedule'])
        self.assertNotEqual(scheduled, create(reverse, 29)['schedule'])
        first_six = [tuple(x['config'] for x in scheduled[i:i+3]) for i in range(0, 18, 3)]
        self.assertEqual(len(set(first_six)), 6)
        for position in range(3):
            column = Counter(row['config'] for row in scheduled[position::3])
            self.assertLessEqual(max(column.values()) - min(column.values()), 1)
        for i in range(0, 21, 3):
            self.assertEqual(len({r['pair_id'] for r in scheduled[i:i+3]}), 1)

    def test_invalid_identity_condition_and_edited_schedule(self):
        d = design()
        d['configurations']['edge_optimized']['checkpoint_sha256'] = 'f' * 64
        with self.assertRaisesRegex(ValueError, 'fine-tuned source'):
            create(d, 1)
        for key, value in [('start_pose', [0, 1]), ('radius_m', 0), ('repeats', True)]:
            d = design()
            d['conditions'][0][key] = value
            with self.assertRaises(ValueError):
                create(d, 1)
        d = design()
        d['conditions'][0]['radius_m'] = .5
        with self.assertRaisesRegex(ValueError, 'one arrival radius'):
            create(d, 1)
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'plan.json'
            p = create(design(), 17)
            p['schedule'].reverse()
            path.write_text(json.dumps(p))
            with self.assertRaisesRegex(ValueError, 'inconsistent'):
                read_plan(path)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'schedule.json'
        self.sheet = Path(temporary.name) / 'observations.csv'
        p = create(design(), 17)
        self.path.write_text(json.dumps(p))
        self.records = list(planned_rows(p))

    def result(self, rows):
        with self.sheet.open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=PLAN_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        return report(self.sheet, self.path)

    def test_no_phantom_attempts_and_missing_distinct_from_unknown_outcome(self):
        result = self.result(self.records)
        self.assertEqual(result['runs'], [])
        self.assertEqual(result['plan_coverage']['missing'], 21)
        self.assertTrue(all(c['navigation_success']['rate'] is None for c in result['by_config'].values()))
        known, unknown = self.records[0:2]
        known.update(attempted='1', first_object=known['expected_object'], elapsed_s=3,
                     collision=0, takeover=0, interventions=0, end_reason='stop')
        unknown.update(attempted='1')
        result = self.result(self.records[:-1])
        self.assertEqual(result['plan_coverage']['attempted'], 2)
        self.assertEqual(result['plan_coverage']['missing'], 19)
        self.assertEqual(Counter(r['status'] for r in result['plan_coverage']['missing_trials']),
                         {'unattempted': 18, 'unreported': 1})
        self.assertEqual(result['by_config'][known['config']]['navigation_success']['rate'], 1.0)
        self.assertEqual(result['by_config'][unknown['config']]['navigation_success']['observed'], 0)
        self.assertEqual(result['by_config'][unknown['config']]['navigation_success']['missing'], 1)

    def test_reject_out_of_plan_or_inconsistent_records(self):
        for key, value in [('pair_id', 'other'), ('config', 'other'), ('condition_id', 'wrong'),
                           ('time_limit_s', 99), ('arrival_radius_m', .5), ('checkpoint_sha256', 'a'*64),
                           ('plan_sha256', 'a'*64), ('first_object', 'NONE')]:
            rows = copy.deepcopy(self.records)
            rows[0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.result(rows)
        with self.assertRaisesRegex(ValueError, 'unique'):
            self.result([self.records[0], self.records[0]])
