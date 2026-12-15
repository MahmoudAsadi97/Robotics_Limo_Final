from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from export_map import export
from handoff import checked_target, fixture_goal

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / 'PROJECT_RECOVERY/experiments/EXP_INTEGRATION_025'


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((DATA / 'visible.json').read_text())

    def test_hash_and_prompt_binding(self):
        for key in ('prompt', 'input_rgb_sha256'):
            report = deepcopy(self.report)
            report['policy'][key] = 'unrelated'
            with self.assertRaises(ValueError):
                checked_target(report)

    def test_multiple_candidates_are_ambiguous(self):
        self.report['candidates'] *= 2
        with self.assertRaises(ValueError):
            checked_target(self.report)
        self.report['target_status'] = 'target_ambiguous'
        self.assertIsNone(checked_target(self.report))

    def test_color_unverified(self):
        self.report.update(prompt='Approach the blue cup.', target_status='target_unverified')
        self.assertIsNone(checked_target(self.report))

    def test_unsupported_text(self):
        self.report.update(prompt='Patrol the classroom.', target_status='unsupported_instruction')
        self.assertIsNone(checked_target(self.report))

    def test_unevidenced_attribute_and_absent_target(self):
        self.report.update(prompt='go to the cup in front and stop', target_status='target_unverified')
        self.assertIsNone(checked_target(self.report))
        missing = json.loads((DATA/'absent.json').read_text())
        self.assertIsNone(checked_target(missing))

    def test_bearing_changes_map_goal(self):
        self.assertGreater(fixture_goal(dict(center_x=.25))[1], 0)
        self.assertLess(fixture_goal(dict(center_x=.75))[1], 0)

    def test_map_row_direction_and_unknown_value(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'map'
            export(dict(width=2,height=2,cells_rle=[[0,1],[100,1],[-1,2]],
                        resolution_m=.05,origin_xy=[-1,-1]), path)
            self.assertEqual((path/'room.pgm').read_bytes().split(b'255\n')[1], bytes([205,205,254,0]))
            with self.assertRaises(FileExistsError):
                export(dict(width=1,height=1,cells_rle=[[0,1]],resolution_m=.1,origin_xy=[0,0]),path)
