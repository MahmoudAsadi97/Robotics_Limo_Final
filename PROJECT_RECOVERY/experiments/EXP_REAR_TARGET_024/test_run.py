import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run as experiment


class RearTargetTest(unittest.TestCase):
    def observation(self, folder, panel):
        values = [None] * 361
        for index in (0, 3, 5, 355, 357, 360):
            values[index] = .6 if panel else 1.2
        values[1] = values[180] = .04
        row = dict(frame_id='laser_link', angle_min=-experiment.math.pi,
                   angle_max=experiment.math.pi, angle_increment=experiment.math.pi / 180,
                   range_min=.03, range_max=12, ranges_m=values)
        (folder / 'scan.json').write_text(json.dumps(dict(experiment_id=experiment.WIDTH.name,
                   mode='capture-approved', physical_scan_passed=True, rows=[row] * 3)))

    def test_operator_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def capture(label):
                p = root / label
                p.mkdir()
                self.observation(p, label == 'panel')
                return p
            with patch.object(experiment, 'HERE', root), patch.object(experiment, 'ROOT', root), \
                    patch.object(experiment, 'capture', side_effect=capture), \
                    patch('builtins.input', side_effect=['', 'bad', '60', 'unsure', '']), \
                    contextlib.redirect_stdout(io.StringIO()):
                experiment.run()
            result = json.loads(next(root.glob('run-*/result.json')).read_text())
            self.assertEqual(result['rear_landmark_change'], 'observed')
            self.assertEqual(result['panel']['median_panel_rays'], 6)
            self.assertEqual(result['panel']['rear_near_scans'], 3)
            self.assertEqual(result['panel']['other_near_scans'], 3)
            self.assertEqual(result['baseline']['median_panel_rays'], 0)

    def test_no_second_start_after_cancel(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(experiment, 'HERE', root), patch.object(experiment, 'ROOT', root), \
                    patch.object(experiment, 'capture', return_value=root) as capture, \
                    patch('builtins.input', side_effect=['', EOFError]), \
                    contextlib.redirect_stdout(io.StringIO()), self.assertRaises(EOFError):
                experiment.run()
            capture.assert_called_once_with('baseline')
            self.assertFalse(list(root.glob('run-*/result.json')))


if __name__ == '__main__':
    unittest.main()
