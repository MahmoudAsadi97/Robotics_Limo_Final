import unittest
from types import SimpleNamespace
import yaml
import session


class SessionTest(unittest.TestCase):
    def test_direction_summary_keeps_turn_and_forward_separate(self):
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'session.log'
            event = dict(event='preflight_result',issues=['side_unobserved'],
                         forward_checks={'clear':2,'side_unobserved':1},
                         turn_checks={'lidar_stop':3},
                         direction_counts={'scans_with_side_gaps':1,'front_gaps':2})
            path.write_text('time '+json.dumps(event)+'\n')
            summary='\n'.join(session.physical_report(path))
            self.assertIn('Forward with depth · 2 of 3 clear',summary)
            self.assertIn('Turns · 0 of 3 clear',summary)
            self.assertIn('Camera verified 0 of 2 front gaps',summary)

    def test_variable_grid_is_scanner_only(self):
        import io
        from contextlib import redirect_stderr
        from unittest.mock import patch
        for action in ('live', 'live-check', 'mapping', 'route-check'):
            with patch('sys.argv',['limo.sh',action,'--variable-grid']), patch.object(session,'run') as run:
                error = io.StringIO()
                with redirect_stderr(error), self.assertRaises(SystemExit) as exc:
                    session.main()
                self.assertEqual(exc.exception.code, 2)
                self.assertIn('only available for scan-check', error.getvalue())
                run.assert_not_called()
        args=SimpleNamespace(action='scan-check',variable_grid=False)
        default=session.command(args,'test')
        self.assertTrue(default[-1].endswith('/scan_measure.py'))
        args.variable_grid=True
        self.assertEqual(session.command(args,'test'),default+['--variable-grid'])

    def test_bad_mapping_duration_preserves_the_last_log(self):
        from contextlib import redirect_stderr
        import io
        from unittest.mock import patch
        for duration in ('59','201','300'):
            error = io.StringIO()
            with patch('sys.argv',['limo.sh','mapping','--seconds',duration]), patch.object(session,'run') as run:
                with redirect_stderr(error), self.assertRaises(SystemExit) as exc:
                    session.main()
                self.assertEqual(exc.exception.code, 2)
                self.assertIn('60–200',error.getvalue())
                run.assert_not_called()

    def test_device_limits(self):
        services = yaml.safe_load((session.ROOT/'compose.yaml').read_text())['services']
        for name, spec in services.items():
            self.assertTrue(spec['read_only'])
            self.assertFalse(spec.get('privileged'))
            self.assertEqual(spec['restart'], 'no')
            self.assertNotIn('ttyTHS', str(spec))
            self.assertNotIn('docker.sock', str(spec))
            if name in ('vision', 'safety-test', 'rehearsal', 'navigation-test'):
                self.assertEqual(spec['network_mode'], 'none')
                self.assertNotIn('devices', spec)

    def test_modes(self):
        args = SimpleNamespace(action='start', target='red bag', seconds=60,
                               port=8767, layout='corner')
        self.assertIn('--hallway', session.command(args, 'test'))
        args.action = 'rehearse'
        self.assertEqual(session.command(args, 'test')[-2:], ['find red bag', 'corner'])
        args.action = 'navigation-test'
        self.assertIn('navigation_view.py',session.command(args, 'test')[4])
        args.action = 'mapping'
        self.assertIn('--passive-map',session.command(args,'test'))
        args.action = 'mission'
        with self.assertRaises(ValueError):
            session.command(args, 'test')
