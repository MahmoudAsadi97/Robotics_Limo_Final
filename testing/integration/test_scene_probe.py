import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

import inspect_scene
from scene_probe import proposals, prompts


class SceneTest(unittest.TestCase):
    def test_prompts(self):
        self.assertEqual(prompts(['  blue   mug ', 'bottle']), ['blue mug', 'bottle'])
        for values in ([], [''], ['Cup', 'cup'], ['x'*65], list('abcdefghijklm')):
            with self.assertRaises(ValueError):
                prompts(values)

    def test_clipping_and_threshold(self):
        rows = proposals(['chair', 'table'], [(0, .1, [-10, 4, 33, 490]),
                         (1, .2, [9, 8, 644, 72]), (1, .09, [0, 0, 88, 88]), (0, .9, [2, 1, 4, 5])])
        self.assertEqual([r['query'] for r in rows], ['table', 'chair'])
        self.assertEqual(rows[1]['xyxy'], [0, 4, 33, 480])
        self.assertEqual(proposals(['chair'], []), [])

    def test_reject_invalid(self):
        for row in [(-1, .4, [1]*4), (0, float('nan'), [1]*4), (0, .9, [float('inf')]*4)]:
            with self.assertRaises(ValueError):
                proposals(['chair'], [row])

    @patch('inspect_scene.check', return_value={'passed': False})
    @patch('inspect_scene.subprocess.check_output', return_value='base')
    def test_failed_precheck_never_captures(self, output, check):
        with self.assertRaisesRegex(RuntimeError, 'precheck'):
            inspect_scene.observe(SimpleNamespace(stationary_host='test', objects=['cup']), Path('.'), {})
        self.assertEqual(output.call_count, 1)
        self.assertEqual(output.call_args.args[0][0], 'git')
